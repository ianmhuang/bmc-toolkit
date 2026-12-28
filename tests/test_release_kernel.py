"""T117.1: a Release pins a repository its recipes name through a variable
(``SRC_URI += "${KSRC}"``, the kernel recipes), and ``release_recipe`` says
which recipe counts when they pin different commits. Local recipes and
``file://`` remotes only.
"""

import subprocess
import tomllib

import pytest

from bmc_toolkit.spec import catalog as catalog_mod
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import commit, git, make_repo, make_scenario, push

URL = "https://github.com/openbmc/linux.git"
A, B = "a" * 40, "b" * 40
KSRC = 'KSRC ?= "git://github.com/openbmc/linux;protocol=https;branch=${KBRANCH}"\n'


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def _kernel(layer, name, rev, *, ksrc=KSRC, version="git"):
    """A kernel recipe the way OpenBMC writes it: the commit in the ``.bb``,
    the URL behind KSRC in the ``.inc`` it requires."""
    where = f"{layer}/recipes-kernel/linux"
    return {
        f"{where}/{name}_{version}.bb": f'SRCREV="{rev}"\nrequire {name}.inc\n',
        f"{where}/{name}.inc": ksrc + 'SRC_URI += "${KSRC}"\n',
    }


# ------------------------------------------------------------------ AC-1


def test_a_variable_entry_names_the_repository(tmp_path):
    _write(tmp_path, _kernel("meta-aspeed", "linux-aspeed", A))
    assert code_mod.find_pin_recipe(tmp_path, "linux", URL) == (
        A,
        "meta-aspeed/recipes-kernel/linux/linux-aspeed_git.bb",
    )


@pytest.mark.parametrize(
    ("assigned", "named"),
    [
        ('KSRC ?= "git://x/one"\nKSRC = "git://x/two"\n', "two"),
        ('KSRC = "git://x/one"\nKSRC ?= "git://x/two"\n', "one"),
        ('KSRC ??= "git://x/one"\nKSRC ?= "git://x/two"\n', "two"),
        ('KSRC ??= "git://x/one"\n', "one"),
        ('KSRC := "git://x/one"\n', "one"),
        ('KSRC = "${OTHER}"\nOTHER = "git://x/one"\n', "one"),
        ('KSRC = "file://a.cfg \\\n    git://x/one;name=default"\n', "one"),
    ],
    ids=["set-wins", "weak-late", "weakest", "only-weakest", "now", "nested", "list"],
)
def test_the_variable_has_bitbakes_value(tmp_path, assigned, named):
    text = f'{assigned}SRCREV = "{A}"\nSRC_URI = "file://defconfig ${{KSRC}}"\n'
    _write(tmp_path, {"meta-x/k_git.bb": text})
    other = {"one": "two", "two": "one"}[named]
    assert code_mod.find_pin(tmp_path, named, f"https://x/{named}.git") == A
    with pytest.raises(code_mod.NoRecipe):
        code_mod.find_pin(tmp_path, other, f"https://x/{other}.git")


def test_a_named_entry_behind_a_variable_takes_its_own_srcrev(tmp_path):
    text = (
        'KSRC = "git://github.com/openbmc/linux;name=machine"\n'
        f'SRCREV = "{B}"\nSRCREV_machine = "{A}"\nSRC_URI = "${{KSRC}}"\n'
    )
    _write(tmp_path, {"meta-x/k_git.bb": text})
    assert code_mod.find_pin(tmp_path, "linux", URL) == A


@pytest.mark.parametrize(
    "assigned",
    [
        "",
        'KSRC = "${KSRC}"\n',
        'KSRC = "${LOOP}"\nLOOP = "${KSRC}"\n',
        'KSRC = ""\n',
        '# KSRC = "git://github.com/openbmc/linux"\n',
    ],
    ids=["unset", "itself", "loop", "empty", "comment"],
)
def test_a_variable_without_a_value_names_nothing(tmp_path, assigned):
    text = f'{assigned}SRCREV = "{A}"\nSRC_URI = "${{KSRC}}"\n'
    _write(tmp_path, {"meta-x/k_git.bb": text})
    with pytest.raises(code_mod.NoRecipe, match="no recipe in this release names"):
        code_mod.find_pin(tmp_path, "linux", URL)


# ------------------------------------------------------- AC-2, AC-3, AC-4


def _layers(tmp_path):
    """Aspeed and Nuvoton agree; IBM's fsp2 pins an old kernel."""
    _write(tmp_path, _kernel("meta-aspeed", "linux-aspeed", A))
    _write(tmp_path, _kernel("meta-ibm", "linux-fsp2", B, version="4.17"))
    _write(tmp_path, _kernel("meta-nuvoton", "linux-nuvoton", A))


def test_release_recipe_decides_between_two_commits(tmp_path):
    _layers(tmp_path)
    left_out = []
    pin = code_mod.find_pin_recipe(
        tmp_path, "linux", URL, prefer="linux-aspeed", left_out=left_out
    )
    assert pin == (A, "meta-aspeed/recipes-kernel/linux/linux-aspeed_git.bb")
    assert left_out == [("meta-ibm/recipes-kernel/linux/linux-fsp2_4.17.bb", B)]


def test_the_recipe_reported_is_the_preferred_one(tmp_path):
    # linux-aaa sorts first and pins the same commit
    _layers(tmp_path)
    _write(tmp_path, _kernel("meta-aaa", "linux-aaa", A))
    _rev, recipe = code_mod.find_pin_recipe(
        tmp_path, "linux", URL, prefer="linux-aspeed"
    )
    assert recipe == "meta-aspeed/recipes-kernel/linux/linux-aspeed_git.bb"


def test_agreeing_recipes_leave_nothing_out(tmp_path):
    _write(tmp_path, _kernel("meta-aspeed", "linux-aspeed", A))
    _write(tmp_path, _kernel("meta-nuvoton", "linux-nuvoton", A))
    left_out = []
    code_mod.find_pin(tmp_path, "linux", URL)
    code_mod.find_pin_recipe(
        tmp_path, "linux", URL, prefer="linux-aspeed", left_out=left_out
    )
    assert left_out == []


@pytest.mark.parametrize("prefer", ["", "linux-gone", "linux"])
def test_without_the_recipe_the_disagreement_is_an_error(tmp_path, prefer):
    _layers(tmp_path)
    with pytest.raises(code_mod.CodeError) as err:
        code_mod.find_pin_recipe(tmp_path, "linux", URL, prefer=prefer)
    text = str(err.value)
    assert "pin linux at different commits" in text
    for part in ("linux-aspeed_git.bb", "linux-nuvoton_git.bb", "linux-fsp2_4.17.bb"):
        assert part in text
    assert A[:12] in text and B[:12] in text


def test_a_preferred_recipe_that_disagrees_with_itself_is_an_error(tmp_path):
    _layers(tmp_path)
    _write(tmp_path, _kernel("meta-other", "linux-aspeed", "c" * 40))
    with pytest.raises(code_mod.CodeError, match="at different commits"):
        code_mod.find_pin_recipe(tmp_path, "linux", URL, prefer="linux-aspeed")


# --------------------------------------------------- the command (AC-3, AC-4)


def _build(root):
    kernel, _bare, _url = make_repo(root, "linux", {"drivers/a.c": "int old;\n"})
    old = git("rev-parse", "HEAD", cwd=kernel)
    new = commit(kernel, {"drivers/a.c": "int new;\n"}, "new")
    push(kernel)
    ksrc = 'KSRC ?= "git://example.org/linux;branch=${KBRANCH}"\n'
    files = _kernel("meta-aspeed", "linux-aspeed", new, ksrc=ksrc)
    files |= _kernel("meta-ibm", "linux-fsp2", old, ksrc=ksrc, version="4.17")
    distro, _bare, _url = make_repo(root, "openbmc", files)
    git("tag", "1.0", cwd=distro)
    git("rm", "-q", "-r", "meta-ibm", cwd=distro)
    git("commit", "-q", "-m", "one kernel", cwd=distro)
    git("tag", "2.0", cwd=distro)
    git("push", "-q", "origin", "main", "--tags", cwd=distro)
    return old, new


@pytest.fixture
def kernels(tmp_path, monkeypatch):
    old, new = make_scenario(tmp_path, "release-kernels", _build)
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "library"))

    def catalog(extra=""):
        text = f"""{MINI_CATALOG}
[[repos]]
id = "openbmc"
url = "{(tmp_path / "openbmc.git").as_uri()}"
topics = ["recipes"]
[[repos]]
id = "linux"
url = "{(tmp_path / "linux.git").as_uri()}"
topics = ["kernel"]
{extra}
"""
        path = tmp_path / "catalog.toml"
        path.write_text(text, encoding="utf-8", newline="")
        return ["--catalog", str(path)]

    return catalog, old, new


def test_clone_release_takes_the_named_recipe_and_says_what_it_left(kernels, capsys):
    catalog, old, new = kernels
    args = catalog('release_recipe = "linux-aspeed"')
    assert main([*args, "clone", "linux", "--release", "1.0"]) == 0
    out = capsys.readouterr().out
    assert [line for line in out.splitlines() if line.startswith("note:")] == [
        "note: linux-aspeed decides the commit of linux; left out: "
        f"meta-ibm/recipes-kernel/linux/linux-fsp2_4.17.bb pins {old[:12]}"
    ]
    assert f"pin: {new[:7]} from meta-aspeed/" in out
    assert main([*args, "grep", "linux", "int", "--release", "1.0"]) == 0
    assert f"linux@{new[:7]} drivers/a.c:1 | int new;" in capsys.readouterr().out


def test_clone_release_with_one_commit_prints_no_note(kernels, capsys):
    catalog, _old, new = kernels
    args = catalog('release_recipe = "linux-aspeed"')
    assert main([*args, "clone", "linux", "--release", "2.0"]) == 0
    out = capsys.readouterr().out
    assert "note:" not in out
    assert f"pin: {new[:7]} from meta-aspeed/" in out


def test_clone_release_without_the_field_still_refuses(kernels, capsys):
    catalog, old, new = kernels
    assert main([*catalog(), "clone", "linux", "--release", "1.0"]) == 2
    out = capsys.readouterr().out
    assert "at different commits" in out
    assert old[:12] in out and new[:12] in out


# ------------------- a file name Windows reserves, outside the paths (AC-6)


def _mktree(work, entries):
    proc = subprocess.run(
        ["git", "mktree"],
        cwd=work,
        input="".join(f"{entry}\n" for entry in entries).encode(),  # no CRLF
        capture_output=True,
        check=True,
    )
    return proc.stdout.decode().strip()


def _build_reserved(root):
    """A kernel with include/soc/aux.h, committed without a checkout: git
    on Windows refuses that name in a full index (the 6.6 kernel has it)."""
    files = {"net/mctp/a.c": "int a;\n", "drivers/i2c/b.c": "int b;\n", "README": "r\n"}
    work, _bare, url = make_repo(root, "linux", files)
    blob = git("rev-parse", "HEAD:README", cwd=work)
    soc = _mktree(work, [f"100644 blob {blob}\taux.h"])
    include = _mktree(work, [f"040000 tree {soc}\tsoc"])
    top = git("ls-tree", "HEAD", cwd=work).splitlines()
    tree = _mktree(work, [*top, f"040000 tree {include}\tinclude"])
    sha = git("commit-tree", tree, "-p", "HEAD", "-m", "reserved", cwd=work)
    git("update-ref", "refs/heads/main", sha, cwd=work)
    git("tag", "v1", sha, cwd=work)
    git("push", "-q", "origin", "main", "--tags", cwd=work)
    return url, sha


@pytest.mark.parametrize("how", ["default", "branch", "tag", "commit"])
def test_a_reserved_name_outside_the_paths_does_not_stop_a_clone(tmp_path, how):
    url, sha = make_scenario(tmp_path, "reserved-name", _build_reserved)
    library = code_mod.CodeLibrary(tmp_path / "library")
    where = {
        "default": {},
        "branch": {"ref": "main"},
        "tag": {"ref": "v1"},
        "commit": {"commit": sha},
    }[how]
    kind = "default" if how == "default" else "ref"
    tree, fetched = library.clone(
        "linux",
        url,
        code_mod.Provenance(kind, "" if how == "default" else how),
        sparse=("net/mctp",),
        **where,
    )
    assert fetched and tree.commit == sha
    assert (tree.path / "net/mctp/a.c").read_text(encoding="utf-8") == "int a;\n"
    assert not (tree.path / "include").exists()
    assert not (tree.path / "drivers").exists()
    # the paths still change in place, both ways, and the tree is clean
    for paths, there in ((("drivers/i2c", "net/mctp"), True), (("net/mctp",), False)):
        assert library.ensure_sparse(tree, paths)
        assert (tree.path / "drivers/i2c/b.c").is_file() is there
        assert (tree.path / "net/mctp/a.c").is_file()
        changed = git("status", "--porcelain", "-uno", cwd=tree.path)
        assert changed == ""


def test_a_rebuilt_checkout_survives_an_unreachable_remote(tmp_path, monkeypatch):
    """The rebuild itself, on every platform: git's refusal is only seen on
    Windows. Offline, the tree stays as it was; online again, it widens."""
    url, sha = make_scenario(tmp_path, "reserved-name", _build_reserved)
    library = code_mod.CodeLibrary(tmp_path / "library")
    tree, _ = library.clone(
        "linux",
        url,
        code_mod.Provenance("ref", "main"),
        ref="main",
        sparse=("net/mctp",),
    )
    real = code_mod._apply_sparse
    index = tree.path / ".git" / "index"

    def refuses(work, sparse):
        if index.exists() and "drivers/i2c" in sparse:
            raise code_mod.CodeError("git sparse-checkout failed: invalid path 'aux.h'")
        real(work, sparse)

    monkeypatch.setattr(code_mod, "_apply_sparse", refuses)
    bare = tmp_path / "linux.git"
    away = bare.rename(tmp_path / "away.git")
    paths = ("drivers/i2c", "net/mctp")
    with pytest.raises(code_mod.SparseError, match="the tree is as it was"):
        library.ensure_sparse(tree, paths)
    assert index.is_file()
    assert (tree.path / "net/mctp/a.c").is_file()
    assert not (tree.path / "drivers/i2c/b.c").exists()
    away.rename(bare)
    assert library.ensure_sparse(tree, paths)
    assert (tree.path / "drivers/i2c/b.c").read_text(encoding="utf-8") == "int b;\n"
    assert git("status", "--porcelain", "-uno", cwd=tree.path) == ""


# ------------------------------------------------------------- AC-2, AC-5


def _parse(**fields):
    data = tomllib.loads(MINI_CATALOG)
    data["repos"] = [{"id": "linux", "url": URL, "topics": ["kernel"], **fields}]
    return catalog_mod.parse_catalog(data)


def test_the_shipped_kernel_names_its_recipe():
    repos = catalog_mod.load_catalog().repos
    named = {r.id: r.release_recipe for r in repos if r.release_recipe}
    assert named == {"linux": "linux-aspeed"}


@pytest.mark.parametrize("value", ["", "  ", 3, ["linux-aspeed"]])
def test_release_recipe_refused(value):
    with pytest.raises(catalog_mod.CatalogError, match=r"repos.*release_recipe"):
        _parse(release_recipe=value)


def test_release_recipe_is_not_for_a_vendor_tree():
    with pytest.raises(catalog_mod.CatalogError, match="release_recipe"):
        _parse(id="acme-linux", owner="acme", release_recipe="linux-acme")
