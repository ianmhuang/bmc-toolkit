"""The Source Catalog: which documents exist, their versions, where to get them.

The catalog is a TOML file (``catalog.toml`` next to this module) read with
the standard library. This module validates it into plain dataclasses and
answers "which version is latest" and "do we know this version".

Schema (``schema_version = 1``)::

    [families.<id>]            one table per family
    title = "..."
    publisher = "..."

    [[documents]]              one entry per document
    id = "DSP0236"             unique, matched case-insensitively
    family = "mctp"            must name a family above
    title = "..."
    access = "open"            open | gated | member | confidential; the
                               default for the document's versions
    fetch = "direct"           direct | wayback | manual
    notes = "..."              optional, free text; `catalog DOC` prints it
    notes_when_reading = false optional, default false; true: find, section,
                               page and table on this document print its
                               notes on a `note:` line after their output
                               (a due Freshness Check may add its own line
                               after that). For what the reader of an
                               answer must know (a white paper whose terms
                               other documents define), not for where the
                               file came from; needs notes
    limits = "..."             optional: Known Limits of the document itself
                               (image tables, unruled tables, a defective
                               text layer); shown in the Support Level table
    searched_with = ["ID"]     optional: documents searched together with
                               this one (errata, spec updates); their hits
                               are reported first
    searched_with_from = "V"   optional: one of this document's versions;
                               searched_with holds for it and the versions
                               after it in the list below, not for earlier
                               ones (a version the list lacks is searched
                               with them)
    listing = "nvme:<slug>"    optional: where the publisher lists the
                               document's versions, "<source>:<key>" with
                               source dmtf (key: the DSP id; the default for
                               DMTF documents), nvme (key: the specification
                               slug of the nvmexpress.org API), ocp (key:
                               "<project page path>|<description prefix>")
                               or rfc (key: the RFC number, no leading
                               zero; the default for an RFCnnnn document
                               of an IETF family)
    obsoleted_by = ["RFC8446"] optional: the RFCs the RFC Editor lists as
                               obsoleting this one that the catalog already
                               knows, copied from rfc-editor.org's
                               rfcNNNN.json; the RFC check reports only the
                               others. RFC ids, here and as document ids
                               of an IETF family, are RFC and digits in
                               upper case with no leading zero (RFC793);
                               rfc793, RFC 793 or RFC0793 is refused

    [[documents.versions]]     in publication order, same-day versions
                               ascending by version number (refresh --write
                               appends so); dates decide which is latest and
                               the numbers in the version string break a
                               tie; may be absent when fetch = "manual"
    version = "1.3.3"          the publisher's own string, verbatim
    url = "https://..."        may be "" when fetch = "manual" or the
                               version's access is not open
    type = "pdf"               pdf | zip | md (Markdown, read by line
                               numbers; pin the url to a commit) | txt
                               (IETF plain text, read by line numbers)
    published = "2024-03-25"   ISO date
    wip = false                optional, default false
    access = "gated"           optional: this version's tier when it differs
                               from the document's (newer versions gated)
    notes = "..."              optional; `catalog DOC` prints it under the
                               version, and `fetch` under the URL of an open
                               version of a manual document (which file of
                               the publisher's download to take)

    [listings.dmtf]            optional
    not_taken = ["DSP08"]      DMTF documents reviewed and left out of the
                               catalog: DSP ids, or prefixes of them
                               ("DSP08" covers DSP0800 to DSP0899);
                               refresh reports every other id on DMTF's
                               published-documents page that no document
                               lists (`unlisted`, a refresh line unrelated
                               to a document's `unlisted = true`)
    repos_left_out = ["Redfish-Tools"]
                               optional: repositories of github.com/DMTF
                               reviewed and left out, by name; refresh
                               reports every other public one that no
                               [[repos]] entry holds (`unlisted-repo`)

    [[repos]]                  one entry per code repository (Code Trees)
    id = "bmcweb"              unique, matched case-insensitively; also the
                               directory name under the Library's code/
    owner = "aspeed"           optional: the vendor that publishes a fork
                               (lowercase); the id then starts "<owner>-".
                               Absent means upstream OpenBMC or a library
                               an OpenBMC recipe fetches by git commit
                               (libspdm), which a Release pins
    ref = "NPCM-6.18-OpenBMC"  optional: the branch a clone without --ref or
                               --release fetches, instead of the remote's
                               default branch
    url = "https://github.com/openbmc/bmcweb.git"
                               https://; file:// for a local mirror (and tests)
    topics = ["redfish"]       what the repository is about, for `repos --topic`
    sparse = ["meta-phosphor"] optional: only these directories are checked
                               out, or with globs ("/**/*.bb") only the
                               matching files
    release_tag = "v{version}" optional: for a component OpenBMC builds from
                               a tarball (no SRCREV), the tag a Release's
                               recipe version names: the version of the
                               recipe <id>_<version>.bb (or its PV) goes
                               into {version}. Not with owner
    tag_form = "v{version}"    optional: the form of the project's release
                               tags, for refresh's `released` lines;
                               release_tag is used when it is absent.
                               {version} stands for numbers joined by ".",
                               "_" or "q" (4.0.0, 1_8_19, 26q3)
    tag_seen = "v4.4"          optional: the newest release tag the
                               maintainer has looked at; needs a form
    tags_unwatched = "..."     optional, instead of tag_seen: why refresh
                               does not look for releases
    moved_from = ["https://github.com/ipmitool/ipmitool.git"]
                               optional: earlier URLs of the repository; a
                               recipe fetching one pins the entry, which is
                               cloned from url. Not with owner
    release_recipe = "linux-aspeed"
                               optional: the recipe (its name without the
                               version) whose commit counts when a Release's
                               recipes pin the repository at different ones.
                               Not with owner
"""

import datetime
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ACCESS_TIERS = ("open", "gated", "member", "confidential")
FETCH_METHODS = ("direct", "wayback", "manual")
FILE_TYPES = ("pdf", "zip", "md", "txt")
LISTING_SOURCES = ("dmtf", "nvme", "ocp", "rfc")
SCHEMA_VERSION = 1
DEFAULT_CATALOG = Path(__file__).with_name("catalog.toml")

# These patterns are used with fullmatch: match with `$` lets "RFC1\n" pass.
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DSP_RE = re.compile(r"DSP\d+", re.IGNORECASE)
_RFC_RE = re.compile(r"RFC([1-9][0-9]*)")  # no leading zero, as listed
# a zero before a non-zero number; RFC0 and RFC00 are no RFC at all
_RFC_PADDED_RE = re.compile(r"RFC0+[1-9][0-9]*")
# what reads as an RFC id in any case or spelling: rfc793, RFC 793, RFC-793
_RFC_LIKE_RE = re.compile(r"RFC[\s_-]*[0-9]+", re.IGNORECASE)
_RFC_NUMBER_RE = re.compile(r"[1-9][0-9]*")  # the key of an rfc: listing
_NO_ZERO = "RFC ids take no leading zero (RFC793, not RFC0793)"
_RFC_FORM = (
    "not an RFC id: RFC ids are written RFC and digits, upper case, "
    "without a leading zero (RFC793)"
)
_OWNER_RE = re.compile(r"[a-z][a-z0-9]*")


class CatalogError(Exception):
    """The catalog file is malformed; the message names the offending key."""


@dataclass(frozen=True)
class Family:
    id: str
    title: str
    publisher: str


@dataclass(frozen=True)
class Version:
    version: str
    url: str
    type: str
    published: str
    wip: bool = False
    notes: str = ""
    access: str = "open"  # resolved: the version's own tier or the document's

    @property
    def open(self) -> bool:
        return self.access == "open"


def version_numbers(version: str) -> tuple[int, ...]:
    """The numbers in a version string, for ordering: "1.10" after "1.9",
    "Rev 2.2 Ver 1.0" after "Rev 2.1 Ver 1.1"; no numbers gives ()."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _newest(versions) -> Version | None:
    """The version with the latest publication date. Same-day versions are
    ordered by version_numbers(); a tie there keeps catalog order, the later
    entry wins."""
    best = None
    for v in versions:
        if best is None or v.published > best.published:
            best = v
        elif v.published == best.published and version_numbers(
            v.version
        ) >= version_numbers(best.version):
            best = v
    return best


@dataclass(frozen=True)
class Document:
    id: str
    family: str
    title: str
    access: str
    fetch: str
    versions: tuple[Version, ...]
    notes: str = ""
    searched_with: tuple[str, ...] = ()
    listing: str = ""  # "<source>:<key>", "" when no publisher listing exists
    limits: str = ""  # Known Limits of the document itself, "" when none
    unlisted: bool = False  # left out of the per-family Support Level table
    searched_with_from: str = ""  # first version searched_with holds for
    obsoleted_by: tuple[str, ...] = ()  # obsoleting RFCs already recorded
    notes_when_reading: bool = False  # the reading commands print the notes

    def companions_for(self, version: str) -> tuple[str, ...]:
        """The searched_with documents that go with ``version``: all of them
        unless the catalog lists ``version`` before searched_with_from."""
        if not self.searched_with_from:
            return self.searched_with
        listed = [v.version for v in self.versions]
        if version in listed and listed.index(version) < listed.index(
            self.searched_with_from
        ):
            return ()
        return self.searched_with

    @property
    def listing_source(self) -> str:
        """dmtf | nvme | ocp | rfc, or "" without a listing."""
        return self.listing.partition(":")[0]

    @property
    def listing_key(self) -> str:
        return self.listing.partition(":")[2]

    def latest(self, include_wip: bool = False) -> Version | None:
        """Newest version by publication date; WIP only when asked.

        Same-day versions are told apart by their version numbers.
        """
        return _newest(v for v in self.versions if include_wip or not v.wip)

    def newest_open(self) -> Version | None:
        """Newest non-WIP version the tool may download, or None."""
        return _newest(v for v in self.versions if v.open and not v.wip)

    def find_version(self, version: str) -> Version | None:
        for v in self.versions:
            if v.version == version:
                return v
        return None


@dataclass(frozen=True)
class Repo:
    id: str
    url: str
    topics: tuple[str, ...]
    sparse: tuple[str, ...] = ()
    owner: str = ""  # a fork's vendor; "" for what a Release pins (upstream, libspdm)
    ref: str = ""  # the branch a plain clone fetches; "" for the remote's default
    release_tag: str = ""  # "v{version}": a tarball recipe's version as a tag
    moved_from: tuple[str, ...] = ()  # earlier URLs a recipe may still fetch
    tag_form: str = ""  # "v{version}": the project's release tags
    tag_seen: str = ""  # the newest release tag the maintainer has looked at
    tags_unwatched: str = ""  # why refresh does not look for releases
    release_recipe: str = ""  # the recipe that decides when a Release's disagree

    @property
    def watch_form(self) -> str:
        """The form refresh reads the release tags by."""
        return self.tag_form or self.release_tag


# Numbers joined by ".", "_" or the "q" of a quarter (npcm-v26q3). A
# pre-release (4.0.0-rc3) does not match.
_TAG_VERSION = r"\d+(?:[._q]\d+)*"


def tag_version(form: str, tag: str) -> tuple[int, ...] | None:
    """The version a tag of the form names, comparable as numbers with
    trailing zeros dropped (3.0 is 3.0.0); None when the tag is not of the
    form."""
    before, _, after = form.partition("{version}")
    m = re.fullmatch(f"{re.escape(before)}({_TAG_VERSION}){re.escape(after)}", tag)
    if m is None:
        return None
    numbers = [int(n) for n in re.findall(r"\d+", m.group(1))]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


@dataclass
class Catalog:
    families: dict[str, Family]
    documents: list[Document]
    repos: list[Repo] = field(default_factory=list)
    dmtf_not_taken: tuple[str, ...] = ()  # upper-cased DSP ids or prefixes
    dmtf_repos_left_out: tuple[str, ...] = ()  # names under github.com/DMTF
    _index: dict[str, Document] = field(default_factory=dict, repr=False)
    _repo_index: dict[str, Repo] = field(default_factory=dict, repr=False)
    _family_index: dict[str, Family] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self._index = {d.id.lower(): d for d in self.documents}
        self._repo_index = {r.id.lower(): r for r in self.repos}
        self._family_index = {f.lower(): fam for f, fam in self.families.items()}

    def get(self, doc_id: str) -> Document | None:
        return self._index.get(doc_id.strip().lower())

    def family(self, name: str) -> Family | None:
        """The family whose id is NAME in any case (whitespace stripped)."""
        return self._family_index.get(name.strip().lower())

    def by_family(self, family_id: str) -> list[Document]:
        fam = self.family(family_id)
        if fam is None:
            return []
        return [d for d in self.documents if d.family == fam.id]

    @property
    def owners(self) -> set[str]:
        """The vendors whose forks the catalog lists."""
        return {r.owner for r in self.repos if r.owner}

    def get_repo(self, repo_id: str) -> Repo | None:
        return self._repo_index.get(repo_id.strip().lower())

    def by_topic(self, topic: str) -> list[Repo]:
        wanted = topic.strip().lower()
        return [r for r in self.repos if wanted in (t.lower() for t in r.topics)]

    def dmtf_listed(self) -> dict[str, str]:
        """Upper-cased DSP id -> the document whose DMTF listing names it."""
        return _dmtf_listed(self.documents)

    def dmtf_not_taken_covers(self, dsp_id: str) -> bool:
        """True when an entry of ``[listings.dmtf] not_taken`` is the id or
        a prefix of it."""
        wanted = dsp_id.strip().upper()
        return any(wanted.startswith(entry) for entry in self.dmtf_not_taken)


def _dmtf_listed(documents) -> dict[str, str]:
    return {
        d.listing_key.strip().upper(): d.id
        for d in documents
        if d.listing_source == "dmtf"
    }


def _expect(table: dict, key: str, kind, where: str, default=None, required=True):
    if key not in table:
        if required:
            raise CatalogError(f"{where}: missing key '{key}'")
        return default
    value = table[key]
    if not isinstance(value, kind):
        raise CatalogError(
            f"{where}.{key}: expected {kind.__name__}, got {type(value).__name__}"
        )
    return value


def _parse_version(raw: dict, where: str, default_access: str) -> Version:
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: expected a table")
    access = _expect(raw, "access", str, where, default=default_access, required=False)
    if access not in ACCESS_TIERS:
        raise CatalogError(f"{where}.access: '{access}' not one of {ACCESS_TIERS}")
    version = _expect(raw, "version", str, where).strip()
    if not version:
        raise CatalogError(f"{where}.version: must not be empty")
    url = _expect(raw, "url", str, where).strip()
    ftype = _expect(raw, "type", str, where)
    if ftype not in FILE_TYPES:
        raise CatalogError(f"{where}.type: '{ftype}' not one of {FILE_TYPES}")
    published = _expect(raw, "published", str, where)
    try:
        if not _DATE_RE.fullmatch(published):
            raise ValueError
        datetime.date.fromisoformat(published)
    except ValueError:
        raise CatalogError(
            f"{where}.published: '{published}' is not a valid YYYY-MM-DD date"
        ) from None
    wip = _expect(raw, "wip", bool, where, default=False, required=False)
    notes = _expect(raw, "notes", str, where, default="", required=False)
    return Version(version, url, ftype, published, wip, notes, access)


def _parse_document(raw: dict, families: dict[str, Family], where: str) -> Document:
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: expected a table")
    doc_id = _expect(raw, "id", str, where).strip()
    if not doc_id or "/" in doc_id or "\\" in doc_id:
        raise CatalogError(f"{where}.id: '{doc_id}' is empty or contains a slash")
    family = _expect(raw, "family", str, where)
    if family not in families:
        raise CatalogError(f"{where}.family: unknown family '{family}'")
    if families[family].publisher == "IETF":
        if _RFC_PADDED_RE.fullmatch(doc_id):
            raise CatalogError(f"{where}.id: '{doc_id}': {_NO_ZERO}")
        if _RFC_LIKE_RE.fullmatch(doc_id) and not _RFC_RE.fullmatch(doc_id):
            raise CatalogError(f"{where}.id: '{doc_id}' is {_RFC_FORM}")
    title = _expect(raw, "title", str, where)
    access = _expect(raw, "access", str, where)
    if access not in ACCESS_TIERS:
        raise CatalogError(f"{where}.access: '{access}' not one of {ACCESS_TIERS}")
    fetch = _expect(raw, "fetch", str, where)
    if fetch not in FETCH_METHODS:
        raise CatalogError(f"{where}.fetch: '{fetch}' not one of {FETCH_METHODS}")
    notes = _expect(raw, "notes", str, where, default="", required=False)
    notes_when_reading = _expect(
        raw,
        "notes_when_reading",
        bool,
        f"{where} ({doc_id})",
        default=False,
        required=False,
    )
    if notes_when_reading and not notes.strip():
        raise CatalogError(f"{where} ({doc_id}).notes_when_reading: needs notes")
    limits = _expect(raw, "limits", str, where, default="", required=False)
    unlisted = _expect(raw, "unlisted", bool, where, default=False, required=False)
    # A manual document may list no versions at all: the user adds any
    # version they hold (member and NDA documents are registered this way).
    raw_versions = _expect(
        raw, "versions", list, where, default=[], required=fetch != "manual"
    )
    if not raw_versions and fetch != "manual":
        raise CatalogError(f"{where}.versions: must list at least one version")
    versions = []
    seen: set[str] = set()
    for i, rv in enumerate(raw_versions):
        v = _parse_version(rv, f"{where}.versions[{i}]", access)
        if v.version in seen:
            raise CatalogError(
                f"{where}.versions[{i}]: duplicate version '{v.version}'"
            )
        if fetch != "manual" and v.open and not v.url:
            raise CatalogError(
                f"{where}.versions[{i}].url: required for an open version "
                f"when fetch is '{fetch}'"
            )
        seen.add(v.version)
        versions.append(v)
    raw_with = _expect(raw, "searched_with", list, where, default=[], required=False)
    for k, item in enumerate(raw_with):
        if not isinstance(item, str) or not item.strip():
            raise CatalogError(f"{where}.searched_with[{k}]: expected a document id")
        if item.strip().lower() == doc_id.lower():
            raise CatalogError(
                f"{where}.searched_with[{k}]: a document cannot list itself"
            )
    with_from = _expect(
        raw, "searched_with_from", str, where, default="", required=False
    ).strip()
    if with_from and not raw_with:
        raise CatalogError(f"{where}.searched_with_from: needs searched_with")
    if with_from and with_from not in seen:
        raise CatalogError(
            f"{where}.searched_with_from: '{with_from}' is not a version of {doc_id}"
        )
    listing = _expect(raw, "listing", str, where, default="", required=False)
    listing = listing.strip()
    if listing:
        source, _, key = listing.partition(":")
        if source not in LISTING_SOURCES or not key.strip():
            raise CatalogError(
                f"{where}.listing: '{listing}' is not '<source>:<key>' with "
                f"source one of {LISTING_SOURCES}"
            )
        if source == "rfc" and not _RFC_NUMBER_RE.fullmatch(key):
            raise CatalogError(
                f"{where}.listing: '{listing}': the key of an rfc listing is "
                f"the RFC number without a leading zero (rfc:793)"
            )
    elif families[family].publisher == "DMTF" and _DSP_RE.fullmatch(doc_id):
        listing = f"dmtf:{doc_id.upper()}"
    elif families[family].publisher == "IETF" and _RFC_RE.fullmatch(doc_id):
        listing = f"rfc:{_RFC_RE.fullmatch(doc_id).group(1)}"
    raw_obs = _expect(raw, "obsoleted_by", list, where, default=[], required=False)
    for k, item in enumerate(raw_obs):
        if isinstance(item, str) and _RFC_PADDED_RE.fullmatch(item):
            raise CatalogError(f"{where}.obsoleted_by[{k}]: '{item}': {_NO_ZERO}")
        if not isinstance(item, str) or not _RFC_RE.fullmatch(item):
            raise CatalogError(
                f"{where}.obsoleted_by[{k}]: expected an RFC id such as RFC8446"
            )
    if len(set(raw_obs)) != len(raw_obs):
        raise CatalogError(f"{where}.obsoleted_by: an RFC is listed twice")
    return Document(
        doc_id,
        family,
        title,
        access,
        fetch,
        tuple(versions),
        notes,
        tuple(s.strip() for s in raw_with),
        listing,
        limits,
        unlisted,
        with_from,
        tuple(raw_obs),
        notes_when_reading,
    )


def _parse_tag_form(raw: dict, key: str, where: str) -> str:
    """A tag form: ``{version}`` once, nothing else in braces."""
    form = _expect(raw, key, str, where, default="", required=False).strip()
    rest = form.replace("{version}", "", 1)
    if key in raw and (
        "{version}" not in form
        or "{" in rest
        or "}" in rest
        or any(c.isspace() for c in form)
    ):
        raise CatalogError(
            f"{where}.{key}: '{form}' must hold {{version}} once "
            "and nothing else in braces"
        )
    return form


def _parse_watch(raw: dict, release_tag: str, where: str) -> tuple[str, str, str]:
    """(tag_form, tag_seen, tags_unwatched), checked against each other."""
    form = _parse_tag_form(raw, "tag_form", where)
    seen = _expect(raw, "tag_seen", str, where, default="", required=False).strip()
    why = _expect(raw, "tags_unwatched", str, where, default="", required=False).strip()
    if "tags_unwatched" in raw:
        if not why:
            raise CatalogError(f"{where}.tags_unwatched: must say why")
        if form or "tag_seen" in raw:
            raise CatalogError(
                f"{where}: tags_unwatched goes with neither tag_form nor tag_seen"
            )
    elif form and "tag_seen" not in raw:
        raise CatalogError(f"{where}.tag_form: needs tag_seen")
    if "tag_seen" in raw:
        used = form or release_tag
        if not used:
            raise CatalogError(f"{where}.tag_seen: needs tag_form (or release_tag)")
        if tag_version(used, seen) is None:
            raise CatalogError(
                f"{where}.tag_seen: '{seen}' is not a tag of the form '{used}'"
            )
    return form, seen, why


def _parse_repo(raw: dict, where: str) -> Repo:
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: expected a table")
    repo_id = _expect(raw, "id", str, where).strip()
    if not repo_id or "/" in repo_id or "\\" in repo_id or repo_id.startswith("."):
        raise CatalogError(f"{where}.id: '{repo_id}' is not a directory name")
    url = _expect(raw, "url", str, where).strip()
    if not (url.startswith("https://") or url.startswith("file://")):
        raise CatalogError(
            f"{where}.url: '{url}' must start with https:// (or file://)"
        )
    topics = _expect(raw, "topics", list, where)
    if not topics or not all(isinstance(t, str) and t.strip() for t in topics):
        raise CatalogError(f"{where}.topics: must list at least one non-empty topic")
    sparse = _expect(raw, "sparse", list, where, default=[], required=False)
    if not all(isinstance(s, str) and s.strip() for s in sparse):
        raise CatalogError(f"{where}.sparse: expected non-empty path strings")
    owner = _expect(raw, "owner", str, where, default="", required=False)
    if "owner" in raw and not _OWNER_RE.fullmatch(owner):
        raise CatalogError(f"{where}.owner: '{owner}' is not a lowercase name")
    if owner and not (
        repo_id.startswith(f"{owner}-") and len(repo_id) > len(owner) + 1
    ):
        raise CatalogError(f"{where}.id: '{repo_id}' must start with '{owner}-'")
    ref = _expect(raw, "ref", str, where, default="", required=False).strip()
    if "ref" in raw and not ref:
        raise CatalogError(f"{where}.ref: must name a branch or tag")
    release_tag = _parse_tag_form(raw, "release_tag", where)
    moved = _expect(raw, "moved_from", list, where, default=[], required=False)
    for old in moved:
        if not isinstance(old, str) or not (
            old.strip().startswith("https://") or old.strip().startswith("file://")
        ):
            raise CatalogError(
                f"{where}.moved_from: '{old}' must start with https:// (or file://)"
            )
    recipe = _expect(raw, "release_recipe", str, where, default="", required=False)
    recipe = recipe.strip()
    if "release_recipe" in raw and not recipe:
        raise CatalogError(f"{where}.release_recipe: must name a recipe")
    if owner and (release_tag or moved or recipe):
        raise CatalogError(
            f"{where}: release_tag, moved_from and release_recipe are for what a "
            "Release pins; "
            "a vendor tree (owner) has no Release"
        )
    return Repo(
        repo_id,
        url,
        tuple(t.strip() for t in topics),
        tuple(s.strip() for s in sparse),
        owner,
        ref,
        release_tag,
        tuple(old.strip() for old in moved),
        *_parse_watch(raw, release_tag, where),
        release_recipe=recipe,
    )


def parse_catalog(data: dict) -> Catalog:
    """Validate a decoded TOML document into a Catalog."""
    if not isinstance(data, dict):
        raise CatalogError("catalog: top level must be a table")
    schema = _expect(data, "schema_version", int, "catalog")
    if schema != SCHEMA_VERSION:
        raise CatalogError(
            f"catalog.schema_version: {schema} unsupported, expected {SCHEMA_VERSION}"
        )
    raw_families = _expect(data, "families", dict, "catalog")
    if not raw_families:
        raise CatalogError("catalog.families: must define at least one family")
    families: dict[str, Family] = {}
    family_ids: dict[str, str] = {}  # lower-cased id -> the id as written
    for fid, raw in raw_families.items():
        where = f"families.{fid}"
        if not isinstance(raw, dict):
            raise CatalogError(f"{where}: expected a table")
        if not fid or fid != fid.strip():
            raise CatalogError(
                f"{where}: id '{fid}' is empty or has surrounding whitespace"
            )
        twin = family_ids.get(fid.lower())
        if twin is not None:
            raise CatalogError(
                f"{where}: duplicate id '{fid}' (differs from '{twin}' only in case)"
            )
        family_ids[fid.lower()] = fid
        families[fid] = Family(
            fid,
            _expect(raw, "title", str, where),
            _expect(raw, "publisher", str, where),
        )
    raw_docs = _expect(data, "documents", list, "catalog")
    documents: list[Document] = []
    ids: set[str] = set()
    for i, raw in enumerate(raw_docs):
        doc = _parse_document(raw, families, f"documents[{i}]")
        key = doc.id.lower()
        if key in ids:
            raise CatalogError(f"documents[{i}].id: duplicate id '{doc.id}'")
        ids.add(key)
        documents.append(doc)
    for i, doc in enumerate(documents):
        for k, other in enumerate(doc.searched_with):
            if other.lower() not in ids:
                raise CatalogError(
                    f"documents[{i}].searched_with[{k}]: unknown document '{other}'"
                )
    raw_repos = _expect(data, "repos", list, "catalog", default=[], required=False)
    repos: list[Repo] = []
    repo_ids: set[str] = set()
    for i, raw in enumerate(raw_repos):
        repo = _parse_repo(raw, f"repos[{i}]")
        if repo.id.lower() in repo_ids:
            raise CatalogError(f"repos[{i}].id: duplicate id '{repo.id}'")
        repo_ids.add(repo.id.lower())
        repos.append(repo)
    return Catalog(families, documents, repos, *_parse_listings(data, documents, repos))


def _parse_listings(
    data: dict, documents: list[Document], repos: list[Repo]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """``[listings.dmtf]``: ``not_taken``, upper-cased, and
    ``repos_left_out``, both checked."""
    raw = _expect(data, "listings", dict, "catalog", default={}, required=False)
    for source in raw:
        if source != "dmtf":
            raise CatalogError(
                f"listings.{source}: unknown publisher, only 'dmtf' is read"
            )
    dmtf = raw.get("dmtf", {})
    if not isinstance(dmtf, dict):
        raise CatalogError("listings.dmtf: expected a table")
    for key in dmtf:
        if key not in ("not_taken", "repos_left_out"):
            raise CatalogError(
                f"listings.dmtf.{key}: unknown key, expected not_taken "
                f"or repos_left_out"
            )
    entries = _expect(
        dmtf, "not_taken", list, "listings.dmtf", default=[], required=False
    )
    listed = _dmtf_listed(documents)
    out: list[str] = []
    for i, item in enumerate(entries):
        where = f"listings.dmtf.not_taken[{i}]"
        if not isinstance(item, str) or not item.strip().upper().startswith("DSP"):
            raise CatalogError(f"{where}: {item!r} is not a DSP id or a prefix of one")
        entry = item.strip().upper()
        if entry in out:
            raise CatalogError(f"{where}: duplicate entry '{entry}'")
        if entry in listed:
            raise CatalogError(
                f"{where}: '{entry}' is the listing of {listed[entry]}, "
                f"which the catalog takes"
            )
        out.append(entry)
    return tuple(out), _parse_repos_left_out(dmtf, repos)


_DMTF_URL = re.compile(r"^https://github\.com/dmtf/([^/]+?)(?:\.git)?/?$", re.I)


def dmtf_repos(repos: list[Repo]) -> dict[str, str]:
    """Lower-cased name under github.com/DMTF -> the id of the entry."""
    return {m.group(1).lower(): r.id for r in repos if (m := _DMTF_URL.match(r.url))}


def _parse_repos_left_out(dmtf: dict, repos: list[Repo]) -> tuple[str, ...]:
    entries = _expect(
        dmtf, "repos_left_out", list, "listings.dmtf", default=[], required=False
    )
    held = dmtf_repos(repos)
    names: dict[str, str] = {}
    for i, item in enumerate(entries):
        where = f"listings.dmtf.repos_left_out[{i}]"
        if not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", item):
            raise CatalogError(f"{where}: {item!r} is not a repository name")
        if item.lower() in names:
            raise CatalogError(f"{where}: duplicate entry '{item}'")
        if item.lower() in held:
            raise CatalogError(
                f"{where}: '{item}' is the repository of {held[item.lower()]}, "
                f"which the catalog takes"
            )
        names[item.lower()] = item
    return tuple(names.values())


def load_catalog(path: Path | None = None) -> Catalog:
    """Read and validate the catalog file (the shipped one by default)."""
    path = DEFAULT_CATALOG if path is None else path
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except FileNotFoundError as exc:
        raise CatalogError(f"catalog file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise CatalogError(f"{path}: not valid TOML: {exc}") from exc
    return parse_catalog(data)
