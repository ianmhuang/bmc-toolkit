# bmc-toolkit

Plugin for BMC firmware developers. Its first skill, `bmc-spec`, answers from
BMC specifications and from OpenBMC, Aspeed and Nuvoton source, and cites the
document, version, section and page, or the repository, commit and line. It
runs in Claude Code, the Antigravity CLI (agy) and the Codex CLI.

What you can ask:

- What a spec says: "What does DSP0236 say about message tags?"
- The command line for a named Command, bytes from the spec: "Give me the
  `ipmitool raw` line for Get Device ID."
- What pasted `ipmitool`, `pldmtool` or `mctp-client` output means, the
  completion code and each field: "`ipmitool raw 0x06 0x01` printed
  `20 81 06 02 02 bf 00 00 00 00 00`; what does it say?"
- How OpenBMC, Aspeed or Nuvoton source implements something: "Where does
  bmcweb set PowerState?"

It covers IPMI, DMTF MCTP / PLDM / SPDM / NC-SI / SMBIOS, Redfish, OData,
NVMe, OCP DC-SCM, DC-MHS and OBMF, I2C, SMBus, PMBus, eSPI, LPC, SFF, CMIS,
TCG, UEFI, ACPI, Arm server standards, NIST firmware resiliency, IETF RFCs
and more.

**Status: 1.14.0.** The Source Catalog lists 153 documents in
39 families. The 133 open ones are downloaded by the tool (`USB-2.0` by you: it
comes in a ZIP) and every one of them has been checked against the acceptance
questions in `docs/golden-questions.md`; the 20 gated, member and NDA documents
are listed with their tier and registered from your own copy. Which documents,
their limits and whether each is verified: [docs/SUPPORT.md](docs/SUPPORT.md);
how the catalog is kept: [docs/CATALOG.md](docs/CATALOG.md).

## How it works

```mermaid
flowchart LR
    S["«component»<br/><b>Host session</b><br/>Claude Code, agy or Codex<br/>with the bmc-spec Skill"]:::read
    T["«component»<br/><b>bmcspec.py</b><br/>catalog · fetch · extract · search · tables"]:::read
    W["«external»<br/><b>Publishers · Internet Archive · git hosts</b>"]:::disk
    D[("<b>Library  ~/.bmc-specs</b><br/>originals · Extracts · Code Trees")]:::disk
    S <-->|"shell: command in,<br/>answer with cite: out"| T
    W -->|"download,<br/>once per version"| T
    T <-->|"read · write"| D
    classDef read fill:#E1EBF2,stroke:#2F5D7C,color:#1C242B
    classDef disk fill:#ECEFF2,stroke:#8A96A0,color:#1C242B
```

A double arrow reads and writes. The first question about a document downloads
it into the Library, the latest published version unless you name another;
later ones read it from there. The model copies each Citation from the `cite:`
line the tool prints. Step by step: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

Check the bytes of a command line against the cited layout before you send
it: the model picks the fields, and none was run against hardware or QEMU.

## Install

You need Python 3.11 or newer on `PATH` as `python` or `python3`, and
`git`. The first session installs the Python packages of `requirements.txt`.

| Host | Models | Missing compared with Claude Code | Details |
|---|---|---|---|
| Claude Code | Claude | - | [docs/INSTALL.md](docs/INSTALL.md) |
| Antigravity CLI (agy) | Gemini (Gemini Helium and Gemini 4 Hydrogen, Carbon and Neon measured) | Notes | [hosts/agy/README.md](hosts/agy/README.md) |
| Codex CLI | GPT (GPT-6.2 Sol measured) | Notes | [hosts/codex/README.md](hosts/codex/README.md) |

### Claude Code

1. `/plugin marketplace add ianmhuang/bmc-toolkit`
2. `/plugin install bmc-toolkit@bmc-toolkit`
3. For updates, enable auto-update for `bmc-toolkit` in `/plugin`
   (Marketplaces tab).

### Antigravity CLI (agy)

1. `git clone https://github.com/ianmhuang/bmc-toolkit`
2. `agy plugin install bmc-toolkit`
3. Add the permission rule that lets the helper run:
   [hosts/agy/README.md](hosts/agy/README.md#let-the-helper-run).

An older rule allows `python` only. If your machine has only `python3` and the
pattern in your rule is not one that starts with `python3? `, print it again.

### Codex CLI

1. `codex plugin marketplace add ianmhuang/bmc-toolkit`
2. `codex plugin marketplace upgrade bmc-toolkit` (without it you have to trust
   the hook twice)
3. `codex plugin add bmc-toolkit@bmc-toolkit`
4. Start `codex`. It says "Hooks need review": trust the plugin's
   `SessionStart` hook. Do this again after every update.
5. Add the rule that lets the helper run:
   [hosts/codex/README.md](hosts/codex/README.md#let-the-helper-run).

## What the tool does on the network and on disk

- Downloads only URLs listed in the Source Catalog, from the publisher or the
  Internet Archive, and reads publisher listings to see whether a newer version
  is out.
- Writes only under the Library, `~/.bmc-specs/` or `BMC_SPEC_LIBRARY`, and the
  plugin's own data directory. `refresh --write`, a maintainer's command, alone
  writes elsewhere: into the catalog.
- Runs `git` as a subprocess (`clone` writes under the Library's `code/`),
  `gh search code` for `repos --search`, and at session start `pip install`
  of `requirements.txt` from PyPI. On a Python without `pip` it first downloads
  one fixed version of pip from there, checks its SHA-256 and removes it after.
- Keeps no answers unless you turn Notes on, and uploads or redistributes
  nothing.

The full list: [docs/COMMANDS.md](docs/COMMANDS.md).

## Further reading

- [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md): how a question is answered, step by step.
- [docs/INSTALL.md](docs/INSTALL.md): the packages, updating, a development checkout.
- [docs/COMMANDS.md](docs/COMMANDS.md): exit codes, every command with
  an example, `config.toml`, Notes.
- [docs/LIBRARY.md](docs/LIBRARY.md): the files under the Library.
- [docs/CATALOG.md](docs/CATALOG.md): how the Source Catalog is kept and extended.
- [docs/SUPPORT.md](docs/SUPPORT.md): the Support Level table per family.
- [CONTRIBUTING.md](CONTRIBUTING.md): reporting a problem, changing the code.
- [hosts/README.md](hosts/README.md): adding another AI tool as a Host Adapter.

## License

MIT. The specifications the tool downloads remain under their publishers'
licences and are never redistributed with this repository.
