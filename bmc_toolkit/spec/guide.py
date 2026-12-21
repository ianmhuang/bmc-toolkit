"""Guides: the parts of the skill's text a Session reads only when it needs them.

``skills/bmc-spec/SKILL.md`` is loaded whole on every use and keeps the
answering rules; each ``skills/bmc-spec/guides/<name>.md`` holds the detail of
one kind of work. ``guide NAME`` prints one, because the skill's permission
covers helper calls and not reading a file of the plugin. The first line of a
guide, ``# <title>``, is its line in the list. Needs no Library, no network and
no third-party package.
"""

from pathlib import Path

GUIDES_DIR = Path(__file__).resolve().parents[2] / "skills" / "bmc-spec" / "guides"
EXIT_OK, EXIT_ACTION = 0, 2


def names() -> list[str]:
    return sorted(path.stem for path in GUIDES_DIR.glob("*.md"))


def read(name: str) -> str:
    return (GUIDES_DIR / f"{name}.md").read_text("utf-8")


def title(name: str) -> str:
    return read(name).partition("\n")[0].removeprefix("# ")


def add_parsers(sub) -> None:
    p = sub.add_parser("guide", help="print one of the skill's guides; no name lists")
    p.add_argument("name", nargs="?", help=" | ".join(names()))


def cmd_guide(args) -> int:
    known = names()
    if not known:
        print(f"no guides found in {GUIDES_DIR}")
        return EXIT_ACTION
    if args.name is None:
        for name in known:
            print(f"{name}\t{title(name)}")
        return EXIT_OK
    name = args.name.lower()
    if name not in known:
        print(f"unknown guide '{args.name}'; it is one of {', '.join(known)}")
        return EXIT_ACTION
    print(read(name), end="")
    return EXIT_OK


COMMANDS = {"guide": cmd_guide}
