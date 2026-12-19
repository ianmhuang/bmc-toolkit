# Host Adapters

A Host is an AI tool that loads this plugin and runs its skill. Claude Code
is the Host the plugin was written for; its files are `.claude-plugin/` and
`hooks/`. Every other Host gets a Host Adapter: a folder here plus whatever
files the Host insists on finding elsewhere.

The shared parts are `bmc_toolkit/`, `skills/`, `hooks/install_deps.py` and
`requirements.txt`. An adapter may use them; they never name an adapter.
Deleting the files an adapter owns removes that Host and nothing else.

## What an adapter provides

1. `hosts/<name>/host.toml`: `name`, `manifest` (the Host's plugin manifest,
   which carries the plugin's version) and `files`, every file the adapter
   owns, itself and its tests included.
2. A place for the third-party packages. The adapter sets `BMC_TOOLKIT_DATA`
   to a folder that survives a plugin update and calls
   `hooks/install_deps.py`, which installs into `site-packages` below it.
3. A way to run the helper: `skills/bmc-spec/scripts/bmcspec.py` with the
   same `BMC_TOOLKIT_DATA`.
4. The instructions the Host's model needs on top of `SKILL.md`: what stands
   for `${CLAUDE_SKILL_DIR}`, which tool is meant by "the Bash tool" and
   "the Read tool", and how to read the whole file if the Host cuts it.

5. `hosts/<name>/README.md` for the Host's users: install, requirements,
   permissions, what differs from Claude Code and how it was measured.

`tests/test_hosts.py` checks points 1 and the removal for every adapter it
finds; what is particular to one Host is tested in `tests/test_host_<name>.py`.

Documentation is the one shared place that names an adapter: the top
README's Install table has a row for its Host that links its README
(`tests/test_hosts.py` checks the row), `docs/COMMANDS.md` names it among
the Hosts a Session runs in and says in the network-and-disk list where its
hook installs, and CONTRIBUTING.md and the wrong-answer issue form say where
its users find the plugin's version. Removing an adapter takes
those lines with it; no code changes.
