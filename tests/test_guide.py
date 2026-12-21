"""The skill's text in two layers: SKILL.md, loaded whole on every use, and
the guides ``guide NAME`` prints when a question needs one."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import pytest

from bmc_toolkit.spec import cli, guide

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "bmc-spec"
SKILL = SKILL_DIR / "SKILL.md"
GUIDES = SKILL_DIR / "guides"
LAUNCHER = SKILL_DIR / "scripts" / "bmcspec.py"
NAMES = ["code", "command", "helper"]


@pytest.fixture
def no_library(tmp_path, monkeypatch):
    """A Library path that does not exist, and no way to the network."""
    root = tmp_path / "library"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))

    def refuse(*_args, **_kwargs):
        raise AssertionError("guide asked for the HTTP client")

    monkeypatch.setattr(cli, "CLIENT_FACTORY", refuse)
    yield root
    assert not root.exists()


def subcommands():
    parser = cli.build_parser()
    return next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    ).choices


# ------------------------------------------------------------------ the size


def test_skill_md_stays_small_enough_to_be_loaded_whole():
    raw = SKILL.read_bytes()
    assert b"\r" not in raw
    assert len(raw) <= 24_000, len(raw)


def test_the_answering_and_citation_rules_come_first():
    # an automatic compaction keeps the first 5,000 tokens of a skill
    raw = SKILL.read_bytes()
    for heading in (b"## Answering workflow", b"## Citation rules"):
        start = raw.index(b"\n" + heading + b"\n")
        end = raw.index(b"\n## ", start + 1)
        assert end <= 16_000, (heading, end)


# --------------------------------------------------------------- the command


@pytest.mark.parametrize("name", NAMES)
def test_guide_prints_the_file(name, capsys, no_library):
    assert cli.main(["guide", name]) == 0
    assert capsys.readouterr().out == (GUIDES / f"{name}.md").read_text("utf-8")


def test_a_guide_name_is_read_in_any_case(capsys, no_library):
    assert cli.main(["guide", "Code"]) == 0
    assert capsys.readouterr().out.startswith("# ")


def test_guide_without_a_name_lists_them(capsys, no_library):
    assert cli.main(["guide"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split("\t")[0] for line in lines] == NAMES
    for line in lines:
        name, title = line.split("\t")
        first = (GUIDES / f"{name}.md").read_text("utf-8").splitlines()[0]
        assert title and first == f"# {title}"


@pytest.mark.parametrize("name", ["nope", "", "../SKILL", "code.md"])
def test_an_unknown_guide_is_exit_2_and_lists_the_names(name, capsys, no_library):
    assert cli.main(["guide", name]) == 2
    out = capsys.readouterr().out
    assert out == f"unknown guide '{name}'; it is one of code, command, helper\n"


@pytest.mark.parametrize("argv", [["guide"], ["guide", "code"]])
def test_a_missing_guides_folder_is_said(argv, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(guide, "GUIDES_DIR", tmp_path / "guides")
    assert cli.main(argv) == 2
    assert capsys.readouterr().out == f"no guides found in {tmp_path / 'guides'}\n"


def test_guide_runs_on_a_bare_interpreter_from_any_folder(tmp_path):
    # -S: no site-packages, so no third-party package can be imported
    done = subprocess.run(
        [sys.executable, "-S", str(LAUNCHER), "guide", "command"],
        cwd=tmp_path,
        capture_output=True,
    )
    assert done.returncode == 0, done.stderr
    printed = done.stdout.replace(b"\r\n", b"\n")
    assert printed == (GUIDES / "command.md").read_bytes()


def test_the_list_is_the_folder():
    assert guide.names() == NAMES


# ----------------------------------------------------------- the two layers


def test_skill_md_says_when_to_run_each_guide():
    text = SKILL.read_text("utf-8").split("\n---\n", 1)[1]
    opening = text[: text.index("\n## ")]
    bullets = [" ".join(b.split()) for b in re.split(r"\n- ", opening)[1:]]
    when = {re.match(r"`guide (\w+)`", b).group(1): b for b in bullets}
    assert sorted(when) == NAMES
    for command in ("`repos`", "`clone`", "`grep`", "`code`"):
        assert command in when["code"]
    assert "before the first" in when["code"]
    assert "before writing the bytes or the command line" in when["command"]
    assert "before explaining pasted tool output" in when["command"]


def test_every_command_has_its_full_row_in_one_guide():
    """SKILL.md names every command (test_smoke); the row with its options is
    in a guide, except for what only a maintainer or the Notes add-on runs."""
    guides = {n: (GUIDES / f"{n}.md").read_text("utf-8") for n in NAMES}
    elsewhere = {"refresh", "recall", "notes", "guide"}
    for command in subcommands():
        holders = [n for n in NAMES if re.search(rf"^\| `{command}\b", guides[n], re.M)]
        assert len(holders) == (command not in elsewhere), (command, holders)
    # maintenance, but a printed line can tell a Session to run it
    assert "| `extract DOC [--version V] [--force]` |" in guides["helper"]
    commands_doc = (ROOT / "docs" / "COMMANDS.md").read_text("utf-8")
    for command in sorted(elsewhere):
        assert f"`{command}" in commands_doc, command


@pytest.mark.parametrize("name", NAMES)
def test_no_guide_sends_the_reader_to_another(name):
    text = (GUIDES / f"{name}.md").read_text("utf-8")
    assert not re.search(r"\bguides?\b[ /](code|command|helper)\b", text)
    for other in NAMES:
        assert f"{other}.md" not in text


@pytest.mark.parametrize("name", NAMES)
def test_a_guide_holds_no_variable_only_skill_md_gets_expanded(name):
    # the Host fills in ${CLAUDE_SKILL_DIR} in SKILL.md, not in what a command
    # prints
    raw = (GUIDES / f"{name}.md").read_bytes()
    assert b"${" not in raw and b"\r" not in raw


# ------------------------------------------------------- wording every Host shares


def test_the_busy_rule_means_a_conversation_in_any_tool():
    texts = {
        p.name: " ".join(p.read_text("utf-8").split()) for p in GUIDES.glob("*.md")
    }
    texts["SKILL.md"] = " ".join(SKILL.read_text("utf-8").split())
    assert len(texts) == len(NAMES) + 1
    for name, text in texts.items():
        assert "another Claude Code conversation" not in text, name
    rule = texts["SKILL.md"].split("- Exit 3 (`busy:`) means ", 1)[1].split(" - ", 1)[0]
    rule = rule.split(" ## ", 1)[0]
    assert rule.startswith(
        "another Session (another conversation on this machine, in any AI tool, "
        "or one in WSL sharing the Library) is fetching, extracting or cloning"
    )
    for kept in ("`--wait 300`", "copy the `busy:` line", "Never read `extract.txt`"):
        assert kept in rule, kept
