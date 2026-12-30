# How it works

What the plugin is made of, how it answers a question, and which command
lines it writes. The commands are described in [COMMANDS.md](COMMANDS.md),
the files they write in [LIBRARY.md](LIBRARY.md).

## The parts

What the plugin is made of and where the data flows; a double arrow reads and
writes:

```mermaid
flowchart LR
    S["«component»<br/><b>Host session</b><br/>Claude Code, agy or Codex<br/>bmc-spec Skill · Stop hook (Claude Code)"]:::read
    T["«component»<br/><b>bmcspec.py</b><br/>catalog · fetch · extract · search · tables"]:::read
    N["«add-on, default off»<br/><b>Notes</b><br/>remembers cited answers"]:::mem
    W["«external»<br/><b>Publishers · Internet Archive · git hosts</b>"]:::disk
    subgraph L["Library  ~/.bmc-specs"]
        direction TB
        D[("specs/ · code/<br/>originals · Extracts · Code Trees")]:::disk
        J[("notes.jsonl")]:::mem
    end
    S <-->|"shell: command in,<br/>answer with cite: out"| T
    W -->|"download,<br/>once per version"| T
    T <-->|"read;<br/>write under .lock"| D
    N -->|"Notes into the output<br/>of find / section"| T
    N <-->|"record · recall"| J
    classDef read fill:#E1EBF2,stroke:#2F5D7C,color:#1C242B
    classDef mem fill:#F6E6DD,stroke:#B4552C,color:#1C242B
    classDef disk fill:#ECEFF2,stroke:#8A96A0,color:#1C242B
```

The Library holds the documents and repositories you asked about, the latest
published version unless you name another.

## How a question is answered

```mermaid
sequenceDiagram
    actor User
    participant Claude as Claude<br/>(bmc-spec skill)
    participant CLI as bmcspec.py
    participant Lib as Library<br/>~/.bmc-specs
    participant Pub as Publisher /<br/>Internet Archive
    User->>Claude: What does DSP0236 say about message tags?
    Claude->>CLI: locate: section or find DSP0236 "Msg tag" (latest, or --version 1.2.0)
    CLI->>Lib: that version Ready?
    alt not held
        CLI->>Pub: fetch DSP0236 1.4.0: GET the version's PDF
        Pub-->>CLI: PDF
        CLI->>Lib: original.pdf, meta.json (URL, SHA-256)
    end
    CLI->>Lib: extract DSP0236 when not extracted: extract.txt, outline.json, linemap.json, figures.json, extract.json
    CLI->>Lib: find DSP0236 "Msg tag" in extract.txt
    CLI-->>Claude: fetched / extracted lines, then hits: page, line, section
    opt Notes on
        CLI-->>Claude: notes DSP0236 1.4.0: N title lines, then the matching Note whole (unverified, marked)
    end
    Claude->>CLI: page DSP0236 24 (or table, render)
    CLI->>Lib: read the pages
    CLI-->>Claude: text + cite: line
    CLI->>Pub: listing page, when the document's Freshness Check is due (once per 30 days)
    CLI-->>Claude: note: newer DSP0236 ... (or nothing)
    Claude-->>User: answer, Citation copied from cite:
    Claude->>CLI: Stop hook, every turn: notes record (writes notes.jsonl only when Notes is on)
    Note over Claude,Lib: OpenBMC questions have the same shape:<br/>repos, clone (git hosts), grep, code, cite:
```

Solid arrows are commands and Library access, dashed arrows what comes back. A
reading command brings the version it needs to Ready (held and extracted) by
itself: the catalog's latest, or the one `--version` names. The publisher is
contacted only when the Library lacks the version, and once per document per
30 days to ask whether it lists a newer one (reported, never downloaded). The
skill copies its Citation from the `cite:` line of every printed page (a
Markdown or plain-text document is cited by its file's line numbers). What
each command does: [COMMANDS.md](COMMANDS.md). The diagram shows Claude Code;
agy and Codex run the same commands, without the Stop hook.

## The command lines it writes

A named Command gets an Invocation: IPMI as `ipmitool raw`; MCTP control, PLDM
(`pldmtool raw` too, plus the subcommand its source defines) and SPDM requests
without cryptography as `mctp-client`; NC-SI as `ncsi-cmd` and the whole
packet for `mctp-client`; NVMe-MI as the whole message with its MIC, plus
`nvme admin-passthru` for Admin Commands; OEM Commands no Document defines get
none. Missing values are `<placeholders>`. The model picks the fields: check
them against the cited layout. None was run against hardware or QEMU.
