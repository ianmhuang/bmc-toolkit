"""`notes_when_reading`: find, section, page and table end with the notes of
a document that carries it (the DMTF white papers), so the reader sees that
the definitions are elsewhere; `catalog DOC` prints a version's own notes.
Black-box through the CLI on a synthetic catalog and synthetic PDFs."""

import tomllib

import pytest

from bmc_toolkit.spec import notes as notes_mod
from bmc_toolkit.spec.catalog import CatalogError, load_catalog, parse_catalog
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import ok

NOTES = "A white paper; the definitions are in SPEC."
NOTE = f"note: PAPER: {NOTES}"
FLAG = "notes_when_reading = true\n"
WHITE_PAPERS = {"DSP2015", "DSP2037", "DSP2054", "DSP2061", "DSP2067"}


def catalog_text(flag=FLAG, notes=f'notes = "{NOTES}"\n'):
    text = 'schema_version = 1\n\n[families.pldm]\ntitle = "PLDM"\npublisher = "X"\n'
    for doc_id, extra in (
        ("PAPER", notes + flag),
        ("SPEC", 'notes = "URL confirmed 2026-09-04."\n'),
    ):
        text += f"""
[[documents]]
id = "{doc_id}"
family = "pldm"
title = "{doc_id} title"
access = "open"
fetch = "direct"
{extra}
[[documents.versions]]
version = "1.0"
url = "https://example.test/{doc_id}_1.0.pdf"
type = "pdf"
published = "2024-01-01"
notes = "The cover of {doc_id} prints 1.0a."

[[documents.versions]]
version = "1.1"
url = "https://example.test/{doc_id}_1.1.pdf"
type = "pdf"
published = "2025-01-01"
"""
    return text


@pytest.fixture
def cat(tmp_path):
    path = tmp_path / "reading.toml"
    path.write_text(catalog_text(), encoding="utf-8", newline="")
    return path


def table_page():
    """A caption and a ruled 2 x 2 table."""
    items = [(72, 700, "Table 1 - Entity types")]
    items += [("line", 72, y, 272, y) for y in (680, 660, 640)]
    items += [("line", x, 640, x, 680) for x in (72, 172, 272)]
    cells = ((80, 666, "Part"), (180, 666, "Type"), (80, 646, "NIC"), (180, 646, "68"))
    return items + list(cells)


@pytest.fixture
def held(cat, library, scripted, tmp_path, capsys):
    """PAPER and SPEC 1.1 Ready, with the same pages."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    pages = [pdfgen.plain_page(["1 Scope", "the entity type of a NIC"]), table_page()]
    pdf = pdfgen.write_pdf(tmp_path / "doc.pdf", pages, [(0, "1 Scope", 0)])
    for doc_id in ("PAPER", "SPEC"):
        scripted.responses[f"https://example.test/{doc_id}_1.1.pdf"] = ok(
            pdf.read_bytes()
        )
        code, out = run(capsys, cat, "fetch", doc_id)
        assert code == 0, out
    return library


def run(capsys, cat, *argv):
    code = main(["--catalog", str(cat), *argv])
    return code, capsys.readouterr().out


READING = [
    ("find", "entity type"),
    ("find", "not in the document"),
    ("section", "Scope"),
    ("section", "no such heading"),
    ("page", "1"),
    ("page", "--section", "Scope"),
    ("table", "--page", "2"),
]
IDS = ["find", "no-hits", "section", "no-section", "page", "page-section", "table"]


# ------------------------------------------------------------- AC-1 catalog


def test_the_flag_is_optional_and_parsed():
    flagged = parse_catalog(tomllib.loads(catalog_text()))
    assert flagged.get("PAPER").notes_when_reading is True
    assert flagged.get("SPEC").notes_when_reading is False


@pytest.mark.parametrize(
    "text",
    [
        catalog_text(flag='notes_when_reading = "yes"\n'),
        catalog_text(notes=""),
        catalog_text(notes='notes = "  "\n'),
    ],
    ids=["not-a-boolean", "no-notes", "blank-notes"],
)
def test_a_bad_flag_is_a_catalog_error_naming_the_document(text):
    with pytest.raises(CatalogError, match=r"PAPER.*notes_when_reading"):
        parse_catalog(tomllib.loads(text))


# ------------------------------------------------------------- AC-2 shipped


def test_the_shipped_catalog_flags_the_white_papers_only():
    flagged = {d.id for d in load_catalog().documents if d.notes_when_reading}
    assert flagged == WHITE_PAPERS


# ------------------------------------------------------------- AC-3, AC-4


@pytest.mark.parametrize("argv", READING, ids=IDS)
def test_reading_a_flagged_document_ends_with_its_notes_once(held, cat, capsys, argv):
    code, out = run(capsys, cat, argv[0], "PAPER", *argv[1:])
    assert code == 0, out
    lines = out.splitlines()
    assert len(lines) > 1
    assert lines[-1] == NOTE
    assert out.count(NOTES) == 1


@pytest.mark.parametrize("argv", READING, ids=IDS)
def test_only_the_note_differs_from_an_unflagged_document(held, cat, capsys, argv):
    _, flagged = run(capsys, cat, argv[0], "PAPER", *argv[1:])
    code, plain = run(capsys, cat, argv[0], "SPEC", *argv[1:])
    assert code == 0
    assert "URL confirmed" not in plain and "note: SPEC" not in plain
    assert flagged.replace("PAPER", "SPEC") == plain + NOTE.replace("PAPER", "SPEC") + (
        "\n"
    )


@pytest.mark.parametrize(
    "argv",
    [("page", "9"), ("table", "--page", "1"), ("find", "(", "--regex")],
    ids=["page-outside", "no-table", "bad-regex"],
)
def test_a_command_that_fails_prints_no_notes(held, cat, capsys, argv):
    code, out = run(capsys, cat, argv[0], "PAPER", *argv[1:])
    assert code != 0
    assert NOTES not in out


def test_an_answer_served_from_a_note_ends_with_the_notes(held, cat, capsys):
    (held.root / "config.toml").write_text(
        "[library]\nnotes = true\n", encoding="utf-8", newline=""
    )
    cite = (
        "cite: pldm | PAPER 1.1 | 1 Scope | PDF page 1 | lines 1-2 | "
        "https://example.test/PAPER_1.1.pdf | /lib"
    )
    note = notes_mod.make_note(
        "Which entity type does a NIC take?",
        "",
        f"It takes 68.\n\n{cite}\n",
        "2026-09-08T01:02:03+00:00",
    )
    notes_mod.save(held.root / notes_mod.NOTES_NAME, [note])
    code, out = run(capsys, cat, "find", "PAPER", "entity type")
    assert code == 0
    assert "It takes 68." in out
    assert out.splitlines()[-1] == NOTE


# ------------------------------------------------------------- AC-5 catalog DOC


def test_catalog_doc_prints_a_versions_notes_under_it(cat, capsys):
    code, out = run(capsys, cat, "catalog", "PAPER")
    assert code == 0
    lines = out.splitlines()
    at = lines.index("versions:")
    assert lines[at + 1].startswith("\t1.1\t2025-01-01\tpdf\tpublished\t")
    assert lines[at + 2].startswith("\t1.0\t2024-01-01\tpdf\tpublished\t")
    assert lines[at + 3 :] == ["    notes: The cover of PAPER prints 1.0a."]
    assert f"notes: {NOTES}" in lines


def test_the_list_of_documents_carries_no_notes(cat, capsys):
    code, out = run(capsys, cat, "catalog")
    assert code == 0
    assert len(out.splitlines()) == 2
    assert "cover" not in out and NOTES not in out
