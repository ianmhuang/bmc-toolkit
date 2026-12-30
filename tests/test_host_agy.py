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


def test_an_empty_data_folder_counts_as_unset(plugin, home, monkeypatch):
    """Round 1 F4: the shared parts read an empty value as unset."""
    monkeypatch.setenv("BMC_TOOLKIT_DATA", "")
    done = run(plugin / "hosts" / "agy" / "session_start.py")
    assert f"data={home / '.bmc-toolkit' / 'agy' / TAG}" in done.stderr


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
        [sys.executable, "-c", code],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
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


def _allow_rule():
    sys.path.insert(0, str(AGY))
    try:
        import allow_rule
    finally:
        sys.path.remove(str(AGY))
    return allow_rule


WIN = r"C:\Users\you\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"
POSIX = "/home/you/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"


def _good(h):
    return [
        h,
        f"{h} catalog --family smbios",
        f'{h} find IPMI "default.*20h|20h.*default" --regex --max 30',
        f'{h} find IPMI "20h (" --max 50',
        rf'{h} find IPMI "\b20h\b" --regex',
        f"{h} invocation ipmi \"netfn:1=0x04\" 'sensor_number:1=<sensor_number>'",
        f"{h} find IPMI '^C1h$' --regex",
        f'{h} find IPMI "it\'s; a | b & c"',
        f'{h} grep bmcweb \'["PowerState"]\' --glob "redfish-core/lib/*"',
    ]


def _bad(h, evil):
    return [
        "hostname",
        f"{h} catalog; hostname",
        f"{h} catalog;hostname",
        f"{h} catalog && hostname",
        f"{h} catalog & hostname",
        f"{h} catalog | iex",
        f"{h} catalog\nhostname",
        f"{h} catalog\r\nhostname",
        f"{h} catalog\n",
        f'{h} find IPMI "$(hostname)"',
        f"{h} find IPMI $(hostname)",
        f"{h} find IPMI (hostname)",
        f"{h} find IPMI `hostname`",
        f'{h} find IPMI "a`"; hostname; `""',
        f"{h} catalog > x",
        f"{h} catalog < x",
        f'{h} find IPMI "a\u201d; hostname; \u201cb"',
        f"{h} find IPMI 'a\u2019; hostname; \u2018b'",
        f'{h} find "a\\" "; hostname; "\\"',
        f"{h} --% | hostname",
        f"{h} {{hostname}}",
        f"{h} @args",
        'python -c "print(1)" bmcspec.py',
        'python3 -c "print(1)" bmcspec.py',
        f"python {evil}",
        f"python3 {evil}",
        f"hostname; {h} catalog",
        h.replace("bmcspec.py", "../../bmcspec.py"),
        # other names of an interpreter, and other places for one
        *(
            f"{name} {h.split(' ', 1)[1]}"
            for name in (
                "python2",
                "python33",
                "python3.12",
                "python3 python",
                "python3 -c",
                "/tmp/python3",
                "./python",
                "PYTHON3",
                "py",
                "env python3",
                "X=1 python3",
            )
        ),
        # revali round 1 F1: in sh and bash `\'` and `\"` are no quotes
        f"{h} find IPMI a\\' ; hostname #'",
        f"{h} find IPMI \\' ; hostname ; \\'",
        f'{h} find IPMI a\\" ; hostname #"',
        f"{h} find IPMI a\\\\' ; hostname #'",
        f"{h} find IPMI a\\ ; hostname",
        f"{h} find IPMI a\\",
    ]


@pytest.mark.parametrize(
    "launcher, windows, evil",
    [
        (WIN, True, "C:/evil/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"),
        (POSIX, False, "/tmp/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"),
    ],
    ids=["windows", "posix"],
)
def test_allow_rule_takes_one_helper_call_and_nothing_else(launcher, windows, evil):
    rule = re.compile(_allow_rule().pattern(launcher, windows))
    unquoted = launcher.replace("\\", "/")
    # Debian, Ubuntu and macOS have `python3` and no `python` (T125)
    for python in ("python", "python3"):
        h = f'{python} "{launcher}"'
        for command in _good(h) + _good(f"{python} {unquoted}"):
            assert rule.fullmatch(command), command
        for command in _bad(h, evil):
            assert not rule.fullmatch(command), command


def test_allow_rule_takes_no_unquoted_backslash_path():
    """Round 2 F8: sh and bash drop unquoted backslashes, so Git Bash would
    run `C:Usersyou...bmcspec.py`, another file. Quoted, either separator."""
    rule = re.compile(_allow_rule().pattern(WIN, True))
    assert not rule.fullmatch(f"python {WIN} catalog")
    assert rule.fullmatch(f'python "{WIN}" catalog')
    assert rule.fullmatch(f'python "{WIN.replace(chr(92), "/")}" catalog')


def test_allow_rule_on_windows_takes_either_separator():
    rule = re.compile(_allow_rule().pattern(WIN, True))
    assert rule.fullmatch(f"python {WIN.replace(chr(92), '/')} find IPMI C1h")
    posix = re.compile(_allow_rule().pattern(POSIX, False))
    assert not posix.fullmatch(f"python {POSIX.replace('/', chr(92))} catalog")


def test_allow_rule_escapes_the_path():
    """A user name with spaces or regex characters is matched literally,
    and only quoted: unquoted, the shell would split it (round 1 F3)."""
    launcher = WIN.replace("you", "Ann B.c+d")
    rule = re.compile(_allow_rule().pattern(launcher, True))
    assert rule.fullmatch(f'python "{launcher}" catalog')
    assert not rule.fullmatch(f"python {launcher} catalog")
    assert not rule.fullmatch(f'python "{launcher.replace("B.c+d", "BXccd")}" catalog')


def test_allow_rule_keeps_an_escaped_plain_character():
    """A backslash before a plain character is still one argument in every
    shell, as in a regex written without quotes."""
    for launcher, windows in ((WIN, True), (POSIX, False)):
        rule = re.compile(_allow_rule().pattern(launcher, windows))
        assert rule.fullmatch(rf'python "{launcher}" find IPMI \b20h\b --regex')


def test_allow_rule_prints_a_settings_entry_for_the_launcher_beside_it(tmp_path):
    done = run(AGY / "allow_rule.py", cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    entry = json.loads(done.stdout)
    assert entry.startswith("command(regex:") and entry.endswith(")")
    rule = re.compile(entry[len("command(regex:") : -1])
    launcher = AGY / "bmcspec.py"
    assert rule.fullmatch(f'python "{launcher}" catalog --family smbios')
    assert not rule.fullmatch(f'python "{launcher}" catalog; hostname')
    assert run(AGY / "allow_rule.py", "--help").returncode == 2


def test_the_readmes_ask_for_either_python_and_no_extra_package():
    """T125: what agy needs is what every Host needs. An older rule takes
    `python` only, so both files say when to print it again."""
    top = (ROOT / "README.md").read_text(encoding="utf-8")
    top = top.split("\n### Antigravity CLI (agy)\n", 1)[1].split("\n#", 1)[0]
    own = (AGY / "README.md").read_text(encoding="utf-8")
    assert "`python` or `python3`" in " ".join(own.split())
    assert "refused" not in top
    for text in (top, own):
        flat = " ".join(text.split())
        assert "python-is-python3" not in flat
        assert "starts with `python3? `" in flat and "print it again" in flat
    rule = _allow_rule().pattern(POSIX, False)
    assert rule.startswith("python3? ")  # what the two files tell to look for
    assert "command(regex:python3? " in own  # the example


def test_the_rules_name_the_launcher_and_the_last_section():
    rules = (ROOT / "rules" / "AGENTS.md").read_text("utf-8")
    skill = (ROOT / "skills" / "bmc-spec" / "SKILL.md").read_text("utf-8")
    assert "hosts/agy/bmcspec.py" in rules
    last = re.findall(r"^## .*$", skill, re.M)[-1]
    assert f"`{last}`" in rules
    assert len(rules.encode()) < 24_000  # agy cuts a rule there


def test_agy_users_are_asked_for_the_installed_version():
    """`agy plugin install` copies the plugin: after a pull without a
    reinstall the clone's manifest is not the version that answered (T104)."""
    form = ROOT / ".github" / "ISSUE_TEMPLATE" / "wrong-answer.yml"
    for path in (ROOT / "CONTRIBUTING.md", form):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "`agy plugin list`" in text, path.name
        assert "plugin.json" not in text and "clone" not in text, path.name


def test_the_readme_says_where_the_installed_version_is():
    text = (AGY / "README.md").read_text(encoding="utf-8")
    install = text.split("\n## Install\n", 1)[1].split("\n## ", 1)[0]
    assert "`agy plugin list` shows the installed version" in " ".join(install.split())


def why_git_cannot_search(root):
    """Why `git grep` in ``root`` would not search that tree, or None. Asks
    git: a `.git` entry says nothing about a missing git or one that refuses
    the folder, such as a tree another user owns."""
    if shutil.which("git") is None:
        return "git is not on PATH"
    done = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode != 0:
        return f"git cannot use the folder: {done.stderr.strip()}"
    top = Path(done.stdout.strip()).resolve()
    if top != Path(root).resolve():
        return f"the tree is not a checkout of its own: git finds {top}"
    return None


def test_a_missing_git_is_a_reason_to_skip(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert why_git_cannot_search(tmp_path) == "git is not on PATH"


@pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")
def test_git_itself_says_whether_the_search_can_run(tmp_path):
    checkout = tmp_path / "checkout"
    copy = checkout / "copy"  # a plain copy inside another repository
    copy.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
    assert why_git_cannot_search(checkout) is None
    assert "not a checkout of its own" in why_git_cannot_search(copy)
    refused = tmp_path / "refused"  # a `.git` that git does not accept
    refused.mkdir()
    (refused / ".git").write_text("gitdir: gone\n", encoding="utf-8")
    assert "git cannot use the folder" in why_git_cannot_search(refused)


def test_the_documented_search_finds_the_documents_that_name_agy():
    """hosts/README.md gives a search, not a list of places that goes stale."""
    reason = why_git_cannot_search(ROOT)
    if reason:
        pytest.skip(reason)
    text = (ROOT / "hosts" / "README.md").read_text(encoding="utf-8")
    command = re.search(r"`(git grep [^`]*<name>)`", text).group(1)
    done = subprocess.run(
        command.replace("<name>", "agy").split(),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stderr
    found = {line.split(":", 1)[0] for line in done.stdout.splitlines()}
    assert {
        "README.md",
        "docs/COMMANDS.md",
        "CONTRIBUTING.md",
        "CLAUDE.md",
        ".github/ISSUE_TEMPLATE/wrong-answer.yml",
    } <= found
