"""Acceptance tests for "The plugin installs its packages without pip", the
helper's part of AC-5: when a third-party package is missing, the helper says
that a session installs it, and no longer names only a ``pip`` command, which
cannot work on a Python without ``pip``.

Black-box through ``main``; the network is the scripted client of conftest.
"""

import sys

import pytest

from bmc_toolkit.spec import extract as extract_mod
from bmc_toolkit.spec.cli import main
from tests import pdfgen
from tests.conftest import PDF_BYTES, ok

URL = "https://example.test/DSP0236_1.3.3.pdf"


def run(capsys, *argv, catalog_file):
    code = main(["--catalog", str(catalog_file), *argv])
    return code, capsys.readouterr().out


def advice(out, missing):
    """What the helper says after naming what is missing."""
    lines = [ln for ln in out.splitlines() if missing in ln]
    assert len(lines) == 1, out
    return lines[0].split(missing, 1)[1]


def test_a_failed_extraction_says_that_a_session_installs_the_package(
    catalog_file, library, scripted, capsys, monkeypatch
):
    def no_package(*_args, **_kwargs):
        raise ImportError("No module named 'pypdfium2'")

    monkeypatch.setattr(extract_mod, "extract_pdf", no_package)
    scripted.responses[URL] = ok(PDF_BYTES)
    code, out = run(capsys, "fetch", "DSP0236", catalog_file=catalog_file)
    assert code == 0, out
    assert "session" in advice(out, "No module named 'pypdfium2'"), out


def test_table_says_that_a_session_installs_the_package(
    catalog_file, library, scripted, tmp_path, capsys, monkeypatch
):
    pytest.importorskip("pypdfium2")
    lines = ["1 Intro", "nothing ruled here"]
    page = pdfgen.plain_page(lines)
    path = pdfgen.write_pdf(tmp_path / "a.pdf", [page], bookmarks=[(0, lines[0], 0)])
    scripted.responses[URL] = ok(path.read_bytes())
    code, out = run(capsys, "fetch", "DSP0236", catalog_file=catalog_file)
    assert code == 0 and "failed" not in out, out
    # the real import path: a None entry makes ``import pdfplumber`` fail
    monkeypatch.setitem(sys.modules, "pdfplumber", None)
    argv = ["table", "DSP0236", "--page", "1"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 2, out
    assert "session" in advice(out, "pdfplumber"), out
