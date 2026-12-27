"""Reviewer acceptance tests for T116: two PLDM white papers say which of
their entity types DSP0249 defines differently.

AC-1: the notes of DSP2054 say that the paper prints entity type 214 for a
      QSFP module, and that in DSP0249 214 is OSFP and 210 to 213 are the
      QSFP kinds (from 1.1.0 on: 1.0.0, which the catalog lists, reserves
      them).
AC-2: the notes of DSP2067 say that the paper prints entity type 144 for the
      DIMM (page 24, Tables 18 and 19, pages 44-45), and that in DSP0249 144
      is a network controller and a memory module is 66, as in the paper's
      own Table 2.
AC-3: find, section, page and table on the two papers print that text in
      their `note:` line; no other document's notes take such a sentence.

Black-box through `cli.main` on the shipped catalog and one synthetic PDF;
the scripted client keeps the network out. The facts are looked for as the
AC states them, not as one pinned sentence, so a rewording that keeps them
passes.
"""

import re

import pytest

from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import ok

NIC = "DSP2054"
CXL = "DSP2067"
WHITE_PAPERS = {"DSP2015", "DSP2037", NIC, "DSP2061", CXL}

# Per paper: what the notes say the paper prints, then what DSP0249 defines.
# Each entry is a regular expression searched in the notes with whitespace
# collapsed.
PAPER_SAYS = {
    NIC: [r"^entity type 214\b", r"\bQSFP module\b"],
    CXL: [
        r"^entity type 144\b",
        r"\bDIMM\b",
        r"\bpage 24\b",
        r"\bTables 18 and 19\b",
        r"\bpages 44-45\b",
    ],
}
DSP0249_SAYS = {
    NIC: [r"\b214 is OSFP\b", r"\bQSFP\b", r"\b210 to 213\b"],
    CXL: [
        r"\b144 is a network controller\b",
        r"\bmemory module is 66\b",
        r"\bTable 2\b",
    ],
}
# The value the paper prints: it is named once, as the paper's, and the
# sentence about it starts there.
PRINTED = {NIC: "entity type 214", CXL: "entity type 144"}


def flat(text):
    return " ".join(text.split())


def split_at_dsp0249(sentence_start, notes):
    """(what the paper prints, what DSP0249 defines): the notes from the
    sentence that names the printed value on, cut at the `in DSP0249` that
    follows it."""
    text = flat(notes)
    start = text.index(sentence_start)
    cut = text.index("in DSP0249", start)
    return text[start:cut], text[cut:]


def check_the_difference(doc_id, notes):
    """The notes hold the paper's value and DSP0249's, each on its side."""
    assert PRINTED[doc_id] in flat(notes), notes
    paper, spec = split_at_dsp0249(PRINTED[doc_id], notes)
    for pattern in PAPER_SAYS[doc_id]:
        assert re.search(pattern, paper), (pattern, notes)
    for pattern in DSP0249_SAYS[doc_id]:
        assert re.search(pattern, spec), (pattern, notes)
    # said once
    assert flat(notes).count(PRINTED[doc_id]) == 1, notes


def grid(x, top, widths, heights, cells):
    """A ruled table drawn the way Word draws it: thin filled rectangles as
    rules, one text per cell; `top` is the top edge in PDF points."""
    items = []
    total_w = sum(widths)
    total_h = sum(heights)
    xs = [x]
    for w in widths:
        xs.append(xs[-1] + w)
    ys = [top]
    for h in heights:
        ys.append(ys[-1] - h)
    for y in ys:
        items.append(("fill", x, y - 0.3, total_w, 0.6))
    for cx in xs:
        items.append(("fill", cx - 0.3, top - total_h, 0.6, total_h))
    for r, row in enumerate(cells):
        for c, cell in enumerate(row):
            items.append((xs[c] + 3, ys[r] - 11, cell))
    return items


def synthetic_pdf(tmp_path):
    """Page 1: a heading and a captioned ruled table of entity types.
    Page 2: prose only. Skips on an interpreter without the PDF packages."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    page1 = [
        (72, 760, "Paper Title"),
        (300, 40, "Page 1"),
        (72, 740, "5 Codes"),
        (72, 714, "Table 1 - Codes"),
    ]
    page1 += grid(
        72,
        700,
        [100, 80, 200],
        [16] * 3,
        [
            ["Part", "Code", "Meaning"],
            ["Board", "68", "add-in card"],
            ["Cable", "187", "cable"],
        ],
    )
    page1 += [(72, 640, "5.1 After the table")]
    page2 = [
        (72, 760, "Paper Title"),
        (300, 40, "Page 2"),
        (72, 700, "6 Nothing ruled here"),
    ]
    return pdfgen.write_pdf(
        tmp_path / "doc.pdf",
        [page1, page2],
        bookmarks=[
            (0, "5 Codes", 0),
            (1, "5.1 After the table", 0),
            (0, "6 Nothing ruled here", 1),
        ],
    ).read_bytes()


def shipped_run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


@pytest.fixture
def held(library, scripted, tmp_path, capsys):
    """Both papers in the Library, every version from the synthetic bytes."""
    pdf = synthetic_pdf(tmp_path)
    shipped = load_catalog()
    for doc_id in (NIC, CXL):
        for version in shipped.get(doc_id).versions:
            scripted.responses[version.url] = ok(pdf)
        code, out = shipped_run(capsys, "fetch", doc_id)
        assert code == 0, out
    return library


# ------------------------------------------------------------- AC-1, AC-2


@pytest.mark.parametrize("doc_id", [NIC, CXL], ids=["AC-1-DSP2054", "AC-2-DSP2067"])
def test_ac1_ac2_the_notes_give_the_papers_value_and_what_dsp0249_defines(doc_id):
    doc = load_catalog().get(doc_id)
    assert doc is not None
    # still a document whose notes the reading commands print
    assert doc.notes_when_reading is True
    check_the_difference(doc_id, doc.notes)
    # the sentence comes after what the notes said before, which stays
    text = flat(doc.notes)
    assert text.startswith("A DMTF white paper: "), text
    assert text.index("the definitions are in ") < text.index(PRINTED[doc_id])


def test_ac1_the_qsfp_kinds_are_said_from_the_version_that_defines_them():
    """Round 1, F1: the catalog offers DSP0249 1.0.0 too, which the author
    read and found to reserve 210 to 214. So what the notes say of DSP0249
    names the version it holds from, and does not read as true of 1.0.0."""
    versions = [v.version for v in load_catalog().get("DSP0249").versions]
    assert "1.0.0" in versions and "1.1.0" in versions
    paper, spec = split_at_dsp0249(PRINTED[NIC], load_catalog().get(NIC).notes)
    assert re.search(r"\bfrom 1\.1\.0\b", spec), spec
    assert re.search(r"\b1\.0\.0\b", spec), spec
    # the paper's side of the sentence names no DSP0249 version
    assert not re.search(r"\b1\.[01]\.0\b", paper), paper


@pytest.mark.parametrize("doc_id", [NIC, CXL])
def test_ac1_ac2_catalog_doc_prints_the_difference_on_its_notes_line(capsys, doc_id):
    code, out = shipped_run(capsys, "catalog", doc_id)
    assert code == 0, out
    (line,) = [ln for ln in out.splitlines() if ln.startswith("notes: ")]
    check_the_difference(doc_id, line[len("notes: ") :])


# ------------------------------------------------------------------ AC-3

READING = [
    ("find", "Codes"),
    ("find", "zzz-not-in-the-text"),
    ("section", "Codes"),
    ("page", "1"),
    ("page", "1", "--to", "2"),
    ("table", "--page", "1"),
]
READING_IDS = ["find", "find-no-hits", "section", "page", "page-range", "table"]


@pytest.mark.parametrize("doc_id", [NIC, CXL])
@pytest.mark.parametrize("argv", READING, ids=READING_IDS)
def test_ac3_a_reading_command_prints_the_difference_in_its_note_line(
    held, capsys, doc_id, argv
):
    code, out = shipped_run(capsys, argv[0], doc_id, *argv[1:])
    assert code == 0, out
    lines = out.splitlines()
    prefix = f"note: {doc_id}: "
    (note,) = [ln for ln in lines if ln.startswith(prefix)]
    # after the output of the command, as the notes were before this change
    assert lines[-1] == note
    assert len(lines) > 1, out
    # the whole of the document's notes, so the new sentence with them
    assert note == prefix + load_catalog().get(doc_id).notes
    check_the_difference(doc_id, note[len(prefix) :])
    # once in everything the command printed
    assert out.count(PRINTED[doc_id]) == 1, out


@pytest.mark.parametrize("doc_id", [NIC, CXL])
@pytest.mark.parametrize(
    "argv",
    [("page", "9"), ("table", "--page", "2"), ("find", "(", "--regex")],
    ids=["page-outside", "no-table", "bad-regex"],
)
def test_ac3_a_command_that_fails_prints_no_difference(held, capsys, doc_id, argv):
    # the sentence is printed when a command succeeds ...
    code, out = shipped_run(capsys, "section", doc_id, "Codes")
    assert code == 0, out
    assert PRINTED[doc_id] in out
    # ... and not when it fails
    code, out = shipped_run(capsys, argv[0], doc_id, *argv[1:])
    assert code != 0, out
    assert PRINTED[doc_id] not in out
    assert not any(ln.startswith(f"note: {doc_id}:") for ln in out.splitlines())


def test_ac3_no_other_document_takes_such_a_sentence():
    """Only the two papers say what entity type number they print; the three
    other white papers and every specification are left as they were."""
    shipped = load_catalog()
    numbered = {
        d.id for d in shipped.documents if re.search(r"entity type \d", flat(d.notes))
    }
    assert numbered == {NIC, CXL}
    for doc_id in sorted(WHITE_PAPERS - {NIC, CXL}):
        notes = flat(shipped.get(doc_id).notes)
        assert notes.startswith("A DMTF white paper: "), doc_id
        assert "the definitions are in " in notes, doc_id
        assert "prints" not in notes, (doc_id, notes)
    # the specification the two notes cite carries no such note itself
    assert "entity type" not in flat(shipped.get("DSP0249").notes)
