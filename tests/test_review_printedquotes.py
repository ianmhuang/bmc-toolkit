"""Review tests for T119, AC-2 to AC-4: the commands the helper prints for
the user to run.

AC-2: a value of ``--ref``, ``--release``, ``--path`` or ``--version`` that
holds ``,`` or ``@`` is printed in quotes, so that the command can be pasted
into PowerShell or sh and passes a Host's permission rule; a value without
such a character is printed as before.

AC-3: ``code`` on a file at the top of a repository held by file patterns
says that the commit has it, that it is not checked out and that the
repository is held by patterns; a repository held by directories keeps its
message.

AC-4: when ``code REPO PATH --ref NAME`` read a superseded Code Tree, the
``clone`` command it prints names that tree's full commit.

Black box through ``main``; ``file://`` remotes only, no network. The
printed command is split as sh splits it (``shlex``) and run again.
"""

import json
import shlex

import pytest

from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import git, make_repo, make_scenario

META = ".bmc-tree.json"

KERNEL = {
    "README": "kernel\n",
    "net/mctp/route.c": "int route;\n",
    "drivers/usb/gadget/composite.c": "int gadget;\n",
    "dts/vendor,board/a.dtsi": "/* comma */\n",
    "units/getty@tty/unit.conf": "# at sign\n",
    "docs/two words/x.txt": "space\n",
}
DISTRO = {
    "README.md": "distro\n",
    "meta-x/a.bb": 'A = "1"\n',
    "meta-x/notes.txt": "notes\n",
}
TAGS = ("v1", "rc,1", "rc@2")
GADGET = "drivers/usb/gadget/composite.c"

# An open document the tool does not download (as USB-2.0): `fetch` prints
# the `add` command with the version.
EXTRA = """
[[documents]]
id = "FREE"
family = "vendor"
title = "A free document inside an archive"
access = "open"
fetch = "manual"

[[documents.versions]]
version = "3.1"
url = "https://example.test/free-3.1"
type = "pdf"
published = "2021-05-05"
notes = "The page offers one archive; the document is free.pdf inside it."

[[documents.versions]]
version = "3.1,ecn@2"
url = "https://example.test/free-3.1-ecn"
type = "pdf"
published = "2022-05-05"
notes = "The page offers one archive; the document is free.pdf inside it."

[[documents.versions]]
version = "3.2 rev A"
url = "https://example.test/free-3.2"
type = "pdf"
published = "2023-05-05"
notes = "The page offers one archive; the document is free.pdf inside it."
"""


def _build(root):
    kernel, _bare, _url = make_repo(root, "linux", KERNEL)
    first = git("rev-parse", "HEAD", cwd=kernel)
    for tag in TAGS:
        git("tag", tag, cwd=kernel)
    git("push", "-q", "origin", "main", "--tags", cwd=kernel)
    make_repo(root, "openbmc", DISTRO)
    return [first]


class Lib:
    def __init__(self, tmp_path, capsys, first):
        self.tmp_path, self.capsys, self.first = tmp_path, capsys, first
        self.root = tmp_path / "library"
        entries = {
            "linux": 'sparse = ["net/mctp"]',
            "openbmc": 'sparse = ["/**/*.bb"]',
        }
        text = MINI_CATALOG + EXTRA
        for name, more in entries.items():
            url = (tmp_path / f"{name}.git").as_uri()
            text += f'\n[[repos]]\nid = "{name}"\nurl = "{url}"\n'
            text += f'topics = ["x"]\n{more}\n'
        self.catalog = tmp_path / "catalog.toml"
        self.catalog.write_text(text, encoding="utf-8", newline="")

    def run(self, *argv):
        code = main(["--catalog", str(self.catalog), *argv])
        return code, self.capsys.readouterr().out

    def tree(self, repo="linux"):
        (held,) = (self.root / "code" / repo).glob(f"*/{META}")
        return held.parent


@pytest.fixture
def lib(tmp_path, monkeypatch, capsys):
    (first,) = make_scenario(tmp_path, "review-printedquotes", _build)
    made = Lib(tmp_path, capsys, first)
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(made.root))
    return made


def printed(out):
    """The command after the last ``run: bmcspec ``: as printed, and as a
    shell splits it."""
    raw = out.strip().rpartition("run: bmcspec ")[2]
    return raw, shlex.split(raw)


def in_quotes(value):
    return (f'"{value}"', f"'{value}'")


# ------------------------------------------------------------------- AC-2


@pytest.mark.parametrize("value", ["a,b", "dev@next", "feature/a,b@c"])
@pytest.mark.parametrize("flag", ["--ref", "--release"])
def test_ac2_a_name_that_is_not_held_is_printed_in_quotes(lib, flag, value):
    """AC-2: `code linux README --ref a,b` with nothing held prints the
    `clone` to run with the name in quotes; develop prints it bare, which
    PowerShell splits at the comma."""
    code, out = lib.run("code", "linux", "README", flag, value)
    assert code == 2, out
    raw, words = printed(out)
    assert words == ["clone", "linux", flag, value]
    assert raw.endswith(tuple(f"{flag} {quoted}" for quoted in in_quotes(value)))


@pytest.mark.parametrize(
    ("flag", "value", "said"),
    [
        ("--ref", "v9", "linux is not held at v9"),
        ("--ref", "dev-6.6", "linux is not held at dev-6.6"),
        ("--ref", "feature/x_y", "linux is not held at feature/x_y"),
        ("--release", "2.18.0", "linux is not held at release 2.18.0"),
    ],
)
def test_ac2_a_plain_name_is_printed_as_before(lib, flag, value, said):
    """AC-2: a value without such a character is printed as today."""
    code, out = lib.run("code", "linux", "README", flag, value)
    assert code == 2
    assert out.strip() == f"{said}; run: bmcspec clone linux {flag} {value}"


@pytest.mark.parametrize(
    ("path", "directory", "text"),
    [
        ("dts/vendor,board/a.dtsi", "dts/vendor,board", "/* comma */"),
        ("units/getty@tty/unit.conf", "units/getty@tty", "# at sign"),
    ],
    ids=["comma", "at"],
)
def test_ac2_code_prints_the_directory_in_quotes(lib, path, directory, text):
    """AC-2: the directory of `--path` is in quotes when it holds `,` or
    `@`, and the command, split as a shell splits it, fetches the file."""
    assert lib.run("clone", "linux")[0] == 0
    code, out = lib.run("code", "linux", path)
    assert code == 2 and "not checked out" in out, out
    raw, words = printed(out)
    assert words == ["clone", "linux", "--path", directory]
    assert raw.endswith(tuple(f"--path {quoted}" for quoted in in_quotes(directory)))
    code, out = lib.run(*words)
    assert code == 0, out
    code, out = lib.run("code", "linux", path)
    assert code == 0 and text in out


def test_ac2_code_prints_a_plain_directory_and_one_with_a_space_as_before(lib):
    assert lib.run("clone", "linux")[0] == 0
    code, out = lib.run("code", "linux", GADGET)
    assert code == 2
    assert out.strip().endswith("run: bmcspec clone linux --path drivers/usb/gadget")
    code, out = lib.run("code", "linux", "docs/two words/x.txt")
    assert code == 2
    assert out.strip().endswith('run: bmcspec clone linux --path "docs/two words"')


@pytest.mark.parametrize("tag", ["rc,1", "rc@2"])
def test_ac2_code_prints_the_ref_in_quotes_beside_the_directory(lib, tag):
    """AC-2: `clone ... --ref R --path DIR`, with the ref the user gave and
    with the one the tree is held under when no flag was given."""
    assert lib.run("clone", "linux", "--ref", tag)[0] == 0
    wanted = ["clone", "linux", "--ref", tag, "--path", "drivers/usb/gadget"]
    quoted = tuple(f" --ref {q} --path drivers/usb/gadget" for q in in_quotes(tag))
    for argv in (["code", "linux", GADGET, "--ref", tag], ["code", "linux", GADGET]):
        code, out = lib.run(*argv)
        assert code == 2, out
        raw, words = printed(out)
        assert words == wanted
        assert raw.endswith(quoted), raw
    assert lib.run(*wanted)[0] == 0
    code, out = lib.run("code", "linux", GADGET, "--ref", tag)
    assert code == 0 and "int gadget;" in out


def test_ac2_fetch_prints_the_version_in_quotes(lib):
    """AC-2: `--version V` of the `add` command `fetch` prints for a
    document the tool does not download."""
    version = "3.1,ecn@2"
    code, out = lib.run("fetch", "FREE", "--version", version)
    assert code == 2, out
    last = out.strip().splitlines()[-1]
    start = "Then run: bmcspec add FILE --document FREE --version "
    assert last in tuple(start + quoted for quoted in in_quotes(version))
    words = shlex.split(last.partition("bmcspec ")[2])
    assert words == ["add", "FILE", "--document", "FREE", "--version", version]


@pytest.mark.parametrize(
    ("version", "shown"), [("3.1", "3.1"), ("3.2 rev A", '"3.2 rev A"')]
)
def test_ac2_fetch_prints_a_plain_version_as_before(lib, version, shown):
    code, out = lib.run("fetch", "FREE", "--version", version)
    assert code == 2, out
    last = out.strip().splitlines()[-1]
    assert last == f"Then run: bmcspec add FILE --document FREE --version {shown}"


# ------------------------------------------------------------------- AC-3


def test_ac3_a_top_level_file_of_a_repository_held_by_patterns(lib):
    """AC-3: `code openbmc README.md`: the commit has the file, the patterns
    leave it out. Develop says only that it is not a file in the tree."""
    assert lib.run("clone", "openbmc")[0] == 0
    tree = lib.tree("openbmc")
    assert (tree / "meta-x" / "a.bb").is_file()
    assert not (tree / "README.md").exists()
    code, out = lib.run("code", "openbmc", "README.md")
    assert code == 2
    assert out.startswith("README.md is not a file in openbmc ")
    assert "the commit has it" in out and "not checked out" in out
    assert "held by file patterns" in out
    assert "run:" not in out  # --path cannot add to a tree held by patterns


def test_ac3_a_file_the_commit_lacks_keeps_the_plain_message(lib):
    assert lib.run("clone", "openbmc")[0] == 0
    short = lib.tree("openbmc").name[:7]
    code, out = lib.run("code", "openbmc", "NOTHING.md")
    assert code == 2
    assert out.strip() == f"NOTHING.md is not a file in openbmc {short}"


def test_ac3_a_file_below_the_top_is_answered_as_before(lib):
    assert lib.run("clone", "openbmc")[0] == 0
    code, out = lib.run("code", "openbmc", "meta-x/notes.txt")
    assert code == 2
    assert "the commit has it" in out and "not checked out" in out
    assert "held by file patterns" in out and "run:" not in out


def test_ac3_a_repository_held_by_directories_keeps_its_message(lib):
    """AC-3: a checkout of directories holds the files at the top, so one
    missing there is not "not checked out"; the message is develop's."""
    assert lib.run("clone", "linux")[0] == 0
    tree = lib.tree()
    (tree / "README").unlink()
    code, out = lib.run("code", "linux", "README")
    assert code == 2
    assert out.strip() == f"README is not a file in linux {tree.name[:7]}"


# ------------------------------------------------------------------- AC-4


def test_ac4_a_superseded_tree_read_by_name_is_named_by_its_commit(lib):
    """AC-4: the tree `--ref v1` reads is superseded (a newer tree took the
    name, recorded as `superseded_by` in `.bmc-tree.json`), so
    `clone --ref v1` would reach the newer one. The printed command names
    the tree that was read by its full commit, and running it puts the file
    into that tree. Develop prints `--ref v1`."""
    assert lib.run("clone", "linux", "--ref", "v1")[0] == 0
    argv = ["code", "linux", GADGET, "--ref", "v1"]
    code, out = lib.run(*argv)
    assert code == 2
    current = ["clone", "linux", "--ref", "v1", "--path", "drivers/usb/gadget"]
    assert printed(out)[1] == current  # a current tree keeps its name

    meta_file = lib.tree() / META
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    assert meta["commit"] == lib.first
    meta["superseded_by"] = "f" * 40
    meta_file.write_text(json.dumps(meta), encoding="utf-8", newline="")

    code, out = lib.run(*argv)
    assert code == 2 and "not checked out" in out, out
    words = printed(out)[1]
    assert words == [
        "clone",
        "linux",
        "--ref",
        lib.first,
        "--path",
        "drivers/usb/gadget",
    ]
    assert len(lib.first) == 40
    code, out = lib.run(*words)
    assert code == 0, out
    code, out = lib.run(*argv)
    assert code == 0 and "int gadget;" in out
