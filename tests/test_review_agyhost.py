"""Acceptance tests for the agy Host Adapter (AC-6, AC-7, AC-8).

The SessionStart hook is the script the repository's root ``hooks.json``
names, run as agy runs it: a subprocess whose home folder is a temp folder.
pip is kept off the network (``PIP_NO_INDEX``), so the install fails or, with
no pip at all, cannot start; either way the hook has to exit 0, print one
JSON object, and leave the folder it would install into behind.
"""

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"
SHARED_LAUNCHER = ROOT / "skills" / "bmc-spec" / "scripts" / "bmcspec.py"
PROBE = "review_agy_probe"
VERSION = f"{sys.version_info.major}.{sys.version_info.minor}"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    # AC-3: the adapter's files were deleted; nothing of it is left to test.
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)


def env_for(home, **extra):
    """The environment of an agy session of a user whose home is ``home``."""
    dropped = ("BMC_TOOLKIT_DATA", "CLAUDE_PLUGIN_DATA", "PLUGIN_DATA")
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in dropped and not key.startswith("PIP_")
    }
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        BMC_SPEC_LIBRARY=str(home / "library"),
        PIP_NO_INDEX="1",
        PIP_CONFIG_FILE=os.devnull,
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    env.update({key: str(value) for key, value in extra.items()})
    return env


def run(argv, *, env, cwd=ROOT):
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


def commands_of(node, event, inside=False):
    """Every ``command`` string below a key named ``event``."""
    if isinstance(node, dict):
        for key, value in node.items():
            if inside and key == "command" and isinstance(value, str):
                yield value
            else:
                yield from commands_of(value, event, inside or key == event)
    elif isinstance(node, list):
        for item in node:
            yield from commands_of(item, event, inside)


def session_start_script():
    """The script agy's SessionStart hook runs, from the root hooks.json."""
    hooks = json.loads((ROOT / "hooks.json").read_text("utf-8"))
    commands = list(commands_of(hooks, "SessionStart"))
    assert len(commands) == 1, commands
    scripts = set(re.findall(r"\./(\S+?\.py)", commands[0]))
    assert len(scripts) == 1, commands[0]  # python and python3: one script
    script = ROOT / scripts.pop()
    assert script.is_file(), script
    return script


def one_json_object(done):
    assert done.returncode == 0, done.stderr
    assert isinstance(json.loads(done.stdout), dict), done.stdout
    return done


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """One SessionStart in a fresh home: (home, the hook's result)."""
    home = tmp_path_factory.mktemp("agy-home")
    return home, run([session_start_script()], env=env_for(home))


def package_folder(home):
    """The one folder the hook made for the packages."""
    made = sorted((home / ".bmc-toolkit" / "agy").iterdir())
    assert len(made) == 1 and made[0].is_dir(), made
    return made[0]


# ------------------------------------------------------------------ AC-8


def test_the_agy_manifest_carries_the_plugin_version():
    host = tomllib.loads((AGY / "host.toml").read_text(encoding="utf-8"))
    ours = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    theirs = json.loads((ROOT / host["manifest"]).read_text("utf-8"))
    assert theirs["version"] == ours["version"]


# ------------------------------------------------------------------ AC-6


def test_the_hook_script_belongs_to_the_adapter():
    host = tomllib.loads((AGY / "host.toml").read_text(encoding="utf-8"))
    script = session_start_script().relative_to(ROOT).as_posix()
    assert script in host["files"] and "hooks.json" in host["files"]


def test_the_hook_prints_one_json_object_and_the_rest_on_stderr(session):
    home, done = session
    one_json_object(done)
    # What the installer had to say (installed, or failed and how to do it
    # by hand) names the folder, and it is on stderr.
    assert package_folder(home).name in done.stderr


def test_the_hook_installs_per_user_per_platform_and_python_version(session):
    home, _ = session
    folder = package_folder(home)
    assert sys.platform in folder.name
    assert re.search(rf"(?<![0-9.]){re.escape(VERSION)}(?![0-9])", folder.name)
    # Outside the Library: neither the default one nor the one named.
    assert not (home / ".bmc-specs").exists()
    assert not (home / "library").exists()


def test_the_hook_exits_0_when_the_install_cannot_start(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".bmc-toolkit").write_text("in the way\n", encoding="utf-8", newline="")
    done = one_json_object(run([session_start_script()], env=env_for(home)))
    assert done.stderr.strip()


def test_the_hook_installs_where_the_user_said(tmp_path):
    home, mine = tmp_path / "home", tmp_path / "mine"
    home.mkdir()
    env = env_for(home, BMC_TOOLKIT_DATA=mine)
    one_json_object(run([session_start_script()], env=env))
    assert mine.is_dir()
    assert not (home / ".bmc-toolkit").exists()


# ------------------------------------------------------------------ AC-7


def test_the_launcher_finds_the_folder_without_an_environment_variable(
    session, tmp_path
):
    home, _ = session
    packages = package_folder(home) / "site-packages"
    packages.mkdir(exist_ok=True)
    (packages / f"{PROBE}.py").write_text("", encoding="utf-8", newline="")
    code = (
        "import runpy, sys\n"
        f"sys.argv = [{str(AGY / 'bmcspec.py')!r}, 'library']\n"
        "try:\n"
        "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
        "except SystemExit as stop:\n"
        "    assert not stop.code, stop.code\n"
        f"import {PROBE}\n"
        f"print({PROBE}.__file__)\n"
    )
    env = env_for(home, BMC_SPEC_LIBRARY=tmp_path / "library")
    done = run(["-c", code], env=env, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    found = Path(done.stdout.strip().splitlines()[-1])
    assert os.path.samefile(found.parent, packages), found


@pytest.mark.parametrize(
    ("args", "succeeds"),
    [
        (["library"], True),
        (["--help"], True),
        (["catalog", "--family", "ipmi"], True),
        (["catalog", 'no such|doc; "x" $y & z'], False),
        (["catalog", "--table", "--family", "ipmi"], False),
        (["no-such-command"], False),
    ],
    ids=["library", "help", "catalog", "odd-argument", "refused", "unknown"],
)
def test_arguments_output_and_exit_code_pass_through(args, succeeds, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = env_for(home)
    ours = run([AGY / "bmcspec.py", *args], env=env, cwd=tmp_path)
    theirs = run([SHARED_LAUNCHER, *args], env=env, cwd=tmp_path)
    assert (theirs.returncode == 0) is succeeds, theirs.stderr
    assert ours.returncode == theirs.returncode
    assert ours.stdout == theirs.stdout
    assert ours.stderr == theirs.stderr
    if args[0] == "catalog" and len(args) == 2:
        assert args[1] in ours.stdout  # the argument arrived whole
