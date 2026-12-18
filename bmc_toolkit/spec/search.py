"""Read what ``extract`` wrote for a held version: search it, look sections
up, hand out pages, and print Citation lines.

Standard library only. Everything here works on the files next to the
original (``extract.txt``, ``outline.json``, ``linemap.json``,
``figures.json``, ``meta.json``); nothing opens the PDF.

The ``cite:`` line is the one thing an answer may copy a Citation from. Its
fields are fixed and separated by `` | ``::

    cite: <family> | <document> <version> | <section> | PDF page <n>
          | lines <a>-<b> | <origin> | <library path>

``section`` lists every entry the page spans, joined by ``; ``: the one
owning the page's first line, then each whose heading is on the page (``-``
when the Outline is empty, ``~`` in front of an entry whose page is
approximate); a Logical Table's line names the one entry the table starts
in, ``-`` when it starts before the first heading. ``lines`` reads
``lines <a>-<b>``, the first and last printed line numbers on the page,
``lines -`` without a Line Map, ``lines rendered page``
for an image, ``lines table K`` for a Logical Table (whose page field reads
``PDF pages <a>-<b>`` when it spans pages); ``origin`` is the recorded
download URL or ``user-provided`` for a Drop-in.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from bmc_toolkit.spec.extract import (
    EXTRACT_NAME,
    FIGURES_NAME,
    LINEMAP_NAME,
    OUTLINE_NAME,
    PAGE_MARKER,
    is_contents_line,
)

USER_PROVIDED = "user-provided"
_MARKER = re.compile(r"^=== page (\d+) ===$")
_SECTION_NUMBER = re.compile(r"^(?P<num>(?:\d+|[A-Z])(?:\.\d+)*)\.?\s+\S")
_NUMBER_QUERY = re.compile(r"^(?:\d+|[A-Z])(?:\.\d+)*\.?$")
_UNNUMBERED = re.compile(r"^\d+ ")  # a printed line number in front of a line


class SearchError(Exception):
    """A file the search needs is missing or unreadable."""


@dataclass(frozen=True)
class Section:
    title: str
    page: int
    approximate: bool = False

    @property
    def number(self) -> str:
        m = _SECTION_NUMBER.match(self.title)
        return m.group("num") if m else ""

    @property
    def label(self) -> str:
        return ("~" if self.approximate else "") + self.title


@dataclass(frozen=True)
class Hit:
    page: int
    index: int  # 0-based line within the page block
    text: str
    number: int | None  # printed line number, when the Line Map has one
    section: Section | None
    figure: bool


@dataclass
class Version:
    """One held, extracted version, loaded from its directory."""

    family: str
    document: str
    version: str
    path: Path
    origin: str
    pages: list[list[str]]  # pages[0] is physical page 1
    outline: list[dict]
    linemap: dict = field(default_factory=dict)  # "N" -> {"first","last","lines"}
    figures: dict = field(default_factory=dict)  # "N" -> {"regions","lines"}
    original: Path | None = None  # the PDF the Extract came from
    _placed: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def label(self) -> str:
        return f"{self.document} {self.version}"

    def lines(self, page: int) -> list[str]:
        return self.pages[page - 1]

    def line_number(self, page: int, index: int) -> int | None:
        entry = self.linemap.get(str(page))
        if not entry:
            return None
        return entry.get("lines", {}).get(str(index))

    def line_range(self, page: int) -> tuple[int, int] | None:
        entry = self.linemap.get(str(page))
        if not entry:
            return None
        return entry["first"], entry["last"]

    def in_figure(self, page: int, index: int) -> bool:
        entry = self.figures.get(str(page))
        return bool(entry) and index in entry.get("lines", ())

    # ---------------------------------------------------------- sections

    def sections(self) -> list[Section]:
        return [
            Section(e["title"], e["page"], bool(e.get("approximate")))
            for e in self.outline
        ]

    def owning_section(self, page: int, index: int) -> Section | None:
        """The Outline entry a line belongs to.

        The last entry that starts on an earlier page, unless an entry
        starting on the same page has its heading at or above the line.
        An entry starts on the page its heading is found on
        (:meth:`placed_page`).
        """
        entries = self.sections()
        if not entries:
            return None
        before = None
        same: list[tuple[int, Section]] = []
        for e in entries:
            placed = self.placed_page(e)
            if placed < page:
                before = e
            elif placed == page:
                same.append((self._heading_index(e, page), e))
        owner = before
        for heading, e in same:
            if heading <= index:
                owner = e
        return owner

    def placed_page(self, entry: Section) -> int:
        """The page an entry starts on: its Outline page, except for an
        approximate entry whose heading is not there but is on the page
        after or before it (a contents page whose offset is one off). A
        contents line naming the entry is not its heading.
        """
        if not entry.approximate or not 1 <= entry.page <= self.page_count:
            return entry.page
        key = (entry.title, entry.page)
        placed = self._placed.get(key)
        if placed is None:
            placed = entry.page
            if self._heading_index(entry, entry.page) < 0:
                for near in (entry.page + 1, entry.page - 1):
                    if not 1 <= near <= self.page_count:
                        continue
                    index = self._heading_index(entry, near)
                    if index >= 0 and not is_contents_line(self.lines(near)[index]):
                        placed = near
                        break
            self._placed[key] = placed
        return placed

    def _heading_index(self, entry: Section, page: int) -> int:
        """Line index of the entry's heading on the page.

        A line that is the title or starts with it, else one that contains
        it, else one starting with the section number; -1 (the top of the
        page) when none is on the page. Body text that quotes a short title
        ("see Overview below") therefore does not steal the heading.
        """
        return _heading_at(entry, [_norm(ln) for ln in self.lines(page)])

    def section_below(self, page: int, lines: list[str], above: int) -> Section | None:
        """The Outline entry in force below the first ``above`` of
        ``lines``, the page's text as another reader of the PDF saw it (the
        table reader's: printed line numbers still in front, the lines
        above a table first).

        The entry owning the top of the page, unless an entry starting on
        the page has its heading among those first lines; the last such
        entry wins. The heading is looked for among all the lines, so a
        line above that only starts with a section's number or quotes its
        title does not pass for a heading that stands further down.
        """
        owner = self.owning_section(page, 0)
        normed = [_norm(ln) for ln in lines]
        bare = None
        if self.linemap.get(str(page)):  # printed line numbers on this page
            bare = [_UNNUMBERED.sub("", ln) for ln in normed]
        for e in self.sections():
            if self.placed_page(e) != page:
                continue
            # a heading the Extract does not hold counts as the page top,
            # the way owning_section reads it
            if self._heading_index(e, page) < 0:
                owner = e
            elif 0 <= _heading_at(e, normed, bare) < above:
                owner = e
        return owner

    def match_sections(self, query: str) -> list[tuple[int, Section, int]]:
        """(level, entry, end page) for the entries matching the query. The
        entry's page is where it is placed (``placed_page``); the end page
        is where the next entry of the same or a higher level is placed
        (the page before it when that heading is the page's first line, so
        the page holds nothing of this entry), or the last page.

        A query that looks like a section number (``20.1``, ``A.2``) matches
        entries whose number is it or starts with it on a dot boundary;
        anything else matches entries whose title contains every word of the
        query, case-insensitively.
        """
        out = []
        entries = self.outline
        for i, e in enumerate(entries):
            sec = Section(e["title"], e["page"], bool(e.get("approximate")))
            if not query_matches(query, sec.title):
                continue
            sec = Section(sec.title, self.placed_page(sec), sec.approximate)
            end = self.page_count
            for later in entries[i + 1 :]:
                if later["level"] <= e["level"]:
                    following = Section(
                        later["title"], later["page"], bool(later.get("approximate"))
                    )
                    end = self.placed_page(following)
                    if end > sec.page and self._heading_index(following, end) == 0:
                        end -= 1
                    break
            out.append((e["level"], sec, end))
        return out

    # ------------------------------------------------------------ search

    def find(
        self, pattern: str, *, regex: bool = False, case: bool = False
    ) -> Iterator[Hit]:
        flags = 0 if case else re.IGNORECASE
        rx = re.compile(pattern if regex else re.escape(pattern), flags)
        for page_no, lines in enumerate(self.pages, start=1):
            for index, text in enumerate(lines):
                if rx.search(text):
                    yield Hit(
                        page=page_no,
                        index=index,
                        text=text,
                        number=self.line_number(page_no, index),
                        section=self.owning_section(page_no, index),
                        figure=self.in_figure(page_no, index),
                    )

    # ---------------------------------------------------------- citation

    def spanned_sections(self, page: int, last: int | None = None) -> list[Section]:
        """The entries pages ``page``-``last`` span: the one owning the first
        line of ``page``, then every entry whose heading is on one of the
        pages, in Outline order, none twice.

        An entry the Outline places on a page without its heading being
        found there (a contents-page entry, a bookmark worded otherwise) is
        listed only when it owns the top of ``page``; an approximate entry
        counts on the page its heading is found on (:meth:`placed_page`).
        """
        last = min(last or page, self.page_count)
        owner = self.owning_section(page, 0)
        out = [owner] if owner else []
        for e in self.sections():
            placed = self.placed_page(e)
            if not page <= placed <= last or e in out:
                continue
            if self._heading_index(e, placed) >= 0:
                out.append(e)
        return out

    def cite(
        self,
        page: int,
        lines: str | None = None,
        *,
        last: int | None = None,
        section: "Section | str | None" = None,
    ) -> str:
        """The Citation line for a page, or for pages ``page``-``last``.

        The section field lists the entries the pages span (see
        :meth:`spanned_sections`), joined by ``; ``; ``section`` (an entry
        or its label) prints that one only.
        """
        if isinstance(section, str):
            label = section
        elif section is not None:
            label = section.label
        else:
            spanned = self.spanned_sections(page, last)
            label = "; ".join(s.label for s in spanned) or "-"
        if lines is None:
            rng = self.line_range(page)
            lines = f"{rng[0]}-{rng[1]}" if rng else "-"
        return " | ".join(
            [
                f"cite: {self.family}",
                self.label,
                label,
                f"PDF page {page}"
                if not last or last == page
                else f"PDF pages {page}-{last}",
                f"lines {lines}",
                self.origin,
                str(self.path),
            ]
        )


def _heading_at(
    entry: "Section", normed: list[str], also: list[str] | None = None
) -> int:
    """Index of the entry's heading among normalised lines, -1 when none
    is it: a line that is the title or starts with it, else one that
    contains it, else one starting with the section number. ``also[i]`` is
    a second reading of line ``i`` (its printed line number removed); a
    line matches when either reading does."""
    wanted = _norm(entry.title)
    if not wanted:
        return -1
    readings = [normed] if also is None else [normed, also]

    def first(test) -> int:
        for i in range(len(normed)):
            if any(test(reading[i]) for reading in readings):
                return i
        return -1

    # the heading itself
    at = first(lambda ln: ln == wanted or ln.startswith(wanted + " "))
    if at < 0:  # a heading with a trailing note
        at = first(lambda ln: wanted in ln)
    number = entry.number
    if at < 0 and number:  # the bookmark's wording differs: settle for the number
        at = first(lambda ln: ln.startswith(number.lower() + " "))
    return at


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def query_words(query: str) -> list[str]:
    """The words of a ``section`` query as matching compares them: the query
    stripped, a trailing ``.`` dropped, lower-cased, split on whitespace."""
    return _norm(query.strip().rstrip(".")).split()


def query_matches(query: str, title: str, text: str | None = None) -> bool:
    """Whether an Outline entry answers a ``section`` query. A query that
    looks like a section number (``20.1``, ``A.2``) matches a title whose
    number is it or starts with it on a dot boundary; anything else matches
    when ``text`` (the title by default) contains every word of the query,
    case-insensitively."""
    q = query.strip().rstrip(".")
    if _NUMBER_QUERY.match(q):
        num = Section(title, 0).number
        return bool(num) and (num == q or num.startswith(q + "."))
    words = query_words(query)
    haystack = _norm(title if text is None else text)
    return bool(words) and all(w in haystack for w in words)


def split_pages(text: str) -> list[list[str]]:
    """The Extract's page blocks, in order; a missing or out-of-order marker
    is a SearchError."""
    pages: list[list[str]] = []
    current: list[str] | None = None
    for raw in text.split("\n"):
        m = _MARKER.match(raw)
        if m:
            if int(m.group(1)) != len(pages) + 1:
                raise SearchError(f"page markers out of order at {raw!r}")
            current = []
            pages.append(current)
        elif current is not None:
            current.append(raw)
    if not pages:
        raise SearchError("no page markers in the Extract")
    if pages[-1] and pages[-1][-1] == "":
        pages[-1].pop()  # the file's final newline
    return pages


def _read_json(path: Path, default):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SearchError(f"{path}: {exc}") from exc


def origin_of(meta: dict) -> str:
    """The Citation's origin field: the download URL, or user-provided."""
    if meta.get("dropin"):
        return USER_PROVIDED
    return meta.get("url") or USER_PROVIDED


def load_version(holding) -> Version:
    """Load a held version's Extract and companions.

    ``holding`` is a ``library.Holding`` whose extraction is current; the
    caller checks that and turns a missing file into an exit-2 message.
    """
    vdir = holding.path
    try:
        text = (vdir / EXTRACT_NAME).read_text(encoding="utf-8")
    except OSError as exc:
        raise SearchError(f"{vdir / EXTRACT_NAME}: {exc}") from exc
    origin = origin_of(holding.meta)
    return Version(
        family=holding.family,
        document=holding.document,
        version=holding.version,
        path=vdir,
        origin=origin,
        pages=split_pages(text),
        original=holding.original,
        outline=_read_json(vdir / OUTLINE_NAME, []),
        linemap=_read_json(vdir / LINEMAP_NAME, {}).get("pages", {}),
        figures=_read_json(vdir / FIGURES_NAME, {}).get("pages", {}),
    )


def page_prefix_width(version: Version, page: int) -> int:
    rng = version.line_range(page)
    return max(4, len(str(rng[1]))) if rng else 0


def format_page(version: Version, page: int) -> list[str]:
    """The page's lines, each behind its printed line number (or blanks)
    and with a ``[figure]`` mark on lines inside a figure region."""
    width = page_prefix_width(version, page)
    out = []
    for index, text in enumerate(version.lines(page)):
        number = version.line_number(page, index)
        prefix = ""
        if width:
            prefix = (str(number) if number is not None else "").rjust(width) + "  "
        mark = "  [figure]" if version.in_figure(page, index) else ""
        line = prefix + text + mark
        out.append(line.rstrip() if not text.strip() else line)
    return out


__all__ = [
    "Hit",
    "PAGE_MARKER",
    "SearchError",
    "Section",
    "Version",
    "format_page",
    "load_version",
    "origin_of",
    "query_matches",
    "query_words",
    "split_pages",
]
