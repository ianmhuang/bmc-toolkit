"""Acceptance tests for T97, the `guide` command (AC-4) and what it prints
for the Command workflow (AC-8).

Black-box: the command is run through ``cli.main`` and through the launcher
on a bare interpreter. On develop there is no `guide` command, so every test
here fails there.
"""

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from bmc_toolkit.spec import cli

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "bmc-spec"
GUIDES = SKILL_DIR / "guides"
LAUNCHER = SKILL_DIR / "scripts" / "bmcspec.py"

# the three kinds of work AC-5 and CONVENTIONS.md name
EXPECTED = {"code", "command", "helper"}

START = "<!-- command-workflow:start -->"
END = "<!-- command-workflow:end -->"


@pytest.fixture
def nothing_else(tmp_path, monkeypatch):
    """No Library on disk and no way to the network; neither may appear."""
    root = tmp_path / "no-library-here"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))

    def refuse(*_args, **_kwargs):
        raise AssertionError("guide went to the network")

    monkeypatch.setattr(cli, "CLIENT_FACTORY", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    yield root
    assert not root.exists(), "guide created a Library"


def run(capsys, *argv):
    capsys.readouterr()
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def files():
    return {path.stem: path for path in GUIDES.glob("*.md")}


# ------------------------------------------------------------- AC-4: NAME


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_guide_name_prints_that_guide_whole_and_exits_0(name, capsys, nothing_else):
    code, out, _ = run(capsys, "guide", name)
    assert code == 0
    assert out == (GUIDES / f"{name}.md").read_text("utf-8")
    assert out.strip(), "an empty guide helps nobody"


def test_the_three_guides_differ(capsys, nothing_else):
    printed = {name: run(capsys, "guide", name)[1] for name in sorted(EXPECTED)}
    assert len(set(printed.values())) == len(EXPECTED)


# ---------------------------------------------------------- AC-4: no name


def test_guide_without_a_name_lists_every_guide_one_line_each(capsys, nothing_else):
    code, out, _ = run(capsys, "guide")
    assert code == 0
    lines = out.splitlines()
    on_disk = files()
    assert EXPECTED <= set(on_disk)
    assert len(lines) == len(on_disk), lines
    listed = [line.split(None, 1) for line in lines]
    assert {parts[0] for parts in listed} == set(on_disk)
    for parts in listed:
        # the name alone would not tell a Session which guide to run
        assert len(parts) == 2 and parts[1].strip(), parts
    # a list, not the guides themselves
    assert len(out) < min(len(p.read_text("utf-8")) for p in on_disk.values())


def test_every_listed_name_is_one_the_command_prints(capsys, nothing_else):
    _, listing, _ = run(capsys, "guide")
    names = [line.split(None, 1)[0] for line in listing.splitlines()]
    assert names
    for name in names:
        code, out, _ = run(capsys, "guide", name)
        assert code == 0, name
        assert out == files()[name].read_text("utf-8"), name


# ------------------------------------------------------ AC-4: unknown name


@pytest.mark.parametrize(
    "name",
    ["nope", "skill", "SKILL.md", "../SKILL", "..", "code.md", "guides/code", ""],
)
def test_an_unknown_name_is_exit_2_and_lists_the_names(name, capsys, nothing_else):
    code, out, err = run(capsys, "guide", name)
    assert code == 2
    said = out + err
    for known in sorted(EXPECTED):
        assert known in said, (known, said)
    # nothing was printed in its place: neither a guide nor SKILL.md
    assert len(said.splitlines()) <= 3, said
    assert "allowed-tools" not in said
    assert "| Command | What it does |" not in said


# ----------------------------------- AC-4: no third-party package, any folder


def bare(tmp_path, *argv):
    env = dict(os.environ)
    # the directory a Host installs third-party packages into
    env.pop("BMC_TOOLKIT_DATA", None)
    env.pop("CLAUDE_PLUGIN_DATA", None)
    library = tmp_path / "no-library-here"
    env["BMC_SPEC_LIBRARY"] = str(library)
    # -S: site-packages is not on the path, so only the standard library and
    # the plugin itself can be imported
    done = subprocess.run(
        [sys.executable, "-S", str(LAUNCHER), *argv],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert not library.exists(), "guide created a Library"
    return done.returncode, done.stdout.decode("utf-8").replace("\r\n", "\n")


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_guide_runs_on_a_bare_interpreter_from_another_folder(name, tmp_path):
    code, out = bare(tmp_path, "guide", name)
    assert code == 0
    assert out == (GUIDES / f"{name}.md").read_text("utf-8")


def test_the_list_and_the_refusal_run_on_a_bare_interpreter_too(tmp_path):
    code, out = bare(tmp_path, "guide")
    assert code == 0
    assert {line.split(None, 1)[0] for line in out.splitlines()} == set(files())
    code, out = bare(tmp_path, "guide", "nope")
    assert code == 2  # the process's exit status, what a Session sees


# ------------------------------------------- AC-8: the block, as it is printed


def test_guide_command_prints_the_command_workflow_block_with_its_markers(
    capsys, nothing_else
):
    code, out, _ = run(capsys, "guide", "command")
    assert code == 0
    lines = out.splitlines()
    assert lines.count(START) == 1 and lines.count(END) == 1
    first, last = lines.index(START), lines.index(END)
    assert first < last
    assert lines[first + 1] == "## Command workflow (raw bytes)"
    # the four steps of the workflow are inside the markers
    block = lines[first + 1 : last]
    for step in ("1. ", "2. ", "3. ", "4. "):
        assert any(line.startswith(step) for line in block), step
    # and the other guides do not carry it
    for name in sorted(EXPECTED - {"command"}):
        _, other, _ = run(capsys, "guide", name)
        assert START not in other and END not in other, name
