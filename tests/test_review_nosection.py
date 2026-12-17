"""Reviewer acceptance tests for AC-1 and AC-2: the section field of a
``table`` Citation is `-` when the table starts before the first Outline
heading, and every other `cite:` line reads as it did.

Black-box through the CLI on synthetic PDFs; no network, the scripted client
serves the bytes. The last test calls ``Version.cite`` directly, which AC-2
names; it is a guard and also holds on develop."""

import json
from pathlib import Path

import pytest

from bmc_toolkit.spec import search as search_mod
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import ok

pytest.importorskip("pypdfium2")
pytest.importorskip("pdfplumber")

URL = "https://example.test/DSP0236_1.3.3.pdf"
WIDTHS = [100, 80, 200]
HEADER = ["Name", "Code", "Meaning"]


def run(capsys, catalog_file, *argv):
    code = main(["--catalog", str(catalog_file), *argv])
    return code, capsys.readouterr().out


def grid(top, rows):
    """A ruled table of HEADER and ``rows``; `top` is its top edge in PDF
    points, origin bottom-left."""
    cells = [HEADER, *rows]
    xs = [72]
    for w in WIDTHS:
        xs.append(xs[-1] + w)
    height = 16 * len(cells)
    items = [
        ("fill", 72, top - 16 * i - 0.3, sum(WIDTHS), 0.6)
        for i in range(len(cells) + 1)
    ]
    items += [("fill", x - 0.3, top - height, 0.6, height) for x in xs]
    for r, row in enumerate(cells):
        for c, text in enumerate(row):
            items.append((xs[c] + 3, top - 16 * r - 11, text))
    return items


def furniture(n):
    return [(72, 760, "Spec Title"), (300, 40, f"Page {n}")]


def front_matter_pdf(path):
    """Page 1: a captioned table under front matter, then `1 Scope` with a
    table of its own, then `2 Commands`. Page 2: `3 Events`."""
    page1 = furniture(1) + [
        (72, 740, "Changes made so far are listed here."),
        (72, 708, "Table 1 - Changes"),
        *grid(696, [["First", "01h", "draft"]]),
        (72, 620, "1 Scope"),
        (72, 604, "Text of the scope."),
        *grid(580, [["Temperature", "01h", "degrees"]]),
        (72, 480, "2 Commands"),
        (72, 464, "Text of the commands."),
    ]
    page2 = furniture(2) + [(72, 740, "3 Events"), (72, 724, "Text of the events.")]
    marks = [(0, "1 Scope", 0), (0, "2 Commands", 0), (0, "3 Events", 1)]
    return pdfgen.write_pdf(path, [page1, page2], bookmarks=marks)


def spanning_pdf(path):
    """A table at the bottom of page 1, which has no heading, carries on at
    the top of page 2; `1 Scope` and a second table stand below it there."""
    page1 = furniture(1) + [
        (72, 740, "Front matter."),
        *grid(200, [["First", "01h", "draft"], ["Second", "02h", "review"]]),
    ]
    page2 = furniture(2) + [
        *grid(740, [["Third", "03h", "ballot"], ["Fourth", "04h", "final"]]),
        (72, 660, "1 Scope"),
        (72, 644, "Text of the scope."),
        *grid(620, [["Temperature", "01h", "degrees"]]),
    ]
    return pdfgen.write_pdf(path, [page1, page2], bookmarks=[(0, "1 Scope", 1)])


@pytest.fixture
def hold(catalog_file, library, scripted, tmp_path, capsys):
    def _hold(make):
        pdf = make(tmp_path / "doc.pdf")
        scripted.responses[URL] = ok(pdf.read_bytes())
        code, out = run(capsys, catalog_file, "fetch", "DSP0236")
        assert code == 0, out
        return library.specs / "mctp" / "DSP0236" / "1.3.3"

    return _hold


def cites(out):
    """(section, page field, lines field) of every `cite:` line."""
    return [
        tuple(ln.split(" | ")[2:5])
        for ln in out.splitlines()
        if ln.startswith("cite: ")
    ]


FRONT = [
    ("-", "PDF page 1", "lines table 1"),
    ("1 Scope", "PDF page 1", "lines table 2"),
]


# ------------------------------------------------------------------ AC-1


def test_ac1_headings_below_on_the_same_page_are_not_named(
    hold, catalog_file, capsys
):
    vdir = hold(front_matter_pdf)
    argv = ["table", "DSP0236", "--page", "1"]
    code, fresh = run(capsys, catalog_file, *argv)
    assert code == 0, fresh
    assert cites(fresh) == FRONT

    # the store holds null, as develop writes it, and answers without --force
    store = vdir / "tables.json"
    before = store.read_bytes()
    sections = [t["section"] for t in json.loads(before)["tables"]]
    assert sections == [None, "1 Scope"]
    code, stored = run(capsys, catalog_file, *argv)
    assert code == 0 and stored == fresh
    code, one = run(capsys, catalog_file, *argv, "--index", "1")
    assert code == 0 and cites(one) == FRONT[:1]
    assert store.read_bytes() == before


@pytest.mark.parametrize("page", ["1", "2"])
def test_ac1_a_heading_on_a_later_page_of_the_table_is_not_named(
    hold, catalog_file, capsys, page
):
    hold(spanning_pdf)
    code, out = run(capsys, catalog_file, "table", "DSP0236", "--page", page)
    assert code == 0, out
    expected = [("-", "PDF pages 1-2", "lines table 1")]
    if page == "2":
        expected.append(("1 Scope", "PDF page 2", "lines table 2"))
    assert cites(out) == expected


# ------------------------------------------------------------------ AC-2


def test_ac2_page_section_and_render_still_list_what_the_page_spans(
    hold, catalog_file, capsys
):
    hold(front_matter_pdf)
    code, out = run(capsys, catalog_file, "table", "DSP0236", "--page", "1")
    assert code == 0 and cites(out) == FRONT, out
    both = "1 Scope; 2 Commands"
    for argv, lines in [
        (["page", "DSP0236", "1"], "lines -"),
        (["page", "DSP0236", "--section", "2"], "lines -"),
        (["render", "DSP0236", "--page", "1"], "lines rendered page"),
    ]:
        code, out = run(capsys, catalog_file, *argv)
        assert code == 0, out
        assert cites(out)[0] == (both, "PDF page 1", lines), argv


def test_ac2_version_cite_without_section_lists_the_spanned_entries():
    version = search_mod.Version(
        family="mctp",
        document="DSP0236",
        version="1.3.3",
        path=Path("lib"),
        origin=URL,
        pages=[["Front matter.", "1 Scope", "Text.", "2 Commands"], ["3 Events"]],
        outline=[
            {"level": 0, "title": "1 Scope", "page": 1},
            {"level": 0, "title": "2 Commands", "page": 1},
            {"level": 0, "title": "3 Events", "page": 2},
        ],
        linemap={},
    )
    assert cites(version.cite(1)) == [("1 Scope; 2 Commands", "PDF page 1", "lines -")]
    assert cites(version.cite(1, "table 1", last=2)) == [
        ("1 Scope; 2 Commands; 3 Events", "PDF pages 1-2", "lines table 1")
    ]
    assert cites(version.cite(1, "table 1", section="1 Scope")) == [
        ("1 Scope", "PDF page 1", "lines table 1")
    ]
