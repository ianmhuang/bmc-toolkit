"""Print the agy permission rule that lets the helper run.

The helper needs the network and the Library, which agy's terminal sandbox
blocks, and in print mode agy refuses any command no rule allows. The rule
this prints allows one call of this plugin's launcher, by its absolute path,
with `python` or `python3`, and nothing else: no second command after `;`,
`&&`, `|` or a line break, no redirection, no `$(...)` or backtick, no other
script of the same name.

    python <plugin>/hosts/agy/allow_rule.py

prints one JSON string; put it in `permissions.allow` of agy's
`settings.json`. Run it from the installed copy: the rule names the launcher
beside this file. The pattern is RE2 (agy's syntax): no look-around.

Some install paths get no rule, because a shell would read the quoted path
as another file: on Windows one that starts with two separators, a network
(UNC) path (a mapped drive may resolve to one), a local path in its long
`\\\\?\\` form or a device path (`\\\\.\\`); and a path holding `$`, a
backtick, `"`, a typographic quote (U+2018 to U+201E) or a control
character, or on Linux and macOS a backslash. A path that is not absolute
gets none either. For those it says why on stderr and exits with 1. agy
installs the plugin under the home folder, so such a home folder means no
rule: agy then asks before each helper call, and `agy -p` refuses it.
"""

import json
import os
import re
import sys
from pathlib import Path

# One argument: a run of plain characters, double-quoted text or
# single-quoted text. Outside quotes, nothing a shell acts on, and a
# backslash only before a plain character: in sh and bash `\'` or `\"` is a
# quote character, not the start of a string, so `a\' ; b #'` would run `b`.
# Inside double quotes no `$`, no backtick, and no backslash before a quote
# (PowerShell does not read it as an escape, so `"a\" ; b"` would end the
# string). Printable ASCII only, since PowerShell takes curly quotes as
# quotes. The same rule holds for PowerShell and for sh and bash.
PLAIN = r"[!*+\-./0-9:=?A-Z\[\]\^_a-z~]"
BARE = rf"(?:\\*{PLAIN})"
DOUBLE = r'"(?:[\x20!#%-\[\]-_a-~]|\\[\x20!#%-_a-~])*"'
SINGLE = r"'[\x20-&(-~]*'"
# A launcher path that every shell takes as the same single word without
# quotes. Not a backslash: sh and bash (Git Bash on Windows) drop it, so
# `C:\Users\x\...` would name another file. Unquoted, a Windows path is
# accepted with `/` only; quoted, with either separator.
UNQUOTED = r"[A-Za-z0-9._\-/:~+]+"
# Characters a shell reads inside double quotes: `$` and the backtick in
# every shell, `"` ends the string, PowerShell takes U+2018 to U+201E as
# quotes, and a control character can end the command line. In sh and bash
# a backslash inside double quotes escapes `\`, `$`, a backtick and `"`; on
# Windows it is the separator and is matched as either one.
IN_QUOTES = r'[$`"\u2018-\u201e\x00-\x1f\x7f-\x9f]'


def check(launcher, windows):
    """Raise ValueError when the quoted `launcher` would name another file
    in some shell, so that no rule can allow it and nothing else."""
    text = str(launcher)
    # A control character would break the one-line message.
    shown = re.sub(r"[\x00-\x1f\x7f-\x9f]", lambda m: f"<U+{ord(m.group()):04X}>", text)
    if windows and re.match(r"[\\/]{2}[?][\\/][A-Za-z]:", text):
        raise ValueError(
            f"{shown} is a local path in its long form (\\\\?\\), which "
            "Python may give for a path past 260 characters; sh and "
            "bash read a quoted \\\\ as \\, another file"
        )
    if windows and re.match(r"[\\/]{2}[?.][\\/](?!(?i:UNC)[\\/])", text):
        raise ValueError(
            f"{shown} is a device path (\\\\.\\ or \\\\?\\ before a device or "
            "volume name); sh and bash read a quoted \\\\ as \\, another file"
        )
    if windows and re.match(r"[\\/]{2}", text):
        raise ValueError(
            f"{shown} is a network (UNC) path; sh and bash read a quoted "
            "\\\\server as \\server, another file"
        )
    if windows and not re.match(r"[A-Za-z]:[\\/]", text):
        raise ValueError(f"{shown} is not an absolute path with a drive letter")
    if not windows and not text.startswith("/"):
        raise ValueError(f"{shown} is not an absolute path")
    unsafe = IN_QUOTES if windows else IN_QUOTES[:-1] + "\\\\]"
    found = re.search(unsafe, text)
    if found:
        char = found.group()
        raise ValueError(
            f"{shown} holds U+{ord(char):04X} ({char!r}), which a shell "
            "reads inside double quotes"
        )


def escape(part):
    """`re.escape`, with a space as `\\x20`: RE2, Go and JavaScript all take
    that, not all take `\\ `."""
    return re.escape(part).replace("\\ ", r"\x20")


def pattern(launcher, windows):
    """The regex for `launcher`, an absolute path. Quoted, a Windows path is
    matched with either separator, a POSIX one with `/` only. Without quotes
    only with `/`, and only when the path holds no space or other character
    a shell would split or read. The program is `python` or `python3`: Debian
    and Ubuntu come with `python3` only. Raises ValueError for a path `check`
    refuses."""
    check(launcher, windows)
    parts = [p for p in re.split(r"[\\/]", str(launcher)) if p]
    slashed = "/".join(escape(p) for p in parts)
    if windows:
        path = r"[\\/]".join(escape(p) for p in parts)
    else:
        path = slashed = "/" + slashed
    forms = f'"{path}"'
    if re.fullmatch(UNQUOTED, "/".join(parts)):
        forms = f'(?:"{path}"|{slashed})'
    return rf"python3? {forms}(?: +(?:{BARE}|{DOUBLE}|{SINGLE})+)* *"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    launcher = Path(__file__).resolve().with_name("bmcspec.py")
    return print_rule(launcher, os.name == "nt")


def print_rule(launcher, windows):
    """Print the rule for `launcher` and return 0, or say on stderr why
    there is none and return 1."""
    try:
        rule = pattern(launcher, windows)
    except ValueError as error:
        print(
            f"No rule printed: {error}. The rule needs the plugin at a "
            "short, plain path on a local drive. agy installs it under your "
            "home folder, so the path of the installed copy starts with "
            "that folder's; without a rule agy asks before each helper "
            "call, and agy -p refuses it.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(f"command(regex:{rule})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
