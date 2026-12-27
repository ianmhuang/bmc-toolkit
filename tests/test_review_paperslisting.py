"""Reviewer acceptance tests for T113 against DMTF's listing (AC-1): the
five white papers are in the catalog "with every version DMTF lists", so
``refresh DOC`` has nothing to add, confirm or change when DMTF's per-DSP
page lists those versions; ``check DOC`` prints ``current`` with the newest
one; and the published-documents page reports none of the five as unlisted
while DSP2016 and DSP2072 stay covered by ``not_taken``.

A copy of the shipped catalog and a scripted HTTP client stand in for
dmtf.org: nothing touches the network, so this says nothing about what
DMTF serves (AC-2).
"""

import datetime
from pathlib import Path

import pytest

from bmc_toolkit.spec import cli
from bmc_toolkit.spec import listing as listing_mod
from bmc_toolkit.spec import refresh as refresh_mod
from bmc_toolkit.spec.catalog import load_catalog
from tests.conftest import ScriptedClient, ok

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "bmc_toolkit" / "spec" / "catalog.toml"
FILES = "https://www.dmtf.org/sites/default/files/standards/documents"
PUBLISHED = listing_mod.DMTF_PUBLISHED

# id -> the versions DMTF lists, oldest first
PAPERS = {
    "DSP2015": ("1.0.0", "2.0.0", "2.1.0", "2.2.0", "2.3.0"),
    "DSP2037": ("1.0.0",),
    "DSP2054": ("1.0.0",),
    "DSP2061": ("1.0.0", "1.0.1"),
    "DSP2067": ("1.0.0",),
}
NEWEST = {dsp: versions[-1] for dsp, versions in PAPERS.items()}
NOTHING = "summary: add 0, confirm 0, changed 0, unreachable 0"
KINDS = ("add ", "confirm ", "changed ", "unreachable ", "unlisted ")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# ------------------------------------------------------------- fixtures


def dmtf_day(iso: str) -> str:
    """``2010-11-02`` as DMTF's pages print it: ``2 Nov 2010``."""
    day = datetime.date.fromisoformat(iso)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def dsp_page(title: str, rows) -> bytes:
    """The per-DSP page: one row per (version, URL, ISO date), newest
    first."""
    body = "".join(
        f'<tr><td>{version}</td><td><a href="{url}">{title}</a></td>'
        f"<td>{dmtf_day(date)}</td><td>Standard</td></tr>"
        for version, url, date in reversed(rows)
    )
    return (
        "<html><body><table><thead><tr><th>Version</th><th>Title</th>"
        "<th>Publication Date</th><th>Comments</th></tr></thead><tbody>"
        + body
        + "</tbody></table></body></html>"
    ).encode()


def published_page(rows) -> bytes:
    """The published-documents page: one row per (DSP id, version, title)."""
    body = "".join(
        f"<tr><td>{dsp}</td><td>{version}</td>"
        f'<td><a href="{FILES}/{dsp}_{version}.pdf">{title}</a></td>'
        f'<td>Standard</td><td><a href="/dsp/{dsp}">Versions</a></td></tr>'
        for dsp, version, title in rows
    )
    return (
        "<html><body><table><thead><tr><th>DSP #</th><th>Version</th>"
        "<th>Title</th><th>Comments</th><th>Versions</th></tr></thead>"
        "<tbody>" + body + "</tbody></table></body></html>"
    ).encode()


def dsp_url(dsp: str) -> str:
    return listing_mod.DMTF_DSP.format(key=dsp)


@pytest.fixture
def catalog_copy(tmp_path, monkeypatch):
    """The shipped catalog, byte for byte, where a command may not harm it."""
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "lib"))
    path = tmp_path / "catalog.toml"
    path.write_bytes(SHIPPED.read_bytes())
    return path


def the_paper(dsp: str):
    doc = load_catalog().get(dsp)
    assert doc is not None, f"{dsp} is not in the catalog"
    return doc


def listed_rows(dsp: str):
    """What DMTF's page says of the versions the request names: each with
    the file the catalog fetches and the date the catalog gives it."""
    doc = the_paper(dsp)
    rows = []
    for version in PAPERS[dsp]:
        known = doc.find_version(version)
        assert known is not None, f"{dsp} {version} is not in the catalog"
        rows.append((version, known.url, known.published))
    return doc.title, rows


def use(monkeypatch, responses) -> ScriptedClient:
    client = ScriptedClient(responses)
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    return client


def run(capsys, catalog_path, *argv):
    code = cli.main(["--catalog", str(catalog_path), *argv])
    return code, capsys.readouterr().out


def proposal_lines(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(KINDS)]


def summary_line(out: str) -> str:
    (line,) = [ln for ln in out.splitlines() if ln.startswith("summary:")]
    return line


# ------------------------------------------------------------------ AC-1


@pytest.mark.parametrize("dsp", list(PAPERS))
def test_refresh_has_nothing_to_add_confirm_or_change(
    catalog_copy, monkeypatch, capsys, dsp
):
    title, rows = listed_rows(dsp)
    # the stand-in lists exactly the versions the catalog holds
    assert [v.version for v in the_paper(dsp).versions] == list(PAPERS[dsp])
    client = use(monkeypatch, {dsp_url(dsp): ok(dsp_page(title, rows), "text/html")})
    before = catalog_copy.read_bytes()
    code, out = run(capsys, catalog_copy, "refresh", dsp)
    assert code == 0, out
    assert proposal_lines(out) == []
    assert summary_line(out).startswith(NOTHING)
    # only the document's own DMTF page was asked, and nothing was written
    assert set(client.calls) == {dsp_url(dsp)}
    assert catalog_copy.read_bytes() == before


@pytest.mark.parametrize("dsp", ["DSP2015", "DSP2061"])
def test_refresh_reports_a_version_the_catalog_lacks(
    catalog_copy, monkeypatch, capsys, dsp
):
    """The control for the test above: the same page with one more row is
    an ``add``, and a dry run leaves the catalog alone."""
    title, rows = listed_rows(dsp)
    more = [*rows, ("9.9.9", f"{FILES}/{dsp}_9.9.9.pdf", "2027-01-04")]
    use(monkeypatch, {dsp_url(dsp): ok(dsp_page(title, more), "text/html")})
    before = catalog_copy.read_bytes()
    code, out = run(capsys, catalog_copy, "refresh", dsp)
    assert code == 0, out
    (line,) = proposal_lines(out)
    assert line.startswith(f"add {dsp} 9.9.9 (2027-01-04) ")
    assert line.endswith(f"{FILES}/{dsp}_9.9.9.pdf")
    assert summary_line(out).startswith(
        "summary: add 1, confirm 0, changed 0, unreachable 0"
    )
    assert catalog_copy.read_bytes() == before


@pytest.mark.parametrize("dsp", list(PAPERS))
def test_refresh_reports_an_unreachable_listing(
    catalog_copy, monkeypatch, capsys, dsp
):
    """Network failure: the page cannot be read, which is said and counted
    and is not an error of the command."""
    the_paper(dsp)
    use(monkeypatch, {})
    code, out = run(capsys, catalog_copy, "refresh", dsp)
    assert code == 0, out
    (line,) = proposal_lines(out)
    assert line.startswith(f"unreachable {dsp}: ")
    assert dsp_url(dsp) in line
    assert summary_line(out).startswith(
        "summary: add 0, confirm 0, changed 0, unreachable 1"
    )


@pytest.mark.parametrize("dsp", list(PAPERS))
def test_check_prints_current_with_the_newest_version(
    catalog_copy, monkeypatch, capsys, dsp
):
    rows = [(d, NEWEST[d], the_paper(d).title) for d in PAPERS]
    use(monkeypatch, {PUBLISHED: ok(published_page(rows), "text/html")})
    code, out = run(capsys, catalog_copy, "check", dsp)
    assert code == 0, out
    assert f"current {dsp} {NEWEST[dsp]}" in out.splitlines()
    assert summary_line(out).startswith("summary: current 1, newer 0, unreachable 0")


def test_check_names_a_newer_version_of_a_paper(catalog_copy, monkeypatch, capsys):
    """The control: a version DMTF lists and the catalog lacks is reported
    against the catalog's latest."""
    rows = [("DSP2061", "1.1.0", the_paper("DSP2061").title)]
    use(monkeypatch, {PUBLISHED: ok(published_page(rows), "text/html")})
    code, out = run(capsys, catalog_copy, "check", "DSP2061")
    assert code == 0, out
    (line,) = [ln for ln in out.splitlines() if ln.startswith("newer DSP2061")]
    assert "catalog latest 1.0.1" in line
    assert "1.1.0" in line
    assert summary_line(out).startswith("summary: current 0, newer 1, unreachable 0")


def test_the_published_page_reports_none_of_the_five_as_unlisted():
    """Whole-catalog ``refresh`` counts as unlisted any id on DMTF's page
    that no document lists and not_taken does not cover: the five are
    listed, what the change leaves out is covered, an undecided id shows."""
    catalog = load_catalog()
    listed = catalog.dmtf_listed()
    for dsp in PAPERS:
        assert listed.get(dsp) == dsp, dsp
        assert not catalog.dmtf_not_taken_covers(dsp), dsp
    rows = [(d, NEWEST[d], the_paper(d).title) for d in PAPERS]
    rows.append(("DSP2016", "1.0.0", "MCTP Overview White Paper"))
    rows.append(("DSP2072", "1.0.0", "SPDM post-quantum white paper"))
    client = ScriptedClient({PUBLISHED: ok(published_page(rows), "text/html")})
    assert refresh_mod.unlisted(catalog, listing_mod.Listings(client)) == []

    rows.append(("DSP0999", "1.0.0", "A document nobody has decided on"))
    client = ScriptedClient({PUBLISHED: ok(published_page(rows), "text/html")})
    found = refresh_mod.unlisted(catalog, listing_mod.Listings(client))
    assert [item.dsp for item in found] == ["DSP0999"]
