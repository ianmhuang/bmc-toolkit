"""The Host Adapter for Codex (the OpenAI Codex CLI)."""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODEX = ROOT / "hosts" / "codex"
TAG = f"{sys.platform}-py{sys.version_info.major}.{sys.version_info.minor}"
DATA = Path("plugins") / "data" / "bmc-toolkit-bmc-toolkit"

FAKE_INSTALLER = """
import os, sys, time
def main():
    data = os.environ["BMC_TOOLKIT_DATA"]
    print("data=" + data)
    print("launcher=" + str(os.path.isfile(os.environ.get("LAUNCHER", ""))))
    print("folder=" + os.getcwd())
    if os.environ.get("BOOM") == "exit":
        sys.exit(3)
    if os.environ.get("BOOM"):
        raise RuntimeError("no network")
    if os.environ.get("SLOW"):  # until that file is there
        end = time.monotonic() + 60
        while not os.path.exists(os.environ["SLOW"]) and time.monotonic() < end:
            time.sleep(0.05)
        os.makedirs(data)
        open(os.path.join(data, "installed"), "w").close()
    return 0
if __name__ == "__main__":
    sys.exit(main())
"""
FAKE_HELPER = """
import os, sys
print("VERSION", sys.argv[1:], os.environ["BMC_TOOLKIT_DATA"])
print("to stderr", file=sys.stderr)
sys.exit(5)
"""


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("PLUGIN_DATA", "BMC_TOOLKIT_DATA", "CLAUDE_PLUGIN_DATA"):
        monkeypatch.delenv(name, raising=False)
    for name in ("BOOM", "SLOW", "LAUNCHER"):  # what the fake installer reads
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def codex_home(tmp_path):
    folder = tmp_path / "codex home"
    folder.mkdir()
    return folder


def install(codex_home, version):
    """The plugin as Codex keeps an installed copy: only the newest version's
    folder exists. Holds the real adapter, a fake installer and helper."""
    versions = codex_home / "plugins" / "cache" / "bmc-toolkit" / "bmc-toolkit"
    if versions.exists():
        shutil.rmtree(versions)
    root = versions / version
    shutil.copytree(
        CODEX, root / "hosts" / "codex", ignore=shutil.ignore_patterns("__pycache__")
    )
    scripts = root / "skills" / "bmc-spec" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bmcspec.py").write_text(FAKE_HELPER.replace("VERSION", version))
    (root / "hooks").mkdir()
    (root / "hooks" / "install_deps.py").write_text(FAKE_INSTALLER, "utf-8")
    return root


def run(script, *args, env=None, cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def start(root, codex_home, name="python", cwd=None, **env):
    """The hook, with the variable Codex gives it."""
    data = {"PLUGIN_DATA": str(codex_home / DATA), **env}
    return run(root / "hosts" / "codex" / "session_start.py", name, env=data, cwd=cwd)


def wait_for(condition):
    end = time.monotonic() + 30
    while not condition():
        assert time.monotonic() < end, "waited 30 seconds"
        time.sleep(0.05)


def load(name):
    """A module of the adapter, under a name no other adapter's test uses."""
    path = sys.path[:]
    before = {n: sys.modules.pop(n, None) for n in ("paths", "launcher")}
    sys.path.insert(0, str(CODEX))
    try:
        spec = importlib.util.spec_from_file_location(
            f"codex_{name}", CODEX / f"{name}.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        # session_start.py adds its folder once more
        sys.path[:] = path
        for n, module_before in before.items():
            sys.modules.pop(n, None)
            if module_before is not None:
                sys.modules[n] = module_before
    return module


# ------------------------------------------------------- the files Codex reads


def test_the_manifest_names_its_own_hooks_file_and_the_shared_skills():
    manifest = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text("utf-8"))
    assert manifest["hooks"] == "./hosts/codex/hooks.json"
    assert manifest["skills"] == "./skills/"


def test_the_marketplace_offers_the_plugin_at_the_repository_root():
    text = (ROOT / ".agents" / "plugins" / "marketplace.json").read_text("utf-8")
    market = json.loads(text)
    (plugin,) = market["plugins"]
    assert market["name"] == plugin["name"] == "bmc-toolkit"
    assert plugin["source"] == {"source": "local", "path": "./"}
    assert "version" not in plugin  # the manifest alone carries it


def test_the_hooks_file_holds_the_adapters_session_start_only():
    hooks = json.loads((CODEX / "hooks.json").read_text("utf-8"))["hooks"]
    assert list(hooks) == ["SessionStart"]  # no Stop: Notes are not supported
    (group,) = hooks["SessionStart"]
    assert "matcher" not in group  # also after a resume, a clear, a compaction
    (handler,) = group["hooks"]
    command = handler["command"]
    scripts = re.findall(r"\$\{PLUGIN_ROOT\}/([^\"]+)", command)
    assert scripts == ["hosts/codex/session_start.py"] * 2
    assert "CLAUDE" not in command
    # each interpreter tells the hook the name it was started by
    assert re.fullmatch(r'python "[^"]+" python \|\| python3 "[^"]+" python3', command)


# --------------------------------------------------------------- the hook


def test_the_hook_installs_into_the_data_folder_per_platform(codex_home):
    done = start(install(codex_home, "1.0.0"), codex_home)
    assert done.returncode == 0
    assert f"data={(codex_home / DATA).resolve() / TAG}" in done.stderr
    assert "data=" not in done.stdout


@pytest.mark.parametrize("how", ["raise", "exit"])
def test_a_failed_install_still_prints_the_text(codex_home, how):
    root = install(codex_home, "1.0.0")
    good = start(root, codex_home)
    bad = start(root, codex_home, BOOM=how)
    assert bad.returncode == 0
    assert bad.stdout == good.stdout and "bmc-spec" in good.stdout


def test_a_data_folder_the_user_set_is_kept(codex_home, tmp_path):
    root = install(codex_home, "1.0.0")
    mine = str(tmp_path / "mine")
    assert f"data={mine}" in start(root, codex_home, BMC_TOOLKIT_DATA=mine).stderr
    # the shared parts read an empty value as unset
    assert TAG in start(root, codex_home, BMC_TOOLKIT_DATA="").stderr


def test_a_launcher_that_cannot_be_written_is_said_in_the_text(codex_home):
    root = install(codex_home, "1.0.0")
    (codex_home / DATA / "bmcspec.py").mkdir(parents=True)  # a folder in the way
    done = start(root, codex_home)
    assert done.returncode == 0
    assert "could not write" in done.stdout.lower()


def test_the_launcher_is_there_before_the_install_starts(codex_home):
    launcher = str(codex_home / DATA / "bmcspec.py")
    done = start(install(codex_home, "1.0.0"), codex_home, LAUNCHER=launcher)
    assert "launcher=True" in done.stderr


def test_the_hook_ends_in_time_and_a_slow_install_goes_on(codex_home, tmp_path):
    """Codex stops a hook that runs too long and drops all it printed."""
    root = install(codex_home, "1.0.0")
    usual = start(root, codex_home).stdout
    script = root / "hosts" / "codex" / "session_start.py"
    text = script.read_text("utf-8")
    assert text.count("WAIT_SECONDS = 120\n") == 1
    script.write_text(
        text.replace("WAIT_SECONDS = 120\n", "WAIT_SECONDS = 1\n"), "utf-8"
    )
    release = tmp_path / "release"
    installed = codex_home / DATA / TAG / "installed"
    try:
        # reads to the end of both pipes: hangs if the install holds one
        done = start(root, codex_home, SLOW=str(release))
        assert not installed.exists()
    finally:
        release.touch()
    assert done.returncode == 0
    assert done.stdout.startswith(usual)
    (line,) = re.split(r"\n(?=- )", "\n" + done.stdout[len(usual) :])[1:]
    line = " ".join(line.split())
    for part in ("still being installed", "in some minutes", "Do not run `pip`"):
        assert part in line, part
    wait_for(installed.exists)
    (log,) = (codex_home / DATA).glob("install-*.log")
    assert "data=" in log.read_text("utf-8", errors="replace")


def test_a_log_is_cleared_a_day_later_and_not_before(codex_home):
    """The user asks again some minutes later, maybe in a new session: the log
    of an install that still runs or just failed has to be there."""
    root = install(codex_home, "1.0.0")
    data = codex_home / DATA
    data.mkdir(parents=True)
    for name, hours in (("install-1-old.log", 25), ("install-2-new.log", 1)):
        (data / name).write_text("printed", "utf-8")
        os.utime(data / name, (time.time() - hours * 3600,) * 2)
    assert start(root, codex_home).returncode == 0
    left = sorted(p.name for p in data.iterdir())
    assert left == ["bmcspec.py", "install-2-new.log"]


def test_an_install_does_not_need_its_log(codex_home, tmp_path, monkeypatch):
    hook = load("session_start")
    monkeypatch.setattr(hook.paths, "PLUGIN_ROOT", install(codex_home, "1.0.0"))
    # a name in a folder that does not exist: the log cannot be created
    monkeypatch.setattr(hook.secrets, "token_hex", lambda _: "no/folder")
    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(tmp_path / "packages"))
    monkeypatch.setenv("SLOW", str(tmp_path))  # there already: no waiting
    assert hook.install(tmp_path / "data") is True
    assert (tmp_path / "packages" / "installed").is_file()


def test_the_hook_waits_less_than_codex_allows():
    (group,) = json.loads((CODEX / "hooks.json").read_text("utf-8"))["hooks"][
        "SessionStart"
    ]
    assert load("session_start").WAIT_SECONDS <= group["hooks"][0]["timeout"] / 2


def test_an_install_that_cannot_start_still_prints_the_text(codex_home, tmp_path):
    root = install(codex_home, "1.0.0")
    in_the_way = tmp_path / "a file"
    in_the_way.write_text("", "utf-8")
    done = start(root, codex_home, PLUGIN_DATA=str(in_the_way / "data"))
    assert done.returncode == 0
    assert "bmc-spec" in done.stdout and "could not write" in done.stdout
    assert "still being installed" not in done.stdout


def test_an_interpreter_that_cannot_start_is_no_error(tmp_path, monkeypatch, capfd):
    hook = load("session_start")

    def refuse(*args, **kwargs):
        raise OSError("no such program")

    monkeypatch.setenv("BMC_TOOLKIT_DATA", str(tmp_path / "packages"))
    monkeypatch.setattr(hook.subprocess, "Popen", refuse)
    assert hook.install(tmp_path) is True  # nothing goes on in the background
    out, err = capfd.readouterr()
    assert out == "" and "no such program" in err
    assert list(tmp_path.iterdir()) == []


def test_the_install_does_not_run_in_the_users_folder(codex_home, tmp_path):
    """Python would import a `pip.py` lying there, and Windows would not let
    the user delete the folder while a slow install runs."""
    done = start(install(codex_home, "1.0.0"), codex_home, cwd=tmp_path)
    (folder,) = re.findall(r"^folder=(.+)$", done.stderr, re.M)
    assert Path(folder).resolve() == (codex_home / DATA).resolve()


def test_a_relative_data_folder_counts_from_the_users_folder(codex_home, tmp_path):
    root = install(codex_home, "1.0.0")
    done = start(root, codex_home, cwd=tmp_path, BMC_TOOLKIT_DATA="mine")
    (folder,) = re.findall(r"^data=(.+)$", done.stderr, re.M)
    assert Path(folder).resolve() == (tmp_path / "mine").resolve()


def test_outside_an_installed_copy_the_hook_says_nothing(tmp_path):
    root = tmp_path / "checkout"
    shutil.copytree(CODEX, root / "hosts" / "codex")
    done = run(root / "hosts" / "codex" / "session_start.py", "python")
    assert (done.returncode, done.stdout) == (0, "")
    assert "PLUGIN_DATA" in done.stderr


# ---------------------------------------------------------------- the text


def helper_path(text):
    return re.search(r'`python3? "([^"]+bmcspec\.py)" <command>', text).group(1)


def test_the_text_names_the_launcher_and_the_skill_file(codex_home):
    root = install(codex_home, "1.0.0")
    text = start(root, codex_home).stdout
    launcher = Path(helper_path(text))
    assert launcher.is_file()
    assert launcher == (codex_home / DATA / "bmcspec.py").resolve()
    assert "1.0.0" not in str(launcher).replace(str(codex_home), "")
    assert "\\" not in helper_path(text)
    skill = root / "skills" / "bmc-spec" / "SKILL.md"
    assert f"`{skill.resolve().as_posix()}`" in text
    assert not re.search(r"@[A-Z]+@", text)


@pytest.mark.parametrize("name", ["python", "python3"])
def test_the_text_uses_the_interpreter_that_ran_the_hook(codex_home, name):
    text = start(install(codex_home, "1.0.0"), codex_home, name).stdout
    assert f'`{name} "' in text
    other = {"python": "python3", "python3": "python"}[name]
    assert f'`{other} "' not in text


def test_the_text_says_what_the_model_needs(codex_home):
    raw = start(install(codex_home, "1.0.0"), codex_home).stdout
    text = " ".join(raw.split())
    skill = (ROOT / "skills" / "bmc-spec" / "SKILL.md").read_text("utf-8")
    last = re.findall(r"^## .*$", skill, re.M)[-1]
    assert f"`{last}`" in text
    for part in (
        "Use it before answering any question",
        "${CLAUDE_SKILL_DIR}/scripts/bmcspec.py",
        "One helper call per shell command",
        "outside the sandbox",
        "single quotes",
        "`--lines=454-531`",
        "--section '5.2'`",
        "Send it once more",
        "`catalog --family 'mctp'`",
        "not a permission problem",
        "never answer from memory",
        "without a source",
    ):
        assert part in text, part


def test_the_text_fits_what_codex_shows_of_a_hooks_output(codex_home):
    done = start(install(codex_home, "1.0.0"), codex_home)
    # room for a long home folder: the text holds a few paths
    assert len(done.stdout.encode()) < 5_000


# ------------------------------------------------------------ the launcher


def test_the_launcher_passes_everything_through(codex_home):
    start(install(codex_home, "1.0.0"), codex_home)
    launcher = codex_home / DATA / "bmcspec.py"
    done = run(launcher, "find", "a b", "--max", "3")
    packages = (codex_home / DATA).resolve() / TAG
    assert done.stdout.strip() == f"1.0.0 ['find', 'a b', '--max', '3'] {packages}"
    assert done.stderr.strip() == "to stderr"
    assert done.returncode == 5


@pytest.mark.parametrize("args", [["catalog", "IPMI"], ["catalog", "NO-SUCH"]])
def test_output_and_exit_code_are_those_of_the_shared_launcher(args, tmp_path):
    ours = load("session_start").write_launcher(tmp_path)
    shared = ROOT / "skills" / "bmc-spec" / "scripts" / "bmcspec.py"
    a, b = (run(script, *args, cwd=tmp_path) for script in (ours, shared))
    assert (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr)


def test_the_launcher_keeps_a_data_folder_the_user_set(codex_home):
    start(install(codex_home, "1.0.0"), codex_home)
    launcher = codex_home / DATA / "bmcspec.py"
    done = run(launcher, env={"BMC_TOOLKIT_DATA": "mine"})
    assert done.stdout.strip() == "1.0.0 [] mine"
    assert TAG in run(launcher, env={"BMC_TOOLKIT_DATA": ""}).stdout


def test_the_launcher_finds_the_packages_the_hook_installed(tmp_path):
    """Where the shared installer puts them is where the helper looks."""
    ours = load("session_start").write_launcher(tmp_path)
    packages = tmp_path / TAG / "site-packages"
    packages.mkdir(parents=True)
    (packages / "sitecustom_probe.py").write_text("", "utf-8")
    code = (
        "import runpy, sys\n"
        f"sys.argv = [{str(ours)!r}, '--help']\n"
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


def test_after_an_update_the_same_path_runs_the_new_version(codex_home):
    first = helper_path(start(install(codex_home, "1.0.0"), codex_home).stdout)
    root = install(codex_home, "1.1.0")
    # between the update and the next session with a trusted hook
    done = run(first, "catalog")
    assert (done.returncode, done.stdout) == (2, "")
    (line,) = done.stderr.splitlines()
    assert "new session" in line and "/hooks" in line
    assert "Tell the user" in line  # the model alone reads it
    assert helper_path(start(root, codex_home).stdout) == first
    assert run(first).stdout.startswith("1.1.0 ")


def test_a_launcher_in_use_is_replaced_a_moment_later(tmp_path, monkeypatch):
    """Windows refuses the rename while another session starts the old one."""
    hook = load("session_start")
    (tmp_path / "bmcspec.py").write_text("old", "utf-8")
    real, calls = os.replace, []

    def busy_twice(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise PermissionError(13, "in use")
        real(src, dst)

    monkeypatch.setattr(hook.os, "replace", busy_twice)
    monkeypatch.setattr(hook.time, "sleep", lambda _: None)
    assert "PLUGIN_ROOT" in hook.write_launcher(tmp_path).read_text("utf-8")
    monkeypatch.setattr(hook.os, "replace", lambda *_: calls.index("never"))
    assert hook.write_launcher(tmp_path)  # unchanged: nothing to replace


def test_an_unchanged_launcher_is_not_written_again(codex_home):
    root = install(codex_home, "1.0.0")
    start(root, codex_home)
    launcher = codex_home / DATA / "bmcspec.py"
    os.utime(launcher, (1, 1))
    start(root, codex_home)
    assert launcher.stat().st_mtime == 1
    assert [p.name for p in (codex_home / DATA).iterdir()] == ["bmcspec.py"]


# ---------------------------------------------------------------- the rule


def rule_of(text):
    """The rule's fields. The printed text is also valid Python."""
    seen = []
    exec(text, {"prefix_rule": lambda **fields: seen.append(fields)})
    (fields,) = seen
    return fields


def test_the_rule_names_the_launcher_the_text_names_and_no_other(codex_home):
    root = install(codex_home, "1.0.0")
    done = run(root / "hosts" / "codex" / "allow_rule.py")
    assert done.returncode == 0, done.stderr
    # printed before the first session, it says the launcher is not there yet
    assert "session" in done.stderr
    path = helper_path(start(root, codex_home).stdout)
    fields = rule_of(done.stdout)
    assert fields["pattern"] == [["python", "python3"], path]
    assert fields["decision"] == "allow"
    again = run(root / "hosts" / "codex" / "allow_rule.py")
    assert (again.stdout, again.stderr) == (done.stdout, "")


def test_the_rule_is_the_same_after_an_update(codex_home):
    rules = {
        run(install(codex_home, v) / "hosts" / "codex" / "allow_rule.py").stdout
        for v in ("1.0.0", "1.1.0")
    }
    assert len(rules) == 1 and "" not in rules


def test_the_rule_is_ascii_whatever_the_path():
    """A shell's redirection may use any encoding."""
    allow_rule = load("allow_rule")
    path = "C:/Users/\u738b \xe9\U0001f600/.codex/plugins/data/x/bmcspec.py"
    text = allow_rule.rule(path, True)
    assert text.isascii() and "\\x" not in text
    assert rule_of(text)["pattern"][1] == path


@pytest.mark.parametrize(
    "path, windows",
    [
        ("//server/share/.codex/plugins/data/x/bmcspec.py", True),
        ("//?/C:/Users/you/.codex/plugins/data/x/bmcspec.py", True),
        ("/home/you/bmcspec.py", True),
        ("C:/Users/a$b/bmcspec.py", True),
        ("C:/Users/a`b/bmcspec.py", True),
        ("C:/Users/a\u201cb/bmcspec.py", True),
        ("home/you/bmcspec.py", False),
        ('/home/a"b/bmcspec.py', False),
        ("/home/a$b/bmcspec.py", False),
        ("/home/a`b/bmcspec.py", False),
        ("/home/a\\b/bmcspec.py", False),
        ("/home/a\nb/bmcspec.py", False),
    ],
    ids=range(12),
)
def test_a_path_no_shell_takes_literally_gets_no_rule(path, windows, capsys):
    allow_rule = load("allow_rule")
    assert allow_rule.print_rule(path, windows) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("No rule printed: ") and len(err.splitlines()) == 1


def test_a_plain_path_gets_a_rule(capsys):
    allow_rule = load("allow_rule")
    for path, windows in (
        ("C:/Users/Ann B.c+d/bmcspec.py", True),
        ("/home/you/bmcspec.py", False),
    ):
        assert allow_rule.print_rule(path, windows) == 0
        assert rule_of(capsys.readouterr().out)["pattern"][1] == path


def test_no_rule_for_a_copy_codex_did_not_install():
    done = run(CODEX / "allow_rule.py")
    assert (done.returncode, done.stdout) == (1, "")
    assert "installed copy" in done.stderr
    assert run(CODEX / "allow_rule.py", "--help").returncode == 2


def why_codex_cannot_run():
    """A `codex` on PATH may be the Windows install as WSL sees it, which
    does not start there."""
    if shutil.which("codex") is None:
        return "codex is not on PATH"
    done = subprocess.run(
        [shutil.which("codex"), "--version"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return f"codex does not start: {done.stderr.strip()}" if done.returncode else None


def test_codex_itself_reads_the_rule(tmp_path):
    reason = why_codex_cannot_run()
    if reason:
        pytest.skip(reason)
    allow_rule = load("allow_rule")
    path = "C:/Users/\u738b \xe9\U0001f600/bmcspec.py"
    rules = tmp_path / "bmc-toolkit.rules"
    rules.write_text(allow_rule.rule(path, True), "utf-8")
    command = [shutil.which("codex"), "execpolicy", "check", "--rules", str(rules)]
    for argv, allowed in (
        (["python", path, "catalog"], True),
        (["python3", path], True),
        (["python", path + "x"], False),
        (["python", "-c", path], False),
    ):
        done = subprocess.run(
            [*command, "--", *argv],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert done.returncode == 0, done.stderr
        assert (json.loads(done.stdout).get("decision") == "allow") is allowed, argv


# ----------------------------------------------------------- the documents


def test_the_documents_that_name_the_other_host_name_codex_too():
    for name in (
        "README.md",
        "docs/COMMANDS.md",
        "CONTRIBUTING.md",
        "CONVENTIONS.md",
        "CLAUDE.md",
        ".github/ISSUE_TEMPLATE/wrong-answer.yml",
    ):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert re.search(r"\bcodex\b", text, re.I), name


def test_the_adapters_readme_covers_what_a_user_needs():
    text = (CODEX / "README.md").read_text(encoding="utf-8")
    sections = re.findall(r"^## (.+)$", text, re.M)
    assert sections == [
        "Install",
        "Trust the hook",
        "Let the helper run",
        "Update and remove",
        "What differs from Claude Code",
        "How it was measured",
    ]
    assert "codex plugin marketplace add ianmhuang/bmc-toolkit" in text
    assert "codex plugin add bmc-toolkit@bmc-toolkit" in text


@pytest.mark.parametrize("name", ["README.md", "hosts/codex/README.md"])
def test_the_install_steps_upgrade_the_marketplace_before_the_plugin(name):
    # Without that step Codex clones the plugin again in the first session and
    # drops the trust the user just gave the hook.
    text = (ROOT / name).read_text(encoding="utf-8")
    steps = [
        "codex plugin marketplace add ianmhuang/bmc-toolkit",
        "codex plugin marketplace upgrade bmc-toolkit",
        "codex plugin add bmc-toolkit@bmc-toolkit",
    ]
    places = [text.find(step) for step in steps]
    assert -1 not in places and places == sorted(places)
    assert "Hooks need review" in text


def test_the_adapters_readme_says_what_the_rule_lets_through():
    text = " ".join((CODEX / "README.md").read_text(encoding="utf-8").split())
    rule = text.split("## Let the helper run")[1].split("## Update and remove")[0]
    assert "every subcommand" in rule and "`refresh --write`" in rule
    hook = text.split("## Trust the hook")[1].split("## Let the helper run")[0]
    assert "120 seconds" in hook and "`install-*.log`" in hook
    disk = (ROOT / "docs" / "COMMANDS.md").read_text(encoding="utf-8")
    log = "`install-<pid>-<token>.log` into the data directory"
    assert "writes the launcher `bmcspec.py`" in disk and log in disk
