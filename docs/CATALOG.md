# The Source Catalog

`bmc_toolkit/spec/catalog.toml` lists every family, document, version and
URL; comments in the file record when a URL was last confirmed. How far
back the versions go depends on the publisher. DMTF documents carry
their full version history, kept current by `refresh`; NVM Express
documents carry the versions the nvmexpress.org API lists (the current
ones, also kept current by `refresh`) and older ones added by hand, not
the full history.
The NVM Command Set (`NVME-NVM`) and the PCIe Transport (`NVME-PCIE`)
do go back to 1.0, their first version; the Base Specification
(`NVME-BASE`) starts at 1.3d.
Intel, OCP, SNIA SFF, TCG, NIST, Arm and the other publishers carry the
current version, plus older ones only where the catalog records them by
hand. UEFI Forum documents (UEFI, ACPI, PI) and TCG documents come from
the Internet Archive's copy of the publisher's file, since both sites
refuse scripted downloads, so the versions listed are the ones the
Archive holds: the newest release and the one before it for the UEFI
Forum, the current one for TCG. Gated, member and NDA documents (JEDEC,
MIPI, PCI-SIG, PICMG, CXL, IEEE, T10, the BMC SoC datasheets, Intel's and AMD's NDA
interfaces) are listed with their tier and the reason, never downloaded,
and registered with `add` when the user has a copy. Every
document has an access tier (`open`, `gated`: free registration or a
request to the publisher, `member`, `confidential`) and a fetch method
(`direct`, `wayback`, `manual`). A version may carry its own `access` when
the publisher keeps the newest revisions behind a registration (PMBus 1.4
and 1.5 are listed that way, with no URL): `fetch` refuses such a version,
prints the Drop-in instruction and names the newest open one (`newest open
version: 1.3.1; fetch it with --version 1.3.1`), and `fetch --all` takes
the newest open version with a `note:`. A `manual` document may list no
versions at all (member and NDA documents are registered so); `add`
accepts any version string for it and `check` lists it under
`unchecked (manual):` with its tier. A document's `limits` records its
Known Limits (tables drawn as images, no ruling lines, a defective text
layer); `catalog --table` prints the Support Level table from the catalog
(family, document, access, latest, fetch, Verified, known limit), and
`--golden docs/golden-questions.md` fills the Verified column from that
file's `Document` column with the question ids per version they were
checked on (`G13, G15 (<version>)`); `--by-family` prints the reader's form
kept in `docs/SUPPORT.md`: a heading and a table per family, without the
Fetch column, Verified reduced to `PASS` or `-`, and documents marked
`unlisted = true` in the catalog left out (the BMC SoC datasheets are).
`USB-2.0` is the one open document that is `manual`: usb.org offers it
without registration but inside a ZIP, which the tool does not open, so
`fetch` prints the publisher's page, the version's `notes` (which file of
the ZIP it is) and the `add` command.
A version's `type` is `pdf`, `zip` (a Redfish bundle), `md` or `txt`.
`txt` is a plain-text document in the IETF layout, read by its line
numbers like `md` but with no pin. Each RFC is one document with id
`RFCnnnn` and one version: the month and year the RFC prints (`June
2022`), `published` the first day of that month (an RFC gives no day),
the URL the `.txt` on rfc-editor.org. An RFC that a later one obsoletes
is listed only while it alone defines a version still deployed (RFC 5246,
TLS 1.2); errata and updating RFCs are not merged into a document.
An RFC's `obsoleted_by` lists the RFCs that the RFC Editor already names
as obsoleting it and that are accounted for (RFC 5246: RFC8446 and
RFC9846). It is copied from `obsoleted_by` in rfc-editor.org's
`rfcNNNN.json`, never from the document's notes; `refresh` reports any
other obsoleting RFC (`obsoleted`, see [COMMANDS.md](COMMANDS.md)), and
the maintainer adds that RFC as a document when it is wanted, then
extends the list. RFC ids, as document ids of an IETF family and in
`obsoleted_by`, are written `RFC` and digits in upper case with no
leading zero (`RFC793`). An id in another case (`rfc793`), with a
space, hyphen or underscore before the number (`RFC 793`, `RFC-793`,
`rfc_793`) or with a leading zero (`RFC0793`) stops the catalog from
loading.
Before an RFC is added, its Outline is compared with the RFC's own table
of contents (a maintainer check outside the repository), so a heading
form the text reader does not know, or a false heading, shows up before
it ships. `md` is a
Markdown document that exists only in a repository, read by its line
numbers (see [COMMANDS.md](COMMANDS.md#reading-commands)); its URL is the
raw file at a pinned commit, so the lines a Citation names do not move.
`refresh` reports when a newer commit touches that file (`changed`, with
the URL to re-pin to); re-pinning, and a new version string when the file
is a new revision, are done by hand.
The latest version is the one with the newest publication date; same-day
versions are told apart by the numbers in their version strings (`2.0.0`
over `1.3.0`). A document
may name companions in `searched_with` (errata, specification updates)
that `find` searches together with it; `searched_with_from` names the first
of its versions they go with (DSP0248: `1.4.0`, the version that moved the
PDR definitions to DSP0251), so reading an earlier version searches it
alone. A document whose terms other documents define (a white paper) sets
`notes_when_reading = true`, which needs `notes`: `find`, `section`, `page`
and `table` then print those notes after their output.
A document also takes a `listing` (`dmtf:<DSP>`, implied for DMTF documents;
`nvme:<slug>` of the nvmexpress.org API;
`ocp:<project page>|<description prefix>`; `rfc:<number>`, the number
without a leading zero, implied for an `RFCnnnn` document of a family
whose publisher is IETF) that `check` and `refresh` consult. `refresh` prints
the versions the publishers list that the catalog lacks (`add`), catalog
URLs that moved (`changed`, for DMTF and NVMe; a URL has not moved while
any row the publisher lists for that version names it, `http://` and
`https://` alike, since DMTF lists some versions twice and some links as
`http://`) and versions a human has to handle (`confirm`: OCP rows, whose
download URL has to be found; Work-in-Progress rows from any listing,
which the catalog lists only by hand with `wip = true`; a DMTF or NVMe row
whose URL is not a PDF or ZIP; and a Markdown version whose URL is not a
pinned raw.githubusercontent.com URL). An OCP row's Google Drive
viewer link usually has a direct download,
`https://drive.google.com/uc?export=download&id=<file id>`, which `fetch`
can use (M-CRPS 1.06 is listed so). `refresh --write`
inserts the `add` entries as `[[documents.versions]]` blocks at their
place in the document's block (publication order, same-day versions by
their numbers), leaving every other line and comment as it was, and
refuses an edit the parser would not accept.

`refresh` reads versions of the documents the catalog lists, which tells
nothing of a DMTF document it lacks. So a run over the whole catalog also
reads DMTF's published-documents page and prints `unlisted DSP0297 1.0.0
"Title" URL` for each DSP id there that no document's listing names and
`[listings.dmtf] not_taken` does not cover. That list holds the DMTF
documents reviewed and left out, as ids or prefixes (`DSP08` covers the
SM CLP mappings); an entry that names a listed document is refused. An
`unlisted` id is never written: the maintainer adds the document to the
catalog, with its Golden Questions, or its id to `not_taken`. `refresh
DOC` and `--skip-source dmtf` leave the page out. This `unlisted` line is
unrelated to a document's `unlisted = true`, which only keeps a listed
document out of the support table.

Once a month, and on demand from the Actions tab (`catalog`, Run
workflow), `.github/workflows/catalog.yml` runs `refresh --skip-source
ocp` without `--write` on a GitHub runner and puts the output in the
run's summary, whether or not `refresh` succeeded. When it reports
anything to add, confirm or change, an `obsoleted` RFC, a `released`
repository or an `unlisted-repo` (see [Code Trees](#code-trees)), or an
`unlisted` DMTF document, it opens an issue labelled `catalog`
and assigned to the repository owner with that output, or comments on the
open one; a run that finds nothing,
or only unreachable listings, opens nothing. OCP is left out because
opencompute.org answers HTTP 403 to GitHub's runners (the same client
gets the pages from a developer machine), so OCP versions come from
`refresh` run locally. The catalog itself changes only through a pull
request: run `refresh --write` locally, confirm any OCP URL by hand,
verify each new version against `docs/golden-questions.md`, and open the
pull request into `develop` without touching the version, as CONVENTIONS.md
says. `refresh --write` writes nothing for an `obsoleted` RFC: add the
new RFC as a document when it is wanted, with its Golden Question, and
extend the old one's `obsoleted_by`. If `check` reports a newer version
before the workflow does, please open that pull request yourself.

## Code Trees

The `[[repos]]` table lists the code repositories `clone` brings into the
Library as Code Trees: the ones a BMC developer asks about, not every
repository a publisher has. An entry without `owner` is one an OpenBMC
Release pins: an upstream OpenBMC repository, or a library from another
project that an OpenBMC recipe fetches by git commit (`libspdm`,
`spdm-emu`, `mctp`, `nvme-cli`, `libnvme`, `ipmitool`, at their own
projects' URLs), or one OpenBMC builds from a release tarball
(`i2c-tools`, `ethtool`, `tpm2-tss`, `tpm2-tools`). `linux-stable` is the
exception: no Release pins it, it is there for the upstream kernel tags
`openbmc/linux` does not carry. A tarball recipe has
no `SRCREV`, so such an entry carries `release_tag`, the project's tag
form with `{version}` (`"v{version}"`, `"{version}"`): `--release` takes
the version of the recipe named like the entry and checks out that tag.
`moved_from` lists a repository's earlier URLs, which older releases'
recipes may still fetch (`ipmitool`, on GitHub up to openbmc 2.14.0);
the commit is cloned from `url`. `release_recipe` names the recipe, without
its version, whose commit counts when a release's recipes pin the
repository at different ones: `linux-aspeed` for `linux`, which `linux-fsp2`
of meta-ibm pins at an old 4.17. None of the three keys goes with `owner`. An
unlisted `openbmc/<name>` can still be cloned by name. The SoC vendors'
forks and SDK repositories (Aspeed's `AspeedTech-BMC`,
Nuvoton's `Nuvoton-Israel`) carry `owner = "aspeed"` or `"nuvoton"`, and
their ids start with the owner (`aspeed-linux`, `nuvoton-u-boot`); an
unlisted id with a vendor prefix is refused rather than guessed. A
vendor tree is fetched at the repository's default branch, which each
vendor points at its newest SDK branch; another SDK branch is `--ref`.
An entry's optional `ref` replaces the remote's default branch for a
plain `clone`: `nuvoton-linux` is held at `NPCM-6.18-OpenBMC`, the newer
of the two branches Nuvoton maintains; its default is `NPCM-6.12-OpenBMC`,
which `--ref` fetches. When an entry's `ref` changes, the next plain `clone`
fetches the new branch and marks the tree of the old one superseded, so
`prune --yes` removes it. A
vendor tree has no Release: `--release` on one exits 2, and a
`config.toml` default Release is not used for one (a `note:` says so).
Nuvoton's `u-boot` defaults to `npcm-v2023.10` while `npcm-v2025.07`
exists; ask for it with `--ref npcm-v2025.07`. The two vendor kernels are
held sparse, like `linux`: its directories plus the vendor's own arch,
dts and soc directories (and `drivers/jtag` for `aspeed-linux`). Prebuilt toolchains and binaries, Zephyr,
MCUboot and OpenBIC, QEMU, OP-TEE and ATF, and vendor forks of OpenBMC
daemons are left out until someone asks for them.

A Release pins the openbmc components, so nothing has to watch them. Every
other entry, a vendor's included, says how `refresh` finds its newest
release, and a test refuses one that does not: `tag_form`, the form of the
project's release tags (`"v{version}"`, `"IPMITOOL_{version}"`; an entry
with `release_tag` needs no second form), and `tag_seen`, the newest such
tag the maintainer has looked at. `{version}` stands for numbers joined by
`.`, `_` or the `q` of a quarter (`npcm-v26q3`), so release candidates and
the upstream tags a vendor's fork carries do not count. Where the tags say
nothing useful, `tags_unwatched` gives the reason instead: Nuvoton's
kernel and U-Boot forks tag upstream versions with a date, and
`linux-stable` has a new tag about every week.

`refresh` prints `released` for a newer tag, every month until `tag_seen`
is raised. Read the project's release notes first: what may change here is
the entry's `sparse` directories, a Golden Question about that code, and
nothing at all when the release only fixes bugs. `clone` is unaffected, a
plain one takes the default branch and `--release` what the recipe pins.

A public repository of github.com/DMTF that no entry holds and
`[listings.dmtf] repos_left_out` does not name is printed as
`unlisted-repo`: add it as an entry, or its name to `repos_left_out`.
