"""Reviewer's acceptance tests for the release watch of ``refresh``
(feature/t107-release-watch, AC-1 to AC-6).

Black-box through ``cli.main``. The repositories are local ones built here
and named by ``file://`` URLs, so ``refresh`` asks them with the real git;
``GIT_ALLOW_PROTOCOL=file`` keeps git from any other transport. The GitHub
API is a stand-in client that answers the DMTF repository list and refuses
every other URL. The workflow's shell block runs under bash with canned
``refresh`` output (skipped where no bash can read the checkout)."""

import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from bmc_toolkit.spec import cli
from bmc_toolkit.spec.fetch import Response
from tests.conftest import MINI_CATALOG
from tests.test_catalog_workflow import TAIL, _run_refresh_block

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "bmc_toolkit" / "spec" / "catalog.toml"
API = "https://api.github.com/orgs/dmtf/repos"
OPENBMC = "https://github.com/openbmc/"
# The mini catalog's one listing is DMTF's; skipped, no document is asked.
WHOLE = ("refresh", "--skip-source", "dmtf")

# A project with v-tags and ipmitool-style tags, release candidates included.
ONE_TAGS = (
    "v4.2",
    "v4.9.0",
    "v4.10.0",
    "v5.0.0-rc1",
    "v5.0-beta_1",
    "IPMITOOL_1_8_9",
    "IPMITOOL_1_8_19",
    "IPMITOOL_1_8_20RC1",
    "ipmitool",
)
# A vendor's kernel fork: its own SDK tags beside the upstream kernel's.
FORK_TAGS = (
    "v6.18",
    "v6.19-rc2",
    "v7.0",
    "v00.08.04",
    "v00.08.05",
    "v00.08.06-rc1",
)


# ------------------------------------------------------------- fixtures


def _git(cwd: Path, *args: str, stdin: str = "") -> str:
    proc = subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        input=stdin.encode(),  # bytes: text mode would send CRLF on Windows
        check=True,
        capture_output=True,
        timeout=120,
    )
    return proc.stdout.decode("utf-8", "replace")


def _remote(root: Path, name: str, tags: tuple[str, ...]) -> str:
    work = root / name
    work.mkdir()
    _git(work, "init", "-q")
    _git(work, "commit", "-q", "--allow-empty", "-m", "x")
    sha = _git(work, "rev-parse", "HEAD").strip()
    created = "".join(f"create refs/tags/{tag} {sha}\n" for tag in tags)
    _git(work, "update-ref", "--stdin", stdin=created)
    return work.as_uri()


@pytest.fixture(scope="module")
def remotes(tmp_path_factory):
    if shutil.which("git") is None:
        pytest.skip("no git on PATH")
    root = tmp_path_factory.mktemp("release-watch")
    return {
        "one": _remote(root, "one", ONE_TAGS),
        "fork": _remote(root, "fork", FORK_TAGS),
        "nowhere": (root / "nowhere").as_uri(),  # never created
    }


def repo(repo_id: str, url: str, *lines: str) -> str:
    body = "".join(f"{ln}\n" for ln in lines)
    return f'\n[[repos]]\nid = "{repo_id}"\nurl = "{url}"\ntopics = ["x"]\n{body}'


def watched(repo_id: str, url: str, form: str, seen: str) -> str:
    return repo(repo_id, url, f'tag_form = "{form}"', f'tag_seen = "{seen}"')


# Held by the catalog, not watched here: its https URL is never asked.
SPDM = repo("libspdm", "https://github.com/DMTF/libspdm.git")


def left_out(*names: str) -> str:
    items = ", ".join(f'"{n}"' for n in names)
    return f"\n[listings.dmtf]\nrepos_left_out = [{items}]\n"


def item(name: str, archived: bool = False) -> dict:
    return {
        "name": name,
        "full_name": f"DMTF/{name}",
        "html_url": f"https://github.com/DMTF/{name}",
        "private": False,
        "fork": False,
        "archived": archived,
    }


class Github:
    """Answers the DMTF repository list (everything on its first page) and
    refuses every other URL. ``answer``: the items, a Response, or an
    exception to raise. ``every_page``: the same items whatever page is
    asked for, as a server that ignores ``page`` would; it refuses after
    ``ENOUGH`` requests so that a reader without a bound still ends."""

    ENOUGH = 200

    def __init__(self, answer=(), every_page: bool = False):
        self.answer = answer
        self.every_page = every_page
        self.calls: list[str] = []

    @property
    def api_calls(self) -> list[str]:
        return [url for url in self.calls if "api.github.com" in url]

    def __call__(self, url: str) -> Response:
        self.calls.append(url)
        if not url.lower().startswith(API):
            raise OSError(f"no route to {url}")
        if isinstance(self.answer, Exception):
            raise self.answer
        if isinstance(self.answer, Response):
            return self.answer
        if self.every_page and len(self.api_calls) > self.ENOUGH:
            raise OSError("the stand-in was asked too often")
        page = int(parse_qs(urlsplit(url).query).get("page", ["1"])[0])
        items = list(self.answer) if page == 1 or self.every_page else []
        body = json.dumps(items).encode()
        return Response(200, {"content-type": "application/json"}, body)


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    """Run the CLI over the mini catalog plus ``text``; returns the exit
    code, the output, the client and the catalog path."""
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "lib"))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")

    def _run(text: str, *argv: str, client: Github | None = None):
        path = tmp_path / "catalog.toml"
        path.write_text(MINI_CATALOG + text, encoding="utf-8", newline="")
        client = client or Github()
        monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
        try:
            status = cli.main(["--catalog", str(path), *(argv or WHOLE)])
        except SystemExit as exc:  # argparse refusing an argument
            status = exc.code
        return status, capsys.readouterr().out, client, path

    return _run


def starting(out: str, word: str) -> list[str]:
    """The output lines whose first word is exactly ``word`` (``unlisted``
    is not ``unlisted-repo``)."""
    return [ln for ln in out.splitlines() if ln.split(" ", 1)[0] == word]


def subject(line: str) -> str:
    return line.split()[1].rstrip(":")


def count(out: str, name: str) -> int | None:
    """The number after ``name`` in the summary line; None when absent."""
    lines = [ln for ln in out.splitlines() if ln.startswith("summary:")]
    assert len(lines) == 1, out
    m = re.search(rf"(?<![\w-]){re.escape(name)} (\d+)", lines[0])
    return int(m.group(1)) if m else None


# ----------------------------------------------------------------- AC-1


def test_ac1_a_newer_release_is_one_line_with_id_both_tags_and_url(run, remotes):
    text = watched("lib", remotes["one"], "v{version}", "v4.9.0")
    text += watched("same", remotes["one"], "v{version}", "v4.10.0")
    status, out, _client, _path = run(text)
    assert status == 0, out
    lines = starting(out, "released")
    assert len(lines) == 1, out  # "same" has seen the newest: nothing
    assert subject(lines[0]) == "lib", lines[0]
    for part in ("v4.10.0", "v4.9.0", remotes["one"]):
        assert part in lines[0], (part, lines[0])
    assert starting(out, "unreachable") == [], out
    assert count(out, "released") == 1


def test_ac1_an_entry_with_release_tag_needs_no_second_form(run, remotes):
    # docs/CATALOG.md: release_tag is the project's tag form already.
    text = repo(
        "tool", remotes["one"], 'release_tag = "v{version}"', 'tag_seen = "v4.9.0"'
    )
    status, out, _client, _path = run(text)
    assert status == 0, out
    lines = starting(out, "released")
    assert [subject(ln) for ln in lines] == ["tool"], out
    assert "v4.10.0" in lines[0]


def test_ac1_ac3_the_shipped_catalog_asks_every_watched_repository_once(
    monkeypatch, tmp_path, capsys
):
    """With no network every watched repository of the shipped catalog is
    one ``unreachable`` line; the ones that say why they are not watched,
    and the openbmc components, are not asked at all."""
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "lib"))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    client = Github(OSError("no network"))
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    skip = []
    for source in ("dmtf", "nvme", "ocp", "rfc", "github"):
        skip += ["--skip-source", source]
    status = cli.main(["refresh", *skip])
    out = capsys.readouterr().out
    assert status == 0, out
    repos = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))["repos"]
    watching = {r["id"] for r in repos if "tag_seen" in r}
    asked = [subject(ln) for ln in starting(out, "unreachable")]
    assert watching, "the shipped catalog watches no repository"
    assert sorted(set(asked) - {"unlisted-repo"}) == sorted(watching), out
    assert len(asked) == len(set(asked)), asked
    assert count(out, "unreachable") == len(asked)
    assert starting(out, "released") == [], out
    assert count(out, "released") == 0


# ----------------------------------------------------------------- AC-2


@pytest.mark.parametrize(
    ("remote", "form", "seen", "reported"),
    [
        # 4.10.0 is newer than 4.9.0; the -rc1 and -beta_1 above it are not
        # releases
        ("one", "v{version}", "v4.9.0", "v4.10.0"),
        ("one", "v{version}", "v4.2", "v4.10.0"),
        ("one", "v{version}", "v4.10.0", None),
        # 1_8_19 is newer than 1_8_9; 1_8_20RC1 and `ipmitool` do not fit
        ("one", "IPMITOOL_{version}", "IPMITOOL_1_8_9", "IPMITOOL_1_8_19"),
        ("one", "IPMITOOL_{version}", "IPMITOOL_1_8_19", None),
        # the upstream kernel's v6.18 and v7.0 are not the vendor's releases
        ("fork", "v00.{version}", "v00.08.05", None),
        ("fork", "v00.{version}", "v00.08.04", "v00.08.05"),
    ],
)
def test_ac2_versions_compare_as_numbers_and_other_tags_are_passed_over(
    run, remotes, remote, form, seen, reported
):
    status, out, _client, _path = run(watched("lib", remotes[remote], form, seen))
    assert status == 0, out
    assert starting(out, "unreachable") == [], out
    lines = starting(out, "released")
    if reported is None:
        assert lines == [], out
        assert count(out, "released") == 0
    else:
        assert len(lines) == 1, out
        assert lines[0].split()[2].rstrip(":") == reported, lines[0]
        assert count(out, "released") == 1


# ----------------------------------------------------------------- AC-3


def test_ac3_every_shipped_repository_outside_openbmc_is_decided():
    """Read from the TOML itself: tag_seen with a form (tag_form, or the
    release_tag the entry has anyway), or tags_unwatched with a reason."""
    repos = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))["repos"]
    outside = [r for r in repos if not r["url"].lower().startswith(OPENBMC)]
    assert outside, "the shipped catalog holds no repository outside openbmc"
    for r in outside:
        watching = "tag_seen" in r and ("tag_form" in r or "release_tag" in r)
        why = str(r.get("tags_unwatched", "")).strip()
        assert watching or why, f"{r['id']}: neither watched nor a reason"
        assert not (watching and why), f"{r['id']}: watched and not watched"
        if watching:
            assert str(r["tag_seen"]).strip(), r["id"]


# ----------------------------------------------------------------- AC-4


def test_ac4_an_undecided_dmtf_repository_is_reported(run):
    listed = [
        item("libspdm"),  # the catalog holds it
        item("Redfish-Tools"),  # reviewed and left out
        item("spdm-new"),
        item("old-thing", archived=True),
    ]
    text = SPDM + left_out("Redfish-Tools")
    status, out, client, _path = run(text, client=Github(listed))
    assert status == 0, out
    lines = starting(out, "unlisted-repo")
    assert [subject(ln) for ln in lines] == ["spdm-new"], out
    assert "github.com/DMTF/spdm-new" in lines[0]
    assert count(out, "unlisted-repos") == 1
    assert starting(out, "unreachable") == [], out
    assert client.api_calls, "the DMTF repository list was never read"


def test_ac4_a_list_the_catalog_has_decided_on_reports_nothing(run):
    listed = [item("libspdm"), item("Redfish-Tools"), item("gone", archived=True)]
    text = SPDM + left_out("Redfish-Tools")
    status, out, _client, _path = run(text, client=Github(listed))
    assert status == 0, out
    assert starting(out, "unlisted-repo") == [], out
    assert count(out, "unlisted-repos") == 0


# ----------------------------------------------------------------- AC-5


def test_ac5_both_are_counted_and_write_writes_nothing_for_them(run, remotes):
    text = watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    client = Github([item("libspdm"), item("spdm-new")])
    status, out, _client, path = run(text, *WHOLE, "--write", client=client)
    assert status == 0, out
    assert len(starting(out, "released")) == 1, out
    assert len(starting(out, "unlisted-repo")) == 1, out
    assert count(out, "released") == 1
    assert count(out, "unlisted-repos") == 1
    assert count(out, "written") == 0
    assert path.read_text(encoding="utf-8") == MINI_CATALOG + text


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ("released 2, unlisted-repos 0, unlisted 0", "2"),
        ("released 0, unlisted-repos 1, unlisted 0", "1"),
        ("released 1, unlisted-repos 2, unlisted 4", "7"),
        ("released 12", "12"),
    ],
)
def test_ac5_the_workflow_opens_its_issue_for_them_alone(tmp_path, counts, expected):
    """The issue step runs when ``proposals`` is not 0; unreachable lines
    still open nothing."""
    output = f"summary: add 0, confirm 0, changed 0, unreachable 6, {counts}{TAIL}\n"
    proc, _summary, proposals = _run_refresh_block(tmp_path, output)
    assert proc.returncode == 0, proc.stderr
    assert proposals == expected


# ----------------------------------------------------------------- AC-6


def test_ac6_an_unreadable_repository_is_one_unreachable_and_the_rest_go_on(
    run, remotes
):
    text = watched("gone", remotes["nowhere"], "v{version}", "v1.0")
    text += watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    client = Github([item("libspdm"), item("spdm-new")])
    status, out, _client, _path = run(text, client=client)
    assert status == 0, out
    failed = starting(out, "unreachable")
    assert [subject(ln) for ln in failed] == ["gone"], out
    assert failed[0].split(":", 1)[1].strip(), "no reason given"
    assert [subject(ln) for ln in starting(out, "released")] == ["lib"], out
    assert [subject(ln) for ln in starting(out, "unlisted-repo")] == ["spdm-new"]
    assert count(out, "unreachable") == 1
    assert count(out, "released") == 1
    assert count(out, "unlisted-repos") == 1


@pytest.mark.parametrize(
    "answer",
    [
        OSError("timed out"),
        Response(503, {}, b""),
        Response(403, {}, b""),
        Response(200, {"content-type": "text/html"}, b"<html>busy</html>"),
    ],
)
def test_ac6_an_unreadable_api_is_one_unreachable_and_the_rest_go_on(
    run, remotes, answer
):
    text = watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    status, out, client, _path = run(text, client=Github(answer))
    assert status == 0, out
    failed = starting(out, "unreachable")
    assert len(failed) == 1, out
    assert failed[0].split(":", 1)[1].strip(), "no reason given"
    assert count(out, "unreachable") == 1
    assert starting(out, "unlisted-repo") == [], out
    assert [subject(ln) for ln in starting(out, "released")] == ["lib"], out
    assert client.api_calls


def test_ac6_a_stalled_repository_is_one_unreachable_and_the_rest_go_on(
    monkeypatch, run, remotes
):
    """Round 1, F2: a remote that accepts the connection and never answers.
    git is given a time limit far below the 15 minutes of the catalog
    workflow's job, and running into it is one ``unreachable`` line."""
    real_run = subprocess.run
    limits = []

    def stalling(cmd, *args, **kwargs):
        words = [str(word) for word in cmd]
        if "ls-remote" in words:
            limits.append(kwargs.get("timeout"))
            if remotes["fork"] in words:
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
        return real_run(cmd, *args, **kwargs)

    text = watched("stalled", remotes["fork"], "v00.{version}", "v00.08.04")
    text += watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    client = Github([item("libspdm"), item("spdm-new")])
    monkeypatch.setattr(subprocess, "run", stalling)
    status, out, _client, _path = run(text, client=client)
    assert status == 0, out
    failed = starting(out, "unreachable")
    assert [subject(ln) for ln in failed] == ["stalled"], out
    assert failed[0].split(":", 1)[1].strip(), "no reason given"
    assert [subject(ln) for ln in starting(out, "released")] == ["lib"], out
    assert [subject(ln) for ln in starting(out, "unlisted-repo")] == ["spdm-new"]
    assert count(out, "unreachable") == 1
    assert count(out, "released") == 1
    assert len(limits) == 2, limits
    for limit in limits:
        assert limit is not None and 0 < limit <= 120, limits


def test_ac6_an_endless_list_is_one_unreachable_and_the_rest_go_on(run, remotes):
    """Round 1, F3: a server that ignores ``page`` and always answers a full
    page. The reading stops well before the API's 60 unauthenticated
    requests an hour are spent, and reports the list as unread."""
    full = [item(f"repo-{n:03}") for n in range(100)]
    text = watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    client = Github(full, every_page=True)
    status, out, client, _path = run(text, client=client)
    assert status == 0, out
    assert 1 <= len(client.api_calls) < 60, len(client.api_calls)
    failed = starting(out, "unreachable")
    assert len(failed) == 1, out
    assert failed[0].split(":", 1)[1].strip(), "no reason given"
    assert count(out, "unreachable") == 1
    assert starting(out, "unlisted-repo") == [], out
    assert count(out, "unlisted-repos") == 0
    assert [subject(ln) for ln in starting(out, "released")] == ["lib"], out


@pytest.mark.parametrize(
    "argv",
    [
        ("refresh", "--skip-source", "dmtf", "--skip-source", "repos"),
        ("refresh", "DSP0236"),
        ("check",),
        ("find", "DSP0236", "mctp"),  # a reading command, nothing held
    ],
)
def test_ac6_nothing_else_makes_these_requests(run, remotes, argv):
    text = watched("gone", remotes["nowhere"], "v{version}", "v1.0")
    text += watched("lib", remotes["one"], "v{version}", "v4.9.0") + SPDM
    # The whole-catalog refresh does ask: one of each line.
    _status, out, client, _path = run(text, client=Github([item("spdm-new")]))
    assert [subject(ln) for ln in starting(out, "released")] == ["lib"], out
    assert [subject(ln) for ln in starting(out, "unreachable")] == ["gone"], out
    assert len(starting(out, "unlisted-repo")) == 1, out
    assert client.api_calls

    status, out, client, _path = run(text, *argv, client=Github([item("spdm-new")]))
    assert client.api_calls == [], client.calls
    assert starting(out, "released") == [], out
    assert starting(out, "unlisted-repo") == [], out
    # A repository that was asked would have said so: "gone" cannot be read.
    assert "gone" not in [subject(ln) for ln in starting(out, "unreachable")], out
    if argv[0] == "refresh":
        assert status == 0, out
        assert count(out, "released") is None
        assert count(out, "unlisted-repos") is None
