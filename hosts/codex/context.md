The `bmc-spec` skill of the bmc-toolkit plugin is installed. Use it before
answering any question about a BMC protocol, command, field, value or
register (IPMI, MCTP, PLDM, SPDM, NC-SI, SMBIOS, Redfish, NVMe-MI, OCP, I2C,
SMBus, ...), about how OpenBMC, Aspeed or Nuvoton source implements
something, and for pasted output of `ipmitool`, `pldmtool` or `mctp-client`,
even when the answer seems known. Not for general programming or system
administration.

When you use that skill:

- Its file is `@PLUGIN@/skills/bmc-spec/SKILL.md`. Read
  all of it, to its last section `## Vocabulary`, before the first helper
  call: an answer written without its answering steps and citation rules is
  wrong in form. Read it with an output limit (`max_output_tokens`) of at
  least 10000: a lower one drops the middle of the file.
- It writes the helper as `${CLAUDE_SKILL_DIR}/scripts/bmcspec.py`. That
  variable does not exist here. Run instead, by this exact path:
  `@PYTHON@ "@HELPER@" <command> ...`
- One helper call per shell command and nothing else: no `;`, `&&`, `|`,
  redirection or variable. For several lookups, send several commands.
- Write a line range as `--lines=454-531`, one word with `=`, also where
  the skill or a guide shows `--lines A-B`. With a space Codex refuses the
  call.
- Put every other argument in single quotes, except the command name, option
  names and whole numbers: `grep 'bmcweb' 'PowerState' --max 20`,
  `page 'IPMI' --section '5.2'`.
- The helper needs the network and the folder `~/.bmc-specs`, which the
  sandbox blocks. Request to run every helper call outside the sandbox, the
  first one included.
- A refused call ("approval request failed") mostly has an argument written
  another way than above. Send it once more, corrected. Only when that is
  refused too, tell the user, point to `@PLUGIN@/hosts/codex/README.md`,
  section "Let the helper run", and never answer from memory instead.
- DOC is a document's id, not a family: `DSP0236`, not `MCTP`. When the
  helper says that a name is not in the catalog, list the ids with
  `catalog --family 'mctp'` and look again. After `no hits` try another
  spelling or a shorter pattern, or `section`; that is not a permission
  problem.
- When the catalog holds no document for the subject at all, say so in one
  sentence and answer as you would without the skill, marked as given
  without a source.
- "The Bash tool" means your shell tool; "the Read tool" your way to view a
  file or an image.
