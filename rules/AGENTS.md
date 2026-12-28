# bmc-spec skill in this tool

These rules apply only when you use the `bmc-spec` skill.

- Read the skill's whole `SKILL.md` with the file viewing tool before the
  first helper call. When one read does not return all of it, read on from
  the line where the output stopped until you have seen its last section,
  `## Vocabulary`. An answer written without its answering steps and
  citation rules is wrong in form.
- `SKILL.md` writes the helper as `${CLAUDE_SKILL_DIR}/scripts/bmcspec.py`.
  That variable does not exist here. Run `hosts/agy/bmcspec.py` of this
  plugin instead, always by its absolute path: with `SKILL.md` at
  `<plugin>/skills/bmc-spec/SKILL.md` the command is
  `python "<plugin>/hosts/agy/bmcspec.py" <command> ...`.
- Put exactly one helper call in each terminal command, and nothing else. Do
  not join calls with `;`, `&&`, `|` or a line break, and do not redirect the
  output: the user's permission rule covers a single helper call, and a
  command that holds more is refused, which can end the session without an
  answer. For several lookups, send several terminal commands.
- Put an argument in quotes when it holds `,`, `@` or anything else than
  letters, digits and `.` `_` `-` `/` `:` `=`: the permission rule refuses
  many of these outside quotes. Compatible strings, device tree bindings and
  systemd template units hold them, as in
  `grep aspeed-linux "aspeed,ast2600-espi"`.
- Inside a double-quoted argument write no `\"`, `$` or backtick: the
  permission rule refuses them too. When a pattern needs a double quote or
  `$`, put that argument in single quotes instead, as in
  `grep bmcweb '["PowerState"]'`.
- "The Bash tool" means your terminal command tool and "the Read tool" your
  file viewing tool.
- The helper needs the network and the folder `~/.bmc-specs`, which the
  terminal sandbox blocks. Set `BypassSandbox` to true on every helper call,
  the first one included; do not try inside the sandbox first. If the user
  refuses, say what is missing; never answer from memory instead.
