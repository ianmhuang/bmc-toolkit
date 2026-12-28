# Helper commands in full, and the files they write

## Reading commands

| Command | What it does |
|---|---|
| `section DOC QUERY [--version V]` | Outline entries matching a section number prefix (`20.1` also matches `20.1.2`) or every word of QUERY; one per line: `LEVEL \| title \| pages FIRST-LAST` (LEVEL 0 is a top-level heading), where LAST is where the next entry of the same or a higher level begins, or the page before it when that heading opens the page (`~` in front of an approximate page). `no matching section` when nothing matches. Like every reading command it first brings the version to Ready (Latest, or `--version V`): `fetched DOC V via ...` and `extracted DOC V: ...` lines come before the answer when the Library lacked it; a download that fails with an older version held prints `note: could not fetch DOC V: ...; answering from held W` and answers from W; with nothing held, exit 2 with the browser URL and the save path; a gated version, exit 2 with the Drop-in instruction; an unknown `--version`, exit 2 listing the known ones (exact match); another Session downloading or extracting the same version, exit 3 (`busy:`). After the answer, a DMTF white paper adds `note: DOC: <its notes>` (its definitions are in the specifications, and for some papers which value differs there; `find`, `page` and `table` print it too), and a due Freshness Check may add `note: newer DOC: ...`, `note: obsoleted RFCnnnn: ...` or `note: unreachable DOC: ...` |
| `find DOC PATTERN [--version V] [--regex] [--case] [--context N] [--max N] [--only]` | search the Extract (the version is brought to Ready first, as `section` says); one line per hit: `DOC p.N [line L] \| section \| [figure] text`. Case-insensitive literal unless `--regex` / `--case`; `--context N` adds the surrounding lines (`line L:` or `row I:`) and a `--` separator; at most 50 hits unless `--max N` (`--max 0` prints all), then a `... more hits` line. Documents the catalog lists in `searched_with` (IPMI-UPDATE for IPMI; DSP0251 for DSP0248 from 1.4.0, an earlier version gets a `note:` instead) are searched too, their hits first; they are brought to Ready the same way, with every line about that as a `note:` (`note: fetched IPMI-UPDATE ...`, or why it could not be), and one that cannot be read is left out; `--only` skips them. `no hits` when nothing matches |
| `page DOC N [--to M]` or `page DOC --section QUERY [--version V] [--max-pages K]` | print pages of the Extract (the version is brought to Ready first, as `section` says), each starting with a `cite:` line, every line behind its printed line number when there is one, `[figure]` appended to lines inside a figure. Refuses more than 10 pages per call unless `--max-pages` |
| `page DOC --lines A-B` or `page DOC --section QUERY` on a Markdown or text document (catalog type `md` or `txt`) | a `cite:` line, then the lines behind the file's own line numbers, at most 200 per call (an RFC's page footer, form feed and header are left out; the other lines keep their numbers). Neither is read by pages: `section` prints `lines A-B` where a PDF prints pages, `find` prints `DOC l.N` (the file's line N), and `page DOC N`, `render` and `table` refuse it with this command |
| `table DOC --page N [--version V] [--index K] [--force] [--all-rows]` | print every Logical Table touching page N, whole (the version is brought to Ready first, as `section` says): a `cite:` line (`PDF pages A-B`, `lines table K`), a `table:` line (caption or `-`, `ruled` or `cells (no ruling lines)`, page range, columns, rows including the header), then the rows as a grid, columns separated by ` \| `, one physical line per cell line, a rule after the header and after every row with a multi-line cell. A table longer than 300 rows prints a `note:` line and only the rows that start on page N; `--all-rows` prints them all. `--index K` keeps only the K-th table on the page. Read from `tables.json` when the page was read before, unless `--force`. Exit 2 with `no table on page N` when the page has neither kind |
| `render DOC --page N [--version V] [--scale S] [--force]` | write `renders/page-N.png` (S times 72 dpi, default 2) under the version directory (the version is brought to Ready first, as `section` says); prints `rendered <path>` and a `cite:` line with `lines rendered page`. Reuses an existing file unless `--force` |
| `schema DOC [RESOURCE] [--property P \| --definition D] [--version V]` | read a schema bundle (downloaded and unpacked first when the Library lacks it, as `section` says). No RESOURCE: every resource, one per line, `Name\tvX.Y.Z` (`-` for an index-only name such as a collection). RESOURCE: a `cite:` line, a `schema:` line (name, version, property count, the file's definitions), then one property per line: `name \| type \| readonly or writable \| added vX.Y.Z or - \| description`; types read `string`, `enum Def`, `object Def`, `array of T`, `odata name`, or the raw `$ref` when its file is not in `schemas/`. `--property P`: its description, longDescription, deprecation and other notes, and when it is an enum, a second `cite:` for the file that defines it (for instance `Resource.json`) followed by `values:` with every value, its description and when it was added. `--definition D`: the same for a named definition (an enum, or an action with its `parameters:`, then `parameter <Name>:`, a `cite:` and `values:` for each enum parameter), looked up in the newest versioned file, then the unversioned `RESOURCE.json`, then the files it `$ref`s (so `ComputerSystem --definition ResetType` reads `Resource.json`; two such files are listed, exit 2). Names are case-insensitive; an unknown resource lists the names containing the query (exit 2). A schema whose object is defined at the file's root (the profile schema) is read from the root, pointer `#` |
| `registry DOC [REGISTRY] [MESSAGE] [--version V]` | read a registries bundle (downloaded and unpacked first when the Library lacks it, as `section` says). No REGISTRY: every registry, one per line, `Prefix\tversion\tN messages`. REGISTRY: a `cite:` line (`#/Messages`), a `registry:` line (prefix, version, count, the MessageId form `Base.1.23.*`), then one message per line: `Key \| severity \| text`. MESSAGE (a key such as `PropertyMissing`, or a full MessageId): a `cite:` line with `#/Messages/<Key>`, a `message:` line (MessageId, severity, argument count), `text:` (the message verbatim, `%1` and so on for the arguments), `description:`, `longDescription:`, `resolution:`, `args:` (`%n \| type \| what it is`), `added vX.Y.Z` and `deprecated (since vX.Y.Z): ...` when the registry says so. Names are case-insensitive; an unknown registry or key lists the names containing the query (exit 2); a schema bundle is refused with the `schema` command to use |

## Catalog and Library commands

| Command | What it does |
|---|---|
| `library` | print the Library path |
| `catalog [DOC] [--family F]` | list documents (one per line, tab-separated: family, id, access, fetch, latest, title, known versions joined by `;`; `--family` takes a family id in any case, and an unknown one exits 2 listing the ids; not with DOC) or show one document with every version, newest first (version, date, type, published/wip, URL or `-`, access), its `notes:` and `limits:` (Known Limits of the document itself), and a version's own `notes:` line under that version; a manual document without versions prints the `add` command to use |
| `fetch DOC [--version V] [--wip] [--force] [--no-extract]` | download one version into the Library and leave it Ready: latest by default; prints a `skipped` line and stays off the network if already present, then the `extracted` line (or `skipped ...: already extracted`); `--no-extract` stops after the download. A failed extraction after a good download prints `failed DOC V: ...` and exit stays 0 (the download landed). A gated, member or confidential version is not downloaded: exit 2 with the Drop-in instruction and `newest open version: X; fetch it with --version X` (or `no open version is listed`), unless the user already registered it with `add` or `scan`, which gives the usual `skipped` line and exit 0. An open version of a `manual` document (`USB-2.0`) is not downloaded either: exit 2 with the page to open, the file to take from it and the `add` command. Not needed before a reading command; for prefetching a document the user names |
| `fetch --all [--wip] [--force]` | latest open version of every downloadable document (a `note:` per document whose latest is gated); ends with a `summary:` line |
| `add FILE --document DOC --version V [--force]` | register a file the user obtained themselves (Drop-in); refuses to replace a version already present unless `--force`; the file must really be a PDF, ZIP, Markdown (`.md`) or text (`.txt`) file |
| `scan` | register files placed by hand under `specs/<family>/<document>/<version>/original.pdf` (or `original.zip`, `original.md`, `original.txt`) |
| `status` | what the Library holds; columns: family, id, version, origin, size, `extracted` / `stale` (extracted by an older extractor: run `extract` again) / `-`, outline source; then one `lock:` line per lock another Session holds (path, pid, host, command, since when, `live` or `stale`); a final `note:` when held documents are due for a Freshness Check |
| `extract DOC [--version V] [--force]` | write the Extract, Outline, Line Map and figure regions for a PDF version already in the Library (latest held version by default), or unpack a bundle: a schema bundle's JSON Schema into `schemas/` (DSP8010, and DSP8013's profile schema), a registries bundle's newest registry files into `registries/` (DSP8011); skips if current. A ZIP with neither is skipped with a message |
| `extract --all [--force]` | every PDF and bundle in the Library; ends with a `summary:` line |
| `check [DOC]` | ask the publisher whether the catalog is behind: `current DOC V`, `newer DOC: catalog latest V, <publisher> lists W (date) URL` (OCP: `(URL to confirm by hand)`), `obsoleted RFCnnnn: the RFC Editor lists it as obsoleted by RFCxxxx (URL)` for an RFC obsoleted by one the catalog does not record in `obsoleted_by`, or `unreachable DOC: reason`; without DOC every document with a listing, an `unchecked:` line for the hand-maintained ones, an `unchecked (manual):` line naming each manual document with its access tier, a `release:` line comparing `config.toml`'s release with the newest `openbmc/openbmc` tag (`-> newer` or `-> L is the newest`), and a `summary:`. Nothing is downloaded. Exit 2 for an unknown document or one without a listing |
| `prune [--yes]` | `would remove <path> (...)` for every superseded Code Tree, every `.tmp-*` / `.part` leftover nobody is working on and every stale `.lock` (untouched for 5 minutes), then a `prune:` summary; only with `--yes` are they removed (`removed <path>`). A live lock and a fresh temp file are never listed; a stale lock that another Session takes over while `prune` runs is kept (`kept <path> (...)`, counted as `, N kept` in the summary); one its holder released meanwhile is `gone <path> (released meanwhile)`, counted as `, N gone`. Run `--yes` only when the user asked to free space |

## Vocabulary

- **Source Catalog**: the list of known documents, their versions and
  download URLs, shipped with the plugin.
- **Extract**: `extract.txt` next to the original, every page introduced by
  `=== page N ===` (physical page, 1-based), layout preserved so tables read
  column by column. DMTF printed line numbers are removed from the text and
  kept in `linemap.json` (the Line Map), so a citation can say "lines
  680-700".
- **Outline**: `outline.json`, the section titles with their physical pages,
  from the PDF bookmarks or parsed from the contents pages (also when the
  bookmarks are only Word anchors such as `Ref_DSP0236`, or two or more of
  them all point at one page of a longer document). Bookmarks that are
  table or figure captions (`Table 69 – ...`) are not taken, nor are
  top-level ones without a clause number between two numbered clauses
  (DSP0134's abbreviations). An entry whose page
  could not be confirmed is *approximate* and is printed with `~`; when
  its heading is found on the page before or after instead, the reading
  commands count it from there.
- **Figure region**: `figures.json` records, per page, where raster images
  and vector drawings sit and which Extract lines lie inside them. Text
  inside a figure is often fragmentary; `find` and `page` mark such lines
  `[figure]`. Box-only diagrams (rectangles and text, nothing diagonal or
  curved) are not detected and read like tables.
- **Schema bundle**: a ZIP document (DSP8010) holding the Redfish JSON
  Schema. `extract` keeps, under `schemas/` next to the original, every
  unversioned `<Name>.json` (the index and the common definitions such as
  `Resource.json`) and the newest `<Name>.vX_Y_Z.json` per resource;
  nothing else leaves the archive. The profile bundle (DSP8013) ships only
  the profile schema, `RedfishInteroperabilityProfile.vX_Y_Z.json`, and is
  unpacked the same way. `schema` reads them; the text commands (`find`,
  `page`, `table`, ...) refuse bundles and say so.
- **Registries bundle**: a ZIP document (DSP8011) holding the Redfish
  message registries. `extract` keeps, under `registries/`, the newest
  `<Prefix>.<M>.<m>.<p>.json` per registry (Base, ResourceEvent, Update,
  ...); the privilege registries, the HTML and the PDF stay in the
  archive. `registry` reads them and prints a message's text verbatim,
  since that text is what a client matches.
- **Freshness Check**: `check` asks the publisher (DMTF, nvmexpress.org,
  the OCP project pages) what versions it lists and reports one the
  catalog lacks (`newer DOC: ...`); for an RFC it asks the RFC Editor
  which RFCs obsolete it and reports one the catalog does not record
  (`obsoleted RFCnnnn: ...`). It never downloads or switches versions;
  the catalog stays the authority for Latest until a maintainer updates
  it. The outcome and the time go to `freshness.json` at the Library
  root. A reading command runs the check itself, after its output, when
  the document has not been checked within `freshness_days` (`[library]`
  in `config.toml`, default 30), and prints the outcome as `note: newer
  DOC: ...` (nothing when current, `note: unreachable DOC: ...` when the
  publisher could not be read); the outcome is recorded, so the next
  question within that age does not check again. `fetch` and `status`
  print a `note:` reminder to run `check` instead, once per document.
  `[library] offline = true` in `config.toml` turns the reading
  commands' downloads and checks off (a held version is still
  extracted); `fetch`, `check` and `clone` ignore it.
- **Logical Table**, the drawing rules: rules drawn as path curves are read
  too where no other table lies (the rows DMTF's Redfish guides draw that
  way after a page break), as `ruled`.
