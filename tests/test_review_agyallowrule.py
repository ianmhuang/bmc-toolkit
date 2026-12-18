"""Acceptance tests for the agy permission rule (the deterministic clause of
AC-9: "the measured allow rule accepts nothing else" than one helper call).

``hosts/agy/allow_rule.py`` prints the rule a user puts into agy's settings;
what it prints is tested for this machine. The rule for a POSIX shell is also
built directly (``pattern(launcher, windows=False)``), because the rule the
script prints depends on the operating system the tests run on.
"""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"
POSIX = "/home/you/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    # AC-3: the adapter's files were deleted; nothing of it is left to test.
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)


def printed_rule(tmp_path):
    done = subprocess.run(
        [sys.executable, str(AGY / "allow_rule.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    entry = json.loads(done.stdout)
    assert entry.startswith("command(regex:") and entry.endswith(")"), entry
    return re.compile(entry[len("command(regex:") : -1])


def posix_rule():
    spec = importlib.util.spec_from_file_location(
        "review_agy_allow_rule", AGY / "allow_rule.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return re.compile(module.pattern(POSIX, False))


def test_the_printed_rule_allows_one_call_of_the_installed_launcher(tmp_path):
    rule = printed_rule(tmp_path)
    call = f'python "{AGY / "bmcspec.py"}"'
    for command in (
        f"{call} catalog --family ipmi",
        f'{call} find IPMI "Get Device ID" --max 5',
        f"{call} grep bmcweb '[\"PowerState\"]'",
    ):
        assert rule.fullmatch(command), command


def test_the_printed_rule_refuses_a_second_command(tmp_path):
    rule = printed_rule(tmp_path)
    call = f'python "{AGY / "bmcspec.py"}"'
    elsewhere = tmp_path / "hosts" / "agy" / "bmcspec.py"
    for command in (
        "hostname",
        f"{call} catalog; hostname",
        f"{call} catalog && hostname",
        f"{call} catalog || hostname",
        f"{call} catalog | hostname",
        f"{call} catalog & hostname",
        f"{call} catalog\nhostname",
        f"{call} catalog > out.txt",
        f'{call} find IPMI "$(hostname)"',
        f"{call} find IPMI $(hostname)",
        f"{call} find IPMI `hostname`",
        f"hostname; {call} catalog",
        f'python "{elsewhere}" catalog',
        f'python3 "{AGY / "bmcspec.py"}" catalog',
    ):
        assert not rule.fullmatch(command), command


def test_the_posix_rule_allows_one_call_and_refuses_a_chain():
    rule = posix_rule()
    assert rule.fullmatch(f"python {POSIX} catalog --family ipmi")
    assert rule.fullmatch(f'python "{POSIX}" find IPMI \'^C1h$\' --regex')
    assert not rule.fullmatch(f"python {POSIX} catalog; hostname")
    assert not rule.fullmatch(f'python "{POSIX}" find IPMI "a\\" ; hostname ; \\""')


@pytest.mark.parametrize(
    "tail",
    [
        "find IPMI a\\' ; hostname #'",
        "find IPMI \\' ; hostname ; \\'",
        'find IPMI a\\" ; hostname #"',
    ],
    ids=["single-then-comment", "single-twice", "double-then-comment"],
)
def test_the_posix_rule_refuses_a_command_behind_an_escaped_quote(tail):
    """In sh and bash a backslash outside quotes makes the next quote an
    ordinary character, so the quote the rule reads as opening a string
    opens none: the ``;`` after it ends the helper call and ``hostname``
    runs as a second command."""
    rule = posix_rule()
    for call in (f"python {POSIX}", f'python "{POSIX}"'):
        assert not rule.fullmatch(f"{call} {tail}"), f"{call} {tail}"
