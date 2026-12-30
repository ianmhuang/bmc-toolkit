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
   owns, itself and its own tests included. The reviewer's tests
   (`tests/test_review_*.py`) are not listed: they skip themselves when the
   adapter is gone.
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
finds. What is particular to one Host is tested in files that hold the
adapter's name as a word of the file name (`tests/test_host_<name>.py`,
`tests/test_<name>_<topic>.py`); `tests/test_hosts.py` checks that
`host.toml` lists them.

Documentation is the one shared place that names an adapter. The top README's
Install table has a row for its Host that links its README, and a subsection
below the table gives the install steps as a numbered list.
`tests/test_hosts.py` checks the row and `tests/test_readme_split.py` the
steps, whose commands have to be those of the Host's README; no other mention
is checked. To find the rest, run `git grep -n -i -w <name>` and skip the files
`host.toml` lists and everything under `tests/`. A new adapter belongs in the
places the search finds for an existing one; removing an adapter takes its
lines out of them and changes no code.
