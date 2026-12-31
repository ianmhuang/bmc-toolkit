"""Acceptance tests for the Codex Host Adapter (AC-1, AC-3 to AC-7).

The hook is the command the Codex manifest's hooks file gives, run as Codex
runs it: a subprocess that gets ``PLUGIN_ROOT`` and ``PLUGIN_DATA``. It runs
twice over: from the repository with the real shared installer and pip kept
off the network, and from an installed copy (``plugins/cache/<marketplace>/
<plugin>/<version>`` of a Codex home in a temp folder) that holds the
adapter's own files beside a stand-in installer and a stand-in helper, so
that an update and a failed install can be played.

The launcher and the rule are taken from what the user and the model get: the
command in the hook's text and the output of ``hosts/codex/allow_rule.py``.
Nothing here needs Codex, the network or a Library.
"""

import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODEX = ROOT / "hosts" / "codex"
HOST_TOML = CODEX / "host.toml"
SHARED = ("bmc_toolkit", "skills", "hooks", ".claude-plugin")
SHARED_LAUNCHER = Path("skills") / "bmc-spec" / "scripts" / "bmcspec.py"
MARKETPLACE = PLUGIN = "bmc-toolkit"
PYTHON_VERSION = f"{sys.version_info.major}.{sys.version_info.minor}"
DROPPED = (
    "PLUGIN_ROOT",
    "PLUGIN_DATA",
    "BMC_TOOLKIT_DATA",
    "CLAUDE_PLUGIN_ROOT",
    "CLAUDE_PLUGIN_DATA",
    "REVIEW_INSTALL_FAILS",
)
ODD = 'no such|doc; "x" $y & z'

# Stand-in for hooks/install_deps.py: says where it was told to install, on
# stderr, and prints one line the way the real one prints its message.
INSTALLER = '''\
"""Stand-in for the shared installer."""

import json
import os
import sys


def main():
    print("REVIEW-INSTALLER-OUTPUT")
    into = os.environ.get("BMC_TOOLKIT_DATA", "")
    sys.stderr.write("REVIEW-INSTALL-INTO=" + json.dumps(into) + "\\n")
    how = os.environ.get("REVIEW_INSTALL_FAILS", "")
    if how == "raise":
        raise RuntimeError("REVIEW-INSTALLER-OUTPUT no network")
    if how == "exit":
        sys.exit(3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

# Stand-in for skills/bmc-spec/scripts/bmcspec.py: says which version it is,
# what it was given, and ends with a code of its own.
HELPER = """\
import json
import os
import sys

said = {
    "version": "@VERSION@",
    "argv": sys.argv[1:],
    "data": os.environ.get("BMC_TOOLKIT_DATA", ""),
}
print(json.dumps(said))
sys.stderr.write("REVIEW-HELPER-STDERR\\n")
sys.exit(7)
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


def host():
    return tomllib.loads(HOST_TOML.read_text(encoding="utf-8"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def env_for(tmp, **extra):
    """An environment without the variables of any Host, with pip kept off
    the network and the Library in the temp folder."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in DROPPED and not key.startswith("PIP_")
    }
    env.update(
        BMC_SPEC_LIBRARY=str(tmp / "library"),
        PIP_NO_INDEX="1",
        PIP_CONFIG_FILE=os.devnull,
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    env.update({key: str(value) for key, value in extra.items()})
    return env


def run(argv, *, env, cwd):
    return subprocess.run(
        [sys.executable, *map(str, argv)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )


def commands_in(hooks):
    """Every command of a hooks file's ``hooks`` table."""
    return [
        handler["command"]
        for groups in hooks.values()
        for group in groups
        for handler in group["hooks"]
    ]


def scripts_in(command):
    """The files below the plugin's root that a hook command names."""
    return set(re.findall(r"\$\{[A-Z_]+\}/([^\"\s]+)", command))


def codex_hooks(root):
    """(repo-relative name, ``hooks`` table) of the file the manifest names."""
    manifest = read_json(root / ".codex-plugin" / "plugin.json")
    name = Path(manifest["hooks"]).as_posix()
    return name, read_json(root / name)["hooks"]


def alternatives(root):
    """How Codex may start the SessionStart hook of the plugin at ``root``:
    (interpreter name, script, arguments) for each side of ``||``."""
    _, hooks = codex_hooks(root)
    (command,) = commands_in({"SessionStart": hooks["SessionStart"]})

    def filled(word):
        return re.sub(r"\$\{[A-Z_]*ROOT\}", lambda _: str(root), word)

    found = []
    for side in command.split("||"):
        name, script, *args = shlex.split(side)
        found.append((name, Path(filled(script)), [filled(arg) for arg in args]))
    return found


def start(root, data, tmp, name=None, **extra):
    """One session start: the hook, with the variables Codex gives it."""
    sides = alternatives(root)
    chosen = [side for side in sides if name in (None, side[0])]
    assert chosen, (name, sides)
    _, script, args = chosen[0]
    env = env_for(tmp, PLUGIN_ROOT=root, PLUGIN_DATA=data, **extra)
    return run([script, *args], env=env, cwd=tmp)


CALL = re.compile(r'\b(python3?) +(?:"([^"\n`]+\.py)"|([^\s"`]+\.py))(?=[\s`])')


def helper_call(text):
    """(interpreter name, launcher path) of the one helper command that the
    hook's text gives."""
    calls = {(found[1], found[2] or found[3]) for found in CALL.finditer(text)}
    assert len(calls) == 1, (calls, text)
    return calls.pop()


def data_of(codex_home):
    """The data folder Codex names to the plugin's hooks."""
    return codex_home / "plugins" / "data" / f"{PLUGIN}-{MARKETPLACE}"


def installed(codex_home, version):
    """The plugin as Codex keeps it after installing ``version``: the copy of
    another version is gone. The adapter's files are the repository's."""
    versions = codex_home / "plugins" / "cache" / MARKETPLACE / PLUGIN
    if versions.exists():
        shutil.rmtree(versions)
    root = versions / version
    for name in host()["files"]:
        if name.startswith("tests/"):
            continue
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    write(root / SHARED_LAUNCHER, HELPER.replace("@VERSION@", version))
    write(root / "skills" / "bmc-spec" / "SKILL.md", "# stand-in\n")
    write(root / "hooks" / "install_deps.py", INSTALLER)
    write(root / "requirements.txt", "")
    return root


def install_folder(done):
    """Where the stand-in installer was told to install."""
    mark = "REVIEW-INSTALL-INTO="
    (line,) = [ln for ln in done.stderr.splitlines() if ln.startswith(mark)]
    folder = json.loads(line[len(mark) :])
    assert folder, "the installer got no BMC_TOOLKIT_DATA"
    return Path(folder)


def names_system_and_python(folder):
    return sys.platform in folder.name and re.search(
        rf"(?<![0-9.]){re.escape(PYTHON_VERSION)}(?![0-9])", folder.name
    )


@pytest.fixture
def home(tmp_path):
    """A Codex home folder; its name holds a space."""
    folder = tmp_path / "codex home"
    folder.mkdir()
    return folder


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    """One session start of the repository's own files, with the real shared
    installer and pip off the network: (temp folder, data folder, result)."""
    tmp = tmp_path_factory.mktemp("codex-real")
    data = data_of(tmp / "codex home")
    return tmp, data, start(ROOT, data, tmp)


# ------------------------------------------------------------------ AC-1


def test_the_adapter_is_the_files_named_and_lists_them_all():
    described = host()
    files = set(described["files"])
    fixed = {".agents/plugins/marketplace.json", ".codex-plugin/plugin.json"}
    assert fixed <= files
    assert described["manifest"] == ".codex-plugin/plugin.json"
    for name in files:
        assert (ROOT / name).is_file(), name
    folder = {
        path.relative_to(ROOT).as_posix()
        for path in CODEX.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert folder <= files, sorted(folder - files)
    # what is left is its own tests, and there is at least one
    rest = files - folder - fixed
    assert rest, "the adapter lists no test of its own"
    for name in rest:
        assert re.fullmatch(r"tests/test_[a-z0-9_]+\.py", name), name


def test_the_codex_manifest_carries_the_plugin_version():
    ours = read_json(ROOT / ".claude-plugin" / "plugin.json")
    theirs = read_json(ROOT / host()["manifest"])
    assert (theirs["name"], theirs["version"]) == (ours["name"], ours["version"])


def test_no_shared_file_names_codex():
    inside = [name for name in host()["files"] if Path(name).parts[0] in SHARED]
    assert inside == []
    word = re.compile(r"(?<![a-z0-9])codex(?![a-z0-9])", re.I)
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


def test_the_shared_parts_run_without_any_file_of_the_adapter(tmp_path):
    files = host()["files"]
    copy = tmp_path / "plugin"
    for top in SHARED:
        skipped = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROOT / top, copy / top, ignore=skipped)
    shutil.copyfile(ROOT / "requirements.txt", copy / "requirements.txt")
    assert not any((copy / name).exists() for name in files)
    env = env_for(tmp_path)
    listing = ["catalog", "--family", "ipmi"]
    whole = run([ROOT / SHARED_LAUNCHER, *listing], env=env, cwd=tmp_path)
    alone = run([copy / SHARED_LAUNCHER, *listing], env=env, cwd=tmp_path)
    assert alone.returncode == 0, alone.stderr
    assert alone.stdout == whole.stdout and "IPMI" in alone.stdout
    # Claude Code's own hooks find their scripts there
    for command in commands_in(read_json(copy / "hooks" / "hooks.json")["hooks"]):
        for script in scripts_in(command):
            assert (copy / script).is_file(), script


# ------------------------------------------------------------------ AC-3


def test_the_manifest_names_the_adapters_own_hooks_file():
    name, hooks = codex_hooks(ROOT)
    files = set(host()["files"])
    assert name in files and name != "hooks/hooks.json"
    assert list(hooks) == ["SessionStart"]
    ours = commands_in(hooks)
    assert ours
    theirs = commands_in(read_json(ROOT / "hooks" / "hooks.json")["hooks"])
    shared_scripts = set().union(*map(scripts_in, theirs))
    assert theirs and shared_scripts
    for command in ours:
        assert command not in theirs
        assert "CLAUDE" not in command
        named = scripts_in(command)
        assert named and named <= files, named
        assert not named & shared_scripts, named


# ------------------------------------------------------------------ AC-4


def test_the_hook_exits_0_and_prints_its_text_when_pip_cannot_install(real):
    _, _, done = real
    assert done.returncode == 0, done.stderr
    assert "bmc-spec" in done.stdout
    assert len(done.stdout.encode("utf-8")) <= 6000


def test_the_packages_go_below_the_data_folder_per_system_and_python(real):
    tmp, data, done = real
    folders = [path for path in data.iterdir() if path.is_dir()]
    assert len(folders) == 1, folders
    (folder,) = folders
    assert names_system_and_python(folder), folder.name
    # what the installer and pip had to say names that folder: it is on
    # stderr and not in the text for the model
    assert folder.name in done.stderr
    assert folder.name not in done.stdout
    assert not (tmp / "library").exists()


def test_the_installer_is_given_a_folder_of_the_data_folder(home, tmp_path):
    data = data_of(home)
    done = start(installed(home, "1.0.0"), data, tmp_path)
    assert done.returncode == 0, done.stderr
    into = install_folder(done)
    assert into.resolve().parent == data.resolve()
    assert names_system_and_python(into), into.name
    assert "REVIEW-INSTALLER-OUTPUT" not in done.stdout


@pytest.mark.parametrize("how", ["raise", "exit", "missing"])
def test_a_failed_install_changes_neither_the_exit_code_nor_the_text(
    home, tmp_path, how
):
    root, data = installed(home, "1.0.0"), data_of(home)
    good = start(root, data, tmp_path)
    if how == "missing":
        (root / "hooks" / "install_deps.py").unlink()
        bad = start(root, data, tmp_path)
    else:
        bad = start(root, data, tmp_path, REVIEW_INSTALL_FAILS=how)
    assert good.returncode == 0, good.stderr
    assert bad.returncode == 0, bad.stderr
    assert "bmc-spec" in good.stdout
    assert bad.stdout == good.stdout
    assert "REVIEW-INSTALLER-OUTPUT" not in bad.stdout


# ------------------------------------------------------------------ AC-5


def test_the_launcher_is_in_the_data_folder_at_a_path_without_the_version(
    home, tmp_path
):
    data = data_of(home)
    done = start(installed(home, "1.0.0"), data, tmp_path)
    assert done.returncode == 0, done.stderr
    launcher = Path(helper_call(done.stdout)[1])
    assert launcher.is_file()
    assert launcher.resolve().parent == data.resolve()
    below = launcher.resolve().relative_to(home.resolve()).as_posix()
    assert "1.0.0" not in below


def test_arguments_output_and_exit_code_pass_through_the_launcher(home, tmp_path):
    done = start(installed(home, "1.0.0"), data_of(home), tmp_path)
    _, launcher = helper_call(done.stdout)
    args = ["find", "a b", "--max", "3", "x;y|z", "--lines=454-531", "'5.2'", ODD]
    ran = run([launcher, *args], env=env_for(tmp_path), cwd=tmp_path)
    assert ran.returncode == 7
    assert len(ran.stdout.splitlines()) == 1, ran.stdout
    said = json.loads(ran.stdout)
    assert (said["version"], said["argv"]) == ("1.0.0", args)
    assert ran.stderr.strip() == "REVIEW-HELPER-STDERR"
    # the helper is sent to the folder the hook's installer was given
    assert Path(said["data"]).resolve() == install_folder(done).resolve()


@pytest.mark.parametrize(
    ("args", "succeeds"),
    [
        (["--help"], True),
        (["catalog", "--family", "ipmi"], True),
        (["catalog", ODD], None),
        (["no-such-command"], False),
    ],
    ids=["help", "catalog", "odd-argument", "unknown"],
)
def test_the_launcher_gives_what_the_shared_helper_gives(
    real, tmp_path, args, succeeds
):
    _, _, done = real
    _, launcher = helper_call(done.stdout)
    env = env_for(tmp_path)
    ours = run([launcher, *args], env=env, cwd=tmp_path)
    theirs = run([ROOT / SHARED_LAUNCHER, *args], env=env, cwd=tmp_path)
    if succeeds is not None:
        assert (theirs.returncode == 0) is succeeds, theirs.stderr
    assert theirs.stdout.strip() or theirs.stderr.strip()
    assert ours.returncode == theirs.returncode
    assert ours.stdout == theirs.stdout
    assert ours.stderr == theirs.stderr
    if args[-1] == ODD:
        assert ODD in ours.stdout + ours.stderr  # the argument arrived whole


def test_after_an_update_the_same_path_runs_the_new_version(home, tmp_path):
    data, env = data_of(home), env_for(tmp_path)
    first = start(installed(home, "1.0.0"), data, tmp_path)
    _, launcher = helper_call(first.stdout)
    before = run([launcher, "catalog"], env=env, cwd=tmp_path)
    assert json.loads(before.stdout)["version"] == "1.0.0"

    root = installed(home, "1.1.0")  # the update: the old copy is gone
    stale = run([launcher, "catalog"], env=env, cwd=tmp_path)
    assert stale.returncode == 2
    assert stale.stdout == ""
    lines = stale.stderr.strip().splitlines()
    assert len(lines) == 1, stale.stderr
    assert "/hooks" in lines[0]
    assert re.search(r"new session", lines[0], re.I), lines[0]

    second = start(root, data, tmp_path)  # one new session
    assert second.returncode == 0, second.stderr
    assert helper_call(second.stdout)[1] == launcher
    after = run([launcher, "catalog"], env=env, cwd=tmp_path)
    assert after.returncode == 7
    assert json.loads(after.stdout)["version"] == "1.1.0"


# ------------------------------------------------------------------ AC-6


def test_each_way_to_start_the_hook_names_its_own_interpreter(home, tmp_path):
    root, data = installed(home, "1.0.0"), data_of(home)
    sides = alternatives(root)
    assert [name for name, _, _ in sides] == ["python", "python3"]
    scripts = {script for _, script, _ in sides}
    assert len(scripts) == 1 and scripts.pop().is_file()
    for name, _, _ in sides:
        done = start(root, data, tmp_path, name=name)
        assert done.returncode == 0, done.stderr
        # one command, with this name and no other
        assert helper_call(done.stdout)[0] == name


def test_the_text_says_what_the_model_needs(home, tmp_path):
    root = installed(home, "1.0.0")
    done = start(root, data_of(home), tmp_path)
    assert done.returncode == 0, done.stderr
    assert len(done.stdout.encode("utf-8")) <= 6000
    text = " ".join(done.stdout.split())
    # when to use the skill, by its name and its subjects
    assert "bmc-spec" in text
    assert "IPMI" in text and "OpenBMC" in text
    # where SKILL.md is: the file of this installed copy
    skill = root / "skills" / "bmc-spec" / "SKILL.md"
    spellings = {
        str(skill),
        skill.as_posix(),
        str(skill.resolve()),
        skill.resolve().as_posix(),
    }
    assert any(spelling in done.stdout for spelling in spellings), text
    # the command that stands for the ${CLAUDE_SKILL_DIR} one runs a file
    assert "${CLAUDE_SKILL_DIR}" in text
    name, launcher = helper_call(done.stdout)
    assert name == "python" and Path(launcher).is_file()
    assert re.search(r"one helper call per (shell )?command", text, re.I)
    assert "outside the sandbox" in text
    assert re.search(r"\bquotes\b", text)


# ------------------------------------------------------------------ AC-7


def print_rule(root, tmp):
    """``allow_rule.py`` of the installed copy as the user runs it: from a
    shell that has none of the variables a hook gets."""
    script = root / "hosts" / "codex" / "allow_rule.py"
    return run([script], env=env_for(tmp), cwd=tmp)


def rules_in(text):
    """The fields of every ``prefix_rule(...)`` in ``text``. The rule language
    writes a call with keyword arguments and literals as Python does."""
    rules = []
    for node in ast.parse(text).body:
        assert isinstance(node, ast.Expr) and isinstance(node.value, ast.Call), text
        call = node.value
        assert isinstance(call.func, ast.Name) and call.func.id == "prefix_rule"
        assert not call.args, text
        rules.append({kw.arg: ast.literal_eval(kw.value) for kw in call.keywords})
    return rules


def test_the_rule_allows_the_launcher_of_the_text_and_no_other_file(home, tmp_path):
    root = installed(home, "1.0.0")
    done = start(root, data_of(home), tmp_path)
    _, launcher = helper_call(done.stdout)
    printed = print_rule(root, tmp_path)
    assert printed.returncode == 0, printed.stderr
    rules = rules_in(printed.stdout)
    assert rules, printed.stdout
    interpreters = set()
    for rule in rules:
        assert rule["decision"] == "allow"
        first, *rest = rule["pattern"]
        interpreters |= {first} if isinstance(first, str) else set(first)
        # the launcher, spelled as the text spells it, and nothing behind it
        assert rest == [launcher], rule
    assert interpreters == {"python", "python3"}
    assert Path(launcher).is_file()


def test_the_rule_is_the_same_after_a_plugin_update(home, tmp_path):
    root = installed(home, "1.0.0")
    assert start(root, data_of(home), tmp_path).returncode == 0
    before = print_rule(root, tmp_path)
    after = print_rule(installed(home, "1.1.0"), tmp_path)
    assert before.returncode == 0, before.stderr
    assert after.returncode == 0, after.stderr
    assert rules_in(before.stdout)
    assert after.stdout == before.stdout


UNSAFE_NAMES = {
    "dollar": "co$dex",
    "backtick": "co`dex",
    "double-quote": 'co"dex',
    "backslash": "co\\dex",
}


@pytest.mark.parametrize("label", sorted(UNSAFE_NAMES))
def test_a_home_folder_no_shell_takes_literally_gets_no_rule(tmp_path, label):
    assert HOST_TOML.is_file()
    if os.name == "nt" and label in ("double-quote", "backslash"):
        pytest.skip("not a folder name on Windows")
    try:
        root = installed(tmp_path / UNSAFE_NAMES[label], "1.0.0")
    except OSError as error:
        pytest.skip(f"this file system refuses the name: {error}")
    printed = print_rule(root, tmp_path)
    assert printed.returncode == 1, printed.stdout
    assert printed.stdout == ""
    assert printed.stderr.strip()
