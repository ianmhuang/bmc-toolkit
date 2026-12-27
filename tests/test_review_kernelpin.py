"""Independent acceptance tests for T117.1: ``clone linux --release L`` finds
the kernel an OpenBMC release builds (AC-1 to AC-5).

AC-1 is about how a recipe names its repository, so it is checked on
``find_pin_recipe`` with the shipped ``linux`` URL and hand-written recipe
files in the form the kernel layers use (``SRC_URI = "${KSRC}"``). AC-2 to
AC-4 go through the ``bmcspec`` CLI against local bare git repositories: an
``openbmc`` remote whose tags hold different sets of kernel recipes, and a
``linux`` remote with two commits. AC-5 reads catalog files. No network.
"""

import re
import shutil

import pytest

from bmc_toolkit.spec import catalog as catalog_mod
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import commit, git, make_repo, make_scenario, push

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")

A, B = "a" * 40, "b" * 40
LINUX_URL = "https://github.com/openbmc/linux.git"
OTHER_URL = "https://github.com/acme/other.git"
TO_LINUX = "git://github.com/openbmc/linux;protocol=https;branch=${KBRANCH}"
TO_OTHER = "git://github.com/acme/other.git;protocol=https;branch=main"
URL_OF = {"linux": LINUX_URL, "other": OTHER_URL}

ASPEED_DIR = "meta-aspeed/recipes-kernel/linux"
ASPEED_BB = f"{ASPEED_DIR}/linux-aspeed_git.bb"
NUVOTON_BB = "meta-nuvoton/recipes-kernel/linux/linux-nuvoton_git.bb"
FSP2_BB = "meta-ibm/recipes-kernel/linux/linux-fsp2_4.17.bb"


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def _kernel(layer, name, rev, *, version="git", location="github.com/openbmc/linux"):
    """A kernel recipe the way the OpenBMC layers write it: the commit in
    the ``.bb``, the repository behind ``KSRC`` in the ``.inc`` it requires."""
    where = f"{layer}/recipes-kernel/linux"
    bb = f'KBRANCH ?= "dev-6.6"\nLINUX_VERSION ?= "6.6.11"\n\nSRCREV="{rev}"\n\n'
    inc = (
        'DESCRIPTION = "Linux kernel"\n'
        f'KSRC ?= "git://{location};protocol=https;branch=${{KBRANCH}}"\n'
        'SRC_URI = "${KSRC}"\n'
        'SRC_URI += " file://defconfig \\\n             file://extra.cfg \\\n"\n'
    )
    return {
        f"{where}/{name}_{version}.bb": bb + f"require {name}.inc\n",
        f"{where}/{name}.inc": inc,
    }


def _pins(tree, which):
    return code_mod.find_pin_recipe(tree, which, URL_OF[which])


# --------------------------------------------------------------- AC-1


def test_ac1_a_kernel_recipe_names_linux_through_ksrc(tmp_path):
    """AC-1: 'A SRC_URI entry that is exactly one variable (${KSRC}) is read
    as that variable's value ... across the recipe and the .inc files it
    requires'. The .bb holds SRCREV, the .inc holds KSRC and SRC_URI, as
    linux-aspeed does; the pin is the .bb's commit, with the catalog URL
    and by name alone."""
    _write(tmp_path, _kernel("meta-aspeed", "linux-aspeed", A))
    assert code_mod.find_pin_recipe(tmp_path, "linux", LINUX_URL) == (A, ASPEED_BB)
    assert code_mod.find_pin_recipe(tmp_path, "linux") == (A, ASPEED_BB)
    # the value is the repository named, not any repository
    with pytest.raises(code_mod.NoRecipe):
        code_mod.find_pin_recipe(tmp_path, "other", OTHER_URL)


@pytest.mark.parametrize(
    ("assigned", "named"),
    [
        (f'KSRC ?= "{TO_LINUX}"\nKSRC = "{TO_OTHER}"\n', "other"),
        (f'KSRC = "{TO_LINUX}"\nKSRC ?= "{TO_OTHER}"\n', "linux"),
        (f'KSRC ?= "{TO_LINUX}"\nKSRC ?= "{TO_OTHER}"\n', "linux"),
        (f'KSRC ??= "{TO_LINUX}"\nKSRC ?= "{TO_OTHER}"\n', "other"),
        (f'KSRC ?= "{TO_LINUX}"\nKSRC ??= "{TO_OTHER}"\n', "linux"),
        (f'KSRC ??= "{TO_LINUX}"\n', "linux"),
        (f'KSRC = "{TO_LINUX}"\nKSRC := "{TO_OTHER}"\n', "other"),
        (f'KSRC := "{TO_LINUX}"\nKSRC ??= "{TO_OTHER}"\n', "linux"),
    ],
    ids=[
        "set-after-default",
        "default-after-set",
        "first-default",
        "default-over-weak",
        "weak-after-default",
        "weak-alone",
        "last-set",
        "weak-after-immediate",
    ],
)
def test_ac1_the_variable_takes_bitbakes_value(tmp_path, assigned, named):
    """AC-1: 'with bitbake's =, :=, ?=, ??= order'. = and := set the value
    (the last one counts), ?= only while nothing has, ??= only when nothing
    else ever does. The repository the resulting value names is pinned; the
    one a losing assignment names is not."""
    text = f'{assigned}SRCREV = "{A}"\nSRC_URI = "file://defconfig ${{KSRC}}"\n'
    recipe = "meta-x/recipes-kernel/linux/linux-x_git.bb"
    _write(tmp_path, {recipe: text})
    loser = "other" if named == "linux" else "linux"
    assert _pins(tmp_path, named) == (A, recipe)
    with pytest.raises(code_mod.NoRecipe):
        _pins(tmp_path, loser)


def test_ac1_an_assignment_after_src_uri_counts(tmp_path):
    """AC-1: the variable's value is bitbake's, which expands ${KSRC} when
    SRC_URI is used, not where it is written: a later = decides."""
    text = (
        f'KSRC ?= "{TO_OTHER}"\nSRC_URI = "${{KSRC}}"\n'
        f'SRCREV = "{A}"\nKSRC = "{TO_LINUX}"\n'
    )
    recipe = "meta-x/recipes-kernel/linux/linux-x_git.bb"
    _write(tmp_path, {recipe: text})
    assert _pins(tmp_path, "linux") == (A, recipe)
    with pytest.raises(code_mod.NoRecipe):
        _pins(tmp_path, "other")


@pytest.mark.parametrize(
    ("before", "after", "inc", "named"),
    [
        (f'KSRC = "{TO_OTHER}"\n', "", f'KSRC ?= "{TO_LINUX}"\n', "other"),
        ("", f'KSRC = "{TO_OTHER}"\n', f'KSRC ?= "{TO_LINUX}"\n', "other"),
        (f'KSRC ?= "{TO_OTHER}"\n', "", f'KSRC ?= "{TO_LINUX}"\n', "other"),
        ("", f'KSRC ?= "{TO_OTHER}"\n', f'KSRC ?= "{TO_LINUX}"\n', "linux"),
        (f'KSRC ?= "{TO_OTHER}"\n', "", f'KSRC = "{TO_LINUX}"\n', "linux"),
    ],
    ids=[
        "bb-sets-first",
        "bb-sets-last",
        "bb-default-first",
        "bb-default-last",
        "inc-sets",
    ],
)
def test_ac1_the_order_runs_across_the_recipe_and_its_inc(
    tmp_path, before, after, inc, named
):
    """AC-1: 'across the recipe and the .inc files it requires': the .inc is
    read where the .bb requires it, so an assignment of the .bb counts
    before or after the .inc's, as its place says."""
    where = "meta-x/recipes-kernel/linux"
    recipe = f"{where}/linux-x_git.bb"
    _write(
        tmp_path,
        {
            recipe: f'SRCREV = "{A}"\n{before}require linux-x.inc\n{after}',
            f"{where}/linux-x.inc": f'{inc}SRC_URI = "${{KSRC}}"\n',
        },
    )
    loser = "other" if named == "linux" else "linux"
    assert _pins(tmp_path, named) == (A, recipe)
    with pytest.raises(code_mod.NoRecipe):
        _pins(tmp_path, loser)


def test_ac1_the_variable_may_sit_in_an_inc_of_an_inc(tmp_path):
    """AC-1: 'the .inc files it requires', one requiring another."""
    where = "meta-x/recipes-kernel/linux"
    recipe = f"{where}/linux-x_git.bb"
    _write(
        tmp_path,
        {
            recipe: f'SRCREV = "{A}"\nrequire linux-x.inc\n',
            f"{where}/linux-x.inc": 'require linux-x-src.inc\nSRC_URI = "${KSRC}"\n',
            f"{where}/linux-x-src.inc": f'KSRC ?= "{TO_LINUX}"\n',
        },
    )
    assert _pins(tmp_path, "linux") == (A, recipe)


@pytest.mark.parametrize(
    "assigned",
    [
        "",
        'KSRC = "${KSRC}"\n',
        'KSRC = "${KLOOP}"\nKLOOP = "${KSRC}"\n',
    ],
    ids=["unset", "itself", "loop"],
)
def test_ac1_a_variable_without_a_value_names_nothing_and_raises_nothing(
    tmp_path, assigned
):
    """AC-1: 'A variable that is not set, or whose value refers to itself,
    names no repository and raises nothing.' Alone, the answer is the usual
    "no recipe names it"; beside the kernel recipe, the kernel's pin stands
    and the other recipe (which holds a different SRCREV) is no part of it."""
    text = f'{assigned}SRCREV = "{B}"\nSRC_URI = "${{KSRC}}"\n'
    _write(tmp_path, {"meta-y/recipes-kernel/linux/linux-y_git.bb": text})
    with pytest.raises(code_mod.NoRecipe):
        code_mod.find_pin_recipe(tmp_path, "linux", LINUX_URL)
    _write(tmp_path, _kernel("meta-aspeed", "linux-aspeed", A))
    assert code_mod.find_pin_recipe(tmp_path, "linux", LINUX_URL) == (A, ASPEED_BB)


# ---------------------------------------------- AC-2, AC-3, AC-4: the command

KERNEL_FILES = {
    "net/mctp/af_mctp.c": "int mctp_old;\n",
    "drivers/gpu/big.c": "int big;\n",
    "README": "a kernel\n",
}


def _build(root):
    """A kernel with two commits and an openbmc whose tags are releases:
    1.0  aspeed and nuvoton at the new commit, fsp2 at the old one
    2.0  aspeed and nuvoton at the new commit, nothing else
    3.0  aspeed at the old commit, nuvoton and fsp2 at the new one
    4.0  no linux-aspeed: nuvoton at the new commit, fsp2 at the old one"""
    kernel, _bare, kernel_url = make_repo(root, "linux", KERNEL_FILES)
    old = git("rev-parse", "HEAD", cwd=kernel)
    new = commit(kernel, {"net/mctp/af_mctp.c": "int mctp_new;\n"}, "new")
    push(kernel)
    distro, _bare, distro_url = make_repo(root, "openbmc", {"README.md": "distro\n"})

    def local(layer, name, rev, version="git"):
        return _kernel(layer, name, rev, version=version, location="example.org/linux")

    def release(tag, files):
        for layer in sorted(distro.glob("meta-*")):
            shutil.rmtree(layer)
        commit(distro, files, f"release {tag}")
        git("tag", tag, cwd=distro)

    aspeed, nuvoton = ("meta-aspeed", "linux-aspeed"), ("meta-nuvoton", "linux-nuvoton")
    fsp2 = ("meta-ibm", "linux-fsp2")
    release(
        "1.0",
        local(*aspeed, new) | local(*nuvoton, new) | local(*fsp2, old, "4.17"),
    )
    release("2.0", local(*aspeed, new) | local(*nuvoton, new))
    release(
        "3.0",
        local(*aspeed, old) | local(*nuvoton, new) | local(*fsp2, new, "4.17"),
    )
    release("4.0", local(*nuvoton, new) | local(*fsp2, old, "4.17"))
    git("push", "-q", "origin", "main", "--tags", cwd=distro)
    return {"linux": kernel_url, "openbmc": distro_url, "old": old, "new": new}


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path / "lib"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))
    return root


@pytest.fixture
def remotes(tmp_path):
    return make_scenario(tmp_path, "review-kernelpin-releases", _build)


def _catalog(tmp_path, remotes, extra=""):
    """openbmc with the shipped paths (recipe files only) and linux held for
    one directory, as the shipped entry is held for a list of them."""
    text = f"""{MINI_CATALOG}
[[repos]]
id = "openbmc"
url = "{remotes["openbmc"]}"
topics = ["recipes"]
sparse = ["/**/*.bb", "/**/*.inc"]

[[repos]]
id = "linux"
url = "{remotes["linux"]}"
topics = ["kernel"]
sparse = ["net/mctp"]
{extra}
"""
    path = tmp_path / "catalog.toml"
    path.write_text(text, encoding="utf-8", newline="")
    return path


def _run(capsys, catalog_file, *argv):
    code = main(["--catalog", str(catalog_file), *argv])
    return code, capsys.readouterr().out


def _held(library):
    return [tree.commit for tree in code_mod.CodeLibrary(library).trees("linux")]


def _recipe_notes(out):
    """The note: lines that speak of a recipe."""
    return [
        line
        for line in out.splitlines()
        if line.startswith("note:") and ".bb" in line
    ]


@needs_git
def test_ac2_ac3_the_named_recipe_decides_and_one_note_names_what_it_left_out(
    tmp_path, library, remotes, capsys
):
    """AC-2: 'When the recipes of a release pin the repository at different
    commits, the commit of that recipe is taken.' Release 1.0: linux-aspeed
    pins the new commit, linux-fsp2 the old one, so the tree is the new
    commit. AC-3: 'clone prints one note: line that names each recipe left
    out and its commit': linux-fsp2 and the old commit; linux-nuvoton agrees
    with the choice and is not left out. Then grep and code with --release
    cite that commit and a line (AC-6's stand-in)."""
    old, new = remotes["old"], remotes["new"]
    cat = _catalog(tmp_path, remotes, 'release_recipe = "linux-aspeed"')

    code, out = _run(capsys, cat, "clone", "linux", "--release", "1.0")
    assert code == 0, out
    assert _held(library) == [new], out
    notes = _recipe_notes(out)
    assert len(notes) == 1, out
    assert FSP2_BB in notes[0]
    assert old[:12] in notes[0]
    assert "linux-nuvoton" not in notes[0]
    pin = [line for line in out.splitlines() if line.startswith("pin:")]
    assert len(pin) == 1, out
    assert new[:7] in pin[0] and ASPEED_BB in pin[0]

    tree = library / "code" / "linux" / new
    assert (tree / "net/mctp/af_mctp.c").read_text(encoding="utf-8") == (
        "int mctp_new;\n"
    )
    assert not (tree / "drivers").exists()

    code, out = _run(capsys, cat, "grep", "linux", "mctp_new", "--release", "1.0")
    assert code == 0, out
    assert f"linux@{new[:7]} net/mctp/af_mctp.c:1" in out
    code, out = _run(
        capsys, cat, "code", "linux", "net/mctp/af_mctp.c", "--release", "1.0"
    )
    assert code == 0, out
    cites = [line for line in out.splitlines() if line.startswith("cite:")]
    assert cites and new[:7] in cites[0] and "net/mctp/af_mctp.c" in cites[0], out
    assert "int mctp_new;" in out


@needs_git
def test_ac2_ac3_the_named_recipe_decides_against_a_majority(
    tmp_path, library, remotes, capsys
):
    """AC-2: 'the commit of that recipe is taken', also when it is the only
    one at its commit. Release 3.0: linux-aspeed pins the old commit,
    linux-nuvoton and linux-fsp2 the new one. AC-3: 'one note: line that
    names each recipe left out and its commit': both, with the new commit,
    on one line."""
    old, new = remotes["old"], remotes["new"]
    cat = _catalog(tmp_path, remotes, 'release_recipe = "linux-aspeed"')

    code, out = _run(capsys, cat, "clone", "linux", "--release", "3.0")
    assert code == 0, out
    assert _held(library) == [old], out
    notes = _recipe_notes(out)
    assert len(notes) == 1, out
    assert NUVOTON_BB in notes[0] and FSP2_BB in notes[0]
    assert new[:12] in notes[0]
    assert ASPEED_BB not in notes[0].split("left out", 1)[-1]


@needs_git
@pytest.mark.parametrize("extra", ['release_recipe = "linux-aspeed"', ""])
def test_ac3_recipes_that_agree_print_no_note(
    tmp_path, library, remotes, capsys, extra
):
    """AC-3: 'When all recipes agree, no such line is printed.' Release 2.0:
    linux-aspeed and linux-nuvoton pin the new commit; the clone succeeds
    with or without release_recipe (AC-1 lets the recipes name linux) and
    says nothing about a recipe left out."""
    new = remotes["new"]
    cat = _catalog(tmp_path, remotes, extra)

    code, out = _run(capsys, cat, "clone", "linux", "--release", "2.0")
    assert code == 0, out
    assert _held(library) == [new], out
    assert _recipe_notes(out) == []
    assert "left out" not in out
    assert any(
        line.startswith("pin:") and new[:7] in line for line in out.splitlines()
    ), out


@needs_git
@pytest.mark.parametrize(
    ("release", "extra", "recipes"),
    [
        ("1.0", "", (ASPEED_BB, NUVOTON_BB, FSP2_BB)),
        ("1.0", 'release_recipe = "linux-gone"', (ASPEED_BB, NUVOTON_BB, FSP2_BB)),
        ("1.0", 'release_recipe = "linux"', (ASPEED_BB, NUVOTON_BB, FSP2_BB)),
        ("4.0", 'release_recipe = "linux-aspeed"', (NUVOTON_BB, FSP2_BB)),
    ],
    ids=["no-key", "unknown-recipe", "a-prefix-only", "recipe-not-in-release"],
)
def test_ac4_a_disagreement_nothing_decides_is_refused_with_every_recipe(
    tmp_path, library, remotes, capsys, release, extra, recipes
):
    """AC-4: 'When the recipes disagree and the entry has no release_recipe,
    or no recipe of that name pins the repository, clone still fails with
    the message that lists every recipe and commit, exit 2.' Nothing of
    linux is brought into the Library."""
    old, new = remotes["old"], remotes["new"]
    cat = _catalog(tmp_path, remotes, extra)

    code, out = _run(capsys, cat, "clone", "linux", "--release", release)
    assert code == 2, out
    assert "different commits" in out
    for recipe in recipes:
        assert recipe in out
    assert old[:12] in out and new[:12] in out
    assert _recipe_notes(out) == []
    assert _held(library) == []


# --------------------------------------------------------------- AC-2, AC-5


def _catalog_text(value):
    return f"""{MINI_CATALOG}
[[repos]]
id = "openbmc"
url = "https://github.com/openbmc/openbmc.git"
topics = ["recipes"]

[[repos]]
id = "linux"
url = "{LINUX_URL}"
topics = ["kernel"]
release_recipe = {value}
"""


def test_ac2_an_entry_may_carry_release_recipe_and_linux_does(tmp_path):
    """AC-2: 'A catalog repository entry may carry release_recipe, a recipe
    name without its version ... linux carries linux-aspeed.' An entry
    without the key reads as none."""
    path = tmp_path / "catalog.toml"
    path.write_text(_catalog_text('"linux-nuvoton"'), encoding="utf-8", newline="")
    loaded = catalog_mod.load_catalog(path)
    assert loaded.get_repo("linux").release_recipe == "linux-nuvoton"
    assert not loaded.get_repo("openbmc").release_recipe

    shipped = catalog_mod.load_catalog()
    assert shipped.get_repo("linux").release_recipe == "linux-aspeed"


@pytest.mark.parametrize(
    "value",
    ['""', '"   "', "3", '["linux-aspeed"]', "true", "{ name = 'linux-aspeed' }"],
    ids=["empty", "blank", "number", "list", "boolean", "table"],
)
def test_ac5_a_release_recipe_that_is_no_name_is_a_catalog_error(tmp_path, value):
    """AC-5: 'A release_recipe that is not a non-empty string is a catalog
    error that names the entry.' The entry is the second of two: the
    message says which (its position or its id) and which key."""
    path = tmp_path / "catalog.toml"
    path.write_text(_catalog_text(value), encoding="utf-8", newline="")
    with pytest.raises(catalog_mod.CatalogError) as err:
        catalog_mod.load_catalog(path)
    message = str(err.value)
    assert "release_recipe" in message
    assert re.search(r"repos\[1\]|linux", message), message
