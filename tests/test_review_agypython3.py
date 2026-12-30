"""Acceptance tests: the agy permission rule takes `python3` as well (T125).

``hosts/agy/allow_rule.py`` prints the rule a user puts into agy's settings.
Debian, Ubuntu and macOS come with ``python3`` and no ``python``, so:

- AC-1: the rule allows a call of the installed launcher with ``python`` and
  with ``python3``, in every form that was allowed with ``python`` before;
- AC-2: with either name everything else stays refused: a second command, a
  redirection, a substitution, another script, ``-c``, and every other
  program name;
- AC-3: a rule printed before this change keeps working for ``python``.

The rule depends on the operating system the script runs on, so the rule of
each one is built directly (``pattern(launcher, windows)``), and the one the
script prints for this machine is read from a subprocess. Commands are
compared with ``fullmatch``, as the tests of the rule have done so far.

"Before" is the rule as ``develop`` built it, copied here: AC-1 speaks of the
forms that rule allowed, and AC-3 of that rule itself.
"""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)

NAMES = ("python", "python3")

POSIX = "/home/you/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"
WINDOWS = r"C:\Users\you\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"
LAUNCHER = {"posix": POSIX, "windows": WINDOWS}
ELSEWHERE = {
    "posix": "/tmp/bmc-toolkit/hosts/agy/bmcspec.py",
    "windows": r"C:\Temp\bmc-toolkit\hosts\agy\bmcspec.py",
}

# What may follow the launcher: nothing, or literal arguments as
# rules/AGENTS.md asks for them. Each was allowed with `python` before.
ALLOWED_TAILS = (
    "",
    " catalog",
    " catalog ",
    " catalog --family ipmi",
    ' find IPMI "Get Device ID" --max 5',
    " find IPMI '^C1h$' --regex",
    r" find IPMI \b20h\b --regex",
    ' find IPMI "it\'s; a | b & c"',
    " grep bmcweb '[\"PowerState\"]' --glob \"redfish-core/lib/*\"",
    ' grep aspeed-linux "aspeed,ast2600-espi"',
    " invocation ipmi \"netfn:1=0x04\" 'sensor_number:1=<sensor_number>'",
)

# What must not follow it: a second command, a redirection, a substitution,
# or something a shell reads in its own way.
REFUSED_TAILS = {
    "semicolon": " catalog; hostname",
    "semicolon-tight": " catalog;hostname",
    "semicolon-at-once": ";hostname",
    "and": " catalog && hostname",
    "and-python3": " catalog && python3 -c pass",
    "or": " catalog || hostname",
    "background": " catalog & hostname",
    "pipe": " catalog | hostname",
    "line-break": " catalog\nhostname",
    "crlf": " catalog\r\nhostname",
    "trailing-line-break": " catalog\n",
    "redirect-out": " catalog > out.txt",
    "redirect-append": " catalog >> out.txt",
    "redirect-in": " catalog < in.txt",
    "redirect-stderr": " catalog 2>&1",
    "substitution": " find IPMI $(hostname)",
    "substitution-in-quotes": ' find IPMI "$(hostname)"',
    "variable": " find IPMI $HOME",
    "variable-in-quotes": ' find IPMI "${HOME}"',
    "backtick": " find IPMI `hostname`",
    "backtick-in-quotes": ' find IPMI "`hostname`"',
    "escaped-quote-in-quotes": ' find IPMI "a\\" ; hostname ; \\""',
    "escaped-single-quote": " find IPMI a\\' ; hostname #'",
    "escaped-double-quote": ' find IPMI a\\" ; hostname #"',
    "powershell-subexpression": " find IPMI (hostname)",
    "powershell-block": " {hostname}",
    "powershell-splat": " @args",
    "powershell-stop-parsing": " --% | hostname",
}

# Not `python` and not `python3`: another interpreter, another place for
# one, a program in front of it, or a spelling a shell would resolve to
# something else. Each stands where the program name stands.
OTHER_PROGRAMS = (
    "python3.12",
    "python3.11",
    "python2",
    "python2.7",
    "python33",
    "python3x",
    "python3?",
    "python-3",
    "python 3",
    "python3\t",
    "pythonw",
    "python.exe",
    "python3.exe",
    "python3-config",
    "ipython3",
    "pypy3",
    "py",
    "py -3",
    "Python",
    "Python3",
    "PYTHON3",
    "pyth\u043en3",  # a Cyrillic o
    "/tmp/python3",
    "/usr/bin/python",
    "/usr/bin/python3",
    "./python3",
    "~/bin/python3",
    " python3",
    '"python3"',
    "'python3'",
    "& python3",
    "env python3",
    "sudo python3",
    "X=1 python3",
    "PYTHONPATH=/tmp python3",
    "python python3",
    "python3 python",
    "python3 python3",
    "python3 -c",
    "python3 -m",
    "python3 -I",
    "python3;",
    "$(which python3)",
    "`which python3`",
    "hostname",
    "",
)

# The rule as develop built it before this change, copied from
# hosts/agy/allow_rule.py there.
PLAIN = r"[!*+\-./0-9:=?A-Z\[\]\^_a-z~]"
BARE = rf"(?:\\*{PLAIN})"
DOUBLE = r'"(?:[\x20!#%-\[\]-_a-~]|\\[\x20!#%-_a-~])*"'
SINGLE = r"'[\x20-&(-~]*'"
UNQUOTED = r"[A-Za-z0-9._\-/:~+]+"


def rule_before(launcher, windows):
    def escape(part):
        return re.escape(part).replace("\\ ", r"\x20")

    parts = [p for p in re.split(r"[\\/]", launcher) if p]
    slashed = "/".join(escape(p) for p in parts)
    if windows:
        path = r"[\\/]".join(escape(p) for p in parts)
    else:
        path = slashed = "/" + slashed
    forms = f'"{path}"'
    if re.fullmatch(UNQUOTED, "/".join(parts)):
        forms = f'(?:"{path}"|{slashed})'
    return rf"python {forms}(?: +(?:{BARE}|{DOUBLE}|{SINGLE})+)* *"


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location(
        "review_agy_python3", AGY / "allow_rule.py"
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(params=["posix", "windows"])
def system(request, module):
    """One operating system: its launcher path, the rule this branch builds
    for it and the rule develop built for it."""
    name = request.param
    launcher = LAUNCHER[name]
    windows = name == "windows"
    now_text = module.pattern(launcher, windows)
    before_text = rule_before(launcher, windows)
    return SimpleNamespace(
        name=name,
        launcher=launcher,
        windows=windows,
        elsewhere=ELSEWHERE[name],
        now_text=now_text,
        before_text=before_text,
        now=re.compile(now_text),
        before=re.compile(before_text),
    )


def forms_of(launcher):
    """The ways a command may name the launcher: in quotes, in quotes with
    `/` (the same file on Windows), and bare with `/`."""
    slashed = launcher.replace("\\", "/")
    return sorted({f'"{launcher}"', f'"{slashed}"', slashed})


def other_calls(launcher, elsewhere):
    """What may not stand after the program name: an option, another script,
    or the launcher's name as part of another path."""
    quoted = f'"{launcher}"'
    slashed = launcher.replace("\\", "/")
    up = launcher.replace("bmcspec.py", "../../bmcspec.py")
    calls = [
        "",
        " ",
        ' -c "print(1)"',
        f' -c "print(1)" {quoted}',
        f" -c {quoted}",
        " -m http.server",
        f" -m pdb {quoted} catalog",
        f" -I {quoted} catalog",
        f" x {quoted} catalog",
        f' "{elsewhere}" catalog',
        f" {elsewhere.replace(chr(92), '/')} catalog",
        " bmcspec.py catalog",
        ' "bmcspec.py" catalog',
        " hosts/agy/bmcspec.py catalog",
        f' "{launcher}x" catalog',
        f' "{slashed}/../evil.py" catalog',
        f' "{up}" catalog',
        f" {slashed}.bak catalog",
        f" {quoted}catalog",
    ]
    if "\\" in launcher:
        # Bare, sh and bash would drop the backslashes: another file.
        calls.append(f" {launcher} catalog")
    return calls


def printed_rule(cwd):
    """The regex inside the one JSON string the script prints here."""
    done = subprocess.run(
        [sys.executable, str(AGY / "allow_rule.py")],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    assert len(done.stdout.strip().splitlines()) == 1, done.stdout
    entry = json.loads(done.stdout)
    assert isinstance(entry, str), entry
    assert entry.startswith("command(regex:") and entry.endswith(")"), entry
    return re.compile(entry[len("command(regex:") : -1])


# ------------------------------------------------------------------- AC-1


def test_python3_is_allowed_in_every_form_python_was(system):
    for form in forms_of(system.launcher):
        for tail in ALLOWED_TAILS:
            call = f"{form}{tail}"
            # the form is one that develop's rule allowed with `python`
            assert system.before.fullmatch(f"python {call}"), f"{system.name}: {call}"
            for name in NAMES:
                command = f"{name} {call}"
                assert system.now.fullmatch(command), f"{system.name}: {command}"


def test_a_path_with_a_space_is_taken_in_quotes_only_with_either_name(
    system, module
):
    spaced = system.launcher.replace("you", "Ann B")
    rule = re.compile(module.pattern(spaced, system.windows))
    slashed = spaced.replace("\\", "/")
    for name in NAMES:
        for tail in ALLOWED_TAILS:
            command = f'{name} "{spaced}"{tail}'
            assert rule.fullmatch(command), f"{system.name}: {command}"
        # without quotes a shell would split the path and run another file
        assert not rule.fullmatch(f"{name} {spaced} catalog"), name
        assert not rule.fullmatch(f"{name} {slashed} catalog"), name
        assert not rule.fullmatch(f'{name} "{spaced}" catalog; hostname'), name


def test_the_rule_printed_for_this_machine_takes_both_names(tmp_path):
    rule = printed_rule(tmp_path)
    here = AGY / "bmcspec.py"
    for name in NAMES:
        call = f'{name} "{here}"'
        for tail in ALLOWED_TAILS:
            assert rule.fullmatch(f"{call}{tail}"), f"{call}{tail}"
        for label, tail in REFUSED_TAILS.items():
            assert not rule.fullmatch(f"{call}{tail}"), f"{name}: {label}"
        elsewhere = tmp_path / "hosts" / "agy" / "bmcspec.py"
        assert not rule.fullmatch(f'{name} "{elsewhere}" catalog'), name
        assert not rule.fullmatch(f'{name} -c "print(1)" "{here}"'), name
    for other in OTHER_PROGRAMS:
        assert not rule.fullmatch(f'{other} "{here}" catalog'), repr(other)


# ------------------------------------------------------------------- AC-2


def test_what_follows_the_call_is_refused_with_either_name(system):
    for name in NAMES:
        for form in forms_of(system.launcher):
            call = f"{name} {form}"
            # refused for what follows, not for the name or the path
            assert system.now.fullmatch(f"{call} catalog"), f"{system.name}: {call}"
            for label, tail in REFUSED_TAILS.items():
                command = f"{call}{tail}"
                assert not system.now.fullmatch(command), (
                    f"{system.name}: {label}: {command!r}"
                )


def test_another_script_or_an_option_is_refused_with_either_name(system):
    quoted = f'"{system.launcher}"'
    for name in NAMES:
        assert system.now.fullmatch(f"{name} {quoted} catalog"), (system.name, name)
        for rest in other_calls(system.launcher, system.elsewhere):
            command = f"{name}{rest}"
            assert not system.now.fullmatch(command), f"{system.name}: {command!r}"
            behind = f"hostname; {name} {quoted} catalog"
            assert not system.now.fullmatch(behind), f"{system.name}: {behind!r}"


def test_no_other_program_name_is_allowed(system):
    for form in forms_of(system.launcher):
        for name in NAMES:
            command = f"{name} {form} catalog --family ipmi"
            assert system.now.fullmatch(command), f"{system.name}: {command}"
        for other in OTHER_PROGRAMS:
            for tail in ("", " catalog --family ipmi"):
                command = f"{other} {form}{tail}"
                assert not system.now.fullmatch(command), (
                    f"{system.name}: {command!r}"
                )


def test_the_rule_differs_from_the_one_before_in_the_program_only(system):
    """Whatever follows the program name, the verdict is the one develop's
    rule gave for `python`, with either name: nothing else became allowed
    and nothing that was allowed is refused."""
    forms = forms_of(system.launcher) + [
        f'"{system.elsewhere}"',
        system.elsewhere.replace("\\", "/"),
        system.launcher,
        "bmcspec.py",
        '-c "print(1)"',
    ]
    tails = list(ALLOWED_TAILS) + list(REFUSED_TAILS.values())
    allowed = 0
    for form in forms:
        for tail in tails:
            call = f"{form}{tail}"
            expected = system.before.fullmatch(f"python {call}") is not None
            allowed += expected
            for name in NAMES:
                found = system.now.fullmatch(f"{name} {call}") is not None
                assert found == expected, f"{system.name}: {name} {call!r}"
    assert allowed >= len(ALLOWED_TAILS)


# ------------------------------------------------------------------- AC-3


def program_the_rules_name():
    """The program in the helper call rules/AGENTS.md shows the model."""
    rules = (ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    found = re.search(r'`(\S+) "<plugin>/hosts/agy/bmcspec\.py" <command>', rules)
    assert found, "rules/AGENTS.md shows no helper call"
    return found.group(1)


def test_a_rule_printed_before_this_change_still_takes_python(system):
    """A user who updates keeps the rule in their settings: develop's text.
    It has to accept what this version tells the model to run and what this
    version's rule accepts with `python`, for the launcher at the same
    place."""
    # there is an older rule to speak of: this version prints another one
    assert system.now_text != system.before_text
    assert (AGY / "bmcspec.py").is_file()  # the launcher the older rule names
    program = program_the_rules_name()
    for tail in ALLOWED_TAILS:
        command = f'{program} "{system.launcher}"{tail}'
        assert system.before.fullmatch(command), f"{system.name}: {command}"
    for form in forms_of(system.launcher):
        for tail in ALLOWED_TAILS:
            command = f"python {form}{tail}"
            assert system.now.fullmatch(command), f"{system.name}: {command}"
            assert system.before.fullmatch(command), f"{system.name}: {command}"
