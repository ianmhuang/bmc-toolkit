"""Acceptance tests for "The plugin installs its packages without pip",
AC-1 to AC-5 (the hook's part of AC-5; the helper's is in
``test_review_nopackagehint.py``).

The Python without ``pip`` is a real one: a virtual environment made with
``--without-pip``, which is what Debian and Ubuntu ship. It runs
``hooks/install_deps.py`` in a process of its own. What PyPI would serve is a
small stand-in wheel at a ``file:`` URL, and both proxies point at a port
nobody listens on, so no test reaches the network.

White-box in one place only, because AC-3 speaks of "the one in the code":
the address and the SHA-256 of the pip to fetch are the module's ``PIP_URL``
and ``PIP_SHA256``.
"""

import hashlib
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "install_deps.py"
DEAD_PROXY = "http://127.0.0.1:9"

# Loads the hook by its path, sets what the test names, starts a session.
DRIVER = """\
import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("hook_under_review", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
for name, value in json.loads(sys.argv[2]).items():
    setattr(module, name, value)
sys.exit(module.main())
"""

# The stand-in's pip/__main__.py: says where it ran from and with what.
STAND_IN = """\
import json
import pathlib
import sys

here = pathlib.Path(globals().get("__file__") or sys.argv[0])
archive = next((p for p in (here, *here.parents) if p.is_file()), here)
pathlib.Path(@RECORD@).write_text(
    json.dumps({"archive": str(archive), "argv": sys.argv[1:]}), encoding="utf-8"
)
"""
INSTALLS = """\
target = pathlib.Path(sys.argv[sys.argv.index("--target") + 1])
(target / "pkg.py").write_text("x = 1\\n", encoding="utf-8")
"""
FAILS = 'sys.exit("ERROR: no matching distribution found for nothing")\n'

SCRUBBED = {
    "PYTHONPATH",
    "PYTHONHOME",
    "__PYVENV_LAUNCHER__",
    "CLAUDE_PLUGIN_DATA",
    "BMC_TOOLKIT_DATA",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "TMPDIR",
    "TEMP",
    "TMP",
}


def clean_env(**more):
    env = {k: v for k, v in os.environ.items() if k.upper() not in SCRUBBED}
    env |= {"PYTHONUTF8": "1", "https_proxy": DEAD_PROXY, "http_proxy": DEAD_PROXY}
    # the hook is loaded from the repository: no __pycache__ beside it
    env |= {"PYTHONDONTWRITEBYTECODE": "1"}
    return env | more


def has_pip(python, folder):
    done = subprocess.run(
        [str(python), "-c", "import pip"],
        cwd=folder,
        env=clean_env(),
        capture_output=True,
        timeout=120,
    )
    return done.returncode == 0


@pytest.fixture(scope="module")
def bare_python(tmp_path_factory):
    """A Python as Debian and Ubuntu ship it: no ``pip``."""
    folder = tmp_path_factory.mktemp("no-pip")
    venv = folder / "venv"
    subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(venv)],
        check=True,
        capture_output=True,
        timeout=300,
    )
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    assert not has_pip(python, folder), "the stand-in for Debian's Python has a pip"
    return python


class Machine:
    """One user's machine: the data folder, the folder the user works in, the
    temporary folder, and what PyPI serves."""

    def __init__(self, python, root):
        self.python = python
        self.root = root
        self.data = root / "data"
        self.project = root / "project"
        self.temp = root / "temp"
        self.record = root / "ran.json"
        self.driver = root / "driver.py"
        self.project.mkdir()
        self.temp.mkdir()
        self.driver.write_text(DRIVER, encoding="utf-8", newline="")

    def serve(self, then=INSTALLS, name="pip-0-py3-none-any.whl"):
        """A wheel whose pip does ``then``; (its URL, its SHA-256)."""
        served = self.root / "served"
        served.mkdir(exist_ok=True)
        wheel = served / name
        code = STAND_IN.replace("@RECORD@", repr(str(self.record))) + then
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("pip/__main__.py", code)
        return wheel.as_uri(), hashlib.sha256(wheel.read_bytes()).hexdigest()

    def session(self, **named):
        """Start a session: run the hook. ``named`` replaces the address and
        the SHA-256 the code names; without it the code's own are used."""
        temp = str(self.temp)
        env = clean_env(BMC_TOOLKIT_DATA=str(self.data), TMPDIR=temp, TEMP=temp)
        return subprocess.run(
            [str(self.python), str(self.driver), str(HOOK), json.dumps(named)],
            cwd=self.project,
            env=env | {"TMP": temp},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )

    def ran(self):
        """What the fetched pip recorded, None when it never ran."""
        if not self.record.is_file():
            return None
        return json.loads(self.record.read_text(encoding="utf-8"))

    def in_data(self):
        if not self.data.is_dir():
            return []
        return sorted(p.name for p in self.data.iterdir())

    def assert_no_pip_stays(self):
        """AC-4: pip is not installed for the user and nothing of it stays."""
        assert not has_pip(self.python, self.project)
        assert list(self.project.iterdir()) == []
        strays = [p for p in self.temp.rglob("*") if "pip" in p.name.lower()]
        assert strays == []
        if self.data.is_dir():
            assert [p for p in self.data.rglob("*") if p.suffix == ".whl"] == []
            assert [p for p in self.data.rglob("*") if p.name.lower() == "pip"] == []

    def assert_installed(self, done):
        assert done.returncode == 0, done
        assert "Traceback" not in done.stdout + done.stderr, done
        assert (self.data / "site-packages" / "pkg.py").is_file(), done
        assert self.in_data() == ["site-packages"]


@pytest.fixture
def machine(bare_python, tmp_path):
    return Machine(bare_python, tmp_path)


def assert_says_so_in_one_line(done):
    """AC-5: one line, and the session goes on."""
    assert done.returncode == 0, done
    assert "Traceback" not in done.stdout + done.stderr, done
    lines = done.stdout.splitlines()
    assert len(lines) == 1 and lines[0].strip(), done
    assert "pip" in lines[0], done


# ----------------------------------------------------------------- AC-1, AC-4


def test_a_python_without_pip_gets_the_packages_and_keeps_no_pip(machine):
    url, sha256 = machine.serve()
    done = machine.session(PIP_URL=url, PIP_SHA256=sha256)
    machine.assert_installed(done)
    ran = machine.ran()
    assert ran is not None, "the fetched pip did not run"
    # it was asked to install the plugin's requirements
    argv = ran["argv"]
    assert argv[0] == "install"
    assert Path(argv[argv.index("-r") + 1]).samefile(ROOT / "requirements.txt")
    # AC-4: the fetched file lay inside the data folder and is gone
    archive = Path(ran["archive"])
    assert machine.data.resolve() in archive.resolve().parents, archive
    assert not archive.exists()
    machine.assert_no_pip_stays()
    # the next session finds the packages: nothing is fetched or run again
    machine.record.unlink()
    gone = (machine.root / "gone.whl").as_uri()
    again = machine.session(PIP_URL=gone, PIP_SHA256=sha256)
    assert again.returncode == 0 and again.stdout == "", again
    assert machine.ran() is None
    assert (machine.data / "site-packages" / "pkg.py").is_file()


def test_the_fetched_pip_is_removed_when_its_install_fails(machine):
    url, sha256 = machine.serve(then=FAILS)
    done = machine.session(PIP_URL=url, PIP_SHA256=sha256)
    assert done.returncode == 0, done  # the session is not stopped
    assert "Traceback" not in done.stdout + done.stderr, done
    assert "no matching distribution" in done.stdout, done  # pip's error is shown
    ran = machine.ran()
    assert ran is not None, "the fetched pip did not run"
    assert not Path(ran["archive"]).exists()
    assert machine.in_data() == []
    machine.assert_no_pip_stays()
    # the next session tries again
    machine.record.unlink()
    url, sha256 = machine.serve()
    machine.assert_installed(machine.session(PIP_URL=url, PIP_SHA256=sha256))
    machine.assert_no_pip_stays()


# ----------------------------------------------------------------- AC-3, AC-5


def test_a_file_with_another_sha256_is_not_run(machine):
    _, expected = machine.serve()
    # what the server gives is not the file the code names
    url, served = machine.serve(then=INSTALLS + "tampered = True\n")
    assert served != expected
    done = machine.session(PIP_URL=url, PIP_SHA256=expected)
    assert_says_so_in_one_line(done)
    assert machine.ran() is None, "a file with another SHA-256 was run"
    assert machine.in_data() == []
    machine.assert_no_pip_stays()
    # the next session tries again, and the right file is run
    url, sha256 = machine.serve()
    machine.assert_installed(machine.session(PIP_URL=url, PIP_SHA256=sha256))


def test_a_file_that_is_not_found(machine):
    _, sha256 = machine.serve()
    gone = (machine.root / "served" / "gone.whl").as_uri()
    done = machine.session(PIP_URL=gone, PIP_SHA256=sha256)
    assert_says_so_in_one_line(done)
    assert machine.ran() is None
    assert machine.in_data() == []
    machine.assert_no_pip_stays()
    url, sha256 = machine.serve()
    machine.assert_installed(machine.session(PIP_URL=url, PIP_SHA256=sha256))


def test_no_network(machine):
    """The address of the code itself, through a proxy nobody listens on."""
    done = machine.session()
    assert_says_so_in_one_line(done)
    assert machine.in_data() == []
    machine.assert_no_pip_stays()
    url, sha256 = machine.serve()
    machine.assert_installed(machine.session(PIP_URL=url, PIP_SHA256=sha256))


def load_hook(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec = importlib.util.spec_from_file_location("review_nopip_install_deps", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_pip_in_the_code_is_one_fixed_file_on_pypis_file_server(monkeypatch):
    module = load_hook(monkeypatch)
    assert re.fullmatch(
        r"https://files\.pythonhosted\.org/packages/"
        r"[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{60}/"
        r"pip-\d+(\.\d+)+-py3-none-any\.whl",
        module.PIP_URL,
    ), module.PIP_URL
    assert re.fullmatch(r"[0-9a-f]{64}", module.PIP_SHA256), module.PIP_SHA256


# ----------------------------------------------------------------- AC-2


@pytest.fixture
def with_pip(tmp_path, monkeypatch):
    """The hook in this process, on a Python that has a ``pip``: the calls it
    makes instead of running it, and every try to reach the network."""
    found = tmp_path / "has-pip"
    (found / "pip").mkdir(parents=True)
    (found / "pip" / "__init__.py").write_text("", encoding="utf-8", newline="")
    (found / "pip" / "__main__.py").write_text("", encoding="utf-8", newline="")
    monkeypatch.syspath_prepend(str(found))
    data = tmp_path / "data"
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(data))
    calls, downloads, result = [], [], {"returncode": 0, "stderr": ""}

    def run(cmd, **_kwargs):
        calls.append([str(part) for part in cmd])
        code, stderr = result["returncode"], result["stderr"]
        return subprocess.CompletedProcess(cmd, code, "", stderr)

    def no_download(*args, **_kwargs):
        downloads.append(args)
        raise OSError("a Python with pip downloads nothing")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(urllib.request, "urlopen", no_download)
    monkeypatch.setattr(socket, "create_connection", no_download)
    return load_hook(monkeypatch), data, calls, downloads, result


def test_with_pip_nothing_is_downloaded_and_the_command_is_as_before(with_pip):
    module, data, calls, downloads, _ = with_pip
    assert module.main() == 0
    assert downloads == []
    (cmd,) = calls
    assert cmd[:7] == [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--quiet",
        "--upgrade",
        "--target",
    ]
    assert Path(cmd[7]).parent == data
    assert cmd[8] == "-r" and Path(cmd[9]) == ROOT / "requirements.txt"
    assert len(cmd) == 10
    assert (data / "site-packages").is_dir()


def test_with_pip_a_failed_install_still_names_the_command(with_pip, capsys):
    module, data, calls, downloads, result = with_pip
    result |= {"returncode": 1, "stderr": "boom"}
    assert module.main() == 0
    assert downloads == [] and len(calls) == 1
    said = capsys.readouterr().out
    assert "boom" in said
    target = data / "site-packages"
    assert f"-m pip install --quiet --upgrade --target {target}" in said
    assert list(data.iterdir()) == []
