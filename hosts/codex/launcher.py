"""The bmc-spec helper as Codex runs it.

This is the template. The SessionStart hook writes it to the plugin's data
folder as `bmcspec.py`, with PLUGIN_ROOT filled in: the installed copy's path
holds the version and is gone after an update, while the user's permission
rule needs a path that stays.
"""

import os
import runpy
import sys
from pathlib import Path

PLUGIN_ROOT = ""


def packages_dir(data):
    """Compiled packages fit one operating system and Python version only."""
    tag = f"{sys.platform}-py{sys.version_info.major}.{sys.version_info.minor}"
    return Path(data) / tag


def export(data):
    """Name the packages' folder for the shared parts, unless the user already
    did. An empty value counts as unset, as it does in the shared parts."""
    if not os.environ.get("BMC_TOOLKIT_DATA"):
        os.environ["BMC_TOOLKIT_DATA"] = str(packages_dir(data))


def main():
    helper = Path(PLUGIN_ROOT) / "skills" / "bmc-spec" / "scripts" / "bmcspec.py"
    if not helper.is_file():
        print(
            "bmc-toolkit was updated or removed, so nothing can be looked up. "
            "Tell the user, in place of an answer from memory or the web: open "
            "/hooks in Codex, trust the SessionStart hook of bmc-toolkit again, "
            "then start a new session.",
            file=sys.stderr,
        )
        return 2
    export(Path(__file__).resolve().parent)
    runpy.run_path(str(helper), run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
