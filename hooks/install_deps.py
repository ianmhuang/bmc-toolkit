"""SessionStart hook: install third-party packages once per requirements change.

Claude Code replaces the plugin directory on every update but keeps
``$CLAUDE_PLUGIN_DATA``. Packages go to ``$CLAUDE_PLUGIN_DATA/site-packages``
and a marker file records the hash of the requirements that produced them, so
the hook is a no-op on every session where nothing changed. Without
``$CLAUDE_PLUGIN_DATA`` (a development checkout) the hook does nothing and
says so; install with ``pip install -r requirements.txt`` by hand.
``$BMC_TOOLKIT_DATA``, which a Host Adapter sets (``hosts/README.md``), is
used instead of ``$CLAUDE_PLUGIN_DATA`` when it is set.

Debian and Ubuntu ship Python without ``pip``. There the hook fetches the one
pip wheel named below, compares its SHA-256, runs pip from it and removes it:
the user installs nothing by hand, and no pip is left on the machine.

Two Sessions starting at once must not corrupt one another's install: pip
writes into ``site-packages.tmp-<pid>-<token>``, the marker is written
there, and the directory is renamed into place in one step. When another
Session's install landed first with the same marker, ours is discarded.

Always exits 0: a failed install must not block the session, the launcher
reports the missing package when a command actually needs it.
"""

import hashlib
import importlib.util
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = PLUGIN_ROOT / "requirements.txt"
MARKER_NAME = ".requirements.sha256"
TARGET_NAME = "site-packages"

# The pip for a Python that has none (MIT, https://github.com/pypa/pip). Both
# values are those https://pypi.org/pypi/pip/<version>/json gives for the
# wheel; raise them together, when PyPI lists a vulnerability for this version
# or a new Python needs a newer pip.
PIP_URL = (
    "https://files.pythonhosted.org/packages/81/58/"
    "267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/"
    "pip-26.3.1-py3-none-any.whl"
)
PIP_SHA256 = "5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb"
PIP_MAX_BYTES = 16 * 1024 * 1024  # the wheel has 2 MB


def marker_matches(target: Path, digest: str) -> bool:
    marker = target / MARKER_NAME
    try:
        return marker.read_text(encoding="utf-8").strip() == digest
    except OSError:
        return False


def has_pip() -> bool:
    return importlib.util.find_spec("pip") is not None


def fetch_pip(folder: Path) -> Path:
    """Download the pip wheel into ``folder``. ValueError when it is not the
    file whose SHA-256 is written above: it is then not even stored. OSError
    when it cannot be downloaded."""
    # imported here: every session starts this hook, few need these
    import http.client
    import urllib.request

    try:
        with urllib.request.urlopen(PIP_URL, timeout=30) as reply:
            data = reply.read(PIP_MAX_BYTES)
    except http.client.HTTPException as exc:
        raise OSError(f"{type(exc).__name__}: {exc}") from exc
    if hashlib.sha256(data).hexdigest() != PIP_SHA256:
        raise ValueError("its SHA-256 is not the expected one, so it was not run")
    wheel = folder / PIP_URL.rsplit("/", 1)[1]
    wheel.write_bytes(data)
    return wheel


def remove_wheel(wheel: Path) -> None:
    """Remove the fetched pip. On Windows a scanner may hold a file that was
    just read for a moment: try for two seconds, then raise the OSError."""
    for wait in (0.1, 0.2, 0.4, 0.6, 0.7):
        try:
            return wheel.unlink()
        except OSError:
            time.sleep(wait)
    wheel.unlink()


def install(target: Path, digest: str) -> tuple[bool, str]:
    """Install into a temp directory beside ``target`` and rename it into
    place; (ok, message)."""
    tmp = target.with_name(f"{target.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    tmp.mkdir(parents=True)
    wheel = None
    try:
        if has_pip():
            pip = ["-m", "pip"]
        else:
            try:
                wheel = fetch_pip(tmp)
            except (OSError, ValueError) as exc:
                reason = " ".join(str(exc).split()) or type(exc).__name__
                return False, (
                    "bmc-toolkit: dependencies not installed: this Python has no "
                    f"`pip`, and fetching {PIP_URL} failed ({reason}); the next "
                    "session tries again"
                )
            pip = [str(wheel / "pip")]
        cmd = [
            sys.executable,
            *pip,
            "install",
            "--quiet",
            "--upgrade",
            "--target",
            str(tmp),
            "-r",
            str(REQUIREMENTS),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if result.returncode != 0 and wheel is not None:
            return False, (
                "bmc-toolkit: dependency install failed; the next session tries "
                "again\n" + result.stderr.strip()[-2000:]
            )
        if result.returncode != 0:
            return False, (
                "bmc-toolkit: dependency install failed; run by hand:\n  "
                + " ".join(cmd).replace(str(tmp), str(target))
                + "\n"
                + result.stderr.strip()[-2000:]
            )
        if wheel is not None:
            try:
                remove_wheel(wheel)
            except OSError as exc:
                return False, (
                    "bmc-toolkit: dependencies not installed: could not remove the "
                    f"fetched pip ({exc}); the next session tries again. If "
                    f"{tmp} is still there, delete it"
                )
        (tmp / MARKER_NAME).write_text(digest + "\n", encoding="utf-8", newline="")
        return publish(tmp, target, digest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def publish(tmp: Path, target: Path, digest: str) -> tuple[bool, str]:
    """Rename ``tmp`` to ``target``. An older install is moved aside first;
    if another Session's current install appears meanwhile, keep theirs."""
    if target.exists() and not marker_matches(target, digest):
        old = target.with_name(
            f"{target.name}.old-{os.getpid()}-{secrets.token_hex(4)}"
        )
        try:
            os.replace(target, old)
        except OSError:
            pass  # someone else moved or replaced it; decided below
        else:
            shutil.rmtree(old, ignore_errors=True)
    try:
        os.replace(tmp, target)
    except OSError:
        if marker_matches(target, digest):
            return True, f"bmc-toolkit: dependencies already installed into {target}"
        return False, f"bmc-toolkit: could not move {tmp} into {target}"
    return True, f"bmc-toolkit: dependencies installed into {target}"


def main() -> int:
    data_dir = os.environ.get("BMC_TOOLKIT_DATA") or os.environ.get(
        "CLAUDE_PLUGIN_DATA"
    )
    if not data_dir:
        print("bmc-toolkit: CLAUDE_PLUGIN_DATA not set; skipping dependency install")
        return 0
    if not REQUIREMENTS.is_file():
        return 0

    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    target = Path(data_dir) / TARGET_NAME
    if marker_matches(target, digest):
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    _, message = install(target, digest)
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
