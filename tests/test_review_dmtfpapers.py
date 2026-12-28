"""Reviewer acceptance tests for T113 (feature/t113-dmtf-white-papers): the
shipped catalog gains five DMTF white papers, DSP2015 and DSP2037 in the
MCTP family and DSP2054, DSP2061 and DSP2067 in the PLDM family, with every
version DMTF lists, and they leave ``[listings.dmtf] not_taken`` while
DSP2016 stays there (AC-1); each has one Golden Question on its newest
version with section, page and commands (AC-3); the notes of each say that
it is a white paper and name the specifications that hold the definitions
(AC-5); the Support Level table and the README counts follow (AC-6).

Only the shipped catalog, docs/golden-questions.md, docs/SUPPORT.md and
README.md are read; nothing touches the network. Whether a URL serves the
named version (AC-2), whether a cited page says what a row claims (the
answers of AC-3) and what ``table`` prints for the PDFs (AC-4) cannot be
checked here.
"""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import listing as listing_mod
from bmc_toolkit.spec import support
from bmc_toolkit.spec.catalog import CatalogError, load_catalog
from bmc_toolkit.spec.cli import main

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "bmc_toolkit" / "spec" / "catalog.toml"
GOLDEN = ROOT / "docs" / "golden-questions.md"
SUPPORT = ROOT / "docs" / "SUPPORT.md"
README = ROOT / "README.md"
MARKER = (
    "<!-- generated below: catalog --table --by-family "
    "--golden docs/golden-questions.md -->"
)
DMTF_FILES = "https://www.dmtf.org/sites/default/files/standards/documents/"

# AC-1: id -> (family, the versions DMTF lists, oldest first)
PAPERS = {
    "DSP2015": ("mctp", ("1.0.0", "2.0.0", "2.1.0", "2.2.0", "2.3.0")),
    "DSP2037": ("mctp", ("1.0.0",)),
    "DSP2054": ("pldm", ("1.0.0",)),
    "DSP2061": ("pldm", ("1.0.0", "1.0.1")),
    "DSP2067": ("pldm", ("1.0.0",)),
}
NEWEST = {doc_id: versions[-1] for doc_id, (_, versions) in PAPERS.items()}
# what the request leaves out: the MCTP overview of 2007, the SPDM
# post-quantum paper and (two of) the Redfish papers
LEFT = ("DSP2016", "DSP2072", "DSP2043", "DSP2090")
# the highest Golden Question before this change
BEFORE = 136
VERBS = ("find", "section", "page", "table", "render")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture(scope="module")
def shipped():
    return load_catalog()


def _run(capsys, *argv):
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _paper(shipped, doc_id):
    doc = shipped.get(doc_id)
    assert doc is not None, f"{doc_id} is not in the catalog"
    assert doc.id == doc_id
    return doc


def _cells(line):
    """The cells of a Markdown table row, stripped."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def _golden_rows(text):
    """Every question row of a text as its cells, in file order."""
    return [_cells(ln) for ln in text.splitlines() if re.match(r"^\|\s*G\d+\s*\|", ln)]


def _golden_text():
    return GOLDEN.read_text(encoding="utf-8")


# ------------------------------------------------------------------ AC-1


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac1_entry_is_open_direct_and_lists_every_version(shipped, doc_id):
    family, versions = PAPERS[doc_id]
    doc = _paper(shipped, doc_id)
    assert doc.family == family
    assert shipped.families[family].publisher == "DMTF"
    assert (doc.access, doc.fetch) == ("open", "direct")
    # a DMTF document: check and refresh read DMTF's listing for it
    assert doc.listing == f"dmtf:{doc_id}"
    # it shows in the Support Level table
    assert not doc.unlisted
    assert [v.version for v in doc.versions] == list(versions)
    for v in doc.versions:
        assert v.type == "pdf", v
        assert v.open and not v.wip, v
        assert ISO_DATE.fullmatch(v.published), v
    # publication order, no two on one day
    dates = [v.published for v in doc.versions]
    assert dates == sorted(set(dates))
    assert doc.latest().version == NEWEST[doc_id]
    assert doc.latest(include_wip=True).version == NEWEST[doc_id]
    assert doc.newest_open().version == NEWEST[doc_id]


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac1_each_version_is_its_own_pdf_among_dmtfs_documents(shipped, doc_id):
    doc = _paper(shipped, doc_id)
    for v in doc.versions:
        assert v.url.startswith(DMTF_FILES), v.url
        name = v.url[len(DMTF_FILES) :]
        assert "/" not in name and "?" not in name, v.url
        assert name.startswith(doc_id) and name.endswith(".pdf"), v.url
        # a file name that carries a version carries this one
        assert listing_mod.dmtf_version_of_url(v.url) in ("", v.version), v.url


def test_ac1_the_ten_urls_are_ten_different_files(shipped):
    urls = [v.url for doc_id in PAPERS for v in _paper(shipped, doc_id).versions]
    assert len(urls) == 10
    assert len(set(urls)) == 10
    others = {
        v.url for d in shipped.documents if d.id not in PAPERS for v in d.versions
    }
    assert not others & set(urls)
    ids = [d.id for d in shipped.documents]
    assert len(ids) == len({i.lower() for i in ids})


def test_ac1_the_five_left_not_taken_and_what_is_out_of_scope_stays(shipped, capsys):
    listed = shipped.dmtf_listed()
    for dsp in PAPERS:
        assert listed.get(dsp) == dsp, dsp
        assert dsp not in shipped.dmtf_not_taken, dsp
        assert not shipped.dmtf_not_taken_covers(dsp), dsp
    urls = [v.url for d in shipped.documents for v in d.versions]
    for dsp in LEFT:
        assert dsp in shipped.dmtf_not_taken, dsp
        assert shipped.dmtf_not_taken_covers(dsp), dsp
        assert dsp not in listed, dsp
        assert shipped.get(dsp) is None, dsp
        assert not [u for u in urls if u.startswith(DMTF_FILES + dsp)], dsp
    # the list is still clean: no entry twice, none names a listed document
    assert len(shipped.dmtf_not_taken) == len(set(shipped.dmtf_not_taken))
    assert not set(shipped.dmtf_not_taken) & set(listed)
    # DSP2016 is no document: asking for it is refused
    code, out, _ = _run(capsys, "catalog", "DSP2016")
    assert code == 2, out


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac1_a_not_taken_entry_naming_a_paper_stops_the_catalog(tmp_path, doc_id):
    """The list and the documents cannot disagree: an entry that names one
    of the five is refused because the catalog takes it (not as a
    duplicate, which is what the same edit gave while the id was still in
    the list)."""
    text = CATALOG.read_text(encoding="utf-8")
    copy = tmp_path / "catalog.toml"
    copy.write_text(text, encoding="utf-8", newline="")
    assert load_catalog(copy).get(doc_id) is not None
    bad = text.replace("not_taken = [", f'not_taken = [\n    "{doc_id}",', 1)
    assert bad != text
    copy.write_text(bad, encoding="utf-8", newline="")
    with pytest.raises(CatalogError, match=f"listing of {doc_id}"):
        load_catalog(copy)


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac1_catalog_document_prints_the_versions_newest_first(
    capsys, shipped, doc_id
):
    family, versions = PAPERS[doc_id]
    doc = _paper(shipped, doc_id)
    code, out, _ = _run(capsys, "catalog", doc_id)
    assert code == 0, out
    lines = out.splitlines()
    assert f"document: {doc_id}" in lines
    assert f"family: {family} (DMTF)" in lines
    assert "access: open" in lines
    assert "fetch: direct" in lines
    assert f"latest: {NEWEST[doc_id]}" in lines
    assert f"listing: dmtf:{doc_id}" in lines
    rows = [ln.split("\t") for ln in lines if ln.startswith("\t")]
    assert [r[1] for r in rows] == list(reversed(versions))
    assert {r[3] for r in rows} == {"pdf"}
    assert {r[4] for r in rows} == {"published"}
    assert [r[5] for r in rows] == [v.url for v in reversed(doc.versions)]
    assert {r[6] for r in rows} == {"open"}


@pytest.mark.parametrize("family", ["mctp", "pldm"])
def test_ac1_catalog_family_lists_the_papers_of_the_family(capsys, family):
    code, out, _ = _run(capsys, "catalog", "--family", family)
    assert code == 0, out
    rows = {r[1]: r for r in (ln.split("\t") for ln in out.splitlines())}
    wanted = [doc_id for doc_id, (fam, _) in PAPERS.items() if fam == family]
    assert wanted
    for doc_id in wanted:
        assert doc_id in rows, f"{doc_id} is not listed under {family}"
        row = rows[doc_id]
        assert row[0] == family
        assert (row[2], row[3]) == ("open", "direct")
        assert row[4] == NEWEST[doc_id]
        assert row[6] == ";".join(PAPERS[doc_id][1])
    # and no paper of the other family
    assert not [d for d in PAPERS if d in rows and d not in wanted]


# ------------------------------------------------------------------ AC-5


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac5_notes_say_white_paper_and_name_the_specifications(shipped, doc_id):
    family, _ = PAPERS[doc_id]
    notes = _paper(shipped, doc_id).notes
    assert re.search(r"\bwhite paper\b", notes, re.I), notes
    assert re.search(r"\bdefinitions?\b", notes), notes
    # the specifications are named, and each one is a document of the
    # catalog that the reader can open: a specification, not a paper
    named = re.findall(r"\bDSP\d{4}\b", notes)
    assert named, notes
    for dsp in named:
        other = shipped.get(dsp)
        assert other is not None, f"{doc_id} names {dsp}, which is not listed"
        assert other.id not in PAPERS, dsp
        assert "white paper" not in other.title.lower(), dsp
    # one of them at least is of the paper's own family
    assert any(shipped.get(dsp).family == family for dsp in named), named


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac5_catalog_document_prints_the_notes_and_the_limits(
    capsys, shipped, doc_id
):
    """``catalog DOC`` is where a reader sees the notes."""
    doc = _paper(shipped, doc_id)
    assert doc.notes.strip()
    code, out, _ = _run(capsys, "catalog", doc_id)
    assert code == 0, out
    lines = out.splitlines()
    assert f"notes: {doc.notes}" in lines
    if doc.limits:
        assert f"limits: {doc.limits}" in lines
        # a limit is not said twice
        assert doc.limits not in doc.notes
    else:
        assert not [ln for ln in lines if ln.startswith("limits: ")]


# ------------------------------------------------------------------ AC-3


def _the_question(shipped, doc_id):
    """The id of the one question that verifies the document, which names
    its newest version."""
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    pairs = verified.get(doc_id.lower())
    assert pairs, f"no Golden Question names {doc_id}"
    assert len(pairs) == 1, pairs
    ((qid, version),) = pairs
    assert version == NEWEST[doc_id], (qid, version)
    return qid


def _row(qid):
    (cells,) = [c for c in _golden_rows(_golden_text()) if c[0] == qid]
    assert len(cells) == 5, cells
    return cells


def _commands(cell):
    backticked = [c.split() for c in re.findall(r"`([^`]+)`", cell)]
    return [words for words in backticked if words and words[0] in VERBS]


def _cited_pages(where):
    pages = set()
    for first, last in re.findall(r"\bpages? (\d+)(?:-(\d+))?", where):
        pages.update(range(int(first), int(last or first) + 1))
    return pages


def _command_pages(words):
    """The pages a command reads: ``--page N``, ``page DOC N [--to M]``."""
    pages = set()
    if "--page" in words:
        pages.add(int(words[words.index("--page") + 1]))
    if words[0] == "page" and len(words) > 2 and words[2].isdigit():
        first = int(words[2])
        last = int(words[words.index("--to") + 1]) if "--to" in words else first
        pages.update(range(first, last + 1))
    return pages


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac3_one_question_on_the_newest_version_with_section_and_page(
    shipped, doc_id
):
    _paper(shipped, doc_id)
    cells = _row(_the_question(shipped, doc_id))
    label = f"{doc_id} {NEWEST[doc_id]}"
    assert cells[1], "the row has no question"
    assert cells[2] == label
    where = cells[3]
    assert where.startswith(label + ", "), where
    assert re.search(r"\bsection \d+(\.\d+)*", where), where
    assert _cited_pages(where), where


@pytest.mark.parametrize("doc_id", list(PAPERS))
def test_ac3_the_commands_read_the_section_and_the_pages_the_row_cites(
    shipped, doc_id
):
    _paper(shipped, doc_id)
    cells = _row(_the_question(shipped, doc_id))
    where = cells[3]
    commands = _commands(cells[4])
    assert commands, cells[4]
    for words in commands:
        assert len(words) >= 3, words
        assert words[1] == doc_id, words
        # the newest version is the default: no --version needed
        assert "--version" not in words, words
    # the answer is read, not only located
    assert any(words[0] in ("page", "table") for words in commands), commands
    cited = _cited_pages(where)
    read = set()
    for words in commands:
        pages = _command_pages(words)
        assert pages <= cited, (words, sorted(cited))
        read |= pages
    assert read, f"no command of {cells[0]} names a page"
    sections = re.findall(r"\bsection (\d+(?:\.\d+)*)", where)
    for words in commands:
        if words[0] == "section":
            number = words[2]
            assert any(
                s == number or s.startswith(number + ".") for s in sections
            ), (words, sections)


def test_ac3_the_five_questions_form_one_group_in_catalog_order(shipped):
    for doc_id in PAPERS:
        _paper(shipped, doc_id)
    qids = [_the_question(shipped, doc_id) for doc_id in PAPERS]
    numbers = [int(q[1:]) for q in qids]
    # appended after the highest id there was, one after another
    assert numbers[0] > BEFORE
    assert numbers == list(range(numbers[0], numbers[0] + len(PAPERS)))
    text = _golden_text()
    groups = []
    for part in text.split("\n## ")[1:]:
        heading = part.splitlines()[0].strip()
        groups.append((heading, [cells[0] for cells in _golden_rows(part)]))
    (at,) = [i for i, (_, ids) in enumerate(groups) if qids[0] in ids]
    heading, ids = groups[at]
    assert ids == qids
    assert heading not in ("Documents", "OpenBMC", "Freshness")
    # ids are used once, gap-free, and follow file order past the first set
    every = [int(cells[0][1:]) for cells in _golden_rows(text)]
    assert len(every) == len(set(every))
    assert sorted(every) == list(range(1, max(every) + 1))
    later = [n for n in every if n > 24]
    assert later == sorted(later)


def test_ac3_no_question_names_an_older_version_of_a_paper(shipped):
    """Each of the five is verified on its newest version only: an older
    version of DSP2015 or DSP2061 in a Document cell would split the
    Verified column."""
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    for doc_id in PAPERS:
        _paper(shipped, doc_id)
        versions = {version for _, version in verified.get(doc_id.lower(), [])}
        assert versions == {NEWEST[doc_id]}, (doc_id, versions)


# ------------------------------------------------------------------ AC-6


@pytest.fixture
def generated(capsys):
    code, out, err = _run(
        capsys, "catalog", "--table", "--by-family", "--golden", str(GOLDEN)
    )
    assert code == 0, out
    assert err == ""
    return out


def _family_block(lines, heading):
    start = lines.index(heading)
    block = [heading]
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        block.append(line)
    while block and not block[-1].strip():
        block.pop()
    return block


def test_ac6_support_md_is_the_generated_table(shipped, generated):
    for doc_id in PAPERS:
        _paper(shipped, doc_id)
    text = SUPPORT.read_text(encoding="utf-8")
    assert b"\r" not in SUPPORT.read_bytes()
    assert text.count(MARKER) == 1
    body = text.split(MARKER + "\n", 1)[1].lstrip("\n")
    assert body == generated


@pytest.mark.parametrize("family", ["mctp", "pldm"])
def test_ac6_the_family_table_shows_each_paper_as_pass_with_its_limit(
    shipped, family
):
    wanted = [doc_id for doc_id, (fam, _) in PAPERS.items() if fam == family]
    lines = SUPPORT.read_text(encoding="utf-8").splitlines()
    heading = f"## {shipped.families[family].title}"
    assert lines.count(heading) == 1
    block = _family_block(lines, heading)
    rows = {}
    for line in block:
        if line.startswith("| `"):
            cells = _cells(line)
            rows[cells[0].split("`")[1]] = cells
    for doc_id in wanted:
        doc = _paper(shipped, doc_id)
        assert doc_id in rows, f"{doc_id} has no row under {heading}"
        assert rows[doc_id] == [
            f"`{doc_id}` {doc.title}",
            "open",
            NEWEST[doc_id],
            "PASS",
            doc.limits or "-",
        ]
    # each paper has one row in the whole file
    for doc_id in wanted:
        assert len([ln for ln in lines if ln.startswith(f"| `{doc_id}` ")]) == 1


def test_ac6_the_full_table_names_each_question_on_the_newest_version(
    capsys, shipped
):
    code, out, err = _run(capsys, "catalog", "--table", "--golden", str(GOLDEN))
    assert code == 0, out
    assert err == ""
    by_id = {}
    for line in out.splitlines()[2:]:
        row = _cells(line)
        by_id[row[1].split("`")[1]] = row
    for doc_id, (family, _) in PAPERS.items():
        assert doc_id in by_id, f"{doc_id} is not in the Support Level table"
        qid = _the_question(shipped, doc_id)
        fam_title, _document, access, latest, fetch, verified, _limit = by_id[doc_id]
        assert fam_title == shipped.families[family].title
        assert (access, latest, fetch) == ("open", NEWEST[doc_id], "direct")
        assert verified == f"{qid} ({NEWEST[doc_id]})"


def test_ac6_readme_states_the_catalogs_own_counts(shipped):
    docs = shipped.documents
    open_docs = [d for d in docs if d.access == "open"]
    families = {d.family for d in docs}
    # the five are among the open documents the status line counts
    assert set(PAPERS) <= {d.id for d in open_docs}
    text = README.read_text(encoding="utf-8")
    readme = " ".join(text.split())
    listed = re.search(r"lists (\d+) documents in (\d+) families", readme)
    opened = re.search(r"The (\d+) open ones", readme)
    assert listed and opened, "the status line no longer states the counts"
    assert (int(listed.group(1)), int(listed.group(2))) == (len(docs), len(families))
    assert int(opened.group(1)) == len(open_docs)
    # five more documents, all open, in families that existed: the gated,
    # member and NDA documents are untouched
    assert len(docs) - len(open_docs) == 20
    # every open document is verified, as the status line says
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    assert not [d.id for d in open_docs if d.id.lower() not in verified]
