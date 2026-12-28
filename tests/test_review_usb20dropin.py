"""Reviewer acceptance tests for T118: the USB 2.0 specification as the one
open document the tool does not download (AC-1 to AC-6).

Black-box: the shipped Source Catalog, the CLI with a client that records
what it is asked for and refuses it, and the Golden Questions as the tool
reads them. Nothing touches the network; the Library is under ``tmp_path``.
"""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import cli, support
from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.cli import main
from tests.conftest import PDF_BYTES

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"
SUPPORT = ROOT / "docs" / "SUPPORT.md"
PAGE = "https://www.usb.org/document-library/usb-20-specification"


class Refusing:
    """An HTTP client that records every URL and answers none."""

    def __init__(self):
        self.urls: list[str] = []

    def __call__(self, url):
        self.urls.append(url)
        raise OSError("no network in this test")


@pytest.fixture(scope="module")
def shipped():
    return load_catalog()


@pytest.fixture
def net(tmp_path, monkeypatch):
    """An empty Library and the refusing client behind the CLI."""
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "library"))
    client = Refusing()
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    return client


def _run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


# ---------------------------------------------------------------- AC-1


def test_ac1_the_catalog_lists_usb_2_0_open_and_manual_in_a_family_of_its_own(
    shipped,
):
    assert "usb" in shipped.families, sorted(shipped.families)
    assert shipped.families["usb"].publisher == "USB Implementers Forum"
    assert [d.id for d in shipped.documents if d.family == "usb"] == ["USB-2.0"]
    doc = shipped.get("USB-2.0")
    assert (doc.access, doc.fetch) == ("open", "manual")
    (ver,) = doc.versions
    assert (ver.version, ver.published, ver.type) == ("2.0", "2000-04-27", "pdf")
    assert ver.url == PAGE
    assert ver.access == "open"
    # the errata and ECNs of the ZIP are separate PDFs, not merged in
    limits = " ".join(doc.limits.lower().split())
    for word in ("errata", "ecn", "zip", "separate pdfs", "not merged"):
        assert word in limits, (word, doc.limits)


def test_ac1_catalog_prints_the_entry_with_the_publishers_page(net, capsys):
    code, out = _run(capsys, "catalog", "USB-2.0")
    assert code == 0, out
    lines = out.splitlines()
    assert "document: USB-2.0" in lines
    assert "family: usb (USB Implementers Forum)" in lines
    assert "access: open" in lines
    assert "fetch: manual" in lines
    assert "latest: 2.0" in lines
    rows = [ln.split("\t") for ln in lines if ln.startswith("\t")]
    assert rows == [["", "2.0", "2000-04-27", "pdf", "published", PAGE, "open"]]
    assert net.urls == []


# ---------------------------------------------------------------- AC-2

WITHOUT_A_COPY = [
    ["fetch", "USB-2.0"],
    ["fetch", "USB-2.0", "--version", "2.0"],
    ["find", "USB-2.0", "bulk transfer"],
    ["section", "USB-2.0", "5.8"],
    ["page", "USB-2.0", "81"],
    ["table", "USB-2.0", "--page", "290"],
]


@pytest.mark.parametrize("argv", WITHOUT_A_COPY, ids=lambda a: "_".join(a[:1] + a[2:]))
def test_ac2_without_a_copy_it_names_the_page_the_file_and_the_add_command(
    net, capsys, argv
):
    code, out = _run(capsys, *argv)
    assert code == 2, out
    # the page's address, whole
    assert PAGE in out.split(), out
    # which file of the ZIP the specification is
    assert "usb_20.pdf" in out and "ZIP" in out, out
    # the add command to run with that PDF
    add = [ln for ln in out.splitlines() if "bmcspec add " in ln]
    assert len(add) == 1, out
    assert "--document USB-2.0" in add[0] and "--version 2.0" in add[0]
    # and the network was left alone
    assert net.urls == []


@pytest.mark.parametrize(
    "argv",
    [a for a in WITHOUT_A_COPY if a[0] != "fetch"],
    ids=lambda a: a[0],
)
def test_ac2_an_offline_library_is_told_the_same_not_to_run_fetch(
    net, capsys, tmp_path, argv
):
    # round 2: `[library] offline = true` used to answer with the `fetch`
    # command, which downloads nothing of this document
    root = tmp_path / "library"
    root.mkdir()
    (root / "config.toml").write_text(
        "[library]\noffline = true\n", encoding="utf-8", newline=""
    )
    code, out = _run(capsys, *argv)
    assert code == 2, out
    assert PAGE in out.split(), out
    assert "usb_20.pdf" in out and "ZIP" in out, out
    add = [ln for ln in out.splitlines() if "bmcspec add " in ln]
    assert len(add) == 1, out
    assert "--document USB-2.0" in add[0] and "--version 2.0" in add[0]
    assert "bmcspec fetch" not in out, out
    assert net.urls == []


def test_ac2_a_registered_copy_is_held_not_refused(net, capsys, tmp_path):
    pdf = tmp_path / "usb_20.pdf"
    pdf.write_bytes(PDF_BYTES)
    code, out = _run(
        capsys, "add", str(pdf), "--document", "USB-2.0", "--version", "2.0"
    )
    assert code == 0, out
    assert "USB-2.0 2.0 as Drop-in" in out
    code, out = _run(capsys, "fetch", "USB-2.0", "--no-extract")
    assert code == 0, out
    assert any(ln.startswith("skipped USB-2.0 2.0") for ln in out.splitlines()), out
    assert "bmcspec add " not in out
    assert net.urls == []


# ---------------------------------------------------------------- AC-3


def test_ac3_check_lists_it_as_unchecked_manual_and_fetch_all_leaves_it_out(
    net, capsys, shipped
):
    _, out = _run(capsys, "check")
    prefix = "unchecked (manual): "
    (line,) = [ln for ln in out.splitlines() if ln.startswith(prefix)]
    listed = line[len(prefix) :].rsplit(" (never", 1)[0].split(", ")
    assert "USB-2.0 (open)" in listed, line
    # not on the line of the documents that only lack a publisher listing
    for other in [ln for ln in out.splitlines() if ln.startswith("unchecked: ")]:
        assert "USB-2.0" not in other

    net.urls.clear()
    _, out = _run(capsys, "fetch", "--all")
    assert "USB-2.0" not in out
    assert net.urls, "the other open documents were asked for"
    assert not any("usb-20-specification" in url for url in net.urls)
    # what --all takes is every open document the tool downloads: 132 (AC-5)
    (summary,) = [ln for ln in out.splitlines() if ln.startswith("summary: ")]
    taken = sum(int(n) for n in re.findall(r"\d+", summary))
    downloaded = [
        d for d in shipped.documents if d.access == "open" and d.fetch != "manual"
    ]
    assert taken == len(downloaded) == 132, summary


# ---------------------------------------------------------------- AC-4


def test_ac4_one_golden_question_verifies_it_and_the_support_table_says_pass(
    net, capsys, shipped
):
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    questions = verified.get("usb-2.0", [])
    assert len(questions) == 1, questions
    assert questions[0][1] == "2.0"
    # the question's row names where the answer is
    qid = questions[0][0]
    (row,) = [
        ln
        for ln in GOLDEN.read_text(encoding="utf-8").splitlines()
        if ln.startswith(f"| {qid} |")
    ]
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert cells[2] == "USB-2.0 2.0"
    assert "section 5.8.3" in cells[3] and "page 81" in cells[3]
    assert all("USB-2.0" in cmd for cmd in cells[4].split(","))

    code, out = _run(
        capsys, "catalog", "--table", "--by-family", "--golden", str(GOLDEN)
    )
    assert code == 0, out
    (generated,) = [ln for ln in out.splitlines() if ln.startswith("| `USB-2.0` ")]
    cells = [c.strip() for c in generated.strip("|").split("|")]
    assert cells[1:4] == ["open", "2.0", "PASS"]
    # docs/SUPPORT.md is that output: the row is in it as generated
    assert generated in SUPPORT.read_text(encoding="utf-8").splitlines()


# ---------------------------------------------------------------- AC-5


def test_ac5_the_catalog_counts_153_documents_39_families_133_open_132_downloaded(
    shipped,
):
    docs = shipped.documents
    open_docs = [d for d in docs if d.access == "open"]
    by_hand = [d.id for d in open_docs if d.fetch == "manual"]
    assert len(docs) == 153
    assert len({d.family for d in docs}) == 39
    assert len(open_docs) == 133
    assert by_hand == ["USB-2.0"]
    assert len(open_docs) - len(by_hand) == 132
    # the gated, member and NDA documents are the ones there were
    assert len(docs) - len(open_docs) == 20


# ---------------------------------------------------------------- AC-6


def test_ac6_usb_2_0_is_the_only_manual_document_that_is_open_or_has_a_url(shipped):
    manual = [d for d in shipped.documents if d.fetch == "manual"]
    assert len(manual) > 1
    excepted = [
        d.id
        for d in manual
        if d.access == "open" or any(v.url for v in d.versions)
    ]
    assert excepted == ["USB-2.0"]
    # so the rule the two loosened tests keep holds for every other one
    others = [d for d in manual if d.id != "USB-2.0"]
    assert all(d.access != "open" for d in others)
    assert all(v.url == "" for d in others for v in d.versions)
