"""Host Adapters: each owns the files it lists, the shared parts name none of
them, and the rest works once an adapter's files are deleted."""

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST_FILES = sorted(ROOT.glob("hosts/*/host.toml"))
SHARED = ("bmc_toolkit", "skills", "hooks", ".claude-plugin")
LAUNCHER = Path("skills") / "bmc-spec" / "scripts" / "bmcspec.py"


def load(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def words_of(host):
    """What would give the adapter away in a shared file: its name and its
    manifest's folder (``.antigravity-plugin`` -> ``antigravity``)."""
    folder = Path(host["manifest"]).parts[0].strip(".").removesuffix("-plugin")
    return {host["name"].lower(), folder.lower()}


def shared_files():
    for top in SHARED:
        for path in sorted((ROOT / top).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                yield path


@pytest.fixture(params=HOST_FILES, ids=lambda p: p.parent.name)
def host(request):
    return load(request.param)


def test_the_listed_files_exist_and_include_the_whole_folder(host):
    listed = host["files"]
    assert len(listed) == len(set(listed))
    missing = [name for name in listed if not (ROOT / name).is_file()]
    assert missing == []
    folder = ROOT / "hosts" / host["name"]
    present = {
        path.relative_to(ROOT).as_posix()
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert present <= set(listed)
    assert host["manifest"] in listed


def test_the_adapters_own_tests_are_listed(host):
    """By file name. The reviewer's tests are not listed: they skip
    themselves once the adapter is gone."""
    named = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tests").glob("test_*.py")
        if words_of(host) & set(path.stem.lower().split("_"))
        and not path.name.startswith("test_review_")
    }
    missing = sorted(named - set(host["files"]))
    assert missing == [], f"add to hosts/{host['name']}/host.toml: {missing}"


def test_no_file_belongs_to_two_hosts():
    owned = [name for path in HOST_FILES for name in load(path)["files"]]
    assert len(owned) == len(set(owned))


def test_the_manifest_carries_the_plugin_version(host):
    ours = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    theirs = json.loads((ROOT / host["manifest"]).read_text("utf-8"))
    assert (theirs["name"], theirs["version"]) == (ours["name"], ours["version"])


def test_the_shared_parts_do_not_name_the_host(host):
    pattern = re.compile(r"\b(" + "|".join(sorted(words_of(host))) + r")\b", re.I)
    hits = [
        path.relative_to(ROOT).as_posix()
        for path in shared_files()
        if pattern.search(path.read_text(encoding="utf-8", errors="replace"))
    ]
    assert hits == []


def install_table_rows():
    """The table rows of the README's Install section, one per Host."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("\n## Install\n", 1)[1].split("\n## ", 1)[0]
    return [line for line in section.splitlines() if line.startswith("|")]


def test_the_readme_has_a_row_for_the_host(host):
    # One direction only: test_the_rest_works_without_the_host runs this file
    # in a copy without the adapter, whose README still holds the row.
    link = f"(hosts/{host['name']}/README.md)"
    assert any(link in row for row in install_table_rows()), link


def test_the_readme_has_a_row_for_claude_code():
    hosts = [row.split("|")[1].strip() for row in install_table_rows()]
    assert "Claude Code" in hosts, hosts


def test_the_rest_works_without_the_host(host, tmp_path):
    copy = tmp_path / "plugin"
    skip = shutil.ignore_patterns(
        ".git", ".venv", ".revali", "__pycache__", ".pytest_cache", ".ruff_cache"
    )
    shutil.copytree(ROOT, copy, ignore=skip)
    for name in host["files"]:
        (copy / name).unlink()
    helped = subprocess.run(
        [sys.executable, str(copy / LAUNCHER), "catalog", "--family", "ipmi"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert helped.returncode == 0 and "IPMI" in helped.stdout, helped.stderr
    tests = ["tests/test_smoke.py", "tests/test_release.py", "tests/test_hosts.py"]
    rest = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
        cwd=copy,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert rest.returncode == 0, rest.stdout[-3000:]


def run_with_data(monkeypatch, tmp_path, neutral, claude):
    """The site-packages folder the launcher puts on sys.path."""
    code = (
        "import runpy, sys\n"
        f"runpy.run_path({str(ROOT / LAUNCHER)!r}, run_name='launcher')\n"
        "print([p for p in sys.path if p.endswith('site-packages')"
        f" and p.startswith({str(tmp_path)!r})])\n"
    )
    for name, value in (("BMC_TOOLKIT_DATA", neutral), ("CLAUDE_PLUGIN_DATA", claude)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, str(value))
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_the_launcher_prefers_the_neutral_data_folder(monkeypatch, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    of = {d: str([str(d / "site-packages")]) for d in (a, b)}
    assert run_with_data(monkeypatch, tmp_path, a, b) == of[a]
    assert run_with_data(monkeypatch, tmp_path, None, b) == of[b]
    assert run_with_data(monkeypatch, tmp_path, "", b) == of[b]
    assert run_with_data(monkeypatch, tmp_path, None, None) == "[]"
