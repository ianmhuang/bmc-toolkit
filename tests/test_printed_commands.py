"""T119: the ``clone`` commands the helper prints: values in quotes when a
shell or a permission rule needs them, and the tree that was read by its
commit when a newer one took its name. ``file://`` remotes only."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from bmc_toolkit.spec import cli
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec import fetch as fetch_mod
from tests.test_code import make_repo, make_scenario
from tests.test_kernel_paths import world  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------- AC-2


def test_both_kinds_of_quote_leave_the_value_in_double_quotes():
    assert fetch_mod.shell_quote("a'b,c") == '"a\'b,c"'
    assert fetch_mod.shell_quote("2.0 rev 1.1") == '"2.0 rev 1.1"'
    assert fetch_mod.shell_quote("v1.2") == "v1.2"


def test_code_quotes_the_ref_and_the_directory(world, monkeypatch):  # noqa: F811
    args = SimpleNamespace(ref="feature/a,b", release=None, path="x/f.c")
    name = code_mod.Provenance("ref", "feature/a,b")
    tree = code_mod.Tree("linux", "", "a" * 40, world.root, name, sparse=("net",))
    monkeypatch.setattr(code_mod, "left_out", lambda tree, path: "dts/a@b")
    said = cli._not_checked_out(args, tree, SimpleNamespace(id="linux"))
    assert said.endswith('clone linux --ref "feature/a,b" --path "dts/a@b"')
    args.ref = None
    said = cli._not_checked_out(args, tree, SimpleNamespace(id="linux"))
    assert said.endswith('clone linux --ref "feature/a,b" --path "dts/a@b"')


@pytest.mark.parametrize("flag", ["--ref", "--release"])
def test_a_tree_not_held_names_the_clone_with_quotes(world, flag):  # noqa: F811
    code, out = world.run("code", "linux", "README", flag, "a,b")
    assert code == 2
    assert out.strip().endswith(f'run: bmcspec clone linux {flag} "a,b"')


# ------------------------------------------------------------------- AC-3


def _build_layers(root):
    files = {"meta-x/a.bb": "A\n", "README.md": "R\n"}
    return make_repo(root, "openbmc", files)[2]


def test_a_top_level_file_of_a_pattern_tree_is_not_checked_out(world):  # noqa: F811
    layers = world.root.parent / "p"
    url = make_scenario(layers, "printed-commands-layers", _build_layers)
    code_mod.CodeLibrary(world.root).clone(
        "openbmc", url, code_mod.Provenance("default", ""), sparse=("/**/*.bb",)
    )
    code, out = world.run("code", "openbmc", "README.md")
    assert code == 2
    assert "the commit has it, but it is not checked out" in out
    assert "file patterns" in out and "run:" not in out
    code, out = world.run("code", "openbmc", "NOTHING.md")
    assert code == 2 and "not checked out" not in out


# ------------------------------------------------------------------- AC-4


def test_code_at_a_ref_names_a_superseded_tree_by_its_commit(world):  # noqa: F811
    world.run("clone", "linux", "--ref", "v1")
    library = code_mod.CodeLibrary(world.root)
    tree = library.trees("linux")[0]
    argv = ["code", "linux", "drivers/usb/gadget/composite.c", "--ref", "v1"]
    assert "clone linux --ref v1 --path" in world.run(*argv)[1]
    tree.superseded_by = "f" * 40
    library.write_tree(tree)
    command = world.run(*argv)[1].strip().rpartition("run: bmcspec ")[2].split()
    assert command[:4] == ["clone", "linux", "--ref", world.commits[0]]
    assert world.run(*command)[0] == 0
    assert world.run(*argv)[0] == 0


# ------------------------------------------------------------------- AC-6


def test_the_skill_text_names_the_open_manual_document():
    skill = ROOT / "skills" / "bmc-spec"
    text = (skill / "SKILL.md").read_text("utf-8")
    tier = text[text.index("- **Access Tier**") :].split("\n- **", 1)[0]
    assert "`USB-2.0`" in tier and "`add`" in tier and "`manual`" in tier
    row = next(
        line
        for line in (skill / "guides" / "helper.md").read_text("utf-8").splitlines()
        if line.startswith("| `fetch DOC")
    )
    assert "`USB-2.0`" in row and "`add`" in row
