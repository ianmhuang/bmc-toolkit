"""README split (release 1.0.0 change, AC-5 to AC-8, and T124): the README
keeps the overview, one diagram, the install steps and a short
network-and-disk section; the details live in docs/."""

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
DOCS = ROOT / "docs"
HOW = DOCS / "HOW-IT-WORKS.md"

README_SECTIONS = [
    "How it works",
    "Install",
    "What the tool does on the network and on disk",
    "Further reading",
    "License",
]

ALIAS = "alias bmcspec='python skills/bmc-spec/scripts/bmcspec.py'"


def _headings(text: str) -> list[str]:
    return [ln[3:] for ln in text.splitlines() if ln.startswith("## ")]


def test_readme_keeps_only_the_overview_sections():
    """T124: five sections in this order, at most 130 lines."""
    text = README.read_text("utf-8")
    assert _headings(text) == README_SECTIONS
    assert len(text.splitlines()) <= 130
    # the moved sections are gone from the README
    moved = (
        "## Freshness Check",
        "## The Source Catalog",
        "`table` prints every table",
        "sequenceDiagram",
        "alias bmcspec=",
    )
    for gone in moved:
        assert gone not in text, gone


def test_readme_links_every_docs_file():
    text = README.read_text("utf-8")
    names = {p.name for p in DOCS.glob("*.md")} - {"golden-questions.md"}
    assert len(names) >= 6, names
    for name in names:
        assert f"[docs/{name}](docs/{name})" in text, name


def test_library_doc_holds_the_layout():
    """AC-6: docs/LIBRARY.md carries the on-disk format that left the README."""
    text = (DOCS / "LIBRARY.md").read_text("utf-8")
    for key in (
        "original.<pdf|zip>",
        "meta.json",
        "extract.txt",
        "outline.json",
        "linemap.json",
        "figures.json",
        "tables.json",
        "schemas/",
        "registries/",
        "code/<repo>/<commit>/",
        ".bmc-tree.json",
    ):
        assert key in text, key


def test_commands_doc_holds_the_command_details():
    """AC-6: docs/COMMANDS.md carries the per-command paragraphs, config.toml,
    the Freshness Check and the full network-and-disk list."""
    text = (DOCS / "COMMANDS.md").read_text("utf-8")
    for heading in (
        "## Reading commands",
        "## Freshness Check",
        "## What the tool does on the network and on disk",
    ):
        assert heading in text, heading
    for key in (
        "`find` searches",
        "`table` prints every table",
        "`schema` reads",
        "`registry` reads",
        "`clone` brings",
        "`prune` lists",
        "[library]",
        "freshness_days",
        "[code.checkouts]",
        "freshness.json",
        "reminded_at",
        "https://www.dmtf.org/standards/published_documents",
    ):
        assert key in text, key
    # the cross-reference that pointed at a README section now names the file
    assert "The Source Catalog below" not in text
    assert "[CATALOG.md](CATALOG.md)" in text


def test_catalog_doc_holds_the_source_catalog_section():
    """AC-6: docs/CATALOG.md is the maintainer's description of the catalog."""
    text = (DOCS / "CATALOG.md").read_text("utf-8")
    assert text.startswith("# The Source Catalog\n")
    for key in (
        "bmc_toolkit/spec/catalog.toml",
        "`searched_with`",
        "`listing`",
        "`refresh --write`",
        "`unlisted = true`",
        "docs/SUPPORT.md",
    ):
        assert key in text, key


def test_how_it_works_has_the_sequence_diagram():
    """AC-8: a Mermaid sequence diagram under "How a question is answered",
    naming the five participants and the commands in the order the skill
    runs them, and saying that a version can be asked for."""
    text = HOW.read_text("utf-8")
    start = text.index("## How a question is answered")
    section = text[start : text.index("\n## ", start + 1)]
    m = re.search(r"```mermaid\n(.*?)\n```", section, re.S)
    assert m, "no mermaid block"
    diagram = m.group(1)
    assert diagram.startswith("sequenceDiagram")
    for participant in (
        "actor User",
        "participant Claude",
        "participant CLI",
        "participant Lib",
        "participant Pub",
    ):
        assert participant in diagram, participant
    # Since the fewer round trips change the skill locates first; the CLI
    # fetches and extracts on its own, before the search, then page reads.
    messages = [ln for ln in diagram.splitlines() if "->>" in ln]
    assert "find DSP0236" in messages[1] and messages[1].startswith("    Claude->>CLI")
    commands = ["fetch DSP0236", "extract DSP0236", "find DSP0236", "page DSP0236"]
    positions = [
        next(i for i, ln in enumerate(messages) if re.search(rf":\s*{c}", ln))
        for c in commands
    ]
    assert positions == sorted(positions), positions
    assert "Claude->>CLI: fetch" not in diagram
    assert "--version" in diagram
    assert "cite:" in diagram
    assert "--version" in section[m.end() :]


def test_the_examples_use_the_alias_and_name_a_version():
    """AC-5: the examples define the alias once and show fetch --version."""
    text = (DOCS / "COMMANDS.md").read_text("utf-8")
    assert text.count(ALIAS) == 1
    assert "bmcspec fetch DSP0236 --version 1.2.0" in text
    assert "python skills/bmc-spec/scripts/bmcspec.py catalog" not in text


# -------------------------------------------------------------------- T124


def _section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def _flowcharts(path: Path) -> list[str]:
    return re.findall(r"```mermaid\n(flowchart.*?)\n```", path.read_text("utf-8"), re.S)


def test_the_readmes_diagram_leaves_out_notes_and_keeps_the_colours():
    (short,) = _flowcharts(README)
    (full,) = _flowcharts(HOW)
    assert "Notes" in full and "Notes" not in short and "notes" not in short

    def colours(text):
        return {ln.strip() for ln in text.splitlines() if "classDef" in ln}

    assert colours(short) and colours(short) < colours(full)


def test_the_readme_says_to_check_the_bytes():
    section = " ".join(_section(README.read_text("utf-8"), "How it works").split())
    assert "Check the bytes of a command line" in section
    assert "none was run against hardware or QEMU" in section


def _install_steps() -> dict[str, str]:
    install = _section(README.read_text("utf-8"), "Install")
    parts = re.split(r"^### (.+)$", install, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def test_each_host_has_numbered_install_steps():
    steps = _install_steps()
    rows = _section(README.read_text("utf-8"), "Install").splitlines()
    hosts = [ln.split("|")[1].strip() for ln in rows if ln.startswith("|")][2:]
    assert list(steps) == hosts
    for name, text in steps.items():
        numbers = re.findall(r"^(\d)\. ", text, re.M)
        assert numbers == [str(n + 1) for n in range(len(numbers))], name
        assert len(numbers) >= 2, name


def test_the_install_commands_are_those_of_the_details():
    marketplace = json.loads(
        (ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8")
    )
    steps = _install_steps()
    plugin = f"bmc-toolkit@{marketplace['name']}"
    assert f"`/plugin install {plugin}`" in steps["Claude Code"]
    assert f"claude plugin install {plugin}" in (DOCS / "INSTALL.md").read_text("utf-8")
    checked = 0
    for toml in sorted((ROOT / "hosts").glob("*/host.toml")):
        name = tomllib.loads(toml.read_text("utf-8"))["name"]
        details = (toml.parent / "README.md").read_text("utf-8").splitlines()
        (text,) = [t for h, t in steps.items() if re.search(rf"\b{name}\b", h, re.I)]
        for command in re.findall(r"^\d\. `([^`]+)`$", text, re.M):
            assert command in details, (name, command)
            checked += 1
    assert checked or not list((ROOT / "hosts").glob("*/host.toml"))


def test_each_package_has_its_reason_in_the_install_doc():
    """CONVENTIONS.md, Structure."""
    text = (DOCS / "INSTALL.md").read_text("utf-8")
    lines = (ROOT / "requirements.txt").read_text("utf-8").splitlines()
    names = [re.match(r"[\w-]+", ln).group(0) for ln in lines if ln and ln[0] != "#"]
    assert names
    for name in names:
        assert re.search(rf"^- `{name}`.*: \w", text, re.M), name


def test_the_readme_names_every_kind_of_thing_done_outside_the_library():
    """CONVENTIONS.md, Behaviour changes."""
    section = _section(
        README.read_text("utf-8"), "What the tool does on the network and on disk"
    )
    section = " ".join(section.split())
    for kind in (
        "Downloads only URLs listed in the Source Catalog",
        "Internet Archive",
        "reads publisher listings",
        "Writes only under the Library",
        "the plugin's own data directory",
        "`refresh --write`",
        "`git` as a subprocess",
        "`gh search code`",
        "`pip install`",
        "unless you turn Notes on",
    ):
        assert kind in section, kind


def _anchors(path: Path) -> set[str]:
    """The ids GitHub gives the headings of a Markdown file."""
    text = re.sub(r"^```.*?^```", "", path.read_text("utf-8"), flags=re.M | re.S)
    heads = re.findall(r"^#+ (.+)$", text, re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


@pytest.mark.parametrize(
    "path", [README, HOW, DOCS / "INSTALL.md"], ids=lambda p: p.name
)
def test_every_relative_link_leads_somewhere(path):
    links = re.findall(r"\]\(([^)\s]+)\)", path.read_text("utf-8"))
    links = [ln for ln in links if not ln.startswith("https://")]
    assert links
    for link in links:
        name, _, anchor = link.partition("#")
        target = (path.parent / name).resolve() if name else path
        # a copy without a Host Adapter keeps the lines that link it
        host = target.parent
        if host.parent == ROOT / "hosts" and not (host / "host.toml").is_file():
            continue
        assert target.is_file(), link
        if anchor:
            assert anchor in _anchors(target), link
