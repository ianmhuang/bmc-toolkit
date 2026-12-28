"""Reviewer acceptance tests for T112: the shipped catalog holds the older
versions of the NVM Command Set (NVME-NVM) and the PCIe Transport
(NVME-PCIE) specifications.

AC-1: every version since 1.0 is listed and can be fetched by its version
string. AC-2 (the part that needs no network): each new entry is the
publisher's PDF, its `published` is the date in the file name as for
NVME-BASE, and the file name carries the version. AC-3: without a version
the newest is still the one fetched and the one answered from, and the
Golden Questions still sit on it.

Black-box through `bmc_toolkit.spec.cli.main` with a scripted HTTP client on
the `CLIENT_FACTORY` seam: it refuses every URL outside the publisher's
upload directory, so no test reaches the network. The Library is under
tmp_path. What the publisher's site lists, the HTTP status of each file and
the PDF covers (the rest of AC-1 and AC-2) cannot be checked here.
"""

import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import cli, support
from bmc_toolkit.spec import fetch as fetch_mod
from bmc_toolkit.spec import listing as listing_mod
from bmc_toolkit.spec.catalog import load_catalog
from bmc_toolkit.spec.library import Holding, Library, answering_holding

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs" / "golden-questions.md"
UPLOADS = "https://nvmexpress.org/wp-content/uploads/"
PDF = b"%PDF-1.7\n%review\n" + b"z" * 400
NAME_DATE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})")

# the versions this change adds, oldest first
ADDED = {
    "NVME-NVM": ["1.0", "1.0a", "1.0b", "1.0c", "1.0d", "1.0e", "1.1", "1.2"],
    "NVME-PCIE": ["1.0", "1.0a", "1.0b", "1.0c", "1.0d", "1.0e", "1.1"],
}
# the versions develop already held, with their file names and dates
HELD_BEFORE = {
    "NVME-NVM": [
        (
            "1.3",
            "NVM-Express-NVM-Command-Set-Specification-Revision-1.3-"
            "Ratified-2026.07.31.pdf",
            "2026-07-31",
        ),
    ],
    "NVME-PCIE": [
        (
            "1.2",
            "NVM-Express-PCI-Express-Transport-Specification-Revision-1.2-"
            "2025.03.11-Ratified.pdf",
            "2025-03-11",
        ),
        (
            "1.3",
            "NVM-Express-NVMe-over-PCIe-Transport-Specification-Revision-1.3-"
            "2025.08.01-Ratified.pdf",
            "2025-08-01",
        ),
        (
            "1.4",
            "NVM-Express-NVMe-over-PCIe-Transport-Specification-Revision-1.4-"
            "Ratified-2026.07.31.pdf",
            "2026-07-31",
        ),
    ],
}
NEWEST = {"NVME-NVM": "1.3", "NVME-PCIE": "1.4"}
QUESTION = {"NVME-NVM": "G108", "NVME-PCIE": "G32"}
EVERY_ADDED = [(doc_id, v) for doc_id, versions in ADDED.items() for v in versions]


class Publisher:
    """Serves a PDF for any .pdf under the publisher's upload directory and
    refuses every other URL (the Wayback Machine included)."""

    def __init__(self, down=False):
        self.down = down
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if self.down or not (url.startswith(UPLOADS) and url.endswith(".pdf")):
            raise OSError(f"no route to {url}")
        return fetch_mod.Response(200, {"content-type": "application/pdf"}, PDF)


@pytest.fixture(scope="module")
def shipped():
    return load_catalog()


@pytest.fixture
def lib_root(tmp_path, monkeypatch):
    root = tmp_path / "library"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))
    return root


@pytest.fixture
def publisher(monkeypatch):
    client = Publisher()
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    return client


def run(capsys, *argv):
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


# ------------------------------------------------------------------ AC-1


@pytest.mark.parametrize("doc_id", list(ADDED))
def test_ac1_the_catalog_lists_every_version_since_1_0_oldest_first(shipped, doc_id):
    doc = shipped.get(doc_id)
    held = [v for v, _, _ in HELD_BEFORE[doc_id]]
    assert [v.version for v in doc.versions] == ADDED[doc_id] + held
    # publication order: the dates never go backwards along the list
    dates = [v.published for v in doc.versions]
    assert dates == sorted(dates), doc_id
    # the entries develop held are as they were
    for version, name, published in HELD_BEFORE[doc_id]:
        ver = doc.find_version(version)
        assert ver.url == UPLOADS + name, (doc_id, version)
        assert ver.published == published, (doc_id, version)


@pytest.mark.parametrize("doc_id", list(ADDED))
def test_ac1_the_catalog_command_prints_a_row_for_every_version(capsys, doc_id):
    code, out = run(capsys, "catalog", doc_id)
    assert code == cli.EXIT_OK, out
    rows = [ln.split("\t") for ln in out.split("versions:\n", 1)[1].splitlines()]
    printed = [cells[1] for cells in rows]
    every = ADDED[doc_id] + [v for v, _, _ in HELD_BEFORE[doc_id]]
    # newest first
    assert printed == every[::-1]
    for cells in rows:
        assert cells[3] == "pdf" and cells[4] == "published", cells
        assert cells[5].startswith(UPLOADS), cells
        assert cells[6] == "open", cells


@pytest.mark.parametrize("doc_id, version", EVERY_ADDED)
def test_ac1_an_older_version_is_fetched_by_its_version_string(
    capsys, lib_root, publisher, shipped, doc_id, version
):
    code, out = run(capsys, "fetch", doc_id, "--version", version, "--no-extract")
    assert code == cli.EXIT_OK, out
    assert f"fetched {doc_id} {version} via direct" in out.splitlines()
    # one request, to the publisher's own file
    assert len(publisher.calls) == 1, publisher.calls
    assert publisher.calls[0].startswith(UPLOADS)
    holding = Library(lib_root).find(doc_id, version)
    assert holding is not None
    assert holding.meta["url"] == publisher.calls[0]
    assert holding.original.read_bytes() == PDF
    # nothing else came along
    assert [h.version for h in Library(lib_root).holdings()] == [version]


def test_ac1_a_version_the_catalog_does_not_know_is_still_refused(
    capsys, lib_root, publisher
):
    code, out = run(capsys, "fetch", "NVME-NVM", "--version", "0.9", "--no-extract")
    assert code == cli.EXIT_ACTION
    assert "NVME-NVM: unknown version '0.9'" in out
    known = "Known: " + ", ".join(ADDED["NVME-NVM"] + ["1.3"]) + "."
    assert known in out
    assert publisher.calls == []


def test_ac1_a_network_failure_on_an_older_version_names_its_url(
    capsys, lib_root, monkeypatch, shipped
):
    client = Publisher(down=True)
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    code, out = run(capsys, "fetch", "NVME-PCIE", "--version", "1.0", "--no-extract")
    assert code == cli.EXIT_ACTION
    assert "failed NVME-PCIE 1.0" in out.splitlines()
    url = shipped.get("NVME-PCIE").find_version("1.0").url
    assert f"Open in a browser: {url}" in out.splitlines()
    assert Library(lib_root).find("NVME-PCIE", "1.0") is None


# ------------------------------------------------------------------ AC-2


@pytest.mark.parametrize("doc_id, version", EVERY_ADDED)
def test_ac2_a_new_entry_is_the_publishers_pdf_dated_by_its_file_name(
    shipped, doc_id, version
):
    ver = shipped.get(doc_id).find_version(version)
    assert ver is not None, (doc_id, version)
    assert ver.type == "pdf" and ver.open and not ver.wip
    assert ver.url.startswith(UPLOADS) and ver.url.endswith(".pdf"), ver.url
    name = ver.url[len(UPLOADS) :]
    assert "/" not in name, name
    dated = NAME_DATE.search(name)
    assert dated is not None, name
    assert ver.published == "-".join(dated.groups()), name
    # the file name carries the version, read by the parser refresh uses;
    # the publisher's name of the first NVM Command Set file has none
    # (change.md: the maintainer approved that one exception)
    want = "" if (doc_id, version) == ("NVME-NVM", "1.0") else version
    assert listing_mod.nvme_version_of_url(ver.url) == want, name


def test_ac2_published_follows_the_file_name_as_nvme_base_does(shipped):
    """The convention AC-2 names: where an NVME-BASE file name holds a date,
    `published` is that date. The two documents follow it for every
    version, old and new."""
    for doc_id in ("NVME-BASE", "NVME-NVM", "NVME-PCIE"):
        checked = 0
        for ver in shipped.get(doc_id).versions:
            dated = NAME_DATE.search(ver.url.rsplit("/", 1)[-1])
            if dated is None:
                continue
            assert ver.published == "-".join(dated.groups()), (doc_id, ver.version)
            checked += 1
        if doc_id == "NVME-BASE":
            assert checked > 0
        else:
            assert checked == len(shipped.get(doc_id).versions), doc_id


def test_ac2_no_two_nvme_versions_share_a_file(shipped):
    urls = [v.url for d in shipped.by_family("nvme") for v in d.versions]
    assert len(urls) == len(set(urls))
    # and no file of one document is listed under the other
    nvm = {v.url for v in shipped.get("NVME-NVM").versions}
    pcie = {v.url for v in shipped.get("NVME-PCIE").versions}
    assert all("Command-Set" in u[len(UPLOADS) :] for u in nvm)
    assert all("Transport" in u[len(UPLOADS) :] for u in pcie)


# ------------------------------------------------------------------ AC-3


@pytest.mark.parametrize("doc_id", list(ADDED))
def test_ac3_fetch_without_a_version_still_takes_the_newest(
    capsys, lib_root, publisher, doc_id
):
    code, out = run(capsys, "fetch", doc_id, "--no-extract")
    assert code == cli.EXIT_OK, out
    newest, name, _ = HELD_BEFORE[doc_id][-1]
    assert newest == NEWEST[doc_id]
    assert f"fetched {doc_id} {newest} via direct" in out.splitlines()
    assert publisher.calls == [UPLOADS + name]
    assert [h.version for h in Library(lib_root).holdings()] == [newest]


@pytest.mark.parametrize("doc_id", list(ADDED))
def test_ac3_the_newest_answers_when_older_versions_are_held_too(
    capsys, lib_root, publisher, shipped, doc_id
):
    """The newest is fetched first and the older ones after it, so the most
    recently fetched holding is an old one; the version a reading command
    answers from without --version is still the newest."""
    oldest, last_added = ADDED[doc_id][0], ADDED[doc_id][-1]
    for argv in ([], ["--version", oldest], ["--version", last_added]):
        code, out = run(capsys, "fetch", doc_id, *argv, "--no-extract")
        assert code == cli.EXIT_OK, out
    held = [h for h in Library(lib_root).holdings() if h.document == doc_id]
    assert len(held) == 3
    doc = shipped.get(doc_id)
    assert answering_holding(doc, held).version == NEWEST[doc_id]
    assert doc.latest().version == NEWEST[doc_id]
    code, out = run(capsys, "catalog", doc_id)
    assert f"latest: {NEWEST[doc_id]}" in out.splitlines()


@pytest.mark.parametrize(
    "doc_id, older, newer",
    [
        ("NVME-NVM", "1.0e", "1.1"),
        ("NVME-NVM", "1.0", "1.0a"),
        ("NVME-NVM", "1.1", "1.2"),
        ("NVME-PCIE", "1.0e", "1.1"),
        ("NVME-PCIE", "1.0c", "1.0d"),
        ("NVME-PCIE", "1.0", "1.0a"),
    ],
)
def test_ac3_among_older_versions_alone_the_later_one_answers(
    tmp_path, shipped, doc_id, older, newer
):
    """Without the newest in the Library, the held version the catalog
    dates latest answers, whichever was fetched last: here the older one
    was fetched a year after the newer one."""
    doc = shipped.get(doc_id)
    held = [
        Holding("nvme", doc_id, older, tmp_path / older, {"fetched_at": "2026-12-22"}),
        Holding("nvme", doc_id, newer, tmp_path / newer, {"fetched_at": "2025-12-22"}),
    ]
    assert answering_holding(doc, held).version == newer
    assert answering_holding(doc, held[::-1]).version == newer


@pytest.mark.parametrize("doc_id", list(ADDED))
def test_ac3_the_golden_question_still_sits_on_the_newest_version(shipped, doc_id):
    verified, problems = support.read_golden(GOLDEN, shipped)
    assert problems == []
    pairs = verified.get(doc_id.lower())
    assert (QUESTION[doc_id], NEWEST[doc_id]) in pairs
    assert {version for _, version in pairs} == {NEWEST[doc_id]}
