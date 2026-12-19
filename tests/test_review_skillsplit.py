"""Acceptance tests for T97, SKILL.md and its guides as two layers
(AC-1, AC-2, AC-3, AC-5, AC-7, AC-8).

The files are read as a Session gets them: SKILL.md whole, a guide only when
the Session runs it. On develop SKILL.md is 48,773 bytes, holds the Command
workflow block and has no guides beside it, so every test here fails there.
"""

import argparse
import hashlib
import re
from pathlib import Path

from bmc_toolkit.spec import cli

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "bmc-spec"
SKILL = SKILL_DIR / "SKILL.md"
GUIDES = SKILL_DIR / "guides"

MAX_BYTES = 24_000  # AC-1
RULES_END = 16_000  # AC-3
# sha256 of develop's front matter, the text between the first two `---`, as
# tests/test_invocation_ncsi.py and tests/test_invocation_nvmemi.py pin it
FRONT_MATTER_SHA = "5026d6953854f5bcb258da8112ae273b191e0492c81dc93f978fb87c00051444"

EXPECTED = {"code", "command", "helper"}
START = "<!-- command-workflow:start -->"
END = "<!-- command-workflow:end -->"


def skill_bytes() -> bytes:
    # the bytes the repository holds: a CRLF checkout must not count twice
    return SKILL.read_bytes().replace(b"\r\n", b"\n")


def skill_body() -> str:
    text = SKILL.read_text("utf-8")
    assert text.startswith("---\n")
    _, closed, body = text[4:].partition("\n---\n")
    assert closed, "front matter is not closed"
    return body


def guides() -> dict[str, str]:
    found = {path.stem: path.read_text("utf-8") for path in GUIDES.glob("*.md")}
    assert EXPECTED <= set(found), sorted(found)
    return found


def flat(text: str) -> str:
    return " ".join(text.split())


def passages(body: str) -> list[str]:
    """Paragraphs and list items, each on one line."""
    return [flat(part) for part in re.split(r"\n[ \t]*\n|\n- ", body) if part.strip()]


def subcommands() -> list[str]:
    parser = cli.build_parser()
    action = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    return sorted(action.choices)


# ------------------------------------------------------------ AC-1, AC-2


def test_skill_md_fits_in_24000_bytes_with_develops_front_matter():
    raw = skill_bytes()
    assert len(raw) <= MAX_BYTES, len(raw)
    # shorter, and what triggers the skill is not touched
    front = raw.decode("utf-8").split("---")[1]
    assert hashlib.sha256(front.encode()).hexdigest() == FRONT_MATTER_SHA


# ------------------------------------------------------------------ AC-3


def section_span(raw: bytes, heading: bytes) -> tuple[int, int]:
    lines = raw.split(b"\n")
    assert lines.count(heading) == 1, heading
    start = raw.index(b"\n" + heading + b"\n") + 1
    following = raw.find(b"\n## ", start)
    end = len(raw) if following < 0 else following + 1
    return start, end


def test_the_answering_workflow_ends_within_the_first_16000_bytes():
    raw = skill_bytes()
    start, end = section_span(raw, b"## Answering workflow")
    assert end <= RULES_END, end
    section = raw[start:end]
    # the section is the workflow itself, steps and all, not a pointer to it
    for step in (b"\n1. ", b"\n2. ", b"\n3. ", b"\n7. "):
        assert step in section, step


def test_the_citation_rules_end_within_the_first_16000_bytes():
    raw = skill_bytes()
    start, end = section_span(raw, b"## Citation rules")
    assert end <= RULES_END, end
    section = raw[start:end]
    assert section.count(b"\n- ") >= 10, "the rules are a list of bullets"
    assert b"`cite:`" in section


# ------------------------------------------------------------------ AC-5


def test_skill_md_says_guide_code_comes_before_the_first_code_command():
    body = skill_body()
    told = [
        p
        for p in passages(body)
        if "`guide code`" in p
        and "before" in p
        and all(f"`{c}`" in p for c in ("repos", "clone", "grep", "code"))
    ]
    assert told, "no passage sends the Session to `guide code` before those calls"
    assert any("first" in p for p in told), told


def test_skill_md_says_guide_command_comes_before_bytes_and_pasted_output():
    body = skill_body()
    told = [
        p
        for p in passages(body)
        if "`guide command`" in p and "before" in p and "pasted tool output" in p
    ]
    assert told, "no passage sends the Session to `guide command` for pasted output"
    # the same passage covers writing a request, in whatever words
    assert any(re.search(r"bytes|command line|Invocation", p) for p in told), told


def test_the_pointers_survive_a_compaction():
    # what a Session needs in order to know a guide exists sits with the
    # rules that are kept: ahead of the answering workflow
    raw = skill_bytes()
    workflow, _ = section_span(raw, b"## Answering workflow")
    for name in sorted(EXPECTED):
        at = raw.find(f"`guide {name}`".encode())
        assert 0 <= at < workflow <= RULES_END, (name, at, workflow)


def test_every_guide_skill_md_names_exists_and_every_guide_is_named():
    named = set(re.findall(r"`guide ([a-z][a-z-]*)`", skill_body()))
    assert named, "SKILL.md names no guide"
    assert named == set(guides())


# ------------------------------------------------------------------ AC-7


def test_skill_md_still_names_every_cli_command_guide_included():
    commands = subcommands()
    assert "guide" in commands
    body = skill_body()
    for name in commands:
        assert f"`{name}" in body, f"SKILL.md does not name '{name}'"


def test_no_guide_names_another_guide():
    texts = guides()
    for name, text in texts.items():
        for other in texts:
            assert not re.search(rf"\bguide\s+{re.escape(other)}\b", text), (
                name,
                other,
            )
            assert f"{other}.md" not in text, (name, other)


def test_a_command_explained_in_skill_md_by_a_guide_has_its_row_there():
    # a one-line row of SKILL.md that says `(guide NAME)` promises the full
    # row in that guide
    body = skill_body()
    texts = guides()
    rows = [line for line in body.splitlines() if line.startswith("| `")]
    promised = 0
    for row in rows:
        sent = re.search(r"\(`guide ([a-z-]+)`\)", row)
        if not sent:
            continue
        guide = texts[sent.group(1)]
        cell = row.split(" | ")[0]
        for command in re.findall(r"`([a-z-]+)\b[^`]*`", cell):
            promised += 1
            assert re.search(rf"^\| `{command}\b", guide, re.M), (
                command,
                sent.group(1),
            )
    assert promised >= 5, promised


def test_a_command_a_printed_line_can_send_the_session_to_has_its_row_in_a_guide():
    # round 1, F4: SKILL.md says no question needs `extract`, except when a
    # printed line says to run it; the Session then needs the command's form,
    # and it reads the guides, not docs/COMMANDS.md
    assert "`extract`" in skill_body()
    holders = [
        name
        for name, text in guides().items()
        if re.search(r"^\| `extract DOC\b", text, re.M)
    ]
    assert len(holders) == 1, holders


# ------------------------------------------------------------------ AC-8


def test_the_command_workflow_block_is_in_the_command_guide_only():
    skill = SKILL.read_text("utf-8")
    assert START not in skill and END not in skill
    assert "## Command workflow" not in skill
    texts = guides()
    lines = texts["command"].splitlines()
    # each marker is one whole line, exactly once, so the block is still
    # removable in one cut
    assert lines.count(START) == 1 and lines.count(END) == 1
    first, last = lines.index(START), lines.index(END)
    assert first < last
    assert lines[first + 1] == "## Command workflow (raw bytes)"
    assert texts["command"].count(START) == 1 and texts["command"].count(END) == 1
    # cut out between blank lines, as it was in SKILL.md
    assert lines[first - 1] == "" and lines[last + 1] == ""
    for name, text in texts.items():
        if name != "command":
            assert START not in text and END not in text, name
            assert "## Command workflow" not in text, name
