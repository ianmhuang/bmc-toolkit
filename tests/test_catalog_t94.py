"""The 2026-12-03 catalog batch: OCP's Open Boot and Management Framework,
the Interface Consolidation Protocol (OBMF-ICP) and its USB binding, in a
new family, with their Golden Questions. Shipped files only, no network."""

import re
from pathlib import Path

from bmc_toolkit.spec import support
from bmc_toolkit.spec.catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"
REPO = "https://raw.githubusercontent.com/opencomputeproject/ocp-obmf/"
PINNED = re.compile(re.escape(REPO) + r"[0-9a-f]{40}/")

ICP_TITLE = (
    "OCP Open Boot and Management Framework - Interface Consolidation "
    "Protocol (OBMF-ICP) Specification"
)
USB_TITLE = (
    "Universal Serial Bus Device Class Specification for OCP Open Boot and "
    "Management Framework - Interface Consolidation Protocol"
)
VERSIONS = {
    "OBMF-ICP": [
        ("0.7", "2025-10-10"),
        ("0.7.1", "2025-10-30"),
        ("1.0.0", "2026-10-07"),
    ],
    "OBMF-ICP-USB": [
        ("0.7", "2025-10-10"),
        ("0.71", "2025-10-30"),
        ("1.0", "2026-04-10"),
    ],
}
LATEST_URL = {
    "OBMF-ICP": "https://www.opencompute.org/wp-content/uploads/2026/10/obmf-icp-1-0-0.pdf",
    "OBMF-ICP-USB": "https://www.opencompute.org/documents/obmf-icp-over-usb-1-0-pdf",
}
QUESTIONS = {"G135": ("OBMF-ICP", "1.0.0"), "G136": ("OBMF-ICP-USB", "1.0")}
HEADING = "## Catalog additions of 2026-12-03"


# ---------------------------------------------------------------- AC-1


def test_the_family_is_ocp_and_follows_ocp_nic():
    cat = load_catalog()
    family = cat.families["ocp-obmf"]
    assert (family.title, family.publisher) == (
        "OCP Open Boot and Management Framework",
        "Open Compute Project",
    )
    names = list(cat.families)
    assert names[names.index("ocp-nic") + 1] == "ocp-obmf"


def test_the_two_end_the_documents_with_their_versions():
    # After RFC6143, the last document: Golden groups follow catalog order
    # and ids follow file order (test_review_goldenm8), so a new batch goes
    # last in both files.
    cat = load_catalog()
    ids = [d.id for d in cat.documents]
    at = ids.index("RFC6143")
    assert ids[at + 1 :][:2] == ["OBMF-ICP", "OBMF-ICP-USB"]
    # T113 (2026-12-27) five DMTF white papers, T118 (2026-12-28) USB 2.0 last
    papers = ["DSP2015", "DSP2037", "DSP2054", "DSP2061", "DSP2067"]
    assert ids[at + 3 :] == [*papers, "USB-2.0"]
    titles = {"OBMF-ICP": ICP_TITLE, "OBMF-ICP-USB": USB_TITLE}
    for doc_id, versions in VERSIONS.items():
        doc = cat.get(doc_id)
        assert (doc.family, doc.title) == ("ocp-obmf", titles[doc_id])
        assert (doc.access, doc.fetch, doc.listing) == ("open", "direct", "")
        assert [(v.version, v.published) for v in doc.versions] == versions
        assert all(v.type == "pdf" and not v.wip for v in doc.versions)
        assert doc.latest().version == versions[-1][0], doc_id
        assert doc.versions[-1].url == LATEST_URL[doc_id]
        for v in doc.versions[:-1]:
            assert PINNED.match(v.url), (doc_id, v.version, v.url)


def test_the_release_candidate_and_the_mctp_binding_are_not_listed():
    cat = load_catalog()
    usb = [v.version for v in cat.get("OBMF-ICP-USB").versions]
    assert not any("rc" in v.lower() or "candidate" in v.lower() for v in usb)
    ids = {d.id for d in cat.documents}
    assert "DSP0295" not in ids
    urls = [v.url for d in cat.documents for v in d.versions]
    assert not any("DSP0295" in u for u in urls)


# ---------------------------------------------------------------- AC-2


def test_the_usb_limit_says_its_tables_have_no_number():
    cat = load_catalog()
    limits = cat.get("OBMF-ICP-USB").limits
    assert "no table number" in limits
    assert "table prints - as the caption" in limits
    assert "section OBMF-ICP-USB 5.1" in limits
    assert cat.get("OBMF-ICP").limits == ""


# ---------------------------------------------------------------- AC-3


def test_notes_name_the_bmc_role_and_leave_dsp0295_out():
    cat = load_catalog()
    icp = cat.get("OBMF-ICP").notes
    assert "the BMC, always the OBMF-ICP Host" in icp
    assert "OBMF-ICP carried over USB" in cat.get("OBMF-ICP-USB").notes
    for doc_id in VERSIONS:
        notes = cat.get(doc_id).notes
        assert "DSP0295, the MCTP binding, is a DMTF Work in Progress" in notes
        assert "does not hold yet" in notes


# ---------------------------------------------------------------- AC-5


def test_each_is_verified_by_its_own_question_on_the_release():
    cat = load_catalog()
    verified, problems = support.read_golden(GOLDEN, cat)
    assert problems == []
    for qid, (doc_id, version) in QUESTIONS.items():
        assert verified[doc_id.lower()] == [(qid, version)], doc_id
    text = GOLDEN.read_text("utf-8")
    start = text.index(HEADING)
    assert text.index("## IETF RFCs") < start
    section = text[start : text.index("## OpenBMC")]
    for qid, (doc_id, version) in QUESTIONS.items():
        (row,) = [ln for ln in section.splitlines() if ln.startswith(f"| {qid} |")]
        cells = row.split(" | ")
        assert cells[2] == f"{doc_id} {version}", qid
        assert cells[3].startswith(f"{doc_id} {version}, section "), qid
        assert "page" in cells[3], qid
        commands = cells[4].split("`")[1::2]
        assert commands and all(f" {doc_id} " in c for c in commands), qid
    fresh = text[text.index("## Freshness") :]
    assert "On 2026-12-03" in fresh
    for doc_id in VERSIONS:
        assert doc_id in fresh, doc_id


# ---------------------------------------------------------------- AC-6


def test_support_has_an_obmf_section_after_ocp_nic():
    cat = load_catalog()
    lines = (ROOT / "docs" / "SUPPORT.md").read_text("utf-8").splitlines()
    headings = [ln for ln in lines if ln.startswith("## ")]
    at = headings.index("## OCP Open Boot and Management Framework")
    assert headings[at - 1] == "## OCP NIC 3.0"
    titles = {"OBMF-ICP": ICP_TITLE, "OBMF-ICP-USB": USB_TITLE}
    for doc_id, versions in VERSIONS.items():
        (row,) = [ln for ln in lines if ln.startswith(f"| `{doc_id}` ")]
        limit = cat.get(doc_id).limits or "-"
        latest = versions[-1][0]
        assert row == (
            f"| `{doc_id}` {titles[doc_id]} | open | {latest} | PASS | {limit} |"
        )


def test_readme_counts_the_catalog():
    docs = load_catalog().documents
    readme = " ".join((ROOT / "README.md").read_text("utf-8").split())
    total = len(docs)
    open_docs = sum(d.access == "open" for d in docs)
    families = len({d.family for d in docs})
    # T94 (2026-12-03) two OBMF documents in a new family
    # T113 (2026-12-27) five DMTF white papers
    # T118 (2026-12-28) the USB 2.0 specification in a new family
    assert (total, open_docs, families) == (153, 133, 39)
    assert f"lists {total} documents in {families} families" in readme
    assert f"The {open_docs} open ones" in readme
