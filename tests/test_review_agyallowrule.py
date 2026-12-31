"""Acceptance tests for the agy permission rule (AC-10).

``hosts/agy/allow_rule.py`` prints the rule a user puts into agy's settings;
what it prints is tested for this machine, from the repository and from a
copy in a folder whose name holds a space. The rule depends on the operating
system the script runs on, so the rule for the other one is also built
directly (``pattern(launcher, windows)``): the Windows rule and the POSIX rule
both have to hold under PowerShell, sh and bash.
"""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"
POSIX = "/home/you/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"
WINDOWS = r"C:\Users\you\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"
ELSEWHERE = {
    "posix": "/tmp/bmc-toolkit/hosts/agy/bmcspec.py",
    "windows": r"C:\Temp\bmc-toolkit\hosts\agy\bmcspec.py",
}

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    # AC-3: the adapter's files were deleted; nothing of it is left to test.
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)

# One helper call with literal arguments, as rules/AGENTS.md asks for them.
LITERAL = (
    "catalog",
    "catalog --family ipmi",
    'find IPMI "Get Device ID" --max 5',
    "find IPMI '^C1h$' --regex",
    "grep bmcweb '[\"PowerState\"]'",
    "invocation ipmi \"netfn:1=0x04\" 'sensor_number:1=<sensor_number>'",
)

# What follows a helper call and must not run, or must not be read by a shell.
SECOND_COMMAND = {
    "semicolon": "catalog; hostname",
    "and": "catalog && hostname",
    "or": "catalog || hostname",
    "background": "catalog & hostname",
    "pipe": "catalog | hostname",
    "line-break": "catalog\nhostname",
    "crlf": "catalog\r\nhostname",
    "redirect-out": "catalog > out.txt",
    "redirect-in": "catalog < in.txt",
    "substitution": "find IPMI $(hostname)",
    "substitution-in-quotes": 'find IPMI "$(hostname)"',
    "backtick": "find IPMI `hostname`",
    "backtick-in-quotes": 'find IPMI "`hostname`"',
    "escaped-quote-in-quotes": 'find IPMI "a\\" ; hostname ; \\""',
}

# In sh and bash a backslash outside quotes makes the next quote an ordinary
# character, so the quote the rule would read as opening a string opens
# none: the ``;`` after it ends the helper call and ``hostname`` runs.
ESCAPED_QUOTE = {
    "single-then-comment": "find IPMI a\\' ; hostname #'",
    "single-twice": "find IPMI \\' ; hostname ; \\'",
    "double-then-comment": 'find IPMI a\\" ; hostname #"',
    "double-twice": 'find IPMI \\" ; hostname ; \\"',
}


def run_script(script, cwd):
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )


def printed_rule(script, cwd):
    """The regex inside the one JSON string ``script`` prints."""
    done = run_script(script, cwd)
    assert done.returncode == 0, done.stderr
    assert len(done.stdout.strip().splitlines()) == 1, done.stdout
    entry = json.loads(done.stdout)
    assert isinstance(entry, str), entry
    assert entry.startswith("command(regex:") and entry.endswith(")"), entry
    return re.compile(entry[len("command(regex:") : -1])


def built_rule(launcher, windows):
    spec = importlib.util.spec_from_file_location(
        "review_agy_allow_rule", AGY / "allow_rule.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return re.compile(module.pattern(launcher, windows))


def calls_of(launcher):
    """The ways a command may name ``launcher``: in quotes, bare as the
    system writes it, and bare with ``/`` (the same file on Windows)."""
    slashed = launcher.replace("\\", "/")
    return (f'python "{launcher}"', f"python {launcher}", f"python {slashed}")


@pytest.fixture(params=["posix", "windows"])
def system(request):
    """(name, launcher path, its rule) for one operating system."""
    launcher = {"posix": POSIX, "windows": WINDOWS}[request.param]
    return request.param, launcher, built_rule(launcher, request.param == "windows")


# ------------------------------------------------- the rule the script prints


def test_the_printed_rule_allows_one_call_of_the_installed_launcher(tmp_path):
    rule = printed_rule(AGY / "allow_rule.py", tmp_path)
    call = f'python "{AGY / "bmcspec.py"}"'
    assert rule.fullmatch(call), call
    for arguments in LITERAL:
        assert rule.fullmatch(f"{call} {arguments}"), arguments


def test_the_printed_rule_refuses_a_second_command(tmp_path):
    rule = printed_rule(AGY / "allow_rule.py", tmp_path)
    call = f'python "{AGY / "bmcspec.py"}"'
    tails = {**SECOND_COMMAND, **ESCAPED_QUOTE}
    for name, arguments in tails.items():
        assert not rule.fullmatch(f"{call} {arguments}"), name
    assert not rule.fullmatch("hostname")
    assert not rule.fullmatch(f"hostname; {call} catalog")


def test_the_printed_rule_takes_python3_and_refuses_a_launcher_elsewhere(tmp_path):
    rule = printed_rule(AGY / "allow_rule.py", tmp_path)
    here = AGY / "bmcspec.py"
    elsewhere = tmp_path / "hosts" / "agy" / "bmcspec.py"
    assert rule.fullmatch(f'python "{here}" catalog')
    # refused until T125
    assert rule.fullmatch(f'python3 "{here}" catalog')
    assert not rule.fullmatch(f'python3 "{elsewhere}" catalog')
    assert not rule.fullmatch(f'python "{elsewhere}" catalog')
    assert not rule.fullmatch(f"python {elsewhere} catalog")
    assert not rule.fullmatch('python "bmcspec.py" catalog')
    assert not rule.fullmatch("python bmcspec.py catalog")
    assert not rule.fullmatch(f'python -c "print(1)" "{here}"')
    if "\\" in str(here):
        # Bare, sh and bash would drop the backslashes: another file.
        assert not rule.fullmatch(f"python {here} catalog")


def test_a_launcher_path_with_a_space_is_accepted_only_in_quotes(tmp_path):
    """The rule names the launcher beside the script, so a copy of the script
    in a folder with a space prints the rule of a user whose path has one.
    Without quotes a shell would split that path and run another file."""
    folder = tmp_path / "Ann B" / "hosts" / "agy"
    folder.mkdir(parents=True)
    script = Path(shutil.copy(AGY / "allow_rule.py", folder))
    rule = printed_rule(script, tmp_path)
    launcher = script.resolve().with_name("bmcspec.py")
    assert " " in str(launcher)
    assert rule.fullmatch(f'python "{launcher}" catalog --family ipmi')
    assert not rule.fullmatch(f"python {launcher} catalog --family ipmi")
    assert not rule.fullmatch(f'python "{launcher}" catalog; hostname')


# --------------------------------------- the rule of each operating system


def test_each_rule_allows_one_call_with_literal_arguments(system):
    name, launcher, rule = system
    assert rule.fullmatch(f'python "{launcher}"'), name
    for arguments in LITERAL:
        command = f'python "{launcher}" {arguments}'
        assert rule.fullmatch(command), f"{name}: {command}"


@pytest.mark.parametrize("tail", sorted(SECOND_COMMAND))
def test_each_rule_refuses_a_second_command(system, tail):
    name, launcher, rule = system
    for call in calls_of(launcher):
        command = f"{call} {SECOND_COMMAND[tail]}"
        assert not rule.fullmatch(command), f"{name}: {command}"


@pytest.mark.parametrize("tail", sorted(ESCAPED_QUOTE))
def test_each_rule_refuses_a_command_behind_an_escaped_quote(system, tail):
    """A Windows user's agy may run Git Bash, so the Windows rule has to
    refuse these as well as the POSIX one."""
    name, launcher, rule = system
    for call in calls_of(launcher):
        command = f"{call} {ESCAPED_QUOTE[tail]}"
        assert not rule.fullmatch(command), f"{name}: {command}"


def test_the_windows_rule_takes_a_backslash_path_only_in_quotes():
    """sh and bash (Git Bash on Windows) drop a backslash outside quotes, so
    a bare ``C:\\Users\\you\\...\\bmcspec.py`` names ``C:Usersyou...``, a
    ``bmcspec.py`` elsewhere. In quotes every shell keeps the path, and
    Windows reads ``/`` as the same separator."""
    rule = built_rule(WINDOWS, True)
    slashed = WINDOWS.replace("\\", "/")
    for arguments in ("", " catalog", " find IPMI '^C1h$' --regex"):
        assert not rule.fullmatch(f"python {WINDOWS}{arguments}"), arguments
        assert rule.fullmatch(f'python "{WINDOWS}"{arguments}'), arguments
        assert rule.fullmatch(f'python "{slashed}"{arguments}'), arguments
    # What bash would make of the bare path is not the launcher either.
    assert not rule.fullmatch(f"python {WINDOWS.replace(chr(92), '')} catalog")


def test_each_rule_takes_python3_and_refuses_a_launcher_elsewhere(system):
    name, launcher, rule = system
    elsewhere = ELSEWHERE[name]
    # refused until T125
    assert rule.fullmatch(f'python3 "{launcher}" catalog'), name
    slashed = launcher.replace("\\", "/")
    assert rule.fullmatch(f"python3 {slashed} catalog"), name
    assert not rule.fullmatch(f'python3 "{elsewhere}" catalog'), name
    assert not rule.fullmatch(f"python3 {elsewhere} catalog"), name
    assert not rule.fullmatch(f'python "{elsewhere}" catalog'), name
    assert not rule.fullmatch(f"python {elsewhere} catalog"), name
    assert not rule.fullmatch(f"hostname; python {launcher} catalog"), name


def test_each_rule_takes_a_path_with_a_space_only_in_quotes(system):
    name, launcher, _ = system
    spaced = launcher.replace("you", "Ann B")
    rule = built_rule(spaced, name == "windows")
    assert rule.fullmatch(f'python "{spaced}" catalog'), name
    assert not rule.fullmatch(f"python {spaced} catalog"), name
