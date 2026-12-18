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
# single-quoted text. Outside quotes, nothing a shell acts on. Inside double
# quotes no `$`, no backtick, and no backslash before a quote (PowerShell does
# not read it as an escape, so `"a\" ; b"` would end the string). Printable
# ASCII only, since PowerShell takes curly quotes as quotes.
BARE = r"[!*+\-./0-9:=?A-Z\[\]\\\^_a-z~]"
DOUBLE = r'"(?:[\x20!#%-\[\]-_a-~]|\\[\x20!#%-_a-~])*"'
SINGLE = r"'[\x20-&(-~]*'"


def pattern(launcher, windows):
    """The regex for `launcher`, an absolute path. A Windows path is matched
    with either separator, a POSIX one with `/` only."""
    parts = [p for p in re.split(r"[\\/]", str(launcher)) if p]
    if windows:
        path = r"[\\/]".join(re.escape(p) for p in parts)
    else:
        path = "/" + "/".join(re.escape(p) for p in parts)
    return rf'python (?:"{path}"|{path})(?: +(?:{BARE}|{DOUBLE}|{SINGLE})+)* *'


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
