"""Codex SessionStart hook: install the packages, write the launcher, and
print what the model needs on top of `SKILL.md`.

Codex gives a hook's stdout to the model, so the installer's messages go to
stderr. A failure never disturbs the session: the hook exits 0 and prints its
text all the same. `hooks.json` passes the name of the interpreter that runs
it (`python` or `python3`), which the text then uses.
"""

import contextlib
import os
import runpy
import secrets
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import launcher  # noqa: E402
import paths  # noqa: E402


def install():
    """Run the shared installer. It never raises here."""
    installer = paths.PLUGIN_ROOT / "hooks" / "install_deps.py"
    with contextlib.redirect_stdout(sys.stderr):
        try:
            runpy.run_path(str(installer))["main"]()
        except (Exception, SystemExit):
            traceback.print_exc()


def write_launcher(data):
    """Put the launcher for this copy of the plugin into `data`, in one step:
    another session may be starting it."""
    text = (HERE / "launcher.py").read_text(encoding="utf-8")
    text = text.replace(
        'PLUGIN_ROOT = ""', f"PLUGIN_ROOT = {ascii(str(paths.PLUGIN_ROOT))}", 1
    )
    target = data / paths.LAUNCHER
    if target.is_file() and target.read_bytes() == text.encode():
        return target
    data.mkdir(parents=True, exist_ok=True)
    tmp = data / f"{paths.LAUNCHER}.tmp-{os.getpid()}-{secrets.token_hex(4)}"
    try:
        tmp.write_bytes(text.encode())
        replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def replace(tmp, target):
    """`os.replace`, tried again for half a second: Windows refuses it while
    another process reads the target."""
    for _ in range(5):
        try:
            return os.replace(tmp, target)
        except PermissionError:
            time.sleep(0.1)
    return os.replace(tmp, target)


def context(data, python):
    """The text for the model."""
    text = (HERE / "context.md").read_text(encoding="utf-8")
    for name, value in (
        ("@PYTHON@", python),
        ("@HELPER@", paths.spelled(data / paths.LAUNCHER)),
        ("@PLUGIN@", paths.spelled(paths.PLUGIN_ROOT)),
    ):
        text = text.replace(name, value)
    return text


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    data = paths.data_dir()
    if data is None:
        print(
            "bmc-toolkit: PLUGIN_DATA is not set and this is not a copy "
            "Codex installed; nothing done",
            file=sys.stderr,
        )
        return 0
    launcher.export(data)
    install()
    print(context(data, argv[0] if argv else "python"), end="")
    try:
        write_launcher(data)
    except OSError as error:
        print(
            f"- The plugin's hook could not write that helper ({error}). "
            "If the helper does not run, tell the user."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
