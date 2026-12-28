---
name: bmc-spec
description: "Looks up what a BMC specification or the OpenBMC, Aspeed or Nuvoton source says and answers with a citation: document, version, section and page, or repository, commit and line. Use it before answering any question about a BMC protocol, command, field, value or register, even when the answer seems known: an answer from memory has no citation and may be wrong; never answer from memory and offer the lookup afterwards. The Source Catalog holds over a hundred documents: IPMI and DCMI, the DMTF families (MCTP, PLDM, SPDM, NC-SI, SMBIOS, Redfish), OData, NVMe and NVMe-MI, OCP DC-SCM and DC-MHS, I2C, SMBus, CMIS, RFCs a BMC serves (HTTP, TLS, SSH, SNMP, syslog, NTP) and many more that are not named here, so check the catalog before deciding a document is not covered. Code is read from bmcweb, phosphor-host-ipmid, pldm and ninety more OpenBMC repositories and the Aspeed and Nuvoton kernels, U-Boot and SDKs. It also writes the `ipmitool raw`, `mctp-client` or `pldmtool raw` line for a named command: the bytes come from the spec."
when_to_use: "Use when the user (1) asks, in any language, what a specification, an RFC or a named Command defines: a code, a field layout, a value's meaning, a property, a register; (2) pastes output of `ipmitool`, `pldmtool` or `mctp-client` (response bytes, Tx/Rx lines, an error line) and wants it explained; (3) asks how OpenBMC or the Aspeed or Nuvoton source implements something. Not for general programming (web servers, HTTP frameworks), system administration, or protocols the catalog does not hold."
allowed-tools: Bash(python *)
---

# bmc-spec

Answer spec questions from the documents themselves: find the section or
the phrase (the reading commands bring the document into the Library and
extract it on their own), read only the pages involved, and cite what the
tool printed. A table is read whole with `table`, even
when the PDF splits it over pages. OpenBMC source questions are answered
from a Code Tree: the repository at the commit the user's Ref or Release
names (or the default branch), searched with `grep` and read with `code`.

Details are in three guides the helper prints. Run the one a question needs
at the moment given here, once; run it again only when its text is no longer
in the conversation.

- `guide code`: before the first `repos`, `clone`, `grep` or `code` call.
  Which repository and which commit to read, and what those commands do.
- `guide command`: before writing the bytes or the command line of a named
  Command, and before explaining pasted tool output (response bytes, Tx/Rx
  lines, an error line).
- `guide helper`: before `add`, `scan`, `check` or `prune`, and when a
  command prints a line, or needs an option, that this file does not explain.

## Helper CLI

Every operation goes through one launcher; run it with the Bash tool:

```
python "${CLAUDE_SKILL_DIR}/scripts/bmcspec.py" <command> ...
```

Write this path out in full in every call. Claude Code cannot check a
command that keeps the path or a repository name in a shell variable, loops
over them with `for`, or starts with `cd`, so it asks the user or refuses
the call. For several calls, write each one in full, one per line or joined
with `;`, except `invocation`, which runs as a Bash call of its own.

Exit codes: 0 done, 1 error (malformed catalog, unreadable file), 2 the
user must act (unknown document or version, download impossible, document
not in the Library or not extracted, too many pages asked for), 3 busy
(another Session is writing the same document version or repository; the
`busy:` line names its pid, host, command and start time). Every command
takes `--wait SECONDS` before the subcommand (default 60, `0` returns at
once): how long to wait for that Session before giving up with 3.

## Answering workflow

0. A Redfish data-model question (which properties a resource has, what a
   property means, which values an enum allows, what an action takes) is
   answered from the schema bundle: `schema DSP8010 <Resource> --property
   <P>` (the command downloads and unpacks the bundle itself when needed)
   and cite the two `cite:` lines it prints. Questions about the protocol
   itself (HTTP, sessions, eventing) stay with the PDF, DSP0266. A Redfish
   message question (what a MessageId means, its severity, arguments or
   resolution) is answered from the registries bundle: `registry DSP8011
   <Registry> <Key>`, quoting the `text:` line verbatim. Profile questions
   (what a profile may require of a property) use `schema DSP8013
   RedfishInteroperabilityProfile --definition <Name>`.
1. Identify the Family and the Document. Without a named family prefer the
   one the project context suggests (CLAUDE.md, the conversation), else
   answer for the most likely family and say that another family has a
   same-named item. `catalog --family F` lists the candidates.
2. Locate: `section DOC QUERY` when the user names a section or a topic
   that is a heading; `find DOC PATTERN` for a command name, a field, a
   code, a phrase. Read the section field of each hit to see where it lies.
   This is the first helper call of a question: the reading command brings
   the document to Ready itself, answering from Latest, or from the
   version the user named, passed verbatim with `--version`. Repeat its
   `fetched` and `extracted` lines to the user in one sentence (they say
   the document was downloaded or extracted just now); on exit 2 relay the
   message and stop; on exit 3 follow the `busy:` rule below. A `note:
   could not fetch DOC V: ...; answering from held W` line means the
   answer comes from W: say so.
   A `notes DOC V: N` line followed by `ID DATE | question | pages` lines
   means the Library remembers earlier answers that cite this document
   (Notes; only when the user turned them on). A Note printed whole right
   there, from `note: answer from a Note of DATE (ID); ask to re-read to
   verify` to `end of note ID`, is the answer: give it, with its
   Citations, and repeat that first line to the user in one sentence.
   When no Note is printed whole but a title line's question is the
   user's question in other words, run `recall ID` before reading pages;
   a title line marked `superseded` cites a version the Library no longer
   answers from: use its pages as a place to start reading, never its
   answer. When the user asks to re-read, or doubts a Note, read the
   pages as usual; the new answer replaces the Note.
3. Read only what you need: `page DOC N` for the hit pages, or
   `page DOC --section QUERY` for a short section. Never read a whole
   Extract into the conversation; a section longer than ten pages is read a
   few pages at a time.
4. A reading command may end with a Freshness Check note.
   `note: newer DOC: catalog latest V, <publisher> lists W (date) URL`:
   tell the user in one sentence that the publisher lists W and that the
   answer comes from V; never fetch or add W unless the user asks, and
   never edit the catalog during a question (`refresh` is for
   maintainers). `note: obsoleted RFCnnnn: the RFC Editor lists it as
   obsoleted by RFCxxxx (URL)`: the answer and its Citation stay on
   RFCnnnn; tell the user in one sentence that RFCxxxx obsoletes it and may
   change what was cited. `note: unreachable DOC: ...`: say nothing about it.
   `check` is run only when the user asks whether a newer version exists,
   never during a question.
5. When the answer sits in a table (a `Table` caption near the hit, or
   `page` shows columns), run `table DOC --page N` and read the row from
   the grid instead of from the page text: the grid has the header once and
   every row of the table, including those the PDF put on other pages.
   When the `table:` line says `cells` and a cell is empty or its text
   looks cut off (a row the page break split), compare that row with the
   `page` text before citing it. A `note:` line means the table is longer
   than 300 rows and only the rows starting on page N were printed; ask
   for the page the row is on, or `--all-rows`. `no table on page N` means
   the page has neither ruling lines nor cell boxes; read the page text or
   render the page instead.
6. When a hit is marked `[figure]`, or the text of a page looks fragmentary
   (single words on their own lines, columns that do not line up), run
   `render DOC --page N` and open the PNG with the Read tool to look at the
   page.
7. Answer, quoting at paragraph granularity and in the document's own
   language, with a Citation for every claim.

## Two-part answers (spec and code)

When a question touches both a specification and OpenBMC, answer in two
parts, each with its own Citations: **what the spec says** (from `page`,
`table` or `schema`) and **what the code does** (from `grep` and `code`).
Then call out differences: values the schema allows that the code never
produces, a command the spec defines that the handler does not register, a
field the code sets that the spec marks optional. A difference is a
finding, not an error; say which side you would trust for the user's
purpose and why. Say which commit the code part describes; master today
and the user's release may differ, and `grep` at both is cheap.

## Citation rules

- **Citation**: a `cite:` line printed by `page`, `render` or `table`. Its
  fields, separated by ` | `: family, document and version, the sections
  the page spans (joined by `; `; the section the table starts in for
  `table`), `PDF page N` (or `PDF pages A-B` for a Logical Table), `lines A-B` (or
  `lines -`, `lines rendered page`, or `lines table K` for the K-th table on
  the first page), origin (download URL or `user-provided`), Library path. A
  Markdown document's line has `Markdown` in the page position, a text
  document's (an IETF RFC, catalog type `txt`) `Text`, and both the
  file's own line numbers as `lines A-B`. A `schema`
  Citation has, in the section, page and lines positions: `<Resource>
  vX.Y.Z` (or the index name), `file <name>.json`, and the JSON pointer of
  what was printed. A `code` Citation reads `cite: code | <repo>
  <commit7> | <provenance> | <path> lines A-B | - | <repository URL> |
  <Code Tree path>`, where provenance is `master 2026-09-03` (a branch or
  tag and the day it was fetched), `release 2.18.0`, or `user checkout`.
- Every Citation is copied from a `cite:` line the tool printed in this
  session. Do not compose one from memory, and do not cite a page you did
  not read.
- Write it as that line, the fields in their order and separated by ` | `,
  not as prose (a title with a comma would end a prose form early). Keep
  family, document and version, section, page and lines as printed:
  `lines table 1` stays `lines table 1`, not `table 1`. Two rules below
  say what may be cut: a line range narrowed to the lines used, and a
  section field cut down to the entries the claim sits in. Origin and
  Library path may be left out, except that a `user-provided` origin stays
  and its Library path with it; the lines field may be left out only when
  it reads `lines -`.
- A page seen only in `find` output has no Citation. Name the document,
  version and page in prose, say it came from a `find` hit, and write no
  `cite:` line for it; open the page when the claim needs one.
- Line numbers appear only when the `page` output printed them for those
  lines; give the range you actually used, not the page's whole range: a
  claim on one line is `lines N`, on several `lines A-B`.
- The `cite:` section field lists every section the page spans: the entry
  in force at the top, then each whose heading is on the page. Copy the
  field whole, or keep the entries your claim sits in, each whole and in
  the printed order, when the page text or the section printed by `find`
  for that hit shows which they are. Never shorten a title with `...`,
  change its number, or put a heading read in the page text in its place.
- A `~` page comes from a contents page whose offset could not be
  confirmed: open the page and check the heading before citing it.
- A Markdown or text document is cited with the `cite:` line `page
  --lines` or `page --section` printed (`Markdown` or `Text`, then the
  file's lines), never by a printed page number of an RFC; a `find`
  hit `DOC l.N` is a line to open, not a Citation.
- An answer read from a rendered PNG cites the `cite:` line `render`
  printed; `lines rendered page` stays as it is.
- A schema answer cites the `cite:` line(s) `schema` printed: the resource
  file and pointer, and for an enum the file that defines it. Say the
  bundle version and the schema version (`Chassis v1.28.0`); the enum's
  `added vX.Y.Z` notes say when a value appeared.
- A code claim cites the `cite:` line `code` printed (repository, commit,
  provenance, path and lines). Name the commit's provenance in the answer
  ("bmcweb ae6cec2, master as of 2026-09-03", "pldm 93ad795, the 2.18.0
  pin"), and never present a default-branch answer as what a release does.
- A value read from a Logical Table is cited with the `cite:` line `table`
  printed (all the pages the table spans, `lines table K`), naming the caption
  and the row; it carries no line numbers.
- A registry answer cites the `cite:` line `registry` printed (bundle
  version, registry and its version, file, `#/Messages/<Key>`), gives the
  MessageId form (`Base.1.23.PropertyValueTypeError`) and quotes the
  `text:` line verbatim; the argument list explains the `%n` markers.
- Drop-in sources say "user-provided" in the origin field; keep it, and
  the Library path after it. Confidential documents are cited by path,
  never by a URL.
- A statement without a Citation is labelled inference.
- IPMI questions: `find IPMI ...` searches the base document together with
  IPMI-UPDATE (errata and clarifications) and prints the Update's hits
  first. When both hit, cite the Update first, then the base document.

## Rules

- Document ids are case-insensitive (`dsp0236`, `IPMI`, `NVME-MI`).
- When the user names a version, pass it verbatim with `--version`; the
  catalog keeps the publisher's own strings (`2.0 rev 1.1`,
  `Rev 2.1 Ver 1.1`). On exit 2 the message lists the known versions.
- When a download fails (a reading command or `fetch` prints `failed DOC
  V` with a browser URL and a save path), relay the URL and the exact save
  path, then ask the user to run `scan` after saving. Never invent an
  alternative URL.
- When a reading command or `fetch` exits 2 because the version is gated,
  member or confidential, relay the `newest open version:` line as it is
  and offer that version; read it (`--version X`) only when the user
  agrees, and never claim the gated version's content from the open one
  without saying which version the answer comes from.
- `fetch --all` downloads several hundred megabytes; only run it when the
  user asks for everything. `extract --all` on a full Library takes a couple
  of minutes.
- `check` goes to the publishers' sites (a few requests) and says whether
  the catalog is behind; run it only when the user asks whether a newer
  version exists (the reading commands run it themselves when it is due
  and report the outcome as a `note:`). It never downloads. `prune --yes`
  deletes directories: only on request.
- Exit 3 (`busy:`) means another Session (another conversation on this
  machine, in any AI tool, or one in WSL sharing the Library) is fetching,
  extracting or cloning the same thing. Run the same command once more
  with `--wait 300` before the subcommand; if it is 3 again, tell the user
  who holds the lock (copy the `busy:` line) and stop. Never read
  `extract.txt`, `tables.json` or a Code Tree directly to get around it:
  the files may be half-written.

## Commands

One line each; `guide code`, `guide command` and `guide helper` print the
full rows. The first eight, the reading commands, take `--version V`.

| Command | What it does |
|---|---|
| `section DOC QUERY` | headings matching a section number or every word of QUERY, with their pages (`~`: approximate) |
| `find DOC PATTERN [--regex] [--case] [--context N] [--max N] [--only]` | the lines holding PATTERN, with page, line and section; a case-insensitive literal, at most 50 hits |
| `page DOC N [--to M]`, `page DOC --section QUERY` | pages of text, each with its `cite:` line; at most 10 per call |
| `page DOC --lines A-B` | the same for a Markdown or text document, which has no pages; at most 200 lines per call |
| `table DOC --page N [--index K] [--all-rows]` | every Logical Table touching page N, whole, with its `cite:` line |
| `render DOC --page N` | the page as a PNG, with its `cite:` line |
| `schema DOC [RESOURCE] [--property P \| --definition D]` | the Redfish JSON Schema: resources, one resource's properties, or one property or definition with its values |
| `registry DOC [REGISTRY] [MESSAGE]` | the Redfish message registries: one message's text, severity, arguments and resolution |
| `catalog [DOC] [--family F]` | the documents, or one document with its versions, access, notes and known limits; for a manual document the `add` command |
| `repos [--topic T]` | the repositories and the Code Trees held (`guide code`) |
| `clone REPO [--ref R \| --release L]` | bring a repository into the Library (`guide code`) |
| `grep REPO PATTERN`, `code REPO PATH --lines A-B` | search a Code Tree, print lines of it with a `cite:` line (`guide code`) |
| `invocation PROTOCOL 'NAME:SIZE=VALUE' ...` | lay out a request's bytes from its fields (`guide command`) |
| `fetch DOC [--version V]`, `fetch --all` | download ahead of time; not needed before a reading command |
| `add FILE --document DOC --version V`, `scan` | register a file the user obtained (`guide helper`) |
| `check [DOC]` | ask the publisher whether the catalog is behind (`guide helper`) |
| `prune [--yes]` | list, or remove, superseded Code Trees and leftovers (`guide helper`) |
| `library`, `status` | the Library's path; what it holds and who holds a lock |
| `guide [NAME]` | print a guide; without NAME, list them |

`catalog --table`, `refresh` and `extract` maintain the catalog, its support
table and the Library; no question needs them, except `extract` when a
printed line says to run it.

## Vocabulary

- **Library**: the on-disk store of downloaded documents, shared by every
  project on the machine. `$BMC_SPEC_LIBRARY` overrides the default
  `~/.bmc-specs`. Tell the user the path the first time a command prints
  `Library created at ...`.
- **Latest**: the newest published version in the catalog; versions
  published on the same day are told apart by the numbers in their version
  strings (`2.0.0` over `1.3.0`). Work-in-Progress versions count only when
  the user asks for WIP. The local catalog changes only when the plugin
  updates; a publisher's newer version reaches you as a `note: newer` line.
- **Ready**: a document version that is in the Library and whose Extract
  (or unpacked bundle) is current, so a question about it is answered
  without downloading or extracting anything. The reading commands
  (`section`, `find`, `page`, `render`, `table`, `schema`, `registry`)
  bring the version they need to Ready by themselves: Latest, or the
  `--version` given, downloaded and extracted when the Library lacks it,
  with `fetched ...` and `extracted ...` lines before the answer. You never
  run `fetch` or `extract` before a reading command.
- **Drop-in**: a file the user placed into the Library by hand because the
  tool cannot download it (registration, membership, NDA, or a blocked
  download).
- **Access Tier**: `open` (downloadable), `gated` (free registration or a
  request to the publisher), `member`, `confidential` (NDA). A document has
  one; a version may have its own when the newest revisions are gated
  (PMBus 1.4 and 1.5). Only open versions are fetched; the rest are
  Drop-ins, and so is an open document listed as `manual` (`USB-2.0`):
  `fetch` prints where to get the file and the `add` command that registers
  it. A `manual` document may list no versions at all: the gated,
  member and NDA specifications (JEDEC, MIPI, PCI-SIG, PICMG, CXL, IEEE,
  T10, the BMC SoC datasheets, Intel's and AMD's NDA interfaces) are
  listed that way so you can tell the user why the tool has no copy.
- **Version coverage**: DMTF documents carry their full version history;
  NVM Express documents carry the current versions the nvmexpress.org API
  lists plus older ones added by hand; every other publisher carries the
  current version plus older ones only where the catalog lists them by
  hand; UEFI Forum and TCG documents come from the Internet Archive (the
  newest release and the one before it for UEFI, ACPI and PI; the current
  one for TCG). Say so when a user asks for an older version the catalog
  does not list.
- **Logical Table**: one table of the document as its author meant it,
  reassembled from every page it spans: the header once, then the rows.
  `table` prints it and stores it in `tables.json` next to the Extract.
  Two drawings are read: `ruled` tables (ruling lines, most publishers)
  and `cells` tables (no rules; every cell is a filled box tiled edge to
  edge, DMTF's current PDFs); the `table:` line says which. A table laid
  out with spaces alone is not found and stays readable in the Extract. A
  box diagram inside a figure (packet or register layout, ladder diagram)
  is read as a table too, and its `table:` line names the figure's caption
  (`Figure N ...`; NVMe also captions its real tables that way); check a
  value read from such a grid with `render`.
