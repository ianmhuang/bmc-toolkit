"""The Host Adapter for agy (the Antigravity CLI)."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"
TAG = f"{sys.platform}-py{sys.version_info.major}.{sys.version_info.minor}"

FAKE_INSTALLER = """
import os, sys
def main():
    print("data=" + os.environ["BMC_TOOLKIT_DATA"])
    if os.environ.get("BOOM"):
        raise RuntimeError("no network")
    return 0
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    for name in ("BMC_TOOLKIT_DATA", "CLAUDE_PLUGIN_DATA", "BMC_SPEC_LIBRARY"):
        monkeypatch.delenv(name, raising=False)
    return folder


@pytest.fixture
def plugin(tmp_path):
    """A plugin tree holding the real adapter and a fake installer."""
    root = tmp_path / "plugin"
    shutil.copytree(
        AGY, root / "hosts" / "agy", ignore=shutil.ignore_patterns("__pycache__")
    )
    (root / "hooks").mkdir()
    (root / "hooks" / "install_deps.py").write_text(FAKE_INSTALLER, "utf-8")
    return root


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_hook_prints_one_json_object_and_installs_per_platform(plugin, home):
    done = run(plugin / "hosts" / "agy" / "session_start.py")
    assert done.returncode == 0
    assert json.loads(done.stdout) == {}
    assert f"data={home / '.bmc-toolkit' / 'agy' / TAG}" in done.stderr


def test_hook_survives_a_failed_install(plugin, home, monkeypatch):
    monkeypatch.setenv("BOOM", "1")
    done = run(plugin / "hosts" / "agy" / "session_start.py")
    assert done.returncode == 0
    assert json.loads(done.stdout) == {}
    assert "no network" in done.stderr


def test_a_data_folder_the_user_set_is_kept(plugin, home, monkeypatch, tmp_path):
    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(tmp_path / "mine"))
    done = run(plugin / "hosts" / "agy" / "session_start.py")
    assert f"data={tmp_path / 'mine'}" in done.stderr


def test_the_launcher_finds_the_packages_the_hook_installed(home, tmp_path):
    packages = home / ".bmc-toolkit" / "agy" / TAG / "site-packages"
    packages.mkdir(parents=True)
    (packages / "sitecustom_probe.py").write_text("", "utf-8")
    code = (
        "import runpy, sys\n"
        f"sys.argv = [{str(AGY / 'bmcspec.py')!r}, '--help']\n"
        "try:\n"
        "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
        "except SystemExit:\n"
        "    pass\n"
        "import sitecustom_probe\n"
        "print(sitecustom_probe.__file__)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    assert str(packages) in done.stdout.splitlines()[-1]


@pytest.mark.parametrize("args", [["catalog", "IPMI"], ["catalog", "NO-SUCH"]])
def test_output_and_exit_code_are_those_of_the_shared_launcher(home, args, tmp_path):
    shared = ROOT / "skills" / "bmc-spec" / "scripts" / "bmcspec.py"
    ours, theirs = (
        run(AGY / "bmcspec.py", *args, cwd=tmp_path),
        run(shared, *args, cwd=tmp_path),
    )
    assert ours.returncode == theirs.returncode
    assert (ours.stdout, ours.stderr) == (theirs.stdout, theirs.stderr)


def test_hooks_file_runs_the_installer_only():
    hooks = json.loads((ROOT / "hooks.json").read_text("utf-8"))
    events = [event for hook in hooks.values() for event in hook]
    assert events == ["SessionStart"]  # no Stop: Notes are not supported here
    (handler,) = next(iter(hooks.values()))["SessionStart"]
    for script in re.findall(r"\./\S+", handler["command"]):
        assert (ROOT / script).is_file()
    assert "CLAUDE" not in handler["command"]


def test_the_rules_name_the_launcher_and_the_last_section():
    rules = (ROOT / "rules" / "AGENTS.md").read_text("utf-8")
    skill = (ROOT / "skills" / "bmc-spec" / "SKILL.md").read_text("utf-8")
    assert "hosts/agy/bmcspec.py" in rules
    last = re.findall(r"^## .*$", skill, re.M)[-1]
    assert f"`{last}`" in rules
    assert len(rules.encode()) < 24_000  # agy cuts a rule there
