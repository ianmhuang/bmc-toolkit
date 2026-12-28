"""Review tests for T117.2, AC-1 to AC-5: ``clone REPO --path P`` checks out
more directories of a Code Tree besides the catalog's, records them apart in
``.bmc-tree.json``, refuses a path that is none, and ``code`` prints the
``clone ... --path`` command for a file the commit has outside the checkout.

Black box through ``main``; ``file://`` remotes only, no network.
"""

import json

import pytest

from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import commit, git, make_repo, make_scenario

META = ".bmc-tree.json"

KERNEL = {
    "Makefile": "all:\n",
    "net/mctp/af_mctp.c": "int af_mctp;\n",
    "drivers/usb/gadget/composite.c": "int usb_composite;\n",
    "drivers/usb/gadget/udc/core.c": "int udc_core;\n",
    "drivers/usb/host/ehci.c": "int ehci;\n",
    "drivers/spi/spi-aspeed.c": "int spi_aspeed;\n",
    "drivers/spi/spi-npcm.c": "int spi_npcm;\n",
    "drivers/peci/core.c": "int peci;\n",
}
# what the catalog's one directory gives: it, and the files of the top
BASE = {"Makefile", "net/mctp/af_mctp.c"}
GADGET = {"drivers/usb/gadget/composite.c", "drivers/usb/gadget/udc/core.c"}
SPI = {"drivers/spi/spi-aspeed.c", "drivers/spi/spi-npcm.c"}
RECIPE = "meta-phosphor/recipes-kernel/linux/linux-obmc_git.bb"

HOW = [(), ("--ref", "v1"), ("--release", "1.0")]
HOW_IDS = ["default", "ref", "release"]


def _build(root):
    kernel, _bare, _url = make_repo(root, "linux", KERNEL)
    first = git("rev-parse", "HEAD", cwd=kernel)
    git("tag", "v1", cwd=kernel)
    second = commit(kernel, {"Makefile": "all: later\n"}, "second")
    git("push", "-q", "origin", "main", "--tags", cwd=kernel)
    recipe = (
        'SRC_URI = "git://example.org/openbmc/linux;branch=dev;protocol=https"\n'
        f'SRCREV = "{first}"\n'
    )
    distro, _bare, _url = make_repo(root, "openbmc", {RECIPE: recipe})
    git("tag", "1.0", cwd=distro)
    git("push", "-q", "origin", "--tags", cwd=distro)
    make_repo(root, "plain", {"src/a.c": "int a;\n", "doc/b.txt": "b\n"})
    return [first, second]


class Lib:
    def __init__(self, tmp_path, capsys, commits):
        self.tmp_path, self.capsys = tmp_path, capsys
        self.first, self.second = commits
        self.root = tmp_path / "library"

    def catalog(self, sparse):
        entries = {
            "openbmc": 'sparse = ["/**/*.bb", "/**/*.inc"]',
            "linux": f"sparse = {sparse}",
            "plain": "",
        }
        text = MINI_CATALOG
        for name, more in entries.items():
            url = (self.tmp_path / f"{name}.git").as_uri()
            text += f'\n[[repos]]\nid = "{name}"\nurl = "{url}"\n'
            text += f'topics = ["x"]\n{more}\n'
        path = self.tmp_path / "catalog.toml"
        path.write_text(text, encoding="utf-8", newline="")
        return str(path)

    def run(self, *argv, sparse='["net/mctp"]'):
        code = main(["--catalog", self.catalog(sparse), *argv])
        return code, self.capsys.readouterr().out

    def tree(self, sha, repo="linux"):
        return self.root / "code" / repo / sha

    def trees(self, repo="linux"):
        held = self.root / "code" / repo
        if not held.is_dir():
            return []
        return sorted(p.parent.name for p in held.glob(f"*/{META}"))

    def meta_path(self, sha, repo="linux"):
        return self.tree(sha, repo) / META

    def meta(self, sha, repo="linux"):
        return json.loads(self.meta_path(sha, repo).read_text(encoding="utf-8"))

    def files(self, sha, repo="linux"):
        tree = self.tree(sha, repo)
        found = set()
        for path in tree.rglob("*"):
            rel = path.relative_to(tree)
            if path.is_file() and ".git" not in rel.parts and path.name != META:
                found.add(rel.as_posix())
        return found


@pytest.fixture
def lib(tmp_path, monkeypatch, capsys):
    commits = make_scenario(tmp_path, "review-pathadd", _build)
    made = Lib(tmp_path, capsys, commits)
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(made.root))
    return made


# ------------------------------------------------------------------- AC-1


@pytest.mark.parametrize("how", HOW, ids=HOW_IDS)
def test_ac1_path_is_checked_out_besides_the_catalogs_and_cited(lib, how):
    """AC-1: with or without --ref or --release, P comes besides the
    catalog's paths; grep and code cite its lines at the tree's commit."""
    sha = lib.first if how else lib.second
    code, out = lib.run("clone", "linux", *how, "--path", "drivers/usb/gadget")
    assert code == 0, out
    assert lib.trees() == [sha]
    assert lib.files(sha) == BASE | GADGET
    code, out = lib.run("grep", "linux", "usb_composite", *how)
    assert code == 0, out
    hit = f"linux@{sha[:7]} drivers/usb/gadget/composite.c:1 | int usb_composite;"
    assert hit in out.splitlines()
    code, out = lib.run("code", "linux", "drivers/usb/gadget/udc/core.c", *how)
    assert code == 0, out
    cite = next(line for line in out.splitlines() if line.startswith("cite: "))
    assert f"linux {sha[:7]}" in cite
    assert "drivers/usb/gadget/udc/core.c lines 1-1" in cite
    assert "int udc_core;" in out


def test_ac1_held_tree_gains_paths_in_place_with_its_commit(lib):
    """AC-1: a tree already held gains the paths in place, commit unchanged;
    --path is repeatable."""
    sha = lib.second
    assert lib.run("clone", "linux")[0] == 0
    assert lib.files(sha) == BASE
    fetched_at = lib.meta(sha)["fetched_at"]
    code, out = lib.run(
        "clone", "linux", "--path", "drivers/usb/gadget", "--path", "drivers/spi"
    )
    assert code == 0, out
    assert lib.trees() == [sha]
    assert git("rev-parse", "HEAD", cwd=lib.tree(sha)) == sha
    assert lib.meta(sha)["commit"] == sha
    assert lib.meta(sha)["fetched_at"] == fetched_at  # not cloned again
    assert lib.files(sha) == BASE | GADGET | SPI


def test_ac1_a_file_path_brings_its_directory(lib):
    """AC-1: 'A file path brings its directory': the file's sibling comes
    too, another directory does not."""
    argv = ["clone", "linux", "--ref", "v1", "--path", "drivers/spi/spi-aspeed.c"]
    code, out = lib.run(*argv)
    assert code == 0, out
    assert lib.files(lib.first) == BASE | SPI


# ------------------------------------------------------------------- AC-2


def test_ac2_added_paths_are_recorded_apart_and_stay_after_a_plain_clone(lib):
    """AC-2: `.bmc-tree.json` keeps the catalog's paths and the added ones
    apart; a later clone without --path leaves both and the files."""
    sha = lib.second
    assert lib.run("clone", "linux", "--path", "drivers/usb/gadget")[0] == 0
    meta = lib.meta(sha)
    assert meta["sparse"] == ["net/mctp"]
    assert meta["added"] == ["drivers/usb/gadget"]
    code, out = lib.run("clone", "linux")
    assert code == 0, out
    assert lib.trees() == [sha]
    assert lib.files(sha) == BASE | GADGET
    assert lib.meta(sha)["sparse"] == ["net/mctp"]
    assert lib.meta(sha)["added"] == ["drivers/usb/gadget"]


def test_ac2_added_paths_stay_when_the_catalogs_paths_change(lib):
    """AC-2: the catalog's own paths widen, then narrow; the tree follows
    the catalog and keeps what --path added."""
    sha = lib.second
    assert lib.run("clone", "linux", "--path", "drivers/usb/gadget")[0] == 0
    wider = '["net/mctp", "drivers/spi"]'
    code, out = lib.run("clone", "linux", sparse=wider)
    assert code == 0, out
    assert lib.files(sha) == BASE | SPI | GADGET
    assert sorted(lib.meta(sha)["sparse"]) == ["drivers/spi", "net/mctp"]
    assert lib.meta(sha)["added"] == ["drivers/usb/gadget"]
    code, out = lib.run("clone", "linux", sparse='["drivers/spi"]')
    assert code == 0, out
    assert lib.files(sha) == {"Makefile"} | SPI | GADGET
    assert lib.meta(sha)["sparse"] == ["drivers/spi"]
    assert lib.meta(sha)["added"] == ["drivers/usb/gadget"]


def test_ac2_the_note_of_a_changed_catalog_names_the_catalogs_old_paths(lib):
    """AC-2 (round 1, F4): the added paths are kept apart from the catalog's,
    so when an added directory contains the catalog's old one, the note about
    the catalog's change still names the catalog's old path, and the added
    directory stays."""
    sha = lib.second
    assert lib.run("clone", "linux", "--path", "net")[0] == 0
    assert lib.meta(sha)["sparse"] == ["net/mctp"]
    assert lib.meta(sha)["added"] == ["net"]
    code, out = lib.run("clone", "linux", sparse='["drivers/spi"]')
    assert code == 0, out
    notes = [line for line in out.splitlines() if line.startswith("note:")]
    assert any("(drivers/spi) instead of (net/mctp)" in note for note in notes), out
    assert lib.files(sha) == {"Makefile", "net/mctp/af_mctp.c"} | SPI
    assert lib.meta(sha)["sparse"] == ["drivers/spi"]
    assert lib.meta(sha)["added"] == ["net"]


def test_ac2_a_tree_written_before_the_change_reads_as_having_none(lib):
    """AC-2: a `.bmc-tree.json` without the added paths (what the version
    before wrote) reads as none added, and still takes a path."""
    sha = lib.second
    assert lib.run("clone", "linux")[0] == 0
    meta = lib.meta(sha)
    meta.pop("added", None)
    text = json.dumps(meta, sort_keys=True)
    lib.meta_path(sha).write_text(text, encoding="utf-8", newline="")
    (tree,) = code_mod.CodeLibrary(lib.root).trees("linux")
    assert tuple(tree.added) == ()
    code, out = lib.run("clone", "linux")
    assert code == 0, out
    assert lib.files(sha) == BASE
    code, out = lib.run("clone", "linux", "--path", "drivers/spi")
    assert code == 0, out
    assert lib.files(sha) == BASE | SPI
    assert lib.meta(sha)["added"] == ["drivers/spi"]


# ------------------------------------------------------------------- AC-3


@pytest.mark.parametrize(
    "bad",
    [
        "/etc/passwd",  # absolute
        "../outside",  # climbs out
        "net/../../outside",
        "drivers/*",  # globs
        "drivers/usb/gadget/*.c",
        "drivers/us?",
        "net/mctp/[a-z]*",
        "drivers/usb/nonesuch",  # the commit has no such directory
        "drivers/usb/gadget/absent.c",  # nor such a file
    ],
)
def test_ac3_a_path_that_cannot_be_added_exits_2_and_leaves_the_tree(lib, bad):
    """AC-3: exit 2, the message names the path, and the held tree's paths
    are as they were, also for the good path given beside it."""
    sha = lib.second
    assert lib.run("clone", "linux", "--path", "drivers/spi")[0] == 0
    files, meta = lib.files(sha), lib.meta(sha)
    assert files == BASE | SPI
    code, out = lib.run(
        "clone", "linux", "--path", "drivers/usb/gadget", "--path", bad
    )
    assert code == 2, out
    assert bad in out
    assert lib.trees() == [sha]
    assert lib.files(sha) == files
    assert lib.meta(sha) == meta


# ------------------------------------------------------------------- AC-4


def test_ac4_a_repository_held_whole_has_nothing_to_add(lib):
    """AC-4: a note that nothing is left to add, and the clone succeeds."""
    code, out = lib.run("clone", "plain", "--path", "src")
    assert code == 0, out
    notes = [line for line in out.splitlines() if line.startswith("note:")]
    assert any("nothing" in note and "add" in note for note in notes), out
    (sha,) = lib.trees("plain")
    assert lib.files(sha, "plain") == {"src/a.c", "doc/b.txt"}


def test_ac4_an_entry_held_by_patterns_refuses_a_path(lib):
    """AC-4: for an entry whose paths are patterns, --path exits 2 and says
    so."""
    code, out = lib.run("clone", "openbmc", "--path", "meta-phosphor")
    assert code == 2, out
    assert "pattern" in out
    assert lib.trees("openbmc") == []


# ------------------------------------------------------------------- AC-5


@pytest.mark.parametrize("how", HOW, ids=HOW_IDS)
def test_ac5_code_prints_the_clone_that_fetches_the_file(lib, how):
    """AC-5: a file the commit has outside the checkout: `code` says it is
    not checked out and prints a `clone ... --path` command carrying the
    --ref or --release given; running it makes the file readable in the
    same tree. A file the commit lacks keeps the message from before."""
    sha = lib.first if how else lib.second
    assert lib.run("clone", "linux", *how)[0] == 0
    argv = ["code", "linux", "drivers/usb/gadget/composite.c", *how]
    code, out = lib.run(*argv)
    assert code == 2, out
    assert "not checked out" in out
    line = next(line for line in out.splitlines() if "clone linux" in line)
    command = line[line.index("clone linux") :].split()
    assert "--path" in command
    if how:
        at = command.index(how[0])
        assert command[at + 1] == how[1]
    else:
        assert "--ref" not in command and "--release" not in command
    code, out = lib.run(*command)
    assert code == 0, out
    assert lib.trees() == [sha]
    code, out = lib.run(*argv)
    assert code == 0, out
    assert f"linux {sha[:7]}" in out.splitlines()[0]
    assert "int usb_composite;" in out
    code, out = lib.run("code", "linux", "drivers/usb/gadget/absent.c", *how)
    assert code == 2
    assert out.strip() == (
        f"drivers/usb/gadget/absent.c is not a file in linux {sha[:7]}"
    )


@pytest.mark.parametrize("how", HOW[1:], ids=HOW_IDS[1:])
def test_ac5_the_command_reaches_the_tree_code_read_without_a_flag(lib, how):
    """AC-5 (round 1, F1): the repository is held only under a --ref or a
    --release, and `code` without a flag reads that tree. The command it
    prints adds the path to the tree it read: no second tree appears, and
    the same `code` then cites the file at the same commit."""
    sha = lib.first
    assert lib.run("clone", "linux", *how)[0] == 0
    assert lib.trees() == [sha]
    argv = ["code", "linux", "drivers/usb/gadget/composite.c"]
    code, out = lib.run(*argv)
    assert code == 2, out
    assert "not checked out" in out
    line = next(line for line in out.splitlines() if "clone linux" in line)
    command = line[line.index("clone linux") :].split()
    assert "--path" in command
    code, out = lib.run(*command)
    assert code == 0, out
    assert lib.trees() == [sha]
    assert lib.files(sha) == BASE | GADGET
    code, out = lib.run(*argv)
    assert code == 0, out
    cite = next(line for line in out.splitlines() if line.startswith("cite: "))
    assert f"linux {sha[:7]}" in cite
    assert "int usb_composite;" in out


@pytest.mark.parametrize("path", ["Makefile", "net/mctp/af_mctp.c"])
def test_ac5_no_clone_command_for_a_file_of_a_directory_that_is_held(lib, path):
    """AC-5 (round 1, F2): the command is for a file outside the checkout.
    A file gone from a directory that is checked out (or from the top, which
    every checkout of directories holds) gets no `clone ... --path`: that
    command would add nothing."""
    sha = lib.second
    assert lib.run("clone", "linux")[0] == 0
    (lib.tree(sha) / path).unlink()
    code, out = lib.run("code", "linux", path)
    assert code == 2, out
    assert path in out
    assert "--path" not in out and "bmcspec clone" not in out
