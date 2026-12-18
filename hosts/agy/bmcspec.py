"""The bmc-spec helper as agy runs it: the shared launcher, told where the
agy adapter keeps the third-party packages."""

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import paths  # noqa: E402

if __name__ == "__main__":
    paths.export()
    launcher = paths.PLUGIN_ROOT / "skills" / "bmc-spec" / "scripts" / "bmcspec.py"
    runpy.run_path(str(launcher), run_name="__main__")
