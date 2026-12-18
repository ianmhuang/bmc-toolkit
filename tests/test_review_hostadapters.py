"""Acceptance tests for the Host Adapter framework (AC-1 to AC-5, AC-8).

Every adapter found under ``hosts/*/host.toml`` is read, so a new adapter is
checked without a new test. The shared launcher and ``hooks/install_deps.py``
are driven through ``BMC_TOOLKIT_DATA`` and ``CLAUDE_PLUGIN_DATA`` only.
Nothing here needs the network: pip is replaced where the installer runs.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = sorted(ROOT.glob("hosts/*/host.toml"))
SHARED = ("bmc_toolkit", "skills", "hooks", ".claude-plugin")
LAUNCHER = Path("skills") / "bmc-spec" / "scripts" / "bmcspec.py"
INSTALLER = ROOT / "hooks" / "install_deps.py"
NESTED = "BMC_TOOLKIT_REVIEW_NESTED"
PROBE = "review_host_probe"
NOT_COPIED = (
    ".git",
    ".venv",
    "venv",
    ".revali",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "*.egg-info",
    "node_modules",
)
# The remaining tests that read repository files rather than the package:
# the ones a missing adapter file could break.
REPOSITORY_TESTS = (
    "tests/test_smoke.py",
    "tests/test_release.py",
    "tests/test_readme_split.py",
    "tests/test_community_files.py",
    "tests/test_ci_workflow.py",
    "tests/test_hosts.py",
    "tests/test_review_hostadapters.py",
)


def load(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def clean_env(**extra):
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("BMC_TOOLKIT_DATA", "CLAUDE_PLUGIN_DATA", NESTED)
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update({key: str(value) for key, value in extra.items()})
    return env


def run(argv, *, cwd, env):
    return subprocess.run(
        [sys.executable, *map(str, argv)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )


def tail(done):
    return done.stdout[-3000:] + done.stderr[-1000:]


@pytest.fixture(params=ADAPTERS, ids=lambda path: path.parent.name)
def adapter(request):
    """(folder name, parsed host.toml) of one adapter found in the tree."""
    return request.param.parent.name, load(request.param)


# ------------------------------------------------------------------ AC-1


def test_every_listed_file_exists_and_the_folder_is_listed_whole(adapter):
    folder, host = adapter
    listed = host["files"]
    assert host["name"] == folder
    assert listed and all(isinstance(name, str) for name in listed)
    for name in listed:
        path = Path(name)
        assert not path.is_absolute() and ".." not in path.parts, name
        assert "\\" not in name, name
        assert (ROOT / name).is_file(), name
    assert f"hosts/{folder}/host.toml" in listed
    present = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "hosts" / folder).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert present <= set(listed), sorted(present - set(listed))


def test_no_file_is_owned_twice():
    owned = [name.lower() for path in ADAPTERS for name in load(path)["files"]]
    twice = sorted({name for name in owned if owned.count(name) > 1})
    assert twice == []


def test_an_adapter_owns_nothing_inside_the_shared_folders(adapter):
    _, host = adapter
    inside = [name for name in host["files"] if Path(name).parts[0] in SHARED]
    assert inside == []


# ------------------------------------------------------------------ AC-2


def test_the_shared_folders_do_not_name_agy():
    word = re.compile(r"(?<![a-z0-9])agy(?![a-z0-9])|antigravity", re.I)
    hits = []
    for top in SHARED:
        for path in sorted((ROOT / top).rglob("*")):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            name = path.relative_to(ROOT).as_posix()
            if word.search(name):
                hits.append(name)
            elif path.is_file():
                text = path.read_bytes().decode("utf-8", errors="replace")
                if word.search(text):
                    hits.append(name)
    assert hits == []


# ------------------------------------------------------------------ AC-8


def test_the_manifest_carries_the_plugin_version(adapter):
    _, host = adapter
    assert host["manifest"] in host["files"]
    ours = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    theirs = json.loads((ROOT / host["manifest"]).read_text("utf-8"))
    assert theirs["version"] == ours["version"]
    assert theirs["name"] == ours["name"]


# ------------------------------------------------------------------ AC-3


def copy_without(files, dest):
    """The repository copied to ``dest`` without ``files``."""
    patterns = shutil.ignore_patterns(*NOT_COPIED)
    target = dest.resolve()

    def ignore(directory, names):
        skipped = set(patterns(directory, names))
        here = Path(directory).resolve()
        for name in names:
            child = here / name
            if child == target or child in target.parents:
                skipped.add(name)  # a temp folder inside the repository
        return skipped

    shutil.copytree(ROOT, dest, ignore=ignore)
    for name in files:
        (dest / name).unlink()
    return dest


def test_the_rest_works_without_the_adapter(adapter, tmp_path):
    if os.environ.get(NESTED):
        pytest.skip("already inside a copy without an adapter")
    folder, host = adapter
    copy = copy_without(host["files"], tmp_path / "plugin")
    assert not (copy / "hosts" / folder / "host.toml").exists()
    env = clean_env(BMC_SPEC_LIBRARY=tmp_path / "library", **{NESTED: "1"})

    # The launcher runs, and lists what it lists in the whole repository.
    helped = run([copy / LAUNCHER, "--help"], cwd=tmp_path, env=env)
    assert helped.returncode == 0 and helped.stdout.strip(), helped.stderr
    listing = ["catalog", "--family", "ipmi"]
    whole = run([ROOT / LAUNCHER, *listing], cwd=tmp_path, env=env)
    stripped = run([copy / LAUNCHER, *listing], cwd=tmp_path, env=env)
    assert stripped.returncode == 0, stripped.stderr
    assert stripped.stdout == whole.stdout and stripped.stdout.strip()

    # Every remaining test module still imports and collects.
    pytest_args = ["-m", "pytest", "-q", "-p", "no:cacheprovider"]
    collected = run([*pytest_args, "--collect-only"], cwd=copy, env=env)
    assert collected.returncode == 0, tail(collected)

    # The tests that read repository files pass.
    chosen = [name for name in REPOSITORY_TESTS if (copy / name).is_file()]
    assert "tests/test_smoke.py" in chosen
    rest = run([*pytest_args, *chosen], cwd=copy, env=env)
    assert rest.returncode == 0, tail(rest)


# ------------------------------------------------------------ AC-4, AC-5


def launcher_reads(tmp_path, **data):
    """Which data folder's site-packages the shared launcher imports from:
    ``neutral``, ``claude`` or ``none``."""
    folders = {}
    for label in ("neutral", "claude"):
        packages = tmp_path / label / "site-packages"
        packages.mkdir(parents=True, exist_ok=True)
        (packages / f"{PROBE}.py").write_text(
            f"WHERE = {label!r}\n", encoding="utf-8", newline=""
        )
        folders[label] = packages.parent
    env = clean_env(BMC_SPEC_LIBRARY=tmp_path / "library")
    if data.get("neutral"):
        env["BMC_TOOLKIT_DATA"] = str(folders["neutral"])
    if data.get("claude"):
        env["CLAUDE_PLUGIN_DATA"] = str(folders["claude"])
    code = (
        "import runpy\n"
        f"runpy.run_path({str(ROOT / LAUNCHER)!r}, run_name='review_not_main')\n"
        "try:\n"
        f"    import {PROBE}\n"
        "except ImportError:\n"
        "    print('none')\n"
        "else:\n"
        f"    print({PROBE}.WHERE)\n"
    )
    elsewhere = tmp_path / "cwd"
    elsewhere.mkdir(exist_ok=True)
    done = run(["-c", code], cwd=elsewhere, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip().splitlines()[-1]


def test_the_launcher_looks_in_the_neutral_folder_first(tmp_path):
    """AC-5: BMC_TOOLKIT_DATA is where the launcher looks, ahead of
    CLAUDE_PLUGIN_DATA."""
    assert launcher_reads(tmp_path, neutral=True, claude=True) == "neutral"
    assert launcher_reads(tmp_path, neutral=True) == "neutral"


def test_the_launcher_without_the_neutral_folder_is_as_on_develop(tmp_path):
    """AC-4: unset, CLAUDE_PLUGIN_DATA is used, and neither means none."""
    assert launcher_reads(tmp_path, claude=True) == "claude"
    assert launcher_reads(tmp_path) == "none"


@pytest.fixture
def installer(monkeypatch):
    """``hooks/install_deps.py`` with pip replaced: the stand-in writes one
    file into ``--target`` and records the call."""
    spec = importlib.util.spec_from_file_location(
        "review_hostadapters_install_deps", INSTALLER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    calls = []

    def fake_pip(cmd, **_kwargs):
        target = Path(cmd[cmd.index("--target") + 1])
        (target / "pkg.py").write_text("x = 1\n", encoding="utf-8", newline="")
        calls.append(target)

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    monkeypatch.setattr(module.subprocess, "run", fake_pip)
    for name in ("BMC_TOOLKIT_DATA", "CLAUDE_PLUGIN_DATA"):
        monkeypatch.delenv(name, raising=False)
    return module, calls


def test_the_installer_installs_into_the_neutral_folder_first(
    installer, monkeypatch, tmp_path
):
    """AC-5: BMC_TOOLKIT_DATA is where the packages go, ahead of
    CLAUDE_PLUGIN_DATA."""
    module, calls = installer
    neutral, claude = tmp_path / "neutral", tmp_path / "claude"
    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(neutral))
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(claude))
    assert module.main() == 0
    assert (neutral / "site-packages" / "pkg.py").is_file()
    assert not claude.exists()
    assert [call.parent for call in calls] == [neutral]


def test_the_installer_installs_into_the_neutral_folder_alone(
    installer, monkeypatch, tmp_path
):
    """AC-5: a Host that sets only BMC_TOOLKIT_DATA gets its packages."""
    module, calls = installer
    neutral = tmp_path / "neutral"
    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(neutral))
    assert module.main() == 0
    assert (neutral / "site-packages" / "pkg.py").is_file()
    assert len(calls) == 1


def test_the_installer_without_the_neutral_folder_is_as_on_develop(
    installer, monkeypatch, tmp_path
):
    """AC-4: unset, the packages go to CLAUDE_PLUGIN_DATA; with neither the
    installer does nothing and still returns 0."""
    module, calls = installer
    assert module.main() == 0
    assert calls == []
    claude = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(claude))
    assert module.main() == 0
    assert (claude / "site-packages" / "pkg.py").is_file()
    assert [call.parent for call in calls] == [claude]
