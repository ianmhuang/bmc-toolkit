"""Release watch: has a repository outside openbmc a newer release?

A maintainer's check, part of ``refresh`` over the whole catalog. An
openbmc component needs none, a Release of openbmc/openbmc pins it. For
every other repository the catalog records the form of its release tags
and the newest one the maintainer has looked at (``tag_form``,
``tag_seen``), and the tags the remote has now are compared with that
(``git ls-remote``, nothing is cloned). The second part reads the list of
DMTF's public GitHub repositories and reports the ones the catalog has not
decided on, as ``refresh`` does for DMTF documents. Nothing here is ever
written to the catalog.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.catalog import Catalog, Repo, dmtf_repos, tag_version
from bmc_toolkit.spec.fetch import HttpClient

WATCH_SOURCE = "repos"  # refresh --skip-source
ORG = "DMTF"
PER_PAGE = 100
ORG_API = "https://api.github.com/orgs/{org}/repos?type=public&per_page={n}&page={page}"
MAX_PAGES = 10
_WORKERS = 8  # remotes asked at the same time; the wait is the network's
# Seconds for one remote. A stalled one must not use up the time limit of the
# catalog workflow's job, which would lose the rest of the output.
TAGS_TIMEOUT = 60


class WatchError(Exception):
    """The GitHub API gave no usable list; the message says why."""


@dataclass(frozen=True)
class TagReport:
    """A newer release tag of one repository, or why none could be read."""

    repo: Repo
    tag: str = ""
    problem: str = ""

    def line(self) -> str:
        if self.problem:
            return f"unreachable {self.repo.id}: {self.problem}"
        return (
            f"released {self.repo.id} {self.tag}: the catalog has seen "
            f"{self.repo.tag_seen}; {self.repo.url}"
        )


def remote_tags(url: str) -> list[str]:
    """The names of the remote's tags; CodeError when git cannot read it."""
    proc = code_mod.run_git(
        ["ls-remote", "--tags", "--refs", url], timeout=TAGS_TIMEOUT
    )
    names = []
    for line in proc.stdout.splitlines():
        _sha, _, ref = line.partition("\t")
        if ref.startswith("refs/tags/"):
            names.append(ref.removeprefix("refs/tags/"))
    return names


def newest_tag(form: str, tags: list[str]) -> str | None:
    """The tag with the highest version among those of the form."""
    fitting = [(v, t) for t in tags if (v := tag_version(form, t)) is not None]
    return max(fitting)[1] if fitting else None


def _check(repo: Repo) -> TagReport | None:
    form = repo.watch_form
    try:
        newest = newest_tag(form, remote_tags(repo.url))
    except code_mod.CodeError as exc:
        return TagReport(repo, problem=str(exc))
    if newest is None:
        # A project that renames its tags would otherwise go quiet for good.
        return TagReport(repo, problem=f"no tag of the form '{form}' at {repo.url}")
    if tag_version(form, newest) > tag_version(form, repo.tag_seen):
        return TagReport(repo, newest)
    return None


def watched(catalog: Catalog) -> list[Repo]:
    return [r for r in catalog.repos if r.tag_seen]


def new_releases(repos: list[Repo]) -> list[TagReport]:
    """What to report of the repositories, in their order."""
    if not repos:
        return []
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        return [r for r in pool.map(_check, repos) if r is not None]


# ------------------------------------------------- DMTF's repositories


def _page(client: HttpClient, url: str) -> list[dict]:
    try:
        resp = client(url)
    except OSError as exc:
        raise WatchError(f"{url}: {exc}") from exc
    if resp.status in (403, 429):
        raise WatchError(
            f"{url}: HTTP {resp.status} (the GitHub API rate limit: "
            f"60 requests an hour without a token; try again later)"
        )
    if resp.status != 200:
        raise WatchError(f"{url}: HTTP {resp.status}")
    try:
        data = json.loads(resp.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WatchError(f"{url}: the reply is not JSON") from exc
    if not isinstance(data, list) or not all(
        isinstance(item, dict) and isinstance(item.get("name"), str) for item in data
    ):
        raise WatchError(f"{url}: the reply is not a list of repositories")
    return data


def undecided_repos(catalog: Catalog, client: HttpClient) -> list[str]:
    """The names of ``ORG``'s public repositories, archived ones left out,
    that the catalog neither holds nor names in ``[listings.dmtf]
    repos_left_out``, sorted."""
    known = set(dmtf_repos(catalog.repos))
    known |= {name.lower() for name in catalog.dmtf_repos_left_out}
    names: list[str] = []
    for page in range(1, MAX_PAGES + 1):
        data = _page(client, ORG_API.format(org=ORG, n=PER_PAGE, page=page))
        names += [item["name"] for item in data if not item.get("archived")]
        if len(data) < PER_PAGE:
            break
    else:
        raise WatchError(f"github.com/{ORG}: more than {MAX_PAGES} full pages")
    if page == 1 and not data:
        raise WatchError(f"github.com/{ORG} lists no repository")
    return sorted((n for n in names if n.lower() not in known), key=str.lower)
