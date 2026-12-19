"""Acceptance tests for the wording every Host shares (AC-1, AC-3).

AC-1: the exit 3 (``busy:``) rule of SKILL.md speaks of a conversation in any
AI tool, not of a Claude Code conversation; the rest of the rule is what it
was, SKILL.md stays within 24,000 bytes and names no Host Adapter.

AC-3: ``hosts/README.md`` gives a ``git grep`` command with a ``<name>``
placeholder. The command is taken from the document and run as written, in
the checkout when the tests run in one and otherwise in a new repository that
holds a copy of the tree, so the test does not depend on how the tree got
here. Nothing needs the network.
"""

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "bmc-spec" / "SKILL.md"
GUIDES = ROOT / "skills" / "bmc-spec" / "guides"
HOSTS_README = ROOT / "hosts" / "README.md"
AGY = ROOT / "hosts" / "agy" / "host.toml"
NOT_COPIED = (
    ".git",
    ".venv",
    "venv",
    ".revali",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "*.egg-info",
    "node_modules",
)
RULE_START = "- Exit 3 (`busy:`)"
# The rule as develop has it, without the parenthesis AC-1 rewrites.
RULE_AROUND_THE_PARENTHESIS = (
    "- Exit 3 (`busy:`) means another Session () is fetching, extracting or "
    "cloning the same thing. Run the same command once more with `--wait 300` "
    "before the subcommand; if it is 3 again, tell the user who holds the lock "
    "(copy the `busy:` line) and stop. Never read `extract.txt`, `tables.json` "
    "or a Code Tree directly to get around it: the files may be half-written."
)


def flat(text):
    return " ".join(text.split())


def busy_rule():
    """The exit 3 bullet of SKILL.md as one line."""
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    starts = [n for n, line in enumerate(lines) if line.startswith(RULE_START)]
    assert len(starts) == 1, starts
    rule = [lines[starts[0]]]
    for line in lines[starts[0] + 1 :]:
        if not line.startswith("  ") or not line.strip():
            break
        rule.append(line)
    return flat(" ".join(rule))


def adapters():
    return [
        tomllib.loads(path.read_text(encoding="utf-8"))
        for path in sorted(ROOT.glob("hosts/*/host.toml"))
    ]


def words_of(host):
    """The adapter's name and the word of its manifest's folder
    (``.antigravity-plugin`` gives ``antigravity``)."""
    folder = Path(host["manifest"]).parts[0].strip(".").removesuffix("-plugin")
    return {host["name"].lower(), folder.lower()}


def naming(words):
    """Matches any of ``words`` as a word, as ``git grep -i -w`` does."""
    either = "|".join(sorted(map(re.escape, words)))
    return re.compile(r"(?<![a-z0-9_])(" + either + r")(?![a-z0-9_])", re.I)


# ------------------------------------------------------------------ AC-1


def test_the_skill_text_drops_the_claude_code_conversation():
    texts = [SKILL, *sorted(GUIDES.glob("*.md"))]
    assert len(texts) > 1, "no guide found: the check would read SKILL.md alone"
    for path in texts:
        text = flat(path.read_text(encoding="utf-8"))
        assert "another Claude Code conversation" not in text, path.name
    # the new wording still fits, and brings no Host Adapter's name with it
    raw = SKILL.read_bytes()
    assert len(raw) <= 24_000, len(raw)
    skill = raw.decode("utf-8")
    assert not naming({"agy", "antigravity"}).search(skill)
    for host in adapters():
        assert not naming(words_of(host)).search(skill), host["name"]


def test_the_busy_rule_means_a_conversation_in_any_ai_tool():
    rule = busy_rule()
    inside = re.search(r"another Session \(([^()]*)\)", rule)
    assert inside, rule
    session = inside.group(1)
    assert "conversation" in session
    assert "any AI tool" in session
    assert "this machine" in session
    assert "WSL" in session and "sharing the Library" in session
    # no Host by name: the rule holds for each of them
    assert "Claude" not in session
    for host in adapters():
        assert not naming(words_of(host)).search(session), host["name"]
    # the rest of the rule is what it was
    emptied = re.sub(r"(another Session )\([^()]*\)", r"\1()", rule, count=1)
    assert emptied == RULE_AROUND_THE_PARENTHESIS


# ------------------------------------------------------------------ AC-3


def documented_search():
    """The ``git grep`` command ``hosts/README.md`` gives, as argv with
    ``<name>`` still in it."""
    text = flat(HOSTS_README.read_text(encoding="utf-8"))
    spans = re.findall(r"`(git grep [^`]*)`", text)
    assert len(spans) == 1, f"expected one git grep command, found {spans}"
    argv = spans[0].split()
    assert "<name>" in argv, spans[0]
    return argv


def git(args, cwd):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )


def work_tree(tmp_path):
    """A git work tree holding the repository's files: the checkout itself,
    or a new repository made of a copy where the tests do not run in one."""
    probe = git(["rev-parse", "--show-toplevel"], ROOT)
    top = probe.stdout.strip()
    if probe.returncode == 0 and top and Path(top).resolve() == ROOT:
        return ROOT
    dest = tmp_path / "checkout"
    patterns = shutil.ignore_patterns(*NOT_COPIED)
    target = dest.resolve()

    def ignore(directory, names):
        skipped = set(patterns(directory, names))
        here = Path(directory).resolve()
        for name in names:
            child = here / name
            if child == target or child in target.parents:
                skipped.add(name)  # a temp folder inside the repository
        return skipped

    shutil.copytree(ROOT, dest, ignore=ignore)
    for args in (["init", "-q"], ["add", "-A"]):
        done = git(args, dest)
        assert done.returncode == 0, done.stderr
    return dest


def test_the_hosts_readme_gives_a_search_instead_of_a_list():
    argv = documented_search()
    assert argv[:2] == ["git", "grep"]
    # the one mention a test checks is still named as such
    text = flat(HOSTS_README.read_text(encoding="utf-8"))
    assert "Install table" in text and "`tests/test_hosts.py`" in text


@pytest.mark.skipif(not AGY.is_file(), reason="the agy adapter is not in this tree")
def test_the_search_run_for_agy_finds_the_documents_that_name_it(tmp_path):
    argv = documented_search()  # before anything that may skip
    assert argv[0] == "git"
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    host = tomllib.loads(AGY.read_text(encoding="utf-8"))
    where = work_tree(tmp_path)
    search = [host["name"] if arg == "<name>" else arg for arg in argv[1:]]
    done = git(search, where)
    assert done.returncode == 0, done.stderr
    found = {line.split(":", 1)[0] for line in done.stdout.splitlines()}

    # the five places AC-3 names
    assert {
        "README.md",
        "docs/COMMANDS.md",
        "CONTRIBUTING.md",
        "CLAUDE.md",
        ".github/ISSUE_TEMPLATE/wrong-answer.yml",
    } <= found, sorted(found)

    # and no tracked file outside the adapter and the tests names it unseen,
    # whether by its name or by the word of its manifest's folder
    listed = git(["ls-files"], where)
    assert listed.returncode == 0, listed.stderr
    word = naming(words_of(host))
    owned = set(host["files"])
    missed = []
    for name in listed.stdout.splitlines():
        if name in owned or name.startswith("tests/"):
            continue
        path = where / name
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8", errors="replace")
        if word.search(text) and name not in found:
            missed.append(name)
    assert missed == []
