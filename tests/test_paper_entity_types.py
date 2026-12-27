"""DSP2054 and DSP2067 print entity types that DSP0249 defines otherwise
(214 for a QSFP module, 144 for a DIMM): their notes and Golden Questions say
so, and the reading commands print the notes. Shipped files and synthetic
PDFs, no network."""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import ok

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"

# What the notes say of the paper, then of DSP0249.
SAID = {
    "DSP2054": (
        "prints entity type 214 for a QSFP module",
        "in DSP0249 214 is OSFP and the QSFP kinds are 210 to 213 "
        "(from 1.1.0 on; 1.0.0 reserves these values)",
    ),
    "DSP2067": (
        "prints entity type 144 for the DIMM on page 24 and in Tables 18 and 19 "
        "(pages 44-45)",
        "in DSP0249 144 is a network controller and a memory module is 66, "
        "as in the paper's own Table 2",
    ),
}


@pytest.mark.parametrize("doc_id", list(SAID))
def test_the_notes_say_which_entity_type_differs(doc_id):
    notes = load_catalog().get(doc_id).notes
    for words in SAID[doc_id]:
        assert words in notes


def test_no_other_document_names_an_entity_type():
    documents = load_catalog().documents
    named = {d.id for d in documents if re.search(r"entity type \d", d.notes)}
    assert named == set(SAID)


@pytest.mark.parametrize("doc_id", list(SAID))
@pytest.mark.parametrize(
    "argv",
    [("find", "entity"), ("section", "Scope"), ("page", "1"), ("table", "--page", "1")],
    ids=["find", "section", "page", "table"],
)
def test_reading_the_paper_prints_the_difference(
    library, scripted, tmp_path, capsys, doc_id, argv
):
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    page = [(72, 740, "1 Scope"), (72, 700, "Table 1 - Entity types")]
    page += [("line", 72, y, 272, y) for y in (680, 660, 640)]
    page += [("line", x, 640, x, 680) for x in (72, 172, 272)]
    page += [(80, 666, "Part"), (180, 666, "Type"), (80, 646, "NIC"), (180, 646, "68")]
    pdf = pdfgen.write_pdf(tmp_path / "doc.pdf", [page], [(0, "1 Scope", 0)])
    scripted.responses[load_catalog().get(doc_id).latest().url] = ok(pdf.read_bytes())
    code = main([argv[0], doc_id, *argv[1:]])
    out = capsys.readouterr().out
    assert code == 0, out
    (note,) = [ln for ln in out.splitlines() if ln.startswith(f"note: {doc_id}: ")]
    for words in SAID[doc_id]:
        assert words in note


@pytest.mark.parametrize(
    ("qid", "kept", "added"),
    [
        (
            "G139",
            "connector 185, cable 187, QSFP module 214, Ethernet port 300",
            "in DSP0249 1.4.0 (page 35) 214 is OSFP and the QSFP kinds are 210 to 213",
        ),
        (
            "G141",
            "its example PDRs (Tables 18 and 19, pages 44-45) print 144",
            "in DSP0249 1.4.0 (pages 32 and 34) is a network controller, "
            "a memory module being 66",
        ),
    ],
    ids=["G139", "G141"],
)
def test_the_golden_answer_keeps_the_papers_value_and_adds_dsp0249s(qid, kept, added):
    lines = GOLDEN.read_text("utf-8").splitlines()
    (row,) = [ln for ln in lines if ln.startswith(f"| {qid} |")]
    answer = row.split(" | ")[3]
    assert kept in answer
    assert added in answer


def test_catalog_md_names_the_commands_that_print_the_notes():
    text = " ".join((ROOT / "docs" / "CATALOG.md").read_text("utf-8").split())
    assert (
        "which needs `notes`: `find`, `section`, `page` and `table` then print "
        "those notes after their output." in text
    )
