# bmc-toolkit in the Antigravity CLI (agy)

The plugin also runs in agy with Gemini models. The skill, the helper and
the Library are the ones Claude Code uses; what only agy needs is listed in
`host.toml` beside this file. See `hosts/README.md` for how Host Adapters
work.

## Install

```
git clone https://github.com/ianmhuang/bmc-toolkit
agy plugin install bmc-toolkit
```

agy copies the plugin to `~/.gemini/config/plugins/bmc-toolkit`. To update,
`git pull` in the clone and install again; the Library and the installed
packages stay. `agy plugin list` shows the installed version, which a pull
alone does not change.

Requirements: Python 3.11 or newer on `PATH` as `python` or `python3`, with
`pip` (the package `python3-pip` on Debian and Ubuntu), and `git`.

The `SessionStart` hook installs the packages of `requirements.txt` from
PyPI into `~/.bmc-toolkit/agy/<platform>-py<version>` (one folder per
operating system and Python version, since Windows and WSL may share a
Library), again only when that file changes. Set `BMC_TOOLKIT_DATA` to put
them elsewhere.

## Let the helper run

The helper needs the network and the Library (`~/.bmc-specs`), which agy's
terminal sandbox blocks, so the model runs it outside the sandbox. agy asks
you each time unless a rule in `permissions.allow` of
`~/.gemini/antigravity-cli/settings.json` allows it; in print mode
(`agy -p`) it refuses instead of asking. This prints the rule for your
machine:

```
python ~/.gemini/config/plugins/bmc-toolkit/hosts/agy/allow_rule.py
```

(with `python3` where there is no `python`; on Windows,
`python "$HOME\.gemini\config\plugins\bmc-toolkit\hosts\agy\allow_rule.py"`
in PowerShell). Add its output to the list:

```json
{
  "permissions": {
    "allow": ["command(regex:python3? (?:\"/home/you/...bmcspec\\.py\"|...)...)"]
  }
}
```

The rule allows one call of the installed launcher by its absolute path, with
`python` or `python3`, and nothing else: a command that adds `;`, `&&`, `|`,
a line break, a redirection, `$(...)`, a backtick, or a backslash before a
quote outside quotes is refused, and so is a `bmcspec.py` anywhere else. A
launcher path with a space or a backslash is allowed only in quotes, and so is
an argument with a character such as `,` or `@`, which PowerShell reads in its
own way. `rules/AGENTS.md` tells the model to write its calls that way. Run
`allow_rule.py` again if your home folder moves. What counts as one command
depends on the shell agy runs it in; the rule was checked with agy on Windows
and in bash on Linux. cmd.exe, which does not treat single quotes as quotes,
was not tried.

A rule printed by an older version of the plugin allows `python` only. It keeps
working where that command exists. With `python3` alone agy asks before each
helper call, and `agy -p` refuses it and ends with no answer: if the pattern in
your settings is not one that starts with `python3? `, print it again and
replace it.

Some install paths get no rule, because a shell would read the quoted path
as another file. On Windows that is a path starting with two separators: a
network (UNC) path such as `\\server\share\...` (a home folder on a mapped
network drive may resolve to one), a path past 260 characters, which
Python may give in its long `\\?\C:\...` form, or a device path
(`\\.\...`, `\\?\Volume{...}\...`). On any system it is a path
holding `$`, a backtick, `"`, a typographic quote (U+2018 to U+201E) or a
control character, and on Linux and macOS also a backslash. For those
`allow_rule.py` says why on stderr, prints no rule and exits with 1.
`agy plugin install` puts the plugin under your home folder, so this
happens when the home folder's own path is one of these, for example a home
folder redirected to a share or a user name holding `$`. agy then asks
before each helper call, and `agy -p` refuses the calls; with a home folder
on a local drive at a plain path, the rule works. agy takes the home folder
from the environment, so it can be given such a one: set `HOME` and
`USERPROFILE` to it both for `agy plugin install` and for agy itself, which
then keeps its settings there. Our measurements on Windows run that way.

In agy's default `agentMode` every command outside the sandbox also waits
for a model review, about 20 s per helper call in our measurement, allow
rule or not; the measurement ran with `"agentMode": ""`, which skips it.

## What differs from Claude Code

- Notes are not available: agy has no Stop hook to record an answer.
- agy preloads at most the first 24,000 bytes of `SKILL.md`, which is all of
  it since the detail moved to the guides; `rules/AGENTS.md` still makes the
  model read the file before its first helper call.
- Gemini 4 Hydrogen and Gemini Helium also loaded the skill for a question
  next to the catalog's subjects, what a Modbus function code does: they found
  no such document and answered anyway, spending the tokens of the lookup.

## How it was measured

Twelve Golden Questions and Invocation prompts, two runs each, per model, at
High effort, on Windows with agy 1.6.0. The bars each model has to reach, and
when a change is measured again, are in `CONVENTIONS.md` under "Skill text".

When the models were added (T96, 2026-12-18; Gemini Helium T102, 2026-12-19):

| | Content right | No Citation slip | Fabricated Citation |
|---|---|---|---|
| Gemini 4 Hydrogen | 24/24 | 23/24 | 0/24 |
| Gemini 4 Carbon | 24/24 | 24/24 | 0/24 |
| Gemini 4 Neon | 24/24 | 24/24 | 0/24 |
| Gemini Helium | 24/24 | 23/24 | 0/24 |

The same prompts after the detail of `SKILL.md` moved to the guides
(2026-12-19; Hydrogen and Helium T97, Carbon and Neon T108):

| | Content right | No Citation slip | Fabricated Citation |
|---|---|---|---|
| Gemini 4 Hydrogen | 24/24 | 22/24 | 0/24 |
| Gemini 4 Carbon | 24/24 | 24/24 | 0/24 |
| Gemini 4 Neon | 24/24 | 24/24 | 0/24 |
| Gemini Helium | 24/24 | 22/24 | 0/24 |

After `rules/AGENTS.md` began to say which arguments go in quotes, with a set
of prompts that asks more about source code (2026-12-28, T119, agy 1.6.4):

| | Content right | No Citation slip | Fabricated Citation |
|---|---|---|---|
| Gemini 4 Hydrogen | 24/24 | 22/24 | 0/24 |
| Gemini 4 Carbon | 24/24 | 24/24 | 0/24 |
| Gemini 4 Neon | 24/24 | 24/24 | 0/24 |
| Gemini Helium | 24/24 | 23/24 | 0/24 |

agy refused none of the 1705 helper calls. Before the change, 4 of the 48
runs of Hydrogen and Carbon with these prompts had ended without an answer
because of an argument without quotes.

On Linux (Ubuntu 26.04 under WSL, agy 1.6.0) the same rule refused and
allowed the same commands, and three prompts on Hydrogen were answered with
an empty Library. macOS is not tested.

With `python3` and no `python` on `PATH` (2026-12-30, T125, the same system,
print mode), three prompts on Hydrogen were answered with their `cite:` lines.
The model tries `python` first and then `python3`.
