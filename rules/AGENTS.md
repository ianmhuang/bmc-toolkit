# bmc-spec skill in this tool

These rules apply only when you use the `bmc-spec` skill.

- Read the skill's whole `SKILL.md` with the file viewing tool before the
  first helper call. It is longer than one read returns: read on from the
  line where the output stopped until you have seen its last section,
  `## Rules`. The answering steps and the citation rules are in the second
  half, so an answer written without them is wrong in form.
- `SKILL.md` writes the helper as `${CLAUDE_SKILL_DIR}/scripts/bmcspec.py`.
  That variable does not exist here. Run `hosts/agy/bmcspec.py` of this
  plugin instead, always by its absolute path: with `SKILL.md` at
  `<plugin>/skills/bmc-spec/SKILL.md` the command is
  `python "<plugin>/hosts/agy/bmcspec.py" <command> ...`.
- "The Bash tool" means your terminal command tool and "the Read tool" your
  file viewing tool.
- The helper needs the network and the folder `~/.bmc-specs`, which the
  terminal sandbox blocks. Set `BypassSandbox` to true on every helper call,
  the first one included; do not try inside the sandbox first. If the user
  refuses, say what is missing; never answer from memory instead.
