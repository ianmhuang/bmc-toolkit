"""Codex SessionStart hook: write the launcher, install the packages, and
print what the model needs on top of `SKILL.md`.

Codex gives a hook's stdout to the model, so the installer's messages go to
stderr. A failure never disturbs the session: the hook exits 0 and prints its
text all the same. `hooks.json` passes the name of the interpreter that runs
it (`python` or `python3`), which the text then uses.

Codex stops a hook after 600 seconds and drops all it printed, so the hook
does not wait for a slow install to end: that goes on in a process of its own.
"""

import contextlib
import os
import secrets
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import launcher  # noqa: E402
import paths  # noqa: E402

# An install takes about 20 seconds.
WAIT_SECONDS = 120

STILL_INSTALLING = """\
- The packages the helper needs are still being installed. When it says that
  one is missing, tell the user that and to ask again in some minutes. Do not
  run `pip`.
"""


def install(data):
    """Run the shared installer in a process that may outlive this one. False
    when it was still running after WAIT_SECONDS. It never raises here."""
    try:
        data.mkdir(parents=True, exist_ok=True)
        clear_old_logs(data)
        # A file, because Codex waits until nobody holds the hook's own output.
        log = data / f"install-{os.getpid()}-{secrets.token_hex(4)}.log"
        try:
            output = log.open("wb")
        except OSError as error:
            print(f"bmc-toolkit: no log of the install ({error})", file=sys.stderr)
            return run_installer(data, subprocess.DEVNULL)
        ended = True
        try:
            # opened twice: the installer may go on writing at its own place
            with output, log.open("rb") as printed:
                ended = run_installer(data, output)
                sys.stderr.flush()
                sys.stderr.buffer.write(printed.read())
                sys.stderr.buffer.flush()
        finally:
            if ended:
                log.unlink(missing_ok=True)
        return ended
    except Exception:
        traceback.print_exc()
        return True


def clear_old_logs(data):
    """A log of the last day stays: its install may still run, or have failed
    after the hook ended, and then the log alone says why."""
    for log in data.glob("install-*.log"):
        with contextlib.suppress(OSError):
            if log.stat().st_mtime < time.time() - 24 * 3600:
                log.unlink()


def run_installer(data, output):
    """True when the installer ended in time, whatever came of it. It runs in
    the data folder: in the user's own, Python would import a `pip.py` lying
    there, and Windows would not let the user delete the folder."""
    # a relative folder the user set counts from the user's own
    packages = os.path.abspath(os.environ["BMC_TOOLKIT_DATA"])
    if os.name == "nt":
        # a console of its own, without a window: Ctrl+C does not reach it
        apart = {"creationflags": subprocess.CREATE_NO_WINDOW}
    else:
        apart = {"start_new_session": True}
    installer = subprocess.Popen(
        [sys.executable, str(paths.PLUGIN_ROOT / "hooks" / "install_deps.py")],
        cwd=data,
        env={**os.environ, "BMC_TOOLKIT_DATA": packages},
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=output,
        **apart,
    )
    try:
        installer.wait(timeout=WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        return False
    return True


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
    not_written = None
    try:
        write_launcher(data)
    except OSError as error:
        not_written = error
    ended = install(data)
    print(context(data, argv[0] if argv else "python"), end="")
    if not_written:
        print(
            f"- The plugin's hook could not write that helper ({not_written}). "
            "If the helper does not run, tell the user."
        )
    if not ended:
        print(STILL_INSTALLING, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
