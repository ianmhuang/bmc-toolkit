"""The older versions of the NVM Command Set and the PCIe Transport
specifications (2026-12-22): which ones, their dates, that the newest is
still the default, and what limits and docs/CATALOG.md say. Shipped files
only, no network."""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec.catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]
UPLOADS = "https://nvmexpress.org/wp-content/uploads/"

VERSIONS = {
    "NVME-NVM": [
        ("1.0", "2021-06-02"),
        ("1.0a", "2021-07-26"),
        ("1.0b", "2021-12-18"),
        ("1.0c", "2022-10-03"),
        ("1.0d", "2023-12-28"),
        ("1.0e", "2024-07-29"),
        ("1.1", "2024-08-05"),
        ("1.2", "2025-08-01"),
        ("1.3", "2026-07-31"),
    ],
    "NVME-PCIE": [
        ("1.0", "2021-06-02"),
        ("1.0a", "2021-07-26"),
        ("1.0b", "2021-12-18"),
        ("1.0c", "2022-10-03"),
        ("1.0d", "2023-12-27"),
        ("1.0e", "2024-07-01"),
        ("1.1", "2024-08-05"),
        ("1.2", "2025-03-11"),
        ("1.3", "2025-08-01"),
        ("1.4", "2026-07-31"),
    ],
}


@pytest.mark.parametrize("doc_id", list(VERSIONS))
def test_every_version_since_1_0_is_listed_and_the_newest_is_the_default(doc_id):
    doc = load_catalog().get(doc_id)
    assert [(v.version, v.published) for v in doc.versions] == VERSIONS[doc_id]
    assert doc.latest().version == VERSIONS[doc_id][-1][0]
    assert all(v.open and v.type == "pdf" for v in doc.versions)


@pytest.mark.parametrize("doc_id", list(VERSIONS))
def test_each_url_is_the_publishers_and_names_its_version_and_date(doc_id):
    doc = load_catalog().get(doc_id)
    urls = [v.url for v in doc.versions]
    assert len(set(urls)) == len(urls)
    for v in doc.versions:
        assert v.url.startswith(UPLOADS), v.version
        name = v.url[len(UPLOADS) :]
        date = re.search(r"(\d{4})\.(\d\d)\.(\d\d)", name)
        assert "-".join(date.groups()) == v.published, name
        if (doc_id, v.version) == ("NVME-NVM", "1.0"):
            continue  # its file name carries no version; the PDF cover does
        stem = name[: date.start()].replace("_", ".")
        assert re.search(rf"-{re.escape(v.version)}-", stem), name


def test_limits_name_the_diagrams_of_the_older_versions_and_the_cut_tables():
    cat = load_catalog()
    nvm = cat.get("NVME-NVM").limits
    assert "Figures 116 and 118 in 1.0 to 1.0e, 149 and 151 in 1.1 and 1.2" in nvm
    assert nvm.startswith("In 1.3, Figures 157 and 159 ")
    assert "In every version some tables cut by a page break" in nvm
    assert "Figure 49 of 1.0b, pages 33 and 34" in nvm
    assert "Figure 6 (pages 10 and 11 in every version)" in cat.get("NVME-PCIE").limits


def test_catalog_md_says_how_far_back_each_nvme_document_goes():
    text = " ".join((ROOT / "docs" / "CATALOG.md").read_text("utf-8").split())
    assert (
        "The NVM Command Set (`NVME-NVM`) and the PCIe Transport (`NVME-PCIE`) "
        "do go back to 1.0"
    ) in text
    assert "(`NVME-BASE`) starts at 1.3d" in text
    assert load_catalog().get("NVME-BASE").versions[0].version == "1.3d"
