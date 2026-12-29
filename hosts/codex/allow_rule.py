"""Print the Codex rule that lets the helper run outside the sandbox.

The helper needs the network and the Library, which Codex's sandbox blocks.
The rule this prints allows the launcher in the plugin's data folder, started
with `python` or `python3`, and no other file. That folder has no version in
its path, so the rule stays valid after a plugin update.

    python <installed copy>/hosts/codex/allow_rule.py

prints the rule; put it in a file `rules/<name>.rules` of Codex's home folder
(`~/.codex`) and restart Codex. The output is ASCII whatever the path holds,
since shells write a redirected file in different encodings.

A path that a shell would read as another file even in double quotes gets no
rule: a network path on Windows, or one holding `$`, a backtick, `"`, a
typographic quote (U+2018 to U+201E), a control character, or on Linux and
macOS a backslash. It then says why on stderr and exits with 1.
"""

import re
import sys

import paths

UNSAFE = r'[\\$`"\u2018-\u201e\x00-\x1f\x7f-\x9f]'


def why_not(path, windows):
    """Why `path`, written with `/`, cannot be in a rule, or None."""
    # A control character would break the one-line message.
    shown = re.sub(r"[\x00-\x1f\x7f-\x9f]", lambda m: f"<U+{ord(m.group()):04X}>", path)
    if not re.match(r"[A-Za-z]:/" if windows else "/", path):
        wanted = "a local path with a drive letter" if windows else "an absolute path"
        return f"{shown} is not {wanted}"
    found = re.search(UNSAFE, path)
    if found:
        return (
            f"{shown} holds U+{ord(found.group()):04X}, which a shell reads "
            "inside double quotes"
        )
    return None


def quoted(text):
    """A string literal in ASCII, for Codex's rule language (Starlark)."""
    return '"' + "".join(map(escaped, text)) + '"'


def escaped(char):
    code = ord(char)
    if char in '"\\':
        return "\\" + char
    if 0x20 <= code < 0x7F:
        return char
    return f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


def rule(path, windows):
    """The rule for the launcher at `path`. ValueError when there is none."""
    reason = why_not(path, windows)
    if reason:
        raise ValueError(reason)
    return (
        "prefix_rule(\n"
        f'    pattern = [["python", "python3"], {quoted(path)}],\n'
        '    decision = "allow",\n'
        '    justification = "bmc-toolkit helper: needs the network and the '
        'Library",\n'
        ")\n"
    )


def print_rule(path, windows):
    """Print the rule for `path` and return 0, or say on stderr why there is
    none and return 1."""
    try:
        text = rule(path, windows)
    except ValueError as error:
        print(
            f"No rule printed: {error}. Without a rule Codex asks before each "
            "helper call, and codex exec refuses it.",
            file=sys.stderr,
        )
        return 1
    print(text, end="")
    return 0


def main(argv):
    if argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    data = paths.data_dir()
    if data is None:
        print(
            "No rule printed: run the installed copy, below plugins/cache in "
            "Codex's home folder.",
            file=sys.stderr,
        )
        return 1
    launcher = data / paths.LAUNCHER
    if not launcher.is_file():
        print(
            "The launcher is not there yet: start a Codex session with the "
            "plugin's hook trusted.",
            file=sys.stderr,
        )
    return print_rule(paths.spelled(launcher), sys.platform == "win32")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
