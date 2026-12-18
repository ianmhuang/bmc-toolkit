"""Where the agy adapter keeps the third-party packages.

agy gives ``PLUGIN_DATA`` to hooks but not to the commands the model runs, so
the hook and the launcher both work the folder out from here. It is outside
the Library because Windows and WSL may share a Library, and compiled
packages fit one operating system and one Python version only.
"""

import os
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
ENV_DATA = "BMC_TOOLKIT_DATA"


def data_dir() -> Path:
    tag = f"{sys.platform}-py{sys.version_info.major}.{sys.version_info.minor}"
    return Path.home() / ".bmc-toolkit" / "agy" / tag


def export() -> None:
    """Name the folder for the shared parts, unless the user already did.
    An empty value counts as unset, as it does in the shared parts."""
    if not os.environ.get(ENV_DATA):
        os.environ[ENV_DATA] = str(data_dir())
