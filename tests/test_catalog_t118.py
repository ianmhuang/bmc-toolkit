"""The USB 2.0 specification: an open document the tool does not download,
because the publisher offers its PDF inside a ZIP. The shipped entry, what
``fetch`` and the reading commands print while no copy is held, and the
documents that count it. No network."""

from pathlib import Path

import pytest

from bmc_toolkit.spec import fetch as F
from bmc_toolkit.spec import support
from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.cli import main
from bmc_toolkit.spec.library import Library

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"
PAGE = "https://www.usb.org/document-library/usb-20-specification"
ADD = "bmcspec add FILE --document USB-2.0 --version 2.0"

READING = [
    ["find", "USB-2.0", "bulk"],
    ["section", "USB-2.0", "5.8"],
    ["page", "USB-2.0", "81"],
    ["table", "USB-2.0", "--page", "290"],
]


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """An empty Library, and a client factory that fails when it is used."""
    root = tmp_path / "library"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))

    def no_client():
        raise AssertionError("the network was asked for")

    monkeypatch.setattr("bmc_toolkit.spec.cli.CLIENT_FACTORY", no_client)
    return root


def _run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


# ---------------------------------------------------------------- AC-1


def test_the_entry():
    cat = load_catalog()
    family = cat.families["usb"]
    assert (family.title, family.publisher) == (
        "Universal Serial Bus",
        "USB Implementers Forum",
    )
    assert [d.id for d in cat.by_family("usb")] == ["USB-2.0"]
    doc = cat.get("usb-2.0")
    assert (doc.access, doc.fetch, doc.listing) == ("open", "manual", "")
    (ver,) = doc.versions
    assert (ver.version, ver.published, ver.type) == ("2.0", "2000-04-27", "pdf")
    assert ver.url == PAGE
    assert ver.open and doc.latest() is ver
    assert "errata and ECNs" in doc.limits
    assert "are separate PDFs and are not merged into it" in doc.limits


def test_it_is_the_only_open_manual_document():
    docs = load_catalog().documents
    odd = [d.id for d in docs if d.fetch == "manual" and d.access == "open"]
    assert odd == ["USB-2.0"]


# ---------------------------------------------------------------- AC-2


@pytest.mark.parametrize(
    "argv",
    [["fetch", "USB-2.0"], ["fetch", "USB-2.0", "--force"], *READING],
    ids=lambda a: "-".join(w.strip("-") for w in a if w != "USB-2.0"),
)
def test_without_a_copy_it_says_where_to_get_it_and_which_file(lib, capsys, argv):
    code, out = _run(capsys, *argv)
    assert code == 2
    assert out.splitlines() == [
        "USB-2.0 2.0 is free, but the tool does not download it.",
        f"Open in a browser: {PAGE}",
        "The page offers one ZIP; the specification is usb_20.pdf inside it: "
        "take that file out and register it with add.",
        f"Then run: {ADD}",
    ]
    # refused before anything is written
    assert not lib.exists()


@pytest.mark.parametrize("argv", READING, ids=lambda a: a[0])
def test_an_offline_library_gets_the_same_instruction(lib, capsys, argv):
    lib.mkdir()
    (lib / "config.toml").write_text("[library]\noffline = true\n", "utf-8")
    code, out = _run(capsys, *argv)
    assert code == 2
    assert f"Open in a browser: {PAGE}" in out
    assert out.splitlines()[-1] == f"Then run: {ADD}"
    assert "bmcspec fetch" not in out


def test_an_offline_library_says_the_same_of_a_gated_version(lib, capsys):
    lib.mkdir()
    (lib / "config.toml").write_text("[library]\noffline = true\n", "utf-8")
    code, out = _run(capsys, "page", "PMBUS-II", "1")
    assert code == 2
    assert out.startswith("PMBUS-II 1.5 is gated: the tool does not download it.")
    assert "config.toml: offline" not in out


def test_a_registered_copy_is_skipped_not_refused(lib, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr("bmc_toolkit.spec.cli.CLIENT_FACTORY", lambda: None)
    pdf = tmp_path / "usb_20.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    code, out = _run(
        capsys, "add", str(pdf), "--document", "USB-2.0", "--version", "2.0"
    )
    assert code == 0, out
    code, out = _run(capsys, "fetch", "USB-2.0", "--no-extract")
    assert code == 0, out
    assert "skipped USB-2.0 2.0: already in Library" in out


MANUAL_TOML = """schema_version = 1

[families.x]
title = "X"
publisher = "X"

[[documents]]
id = "FREE"
family = "x"
title = "Free, by hand"
access = "open"
fetch = "manual"

[[documents.versions]]
version = "1.0 rev 2"
url = "https://example.test/free"
type = "pdf"
published = "2020-01-01"

[[documents]]
id = "FREE-NO-URL"
family = "x"
title = "Free, no page"
access = "open"
fetch = "manual"

[[documents.versions]]
version = "1.0"
url = ""
type = "pdf"
published = "2020-01-01"

[[documents]]
id = "DIRECT"
family = "x"
title = "Downloaded"
access = "open"
fetch = "direct"

[[documents.versions]]
version = "1.0"
url = "https://example.test/direct.pdf"
type = "pdf"
published = "2020-01-01"
notes = "A note of the version."
"""


def test_the_instruction_of_other_documents_stays_as_it_was(tmp_path):
    path = tmp_path / "catalog.toml"
    path.write_text(MANUAL_TOML, encoding="utf-8", newline="")
    cat = load_catalog(path)
    library = Library(tmp_path / "lib")

    def text(doc_id):
        doc = cat.get(doc_id)
        return F.manual_instruction(library, doc, doc.latest()).splitlines()

    # a download that failed: the save path, and no version notes
    save = library.version_dir("x", "DIRECT", "1.0") / "original.pdf"
    assert text("DIRECT") == [
        "Open in a browser: https://example.test/direct.pdf",
        f"Save it as: {save}",
        "Then run: bmcspec scan",
    ]
    # nothing to open: the save path too
    assert text("FREE-NO-URL")[0] == "Obtain 'Free, no page' version 1.0 from x."
    # no notes, a version with spaces
    assert text("FREE") == [
        "Open in a browser: https://example.test/free",
        'Then run: bmcspec add FILE --document FREE --version "1.0 rev 2"',
    ]


# ---------------------------------------------------------------- AC-3


def test_fetch_all_leaves_it_out(lib, capsys, monkeypatch):
    asked = []

    def fetched(args, library, doc, ver, client, force=None):
        asked.append(doc.id)
        return F.Outcome("skipped", doc.id, ver.version, "library", "held")

    monkeypatch.setattr("bmc_toolkit.spec.cli.CLIENT_FACTORY", lambda: None)
    monkeypatch.setattr("bmc_toolkit.spec.cli._fetch_locked", fetched)
    code, out = _run(capsys, "fetch", "--all")
    assert code == 0, out
    assert len(asked) == 132
    assert "USB-2.0" not in asked and "USB-2.0" not in out


def test_check_lists_it_among_those_nobody_can_check(lib, capsys, monkeypatch):
    def refused(url):
        raise OSError("no network in this test")

    monkeypatch.setattr("bmc_toolkit.spec.cli.CLIENT_FACTORY", lambda: refused)
    _, out = _run(capsys, "check")
    (line,) = [ln for ln in out.splitlines() if ln.startswith("unchecked (manual): ")]
    assert "USB-2.0 (open)" in line.split(": ", 1)[1].split(" (never")[0].split(", ")
    (other,) = [ln for ln in out.splitlines() if ln.startswith("unchecked: ")]
    assert "USB-2.0" not in other


# ---------------------------------------------------------------- AC-4, AC-5


def test_its_question_verifies_it_and_support_shows_it():
    cat = load_catalog()
    verified, problems = support.read_golden(GOLDEN, cat)
    assert problems == []
    assert verified["usb-2.0"] == [("G142", "2.0")]
    (row,) = [
        ln for ln in GOLDEN.read_text("utf-8").splitlines() if ln.startswith("| G142 |")
    ]
    assert "section 5.8.3, page 81: 8, 16, 32 or 64 bytes at full speed" in row
    assert "512 bytes at high speed" in row
    lines = (ROOT / "docs" / "SUPPORT.md").read_text("utf-8").splitlines()
    doc = cat.get("USB-2.0")
    assert f"| `USB-2.0` {doc.title} | open | 2.0 | PASS | {doc.limits} |" in lines


def test_the_documents_say_the_tool_does_not_download_it():
    docs = load_catalog().documents
    assert sum(d.access == "open" and d.fetch != "manual" for d in docs) == 132
    for name in ("README.md", "docs/SUPPORT.md", "docs/CATALOG.md", "docs/COMMANDS.md"):
        text = " ".join((ROOT / name).read_text("utf-8").split())
        assert "`USB-2.0`" in text, name
    readme = " ".join((ROOT / "README.md").read_text("utf-8").split())
    assert "downloaded by the tool (`USB-2.0` by you: it comes in a ZIP)" in readme
