"""Reviewer acceptance tests for `notes_when_reading` (T115).

AC-1: the optional document key, and the catalogs that are refused.
AC-2: the shipped catalog sets it on the five DMTF white papers only.
AC-3: find, section, page and table on such a document print
      `note: <DOC>: <its notes>` once, after the output, when they exit 0.
AC-4: a document without the key reads as before.
AC-5: `catalog DOC` prints a version's own notes under that version.

Black-box through `cli.main` on synthetic catalogs and one synthetic PDF;
the scripted client keeps the network out. The catalog loader is called
directly only where an AC speaks of the catalog itself (AC-1, AC-2).
"""

import json
import tomllib

import pytest

from bmc_toolkit.spec import cli
from bmc_toolkit.spec.catalog import CatalogError, load_catalog, parse_catalog
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import ok

# The after-output Freshness Check as shipped, taken at import time:
# conftest's autouse fixture replaces it with a no-op for every test.
REAL_CHECK = cli._check_when_due

PAPER = "WP9001"  # carries the key
SPEC = "SP9002"  # carries notes, not the key
NOTES = "It explains by example; the definitions are in the specifications."
PLAIN_NOTES = "URL confirmed by hand."
NOTE = f"note: {PAPER}: {NOTES}"
FLAGGED = f'notes = "{NOTES}"\nnotes_when_reading = true\n'
PLAIN = f'notes = "{PLAIN_NOTES}"\n'
WHITE_PAPERS = {"DSP2015", "DSP2037", "DSP2054", "DSP2061", "DSP2067"}

HEAD = (
    "schema_version = 1\n\n"
    '[families.papers]\ntitle = "Papers"\npublisher = "Example"\n'
)
ONE_VERSION = (("1.0", "2024-01-01", ""),)
# version, published, the version's own notes
THREE_VERSIONS = (
    ("1.0", "2023-01-01", "The cover prints 1.0a."),
    ("1.1", "2024-01-01", ""),
    ("1.2", "2025-01-01", "Date from the publisher page."),
)


def url_of(doc_id, version):
    return f"https://example.test/{doc_id}_{version}.pdf"


def document(doc_id, extra="", versions=ONE_VERSION):
    """One `[[documents]]` block; `extra` holds the keys under test."""
    text = (
        "\n[[documents]]\n"
        f'id = "{doc_id}"\n'
        'family = "papers"\n'
        'title = "Synthetic document"\n'
        'access = "open"\n'
        'fetch = "direct"\n'
        f"{extra}"
    )
    for version, published, notes in versions:
        text += (
            "\n[[documents.versions]]\n"
            f'version = "{version}"\n'
            f'url = "{url_of(doc_id, version)}"\n'
            'type = "pdf"\n'
            f'published = "{published}"\n'
        )
        if notes:
            text += f'notes = "{notes}"\n'
    return text


def write_catalog(tmp_path, text, name="catalog.toml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8", newline="")
    return path


def run(capsys, cat, *argv):
    code = main(["--catalog", str(cat), *argv])
    return code, capsys.readouterr().out


def shipped_run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


def read(capsys, cat, doc_id, argv):
    """A reading command on DOC: `argv[0] DOC argv[1:]`."""
    return run(capsys, cat, argv[0], doc_id, *argv[1:])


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
    """Page 1: a heading and a captioned ruled table. Page 2: prose only.
    Skips the test on an interpreter without the PDF packages; the tests
    that read no PDF run there."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    page1 = [
        (72, 760, "Spec Title"),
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
            ["Name", "Code", "Meaning"],
            ["Temperature", "01h", "degrees"],
            ["Voltage", "02h", "volts"],
        ],
    )
    page1 += [(72, 640, "5.1 After the table")]
    page2 = [
        (72, 760, "Spec Title"),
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


@pytest.fixture
def cat(tmp_path):
    return write_catalog(
        tmp_path, HEAD + document(PAPER, FLAGGED) + document(SPEC, PLAIN)
    )


@pytest.fixture
def held(cat, library, scripted, tmp_path, capsys):
    """PAPER 1.0 and SPEC 1.0 Ready, from the same bytes."""
    pdf = synthetic_pdf(tmp_path)
    for doc_id in (PAPER, SPEC):
        scripted.responses[url_of(doc_id, "1.0")] = ok(pdf)
        code, out = run(capsys, cat, "fetch", doc_id, "--no-extract")
        assert code == 0, out
        code, out = run(capsys, cat, "extract", doc_id)
        assert code == 0, out
    return library


# commands that exit 0, as `command DOC rest`
SUCCEEDING = [
    ("find", "Codes"),
    ("find", "zzz-not-in-the-text"),
    ("section", "Codes"),
    ("section", "zzz nothing here"),
    ("page", "1"),
    ("page", "1", "--to", "2"),
    ("page", "--section", "Codes"),
    ("table", "--page", "1"),
]
SUCCEEDING_IDS = [
    "find",
    "find-no-hits",
    "section",
    "section-no-match",
    "page",
    "page-range",
    "page-section",
    "table",
]
# commands that exit with another code
FAILING = [
    ("page", "9"),
    ("page", "--section", "zzz nothing here"),
    ("table", "--page", "2"),
    ("table", "--page", "1", "--index", "7"),
    ("find", "(", "--regex"),
    ("section", "Codes", "--version", "9.9"),
]
FAILING_IDS = [
    "page-outside",
    "page-no-section",
    "no-table",
    "table-index",
    "bad-regex",
    "unknown-version",
]


# ------------------------------------------------------------------ AC-1


def test_ac1_the_key_is_optional_and_false_needs_no_notes(tmp_path, capsys):
    text = (
        HEAD
        + document(PAPER, FLAGGED)
        + document(SPEC, "notes_when_reading = false\n")
        + document("SP9003")
    )
    catalog = parse_catalog(tomllib.loads(text))
    assert catalog.get(PAPER).notes_when_reading is True
    assert catalog.get(SPEC).notes_when_reading is False
    # default false
    assert catalog.get("SP9003").notes_when_reading is False
    code, out = run(capsys, write_catalog(tmp_path, text), "catalog")
    assert code == 0, out
    assert [ln.split("\t")[1] for ln in out.splitlines()] == [PAPER, SPEC, "SP9003"]


@pytest.mark.parametrize(
    "extra",
    [
        f'notes = "{NOTES}"\nnotes_when_reading = "yes"\n',
        f'notes = "{NOTES}"\nnotes_when_reading = "true"\n',
        f'notes = "{NOTES}"\nnotes_when_reading = 1\n',
        "notes_when_reading = true\n",
        'notes = ""\nnotes_when_reading = true\n',
    ],
    ids=["a-string", "the-string-true", "an-integer", "no-notes", "empty-notes"],
)
def test_ac1_a_bad_value_or_missing_notes_refuses_the_catalog(tmp_path, capsys, extra):
    # the offending document is the second one: the message must name it,
    # not the document before it
    text = HEAD + document(SPEC, PLAIN) + document(PAPER, extra)
    with pytest.raises(CatalogError) as caught:
        parse_catalog(tomllib.loads(text))
    message = str(caught.value)
    assert PAPER in message, message
    assert SPEC not in message, message
    assert "notes_when_reading" in message, message
    # through the CLI: refused, with the same message, nothing listed
    code, out = run(capsys, write_catalog(tmp_path, text, "bad.toml"), "catalog")
    assert code != 0, out
    assert message in out
    assert not any(ln.split("\t")[1:2] == [SPEC] for ln in out.splitlines())


# ------------------------------------------------------------------ AC-2


def test_ac2_the_shipped_catalog_sets_it_on_the_five_white_papers_only():
    shipped = load_catalog()
    flagged = {d.id for d in shipped.documents if d.notes_when_reading}
    assert flagged == WHITE_PAPERS
    for doc_id in WHITE_PAPERS:
        assert shipped.get(doc_id).notes.strip(), doc_id


@pytest.mark.parametrize("doc_id", sorted(WHITE_PAPERS))
def test_ac2_reading_a_shipped_white_paper_ends_with_its_notes(
    doc_id, library, scripted, tmp_path, capsys
):
    """The shipped catalog through the CLI: whatever version is answered
    from, the last line is the document's notes."""
    doc = load_catalog().get(doc_id)
    pdf = synthetic_pdf(tmp_path)
    for version in doc.versions:
        scripted.responses[version.url] = ok(pdf)
    code, out = shipped_run(capsys, "fetch", doc_id)
    assert code == 0, out
    code, out = shipped_run(capsys, "section", doc_id, "Codes")
    assert code == 0, out
    lines = out.splitlines()
    assert lines[-1] == f"note: {doc_id}: {doc.notes}"
    assert out.count(doc.notes) == 1
    # after the output: the Outline entry asked for comes before it
    assert any("5 Codes" in ln for ln in lines[:-1]), out


# ------------------------------------------------------------ AC-3, AC-4


@pytest.mark.parametrize("argv", SUCCEEDING, ids=SUCCEEDING_IDS)
def test_ac3_ac4_the_notes_come_once_after_the_output_and_nothing_else_differs(
    held, cat, capsys, argv
):
    code, flagged = read(capsys, cat, PAPER, argv)
    assert code == 0, flagged
    lines = flagged.splitlines()
    # AC-3: once, after the output
    assert len(lines) > 1, flagged
    assert lines[-1] == NOTE
    assert flagged.endswith(NOTE + "\n")
    assert flagged.count(NOTES) == 1
    assert sum(ln.startswith(f"note: {PAPER}:") for ln in lines) == 1
    # AC-4: the same command on the same bytes under a document without the
    # key prints what the flagged one printed before its notes, and none of
    # its own notes
    code, plain = read(capsys, cat, SPEC, argv)
    assert code == 0, plain
    assert PLAIN_NOTES not in plain
    assert not any(ln.startswith(f"note: {SPEC}:") for ln in plain.splitlines())
    before_the_note = flagged[: -len(NOTE + "\n")]
    assert before_the_note.replace(PAPER, SPEC) == plain


@pytest.mark.parametrize("argv", FAILING, ids=FAILING_IDS)
def test_ac3_a_command_that_does_not_exit_0_prints_no_notes(held, cat, capsys, argv):
    # this document's notes are printed when a command succeeds ...
    code, out = read(capsys, cat, PAPER, ("section", "Codes"))
    assert code == 0, out
    assert out.splitlines()[-1] == NOTE
    # ... and not when it fails
    code, out = read(capsys, cat, PAPER, argv)
    assert code != 0, out
    assert out.strip(), "a failing command still says why"
    assert NOTES not in out
    assert not any(ln.startswith(f"note: {PAPER}:") for ln in out.splitlines())


def test_ac3_an_answer_served_from_a_stored_note_ends_with_the_notes(
    held, cat, capsys
):
    root = held.root
    (root / "config.toml").write_text(
        "[library]\nnotes = true\n", encoding="utf-8", newline=""
    )
    cite = (
        f"cite: papers | {PAPER} 1.0 | 5 Codes | PDF page 1 | lines - | "
        f"{url_of(PAPER, '1.0')} | /lib"
    )
    stored = {
        "id": "abcd0001",
        "question": "Which codes does the paper list?",
        "context": "",
        "answer": "It lists Temperature and Voltage.\n\n" + cite,
        "partial": False,
        "cites": [f"{PAPER} 1.0 | 5 Codes | PDF page 1"],
        "documents": [[PAPER, "1.0"]],
        "time": "2026-09-08T01:02:03+00:00",
    }
    (root / "notes.jsonl").write_text(
        json.dumps(stored) + "\n", encoding="utf-8", newline=""
    )
    for argv in (("find", "Codes"), ("section", "Codes")):
        code, out = read(capsys, cat, PAPER, argv)
        assert code == 0, out
        lines = out.splitlines()
        # the stored Note is the answer ...
        assert (
            "note: answer from a Note of 2026-09-08 (abcd0001); "
            "ask to re-read to verify"
        ) in lines, out
        assert "It lists Temperature and Voltage." in lines
        end = lines.index("end of note abcd0001")
        # ... and the document's notes still close the output, once
        assert lines[-1] == NOTE
        assert end < len(lines) - 1
        assert out.count(NOTES) == 1


def test_ac3_the_notes_come_before_the_line_of_a_due_freshness_check(
    library, scripted, tmp_path, monkeypatch, capsys
):
    """The document names a publisher listing and was never checked, so the
    check is due; the scripted client has no route to the listing, so the
    check ends in one `note: unreachable` line. The notes belong to the
    output of the command and come first."""
    path = write_catalog(
        tmp_path, HEAD + document(PAPER, FLAGGED + 'listing = "dmtf:DSP9001"\n')
    )
    scripted.responses[url_of(PAPER, "1.0")] = ok(synthetic_pdf(tmp_path))
    code, out = run(capsys, path, "fetch", PAPER)
    assert code == 0, out
    monkeypatch.setattr(cli, "_check_when_due", REAL_CHECK)
    code, out = run(capsys, path, "section", PAPER, "Codes")
    assert code == 0, out
    lines = out.splitlines()
    assert out.count(NOTES) == 1
    at = lines.index(NOTE)
    assert any("5 Codes" in ln for ln in lines[:at]), out
    after = lines[at + 1 :]
    assert after, "the due check printed nothing: the order was not seen"
    assert all(ln.startswith("note: ") for ln in after), out
    assert any(ln.startswith(f"note: unreachable {PAPER}:") for ln in after), out
    assert not any(ln.startswith("note: unreachable") for ln in lines[:at]), out


# ------------------------------------------------------------------ AC-5


def version_row(doc_id, version, published):
    return f"\t{version}\t{published}\tpdf\tpublished\t{url_of(doc_id, version)}\topen"


def test_ac5_catalog_doc_prints_a_versions_notes_under_that_version(tmp_path, capsys):
    path = write_catalog(
        tmp_path,
        HEAD
        + document(PAPER, FLAGGED, THREE_VERSIONS)
        + document(SPEC, PLAIN, tuple((v, d, "") for v, d, _ in THREE_VERSIONS)),
    )
    code, out = run(capsys, path, "catalog", PAPER)
    assert code == 0, out
    lines = out.splitlines()
    at = lines.index("versions:")
    # the document's own notes stay where they were: one line, above
    assert [ln for ln in lines[:at] if ln.startswith("notes:")] == [f"notes: {NOTES}"]
    body = lines[at + 1 :]
    assert len(body) == 5, out
    # newest first; a row is as it was, with or without notes
    assert body[0] == version_row(PAPER, "1.2", "2025-01-01")
    assert body[2] == version_row(PAPER, "1.1", "2024-01-01")
    assert body[3] == version_row(PAPER, "1.0", "2023-01-01")
    # the notes of 1.2 and of 1.0: indented, right under their row
    under = ((body[1], THREE_VERSIONS[2][2]), (body[4], THREE_VERSIONS[0][2]))
    for line, notes in under:
        assert line[:1].isspace(), line
        assert line.strip() == f"notes: {notes}"

    # versions without notes: the rows alone, as before
    code, out = run(capsys, path, "catalog", SPEC)
    assert code == 0, out
    lines = out.splitlines()
    assert lines[lines.index("versions:") + 1 :] == [
        version_row(SPEC, "1.2", "2025-01-01"),
        version_row(SPEC, "1.1", "2024-01-01"),
        version_row(SPEC, "1.0", "2023-01-01"),
    ]

    # the one-line-per-document list carries no notes at all
    for argv in (("catalog",), ("catalog", "--family", "papers")):
        code, out = run(capsys, path, *argv)
        assert code == 0, out
        lines = out.splitlines()
        assert [ln.split("\t")[1] for ln in lines] == [PAPER, SPEC]
        assert "notes" not in out
        for _, _, notes in THREE_VERSIONS:
            assert not notes or notes not in out
        assert NOTES not in out and PLAIN_NOTES not in out


def test_ac5_the_shipped_white_papers_show_the_notes_of_their_versions(capsys):
    """Read from the shipped catalog whatever it holds: every version has
    its row, and the line under a row is that version's notes or the next
    row."""
    shipped = load_catalog()
    seen = 0
    for doc_id in sorted(WHITE_PAPERS):
        doc = shipped.get(doc_id)
        code, out = shipped_run(capsys, "catalog", doc_id)
        assert code == 0, out
        lines = out.splitlines()
        body = lines[lines.index("versions:") + 1 :]
        printed = {}
        current = None
        for line in body:
            if line.startswith("\t"):
                current = line.split("\t")[1]
                assert current not in printed, (doc_id, current)
                printed[current] = None
            else:
                assert current is not None and printed[current] is None, line
                assert line[:1].isspace(), line
                assert line.strip().startswith("notes: "), line
                printed[current] = line.strip()[len("notes: ") :]
        assert printed == {v.version: (v.notes or None) for v in doc.versions}, doc_id
        seen += sum(1 for v in doc.versions if v.notes)
    assert seen, "no white paper version carries notes: the check saw nothing"
