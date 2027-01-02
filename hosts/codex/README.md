# bmc-toolkit in the Codex CLI

The plugin also runs in OpenAI's Codex CLI. The skill, the helper and the
Library are the ones Claude Code uses; what only Codex needs is listed in
`host.toml` beside this file. See `hosts/README.md` for how Host Adapters
work. Codex reads its own files here (`.agents/plugins/marketplace.json` and
`.codex-plugin/plugin.json`), not the ones for Claude Code.

Tested with the CLI on Windows and Linux. The desktop app, the IDE extension,
Codex in the cloud and macOS are not tested.

## Install

```
codex plugin marketplace add ianmhuang/bmc-toolkit
codex plugin marketplace upgrade bmc-toolkit
codex plugin add bmc-toolkit@bmc-toolkit
```

The second line saves you from trusting the hook twice. Without it, Codex
clones the plugin again in the first session, and the trust you give there is
lost: it covers a hash of the installed folder, and the `.git` folder in it
differs between two clones (openai/codex issue 56793, seen with 0.179.0).

Requirements: Python 3.11 or newer on `PATH` as `python` or `python3`, and
`git`. `codex plugin list` shows the installed version.

Two steps remain: trust the plugin's hook, again after every update, and let
the helper run, once per machine.

## Trust the hook

Codex runs a plugin's hook only after you trusted it. Start `codex`: it says
"Hooks need review". Look at the `SessionStart` hook of bmc-toolkit and trust
it. If you skipped that screen, type `/hooks`, trust the hook there and start a
new session. At every session start the hook

- installs the packages of `requirements.txt` from PyPI into the plugin's data
  folder, `~/.codex/plugins/data/bmc-toolkit-bmc-toolkit/<platform>-py<version>`,
  again only when that file changes (set `BMC_TOOLKIT_DATA` to put them
  elsewhere). It waits at most 120 seconds for that, usually about 20. A
  slower install goes on in the background: the first questions may fail for a
  missing package, so ask again some minutes later. What the install printed
  is then in `install-*.log` in the data folder; a session started a day later
  or more deletes that file;
- writes the launcher `bmcspec.py` into the same data folder;
- tells the model when to use the skill and how to run the helper here
  (`context.md` beside this file).

Without the hook the model gets none of this: in our trial it still found the
skill, but its answers carried no Citation.

## Let the helper run

The helper needs the network and the Library (`~/.bmc-specs`), which Codex's
sandbox blocks, so the model asks to run it outside the sandbox. Codex asks
you each time unless a rule allows it, and `codex exec` refuses instead of
asking. `allow_rule.py` prints the rule for your machine. On Linux and macOS:

```
mkdir -p ~/.codex/rules
python3 ~/.codex/plugins/cache/bmc-toolkit/bmc-toolkit/*/hosts/codex/allow_rule.py > ~/.codex/rules/bmc-toolkit.rules
```

In PowerShell:

```
mkdir -Force "$HOME\.codex\rules" | Out-Null
$script = Resolve-Path "$HOME\.codex\plugins\cache\bmc-toolkit\bmc-toolkit\*\hosts\codex\allow_rule.py"
python "$script" | Out-File -Encoding ascii "$HOME\.codex\rules\bmc-toolkit.rules"
```

Then restart Codex. With `CODEX_HOME` set, use that folder for `~/.codex`.

The rule allows the launcher in the data folder, run with `python` or
`python3`, and no other file. It lets every subcommand of the helper run
outside the sandbox without a question, not only the lookups: `fetch`, `add`,
`clone` and `prune` change the Library, and `refresh --write`, a maintainer's
command, changes a file outside it, the catalog of the installed plugin or
the one named with `--catalog`. A command that adds `;`, `&&`, `|`, a line
break, a redirection, `$(...)` or a variable is not covered: Codex asks, or
refuses in `codex exec`. The same happens to a few arguments without quotes,
such as `454-531` or `5.2` in PowerShell; the hook tells the model to write a
line range as `--lines=454-531` and to put the others in single quotes.

`allow_rule.py` prints no rule, says why and exits with 1 when a shell would
read the launcher's path as another file: when Codex's home folder is on a
network (UNC) path, or its path holds `$`, a backtick, `"`, a typographic
quote or a control character, or on Linux and macOS a backslash.

## Update and remove

```
codex plugin marketplace upgrade bmc-toolkit
codex plugin add bmc-toolkit@bmc-toolkit
```

Codex also does this by itself: a new session fetches a marketplace that was
added from GitHub and installs what it finds there. Any new commit on `main`
is an update, also one that leaves the version number unchanged.

After an update, by hand or not, the hook does not run until you trust it
again, whatever the commit changed. After an update by hand the
next `codex` says "Hooks need review" when it starts. When Codex updated the
plugin by itself, that session only says "Hook failed" and "plugin contents
changed; hook approval required", and the next one asks. `codex exec` says
nothing. Until then answers have no `cite:` line: the helper stops and
asks the model to tell you, but the model may search the web and not mention
it. The rule stays valid, because it names the data folder and not the
installed version.

```
codex plugin remove bmc-toolkit@bmc-toolkit
codex plugin marketplace remove bmc-toolkit
```

Codex leaves the data folder `~/.codex/plugins/data/bmc-toolkit-bmc-toolkit`
in place. Delete it and `~/.codex/rules/bmc-toolkit.rules` by hand, and
`~/.bmc-specs` if no other tool uses the Library.

## What differs from Claude Code

- Notes are not available: the adapter has no Stop hook, since the format of
  Codex's transcript is not a stable interface.
- Codex shows the model the skill's name but not its description. The hook's
  text says when to use the skill.

## How it was measured

Twelve Golden Questions, source code questions and Invocation prompts, two
runs each, on Windows with Codex CLI 0.179.0 and `codex exec`, in a profile
without an `AGENTS.md` (2026-12-29, T121). The prompts do not name the skill;
a run that does not use it counts as wrong. The bars and when a change is
measured again are in `CONVENTIONS.md` under "Skill text".

| | Content right | No Citation slip | Fabricated Citation |
|---|---|---|---|
| Bar | 20/24 | 18/24 | at most 1/24 |
| GPT-6.2 Sol, default effort (low) | 21/24 | 24/24 | 0/24 |
| GPT-6 Luna, High effort | 18/24 | 22/24 | 0/24 |

GPT-6.2 Sol is the only configuration that reaches the bars. In 4 of its 24
runs the Citation was right but lacked the `cite:` in front; counted as slips
that makes 20/24. Its three wrong runs gave the right bytes: two printed one
of the two command lines the skill asks for, one an example sensor number in
place of a placeholder.

GPT-6 Luna at its default effort (medium) failed twice on earlier wordings of
`context.md` (2026-12-28): content 14/24 and 18/24, no slip 11/24 and 16/24,
no fabricated Citation. Codex may start with that model: choose GPT-6.2 Sol
with `/model` or `-m gpt-6.2-sol`.

Codex refused none of the 370 helper calls of the last measurement, which
includes prompts outside the bars. Six prompts not used before were answered
right by GPT-6.2 Sol 6 times of 6, by GPT-6 Luna 5 times of 6. A question
about nginx did not start the helper on GPT-6.2 Sol.
