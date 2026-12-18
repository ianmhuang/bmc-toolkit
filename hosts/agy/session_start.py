"""agy SessionStart hook: install the third-party packages.

Runs the shared ``hooks/install_deps.py``. agy reads a hook's stdout as one
JSON object, so the installer's messages go to stderr and stdout gets ``{}``.
Always exits 0: a failed install must not disturb the session.
"""

import contextlib
import runpy
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import paths  # noqa: E402


def main() -> int:
    paths.export()
    installer = paths.PLUGIN_ROOT / "hooks" / "install_deps.py"
    with contextlib.redirect_stdout(sys.stderr):
        try:
            runpy.run_path(str(installer))["main"]()
        except Exception:
            traceback.print_exc()
    print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
