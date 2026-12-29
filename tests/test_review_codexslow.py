"""Acceptance tests: the Codex hook and a slow first install (AC-1 to AC-5).

The hook is the command the Codex manifest's hooks file gives, started from an
installed copy (``plugins/cache/<marketplace>/<plugin>/<version>`` of a Codex
home in a temp folder) with ``PLUGIN_ROOT`` and ``PLUGIN_DATA`` set and both
outputs read through pipes to their end, as Codex reads them. The copy holds
the adapter's own files beside a stand-in installer and a stand-in helper.

Two things are not Codex's:

- A driver runs the hook's script in its own process (``runpy``, as
  ``python script args`` would) and watches ``subprocess.Popen`` there: it
  writes down every process the hook starts and every time limit the hook
  waits with, and for the slow install it cuts that limit to 1.5 seconds, so
  that the test does not take two minutes. A hook that waits another way is
  not cut short and is measured by the clock.
- The stand-in installer writes down its process id and what the data folder
  held when it started. Told to be slow, it goes on until the test lets it
  end, and only then "installs" (a marker file below ``site-packages``).
  Inside the hook's own process it does not block: there it could only stop
  the hook, and the test says at once that it is not a process of its own.

Nothing here needs Codex, the network or a Library.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODEX = ROOT / "hosts" / "codex"
HOST_TOML = CODEX / "host.toml"
SHARED_LAUNCHER = Path("skills") / "bmc-spec" / "scripts" / "bmcspec.py"
MARKETPLACE = PLUGIN = "bmc-toolkit"
INSTALLED = "review_installed"
DROPPED = (
    "PLUGIN_ROOT",
    "PLUGIN_DATA",
    "BMC_TOOLKIT_DATA",
    "CLAUDE_PLUGIN_ROOT",
    "CLAUDE_PLUGIN_DATA",
)
ALLOWED = 120  # seconds the hook may wait for the install (AC-2)
HOOK_TIMEOUT = ALLOWED + 20  # the test gives up on the hook after this
SAID = "REVIEW-INSTALLER-STDOUT"
SAID_ON_STDERR = "REVIEW-INSTALLER-STDERR"
SAID_LATE = "REVIEW-INSTALLER-RELEASED"

DRIVER = '''\
"""Runs a hook's script in this process, as `python script args` would, and
watches the processes it starts."""

import json
import os
import runpy
import subprocess
import sys

SHORT = float(os.environ.get("REVIEW_SHORT_WAIT") or 0)


def note(event):
    with open(os.environ["REVIEW_EVENTS"], "a", encoding="utf-8", newline="") as log:
        log.write(json.dumps(event) + "\\n")


class Watched(subprocess.Popen):
    def __init__(self, *given, **more):
        args = given[0] if given else more.get("args", ())
        words = [args] if isinstance(args, (str, bytes, os.PathLike)) else args
        note({"popen": [str(word) for word in words]})
        if os.environ.get("REVIEW_REFUSE"):
            raise OSError(2, "REVIEW-NO-SUCH-PROGRAM")
        super().__init__(*given, **more)

    def wait(self, timeout=None):
        if timeout is not None:
            note({"wait": timeout})
            if SHORT:
                timeout = min(timeout, SHORT)
        return super().wait(timeout=timeout)


note({"hook": os.getpid()})
os.environ["REVIEW_HOOK_PID"] = str(os.getpid())
subprocess.Popen = Watched
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
'''

INSTALLER = f'''\
"""Stand-in for the shared installer."""

import json
import os
import sys
import time


def note(event):
    with open(os.environ["REVIEW_SEEN"], "a", encoding="utf-8", newline="") as log:
        log.write(json.dumps(event) + "\\n")


def main():
    into = os.environ.get("BMC_TOOLKIT_DATA", "")
    data = os.environ.get("PLUGIN_DATA", "")
    present = sorted(os.listdir(data)) if os.path.isdir(data) else []
    note({{"installer": os.getpid(), "into": into, "present": present}})
    print("{SAID}", flush=True)
    sys.stderr.write("{SAID_ON_STDERR}\\n")
    sys.stderr.flush()
    how = os.environ.get("REVIEW_INSTALL", "")
    if how == "raise":
        raise RuntimeError("REVIEW-INSTALLER-RAISED")
    if how == "exit":
        sys.exit(3)
    if how == "slow" and str(os.getpid()) != os.environ.get("REVIEW_HOOK_PID"):
        # inside the hook's own process this could only block the hook
        end = time.monotonic() + {ALLOWED + 30}
        while not os.path.exists(os.environ["REVIEW_RELEASE"]):
            if time.monotonic() > end:
                sys.exit("REVIEW-INSTALLER-GAVE-UP")
            time.sleep(0.05)
        print("{SAID_LATE}", flush=True)
    packages = os.path.join(into, "site-packages")
    os.makedirs(packages, exist_ok=True)
    with open(os.path.join(packages, "{INSTALLED}"), "w", encoding="utf-8"):
        pass
    note({{"ended": os.getpid()}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

# Stand-in for skills/bmc-spec/scripts/bmcspec.py: says where it looks for
# the packages.
HELPER = """\
import json
import os

print(json.dumps({"data": os.environ.get("BMC_TOOLKIT_DATA", "")}))
"""


def adapter_was_removed():
    """True in a tree that had the adapter and lost its files (the copy the
    removal checks make): the documents still name it. On a tree that never
    had it, the tests run and fail."""
    if HOST_TOML.is_file():
        return False
    readme = ROOT / "README.md"
    return readme.is_file() and "(hosts/codex/README.md)" in readme.read_text(
        encoding="utf-8"
    )


if adapter_was_removed():
    pytest.skip("the Codex adapter is not in this tree", allow_module_level=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def lines_of(path):
    """The events written to `path` so far; a line still being written is
    left for the next look."""
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    return [
        json.loads(line)
        for line in text.splitlines(keepends=True)
        if line.endswith("\n")
    ]


def wait_for(condition, what):
    end = time.monotonic() + 60
    while not condition():
        assert time.monotonic() < end, f"waited 60 seconds for {what}"
        time.sleep(0.05)


def data_of(codex_home):
    """The data folder Codex names to the plugin's hooks."""
    return codex_home / "plugins" / "data" / f"{PLUGIN}-{MARKETPLACE}"


def installed(codex_home):
    """The plugin as Codex keeps an installed copy. The adapter's files are
    the repository's; the installer and the helper are stand-ins."""
    root = codex_home / "plugins" / "cache" / MARKETPLACE / PLUGIN / "1.0.0"
    files = tomllib.loads(HOST_TOML.read_text(encoding="utf-8"))["files"]
    for name in files:
        if name.startswith("tests/"):
            continue
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    write(root / SHARED_LAUNCHER, HELPER)
    write(root / "skills" / "bmc-spec" / "SKILL.md", "# stand-in\n")
    write(root / "hooks" / "install_deps.py", INSTALLER)
    write(root / "requirements.txt", "")
    return root


def hook_command(root):
    """(interpreter name, script, arguments) of the SessionStart hook of the
    plugin at `root`: the first side of the `||` in its command."""
    manifest = read_json(root / ".codex-plugin" / "plugin.json")
    hooks = read_json(root / manifest["hooks"])["hooks"]
    (group,) = hooks["SessionStart"]
    (handler,) = group["hooks"]
    name, script, *args = shlex.split(handler["command"].split("||")[0])

    def filled(word):
        return re.sub(r"\$\{[A-Z_]*ROOT\}", lambda _: str(root), word)

    return name, Path(filled(script)), [filled(arg) for arg in args]


def clean_env(**extra):
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in DROPPED and not key.startswith(("PIP_", "REVIEW_"))
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update({key: str(value) for key, value in extra.items()})
    return env


class Session:
    """What one session start gave and what it left behind."""

    def __init__(self, done, seconds, events, seen):
        self.returncode = done.returncode
        self.stdout = done.stdout.decode("utf-8")  # the bytes the model gets
        self.stderr = done.stderr.decode("utf-8", errors="replace")
        self.seconds = seconds
        self.events = lines_of(events)
        self.seen_file = seen

    def seen(self):
        """What the stand-in installer wrote down, up to now."""
        return lines_of(self.seen_file)

    def install(self):
        """The one start of the stand-in installer."""
        (started,) = [event for event in self.seen() if "installer" in event]
        return started

    def hook_pid(self):
        (pid,) = [event["hook"] for event in self.events if "hook" in event]
        return pid

    def started(self):
        """The command line of every process the hook started."""
        return [event["popen"] for event in self.events if "popen" in event]

    def limits(self):
        """Every time limit the hook waited for a process with."""
        return [event["wait"] for event in self.events if "wait" in event]


def start(root, data, tmp, **extra):
    """One session start: the hook, with the variables Codex gives it, in the
    user's folder, its outputs read to their end."""
    _, script, args = hook_command(root)
    notes = tmp / "review notes"
    notes.mkdir(exist_ok=True)
    number = len(list(notes.glob("hook-*.jsonl")))
    events = notes / f"hook-{number}.jsonl"
    seen = notes / f"installer-{number}.jsonl"
    events.touch()
    driver = notes / "driver.py"
    if not driver.is_file():
        write(driver, DRIVER)
    project = tmp / "project"
    project.mkdir(exist_ok=True)
    env = clean_env(
        PLUGIN_ROOT=root,
        PLUGIN_DATA=data,
        REVIEW_EVENTS=events,
        REVIEW_SEEN=seen,
        **extra,
    )
    began = time.monotonic()
    # ends when nobody holds the two pipes any more, as Codex waits
    done = subprocess.run(
        [sys.executable, str(driver), str(script), *args],
        cwd=project,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=HOOK_TIMEOUT,
    )
    return Session(done, time.monotonic() - began, events, seen)


CALL = re.compile(r'\b(python3?) +(?:"([^"\n`]+\.py)"|([^\s"`]+\.py))(?=[\s`])')


def launcher_in(text):
    """The launcher of the one helper command that the hook's text gives."""
    calls = {found[2] or found[3] for found in CALL.finditer(text)}
    assert len(calls) == 1, (calls, text)
    return Path(calls.pop())


def is_the_usual_text(text):
    """True when `text` is `context.md` with its placeholders filled in, each
    with one value, and not a byte more."""
    pattern = re.escape((CODEX / "context.md").read_text(encoding="utf-8"))
    for name in ("PYTHON", "HELPER", "PLUGIN"):
        mark = re.escape(f"@{name}@")
        value = r'(?P<%s>[^\n`"]+?)' % name
        pattern = pattern.replace(mark, value, 1).replace(mark, f"(?P={name})")
    return re.fullmatch(pattern, text) is not None


def files_holding(folder, mark):
    found = []
    for path in sorted(folder.rglob("*")):
        try:
            if path.is_file() and mark.encode() in path.read_bytes():
                found.append(path)
        except OSError:
            continue  # gone or locked between the listing and the reading
    return found


@pytest.fixture
def home(tmp_path):
    """A Codex home folder; its name holds a space."""
    folder = tmp_path / "codex home"
    folder.mkdir()
    return folder


# ------------------------------------------------------------------ AC-1


def test_the_launcher_is_written_before_the_install_starts(home, tmp_path):
    data = data_of(home)
    assert not data.exists()
    done = start(installed(home), data, tmp_path)
    assert done.returncode == 0, done.stderr
    launcher = launcher_in(done.stdout)
    assert launcher.is_file()
    assert launcher.resolve().parent == data.resolve()
    # what the data folder held when the installer began
    assert launcher.name in done.install()["present"], done.install()


# ------------------------------------------------------- AC-2, AC-3, AC-4


def test_an_install_that_ends_in_time_ran_in_a_process_of_its_own(home, tmp_path):
    data = data_of(home)
    done = start(installed(home), data, tmp_path)
    assert done.returncode == 0, done.stderr
    install = done.install()
    assert install["installer"] != done.hook_pid(), "the install ran inside the hook"
    assert (Path(install["into"]) / "site-packages" / INSTALLED).is_file()
    # the text as it was before this change, byte for byte
    assert is_the_usual_text(done.stdout), done.stdout
    # what the install printed, on either output, is passed to stderr
    assert SAID in done.stderr and SAID_ON_STDERR in done.stderr
    assert "REVIEW-INSTALLER" not in done.stdout


def check_the_line_more(extra):
    """AC-3: one line more, saying that the packages are still being
    installed, what to tell the user when the helper misses one, and not to
    run `pip`."""
    assert extra.strip(), "the text has no line more"
    assert extra.endswith("\n") and not extra.startswith((" ", "\t", "\n"))
    assert "\n\n" not in extra, extra
    assert len(re.findall(r"(?m)^- ", extra)) <= 1, extra
    said = " ".join(extra.split())
    low = said.lower()
    assert re.search(r"\bstill\b.*\binstall", low), said
    assert "missing" in low, said
    assert "user" in low and re.search(r"\bminutes\b", low), said
    assert re.search(r"\b(do not|don't|never)\b[^.]*`pip`", low), said


def test_a_slow_install_goes_on_after_the_hook_ended(home, tmp_path):
    root, data = installed(home), data_of(home)
    release = tmp_path / "release"
    try:
        # returns only when the hook ended and nobody holds its outputs
        slow = start(
            root,
            data,
            tmp_path,
            REVIEW_INSTALL="slow",
            REVIEW_RELEASE=release,
            REVIEW_SHORT_WAIT="1.5",
        )
        assert slow.returncode == 0, slow.stderr
        # at most 120 seconds: by the limits it gave, and by the clock
        assert sum(slow.limits()) <= ALLOWED, slow.limits()
        assert slow.seconds <= ALLOWED + 15
        wait_for(lambda: slow.seen(), "the install to start")
        install = slow.install()
        assert install["installer"] != slow.hook_pid(), "the install ran in the hook"
        marker = Path(install["into"]) / "site-packages" / INSTALLED
        # the hook has ended and the install has not
        assert not marker.exists()
        assert not [event for event in slow.seen() if "ended" in event]
        # what it prints goes to a file in the data folder
        wait_for(lambda: files_holding(data, SAID), "the install's output in a file")
    finally:
        release.touch()
    wait_for(marker.is_file, "the packages")
    wait_for(
        lambda: [event for event in slow.seen() if "ended" in event],
        "the install to end",
    )
    (log,) = files_holding(data, SAID)
    printed = log.read_bytes().decode("utf-8", errors="replace")
    assert SAID_ON_STDERR in printed and SAID_LATE in printed, printed
    assert "REVIEW-INSTALLER" not in slow.stdout

    # a later session: the usual text, and the packages where the helper looks
    later = start(root, data, tmp_path)
    assert later.returncode == 0, later.stderr
    assert is_the_usual_text(later.stdout), later.stdout
    assert slow.stdout.startswith(later.stdout), slow.stdout
    check_the_line_more(slow.stdout[len(later.stdout) :])
    # the user asked again in a new session: what the slow install printed is
    # still in its file
    assert log.is_file(), "a later session deleted the slow install's output"
    assert SAID_LATE in log.read_bytes().decode("utf-8", errors="replace")
    helped = subprocess.run(
        [sys.executable, str(launcher_in(later.stdout))],
        cwd=tmp_path,
        env=clean_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=HOOK_TIMEOUT,
    )
    assert helped.returncode == 0, helped.stderr
    looked = Path(json.loads(helped.stdout)["data"])
    assert looked.resolve() == Path(install["into"]).resolve()
    assert (looked / "site-packages" / INSTALLED).is_file()


# ------------------------------------------------------------------ AC-5


@pytest.mark.parametrize("how", ["raise", "exit", "missing", "refused"])
def test_an_install_that_fails_or_cannot_start_leaves_exit_code_0_and_the_text(
    home, tmp_path, how
):
    root, data = installed(home), data_of(home)
    good = start(root, data, tmp_path)
    assert good.returncode == 0, good.stderr
    assert is_the_usual_text(good.stdout), good.stdout
    if how == "missing":  # the interpreter starts and finds no installer
        (root / "hooks" / "install_deps.py").unlink()
        bad = start(root, data, tmp_path)
    elif how == "refused":  # the system starts no process at all
        bad = start(root, data, tmp_path, REVIEW_REFUSE="1")
    else:
        bad = start(root, data, tmp_path, REVIEW_INSTALL=how)
    assert bad.returncode == 0, bad.stderr
    assert bad.stdout == good.stdout
    # it was an install in a process of its own that failed
    assert bad.started(), "the hook started no process for the install"
    if how in ("raise", "exit"):
        assert bad.install()["installer"] != bad.hook_pid()
        assert SAID in bad.stderr
    else:
        assert bad.seen() == []
    if how == "raise":
        assert "REVIEW-INSTALLER-RAISED" in bad.stderr
    if how == "refused":
        assert "REVIEW-NO-SUCH-PROGRAM" in bad.stderr
