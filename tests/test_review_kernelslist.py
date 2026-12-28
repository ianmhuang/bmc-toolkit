"""Review tests for T117.2, AC-6 and AC-7: the shipped catalog lists
``linux-stable`` with the paths of ``linux``, and ``repos --kernels
--release L`` prints the kernel of every recipe of the release that fetches
it through ``KSRC``, from the recipes of openbmc/openbmc alone.

Black box through ``main`` and the shipped catalog; the one remote is a
``file://`` repository, the kernel entry's URL is never fetched.
"""

import pytest

from bmc_toolkit.spec import catalog as catalog_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import git, make_repo, make_scenario

ASPEED = "meta-aspeed/recipes-kernel/linux"
VENDOR = "meta-vendorx/recipes-kernel/linux/linux-vx_6.1.bb"
ASPEED_REV = "a1" * 20
VENDOR_REV = "d4" * 20
VENDOR_URLS = (
    "https://git.example.org/vendorx/linux-vx.git (not in catalog)",
    "git://git.example.org/vendorx/linux-vx.git (not in catalog)",
)

RECIPES = {
    # the OpenBMC shape: KSRC in an .inc, the branch a variable of the recipe
    f"{ASPEED}/linux-aspeed_git.bb": 'KBRANCH ?= "dev-6.6"\n'
    'LINUX_VERSION ?= "6.6.92"\n'
    f'SRCREV = "{ASPEED_REV}"\n'
    "require linux-aspeed.inc\n",
    f"{ASPEED}/linux-aspeed.inc": 'KSRC ?= "git://github.com/openbmc/linux;'
    'protocol=https;branch=${KBRANCH}"\n'
    'SRC_URI = "${KSRC}"\n'
    'SRC_URI += "file://defconfig"\n',
    # a kernel the catalog does not list
    VENDOR: 'KSRC = "git://git.example.org/vendorx/linux-vx.git;'
    'protocol=https;branch=vx-6.1"\n'
    'LINUX_VERSION = "6.1.55"\n'
    f'SRCREV = "{VENDOR_REV}"\n'
    'SRC_URI = "${KSRC} file://vx.cfg"\n',
    # a kernel named without KSRC: out of scope, not listed
    "meta-other/recipes-kernel/linux/linux-direct_git.bb": "SRC_URI = "
    '"git://github.com/openbmc/linux;protocol=https;branch=dev-6.1"\n'
    f'SRCREV = "{"b2" * 20}"\n',
    # not a kernel at all
    "meta-phosphor/recipes-x/thing/thing_git.bb": "SRC_URI = "
    '"git://github.com/openbmc/thing;protocol=https;branch=master"\n'
    f'SRCREV = "{"c3" * 20}"\n',
    "meta-aspeed/README.txt": "not a recipe\n",
}


def _build(root):
    distro, _bare, _url = make_repo(root, "openbmc", RECIPES)
    git("tag", "1.0", cwd=distro)
    git("push", "-q", "origin", "--tags", cwd=distro)
    return git("rev-parse", "HEAD", cwd=distro)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    make_scenario(tmp_path, "review-kernelslist", _build)
    library = tmp_path / "library"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(library))
    text = MINI_CATALOG
    text += '\n[[repos]]\nid = "openbmc"\n'
    text += f'url = "{(tmp_path / "openbmc.git").as_uri()}"\n'
    text += 'topics = ["x"]\nsparse = ["/**/*.bb", "/**/*.inc"]\n'
    # never cloned by repos --kernels: the URL only has to match the recipe's
    text += '\n[[repos]]\nid = "linux"\n'
    text += 'url = "https://github.com/openbmc/linux.git"\n'
    text += 'topics = ["kernel"]\nsparse = ["net/mctp"]\n'
    catalog = tmp_path / "catalog.toml"
    catalog.write_text(text, encoding="utf-8", newline="")

    def run(*argv):
        code = main(["--catalog", str(catalog), *argv])
        return code, capsys.readouterr().out

    run.library = library
    return run


def _rows(out):
    """The tab-separated kernel lines, by recipe path."""
    rows = [line.split("\t") for line in out.splitlines() if "\t" in line]
    return {row[0]: row[1:] for row in rows}


def _held(library):
    code = library / "code"
    if not code.is_dir():
        return set()
    return {p.name for p in code.iterdir() if p.is_dir()}


# ------------------------------------------------------------------- AC-6


def test_ac6_the_shipped_catalog_lists_linux_stable_with_the_paths_of_linux():
    """AC-6: `linux-stable` is https://github.com/gregkh/linux.git with the
    paths of `linux`."""
    catalog = catalog_mod.load_catalog()
    stable = catalog.get_repo("linux-stable")
    assert stable is not None
    assert stable.url == "https://github.com/gregkh/linux.git"
    linux = catalog.get_repo("linux")
    assert linux.sparse  # held by directories, so --path can add to it
    assert sorted(stable.sparse) == sorted(linux.sparse)


def test_ac6_repos_lists_linux_stable_among_the_kernels(
    tmp_path, monkeypatch, capsys
):
    """AC-6: `repos --topic kernel` on the shipped catalog names it, so a
    Session can find it; nothing is held yet."""
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "library"))
    assert main(["repos", "--topic", "kernel"]) == 0
    ids = [line.split("\t")[0] for line in capsys.readouterr().out.splitlines()]
    assert "linux-stable" in ids and "linux" in ids


# ------------------------------------------------------------------- AC-7


def test_ac7_one_line_per_ksrc_recipe_of_the_release(run):
    """AC-7: recipe path, catalog id or URL with 'not in catalog', branch,
    commit, LINUX_VERSION; a recipe without KSRC is not listed; only the
    recipes of openbmc/openbmc are cloned."""
    code, out = run("repos", "--kernels", "--release", "1.0")
    assert code == 0, out
    rows = _rows(out)
    assert sorted(rows) == [f"{ASPEED}/linux-aspeed_git.bb", VENDOR]
    assert rows[f"{ASPEED}/linux-aspeed_git.bb"] == [
        "linux",
        "dev-6.6",
        ASPEED_REV,
        "6.6.92",
    ]
    known, *rest = rows[VENDOR]
    assert known == VENDOR_URLS[0] or known == VENDOR_URLS[1]
    assert rest == ["vx-6.1", VENDOR_REV, "6.1.55"]
    assert _held(run.library) == {"openbmc"}
    held = (run.library / "code" / "openbmc").glob("*/.bmc-tree.json")
    (tree,) = [meta.parent for meta in held]
    assert (tree / ASPEED / "linux-aspeed_git.bb").is_file()
    assert not (tree / "meta-aspeed" / "README.txt").exists()  # recipes only
    # asked again: the held recipes answer, the lines are the same
    code, again = run("repos", "--kernels", "--release", "1.0")
    assert code == 0 and _rows(again) == rows


def test_ac7_the_release_of_config_toml_stands_in_for_the_flag(run):
    """AC-7: 'without a release (flag or config.toml)': config.toml's
    release is enough."""
    run.library.mkdir(parents=True, exist_ok=True)
    config = run.library / "config.toml"
    config.write_text('[code]\nrelease = "1.0"\n', encoding="utf-8", newline="")
    code, out = run("repos", "--kernels")
    assert code == 0, out
    assert sorted(_rows(out)) == [f"{ASPEED}/linux-aspeed_git.bb", VENDOR]


def test_ac7_kernels_without_a_release_exits_2(run):
    """AC-7: no --release and none in config.toml: exit 2, nothing cloned."""
    code, out = run("repos", "--kernels")
    assert code == 2, out
    assert "release" in out
    assert _rows(out) == {}
    assert _held(run.library) == set()


def test_ac7_a_release_the_remote_lacks_is_an_error_not_an_empty_list(run):
    """The error path of AC-7: an unknown release exits non-zero with a
    message and lists no kernel."""
    code, out = run("repos", "--kernels", "--release", "9.9")
    assert code != 0
    assert out.strip() and _rows(out) == {}
