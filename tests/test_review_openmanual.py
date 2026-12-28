"""Reviewer acceptance tests for T118, AC-2 on a catalog of its own: an open
document the tool does not download gets the publisher's page, the version's
notes and the ``add`` command, and every other document keeps the Drop-in
instruction it had (the save path and ``scan``).

Black-box through the CLI with ``--catalog``; the client records what it is
asked for and refuses it, the Library is under ``tmp_path``.
"""

import pytest

from bmc_toolkit.spec import cli
from bmc_toolkit.spec.cli import main
from bmc_toolkit.spec.library import Library
from tests.conftest import MINI_CATALOG

FREE_PAGE = "https://example.test/free/download-page"
FREE_NOTES = "The page offers one archive; the document is free_31.pdf inside it."
DSP0236_URL = "https://example.test/DSP0236_1.3.3.pdf"

# Appended to MINI_CATALOG (DSP0236 open direct, IPMI, BUNDLE, SECRET
# confidential manual with a URL):
#   FREE  open manual, one version with the publisher's page and notes
#   BUS   open direct, 1.3.1 open, 1.5 gated without a URL
EXTRA = f"""
[[documents]]
id = "FREE"
family = "vendor"
title = "A free document inside an archive"
access = "open"
fetch = "manual"

[[documents.versions]]
version = "3.1"
url = "{FREE_PAGE}"
type = "pdf"
published = "2021-05-05"
notes = "{FREE_NOTES}"

[[documents]]
id = "BUS"
family = "mctp"
title = "A bus specification whose newest revision is gated"
access = "open"
fetch = "direct"

[[documents.versions]]
version = "1.3.1"
url = "https://example.test/bus-1.3.1.pdf"
type = "pdf"
published = "2015-03-13"

[[documents.versions]]
version = "1.5"
url = ""
type = "pdf"
published = "2025-01-01"
access = "gated"
"""


class Refusing:
    """An HTTP client that records every URL and answers none."""

    def __init__(self):
        self.urls: list[str] = []

    def __call__(self, url):
        self.urls.append(url)
        raise OSError("no network in this test")


@pytest.fixture
def cat_file(tmp_path):
    path = tmp_path / "catalog.toml"
    path.write_text(MINI_CATALOG + EXTRA, encoding="utf-8", newline="")
    return path


@pytest.fixture
def net(tmp_path, monkeypatch):
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "library"))
    client = Refusing()
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    return client


@pytest.fixture
def lib(tmp_path):
    return Library(tmp_path / "library")


def _run(capsys, cat_file, *argv):
    code = main(["--catalog", str(cat_file), *argv])
    return code, capsys.readouterr().out.splitlines()


def _save_line(lib, family, doc_id, version):
    return f"Save it as: {lib.version_dir(family, doc_id, version) / 'original.pdf'}"


def test_ac2_only_the_open_manual_document_gets_the_new_instruction(
    cat_file, net, lib, capsys
):
    # a confidential manual version: tier, save path, scan, as before
    code, lines = _run(capsys, cat_file, "fetch", "SECRET")
    assert code == 2
    assert lines == [
        "SECRET 0.9 is confidential: the tool does not download it.",
        "Obtain 'A confidential datasheet' version 0.9 from vendor.",
        _save_line(lib, "vendor", "SECRET", "0.9"),
        "Then run: bmcspec scan",
        "no open version is listed",
    ]
    # a gated latest of a downloaded document: the same, and the open one
    code, lines = _run(capsys, cat_file, "fetch", "BUS")
    assert code == 2
    assert lines == [
        "BUS 1.5 is gated: the tool does not download it.",
        "Obtain 'A bus specification whose newest revision is gated' "
        "version 1.5 from mctp.",
        _save_line(lib, "mctp", "BUS", "1.5"),
        "Then run: bmcspec scan",
        "newest open version: 1.3.1; fetch it with --version 1.3.1",
    ]
    assert net.urls == []
    # a download that fails: the URL, the save path and scan, as before
    code, lines = _run(capsys, cat_file, "fetch", "DSP0236")
    assert code == 2
    assert "failed DSP0236 1.3.3" in lines
    at = lines.index(f"Open in a browser: {DSP0236_URL}")
    assert lines[at + 1 : at + 3] == [
        _save_line(lib, "mctp", "DSP0236", "1.3.3"),
        "Then run: bmcspec scan",
    ]
    assert net.urls[0] == DSP0236_URL

    # the open manual document: its page, its notes, the add command, and
    # no file of the publisher's to save under the Library's own name
    net.urls.clear()
    code, lines = _run(capsys, cat_file, "fetch", "FREE")
    assert code == 2
    assert lines[0].startswith("FREE 3.1 ")
    assert FREE_PAGE in " ".join(lines).split()
    assert FREE_NOTES in lines
    (add,) = [ln for ln in lines if "bmcspec add " in ln]
    assert "--document FREE" in add and "--version 3.1" in add
    assert not any(ln.startswith("Save it as: ") for ln in lines), lines
    assert "failed FREE 3.1" not in lines
    assert net.urls == []


@pytest.mark.parametrize(
    "argv",
    [
        ["find", "FREE", "anything"],
        ["section", "FREE", "1"],
        ["page", "FREE", "1"],
        ["table", "FREE", "--page", "1"],
    ],
    ids=lambda a: a[0],
)
def test_ac2_a_reading_command_prints_the_same_and_stays_off_the_network(
    cat_file, net, lib, capsys, argv
):
    code, lines = _run(capsys, cat_file, *argv)
    assert code == 2, lines
    assert FREE_PAGE in " ".join(lines).split()
    assert FREE_NOTES in lines
    (add,) = [ln for ln in lines if "bmcspec add " in ln]
    assert "--document FREE" in add and "--version 3.1" in add
    assert not any(ln.startswith("Save it as: ") for ln in lines), lines
    assert net.urls == []
