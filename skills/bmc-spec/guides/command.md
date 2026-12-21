# Raw bytes: the command line for a named Command, and pasted tool output

<!-- command-workflow:start -->
## Command workflow (raw bytes)

A **Command** is a request and response pair a Document defines, known by its
codes (IPMI NetFn and Cmd, MCTP control, PLDM and SPDM codes); its **Raw
Request** is the bytes of the request; an **Invocation** is a Raw Request in
one tool's syntax. Same name in two Families (IPMI and PLDM Get Sensor
Reading): the Family rule of the answering workflow; name the other. An OEM
Command no Library Document defines: no Invocation; say why. NVMe-MI PCIe
Commands and Control Primitives, and other Families: no Invocation, no bytes
to send; cite the layout, say why. Neither answer writes bytes from memory,
even hedged or as a search term.

1. Encode ("the command for X"): `find` the Command in the Document's code
   table and in its request layout, read both with `table`, cite both `cite:`
   lines. Work out every field for step 4: multi-byte fields little-endian
   (IPMI "LS byte first", PLDM, SPDM); a value not given is a `<name>`
   placeholder. Answer: the Invocation(s), every request byte and its field,
   the Document Version used, the Citations, one sentence on the response.
2. Invocations carry no Citation and no connection options (interface, host,
   user, password, bridging). Syntax per ipmitool be11d948, CodeConstruct/mctp
   v2.5, openbmc/pldm b0e6c54e, phosphor-networkd 1c55a45 (`ncsi-cmd`) and
   nvme-cli 2.16; say another tool version may differ.
   - IPMI: `ipmitool raw 0x<netfn> 0x<cmd> 0x<byte> ...`, every number with
     `0x` (bare `08` is read as octal and refused). Appendix G names the NetFn;
     the request numbers (Table 5-1) are Chassis 0x00, Bridge 0x02, S/E 0x04,
     App 0x06, Firmware 0x08, Storage 0x0a, Transport 0x0c. ipmitool raw
     prints the data after the completion code (the response table's byte 2
     first); a non-zero code prints an error line with `rsp=0x<code>`, no data.
   - MCTP control, PLDM, SPDM: `mctp-client eid <eid> type <control|pldm|spdm>
     data <bytes>`, two hex digits per byte, space separated, `data` last; the
     message type is the `type` name, never a byte in `data`. PLDM also gets
     `pldmtool raw -m <eid> -d 0x<byte> ...`, header included.
     PLDM: add `--subcommand <Name>` to the helper call of step 4; copy its
     `subcommand:` and `note:` lines, values filled, with cite; `none`: raw only.
   - NC-SI (OEM 0x50: none): fields big-endian (`:be`); the helper builds
     header, length, padding and checksum. Give its `ncsi-cmd` lines (`-i`
     netlink, `-m` MCTP), its mctp-client line (type nc-si) and `note:`
     lines. Reply: `Response N bytes:`, 16-byte header, Response, Reason Code.
   - NVMe-MI: fields little-endian from the opcode; the helper builds bytes
     0-3 and the MIC. Give its `message:` line, for an Admin Command its
     `nvme admin-passthru` line, and `note:` lines; no BMC command sends an
     NVMe-MI command: say so. Reply: Status (byte 4), data, MIC (last 4).
3. Headers: an MCTP control or PLDM request starts with `80` (Rq=1, D=0,
   instance id 0); say so. PLDM byte 1 is the Type whose Document defines the
   Command (DSP0240's base Commands: `00`), not a Type asked about, which is a
   request field. SPDM byte 0 is SPDMVersion: what the Document fixes for
   GET_VERSION; in every other request `<negotiated version>` unless the user
   names one, never the Version of the Document the layout came from.
   The layout is that Document Version's: say so, and that an older negotiated
   version can differ. If the user names one: use that Version (`--version`).
4. Run `invocation <ipmi|mctp-control|pldm|spdm> '<field>:<size>=<value>' ...`
   (NC-SI: `nc-si --type <t> --package <p> --channel <c>`, payload fields)
   (NVMe-MI: `nvme-mi --nmimt <mi|admin>`, fields from the opcode)
   as a Bash call of its own (no `;`, `&&`, `|`): every field in order, the
   header and codes too (NetFn and Cmd; `80` and the codes). Never write bytes
   by hand: copy the line(s) and total it prints. That holds for every
   Invocation line the answer writes, an example with a value filled in or a
   Command not asked for: no call, no line; name the Command instead.
<!-- command-workflow:end -->

## Helper command

| Command | What it does |
|---|---|
| `invocation PROTOCOL 'NAME:SIZE=VALUE' ...` | arrange a request's bytes from its fields, in the order given. PROTOCOL is `ipmi`, `mctp-control`, `nc-si`, `nvme-mi`, `pldm` or `spdm`. VALUE is a number (decimal, or hex with `0x`) laid out over SIZE bytes least significant byte first (`NAME:SIZE:be=VALUE`: most significant first), a list of bytes laid out as written (`0xc0,0xa8,0x01,0x0a`), or a `<placeholder>` for two hex digits per byte (printed `0x<placeholder>` where every byte has `0x`); quote each field. Prints `bytes: N`, the line(s) to send in each tool's syntax, then one row per field: offset, size, name, its bytes. A field that cannot be laid out is exit 2 naming it, with no line to send. `pldm --subcommand <Name>` adds the subcommand the openbmc/pldm tool defines for the Command, from the held Code Tree: its source lines with a code cite and a `subcommand:` template whose values are placeholders; `none` or `not held; clone pldm` otherwise. `nc-si --type T --package P --channel C [--iid I]` takes the payload fields only and builds the NC-SI header, padding and checksum: `payload bytes: N`, `packet bytes: M`, the lines to send over netlink and over MCTP, the whole packet from MC ID, `note:` lines, one row per header field too. `nvme-mi --nmimt mi|admin [--csi S]` takes the request from the opcode on and builds the NVMe-MI header and MIC: `request bytes: N`, `message bytes: M`, for an Admin Command the line to send, the whole message, `note:` lines, one row per header byte and the MIC too. Reads no Library but that |
