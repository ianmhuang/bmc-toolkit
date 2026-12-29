"""Where the Codex adapter keeps what outlives a plugin update.

Codex installs the plugin into `plugins/cache/<marketplace>/<plugin>/<version>`
of its home folder and deletes the old version's folder on an update. The data
folder `plugins/data/<plugin>-<marketplace>` stays, so the launcher the model
runs and the third-party packages live there. Codex names the folder to hooks
only (`PLUGIN_DATA`); `allow_rule.py`, which the user runs, works it out from
where the installed copy is.
"""

import os
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = "bmcspec.py"


def data_dir():
    """The data folder, or None for a copy that Codex did not install."""
    named = os.environ.get("PLUGIN_DATA")
    if named:
        return Path(named).resolve()
    # the drive or root counts as a part, so a copy near it has too few
    if PLUGIN_ROOT.parts[-5:-3] != ("plugins", "cache"):
        return None
    marketplace, plugin = PLUGIN_ROOT.parts[-3:-1]
    return PLUGIN_ROOT.parents[3] / "data" / f"{plugin}-{marketplace}"


def spelled(path):
    """`path` as the hook's text and the rule write it. Codex compares a
    command with the rule as text, so both must use the same spelling. With
    `/` also on Windows: Git Bash drops an unquoted backslash."""
    return path.as_posix()
