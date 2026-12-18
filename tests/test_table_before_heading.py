"""A table that starts before the first Outline heading has no section: its
`cite:` line prints `-`, not the headings that stand below it."""

import json

import pytest

from bmc_toolkit.spec import tables as tables_mod
from tests import pdfgen
from tests.conftest import ok
from tests.test_caption_bookmarks import URL, cite_section, run
from tests.test_tables import HEADER, ROWS_1, furniture, ruled_table

pytest.importorskip("pypdfium2")
pytest.importorskip("pdfplumber")

WIDTHS = [100, 80, 200]


def _table(top):
    return ruled_table(72, top, WIDTHS, [16] * 3, [HEADER, *ROWS_1])


def one_page_pdf(path):
    """A table at the top of page 1, two headings under it, and a table
    under the first of them."""
    pages = [
        furniture(1)
        + [
            *_table(740),
            (72, 600, "1 Scope"),
            *_table(584),
            (72, 440, "2 Commands"),
            (72, 424, "Commands text."),
        ],
        furniture(2) + [(72, 740, "3 Events"), (72, 724, "Events text.")],
    ]
    marks = [(0, "1 Scope", 0), (0, "2 Commands", 0), (0, "3 Events", 1)]
    return pdfgen.write_pdf(path, pages, bookmarks=marks)


def two_page_pdf(path):
    """A table that ends page 1 and runs onto page 2, where the first
    heading stands under its last row."""
    pages = [
        furniture(1) + _table(140),
        furniture(2) + [*_table(740), (72, 600, "1 Scope"), (72, 584, "Scope text.")],
    ]
    return pdfgen.write_pdf(path, pages, bookmarks=[(0, "1 Scope", 1)])


def _hold(pdf, scripted, capsys, catalog_file):
    scripted.responses[URL] = ok(pdf.read_bytes(), ctype="application/pdf")
    code, out = run(capsys, "fetch", "DSP0236", catalog_file=catalog_file)
    assert code == 0, out


def test_a_table_above_the_first_heading_cites_no_section(
    catalog_file, library, scripted, tmp_path, capsys, monkeypatch
):
    _hold(one_page_pdf(tmp_path / "one.pdf"), scripted, capsys, catalog_file)
    argv = ("table", "DSP0236", "--page", "1")
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0, out
    # the first table has no entry above it; the second sits in 1 Scope
    assert cite_section(out) == ["-", "1 Scope"], out

    # the same from the store, which holds null, without reading the PDF
    vdir = library.specs / "mctp" / "DSP0236" / "1.3.3"
    data = json.loads((vdir / "tables.json").read_text("utf-8"))
    assert [t["section"] for t in data["tables"]] == [None, "1 Scope"]

    def no_reading(*args, **kwargs):
        raise AssertionError("the stored tables were not used")

    monkeypatch.setattr(tables_mod, "Reader", no_reading)
    code, stored = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and stored == out

    # the page itself still lists every heading on it
    code, out = run(capsys, "page", "DSP0236", "1", catalog_file=catalog_file)
    assert code == 0 and cite_section(out) == ["1 Scope; 2 Commands"], out


@pytest.mark.parametrize("page", ["1", "2"])
def test_a_table_running_onto_the_first_headings_page_cites_no_section(
    catalog_file, library, scripted, tmp_path, capsys, page
):
    _hold(two_page_pdf(tmp_path / "two.pdf"), scripted, capsys, catalog_file)
    argv = ("table", "DSP0236", "--page", page)
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0, out
    (cite,) = [ln for ln in out.splitlines() if ln.startswith("cite: ")]
    assert cite.split(" | ")[2:5] == ["-", "PDF pages 1-2", "lines table 1"], out
