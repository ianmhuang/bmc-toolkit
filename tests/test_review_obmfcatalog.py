"""Reviewer acceptance tests for T94 (feature/t94-obmf): the shipped catalog
gains the family ``ocp-obmf`` with OBMF-ICP and its USB binding (AC-1), the
USB binding's Known Limit (AC-2), the notes on both (AC-3), what ``check``
says about two documents without a listing (the offline part of AC-4), the
Golden Questions G135 and G136 (AC-5), and the Support Level table and the
README counts that follow (AC-6).

Only the shipped catalog, docs/golden-questions.md, docs/SUPPORT.md and
README.md are read. Nothing touches the network: ``check`` runs against a
client that refuses every URL. Whether a URL serves the named version, and
whether a cited page says what a row claims, cannot be checked here (AC-4
and the answers of AC-5 are manual).
"""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import support
from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.cli import main

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"
SUPPORT = ROOT / "docs" / "SUPPORT.md"
README = ROOT / "README.md"
MARKER = (
    "<!-- generated below: catalog --table --by-family "
    "--golden docs/golden-questions.md -->"
)

FAMILY = "ocp-obmf"
FAMILY_TITLE = "OCP Open Boot and Management Framework"
PUBLISHER = "Open Compute Project"

# AC-1: id -> (title, versions in publication order with the wiki's dates)
DOCS = {
    "OBMF-ICP": (
        "OCP Open Boot and Management Framework - Interface Consolidation "
        "Protocol (OBMF-ICP) Specification",
        [("0.7", "2025-10-10"), ("0.7.1", "2025-10-30"), ("1.0.0", "2026-10-07")],
    ),
    "OBMF-ICP-USB": (
        "Universal Serial Bus Device Class Specification for OCP Open Boot "
        "and Management Framework - Interface Consolidation Protocol",
        [("0.7", "2025-10-10"), ("0.71", "2025-10-30"), ("1.0", "2026-04-10")],
    ),
}
LATEST = {"OBMF-ICP": "1.0.0", "OBMF-ICP-USB": "1.0"}
QUESTIONS = {"OBMF-ICP": "G135", "OBMF-ICP-USB": "G136"}

OCP_SITE = "https://www.opencompute.org/"
PINNED = re.compile(
    r"https://raw\.githubusercontent\.com/opencomputeproject/ocp-obmf/"
    r"[0-9a-f]{40}/\S+"
)
VERBS = ("find", "section", "page", "table", "render")


@pytest.fixture(scope="module")
def shipped():
    return load_catalog()


def _run(capsys, *argv):
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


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


def _the_doc(shipped, doc_id):
    doc = shipped.get(doc_id)
    assert doc is not None, f"{doc_id} is not in the catalog"
    assert doc.id == doc_id
    return doc


# ------------------------------------------------------------------ AC-1


def test_ac1_the_family_is_declared_after_ocp_nic(shipped):
    assert FAMILY in shipped.families, sorted(shipped.families)
    family = shipped.families[FAMILY]
    assert family.title == FAMILY_TITLE
    assert family.publisher == PUBLISHER
    names = list(shipped.families)
    assert names[names.index("ocp-nic") + 1] == FAMILY
    # the family holds the two and nothing else, the protocol first
    assert [d.id for d in shipped.by_family(FAMILY)] == list(DOCS)
    # no other document of the catalog is an OBMF one
    named = [d.id for d in shipped.documents if "OBMF" in d.id.upper()]
    assert named == list(DOCS)


def test_ac1_the_two_end_the_documents_after_rfc6143(shipped):
    ids = [d.id for d in shipped.documents]
    # T113 (2026-12-27) put five DMTF white papers after them, T118
    # (2026-12-28) the USB 2.0 specification
    assert ids[-9:-6] == ["RFC6143", *DOCS]
    assert len(ids) == len({i.lower() for i in ids})


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac1_entry_is_open_direct_unlisted_with_its_versions(shipped, doc_id):
    title, versions = DOCS[doc_id]
    doc = _the_doc(shipped, doc_id)
    assert doc.family == FAMILY
    assert doc.title == title
    assert (doc.access, doc.fetch) == ("open", "direct")
    assert doc.listing == ""
    assert [(v.version, v.published) for v in doc.versions] == versions
    for v in doc.versions:
        assert v.type == "pdf", v
        assert v.open and not v.wip, v
    assert doc.latest().version == LATEST[doc_id]
    assert doc.latest(include_wip=True).version == LATEST[doc_id]
    assert doc.newest_open().version == LATEST[doc_id]


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac1_release_is_on_opencompute_and_older_ones_are_pinned(shipped, doc_id):
    doc = _the_doc(shipped, doc_id)
    *older, release = doc.versions
    assert release.version == LATEST[doc_id]
    assert release.url.startswith(OCP_SITE), release.url
    assert len(older) == 2
    for v in older:
        # a 40-hex commit, never a branch or a tag: the bytes do not move
        assert PINNED.fullmatch(v.url), (v.version, v.url)
        assert v.url.lower().endswith(".pdf"), v.url


def test_ac1_the_six_urls_are_six_different_files(shipped):
    urls = [v.url for doc_id in DOCS for v in _the_doc(shipped, doc_id).versions]
    assert len(urls) == 6
    assert len(set(urls)) == 6
    others = {
        v.url for d in shipped.documents if d.id not in DOCS for v in d.versions
    }
    assert not others & set(urls)


def test_ac1_no_release_candidate_and_no_mctp_binding(shipped, capsys):
    for doc_id in DOCS:
        for v in _the_doc(shipped, doc_id).versions:
            assert not re.search(r"rc|candidate", v.version, re.I), v.version
            assert not re.search(r"release[-_ %20]*candidate", v.url, re.I), v.url
    # DSP0295 is a Work in Progress: neither a document nor a version
    assert shipped.get("DSP0295") is None
    urls = [v.url for d in shipped.documents for v in d.versions]
    assert not [u for u in urls if "DSP0295" in u.upper()]
    code, out, _ = _run(capsys, "catalog", "DSP0295")
    assert code == 2, out


@pytest.mark.parametrize("name", [FAMILY, "OCP-OBMF"])
def test_ac1_catalog_family_lists_the_two(capsys, name):
    code, out, _ = _run(capsys, "catalog", "--family", name)
    assert code == 0, out
    rows = [ln.split("\t") for ln in out.splitlines()]
    assert [r[1] for r in rows] == list(DOCS)
    for row, doc_id in zip(rows, DOCS, strict=True):
        title, versions = DOCS[doc_id]
        assert row[0] == FAMILY
        assert (row[2], row[3]) == ("open", "direct")
        assert row[4] == LATEST[doc_id]
        assert row[5] == title
        assert row[6] == ";".join(v for v, _ in versions)


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac1_catalog_document_names_the_release_as_latest(capsys, shipped, doc_id):
    code, out, _ = _run(capsys, "catalog", doc_id)
    assert code == 0, out
    lines = out.splitlines()
    title, versions = DOCS[doc_id]
    assert f"document: {doc_id}" in lines
    assert f"title: {title}" in lines
    assert f"family: {FAMILY} ({PUBLISHER})" in lines
    assert "access: open" in lines
    assert "fetch: direct" in lines
    assert f"latest: {LATEST[doc_id]}" in lines
    # no listing: the versions are kept by hand
    (listing,) = [ln for ln in lines if ln.startswith("listing: ")]
    assert listing.startswith("listing: -"), listing
    rows = [ln.split("\t") for ln in lines if ln.startswith("\t")]
    # newest first, every one a published PDF with a URL
    assert [(r[1], r[2]) for r in rows] == list(reversed(versions))
    assert {r[3] for r in rows} == {"pdf"}
    assert {r[4] for r in rows} == {"published"}
    doc = shipped.get(doc_id)
    assert [r[5] for r in rows] == [v.url for v in reversed(doc.versions)]
    assert {r[6] for r in rows} == {"open"}


def test_ac1_nothing_else_came_or_left(shipped):
    assert FAMILY in shipped.families, sorted(shipped.families)
    docs = shipped.documents
    # T113 (2026-12-27) five DMTF white papers and T118 (2026-12-28) the
    # USB 2.0 specification, set aside here
    later = {"DSP2015", "DSP2037", "DSP2054", "DSP2061", "DSP2067", "USB-2.0"}
    assert later <= {d.id for d in docs}
    docs = [d for d in docs if d.id not in later]
    others = [d for d in docs if d.family != FAMILY]
    # the catalog before this change: 145 documents, 125 open, 37 families
    assert len(others) == 145
    assert sum(d.access == "open" for d in others) == 125
    assert len({d.family for d in others}) == 37
    assert len(docs) - len(others) == 2


# ------------------------------------------------------------------ AC-2


def test_ac2_the_usb_binding_records_its_unnumbered_tables(shipped, capsys):
    limits = _the_doc(shipped, "OBMF-ICP-USB").limits
    assert limits.strip()
    assert re.search(r"no (table )?number", limits, re.I), limits
    # table prints `-` where the caption would be
    assert "caption" in limits and re.search(r"(^|\s)`?-`?(\s|$)", limits), limits
    # how to reach a table instead, with the command that shows one
    assert "section" in limits and "page" in limits
    assert "section OBMF-ICP-USB 5.1" in limits
    code, out, _ = _run(capsys, "catalog", "OBMF-ICP-USB")
    assert code == 0, out
    assert f"limits: {limits}" in out.splitlines()
    # a limit is not said twice
    assert limits not in shipped.get("OBMF-ICP-USB").notes


def test_ac2_the_protocol_document_has_no_limit(shipped, capsys):
    assert _the_doc(shipped, "OBMF-ICP").limits == ""
    code, out, _ = _run(capsys, "catalog", "OBMF-ICP")
    assert code == 0, out
    assert not [ln for ln in out.splitlines() if ln.startswith("limits: ")]


# ------------------------------------------------------------------ AC-3


def test_ac3_notes_say_what_each_document_is(shipped):
    icp = _the_doc(shipped, "OBMF-ICP").notes
    # the protocol between the BMC, always the OBMF-ICP Host, and its devices
    assert "BMC" in icp and "OBMF-ICP Host" in icp, icp
    assert "always" in icp, icp
    assert re.search(r"\bdevices?\b", icp), icp
    usb = _the_doc(shipped, "OBMF-ICP-USB").notes
    assert "OBMF-ICP" in usb and "over USB" in usb, usb


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac3_notes_say_the_mctp_binding_is_not_held_yet(shipped, capsys, doc_id):
    notes = _the_doc(shipped, doc_id).notes
    assert "DSP0295" in notes, notes
    assert "MCTP" in notes, notes
    assert "DMTF" in notes and "Work in Progress" in notes, notes
    assert re.search(r"\b(not|n't)\b.*\byet\b", notes), notes
    code, out, _ = _run(capsys, "catalog", doc_id)
    assert code == 0, out
    assert f"notes: {notes}" in out.splitlines()


# ------------------------------------------------- AC-4 (the offline part)


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac4_check_of_one_refuses_with_exit_2(library, capsys, shipped, doc_id):
    assert _the_doc(shipped, doc_id).listing == ""
    code, out, _ = _run(capsys, "check", doc_id)
    assert code == 2, out
    assert out.startswith(f"{doc_id} has no publisher listing")


def test_ac4_check_names_both_on_its_unchecked_line(library, scripted, capsys):
    """Every listing is unreachable here (the scripted client knows no URL);
    the two are still named as unchecked, and no listing is asked for them."""
    code, out, _ = _run(capsys, "check")
    assert code == 0, out
    lines = out.splitlines()
    (unchecked,) = [ln for ln in lines if ln.startswith("unchecked: ")]
    assert unchecked.endswith(" (no publisher listing)")
    names = unchecked[len("unchecked: ") : -len(" (no publisher listing)")]
    names = names.split(", ")
    for doc_id in DOCS:
        assert doc_id in names, unchecked
        for status in ("current", "newer", "unreachable"):
            assert not [ln for ln in lines if ln.startswith(f"{status} {doc_id}")]
    manual = [ln for ln in lines if ln.startswith("unchecked (manual): ")]
    assert not [ln for ln in manual if "OBMF" in ln]
    assert not [url for url in scripted.calls if "obmf" in url.lower()]


# ------------------------------------------------------------------ AC-5


def test_ac5_each_is_verified_by_its_question_on_the_release(shipped):
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    for doc_id, qid in QUESTIONS.items():
        assert verified.get(doc_id.lower()) == [(qid, LATEST[doc_id])], doc_id


def test_ac5_the_group_has_its_own_heading_after_the_ietf_rfcs():
    text = _golden_text()
    groups = []
    for part in text.split("\n## ")[1:]:
        heading = part.splitlines()[0].strip()
        groups.append((heading, [cells[0] for cells in _golden_rows(part)]))
    (at,) = [i for i, (_, ids) in enumerate(groups) if "G135" in ids]
    heading, ids = groups[at]
    assert ids == list(QUESTIONS.values())
    assert heading not in ("IETF RFCs", "Documents", "OpenBMC")
    before_heading, before_ids = groups[at - 1]
    assert before_heading == "IETF RFCs"
    assert before_ids[-1] == "G134"
    # ids are used once, gap-free, and follow file order to the end
    numbers = [int(cells[0][1:]) for cells in _golden_rows(text)]
    assert len(numbers) == len(set(numbers))
    assert sorted(numbers) == list(range(1, max(numbers) + 1))
    assert {135, 136} <= set(numbers)
    later = [n for n in numbers if n > 24]
    assert later == sorted(later)


def _question(qid):
    (cells,) = [c for c in _golden_rows(_golden_text()) if c[0] == qid]
    assert len(cells) == 5, cells
    return cells


def _commands(cell):
    backticked = [c.split() for c in re.findall(r"`([^`]+)`", cell)]
    return [words for words in backticked if words and words[0] in VERBS]


@pytest.mark.parametrize("doc_id", list(DOCS))
def test_ac5_the_row_names_the_release_and_commands_on_the_document(doc_id):
    cells = _question(QUESTIONS[doc_id])
    label = f"{doc_id} {LATEST[doc_id]}"
    assert cells[2] == label
    assert cells[3].startswith(label + ", "), cells[3]
    commands = _commands(cells[4])
    assert commands, cells[4]
    for words in commands:
        assert len(words) >= 3, words
        assert words[1] == doc_id, words
        # the release is the latest version: no --version needed
        assert "--version" not in words, words
    # the answer is read, not only located
    assert any(words[0] in ("page", "table") for words in commands), commands


def test_ac5_g135_cites_the_header_the_status_codes_and_the_host():
    where = _question("G135")[3]
    # who the OBMF-ICP Host is: section 4.2, page 17
    assert re.search(r"\bsection 4\.2\b", where), where
    assert re.search(r"\bpage 17\b", where), where
    assert "OBMF-ICP Host" in where and "BMC" in where
    # the header's fields and the generic status codes: 5.1 and 5.2, page 26
    assert re.search(r"\bsection 5\.1\b", where), where
    assert re.search(r"\bsection 5\.2\b", where), where
    assert re.search(r"\bpage 26\b", where), where
    assert re.search(r"\bstatus\b", where, re.I), where


def test_ac5_g136_cites_the_interface_descriptor():
    where = _question("G136")[3]
    assert re.search(r"\bsection 5\.1\b", where), where
    assert re.search(r"\bpages 9-10\b", where), where
    lowered = where.lower()
    for word in ("class", "subclass", "protocol", "endpoint"):
        assert word in lowered, word
    # the row reaches the table the way the limit says: by section or page
    commands = _commands(_question("G136")[4])
    assert ["section", "OBMF-ICP-USB", "5.1"] in commands, commands


def test_ac5_freshness_records_the_date_and_the_two():
    text = _golden_text()
    assert text.count("\n## Freshness\n") == 1
    fresh = text.split("\n## Freshness\n", 1)[1]
    paragraphs = [p for p in fresh.split("\n\n") if "2026-12-03" in p]
    assert paragraphs, "no Freshness record dated 2026-12-03"
    record = " ".join(" ".join(paragraphs).split())
    assert re.search(r"OBMF-ICP(?!-USB)", record), record
    assert "OBMF-ICP-USB" in record, record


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


def test_ac6_support_md_is_the_generated_table_with_the_new_section(
    shipped, generated
):
    heading = f"## {FAMILY_TITLE}"
    produced = generated.splitlines()
    assert heading in produced
    text = SUPPORT.read_text(encoding="utf-8")
    assert b"\r" not in SUPPORT.read_bytes()
    assert text.count(MARKER) == 1
    body = text.split(MARKER + "\n", 1)[1].lstrip("\n")
    assert body == generated
    assert _family_block(text.splitlines(), heading) == _family_block(
        produced, heading
    )


def test_ac6_the_section_shows_both_as_pass_after_ocp_nic(shipped, generated):
    lines = SUPPORT.read_text(encoding="utf-8").splitlines()
    headings = [ln[3:] for ln in lines if ln.startswith("## ")]
    assert headings.count(FAMILY_TITLE) == 1
    nic_title = shipped.families["ocp-nic"].title
    assert headings[headings.index(FAMILY_TITLE) - 1] == nic_title
    block = _family_block(lines, f"## {FAMILY_TITLE}")
    rows = [_cells(ln) for ln in block if ln.startswith("| `")]
    assert len(rows) == 2
    for row, doc_id in zip(rows, DOCS, strict=True):
        doc = shipped.get(doc_id)
        assert row == [
            f"`{doc_id}` {DOCS[doc_id][0]}",
            "open",
            LATEST[doc_id],
            "PASS",
            doc.limits or "-",
        ]
    # the protocol has no limit, the USB binding shows its own
    assert [row[4] == "-" for row in rows] == [True, False]


def test_ac6_the_full_table_names_each_question_on_the_release(capsys):
    code, out, err = _run(capsys, "catalog", "--table", "--golden", str(GOLDEN))
    assert code == 0, out
    assert err == ""
    by_id = {}
    for line in out.splitlines()[2:]:
        row = _cells(line)
        by_id[row[1].split("`")[1]] = row
    for doc_id, qid in QUESTIONS.items():
        assert doc_id in by_id, f"{doc_id} is not in the Support Level table"
        family, document, access, latest, fetch, verified, _limit = by_id[doc_id]
        assert family == FAMILY_TITLE
        assert document == f"`{doc_id}` {DOCS[doc_id][0]}"
        assert (access, latest, fetch) == ("open", LATEST[doc_id], "direct")
        assert verified == f"{qid} ({LATEST[doc_id]})"


def test_ac6_readme_states_the_documents_families_and_open_ones(shipped):
    docs = shipped.documents
    open_docs = [d for d in docs if d.access == "open"]
    families = {d.family for d in docs}
    # T113 (2026-12-27) five DMTF white papers
    # T118 (2026-12-28) the USB 2.0 specification in a new family
    assert (len(docs), len(families), len(open_docs)) == (153, 39, 133)
    # the gated, member and NDA documents are untouched
    assert len(docs) - len(open_docs) == 20
    text = README.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 200
    readme = " ".join(text.split())
    listed = re.search(r"lists (\d+) documents in (\d+) families", readme)
    opened = re.search(r"The (\d+) open ones", readme)
    assert listed and opened, "the status line no longer states the counts"
    assert (int(listed.group(1)), int(listed.group(2))) == (153, 39)
    assert int(opened.group(1)) == 133
