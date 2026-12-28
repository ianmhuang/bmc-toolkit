"""The 2026-12-27 catalog batch: five DMTF white papers, on the PMCI
architecture, MCTP packets and PLDM device models, with their Golden
Questions. Shipped files only, no network."""

from pathlib import Path

import pytest

from bmc_toolkit.spec import support
from bmc_toolkit.spec.catalog import CatalogError, load_catalog

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "bmc_toolkit" / "spec" / "catalog.toml"
GOLDEN = ROOT / "docs" / "golden-questions.md"
DOCUMENTS = "https://www.dmtf.org/sites/default/files/standards/documents/"

VERSIONS = {
    "DSP2015": [
        ("1.0.0", "2007-07-23"),
        ("2.0.0", "2019-09-25"),
        ("2.1.0", "2022-04-13"),
        ("2.2.0", "2024-05-06"),
        ("2.3.0", "2025-06-06"),
    ],
    "DSP2037": [("1.0.0", "2014-02-20")],
    "DSP2054": [("1.0.0", "2019-12-18")],
    "DSP2061": [("1.0.0", "2023-06-13"), ("1.0.1", "2024-10-01")],
    "DSP2067": [("1.0.0", "2024-06-24")],
}
FAMILY = {
    "DSP2015": "mctp",
    "DSP2037": "mctp",
    "DSP2054": "pldm",
    "DSP2061": "pldm",
    "DSP2067": "pldm",
}
QUESTIONS = {
    "G137": "DSP2015",
    "G138": "DSP2037",
    "G139": "DSP2054",
    "G140": "DSP2061",
    "G141": "DSP2067",
}


def _comment():
    text = CATALOG.read_text("utf-8")
    part = text[text.index("DMTF left out") : text.index("[listings.dmtf]")]
    return " ".join(part.replace("#", " ").split())


# ---------------------------------------------------------------- AC-1


@pytest.mark.parametrize("doc_id", list(VERSIONS))
def test_every_version_is_listed_and_the_newest_is_the_default(doc_id):
    doc = load_catalog().get(doc_id)
    assert (doc.family, doc.access, doc.fetch) == (FAMILY[doc_id], "open", "direct")
    assert [(v.version, v.published) for v in doc.versions] == VERSIONS[doc_id]
    assert doc.latest().version == VERSIONS[doc_id][-1][0]
    for v in doc.versions:
        # DMTF's file name of the first DSP2015 carries no version
        bare = (doc_id, v.version) == ("DSP2015", "1.0.0")
        name = f"{doc_id}.pdf" if bare else f"{doc_id}_{v.version}.pdf"
        assert (v.url, v.type) == (DOCUMENTS + name, "pdf")


def test_the_five_left_not_taken_and_dsp2016_stays_with_its_reason():
    cat = load_catalog()
    comment = _comment()
    for dsp in VERSIONS:
        assert dsp in cat.dmtf_listed()
        assert not cat.dmtf_not_taken_covers(dsp), dsp
        assert dsp not in comment, dsp
    assert "DSP2016" in cat.dmtf_not_taken
    assert cat.get("DSP2016") is None
    assert "DSP2016, of 2007, which the MCTP base specification covers" in comment


@pytest.mark.parametrize("dsp", list(VERSIONS))
def test_a_not_taken_entry_naming_one_is_refused(tmp_path, dsp):
    text = CATALOG.read_text("utf-8")
    path = tmp_path / "catalog.toml"
    bad = text.replace('"DSP2016",', f'"DSP2016", "{dsp}",', 1)
    path.write_text(bad, "utf-8")
    refusal = f"'{dsp}' is the listing of {dsp}, which the catalog takes"
    with pytest.raises(CatalogError, match=refusal):
        load_catalog(path)


# ---------------------------------------------------------------- AC-2


@pytest.mark.parametrize(
    ("doc_id", "version", "words"),
    [
        ("DSP2015", "1.0.0", "1.0.0a"),
        ("DSP2015", "2.2.0", "2024-06-04"),
        ("DSP2061", "1.0.1", "2024-09-19"),
        ("DSP2067", "1.0.0", "2024-06-04"),
    ],
)
def test_a_version_whose_cover_differs_from_dmtfs_page_says_so(doc_id, version, words):
    doc = load_catalog().get(doc_id)
    (v,) = [v for v in doc.versions if v.version == version]
    assert "cover" in v.notes and words in v.notes


# ---------------------------------------------------------------- AC-3


def test_each_is_verified_by_its_own_question_on_the_newest_version():
    cat = load_catalog()
    verified, problems = support.read_golden(GOLDEN, cat)
    assert problems == []
    text = GOLDEN.read_text("utf-8")
    start = text.index("## Catalog additions of 2026-12-27")
    assert text.index("## Catalog additions of 2026-12-03") < start
    section = text[start : text.index("## OpenBMC")]
    for qid, doc_id in QUESTIONS.items():
        newest = VERSIONS[doc_id][-1][0]
        assert verified[doc_id.lower()] == [(qid, newest)], qid
        (row,) = [ln for ln in section.splitlines() if ln.startswith(f"| {qid} |")]
        cells = row.split(" | ")
        assert cells[2] == f"{doc_id} {newest}", qid
        assert cells[3].startswith(f"{doc_id} {newest}, section "), qid
        assert ", page" in cells[3], qid
        commands = cells[4].split("`")[1::2]
        assert commands and all(f" {doc_id} " in c for c in commands), qid


# ---------------------------------------------------------------- AC-4, AC-5


def test_limits_name_the_tables_that_print_wrongly():
    cat = load_catalog()
    assert "Figures 1 to 7, pages 16 and 19-22" in cat.get("DSP2015").limits
    assert "without the Byte n labels" in cat.get("DSP2037").limits
    nic = cat.get("DSP2054").limits
    assert "page 43 the Port #2 table is Figure 23 but prints Figure 22" in nic
    assert "column heads of Table 4 (page 25)" in nic
    accelerator = cat.get("DSP2061").limits
    assert accelerator.startswith("In 1.0.1, ")
    assert "column heads of Table 3 (page 21)" in accelerator
    assert "Figure 7 (page 24" in cat.get("DSP2067").limits


@pytest.mark.parametrize("doc_id", list(VERSIONS))
def test_notes_say_it_is_a_white_paper_and_where_the_definitions_are(doc_id):
    cat = load_catalog()
    notes = cat.get(doc_id).notes
    assert notes.startswith("A DMTF white paper: ")
    assert "the definitions are in " in notes
    named = [w.strip("(),.;") for w in notes.split() if "DSP0" in w]
    assert named
    for dsp in named:
        assert cat.get(dsp) is not None, dsp


# ---------------------------------------------------------------- AC-6


def test_support_lists_each_as_verified_with_its_limits():
    cat = load_catalog()
    lines = (ROOT / "docs" / "SUPPORT.md").read_text("utf-8").splitlines()
    for doc_id, versions in VERSIONS.items():
        doc = cat.get(doc_id)
        (row,) = [ln for ln in lines if ln.startswith(f"| `{doc_id}` ")]
        assert row == (
            f"| `{doc_id}` {doc.title} | open | {versions[-1][0]} | PASS "
            f"| {doc.limits} |"
        )
