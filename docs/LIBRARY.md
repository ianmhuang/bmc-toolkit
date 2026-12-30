# Library layout

What `bmcspec.py` writes under the Library (`~/.bmc-specs/` unless
`BMC_SPEC_LIBRARY` says otherwise), so you can open the files yourself.
The commands that produce them are in [COMMANDS.md](COMMANDS.md). Every
project on the machine shares the Library.

Each document version sits at
`specs/<family>/<document>/<version>/original.<pdf|zip>` next to a
`meta.json` that records where it came from and its SHA-256. `<version>`
is the version string made safe for a path (`2.0 rev 1.1` is
`2.0_rev_1.1`); `meta.json` keeps it as the catalog spells it. After
`extract` the same directory holds `extract.txt` (one `=== page N ===`
marker per physical page, layout preserved), `outline.json` (section
titles with pages, from PDF bookmarks or from the contents pages; Word
cross-reference anchors among the bookmarks, `Ref_DSP0236`, `OLE_LINK1`,
are dropped, so are bookmarks that are table or figure captions
(`Table 69 – GetPDR command format`), so are top-level bookmarks without
a clause number that lie between two numbered top-level ones (DSP0134's
abbreviations, `EXAMPLE 3:`), and two or more bookmarks that all
point at one page of a longer document count as none),
`linemap.json` (DMTF printed line numbers: per physical page, the first
and last number and a map from each line's 0-based index within the page
block to its printed number) and `extract.json` (extractor version,
timing, what was found). Outline entries parsed from a contents page whose
page offset could not be confirmed carry `"approximate": true`.
`figures.json` lists, per page that has one, the figure regions (raster
images and vector drawings with the paths that overlap them, in PDF points)
and the indices of the text lines lying inside them; `renders/page-N.png`
holds pages rendered on request. `tables.json` holds the Logical Tables
read so far (a format version, `pages_done`, and per table the page range,
caption, section, how it is drawn, column edges, parts, rows and the page
each row starts on). For a ZIP bundle, `extract` writes `schemas/`
instead (DSP8010, and the profile schema of DSP8013): the JSON Schema
files, flat, and `extract.json` with `"kind": "schemas"` and the file and
resource counts; for the registries bundle DSP8011 it writes
`registries/`, the newest file of each message registry, and
`extract.json` with `"kind": "registries"`. A Markdown document (catalog
type `md`) is held as `original.md`; for it `extract` writes only
`outline.json` (each heading's level, title and line in `original.md`)
and `extract.json` with `"kind": "markdown"`, since the original itself is
what the reading commands read. A text document (catalog type `txt`, an
IETF RFC) is held as `original.txt` and extracted the same way, with
`"kind": "text"`.
Code Trees live beside `specs/`, under `code/<repo>/<commit>/`, each with
a `.bmc-tree.json`.

`notes.jsonl` at the Library root exists only with `[library] notes =
true` in `config.toml`: one JSON object per line for each answer the Stop
hook remembered (`id`, `question`, `context`, `answer`, `partial`,
`cites`, `documents` as `[document, version]` pairs, `time` in UTC).
`find`, `section`, `recall`, `notes` and `status` read it; nothing else does, and
deleting the file only forgets the answers. A line that is not a complete
JSON object is skipped.

`freshness.json` at the Library root records, under `documents`, each
document's last Freshness Check (outcome and time) and when `fetch` or
`status` last reminded you to run `check` (`reminded_at`), and under
`release` the last comparison of the `config.toml` release with
openbmc's tags; see
[COMMANDS.md](COMMANDS.md#freshness-check).

While a command writes several files it holds `.lock` in the version
directory (`code/<repo>/.lock` for a clone): a small JSON file with the
holder's `pid`, `host`, `command` and `started` time, touched every 30
seconds while the holder is alive; one untouched for 5 minutes is stale
and the next command takes it over (`.lock.takeover` exists beside it for
the moment of the take-over). `notes record` holds the same kind of `.lock`
at the Library root while it writes `notes.jsonl`. Single files are written as
`<name>.<pid>-<token>.part` beside their target and renamed into place
(except the files unpacked from a bundle, written under the lock, and a
new Note, appended to `notes.jsonl` in one write), and
a clone is built in `code/<repo>/.tmp-<pid>-<token>/` before it is renamed
to its commit. A `.part`, `.tmp-*` or lingering `.lock.takeover` entry you
find is a leftover of a failed run; `prune` lists and removes them along
with stale locks.
