"""Release watch (T107): `refresh` over the whole catalog reports a newer
release tag of a repository outside openbmc, and a public DMTF repository the
catalog has not decided on. Never written; the catalog workflow counts both."""

import json
import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import catalog as C
from bmc_toolkit.spec import cli, code, watch
from bmc_toolkit.spec.fetch import Response
from tests.conftest import MINI_CATALOG, ScriptedClient, ok
from tests.test_catalog_workflow import TAIL, _run_refresh_block

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "catalog.yml"
ORG_URL = watch.ORG_API.format(org="DMTF", n=100, page=1)
READ_TAGS = watch.remote_tags  # before conftest.py stubs it
OFFLINE = ("--skip-source", "dmtf")  # the mini catalog's listing


def repo(repo_id: str, *lines: str, url: str = "") -> str:
    url = url or f"https://github.com/example/{repo_id}.git"
    body = "\n".join(lines)
    return f'\n[[repos]]\nid = "{repo_id}"\nurl = "{url}"\ntopics = ["x"]\n{body}\n'


LIB = repo("lib", 'tag_form = "v{version}"', 'tag_seen = "v4.9.0"')
SPDM = repo("libspdm", url="https://github.com/DMTF/libspdm.git")


def parse(text: str) -> C.Catalog:
    return C.parse_catalog(C.tomllib.loads(MINI_CATALOG + text))


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    """refresh over the mini catalog plus ``text``; ``tags`` by repository
    URL, ``org`` the replies of the GitHub API."""

    def _run(text, *argv, tags=None, org=None):
        path = tmp_path / "catalog.toml"
        path.write_text(MINI_CATALOG + text, encoding="utf-8", newline="")
        asked = []

        def remote_tags(url):
            asked.append(url)
            answer = (tags or {}).get(url.rsplit("/", 1)[1].removesuffix(".git"))
            if answer is None:
                raise code.CodeError("git ls-remote failed: no route to host")
            return answer

        client = ScriptedClient(org or {})
        monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "lib"))
        monkeypatch.setattr(watch, "remote_tags", remote_tags)
        monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
        status = cli.main(["--catalog", str(path), *(argv or ("refresh", *OFFLINE))])
        out = capsys.readouterr().out
        return status, out.splitlines(), asked, client.calls, path

    return _run


def repos_page(*names, archived=()):
    items = [{"name": n, "archived": False} for n in names]
    items += [{"name": n, "archived": True} for n in archived]
    return ok(json.dumps(items).encode(), "application/json")


# ----------------------------------------------------------- AC-1, AC-2


@pytest.mark.parametrize(
    ("form", "tag", "version"),
    [
        ("v{version}", "v4.10.0", (4, 10)),
        ("{version}", "4.0.0", (4,)),
        ("IPMITOOL_{version}", "IPMITOOL_1_8_19", (1, 8, 19)),
        ("npcm-v{version}", "npcm-v26q3", (26, 3)),
        ("v00.{version}", "v00.08.05", (8, 5)),
        ("{version}-final", "2.1-final", (2, 1)),
        ("{version}", "4.0.0-rc3", None),
        ("v{version}", "v1.1-beta_1", None),
        ("v{version}", "v3.0-a.1", None),
        ("{version}", "v4.0.0", None),
        ("{version}", "4.2.2s", None),
        ("IPMITOOL_{version}", "ipmitool", None),
        ("IPMITOOL_{version}", "IPMITOOL_1_8_15RC1", None),
        ("v00.{version}", "v6.18", None),
    ],
)
def test_a_tag_is_read_by_its_form(form, tag, version):
    assert C.tag_version(form, tag) == version


def test_versions_compare_as_numbers():
    assert watch.newest_tag("v{version}", ["v4.9.0", "v4.10.0", "v4.2"]) == "v4.10.0"
    assert watch.newest_tag("R_{version}", ["R_1_8_9", "R_1_8_19"]) == "R_1_8_19"
    assert C.tag_version("v{version}", "v3.0") == C.tag_version("v{version}", "v3.0.0")
    assert watch.newest_tag("v{version}", ["v5.0-rc1", "main"]) is None


def test_a_newer_release_is_one_line(run):
    status, out, _, _, _ = run(LIB, tags={"lib": ["v4.9.0", "v4.10.0", "v5.0.0-rc1"]})
    assert status == 0
    assert out == [
        "released lib v4.10.0: the catalog has seen v4.9.0; "
        "https://github.com/example/lib.git",
        "summary: add 0, confirm 0, changed 0, unreachable 0, released 1" + TAIL,
    ]


@pytest.mark.parametrize("tags", [["v4.9.0"], ["v4.9", "v4.8.7"], ["v4.8.0", "x"]])
def test_the_seen_tag_prints_nothing(run, tags):
    _, out, _, _, _ = run(LIB, tags={"lib": tags})
    assert out == [
        "summary: add 0, confirm 0, changed 0, unreachable 0, released 0" + TAIL
    ]


def test_release_tag_serves_as_the_form(run):
    text = repo("tool", 'release_tag = "{version}"', 'tag_seen = "5.8"')
    _, out, _, _, _ = run(text, tags={"tool": ["5.8", "5.10", "v9.0"]})
    assert out[0].startswith("released tool 5.10: the catalog has seen 5.8;")


def test_the_reports_keep_the_catalog_order(run):
    names = [f"r{n}" for n in range(12)]
    text = "".join(repo(n, 'tag_form = "{version}"', 'tag_seen = "1.0"') for n in names)
    _, out, _, _, _ = run(text, tags={n: ["2.0"] for n in names})
    assert [ln.split()[1] for ln in out[:-1]] == names


def test_the_tags_are_read_with_git(make_tagged_remote):
    assert sorted(watch.remote_tags(make_tagged_remote)) == ["4.0.0", "4.0.0-rc1"]


@pytest.fixture
def make_tagged_remote(tmp_path):
    work = tmp_path / "remote"
    work.mkdir()
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    code.run_git(["init", "-q"], cwd=work)
    code.run_git([*who, "commit", "-q", "--allow-empty", "-m", "x"], cwd=work)
    code.run_git(["tag", "4.0.0-rc1"], cwd=work)
    # annotated: its peeled ^{} line is not a second tag
    code.run_git([*who, "tag", "-a", "4.0.0", "-m", "x"], cwd=work)
    return work.as_uri()


# ----------------------------------------------------------------- AC-3


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (['tag_form = "v"', 'tag_seen = "v1"'], "must hold {version} once"),
        (['tag_form = "v{version}"'], "needs tag_seen"),
        (['tag_seen = "v1.0"'], "needs tag_form"),
        (['tag_form = "v{version}"', 'tag_seen = "1.0"'], "is not a tag of the form"),
        (['tag_form = "v{version}"', 'tag_seen = ""'], "is not a tag of the form"),
        (['tags_unwatched = " "'], "must say why"),
        (
            ['tags_unwatched = "no"', 'tag_form = "v{version}"', 'tag_seen = "v1"'],
            "goes with neither",
        ),
    ],
)
def test_bad_watch_keys_are_refused_naming_the_place(lines, message):
    with pytest.raises(C.CatalogError, match=re.escape(message)) as err:
        parse(repo("lib", *lines))
    assert "repos[0]" in str(err.value)


def test_every_shipped_repository_outside_openbmc_is_decided():
    """A new entry needs tag_form (or release_tag) and tag_seen, or
    tags_unwatched with the reason (docs/CATALOG.md, Code Trees)."""
    for r in C.load_catalog().repos:
        if r.url.startswith("https://github.com/openbmc/"):
            # A Release of openbmc/openbmc pins these.
            assert not r.tag_seen and not r.tags_unwatched, r.id
        else:
            assert bool(r.tag_seen) != bool(r.tags_unwatched), (
                f"{r.id}: add tag_form and tag_seen, or tags_unwatched"
            )


# ----------------------------------------------------------------- AC-4


def test_an_undecided_dmtf_repository_is_reported(run):
    text = SPDM + '\n[listings.dmtf]\nrepos_left_out = ["redfish-tools"]\n'
    page = repos_page("spdm-new", "LibSPDM", "Redfish-Tools", "ABC", archived=["old"])
    _, out, _, calls, _ = run(text, org={ORG_URL: page})
    assert out == [
        "unlisted-repo ABC https://github.com/DMTF/ABC",
        "unlisted-repo spdm-new https://github.com/DMTF/spdm-new",
        "summary: add 0, confirm 0, changed 0, unreachable 0, unlisted-repos 2" + TAIL,
    ]
    assert calls == [ORG_URL]


def test_a_second_page_is_read(run):
    first = repos_page(*[f"r{n:03}" for n in range(100)])
    second = watch.ORG_API.format(org="DMTF", n=100, page=2)
    _, out, _, calls, _ = run(SPDM, org={ORG_URL: first, second: repos_page("last")})
    assert "unlisted-repos 101" in out[-1]
    assert calls == [ORG_URL, second]


def test_a_catalog_without_a_dmtf_repository_asks_nothing(run):
    _, out, asked, calls, _ = run(LIB.replace("lib", "x1"), tags={"x1": ["v4.9.0"]})
    assert calls == [] and len(asked) == 1
    assert "unlisted-repos" not in out[-1]


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ('["a/b"]', "is not a repository name"),
        ("[1]", "is not a repository name"),
        ('["Tool", "tool"]', "duplicate entry 'tool'"),
        ('["LIBSPDM"]', "is the repository of libspdm"),
    ],
)
def test_bad_repos_left_out_is_refused(entries, message):
    with pytest.raises(C.CatalogError, match=re.escape(message)):
        parse(SPDM + f"\n[listings.dmtf]\nrepos_left_out = {entries}\n")


# ----------------------------------------------------------- AC-5, AC-6


def test_write_writes_nothing_for_them(run):
    text = LIB + SPDM
    _, out, _, _, path = run(
        text,
        "refresh",
        "--write",
        *OFFLINE,
        tags={"lib": ["v5.0"]},
        org={ORG_URL: repos_page("new")},
    )
    assert out[-1].endswith("released 1, unlisted-repos 1, written 0")
    assert path.read_text(encoding="utf-8") == MINI_CATALOG + text


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ("released 0, unlisted-repos 0, unlisted 0", "0"),
        ("released 2, unlisted-repos 0, unlisted 0", "2"),
        ("released 0, unlisted-repos 3, unlisted 0", "3"),
        ("obsoleted 1, released 1, unlisted-repos 1, unlisted 1", "4"),
    ],
)
def test_the_workflow_counts_them_with_the_proposals(tmp_path, counts, expected):
    output = f"summary: add 0, confirm 0, changed 0, unreachable 5, {counts}{TAIL}\n"
    proc, _summary, proposals = _run_refresh_block(tmp_path, output)
    assert proc.returncode == 0, proc.stderr
    assert proposals == expected


def test_an_unreadable_remote_does_not_stop_the_rest(run):
    renamed = repo("renamed", 'tag_form = "v{version}"', 'tag_seen = "v1"')
    last = repo("last", 'tag_form = "v{version}"', 'tag_seen = "v1"')
    _, out, _, _, _ = run(
        LIB + renamed + last + SPDM,
        tags={"renamed": ["release-2"], "last": ["v2"]},
        org={ORG_URL: repos_page("new")},
    )
    assert out[0] == "unreachable lib: git ls-remote failed: no route to host"
    assert out[1].startswith("unreachable renamed: no tag of the form 'v{version}'")
    assert out[2].startswith("released last v2:")
    assert out[3].startswith("unlisted-repo new ")
    assert "unreachable 2, released 1, unlisted-repos 1" in out[4]


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (OSError("timed out"), "timed out"),
        (ok(b"<html>", "text/html"), "not JSON"),
        (ok(b'{"message": "x"}', "application/json"), "not a list of repositories"),
        (ok(b"[]", "application/json"), "lists no repository"),
    ],
)
def test_an_unusable_api_reply_is_one_unreachable(run, answer, reason):
    status, out, _, _, _ = run(SPDM, org={ORG_URL: answer})
    assert status == 0
    assert out[0].startswith("unreachable unlisted-repo: ") and reason in out[0]
    assert "unreachable 1, unlisted-repos 0" in out[-1]


def test_a_server_that_ignores_the_page_is_asked_ten_times(run):
    full = repos_page(*[f"r{n:03}" for n in range(100)])
    org = {watch.ORG_API.format(org="DMTF", n=100, page=p): full for p in range(1, 99)}
    _, out, _, calls, _ = run(SPDM, org=org)
    assert len(calls) == watch.MAX_PAGES == 10
    assert out[0].startswith("unreachable unlisted-repo: ")
    assert "unreachable 1, unlisted-repos 0" in out[-1]


def test_a_stalled_remote_is_given_up_after_a_minute(monkeypatch):
    def stall(cmd, **kwargs):
        raise code.subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(code.subprocess, "run", stall)
    with pytest.raises(code.CodeError, match="git ls-remote took longer than 60s"):
        READ_TAGS("https://example.test/x.git")


@pytest.mark.parametrize("status", [403, 429, 500])
def test_an_http_error_names_the_status(run, status):
    _, out, _, _, _ = run(SPDM, org={ORG_URL: Response(status, {}, b"")})
    assert f"HTTP {status}" in out[0]
    assert ("rate limit" in out[0]) == (status != 500)


@pytest.mark.parametrize(
    "argv",
    [
        ("refresh", *OFFLINE, "--skip-source", "repos"),
        ("refresh", "DSP0236"),
        ("check",),
        ("catalog",),
    ],
)
def test_nothing_else_asks_the_repositories(run, argv):
    _, out, asked, calls, _ = run(LIB + SPDM, *argv, tags={"lib": ["v9"]})
    assert asked == []
    assert not [url for url in calls if url.startswith("https://api.github.com/")]
    assert not [ln for ln in out if "released" in ln or "unlisted-repo" in ln]


# ----------------------------------------------------------------- AC-7


def flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_the_documents_describe_the_watch():
    commands = flat(ROOT / "docs" / "COMMANDS.md")
    for part in (
        "`released libspdm 4.1.0: the catalog has seen 4.0.0;",
        "`unlisted-repo ",
        "`released N`",
        "`unlisted-repos N`",
        "https://api.github.com/orgs/DMTF/repos",
    ):
        assert part in commands, part
    guide = flat(ROOT / "docs" / "CATALOG.md")
    for key in ("`tag_form`", "`tag_seen`", "`tags_unwatched`", "`repos_left_out`"):
        assert key in guide, key
    issue = flat(WORKFLOW)
    assert "`released`" in issue and "`tag_seen`" in issue
    assert "`unlisted-repo`" in issue and "`repos_left_out`" in issue
