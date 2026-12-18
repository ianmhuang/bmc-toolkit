"""Print the agy permission rule that lets the helper run.

The helper needs the network and the Library, which agy's terminal sandbox
blocks, and in print mode agy refuses any command no rule allows. The rule
this prints allows one call of this plugin's launcher, by its absolute path,
and nothing else: no second command after `;`, `&&`, `|` or a line break, no
redirection, no `$(...)` or backtick, no other script of the same name.

    python <plugin>/hosts/agy/allow_rule.py

prints one JSON string; put it in `permissions.allow` of agy's
`settings.json`. Run it from the installed copy: the rule names the launcher
beside this file. The pattern is RE2 (agy's syntax): no look-around.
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


def pattern(launcher, windows):
    """The regex for `launcher`, an absolute path. Quoted, a Windows path is
    matched with either separator, a POSIX one with `/` only. Without quotes
    only with `/`, and only when the path holds no space or other character
    a shell would split or read."""
    parts = [p for p in re.split(r"[\\/]", str(launcher)) if p]
    slashed = "/".join(re.escape(p) for p in parts)
    if windows:
        path = r"[\\/]".join(re.escape(p) for p in parts)
    else:
        path = slashed = "/" + slashed
    forms = f'"{path}"'
    if re.fullmatch(UNQUOTED, "/".join(parts)):
        forms = f'(?:"{path}"|{slashed})'
    return rf"python {forms}(?: +(?:{BARE}|{DOUBLE}|{SINGLE})+)* *"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    launcher = Path(__file__).resolve().with_name("bmcspec.py")
    print(json.dumps(f"command(regex:{pattern(launcher, os.name == 'nt')})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
