"""Command-line entry point for the bmc-spec skill.

Exit codes: 0 done, 1 error (bad catalog, unreadable file), 2 the user must
act (unknown document or version, download impossible, bad arguments),
3 busy (another Session holds the lock the command needs; ``--wait`` says how
long to wait for it). Standard library only; the HTTP client is created
lazily by ``fetch``.
"""

import argparse
import contextlib
import io
import re
import sys
import time
from pathlib import Path

from bmc_toolkit import __version__
from bmc_toolkit.spec import bundle as bundle_mod
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec import extract as extract_mod
from bmc_toolkit.spec import fetch as fetch_mod
from bmc_toolkit.spec import freshness as fresh_mod
from bmc_toolkit.spec import guide as guide_mod
from bmc_toolkit.spec import invocation as invocation_mod
from bmc_toolkit.spec import listing as listing_mod
from bmc_toolkit.spec import lock as lock_mod
from bmc_toolkit.spec import markdown as md_mod
from bmc_toolkit.spec import notes as notes_mod
from bmc_toolkit.spec import plaintext as txt_mod
from bmc_toolkit.spec import refresh as refresh_mod
from bmc_toolkit.spec import registry as registry_mod
from bmc_toolkit.spec import render as render_mod
from bmc_toolkit.spec import search as search_mod
from bmc_toolkit.spec import support as support_mod
from bmc_toolkit.spec import tables as tables_mod
from bmc_toolkit.spec import watch as watch_mod
from bmc_toolkit.spec.catalog import (
    DEFAULT_CATALOG,
    FILE_TYPES,
    LISTING_SOURCES,
    Catalog,
    CatalogError,
    Document,
    Repo,
    dmtf_repos,
    load_catalog,
    version_numbers,
)
from bmc_toolkit.spec.library import (
    DEFAULT_LIBRARY_DIRNAME,
    ENV_LIBRARY,
    PART_SUFFIX,
    Library,
    LibraryError,
    answering_holding,
    file_matches_type,
    latest_held,
    now_iso,
    resolve_library,
    safe_name,
    sha256_of,
)

__all__ = [
    "DEFAULT_LIBRARY_DIRNAME",
    "ENV_LIBRARY",
    "build_parser",
    "main",
    "resolve_library",
]

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_ACTION = 2
EXIT_BUSY = 3  # another Session holds the lock; retry with --wait

# after the name of a missing package; a user of the plugin may have no pip
NO_PACKAGE = (
    "start a new session, where the plugin installs its packages, or "
    "run: pip install -r requirements.txt"
)
ROW_CAP = 300  # a table longer than this is printed one page at a time

MAX_HITS = 50  # find: hits printed per call unless --max says otherwise
MAX_PAGES = 10  # page: pages printed per call unless --max-pages says otherwise
OCP_NOTE_CHARS = 60  # check: how much of an OCP row's description is printed
# refresh --skip-source: the listing sources, and the commit check of
# pinned Markdown versions, and the release watch of the repositories.
REFRESH_SOURCES = (
    *LISTING_SOURCES,
    refresh_mod.PIN_SOURCE,
    watch_mod.WATCH_SOURCE,
)

# Tests replace this to keep the network out.
CLIENT_FACTORY = fetch_mod.default_client


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bmcspec",
        description="Helper CLI for the bmc-spec Claude Code skill.",
    )
    parser.add_argument(
        "--version", action="version", version=f"bmc-toolkit {__version__}"
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="alternative Source Catalog file (default: the shipped one)",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=lock_mod.DEFAULT_WAIT,
        metavar="SECONDS",
        help="how long to wait for another Session's lock before exiting 3 "
        f"(default {lock_mod.DEFAULT_WAIT}; 0 returns at once)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("library", help="print the Library path")

    p = sub.add_parser("catalog", help="list documents in the Source Catalog")
    p.add_argument("document", nargs="?", help="show one document with its versions")
    p.add_argument("--family", help="only documents of this family id (any case)")
    p.add_argument(
        "--table",
        action="store_true",
        help="print the Support Level table (Markdown) instead of the list",
    )
    p.add_argument(
        "--golden",
        type=Path,
        help="Golden Questions file whose Document column marks Verified rows",
    )
    p.add_argument(
        "--by-family",
        action="store_true",
        help="with --table: one heading and table per family (docs/SUPPORT.md)",
    )

    p = sub.add_parser("fetch", help="download a document version into the Library")
    p.add_argument("document", nargs="?", help="document id, e.g. DSP0236")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument("--wip", action="store_true", help="let a WIP version be latest")
    p.add_argument("--force", action="store_true", help="re-download if present")
    p.add_argument("--all", action="store_true", help="latest of every document")
    p.add_argument(
        "--no-extract",
        action="store_true",
        help="leave the version as downloaded (one document: it is extracted "
        "afterwards by default)",
    )

    p = sub.add_parser("add", help="place a file you obtained yourself (Drop-in)")
    p.add_argument("file", type=Path)
    p.add_argument("--document", required=True, help="document id")
    p.add_argument("--version", dest="doc_version", required=True)
    p.add_argument(
        "--force", action="store_true", help="replace a version already present"
    )

    sub.add_parser("scan", help="register files placed into the Library by hand")
    sub.add_parser("status", help="what the Library holds")

    p = sub.add_parser(
        "check", help="ask the publishers whether the catalog is behind (no download)"
    )
    p.add_argument("document", nargs="?", help="one document id; none checks all")

    p = sub.add_parser(
        "refresh",
        help="maintainer: versions the publishers list that the catalog lacks",
    )
    p.add_argument("document", nargs="?", help="one document id; none does all")
    p.add_argument(
        "--write",
        action="store_true",
        help="insert the new entries into the catalog, in publication order",
    )
    p.add_argument(
        "--skip-source",
        action="append",
        default=[],
        choices=REFRESH_SOURCES,
        metavar="SOURCE",
        help="leave out the documents listed by this publisher, or with "
        "github the commit check of pinned Markdown versions, or with repos "
        "the look for new releases and DMTF repositories (repeatable): "
        + ", ".join(REFRESH_SOURCES),
    )

    p = sub.add_parser("extract", help="turn a PDF in the Library into text")
    p.add_argument("document", nargs="?", help="document id")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument("--force", action="store_true", help="re-extract if present")
    p.add_argument("--all", action="store_true", help="every PDF in the Library")

    p = sub.add_parser("find", help="search the Extract of a document")
    p.add_argument("document", help="document id")
    p.add_argument("pattern", help="text to look for (a literal unless --regex)")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument(
        "--regex", action="store_true", help="pattern is a regular expression"
    )
    p.add_argument("--case", action="store_true", help="match case")
    p.add_argument("--context", type=int, default=0, help="lines around each hit")
    p.add_argument(
        "--max",
        dest="max_hits",
        type=int,
        default=MAX_HITS,
        help="hits to print; 0 = all",
    )
    p.add_argument(
        "--only", action="store_true", help="skip the documents searched with this one"
    )

    p = sub.add_parser("section", help="find sections in a document's Outline")
    p.add_argument("document", help="document id")
    p.add_argument("query", help="a section number prefix or words of the title")
    p.add_argument("--version", dest="doc_version", help="exact version string")

    p = sub.add_parser("page", help="print pages of a document's Extract")
    p.add_argument("document", help="document id")
    p.add_argument("page", nargs="?", type=int, help="physical page (1-based)")
    p.add_argument("--to", type=int, help="last page of a range")
    p.add_argument("--section", help="the pages of the first section matching this")
    p.add_argument("--lines", help="lines A-B of a Markdown or text document")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument("--max-pages", type=int, default=MAX_PAGES, help="pages per call")

    p = sub.add_parser("render", help="render a page of the original to PNG")
    p.add_argument("document", help="document id")
    p.add_argument("--page", type=int, required=True, help="physical page (1-based)")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument("--scale", type=float, default=render_mod.DEFAULT_SCALE)
    p.add_argument("--force", action="store_true", help="re-render if present")

    p = sub.add_parser(
        "schema", help="Redfish resources, properties and enum values of a bundle"
    )
    p.add_argument("document", help="document id of a schema bundle")
    p.add_argument("resource", nargs="?", help="resource name (Chassis); none lists")
    p.add_argument("--property", help="one property of the resource")
    p.add_argument("--definition", help="one named definition of the resource's file")
    p.add_argument("--version", dest="doc_version", help="exact version string")

    p = sub.add_parser("repos", help="list the code repositories and held Code Trees")
    p.add_argument("--topic", help="only repositories about this topic")
    p.add_argument(
        "--search", metavar="PATTERN", help="GitHub code search over openbmc via gh"
    )
    p.add_argument(
        "--kernels",
        action="store_true",
        help="the kernel each platform layer of an OpenBMC release builds",
    )
    p.add_argument("--release", help="with --kernels: an OpenBMC release tag or branch")

    p = sub.add_parser("clone", help="bring a repository into the Library")
    p.add_argument("repo", help="repository id (see repos)")
    p.add_argument("--ref", help="a branch, tag or commit of the repository")
    p.add_argument("--release", help="an OpenBMC release tag or branch (2.18.0)")
    p.add_argument(
        "--path",
        action="append",
        default=[],
        help="check out this directory (or a file's) too; repeatable",
    )
    p.add_argument("--force", action="store_true", help="resolve a moving name again")

    p = sub.add_parser("grep", help="search a held Code Tree with git grep")
    p.add_argument("repo", help="repository id")
    p.add_argument("pattern", help="text to look for (fixed string unless --regex)")
    p.add_argument("--ref", help="the Code Tree reached by this ref")
    p.add_argument("--release", help="the Code Tree pinned by this release")
    p.add_argument("--regex", action="store_true", help="pattern is an extended regex")
    p.add_argument(
        "-i", "--ignore-case", action="store_true", help="match regardless of case"
    )
    p.add_argument("--glob", help="only paths matching this git pathspec")
    p.add_argument("--context", type=int, default=0, help="lines around each hit")
    p.add_argument(
        "--max", dest="max_hits", type=int, default=MAX_HITS, help="hits; 0 = all"
    )

    p = sub.add_parser("code", help="print a file of a held Code Tree with a cite")
    p.add_argument("repo", help="repository id")
    p.add_argument("path", help="path inside the repository")
    p.add_argument("--lines", help="A-B, required for files over 200 lines")
    p.add_argument("--ref", help="the Code Tree reached by this ref")
    p.add_argument("--release", help="the Code Tree pinned by this release")

    p = sub.add_parser("prune", help="remove superseded Code Trees and leftovers")
    p.add_argument(
        "--yes", action="store_true", help="really remove (the default only lists)"
    )

    p = sub.add_parser(
        "registry", help="Redfish message registries of a bundle: text, severity, fix"
    )
    p.add_argument("document", help="document id of a registries bundle")
    p.add_argument("registry", nargs="?", help="registry prefix (Base); none lists")
    p.add_argument("message", nargs="?", help="message key (PropertyMissing)")
    p.add_argument("--version", dest="doc_version", help="exact version string")

    notes_mod.add_parsers(sub)  # recall, notes
    invocation_mod.add_parsers(sub)  # invocation
    guide_mod.add_parsers(sub)  # guide
    p = sub.add_parser("table", help="print the tables on a page, whole")
    p.add_argument("document", help="document id")
    p.add_argument("--page", type=int, required=True, help="physical page (1-based)")
    p.add_argument("--version", dest="doc_version", help="exact version string")
    p.add_argument(
        "--index", type=int, help="only the K-th table on the page (1-based)"
    )
    p.add_argument(
        "--force", action="store_true", help="read the PDF again instead of tables.json"
    )
    p.add_argument(
        "--all-rows",
        action="store_true",
        help=f"print every row of a table longer than {ROW_CAP} rows, "
        "not only the page's",
    )
    return parser


def _load(args: argparse.Namespace) -> Catalog:
    return load_catalog(args.catalog)


def _took_over(holder: lock_mod.Holder) -> None:
    print(f"note: took over a stale lock from {holder.describe()}")


def _left_behind(path: Path) -> None:
    print(
        f"note: could not remove {path} (another process has it open); it "
        f"expires as stale in {int(lock_mod.STALE_SECONDS // 60)} minutes"
    )


def _lock(args: argparse.Namespace, directory: Path, command: str) -> lock_mod.Lock:
    """The lock a writing command holds on ``directory``; waits ``--wait``."""
    return lock_mod.Lock(
        directory,
        command,
        wait=args.wait,
        on_takeover=_took_over,
        on_leftover=_left_behind,
    )


def _announce_library(library: Library) -> None:
    if library.ensure():
        print(f"Library created at {library.root}")


def cmd_library(_args: argparse.Namespace) -> int:
    print(resolve_library())
    return EXIT_OK


def _doc_line(catalog: Catalog, doc: Document) -> str:
    latest = doc.latest()
    return "\t".join(
        [
            doc.family,
            doc.id,
            doc.access,
            doc.fetch,
            latest.version if latest else "-",
            doc.title,
            ";".join(v.version for v in doc.versions),
        ]
    )


def cmd_catalog(args: argparse.Namespace) -> int:
    catalog = _load(args)
    if args.table:
        if args.document or args.family is not None:
            print("--table prints every document; drop the document id or --family")
            return EXIT_ACTION
        return _catalog_table(catalog, args.golden, args.by_family)
    if args.golden or args.by_family:
        flag = "--golden" if args.golden else "--by-family"
        print(f"{flag} goes with --table")
        return EXIT_ACTION
    if args.document and args.family is not None:
        print("--family lists a family; drop the document id or --family")
        return EXIT_ACTION
    if args.document:
        doc = catalog.get(args.document)
        if doc is None:
            print(f"unknown document '{args.document}'; run: bmcspec catalog")
            return EXIT_ACTION
        fam = catalog.families[doc.family]
        latest = doc.latest()
        print(f"document: {doc.id}")
        print(f"title: {doc.title}")
        print(f"family: {doc.family} ({fam.publisher})")
        print(f"access: {doc.access}")
        print(f"fetch: {doc.fetch}")
        print(f"latest: {latest.version if latest else '-'}")
        print(f"listing: {doc.listing or '- (hand-maintained)'}")
        if doc.notes:
            print(f"notes: {doc.notes}")
        if doc.limits:
            print(f"limits: {doc.limits}")
        if doc.obsoleted_by:
            print(f"obsoleted_by: {', '.join(doc.obsoleted_by)}")
        if not doc.versions:
            print(
                "versions: (none listed; add any version with: bmcspec add FILE "
                f"--document {doc.id} --version V)"
            )
            return EXIT_OK
        print("versions:")
        newest_first = sorted(
            doc.versions,
            key=lambda v: (v.published, version_numbers(v.version)),
            reverse=True,
        )
        for v in newest_first:
            flag = "wip" if v.wip else "published"
            print(
                f"\t{v.version}\t{v.published}\t{v.type}\t{flag}\t{v.url or '-'}"
                f"\t{v.access}"
            )
            if v.notes:
                # spaces: a line that starts with a tab is a version's row
                print(f"    notes: {v.notes}")
        return EXIT_OK
    docs = catalog.documents
    if args.family is not None:
        fam = catalog.family(args.family)
        if fam is None:
            known = ", ".join(catalog.families)
            print(f"unknown family '{args.family}'; families: {known}")
            return EXIT_ACTION
        docs = catalog.by_family(fam.id)
    for doc in docs:
        print(_doc_line(catalog, doc))
    return EXIT_OK


def _catalog_table(catalog: Catalog, golden: Path | None, by_family: bool) -> int:
    """The Support Level table; Verified from the Golden Questions file."""
    verified: support_mod.Verified = {}
    if golden is not None:
        try:
            verified, problems = support_mod.read_golden(golden, catalog)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"cannot read {golden}: {exc}")
            return EXIT_ERROR
        for problem in problems:
            print(f"{golden}: {problem}", file=sys.stderr)
    render = support_mod.support_by_family if by_family else support_mod.support_table
    for line in render(catalog, verified):
        print(line)
    return EXIT_OK


def _by_hand(doc: Document, ver) -> bool:
    """True when the tool never downloads this version: it is not open, or
    the document is ``manual`` (an open one whose download is a ZIP around
    the PDF, say)."""
    return doc.fetch == "manual" or not ver.open


def _by_hand_message(library: Library, doc: Document, ver) -> str:
    """Why ``fetch`` will not download this version, and what to do."""
    if ver.open:
        return (
            f"{doc.id} {ver.version} is free, but the tool does not download it.\n"
            + fetch_mod.manual_instruction(library, doc, ver)
        )
    lines = [
        f"{doc.id} {ver.version} is {ver.access}: the tool does not download it.",
        fetch_mod.manual_instruction(library, doc, ver),
    ]
    newest = doc.newest_open()
    if newest is not None:
        lines.append(
            f"newest open version: {newest.version}; fetch it with "
            f"--version {fetch_mod.shell_quote(newest.version)}"
        )
    else:
        lines.append("no open version is listed")
    return "\n".join(lines)


def _held(library: Library, doc: Document, ver, force: bool) -> bool:
    """True when the version is already in the Library (a Drop-in, for one
    the tool never downloads) and ``fetch`` will report it skipped rather
    than refuse it; ``--force`` asks for a download, which such a version
    cannot have."""
    return not force and library.find(doc.id, ver.version) is not None


def _resolve_version(doc: Document, requested: str | None, wip: bool):
    if requested:
        ver = doc.find_version(requested)
        if ver is None:
            known = ", ".join(v.version for v in doc.versions)
            return None, (
                f"{doc.id}: unknown version '{requested}'. Known: {known}.\n"
                f"If you have the file, place it under "
                f"specs/{doc.family}/{doc.id}/{safe_name(requested)}/ in the "
                f"Library and run: bmcspec scan"
            )
        return ver, ""
    ver = doc.latest(include_wip=wip)
    if ver is None:
        return None, f"{doc.id}: no published version (use --wip)"
    return ver, ""


def _report(outcome: fetch_mod.Outcome) -> None:
    for a in outcome.attempts:
        print(f"  {outcome.document} {outcome.version}: {a}")
    if outcome.status == "fetched":
        print(f"fetched {outcome.document} {outcome.version} via {outcome.method}")
    elif outcome.status == "skipped":
        print(f"skipped {outcome.document} {outcome.version}: {outcome.message}")
    else:
        print(f"failed {outcome.document} {outcome.version}")
        print(outcome.message)


def cmd_fetch(args: argparse.Namespace) -> int:
    catalog = _load(args)
    library = Library(resolve_library())
    if args.all == bool(args.document):
        print("give a document id or --all (not both)")
        return EXIT_ACTION
    if args.all and args.doc_version:
        print("--version applies to one document; drop it with --all")
        return EXIT_ACTION

    if not args.all:
        doc = catalog.get(args.document)
        if doc is None:
            print(f"unknown document '{args.document}'; run: bmcspec catalog")
            return EXIT_ACTION
        if doc.fetch == "manual" and not doc.versions:
            # No version is listed at all: nothing to resolve, nothing to
            # download; the user places the file they obtained.
            print(
                f"{doc.id} is {doc.access} and lists no versions: the tool does "
                f"not download it. Register the file you obtained with: "
                f"bmcspec add FILE --document {doc.id} --version V"
            )
            return EXIT_ACTION
        ver, problem = _resolve_version(doc, args.doc_version, args.wip)
        if ver is None:
            print(problem)
            return EXIT_ACTION
        if _by_hand(doc, ver) and not _held(library, doc, ver, args.force):
            print(_by_hand_message(library, doc, ver))
            return EXIT_ACTION
        _announce_library(library)
        client = CLIENT_FACTORY()
        outcome = _fetch_locked(args, library, doc, ver, client)
        if outcome is None:
            return EXIT_BUSY
        _report(outcome)
        code = EXIT_OK if outcome.status != "failed" else EXIT_ACTION
        if code == EXIT_OK and not args.no_extract:
            # Leave the version Ready: the Extract (or the unpacked bundle)
            # current, so a hand-run fetch answers at once. A failed
            # extraction, or a missing dependency, is printed with the
            # command to run again; the download itself landed, so the
            # exit code stays 0 in both cases. An archive with nothing to
            # unpack ends at its `skipped` line: extracting it again would
            # skip it again.
            holding = library.find(doc.id, ver.version)
            if holding is not None and _is_ready(holding):
                print(f"skipped {doc.id} {ver.version}: already extracted")
            elif holding is not None:
                state = _make_current(args, holding)
                if state == "busy":
                    return EXIT_BUSY
                if state in ("failed", "unmet"):
                    print(_extract_hint(doc.id, args.doc_version))
        _freshness_notes(catalog, library, [doc.id])
        return code

    todo = []
    gated_notes = []
    for doc in catalog.documents:
        if doc.fetch == "manual":
            continue
        ver = doc.latest(include_wip=args.wip)
        if (
            ver is not None
            and not ver.open
            and not _held(library, doc, ver, args.force)
        ):
            # The latest is gated: take the newest open version instead and
            # say so once; a document with no open version is left alone. A
            # gated latest the user added by hand is held and reported as
            # skipped, except under --force, which re-downloads the open
            # versions and leaves the Drop-in alone (it has no URL to fetch).
            newest = doc.newest_open()
            gated_notes.append(
                f"note: {doc.id} latest {ver.version} is {ver.access}; "
                + (
                    f"fetching {newest.version} instead"
                    if newest is not None
                    else "no open version is listed, nothing fetched"
                )
            )
            ver = newest
        if ver is not None:
            todo.append((doc, ver))
    counts = {"fetched": 0, "skipped": 0, "failed": 0, "busy": 0}
    if todo:
        _announce_library(library)
        client = CLIENT_FACTORY()
    for note in gated_notes:
        print(note)
    for doc, ver in todo:
        outcome = _fetch_locked(args, library, doc, ver, client)
        if outcome is None:
            counts["busy"] += 1
            continue
        _report(outcome)
        counts[outcome.status] += 1
    _freshness_notes(catalog, library, [doc.id for doc, _ in todo])
    print(
        f"summary: fetched {counts['fetched']}, skipped {counts['skipped']}, "
        f"failed {counts['failed']}" + _busy_tail(counts)
    )
    return _batch_exit(counts)


def _fetch_locked(args, library: Library, doc: Document, ver, client, force=None):
    """Fetch one version under its directory's lock; None (after printing
    the busy line) when another Session holds it past ``--wait``. ``force``
    defaults to the command's ``--force``; a reading command passes False
    (its ``--force`` means something else)."""
    if force is None:
        force = args.force
    vdir = library.version_dir(doc.family, doc.id, ver.version)
    try:
        with _lock(args, vdir, f"fetch {doc.id} {ver.version}"):
            # fetch_version looks for the held original inside the lock, so a
            # Session that waited for another's download finds it and skips.
            return fetch_mod.fetch_version(
                library, doc, ver, force=force, client=client
            )
    except lock_mod.Busy as exc:
        print(exc)
        return None


def _busy_tail(counts: dict) -> str:
    return f", busy {counts['busy']}" if counts.get("busy") else ""


def _batch_exit(counts: dict) -> int:
    """Exit code of an --all run: failures first, then busy, then done."""
    if counts["failed"]:
        return EXIT_ACTION
    if counts.get("busy"):
        return EXIT_BUSY
    return EXIT_OK


def _freshness_notes(catalog: Catalog, library: Library, doc_ids: list[str]) -> None:
    """Remind the user when documents have not been checked against their
    publishers lately: one line for a single document, one summary line
    for several; each document is reminded about once, until the next
    check. Reads the Library and writes freshness.json, never the network."""
    if not doc_ids:
        return
    try:
        max_age = fresh_mod.max_age_days(library.root)
    except fresh_mod.FreshnessError as exc:
        print(f"note: {exc}")
        return
    state = fresh_mod.Freshness(library.root)
    due = state.due_documents(catalog, doc_ids, max_age)
    if not due:
        return
    if len(doc_ids) == 1:
        print(state.note_for(due[0], max_age))
    else:
        print(
            f"note: {len(due)} of these documents have not been checked against "
            f"their publishers in the last {max_age} days; run: bmcspec check"
        )
    state.mark_reminded([doc.id for doc in due])
    try:
        state.save()
    except OSError:
        pass  # the reminder repeats next time; nothing else is lost


def cmd_add(args: argparse.Namespace) -> int:
    catalog = _load(args)
    source: Path = args.file
    if not source.is_file():
        print(f"file not found: {source}")
        return EXIT_ACTION
    ext = source.suffix.lower().lstrip(".")
    if ext not in FILE_TYPES:
        print(f"unsupported file type '.{ext}': expected .pdf, .zip, .md or .txt")
        return EXIT_ACTION
    if not file_matches_type(source, ext):
        print(f"{source} is not a {ext} (wrong leading bytes); not added")
        return EXIT_ACTION
    doc = catalog.get(args.document)
    if doc is None:
        print(f"unknown document '{args.document}'; run: bmcspec catalog")
        return EXIT_ACTION
    library = Library(resolve_library())
    # Announced before the existence check below: a "Library created" line
    # cannot precede a refusal, since a held version implies the Library
    # already existed.
    _announce_library(library)
    vdir = library.version_dir(doc.family, doc.id, args.doc_version)
    try:
        with _lock(args, vdir, f"add {doc.id} {args.doc_version}"):
            # Decided inside the lock, like fetch and extract: a Session that
            # waited for another's add sees the finished holding, not the
            # moment its meta.json was away.
            existing = library.find(doc.id, args.doc_version)
            if existing is not None and not args.force:
                origin = "Drop-in" if existing.dropin else existing.meta.get("url", "?")
                print(
                    f"{doc.id} {args.doc_version} is already in the Library at "
                    f"{existing.path} (from {origin}); use --force to replace it"
                )
                return EXIT_ACTION
            vdir = library.add_dropin(source, doc.family, doc.id, args.doc_version, ext)
    except lock_mod.Busy as exc:
        print(exc)
        return EXIT_BUSY
    verb = "replaced" if existing is not None else "added"
    print(f"{verb} {doc.id} {args.doc_version} as Drop-in at {vdir}")
    return EXIT_OK


def cmd_scan(args: argparse.Namespace) -> int:
    catalog = _load(args)
    library = Library(resolve_library())
    if not library.specs.is_dir():
        print(f"Library has no specs/ directory yet: {library.root}")
        return EXIT_OK
    registered = 0
    problems = 0
    for vdir, original in library.unregistered():
        family_dir = vdir.parents[1].name
        doc_dir = vdir.parent.name
        ext = original.suffix.lower().lstrip(".")
        doc = catalog.get(doc_dir)
        if ext not in FILE_TYPES:
            print(f"skipped {vdir}: unsupported file type '{original.name}'")
            problems += 1
            continue
        if not file_matches_type(original, ext):
            print(
                f"skipped {vdir}: '{original.name}' is not a {ext} "
                "(wrong leading bytes)"
            )
            problems += 1
            continue
        if doc is not None and doc.family != family_dir:
            print(
                f"skipped {vdir}: document {doc.id} belongs to family "
                f"'{doc.family}', not '{family_dir}'"
            )
            problems += 1
            continue
        version = vdir.name
        doc_id = doc_dir
        family = family_dir
        if doc is not None:
            doc_id = doc.id
            family = doc.family
            for v in doc.versions:
                if safe_name(v.version) == vdir.name:
                    version = v.version
                    break
        library.write_meta(
            vdir,
            {
                "family": family,
                "document": doc_id,
                "version": version,
                "file": original.name,
                "url": None,
                "fetch_method": "dropin",
                "sha256": sha256_of(original),
                "size": original.stat().st_size,
                "fetched_at": now_iso(),
                "dropin": True,
                "catalog_known": doc is not None,
            },
        )
        note = "" if doc is not None else " (not in catalog)"
        print(f"registered {doc_id} {version} as Drop-in{note}")
        registered += 1
    print(f"scan: registered {registered}, skipped {problems}")
    return EXIT_OK


def _lock_lines(root: Path) -> list[str]:
    """One line per lock in the Library, for ``status``."""
    return [
        f"lock: {h.path} held by {h.describe()}, {'stale' if h.stale else 'live'}"
        for h in lock_mod.locks_under(root)
    ]


def cmd_status(args: argparse.Namespace) -> int:
    library = Library(resolve_library())
    for line in notes_mod.status_reminder(library.root):
        print(line)  # the size reminder leads, as in find and section
    print(f"library: {library.root}")
    holdings = list(library.holdings())
    if not holdings:
        print("(empty)")
        for line in _lock_lines(library.root):
            print(line)
        for line in notes_mod.status_lines(library.root):
            print(line)
        return EXIT_OK
    for h in holdings:
        flag = "dropin" if h.dropin else h.meta.get("fetch_method", "")
        em = h.extract_meta
        extracted = "-"
        if em:
            wanted = extract_mod.EXTRACTOR_VERSION
            if em.get("kind") == "schemas":
                wanted = bundle_mod.BUNDLE_VERSION
            elif em.get("kind") == registry_mod.KIND:
                wanted = registry_mod.REGISTRY_VERSION
            current = em.get("extractor_version") == wanted
            # A line-read original goes by its own reader, whatever kind
            # extract.json names, so status agrees with Ready.
            reader = _LINE_READERS.get(h.original.suffix.lower().lstrip("."))
            if reader is not None:
                current = reader.is_current(h.path)
            extracted = "extracted" if current else "stale"
        outline = em.get("outline_source", "-") if em else "-"
        size = h.meta.get("size", "?")
        print(
            f"{h.family}\t{h.document}\t{h.version}\t{flag}\t{size}"
            f"\t{extracted}\t{outline}"
        )
    for line in _lock_lines(library.root):
        print(line)
    for line in notes_mod.status_lines(library.root):
        print(line)
    try:
        catalog = _load(args)
    except CatalogError as exc:
        print(f"note: freshness not checked, the catalog does not load: {exc}")
        return EXIT_OK
    _freshness_notes(catalog, library, sorted({h.document for h in holdings}))
    return EXIT_OK


# ---------------------------------------------------------- freshness


def _checkable(catalog: Catalog, requested: str | None):
    """(documents to check, exit code): one named document, or every one
    with a listing; a message and exit 2 when the request cannot be met."""
    if requested:
        doc = catalog.get(requested)
        if doc is None:
            print(f"unknown document '{requested}'; run: bmcspec catalog")
            return [], EXIT_ACTION
        if not doc.listing:
            print(
                f"{doc.id} has no publisher listing; its versions are maintained "
                f"by hand in the catalog"
            )
            return [], EXIT_ACTION
        return [doc], EXIT_OK
    return [d for d in catalog.documents if d.listing], EXIT_OK


def _seen_line(doc: Document, seen: listing_mod.Seen) -> str:
    when = f" ({seen.published})" if seen.published else ""
    if doc.listing_source == "ocp":
        link = seen.url or "no link"
        note = seen.note[:OCP_NOTE_CHARS].rstrip()
        if len(seen.note) > OCP_NOTE_CHARS:
            note += "..."
        note = f" [{note}]" if note else ""
        return f"{seen.version}{when} {link} (URL to confirm by hand){note}"
    note = f" [{seen.note}]" if seen.note else ""
    return f"{seen.version}{when} {seen.url}{note}"


def _obsoleted_line(doc: Document, newer) -> str:
    """The line naming the RFCs that obsolete an RFC the catalog lacks."""
    listed = "; ".join(f"{s.version} ({s.url})" for s in newer)
    return (
        f"obsoleted {doc.id}: {fresh_mod.publisher_name(doc)} lists it as "
        f"obsoleted by {listed}"
    )


def _newer_line(doc: Document, check) -> str:
    """The ``newer`` (or, for an RFC, ``obsoleted``) line of a check."""
    if doc.listing_source == "rfc":
        return _obsoleted_line(doc, check.newer)
    listed = "; ".join(_seen_line(doc, s) for s in check.newer)
    return (
        f"newer {doc.id}: catalog latest {check.catalog_latest}, "
        f"{fresh_mod.publisher_name(doc)} lists {listed}"
    )


def cmd_check(args: argparse.Namespace) -> int:
    catalog = _load(args)
    library = Library(resolve_library())
    docs, code = _checkable(catalog, args.document)
    if code != EXIT_OK:
        return code
    state = fresh_mod.Freshness(library.root)
    listings = listing_mod.Listings(CLIENT_FACTORY())
    counts = {"current": 0, "newer": 0, "unreachable": 0}
    newer_sources = set()
    for doc in docs:
        check = fresh_mod.check_document(doc, listings)
        state.record(check)
        counts[check.status] += 1
        if check.status == "current":
            print(f"current {doc.id} {check.catalog_latest}")
        elif check.status == "unreachable":
            print(f"unreachable {doc.id}: {check.problem}")
        else:
            print(_newer_line(doc, check))
            newer_sources.add(doc.listing_source)
    # A manual document with a listing was checked above like any other;
    # the manual line is for those nobody can check.
    unchecked = [
        d.id for d in catalog.documents if not d.listing and d.fetch != "manual"
    ]
    manual = [d for d in catalog.documents if d.fetch == "manual" and not d.listing]
    if not args.document and unchecked:
        print(f"unchecked: {', '.join(unchecked)} (no publisher listing)")
    if not args.document and manual:
        listed = ", ".join(f"{d.id} ({d.access})" for d in manual)
        print(f"unchecked (manual): {listed} (never fetched by the tool)")
    unchecked += [d.id for d in manual]
    if not args.document:
        _check_release(catalog, library, state)
    state.save()
    if newer_sources - {"rfc"}:
        print(
            "nothing was downloaded: a newer version enters the Library only "
            "after the catalog lists it (bmcspec refresh, or a pull request) "
            "or as a Drop-in"
        )
    if "rfc" in newer_sources:
        print(
            "an obsoleting RFC is a different document: the obsoleted one "
            "stays readable and citable, and the catalog adds the new one "
            "only by hand (docs/CATALOG.md)"
        )
    print(
        f"summary: current {counts['current']}, newer {counts['newer']}, "
        f"unreachable {counts['unreachable']}"
        + (f", unchecked {len(unchecked)}" if not args.document else "")
    )
    return EXIT_OK


def _check_release(catalog: Catalog, library: Library, state) -> None:
    """The OpenBMC release line of ``check``, when config.toml pins one."""
    try:
        config = code_mod.load_config(library.root)
    except code_mod.CodeError as exc:
        print(f"unreachable release: {exc}")
        return
    if not config.release:
        return
    source = catalog.get_repo(code_mod.OPENBMC_REPO)
    if source is None:
        print(f"unreachable release: the catalog has no '{code_mod.OPENBMC_REPO}'")
        return
    try:
        newest = fresh_mod.newest_release_tag(source.url)
    except code_mod.CodeError as exc:
        print(f"unreachable release: {exc}")
        state.record_release(config.release, None, str(exc))
        return
    state.record_release(config.release, newest, "")
    head = (
        f"release: {config.release} (config.toml); newest openbmc tag {newest or '-'}"
    )
    if newest is None:
        print(f"{head} (no X.Y.Z tag found)")
        return
    verdict = fresh_mod.release_is_newer(config.release, newest)
    if verdict is None:
        print(f"{head} ({config.release} is a branch, not compared)")
    elif verdict:
        print(f"{head} -> newer")
    else:
        print(f"{head} -> {config.release} is the newest")


def _refreshable(catalog: Catalog, requested: str | None):
    """(documents refresh looks at, exit code): those with a listing or a
    Markdown version (its pin is checked), or the one requested; a message
    and exit 2 when it has neither."""
    if requested:
        doc = catalog.get(requested)
        if doc is not None and refresh_mod.markdown_version(doc) is not None:
            return [doc], EXIT_OK
        return _checkable(catalog, requested)
    return [
        d
        for d in catalog.documents
        if d.listing or refresh_mod.markdown_version(d) is not None
    ], EXIT_OK


def cmd_refresh(args: argparse.Namespace) -> int:
    catalog = _load(args)
    path = args.catalog or DEFAULT_CATALOG
    docs, code = _refreshable(catalog, args.document)
    if code != EXIT_OK:
        return code
    skipped = set(args.skip_source)

    def by_listing(d) -> bool:
        return bool(d.listing) and d.listing_source not in skipped

    def by_pin(d) -> bool:
        return (
            refresh_mod.PIN_SOURCE not in skipped
            and refresh_mod.markdown_version(d) is not None
        )

    if args.document and not (by_listing(docs[0]) or by_pin(docs[0])):
        doc = docs[0]
        if doc.listing_source == "rfc":
            print(
                f"{doc.id} is checked against {fresh_mod.publisher_name(doc)}, "
                f"which --skip-source rfc leaves out"
            )
        elif doc.listing:
            print(
                f"{doc.id} is listed by {doc.listing_source}, which "
                f"--skip-source leaves out"
            )
        else:
            print(
                f"{doc.id} is checked on {refresh_mod.PIN_SOURCE}, which "
                f"--skip-source leaves out"
            )
        return EXIT_ACTION
    docs = [d for d in docs if by_listing(d) or by_pin(d)]
    # No client when every source is skipped: nothing will be read.
    client = CLIENT_FACTORY() if docs else None
    listings = listing_mod.Listings(client) if docs else None
    counts = {"add": 0, "confirm": 0, "changed": 0, "unreachable": 0, "obsoleted": 0}
    # The obsoleted count is in the summary only when an RFC was checked.
    any_rfc = any(by_listing(d) and d.listing_source == "rfc" for d in docs)
    written = 0
    for doc in docs:
        if by_pin(doc):
            pin = refresh_mod.check_pin(doc, client)
            if pin is not None:
                counts[pin.kind] += 1
                print(pin.line())
        if not by_listing(doc):
            continue
        found = refresh_mod.proposals(doc, listings)
        obsoleting = [p.seen for p in found if p.kind == "obsoleted"]
        if obsoleting:
            counts["obsoleted"] += 1
            print(_obsoleted_line(doc, obsoleting))
        for prop in found:
            if prop.kind == "obsoleted":
                continue
            counts[prop.kind] += 1
            if prop.kind == "unreachable":
                print(f"unreachable {doc.id}: {prop.problem}")
            else:
                line = f"{prop.kind} {doc.id} {_seen_line(doc, prop.seen)}"
                if prop.why and doc.listing_source != "ocp":
                    line += f" ({prop.why})"
                print(line)
        to_write = [p.seen for p in found if p.writable]
        if args.write and to_write:
            try:
                refresh_mod.append_versions(path, doc.id, to_write)
            except refresh_mod.UnreadableBlock as exc:
                print(
                    f"skipped {doc.id}: a version block cannot be placed ({exc}); "
                    f"add the entries by hand"
                )
                continue
            except refresh_mod.RefreshError as exc:
                print(f"cannot write {doc.id}: {exc}")
                return EXIT_ERROR
            written += len(to_write)
            print(f"wrote {len(to_write)} version(s) of {doc.id} to {path}")
    watch = ""
    if not args.document and watch_mod.WATCH_SOURCE not in skipped:
        watch = _print_watch(catalog, client, counts)
    unlisted = ""
    # The whole page against the whole catalog: not for one document, and
    # not for a catalog that follows no DMTF document.
    if not args.document and "dmtf" not in skipped and catalog.dmtf_listed():
        unlisted = f", unlisted {_print_unlisted(catalog, listings, counts)}"
    print(
        f"summary: add {counts['add']}, confirm {counts['confirm']}, "
        f"changed {counts['changed']}, unreachable {counts['unreachable']}"
        + (f", obsoleted {counts['obsoleted']}" if any_rfc else "")
        + watch
        + unlisted
        + (f", written {written}" if args.write else " (dry run; --write adds them)")
    )
    return EXIT_OK


def _print_watch(catalog: Catalog, client, counts: dict) -> str:
    """The ``released`` and ``unlisted-repo`` lines of ``refresh``; returns
    their part of the summary, empty for a catalog that watches no
    repository and holds none of DMTF's."""
    part = ""
    repos = watch_mod.watched(catalog)
    if repos:
        reports = watch_mod.new_releases(repos)
        for report in reports:
            print(report.line())
        failed = sum(1 for r in reports if r.problem)
        counts["unreachable"] += failed
        part += f", released {len(reports) - failed}"
    if dmtf_repos(catalog.repos):
        names: list[str] = []
        try:
            names = watch_mod.undecided_repos(catalog, client or CLIENT_FACTORY())
        except watch_mod.WatchError as exc:
            print(f"unreachable unlisted-repo: {exc}")
            counts["unreachable"] += 1
        for name in names:
            print(f"unlisted-repo {name} https://github.com/{watch_mod.ORG}/{name}")
        part += f", unlisted-repos {len(names)}"
    return part


def _print_unlisted(catalog: Catalog, listings, counts: dict) -> int:
    """The ``unlisted`` lines of ``refresh``; returns how many."""
    try:
        found = refresh_mod.unlisted(catalog, listings)
    except listing_mod.ListingError as exc:
        print(f"unreachable unlisted: {exc}")
        counts["unreachable"] += 1
        return 0
    for item in found:
        print(f'unlisted {item.dsp} {item.seen.version} "{item.title}" {item.seen.url}')
    return len(found)


def _extract_one(holding, force: bool) -> str:
    """Extract one holding; returns extracted | skipped | failed | unmet
    (a third-party package is missing)."""
    original = holding.original
    label = f"{holding.document} {holding.version}"
    if not original.is_file():
        print(f"failed {label}: {original} is missing")
        return "failed"
    if original.suffix.lower() == ".zip":
        return _unpack_one(holding, force, label)
    if original.suffix.lower() == ".md":
        return _extract_markdown(holding, force, label)
    if original.suffix.lower() == ".txt":
        return _extract_markdown(holding, force, label, txt_mod)
    if original.suffix.lower() != ".pdf":
        print(
            f"skipped {label}: {original.name} is not a PDF, a ZIP, a Markdown "
            "or a text file"
        )
        return "skipped"
    if not force and extract_mod.is_current(holding.path):
        print(f"skipped {label}: already extracted")
        return "skipped"
    try:
        result = extract_mod.extract_pdf(original)
    except ImportError as exc:
        print(f"failed {label}: {exc}; {NO_PACKAGE}")
        return "unmet"
    except Exception as exc:  # noqa: BLE001 - a broken PDF must not stop --all
        print(f"failed {label}: {type(exc).__name__}: {exc}")
        return "failed"
    extract_mod.write_result(holding.path, result)
    meta = result.to_meta()
    numbers = ""
    if meta["line_numbers"]:
        numbers = f", line numbers on {meta['line_numbered_pages']} pages"
    figures = f", figures on {meta['figure_pages']} pages"
    if meta["figure_errors"]:
        figures += f" (figure pass failed on {meta['figure_errors']} pages)"
    print(
        f"extracted {label}: {meta['pages']} pages in {meta['seconds']}s, "
        f"outline {meta['outline_source']} ({meta['outline_entries']} entries)"
        f"{numbers}{figures}"
    )
    return "extracted"


def _extract_markdown(holding, force: bool, label: str, reader=md_mod) -> str:
    """Write the Outline of a Markdown original (or, with the ``plaintext``
    reader, of a text original); returns extracted | skipped | failed."""
    if not force and reader.is_current(holding.path):
        print(f"skipped {label}: already extracted")
        return "skipped"
    try:
        result = reader.extract(holding.original, holding.path)
    except (md_mod.MarkdownError, OSError) as exc:
        print(f"failed {label}: {exc}")
        return "failed"
    print(
        f"extracted {label}: {result.lines} lines, outline "
        f"{reader.OUTLINE_SOURCE} ({result.entries} entries)"
    )
    return "extracted"


def _unpack_one(holding, force: bool, label: str) -> str:
    """Unpack a schema or registries bundle; returns extracted | skipped |
    failed."""
    if not force and (
        bundle_mod.is_current(holding.path) or registry_mod.is_current(holding.path)
    ):
        print(f"skipped {label}: already extracted")
        return "skipped"
    try:
        result = bundle_mod.unpack(holding.original, holding.path)
        what = f"{result.files} schema files, {result.resources} resources"
    except bundle_mod.NoSchemas:
        try:
            result = registry_mod.unpack(holding.original, holding.path)
            what = f"{result.files} message registries"
        except registry_mod.NoRegistries as exc:
            print(
                f"skipped {label}: no json-schema/ folder, no versioned schema "
                f"files and {exc}"
            )
            return "skipped"
        except registry_mod.RegistryError as exc:
            print(f"failed {label}: {exc}")
            return "failed"
        except OSError as exc:  # a write the platform refused must not stop --all
            print(f"failed {label}: cannot write registries: {exc}")
            return "failed"
    except bundle_mod.BundleError as exc:
        print(f"failed {label}: {exc}")
        return "failed"
    except OSError as exc:  # a write the platform refused must not stop --all
        print(f"failed {label}: cannot write schemas: {exc}")
        return "failed"
    refused = f", {result.refused} unsafe paths refused" if result.refused else ""
    if result.duplicates:
        refused += f", {result.duplicates} duplicate names dropped"
    print(f"extracted {label}: {what} in {result.seconds:.2f}s{refused}")
    return "extracted"


def cmd_extract(args: argparse.Namespace) -> int:
    library = Library(resolve_library())
    if args.all == bool(args.document):
        print("give a document id or --all (not both)")
        return EXIT_ACTION
    if args.all and args.doc_version:
        print("--version applies to one document; drop it with --all")
        return EXIT_ACTION
    if args.all:
        counts = {"extracted": 0, "skipped": 0, "failed": 0, "busy": 0}
        for h in library.holdings():
            outcome = _extract_locked(args, h)
            counts["failed" if outcome == "unmet" else outcome] += 1
        print(
            f"summary: extracted {counts['extracted']}, skipped {counts['skipped']}, "
            f"failed {counts['failed']}" + _busy_tail(counts)
        )
        return _batch_exit(counts)
    catalog = _load(args)
    doc = catalog.get(args.document)
    doc_id = doc.id if doc else args.document
    held = [h for h in library.holdings() if h.document.lower() == doc_id.lower()]
    if args.doc_version:
        holding = next((h for h in held if h.version == args.doc_version), None)
        wanted = args.doc_version
    else:
        holding = latest_held(doc, held)
        wanted = "latest"
    if holding is None:
        print(f"{doc_id} {wanted} is not in the Library; run: bmcspec fetch {doc_id}")
        return EXIT_ACTION
    outcome = _extract_locked(args, holding)
    if outcome == "busy":
        return EXIT_BUSY
    return EXIT_OK if outcome not in ("failed", "unmet") else EXIT_ACTION


def _extract_locked(args: argparse.Namespace, holding, force=None) -> str:
    """``_extract_one`` under the version directory's lock; ``busy`` (after
    printing the busy line) when another Session holds it past ``--wait``.
    The already-extracted check runs inside the lock, so a Session that
    waited for another's extraction reports ``skipped``."""
    if force is None:
        force = args.force
    try:
        with _lock(args, holding.path, f"extract {holding.document} {holding.version}"):
            return _extract_one(holding, force)
    except lock_mod.Busy as exc:
        print(exc)
        return "busy"


def _is_ready(holding) -> bool:
    """Ready: the Extract of a PDF, the unpacked schemas or registries of a
    bundle, or the Outline of a Markdown or text document, are current."""
    if holding.original.suffix.lower() == ".zip":
        return bundle_mod.is_current(holding.path) or registry_mod.is_current(
            holding.path
        )
    if holding.original.suffix.lower() == ".md":
        return md_mod.is_current(holding.path)
    if holding.original.suffix.lower() == ".txt":
        return txt_mod.is_current(holding.path)
    return extract_mod.is_current(holding.path)


_READY_EXIT = {
    "busy": EXIT_BUSY,
    "failed": EXIT_ERROR,
    "unmet": EXIT_ACTION,
    "nothing": EXIT_ERROR,
}


def _make_current(args: argparse.Namespace, holding) -> str:
    """Bring a held version to Ready: extract the PDF or unpack the bundle
    under the version directory's lock when it is not current, printing the
    ``extracted`` line. Returns ready | busy | failed | unmet | nothing
    (skipped, and still not Ready: the original is not something the tool
    extracts, such as an archive without schemas or registries or a file
    that is neither PDF nor ZIP; the ``skipped`` line said why)."""
    if _is_ready(holding):
        return "ready"
    outcome = _extract_locked(args, holding, force=False)
    if outcome in _READY_EXIT:
        return outcome
    return "ready" if _is_ready(holding) else "nothing"


def _not_ready(holding, state: str) -> int:
    """The exit code of a reading command whose version could not be made
    Ready; ``nothing`` gets a closing line of its own, the other outcomes
    were printed by the extraction."""
    if state == "nothing":
        print(f"cannot read {holding.document} {holding.version}: nothing to extract")
    return _READY_EXIT[state]


# ------------------------------------------------------------ reading


def _fetch_hint(name: str, version: str | None) -> str:
    flag = f" --version {fetch_mod.shell_quote(version)}" if version else ""
    return f"run: bmcspec fetch {name}{flag}"


def _extract_hint(name: str, version: str | None) -> str:
    flag = f" --version {fetch_mod.shell_quote(version)}" if version else ""
    return f"run: bmcspec extract {name}{flag}"


_TYPE_NAMES = {"pdf": "PDF", "md": "Markdown", "txt": "text"}
_LINE_TYPES = ("md", "txt")  # read by line numbers, not pages
_LINE_READERS = {"md": md_mod, "txt": txt_mod}


def _type_name(file_type: str) -> str:
    return _TYPE_NAMES.get(file_type, file_type.upper())


def _page_pointer(name: str, file_type: str) -> str:
    """How ``page`` reads a document of this type."""
    return f"bmcspec page {name} " + (
        "--section QUERY" if file_type in _LINE_TYPES else "N"
    )


def _markdown_pointer(
    name: str, version: str, command: str | None, file_type: str = "md"
) -> str:
    """A command that needs pages met a Markdown or text version."""
    what = (
        "a Markdown document with no pages"
        if file_type == "md"
        else "a text document, read by its lines and not by pages"
    )
    text = (
        f"{name} {version} is {what}; read it with: "
        f"bmcspec page {name} --section QUERY, or: bmcspec page {name} --lines A-B"
    )
    if command == "table":
        text += "; its tables are printed as text by page"
    return text


def _wrong_kind(
    name: str,
    version: str,
    file_type: str,
    kinds: tuple[str, ...],
    command: str | None = None,
) -> str:
    """A command met a version of a type it does not read (before any
    download, from the catalog type; or held, from the file): the command
    that reads it."""
    if file_type == "zip":
        return (
            f"{name} {version} is a {file_type} bundle; its schemas are read "
            f"with: bmcspec schema {name}, its registries with: bmcspec "
            f"registry {name}"
        )
    if "zip" in kinds:
        return (
            f"{name} {version} is a {_type_name(file_type)} document, not a "
            f"bundle; read it with: bmcspec find {name} PATTERN, or: "
            + _page_pointer(name, file_type)
        )
    if file_type in _LINE_TYPES:
        return _markdown_pointer(name, version, command, file_type)
    return (
        f"--lines reads a Markdown or text document; {name} {version} is a "
        f"{_type_name(file_type)}: give a page number or --section"
    )


def _nothing_to_read(name: str, doc: Document | None) -> str:
    """Why a document without a catalog Latest and without a held version
    cannot be read."""
    if doc is None:
        return (
            f"{name} is not in the Library and not in the catalog; run: bmcspec catalog"
        )
    if doc.fetch == "manual" and not doc.versions:
        return (
            f"{doc.id} is {doc.access} and lists no versions: the tool does "
            f"not download it. Register the file you obtained with: "
            f"bmcspec add FILE --document {doc.id} --version V"
        )
    return f"{doc.id} has no published version; run: bmcspec fetch {doc.id} --wip"


def _unknown_version(name: str, requested: str, doc: Document | None, held) -> str:
    versions = ", ".join(h.version for h in held) or "-"
    known = ", ".join(v.version for v in doc.versions) if doc else ""
    family = doc.family if doc else "<family>"
    return (
        f"{name} {requested} is not in the Library; held: {versions}. "
        f"Known: {known or '-'}.\n"
        f"If you have the file, place it under specs/{family}/{name}/"
        f"{safe_name(requested)}/ in the Library and run: bmcspec scan"
    )


def _ready_holding(
    args: argparse.Namespace,
    doc_id: str,
    requested,
    kinds: tuple[str, ...] | None = None,
):
    """(holding, document, exit code): the version a reading command answers
    from, downloaded when the Library lacks it: the version asked for, else
    the catalog's Latest, else (offline, or the download failed) the newest
    held version with a note. ``kinds`` (pdf, zip, md, txt) are the types the
    command reads; a catalog version of another type is refused before any
    download. ``holding`` is None when a message was printed; the code is
    then 2 (the user must act) or 3 (busy). Whether the holding is
    extracted is ``_make_current``'s business."""
    catalog = _load(args)
    library = Library(resolve_library())
    doc = catalog.get(doc_id)
    name = doc.id if doc else doc_id
    held = [h for h in library.holdings() if h.document.lower() == name.lower()]
    try:
        offline = fresh_mod.offline(library.root)
    except fresh_mod.FreshnessError as exc:
        print(exc)
        return None, doc, EXIT_ACTION
    if requested:
        holding = next((h for h in held if h.version == requested), None)
        if holding is not None:
            return holding, doc, EXIT_OK
        ver = doc.find_version(requested) if doc else None
        if ver is None:
            print(_unknown_version(name, requested, doc, held))
            return None, doc, EXIT_ACTION
        fallback = None
    else:
        ver = doc.latest() if doc else None
        if ver is None:
            holding = latest_held(doc, held)
            if holding is None:
                print(_nothing_to_read(name, doc))
                return None, doc, EXIT_ACTION
            return holding, doc, EXIT_OK
        holding = next((h for h in held if h.version == ver.version), None)
        if holding is not None:
            return holding, doc, EXIT_OK
        # A held WIP version answers only when nothing released is held.
        fallback = answering_holding(doc, held)
    # The version to read is not held.
    if kinds is not None and ver.type not in kinds:
        print(
            _wrong_kind(
                name, ver.version, ver.type, kinds, getattr(args, "command", None)
            )
        )
        return None, doc, EXIT_ACTION
    # Said before the Library's offline setting is: how to register a version
    # the tool never downloads needs no network, and `fetch` would only say it.
    if _by_hand(doc, ver) and (fallback is None or not offline):
        print(_by_hand_message(library, doc, ver))
        return None, doc, EXIT_ACTION
    if offline:
        if fallback is not None:
            print(
                f"note: {name} {ver.version} is not in the Library and the "
                f"Library is offline; answering from held {fallback.version}"
            )
            return fallback, doc, EXIT_OK
        print(
            f"{name} {ver.version} is not in the Library (config.toml: offline); "
            + _fetch_hint(name, requested)
        )
        return None, doc, EXIT_ACTION
    _announce_library(library)
    outcome = _fetch_locked(args, library, doc, ver, CLIENT_FACTORY(), force=False)
    if outcome is None:
        return None, doc, EXIT_BUSY
    if outcome.status == "failed":
        if fallback is not None:
            reason = "; ".join(outcome.attempts) or "no download URL"
            print(
                f"note: could not fetch {name} {ver.version}: {reason}; "
                f"answering from held {fallback.version}"
            )
            return fallback, doc, EXIT_OK
        _report(outcome)
        return None, doc, EXIT_ACTION
    _report(outcome)
    holding = library.find(name, ver.version)
    if holding is None:  # the download landed and vanished: another Session
        print(
            f"{name} {ver.version} is not in the Library; "
            + _fetch_hint(name, requested)
        )
        return None, doc, EXIT_ACTION
    return holding, doc, EXIT_OK


def _bundle_pointer(holding) -> str:
    """A text command met a bundle: the command that reads it."""
    label = f"{holding.document} {holding.version}"
    ext = holding.original.suffix.lower().lstrip(".")
    if registry_mod.read_meta(holding.path):
        return (
            f"{label} is a {ext} bundle; its registries are read with: "
            f"bmcspec registry {holding.document}"
        )
    return (
        f"{label} is a {ext} bundle; its schemas are read with: "
        f"bmcspec schema {holding.document}"
    )


def _held_type(holding) -> str:
    return holding.original.suffix.lower().lstrip(".")


def _load_version(holding):
    """A Ready holding loaded for reading: a ``markdown.MarkdownVersion``
    for a Markdown original, a ``plaintext.TextVersion`` (one of those) for
    a text original, else the PDF's ``search.Version``."""
    if _held_type(holding) == "md":
        return md_mod.load_version(holding, search_mod.origin_of(holding.meta))
    if _held_type(holding) == "txt":
        return txt_mod.load_version(holding, search_mod.origin_of(holding.meta))
    return search_mod.load_version(holding)


def _open_version(
    args: argparse.Namespace, kinds: tuple[str, ...] = ("pdf", "md", "txt")
):
    """(Version, document, exit code): a loaded version (a PDF's
    ``search.Version``, a ``markdown.MarkdownVersion`` or a
    ``plaintext.TextVersion``) or the code to
    return. ``kinds`` are the types the command reads. The version is
    brought to Ready first: downloaded when the Library lacks it, extracted
    when its Extract is not current."""
    holding, doc, code = _ready_holding(args, args.document, args.doc_version, kinds)
    if holding is None:
        return None, doc, code
    held_type = _held_type(holding)
    if held_type not in kinds:
        if held_type == "zip":
            print(_bundle_pointer(holding))
        else:
            print(
                _wrong_kind(
                    holding.document, holding.version, held_type, kinds, args.command
                )
            )
        return None, doc, EXIT_ACTION
    state = _make_current(args, holding)
    if state != "ready":
        return None, doc, _not_ready(holding, state)
    try:
        version = _load_version(holding)
    except (search_mod.SearchError, md_mod.MarkdownError) as exc:
        print(f"cannot read {holding.document} {holding.version}: {exc}")
        return None, doc, EXIT_ERROR
    # main() prints its notes and runs the Freshness Check after the output
    args.fresh_doc = doc
    args.answered = [version]  # the Notes are served by it
    return version, doc, EXIT_OK


def _hit_line(hit, document: str) -> str:
    if isinstance(hit, md_mod.MarkdownHit):
        section = hit.section.label if hit.section else "-"
        return f"{document} l.{hit.line} | {section} | {hit.text.strip()}"
    where = f"{document} p.{hit.page}"
    if hit.number is not None:
        where += f" line {hit.number}"
    section = hit.section.label if hit.section else "-"
    mark = "[figure] " if hit.figure else ""
    return f"{where} | {section} | {mark}{hit.text.strip()}"


def _context_lines(version, hit, n: int):
    if isinstance(hit, md_mod.MarkdownHit):
        lines = version.lines
        for number in range(max(1, hit.line - n), min(len(lines), hit.line + n) + 1):
            if number != hit.line and number not in version.hidden:
                yield f"    line {number}: {lines[number - 1].rstrip()}"
        return
    lines = version.lines(hit.page)
    for index in range(max(0, hit.index - n), min(len(lines), hit.index + n + 1)):
        if index == hit.index:
            continue
        number = version.line_number(hit.page, index)
        tag = f"line {number}" if number is not None else f"row {index}"
        yield f"    {tag}: {lines[index]}"


def cmd_find(args: argparse.Namespace) -> int:
    version, doc, code = _open_version(args)
    if version is None:
        return code
    targets: list[search_mod.Version | md_mod.MarkdownVersion] = []
    if doc is not None and doc.searched_with and not args.only:
        companions = doc.companions_for(version.version)
        for other in doc.searched_with:
            if other not in companions:
                print(
                    f"note: {other} not searched: it goes with {doc.id} "
                    f"from {doc.searched_with_from}"
                )
        for other in companions:
            # A companion is brought to Ready like the document itself;
            # whatever that prints (fetched, extracted, why not) is a note,
            # and a companion that cannot be read is left out.
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                holding, _, _ = _ready_holding(args, other, None, ("pdf", *_LINE_TYPES))
                if holding is not None and _held_type(holding) not in (
                    "pdf",
                    *_LINE_TYPES,
                ):
                    print(_bundle_pointer(holding))
                    holding = None
                elif holding is not None and _make_current(args, holding) != "ready":
                    holding = None
            for line in buffer.getvalue().splitlines():
                print(line if line.startswith("note: ") else f"note: {line}")
            if holding is None:
                continue
            try:
                targets.append(_load_version(holding))
            except (search_mod.SearchError, md_mod.MarkdownError) as exc:
                print(f"note: cannot read {other}: {exc}")
    targets.append(version)
    args.answered = [version, *targets[:-1]]  # the Notes are served by them
    try:
        hits = [
            (v, h)
            for v in targets
            for h in v.find(args.pattern, regex=args.regex, case=args.case)
        ]
    except re.error as exc:
        print(f"bad regular expression: {exc}")
        return EXIT_ACTION
    if not hits:
        print("no hits")
        return EXIT_OK
    limit = len(hits) if args.max_hits <= 0 else args.max_hits  # 0: no cap
    for v, hit in hits[:limit]:
        print(_hit_line(hit, v.document))
        if args.context > 0:
            for ln in _context_lines(v, hit, args.context):
                print(ln)
            print("--")
    if len(hits) > limit:
        print(
            f"{len(hits) - limit} more hits not shown; narrow the pattern or "
            "raise --max"
        )
    return EXIT_OK


def _section_line(level: int, sec, end: int) -> str:
    if isinstance(sec, md_mod.Heading):
        return f"{level} | {sec.label} | lines {sec.line}-{end}"
    first = f"~{sec.page}" if sec.approximate else str(sec.page)
    return f"{level} | {sec.title} | pages {first}-{end}"


def cmd_section(args: argparse.Namespace) -> int:
    version, _, code = _open_version(args)
    if version is None:
        return code
    matches = version.match_sections(args.query)
    if not matches:
        print("no matching section")
        return EXIT_OK
    for level, sec, end in matches:
        print(_section_line(level, sec, end))
    return EXIT_OK


def cmd_page(args: argparse.Namespace) -> int:
    if args.lines is not None:
        if args.page is not None or args.section is not None:
            print("--lines goes alone, not with a page number or --section")
            return EXIT_ACTION
        if args.to is not None:
            print("--to goes with a page number, not with --lines")
            return EXIT_ACTION
        kinds: tuple[str, ...] = _LINE_TYPES
    elif (args.page is None) == (args.section is None):
        print("give a page number or --section (not both)")
        return EXIT_ACTION
    elif args.section is not None and args.to is not None:
        print("--to goes with a page number, not with --section")
        return EXIT_ACTION
    else:
        kinds = ("pdf",) if args.page is not None else ("pdf", *_LINE_TYPES)
    version, _, code = _open_version(args, kinds)
    if version is None:
        return code
    if isinstance(version, md_mod.MarkdownVersion):
        return _page_markdown(args, version)
    if args.section is not None:
        matches = version.match_sections(args.section)
        if not matches:
            print("no matching section")
            return EXIT_ACTION
        _, sec, end = matches[0]
        first, last = sec.page, end
    else:
        first = args.page
        last = args.to if args.to is not None else args.page
    count = version.page_count
    for n in (first, last):
        if not 1 <= n <= count:
            print(f"page {n} is outside {version.label} (pages 1-{count})")
            return EXIT_ACTION
    if last < first:
        print("--to must not be before the first page")
        return EXIT_ACTION
    span = last - first + 1
    if span > args.max_pages:
        print(
            f"pages {first}-{last} are {span} pages; the limit is {args.max_pages} "
            "per call (--max-pages raises it, or read a narrower range)"
        )
        return EXIT_ACTION
    for n in range(first, last + 1):
        if n > first:
            print()
        print(version.cite(n))
        for ln in search_mod.format_page(version, n):
            print(ln)
    return EXIT_OK


def _page_markdown(args: argparse.Namespace, version) -> int:
    """``page --lines`` or ``page --section`` on a Markdown or text version."""
    limit = md_mod.MAX_LINES
    if args.lines is not None:
        m = re.match(r"^(\d+)-(\d+)$", args.lines.strip())
        if not m or int(m.group(2)) < int(m.group(1)):
            print("--lines takes A-B (line numbers, 1-based)")
            return EXIT_ACTION
        first, last = int(m.group(1)), int(m.group(2))
        total = version.line_count
        if first < 1 or first > total:
            print(
                f"{version.label} has {total} lines; --lines {args.lines} is outside it"
            )
            return EXIT_ACTION
        last = min(last, total)
        span = last - first + 1
        if span > limit:
            print(
                f"lines {first}-{last} are {span} lines; the limit is {limit} per call"
            )
            return EXIT_ACTION
        cite = version.cite(first, last)
    else:
        matches = version.match_sections(args.section)
        if not matches:
            print("no matching section")
            return EXIT_ACTION
        _, heading, last = matches[0]
        first = heading.line
        span = last - first + 1
        if span > limit:
            print(
                f"section {heading.label} is lines {first}-{last} ({span} lines); "
                f"the limit is {limit} per call: read it in parts with --lines, "
                "or give a narrower section"
            )
            return EXIT_ACTION
        cite = version.cite(first, last, section=heading.label)
    print(cite)
    for ln in version.format_lines(first, last):
        print(ln)
    return EXIT_OK


def cmd_render(args: argparse.Namespace) -> int:
    version, _, code = _open_version(args, ("pdf",))
    if version is None:
        return code
    n = args.page
    if not 1 <= n <= version.page_count:
        print(f"page {n} is outside {version.label} (pages 1-{version.page_count})")
        return EXIT_ACTION
    out = version.path / extract_mod.RENDERS_DIRNAME / f"page-{n}.png"
    if out.is_file() and not args.force:
        print(f"rendered {out} (existing; --force to redo)")
    else:
        original = version.original or version.path / "original.pdf"
        try:
            render_mod.render_page(original, n, out, scale=args.scale)
        except ImportError as exc:
            print(f"cannot render: {exc}; {NO_PACKAGE}")
            return EXIT_ACTION
        except (OSError, ValueError) as exc:
            print(f"cannot render page {n} of {version.label}: {exc}")
            return EXIT_ERROR
        print(f"rendered {out}")
    print(version.cite(n, lines="rendered page"))
    return EXIT_OK


# --------------------------------------------------------------- code


def _code_setup(args):
    """(catalog, CodeLibrary, Config) or an exit code after a message."""
    catalog = _load(args)
    root = resolve_library()
    try:
        config = code_mod.load_config(root)
    except code_mod.CodeError as exc:
        print(str(exc))
        return None, None, None, EXIT_ERROR
    return catalog, code_mod.CodeLibrary(root), config, EXIT_OK


def _repo_or_message(catalog, library, repo_id: str, *, guess: bool):
    """The catalog's Repo, or one built for an unlisted repository: from a
    held tree, or (``guess``, for clone) from the openbmc organisation.
    None after a message when nothing fits."""
    repo = catalog.get_repo(repo_id)
    if repo is not None:
        return repo
    name = repo_id.strip()
    if not name or "/" in name or "\\" in name or name.startswith("."):
        print(f"'{repo_id}' is not a repository id; bmcspec repos lists them")
        return None
    held = library.trees(name)
    if held:
        return Repo(name, held[0].url, (), ())
    if guess:
        if "-" in name and name.split("-", 1)[0].lower() in catalog.owners:
            print(
                f"{name} is not in the catalog; vendor repositories are cloned "
                "only from catalog entries (bmcspec repos lists them)"
            )
            return None
        url = code_mod.guess_url(name)
        print(f"note: {name} is not in the catalog; trying {url}")
        return Repo(name, url, (), ())
    print(f"unknown repository '{repo_id}'; bmcspec repos lists them")
    return None


def _vendor_release(repo, args) -> bool:
    """True after a message when --release names a vendor tree: a vendor
    fork is not pinned by an OpenBMC release, its SDK branches are refs."""
    if repo.owner and args.release:
        print(f"{repo.id} has no Release; use --ref with an SDK branch or tag")
        return True
    return False


def _vendor_release_note(repo, release: str) -> str:
    return f"note: {repo.id} has no Release; config.toml release {release} not used"


def _tree_summary(tree: code_mod.Tree) -> str:
    text = f"{tree.short} {tree.provenance.label(tree.fetched_at)}"
    if tree.also:
        text += f" (also {', '.join(name.label() for name in tree.also)})"
    return text + (" superseded" if tree.superseded else "")


def cmd_repos(args: argparse.Namespace) -> int:
    catalog, library, config, code = _code_setup(args)
    if code != EXIT_OK:
        return code
    if args.kernels:
        return _kernels(args, catalog, library, config)
    if args.release:
        print("--release goes with --kernels")
        return EXIT_ACTION
    if args.search:
        try:
            hits = code_mod.gh_search(args.search)
        except code_mod.CodeError as exc:
            print(str(exc))
            return EXIT_ACTION
        print("note: GitHub code search covers default branches only")
        if not hits:
            print("no hits")
            return EXIT_OK
        for repo, path in hits:
            print(f"{repo} {path}")
        return EXIT_OK
    if config.release:
        held = [
            t
            for t in library.trees(code_mod.OPENBMC_REPO)
            if t.answers(("ref", "default"), config.release)
        ]
        resolved = f"openbmc {held[0].short}" if held else "not resolved yet"
        print(f"release: {config.release} (config.toml) -> {resolved}")
    repos = catalog.by_topic(args.topic) if args.topic else catalog.repos
    if args.topic and not repos:
        print(f"no repository has the topic '{args.topic}'")
        return EXIT_ACTION
    for repo in repos:
        trees = [t for t in library.trees(repo.id) if not t.superseded] + [
            t for t in library.trees(repo.id) if t.superseded
        ]
        held = "; ".join(_tree_summary(t) for t in trees) or "-"
        checkout = config.checkouts.get(repo.id.lower())
        mine = f"user checkout: {checkout}" if checkout else "-"
        print(f"{repo.id}\t{held}\t{mine}\t{', '.join(repo.topics)}")
    if not args.topic:  # held repositories the catalog does not list
        listed = {r.id.lower() for r in catalog.repos}
        extra = sorted(
            {t.repo for t in library.trees() if t.repo.lower() not in listed}
        )
        for name in extra:
            trees = library.trees(name)
            held = "; ".join(_tree_summary(t) for t in trees) or "-"
            checkout = config.checkouts.get(name.lower())
            mine = f"user checkout: {checkout}" if checkout else "-"
            print(f"{name}\t{held}\t{mine}\t(not in catalog)")
    return EXIT_OK


def _kernels(args, catalog, library, config) -> int:
    """``repos --kernels``: which repository, branch and commit the kernel
    of each platform layer is, read from the recipes alone."""
    if args.topic or args.search:
        print("give --kernels, --topic or --search, not two of them")
        return EXIT_ACTION
    release = args.release or config.release
    if not release:
        print("--kernels needs a release: --release L, or a release in config.toml")
        return EXIT_ACTION
    try:
        source = _openbmc_tree(args, catalog, library, release, False)
        found = code_mod.kernels(source.path)
    except code_mod.SparseError as exc:
        print(str(exc))
        return EXIT_ERROR
    except code_mod.CodeError as exc:
        print(str(exc))
        return EXIT_ACTION
    except lock_mod.Busy as exc:
        print(exc)
        return EXIT_BUSY
    origin = "" if args.release else " (config.toml)"
    print(f"release: {release}{origin} -> openbmc {source.short}")
    if not found:
        print("no recipe of this release fetches a kernel through KSRC")
    for kernel in found:
        known = next(
            (
                r.id
                for r in catalog.repos
                if code_mod.fetches(kernel.url, r.url, r.moved_from)
            ),
            f"{kernel.url} (not in catalog)",
        )
        print(
            f"{kernel.recipe}\t{known}\t{kernel.branch}\t{kernel.commit}\t"
            f"{kernel.version}"
        )
    return EXIT_OK


def _openbmc_tree(args, catalog, library, release: str, force: bool) -> code_mod.Tree:
    """The openbmc/openbmc Code Tree at the release, fetched if needed."""
    source = catalog.get_repo(code_mod.OPENBMC_REPO)
    if source is None:
        raise code_mod.CodeError(
            f"the catalog has no '{code_mod.OPENBMC_REPO}' repository to resolve "
            f"releases from"
        )
    held = None
    if not force:
        held = next(
            (
                t
                for t in library.trees(source.id)
                if t.answers(("ref",), release) and not t.superseded
            ),
            None,
        )
        if held is not None and code_mod.same_paths(held.sparse, source.sparse):
            return held
    with _clone_lock(args, library, source.id, release):
        if held is not None:  # held, with other paths than the catalog's
            held = library.read_tree(held.path) or held
            note = library.ensure_sparse(held, source.sparse)
            if note:
                print(note)
            return held
        tree, fetched, note = _clone_tree(
            library,
            source.id,
            source.url,
            code_mod.Provenance("ref", release),
            ref=release,
            sparse=source.sparse,
            force=force,
        )
    if note:
        print(note)
    if fetched:
        print(f"cloned {tree.label} (release {release}) -> {tree.path}")
    return tree


def _clone_tree(library, repo_id, url, provenance, *, sparse, **kwargs):
    """``library.clone`` plus the catch-up of a tree it found held with
    other paths than the catalog's: (tree, fetched, note or None). The
    caller holds the clone lock."""
    tree, fetched = library.clone(repo_id, url, provenance, sparse=sparse, **kwargs)
    note = None if fetched else library.ensure_sparse(tree, sparse)
    return tree, fetched, note


def cmd_clone(args: argparse.Namespace) -> int:
    if args.ref and args.release:
        print("give --ref or --release, not both")
        return EXIT_ACTION
    catalog, library, config, code = _code_setup(args)
    if code != EXIT_OK:
        return code
    repo = _repo_or_message(catalog, library, args.repo, guess=True)
    if repo is None or _vendor_release(repo, args):
        return EXIT_ACTION
    try:
        for path in args.path:
            code_mod.clean_path(path)
        if args.path and code_mod.has_patterns(repo.sparse):
            raise code_mod.CodeError(code_mod.patterns_text(repo.id))
    except code_mod.CodeError as exc:
        print(str(exc))
        return EXIT_ACTION
    known = catalog.get_repo(repo.id) is not None
    release = args.release
    if not args.ref and not release and config.release:
        if repo.owner:
            print(_vendor_release_note(repo, config.release))
        else:
            release = config.release
            print(f"release: {release} (from config.toml)")
    if release and repo.id.lower() == code_mod.OPENBMC_REPO:
        args.ref, release = release, None  # the release source: the tag or branch
    # the trees current when this clone starts: taken inside the lock, so a
    # tree another clone superseded while this one waited is not reported
    current: set[str] = set()
    paths = _AddedPaths(library, args.path)
    try:
        if release:
            source = _openbmc_tree(args, catalog, library, release, args.force)
            pin, recipe, tag = _release_pin(source, repo)
            prov = code_mod.Provenance("release", release, source.commit)
            with _clone_lock(args, library, repo.id, f"release {release}"):
                current = _current_commits(library, repo.id)
                if tag is not None:
                    # a tarball recipe: the tag its version names, held as a
                    # --ref tree of that tag and named after the release
                    tree, fetched, note = _clone_tag(library, repo, tag, args, known)
                    pin = tree.commit
                tree, landed, named = _clone_tree(
                    library,
                    repo.id,
                    repo.url,
                    prov,
                    commit=pin,
                    sparse=repo.sparse,
                    force=args.force and tag is None,
                    catalog_known=known,
                )
                if tag is None:
                    fetched, note = landed, named
                paths.add(tree)
        elif args.ref:
            prov = code_mod.Provenance("ref", args.ref)
            with _clone_lock(args, library, repo.id, args.ref):
                current = _current_commits(library, repo.id)
                tree, fetched, note = _clone_tree(
                    library,
                    repo.id,
                    repo.url,
                    prov,
                    ref=args.ref,
                    sparse=repo.sparse,
                    force=args.force,
                    catalog_known=known,
                )
                paths.add(tree)
        else:
            # the catalog's ref, when it names one, is the branch the
            # maintainer chose over the remote's default
            prov = code_mod.Provenance("default", repo.ref)
            with _clone_lock(args, library, repo.id, "default branch"):
                current = _current_commits(library, repo.id)
                tree, fetched, note = _clone_tree(
                    library,
                    repo.id,
                    repo.url,
                    prov,
                    ref=repo.ref or None,
                    sparse=repo.sparse,
                    force=args.force,
                    catalog_known=known,
                )
                paths.add(tree)
    except code_mod.SparseError as exc:
        print(str(exc))
        return EXIT_ERROR
    except code_mod.CodeError as exc:
        print(str(exc))
        return EXIT_ACTION
    except lock_mod.Busy as exc:
        print(exc)
        return EXIT_BUSY
    if note:
        print(note)
    what = tree.provenance.label(tree.fetched_at)
    if fetched:
        print(f"cloned {tree.label} ({what}) -> {tree.path}")
    else:
        print(f"held {tree.label} ({what}) at {tree.path}")
    for old in library.trees(repo.id):
        if old.commit in current and old.superseded:
            print(f"superseded {old.label} ({old.provenance.label(old.fetched_at)})")
    if release and tag is not None:
        tag_name, version = tag
        print(
            f"pin: {tree.short} tag {tag_name} (version {version}) from {recipe} "
            f"of openbmc {source.short}"
        )
    elif release:
        print(f"pin: {tree.short} from {recipe} of openbmc {source.short}")
    return paths.report()


class _AddedPaths:
    """``clone --path``: added while the clone lock is held, reported after
    the lines about the tree. A path that cannot be added leaves the tree,
    which is worth keeping, and decides the exit code."""

    def __init__(self, library, paths: list[str]):
        self.library, self.paths = library, paths
        self.text, self.code = "", EXIT_OK

    def add(self, tree: code_mod.Tree) -> None:
        if not self.paths:
            return
        try:
            self.text = self.library.add_paths(tree, self.paths)
        except code_mod.SparseError as exc:
            self.text, self.code = str(exc), EXIT_ERROR
        except code_mod.CodeError as exc:
            self.text, self.code = str(exc), EXIT_ACTION

    def report(self) -> int:
        if self.text:
            print(self.text)
        return self.code


def _release_pin(source: code_mod.Tree, repo):
    """(SRCREV, recipe, None) from the recipe that pins the repository, or,
    for an entry with ``release_tag`` that no recipe pins, (None, recipe,
    (tag, version)) from the version of the recipe named like it. Prints a
    note when the entry's ``release_recipe`` decided between commits."""
    left_out: list[tuple[str, str]] = []
    try:
        pin, recipe = code_mod.find_pin_recipe(
            source.path,
            repo.id,
            repo.url,
            repo.moved_from,
            prefer=repo.release_recipe,
            left_out=left_out,
        )
        if left_out:
            others = "; ".join(f"{path} pins {rev[:12]}" for path, rev in left_out)
            print(
                f"note: {repo.release_recipe} decides the commit of {repo.id}; "
                f"left out: {others}"
            )
        return pin, recipe, None
    except code_mod.NoRecipe:
        if not repo.release_tag:
            raise
    version, recipe = code_mod.find_recipe_version(source.path, repo.id)
    return None, recipe, (code_mod.release_tag(repo.release_tag, version), version)


def _clone_tag(library, repo, tag, args, known):
    """The Code Tree at the tag a release's recipe version names, as
    ``clone --ref TAG`` holds it: (tree, fetched, note)."""
    tag_name, version = tag
    try:
        return _clone_tree(
            library,
            repo.id,
            repo.url,
            code_mod.Provenance("ref", tag_name),
            ref=tag_name,
            tag=True,  # refs/tags/<tag>: not a branch of that name, not a commit id
            sparse=repo.sparse,
            force=args.force,
            catalog_known=known,
        )
    except code_mod.SparseError:
        raise
    except code_mod.CodeError as exc:
        try:
            missing = not code_mod.remote_has_tag(repo.url, tag_name)
        except code_mod.CodeError:
            # the remote cannot be asked either: the fetch's error says
            # what was being fetched, the ls-remote one does not
            missing = False
        if not missing:
            raise
        raise code_mod.CodeError(
            f"the release builds {repo.id} {version}, but {repo.url} has no tag "
            f"{tag_name}"
        ) from exc


def _current_commits(library: code_mod.CodeLibrary, repo: str) -> set[str]:
    return {t.commit for t in library.trees(repo) if not t.superseded}


def _clone_lock(args, library: code_mod.CodeLibrary, repo: str, what: str):
    return _lock(args, library.repo_dir(repo), f"clone {repo} {what}")


def cmd_prune(args: argparse.Namespace) -> int:
    root = resolve_library()
    library = code_mod.CodeLibrary(root)
    doomed = [t for t in library.trees() if t.superseded]
    stale = [h for h in lock_mod.locks_under(root) if h.stale]
    leftovers = _leftovers(root, library)
    if not doomed and not leftovers and not stale:
        print("nothing to prune: no superseded Code Tree, no leftover, no stale lock")
        return EXIT_OK
    verb = "removed" if args.yes else "would remove"
    failed = 0
    for tree in doomed:
        why = (
            f"{tree.label}, {tree.provenance.label(tree.fetched_at)}, "
            f"superseded by {tree.superseded_by[:7]}"
        )
        failed += _prune_path(tree.path, f"{verb} {tree.path} ({why})", args.yes)
    for path in leftovers:
        failed += _prune_path(path, f"{verb} {path} (leftover)", args.yes)
    removed = 0
    kept = 0
    gone = 0
    for holder in stale:
        line = f"{verb} {holder.path} (stale lock, {holder.describe()})"
        if not args.yes:
            print(line)
            continue
        # The same protocol a writer uses to take a stale lock over: the
        # take-over gate, a re-read inside it, and no removal of a fresh lock.
        outcome = lock_mod.remove_stale_lock(holder.path)
        if outcome == "removed":
            print(line)
            removed += 1
        elif outcome == "stuck":
            print(f"failed {holder.path}: another process has it open")
            failed += 1
        elif outcome == "gone":
            # Its holder released it: nothing is left to remove or to keep.
            print(f"gone {holder.path} (released meanwhile)")
            gone += 1
        else:
            why = {
                "fresh": "taken over meanwhile",
                "busy": "take-over in progress",
            }[outcome]
            print(f"kept {holder.path} ({why})")
            kept += 1
    tail = "" if args.yes else " (dry run; --yes removes them)"
    counted = removed if args.yes else len(stale)
    kept_tail = f", {kept} kept" if kept else ""
    gone_tail = f", {gone} gone" if gone else ""
    print(
        f"prune: {len(doomed)} superseded tree(s), {len(leftovers)} leftover(s), "
        f"{counted} stale lock(s){kept_tail}{gone_tail}{tail}"
    )
    return EXIT_ERROR if failed else EXIT_OK


def _leftovers(root: Path, library: code_mod.CodeLibrary) -> list[Path]:
    """Temporary files and directories nobody is working on: ``.tmp-*``
    clone directories, ``.part`` files and abandoned take-over files
    (``.lock.takeover``) under the root, ``specs/`` and ``code/``, skipping
    any directory whose lock is live, and files younger than the stale age
    (a lock-free ``render`` may be writing one)."""
    found = []
    if library.code.is_dir():
        for rdir in sorted(p for p in library.code.iterdir() if p.is_dir()):
            if lock_mod.live_holder(rdir) is not None:
                continue
            found += sorted(
                p for p in rdir.iterdir() if p.is_dir() and p.name.startswith(".tmp-")
            )
    candidates = []
    for pattern in ("*" + PART_SUFFIX, lock_mod.TAKEOVER_NAME):
        candidates += root.glob(pattern)
        candidates += (root / "specs").glob("*/*/*/**/" + pattern)
        candidates += (root / "code").glob("*/**/" + pattern)
    for path in sorted(set(candidates)):
        if not path.is_file() or _young(path):
            continue
        if lock_mod.live_holder(_locked_dir(root, path)) is not None:
            continue
        found.append(path)
    return found


def _locked_dir(root: Path, path: Path) -> Path:
    """The directory whose lock guards ``path``: the version directory under
    ``specs/`` (renders included), ``code/<repo>`` under ``code/``."""
    rel = path.relative_to(root).parts
    if rel[0] == "specs" and len(rel) >= 4:
        return root.joinpath(*rel[:4])
    if rel[0] == "code" and len(rel) >= 2:
        return root.joinpath(*rel[:2])
    return path.parent


def _young(path: Path) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return True  # gone already: not ours to list
    return age <= lock_mod.STALE_SECONDS


def _prune_path(path: Path, line: str, really: bool) -> int:
    """Print the line and, when ``really``, remove the file or directory;
    1 on failure."""
    if really:
        try:
            if path.is_dir():
                code_mod._rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except (code_mod.CodeError, OSError) as exc:
            print(f"failed {path}: {exc}")
            return 1
    print(line)
    return 0


def _select_tree(args, catalog, library, config, repo):
    """(tree, notes): the Code Tree a reading command works on.

    A user checkout wins; then the named ref or release; then the config
    release; then a held tree of the branch the catalog ref names (a
    superseded one still counts); then the newest default-branch tree.
    CodeError says what to run when nothing fits.
    """
    notes = []
    checkout = config.checkouts.get(repo.id.lower())
    if checkout is not None:
        tree = code_mod.checkout_tree(repo.id, repo.url, checkout)
        asked = args.ref or args.release
        if asked:
            notes.append(f"note: using the user checkout {checkout} instead of {asked}")
        return tree, notes
    trees = library.trees(repo.id)
    if args.ref:
        found = (
            library.held(repo.id, args.ref) if code_mod._SHA.match(args.ref) else None
        )
        if found is None:
            found = _named_tree(trees, ("ref", "default"), args.ref)
        if found is None:
            raise code_mod.CodeError(
                f"{repo.id} is not held at {args.ref}; run: bmcspec clone {repo.id} "
                f"--ref {fetch_mod.shell_quote(args.ref)}"
            )
        return found, notes
    release = args.release or config.release
    if release and repo.owner:
        notes.append(_vendor_release_note(repo, release))
        release = None
    if release:
        if not args.release:
            notes.append(f"note: release {release} from config.toml")
        if repo.id.lower() == code_mod.OPENBMC_REPO:
            kind = "ref"  # the release source is held at the tag or branch itself
        else:
            kind = "release"
        pinned = _named_tree(trees, (kind,), release)
        if pinned is None:
            raise code_mod.CodeError(
                f"{repo.id} is not held at release {release}; run: bmcspec clone "
                f"{repo.id} --release {fetch_mod.shell_quote(release)}"
            )
        return pinned, notes
    if repo.ref:
        # the catalog's ref names the branch, as --ref does: a tree held under
        # --ref counts, and so does one a later ref superseded but not pruned
        named = [
            t
            for t in trees
            if t.answers(("ref", "default"), repo.ref) or t.default_branch == repo.ref
        ]
        named.sort(key=lambda t: t.superseded)
        if named:
            found = named[0].answers(("ref", "default"), repo.ref)
            return (named[0].as_asked(found) if found else named[0]), notes
    current = [t for t in trees if t.is_default and not t.superseded]
    if current:
        # the tree a plain clone answers with: the newest of that branch
        return library.newest_of_branch(current[0]), notes
    if trees:  # no current default tree: the newest tree prune keeps
        return sorted(trees, key=lambda t: t.superseded)[0], notes
    raise code_mod.CodeError(
        f"{repo.id} is not in the Library; run: bmcspec clone {repo.id}"
    )


def _named_tree(trees, kinds: tuple[str, ...], name: str) -> code_mod.Tree | None:
    """The tree held under ``name`` (its provenance or an ``also`` entry of
    one of ``kinds``), a current one before a superseded one, as a cite
    names it; None when no tree has the name."""
    named = [t for t in trees if t.answers(kinds, name)]
    named.sort(key=lambda t: (t.superseded, ""))
    if not named:
        return None
    return named[0].as_asked(named[0].answers(kinds, name))


def _reading_tree(args):
    """(tree, repo, notes, exit code) for grep and code."""
    if args.ref and args.release:
        print("give --ref or --release, not both")
        return None, None, [], EXIT_ACTION
    catalog, library, config, code = _code_setup(args)
    if code != EXIT_OK:
        return None, None, [], code
    repo = _repo_or_message(catalog, library, args.repo, guess=False)
    if repo is None or _vendor_release(repo, args):
        return None, None, [], EXIT_ACTION
    try:
        tree, notes = _select_tree(args, catalog, library, config, repo)
    except code_mod.CodeError as exc:
        print(str(exc))
        return None, None, [], EXIT_ACTION
    return tree, repo, notes, EXIT_OK


def cmd_grep(args: argparse.Namespace) -> int:
    tree, repo, notes, code = _reading_tree(args)
    if tree is None:
        return code
    if args.max_hits < 0:
        print("--max must be 0 or more")
        return EXIT_ACTION
    try:
        hits = code_mod.grep(
            tree,
            args.pattern,
            regex=args.regex,
            glob=args.glob,
            context=max(0, args.context),
            ignore_case=args.ignore_case,
        )
    except code_mod.CodeError as exc:
        print(str(exc))
        return EXIT_ACTION
    for note in notes:
        print(note)
    matches = [h for h in hits if not h.context and h.line]
    if not matches:
        print("no hits")
        return EXIT_OK
    limit = args.max_hits or len(matches)
    blocks: list[list[code_mod.Hit]] = [[]]
    for hit in hits:  # separators split blocks; context lines stay in theirs
        if hit.line == 0:
            blocks.append([])
        elif args.context:
            blocks[-1].append(hit)
        else:
            blocks.append([hit])  # no context: every hit stands alone
    shown = 0
    for i, block in enumerate(b for b in blocks if b):
        if shown >= limit:
            break
        if i and args.context:
            print("--")
        for hit in block:
            if shown >= limit:
                break  # the cap counts hits; trailing context goes with them
            if hit.context:
                print(f"    line {hit.line}: {hit.text}")
            else:
                print(f"{repo.id}@{tree.short} {hit.path}:{hit.line} | {hit.text}")
                shown += 1
    more = len(matches) - shown
    if more > 0:
        print(f"{more} more hits not shown; narrow the pattern or raise --max")
    return EXIT_OK


def _not_checked_out(args, tree: code_mod.Tree, repo) -> str | None:
    """What to run for a file the commit has and the checkout leaves out;
    None when that is not why it could not be read."""
    directory = code_mod.left_out(tree, args.path)
    if directory is None:
        return None
    text = (
        f"{args.path} is not a file in {tree.label} as held: the commit has it, "
        f"but it is not checked out"
    )
    if code_mod.has_patterns(tree.sparse):
        return f"{text}: {code_mod.patterns_text(repo.id)}"
    directory = fetch_mod.shell_quote(directory)
    named = _clone_name(args, tree)
    return f"{text}; run: bmcspec clone {repo.id}{named} --path {directory}"


def _clone_name(args, tree: code_mod.Tree) -> str:
    """The flag that makes ``clone`` reach the tree a command read. Without
    a flag a command may have read a tree held only under a ref or a
    release, which a plain ``clone`` would not find."""
    if args.release:
        return f" --release {fetch_mod.shell_quote(args.release)}"
    if tree.superseded:
        return f" --ref {tree.commit}"  # its name reaches a newer tree
    if args.ref:
        return f" --ref {fetch_mod.shell_quote(args.ref)}"
    if tree.provenance.kind in ("ref", "release"):
        name = fetch_mod.shell_quote(tree.provenance.name)
        return f" --{tree.provenance.kind} {name}"
    return ""


def cmd_code(args: argparse.Namespace) -> int:
    tree, repo, notes, code = _reading_tree(args)
    if tree is None:
        return code
    try:
        path, lines = code_mod.read_lines(tree, args.path)
    except code_mod.CodeError as exc:
        print(_not_checked_out(args, tree, repo) or str(exc))
        return EXIT_ACTION
    if lines and lines[-1] == "":
        lines.pop()  # the file's final newline
    total = len(lines)
    first, last = 1, total
    if args.lines:
        m = re.match(r"^(\d+)-(\d+)$", args.lines.strip())
        if not m:
            print("--lines takes A-B (line numbers, 1-based)")
            return EXIT_ACTION
        first, last = int(m.group(1)), int(m.group(2))
        if first < 1 or last < first or first > total:
            print(f"{path} has {total} lines; --lines {args.lines} is outside it")
            return EXIT_ACTION
        last = min(last, total)
    elif total > code_mod.MAX_WHOLE_FILE:
        print(
            f"{path} has {total} lines; give --lines A-B "
            f"(a whole file is printed only up to {code_mod.MAX_WHOLE_FILE} lines)"
        )
        return EXIT_ACTION
    for note in notes:
        print(note)
    print(code_mod.cite(tree, path, first, last, repo.url))
    width = len(str(last))
    for n in range(first, last + 1):
        print(f"{str(n).rjust(width)}  {lines[n - 1]}".rstrip())
    return EXIT_OK


# ------------------------------------------------------------- schema


def _bundle_cite(holding, file: str, pointer: str) -> str:
    return " | ".join(
        [
            f"cite: {holding.family}",
            f"{holding.document} {holding.version}",
            bundle_mod.label_of(file),
            f"file {file}",
            pointer,
            search_mod.origin_of(holding.meta),
            str(holding.path),
        ]
    )


def cmd_schema(args: argparse.Namespace) -> int:
    if args.property and args.definition:
        print("give --property or --definition, not both")
        return EXIT_ACTION
    holding, catalog_doc, code = _ready_holding(
        args, args.document, args.doc_version, ("zip",)
    )
    if holding is None:
        return code
    label = f"{holding.document} {holding.version}"
    doc = holding.document
    held_type = _held_type(holding)
    if held_type != "zip":
        print(
            f"{label} is a {_type_name(held_type)} document, not a schema "
            f"bundle; read it with: bmcspec find {doc} PATTERN, or: "
            + _page_pointer(doc, held_type)
        )
        return EXIT_ACTION
    state = _make_current(args, holding)
    if state != "ready":
        return _not_ready(holding, state)
    if not bundle_mod.is_current(holding.path):
        print(
            f"{label} is a registries bundle, not a schema bundle; read it with: "
            f"bmcspec registry {doc}"
        )
        return EXIT_ACTION
    args.fresh_doc = catalog_doc
    schemas = bundle_mod.Schemas(holding.path)
    try:
        return _schema_output(args, holding, schemas)
    except bundle_mod.SchemaError as exc:
        print(f"cannot read the schemas of {label}: {exc}")
        return EXIT_ERROR


def _schema_output(args, holding, schemas: bundle_mod.Schemas) -> int:
    if not args.resource:
        for res in schemas.resources():
            print(f"{res.name}\t{res.version or '-'}")
        return EXIT_OK
    res = schemas.resource(args.resource)
    if res is None:
        names = schemas.similar(args.resource)
        if names:
            found = ", ".join(names)
            print(f"no resource named {args.resource!r}; containing it: {found}")
        else:
            print(
                f"no resource named {args.resource!r}; "
                f"bmcspec schema {holding.document} lists them"
            )
        return EXIT_ACTION
    defs = schemas.load(res.file).get("definitions", {})
    names = ", ".join(sorted(defs)) if isinstance(defs, dict) and defs else "-"
    if args.definition:
        found = schemas.lookup_definition(res, args.definition)
        if not found:
            print(
                f"{res.file} has no definition named {args.definition!r}; "
                f"bmcspec schema {holding.document} {res.name} lists them"
            )
            return EXIT_ACTION
        if len(found) > 1:
            print(
                f"{res.file} refers to more than one definition named "
                f"{args.definition!r}; read one with:"
            )
            for where in found:
                key = where.pointer.rsplit("/", 1)[-1]
                owner = bundle_mod.resource_name(where.file) or where.file
                print(f"  bmcspec schema {holding.document} {owner} --definition {key}")
            return EXIT_ACTION
        where = found[0]
        _print_node(holding, schemas, where, where.pointer.rsplit("/", 1)[-1])
        return EXIT_OK
    main = schemas.main_definition(res)
    if main is None:
        print(
            f"{res.file} has no definition named {res.name}; it defines: {names}; "
            f"read one with: bmcspec schema {holding.document} {res.name} "
            f"--definition NAME"
        )
        return EXIT_ACTION
    if args.property:
        where = schemas.property(main, args.property)
        if where is None:
            print(
                f"{res.label} has no property named {args.property!r}; "
                f"bmcspec schema {holding.document} {res.name} lists them"
            )
            return EXIT_ACTION
        name = where.pointer.rsplit("/", 1)[-1]
        _print_node(holding, schemas, where, name, is_property=True)
        return EXIT_OK
    print(_bundle_cite(holding, main.file, main.pointer))
    lines = bundle_mod.property_lines(schemas, main)
    print(f"schema: {res.label} | {len(lines)} properties | definitions: {names}")
    for ln in lines:
        print(ln)
    return EXIT_OK


def _print_node(
    holding, schemas, where, name: str, *, is_property: bool = False
) -> None:
    print(_bundle_cite(holding, where.file, where.pointer))
    node = where.node
    kind = schemas.type_of(node, where.file)
    if is_property:
        access = "readonly" if node.get("readonly") else "writable"
        added = node.get("versionAdded")
        added = f"added {bundle_mod.dotted(added)}" if added else "-"
        print(f"property: {name} | {kind} | {access} | {added}")
    else:
        print(f"definition: {name} | {kind}")
    for ln in bundle_mod.detail_lines(node):
        print(ln)
    if "enum" in node:
        for ln in bundle_mod.enum_lines(node):
            print(ln)
    else:
        enum = schemas.enum_of(node, where.file, where.pointer)
        if enum is not None:
            if (enum.file, enum.pointer) != (where.file, where.pointer):
                print(_bundle_cite(holding, enum.file, enum.pointer))
            for ln in bundle_mod.enum_lines(enum.node):
                print(ln)
    for ln in bundle_mod.parameter_lines(schemas, where):
        print(ln)
    for param, enum in bundle_mod.parameter_enums(schemas, where):
        print(f"parameter {param}:")
        print(_bundle_cite(holding, enum.file, enum.pointer))
        for ln in bundle_mod.enum_lines(enum.node):
            print(ln)
    if "properties" in node and not is_property:
        print("properties:")
        for ln in bundle_mod.property_lines(schemas, where):
            print("  " + ln)


def _section_lookup(version: search_mod.Version):
    """The label of the Outline entry in force where a table starts, given
    the lines of its first page and how many of them are above it."""

    def lookup(page: int, start: tables_mod.TableStart) -> str | None:
        section = version.section_below(page, start.lines, start.above)
        return section.label if section else None

    return lookup


def cmd_registry(args: argparse.Namespace) -> int:
    holding, catalog_doc, code = _ready_holding(
        args, args.document, args.doc_version, ("zip",)
    )
    if holding is None:
        return code
    label = f"{holding.document} {holding.version}"
    doc = holding.document
    held_type = _held_type(holding)
    if held_type != "zip":
        print(
            f"{label} is a {_type_name(held_type)} document, not a registries "
            f"bundle; read it with: bmcspec find {doc} PATTERN, or: "
            + _page_pointer(doc, held_type)
        )
        return EXIT_ACTION
    state = _make_current(args, holding)
    if state != "ready":
        return _not_ready(holding, state)
    if not registry_mod.is_current(holding.path):
        print(
            f"{label} is a schema bundle, not a registries bundle; read it with: "
            f"bmcspec schema {doc}"
        )
        return EXIT_ACTION
    args.fresh_doc = catalog_doc
    registries = registry_mod.Registries(holding.path)
    try:
        return _registry_output(args, holding, registries)
    except registry_mod.RegistryError as exc:
        print(f"cannot read the registries of {label}: {exc}")
        return EXIT_ERROR


def _registry_output(args, holding, registries: registry_mod.Registries) -> int:
    doc = holding.document
    if not args.registry:
        for reg in registries.registries():
            print(f"{reg.prefix}\t{reg.version}\t{reg.count} messages")
        return EXIT_OK
    reg = registries.registry(args.registry)
    if reg is None:
        names = registries.similar(args.registry)
        if names:
            print(
                f"no registry named {args.registry!r}; containing it: "
                + ", ".join(names)
            )
        else:
            print(
                f"no registry named {args.registry!r}; "
                f"bmcspec registry {doc} lists them"
            )
        return EXIT_ACTION
    if not args.message:
        print(_registry_cite(holding, reg, "#/Messages"))
        print(f"registry: {reg.label} | {reg.count} messages | ids {reg.id_prefix}.*")
        for m in registries.messages(reg):
            print(registry_mod.message_line(m))
        return EXIT_OK
    msg = registries.message(reg, args.message)
    if msg is None:
        names = registries.similar_messages(reg, args.message)
        if names:
            print(
                f"{reg.label} has no message named {args.message!r}; containing it: "
                + ", ".join(names)
            )
        else:
            print(
                f"{reg.label} has no message named {args.message!r}; "
                f"bmcspec registry {doc} {reg.prefix} lists them"
            )
        return EXIT_ACTION
    print(_registry_cite(holding, reg, msg.pointer))
    for ln in registry_mod.detail_lines(msg):
        print(ln)
    return EXIT_OK


def _registry_cite(holding, reg: registry_mod.Registry, pointer: str) -> str:
    return " | ".join(
        [
            f"cite: {holding.family}",
            f"{holding.document} {holding.version}",
            reg.label,
            f"file {reg.file}",
            pointer,
            search_mod.origin_of(holding.meta),
            str(holding.path),
        ]
    )


def cmd_table(args: argparse.Namespace) -> int:
    version, _, code = _open_version(args, ("pdf",))
    if version is None:
        return code
    n = args.page
    if not 1 <= n <= version.page_count:
        print(f"page {n} is outside {version.label} (pages 1-{version.page_count})")
        return EXIT_ACTION
    if args.index is not None and args.index < 1:
        print("--index counts from 1")
        return EXIT_ACTION
    lookup = _section_lookup(version)
    tables = None if args.force else tables_mod.stored_for_page(version.path, n)
    if tables is None:
        original = version.original or version.path / "original.pdf"
        try:
            with tables_mod.Reader(original) as reader:
                tables, found, done = reader.read_page(n, section_of=lookup)
        except ImportError as exc:
            print(f"cannot read tables: {exc}; {NO_PACKAGE}")
            return EXIT_ACTION
        except tables_mod.TableError as exc:
            print(f"cannot read tables of {version.label}: {exc}")
            return EXIT_ERROR
        try:
            # Only the merge into tables.json is locked, not the PDF reading:
            # two Sessions reading different tables of one document do not
            # queue behind each other.
            with _lock(args, version.path, f"table {version.document} page {n}"):
                tables_mod.store(version.path, done, found)
        except lock_mod.Busy as exc:
            print(exc)
            return EXIT_BUSY
    if not tables:
        doc = version.document
        print(
            f"no table on page {n} of {version.label}; read the page with: "
            f"bmcspec page {doc} {n}, or look at it with: "
            f"bmcspec render {doc} --page {n}"
        )
        return EXIT_ACTION
    if args.index is not None:
        if args.index > len(tables):
            print(
                f"page {n} has {len(tables)} table(s); "
                f"--index {args.index} is out of range"
            )
            return EXIT_ACTION
        tables = [tables[args.index - 1]]
    for i, table in enumerate(tables):
        if i:
            print()
        print(
            version.cite(
                table.first,
                lines=f"table {table.index}",
                last=table.last,
                # no entry in force where it starts: not the headings below
                section=table.section or "-",
            )
        )
        print(tables_mod.describe(table))
        only = None
        if len(table.rows) > ROW_CAP and not args.all_rows:
            only = [i for i in table.rows_on(n) if i]  # the header is not a row
            shown = f"rows {only[0]}-{only[-1]}" if only else "no rows"
            print(
                f"note: {shown} of {len(table.rows) - 1}, those starting on page {n}; "
                f"the table runs over pages {table.first}-{table.last}; "
                f"--all-rows prints them all"
            )
        for ln in tables_mod.format_table(table, only):
            print(ln)
    return EXIT_OK


COMMANDS = {
    "library": cmd_library,
    "catalog": cmd_catalog,
    "fetch": cmd_fetch,
    "add": cmd_add,
    "scan": cmd_scan,
    "status": cmd_status,
    "check": cmd_check,
    "refresh": cmd_refresh,
    "prune": cmd_prune,
    "extract": cmd_extract,
    "find": cmd_find,
    "section": cmd_section,
    "page": cmd_page,
    "render": cmd_render,
    "table": cmd_table,
    "schema": cmd_schema,
    "registry": cmd_registry,
    "repos": cmd_repos,
    "clone": cmd_clone,
    "grep": cmd_grep,
    "code": cmd_code,
    **notes_mod.COMMANDS,
    **invocation_mod.COMMANDS,
    **guide_mod.COMMANDS,
}


PLDM_REPO = "pldm"


def _pldm_tree(args: argparse.Namespace) -> tuple[code_mod.Tree, str]:
    """(tree, origin URL) of the openbmc/pldm Code Tree `grep pldm` would
    read, for `invocation --subcommand`; CodeError when none is held."""
    catalog, library, config, code = _code_setup(args)
    if code != EXIT_OK:
        raise code_mod.CodeError("the Library is not readable")
    repo = catalog.get_repo(PLDM_REPO)
    if repo is None:
        # a catalog without pldm: a held tree still names its origin;
        # nothing is printed here, the caller prints one subcommand: line
        held = library.trees(PLDM_REPO)
        if not held:
            raise code_mod.CodeError(f"{PLDM_REPO} is not in the Library")
        repo = Repo(PLDM_REPO, held[0].url, (), ())
    selector = argparse.Namespace(ref=None, release=None)
    tree, _notes = _select_tree(selector, catalog, library, config, repo)
    return tree, repo.url


COMMANDS["invocation"] = lambda args: invocation_mod.cmd_invocation(args, _pldm_tree)


def _notes_when_reading(args: argparse.Namespace) -> None:
    """After the output of a command that quotes a document: the document's
    notes, when its catalog entry says the reader must see them."""
    doc = getattr(args, "fresh_doc", None)
    if args.command not in ("find", "section", "page", "table") or doc is None:
        return
    if doc.notes_when_reading:
        print(f"note: {doc.id}: {doc.notes}")


def _check_when_due(args: argparse.Namespace) -> None:
    """After a reading command's output: the Freshness Check of the document
    it answered from, when the last one is older than ``freshness_days``,
    printed as a ``note:`` (nothing when current). Recorded like ``check``,
    so it runs once per document per period; never a download, never the
    catalog, never the exit code; off with ``[library] offline``."""
    doc = getattr(args, "fresh_doc", None)
    if doc is None or not doc.listing:
        return
    library = Library(resolve_library())
    try:
        if fresh_mod.offline(library.root):
            return
        max_age = fresh_mod.max_age_days(library.root)
    except fresh_mod.FreshnessError as exc:
        print(f"note: {exc}")
        return
    state = fresh_mod.Freshness(library.root)
    if not state.stale(doc.id, max_age):
        return
    try:
        check = fresh_mod.check_document(doc, listing_mod.Listings(CLIENT_FACTORY()))
    except Exception as exc:  # noqa: BLE001 - the note must not fail the answer
        print(f"note: unreachable {doc.id}: {exc}")
        return
    try:
        state.record(check)
        state.save()
    except Exception as exc:  # noqa: BLE001 - a lost stamp is a note of its own
        print(f"note: could not record the check of {doc.id}: {exc}")
    if check.status == "newer":
        print(f"note: {_newer_line(doc, check)}")
    elif check.status == "unreachable":
        print(f"note: unreachable {doc.id}: {check.problem}")


def _utf8_stdout() -> None:
    """Print UTF-8 whatever the console code page; titles carry ® and ™."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    argv = invocation_mod.reorder_argv(sys.argv[1:] if argv is None else list(argv))
    args = build_parser().parse_args(argv)
    if args.wait < 0:
        print("--wait takes a number of seconds, 0 or more")
        return EXIT_ACTION
    try:
        code = notes_mod.run(COMMANDS[args.command], args)
        if code == EXIT_OK:
            _notes_when_reading(args)
            _check_when_due(args)
        return code
    except CatalogError as exc:
        print(f"catalog error: {exc}")
        return EXIT_ERROR
    except LibraryError as exc:
        print(f"library: {exc}")
        return EXIT_ACTION
    except lock_mod.Busy as exc:
        print(exc)
        return EXIT_BUSY
    except OSError as exc:
        print(f"error: {exc}")
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
