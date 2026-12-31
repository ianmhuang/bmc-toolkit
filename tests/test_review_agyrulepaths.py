"""Acceptance tests for the launcher paths the agy permission rule refuses.

``hosts/agy/allow_rule.py`` prints a rule only for a launcher path that
PowerShell, sh and bash all read as that same file inside double quotes:

- AC-1: a Windows path that starts with two separators gets no rule, and
  since review round 1 neither does a path whose root the rule would lose
  (no drive letter on Windows, not absolute on POSIX);
- AC-2: neither does a path holding a character a shell reads inside double
  quotes, while a space, ``'``, ``#``, ``&``, parentheses and non-ASCII
  letters still get one, in quotes only;
- AC-3: a space is written as ``\\x20``, and nothing else in the rule
  changes.

``main()`` takes its launcher from where the script lies, and a network
share or a folder with a line break in its name cannot be made on the test
machine. So ``main()`` is run twice over: in a subprocess from real folders
whose names every file system here allows, and in this process with the
module's ``Path`` and ``os`` replaced, which puts the script at any path on
either system.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)

POSIX = "/home/{}/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"
WINDOWS = r"C:\Users\{}\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"
TEMPLATE = {False: POSIX, True: WINDOWS}

# AC-1: Windows paths that start with two separators.
TWO_SEPARATORS = {
    "unc": r"\\server\share\bmc-toolkit\hosts\agy\bmcspec.py",
    "unc-home": r"\\files\home\you\.gemini\config\plugins\bmc-toolkit"
    r"\hosts\agy\bmcspec.py",
    "verbatim-drive": r"\\?\C:\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    "verbatim-unc": r"\\?\UNC\server\share\bmc-toolkit\hosts\agy\bmcspec.py",
}

# Round 1 F1: a local path in its long form is refused, but it is no
# network path.
LONG_FORM = {
    "verbatim": r"\\?\C:\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    "verbatim-slashes": "//?/C:/Users/you/bmc-toolkit/hosts/agy/bmcspec.py",
}

# Windows paths that name no drive: the rule would lose their root, as it
# lost the leading separators of a network path.
NO_DRIVE = {
    "rooted": r"\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    "rooted-slash": "/Users/you/bmc-toolkit/hosts/agy/bmcspec.py",
    "drive-relative": r"C:Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    "relative": r"Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
}

# AC-2: read by a shell inside double quotes, on either system.
VISIBLE = {
    "dollar": "$",
    "backtick": "`",
    "double-quote": '"',
    "u2018": "\u2018",
    "u2019": "\u2019",
    "u201a": "\u201a",
    "u201b": "\u201b",
    "u201c": "\u201c",
    "u201d": "\u201d",
    "u201e": "\u201e",
}
CONTROL = {
    "null": "\x00",
    "u0001": "\x01",
    "tab": "\t",
    "line-feed": "\n",
    "carriage-return": "\r",
    "escape": "\x1b",
    "u001f": "\x1f",
    "delete": "\x7f",
    "u0080": "\x80",
    "next-line": "\x85",
    "u009f": "\x9f",
}
UNSAFE = {**VISIBLE, **CONTROL}

# AC-2: these still get a rule, in quotes only.
SAFE = {
    "space": "Ann B",
    "apostrophe": "o'brien",
    "hash": "a#b",
    "ampersand": "a&b",
    "parentheses": "a(b)",
    "all-of-them": "Ann (o'b) #1 & co",
    "cjk": "\u738b\u5c0f\u660e",
    "accented": "Jos\u00e9",
}

# AC-3: folder names without a space; their rule is develop's, byte for byte.
NO_SPACE = (
    "you",
    "a-b_c.d+e",
    "x~1",
    "o'brien",
    "a#b",
    "a&b",
    "a(b)",
    "a[b]{c}",
    "a^b=c,d;e",
    "a!b%c@d",
    "\u738b\u5c0f\u660e",
    "Jos\u00e9",
)
SPACED = ("Ann B", "Ann  B", "a b c", "Program Files (x86)", "o'b #1 & co")

# The rule as develop (bb04179) builds it, copied so that AC-3 can compare
# bytes. Only the path part is in question; the argument part is the same
# text on both branches. Since T125 the program is `python3?`, not `python`.
PLAIN = r"[!*+\-./0-9:=?A-Z\[\]\^_a-z~]"
BARE = rf"(?:\\*{PLAIN})"
DOUBLE = r'"(?:[\x20!#%-\[\]-_a-~]|\\[\x20!#%-_a-~])*"'
SINGLE = r"'[\x20-&(-~]*'"
UNQUOTED = r"[A-Za-z0-9._\-/:~+]+"


def develop_rule(launcher, windows):
    parts = [p for p in re.split(r"[\\/]", str(launcher)) if p]
    slashed = "/".join(re.escape(p) for p in parts)
    if windows:
        path = r"[\\/]".join(re.escape(p) for p in parts)
    else:
        path = slashed = "/" + slashed
    forms = f'"{path}"'
    if re.fullmatch(UNQUOTED, "/".join(parts)):
        forms = f'(?:"{path}"|{slashed})'
    return rf"python3? {forms}(?: +(?:{BARE}|{DOUBLE}|{SINGLE})+)* *"


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location(
        "review_agy_rule_paths", AGY / "allow_rule.py"
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(params=[False, True], ids=["posix", "windows"])
def windows(request):
    return request.param


class _System:
    """The ``os`` module with another ``name``."""

    def __init__(self, name):
        self.name = name

    def __getattr__(self, attribute):
        return getattr(os, attribute)


def run_main_at(module, monkeypatch, capsys, launcher, windows):
    """``main()`` of a script that lies beside ``launcher`` on the given
    system: (exit code, stdout, stderr, the launcher as main() sees it)."""
    seen = (PureWindowsPath if windows else PurePosixPath)(launcher)

    class Script:
        def __init__(self, *args):
            pass

        def resolve(self, *args, **kwargs):
            return self

        def absolute(self):
            return self

        def with_name(self, name):
            assert name == "bmcspec.py", name
            return seen

    monkeypatch.setattr(module, "Path", Script)
    monkeypatch.setattr(module, "os", _System("nt" if windows else "posix"))
    capsys.readouterr()
    code = module.main([])
    out, err = capsys.readouterr()
    return code, out, err, str(seen)


def run_copy_in(folder_name, tmp_path):
    """Run a copy of the script from ``<tmp>/<folder_name>/hosts/agy``:
    (the finished process, the launcher beside the copy)."""
    folder = tmp_path / folder_name / "hosts" / "agy"
    folder.mkdir(parents=True)
    script = Path(shutil.copy(AGY / "allow_rule.py", folder))
    done = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=120,
    )
    return done, str(script.resolve().with_name("bmcspec.py"))


def assert_refused(code, out, err):
    assert code == 1
    assert out == ""
    assert len(err.strip().splitlines()) == 1, err
    assert "local" in err.lower(), err


def regex_of(stdout):
    assert len(stdout.strip().splitlines()) == 1, stdout
    entry = json.loads(stdout)
    assert isinstance(entry, str), entry
    assert entry.startswith("command(regex:") and entry.endswith(")"), entry
    return entry[len("command(regex:") : -1]


# ------------------------------------------------------------------- AC-1


@pytest.mark.parametrize("name", sorted(TWO_SEPARATORS))
def test_pattern_raises_for_a_windows_path_that_starts_with_two_separators(
    module, name
):
    with pytest.raises(ValueError):
        module.pattern(TWO_SEPARATORS[name], True)


def test_pattern_raises_for_two_forward_slashes_on_windows(module):
    """Windows reads ``//server/share`` as the same network path."""
    with pytest.raises(ValueError):
        module.pattern("//server/share/bmc-toolkit/hosts/agy/bmcspec.py", True)


@pytest.mark.parametrize("name", sorted(TWO_SEPARATORS))
def test_main_prints_no_rule_for_a_network_path(module, monkeypatch, capsys, name):
    code, out, err, seen = run_main_at(
        module, monkeypatch, capsys, TWO_SEPARATORS[name], True
    )
    assert_refused(code, out, err)
    assert seen in err


@pytest.mark.parametrize("name", sorted(LONG_FORM))
def test_a_long_local_path_is_not_called_a_network_path(module, name):
    """Round 1 F1: the path is on a local drive, so the reason given must
    not send its user looking for a network share."""
    launcher = LONG_FORM[name]
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, True)
    reason = str(caught.value)
    assert launcher in reason
    assert "network" not in reason.lower() and "UNC" not in reason, reason


@pytest.mark.parametrize("name", sorted(NO_DRIVE))
def test_a_windows_path_that_names_no_drive_gets_no_rule(module, name):
    with pytest.raises(ValueError):
        module.pattern(NO_DRIVE[name], True)


def test_a_posix_path_that_is_not_absolute_gets_no_rule(module):
    launcher = "you/bmc-toolkit/hosts/agy/bmcspec.py"
    with pytest.raises(ValueError):
        module.pattern(launcher, False)
    with pytest.raises(ValueError):
        module.pattern("./" + launcher, False)


def test_a_local_windows_path_and_a_posix_path_still_get_a_rule(
    module, monkeypatch, capsys, windows
):
    launcher = TEMPLATE[windows].format("you")
    code, out, err, seen = run_main_at(module, monkeypatch, capsys, launcher, windows)
    assert code == 0, err
    assert err == ""
    rule = re.compile(regex_of(out))
    assert rule.fullmatch(f'python "{seen}" catalog')
    assert not rule.fullmatch(f'python "{seen}" catalog; hostname')


# ------------------------------------------------------------------- AC-2


@pytest.mark.parametrize("where", ["a{}b", "{}ab", "ab{}"], ids=["mid", "head", "tail"])
@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_pattern_raises_for_a_character_shells_read_in_quotes(
    module, windows, name, where
):
    launcher = TEMPLATE[windows].format(where.format(UNSAFE[name]))
    with pytest.raises(ValueError):
        module.pattern(launcher, windows)


@pytest.mark.parametrize("name", sorted(VISIBLE))
def test_main_prints_no_rule_for_a_visible_unsafe_character(
    module, monkeypatch, capsys, windows, name
):
    launcher = TEMPLATE[windows].format(f"a{VISIBLE[name]}b")
    code, out, err, seen = run_main_at(module, monkeypatch, capsys, launcher, windows)
    assert_refused(code, out, err)
    assert seen in err


@pytest.mark.parametrize("name", sorted(CONTROL))
def test_main_prints_no_rule_and_one_line_for_a_control_character(
    module, monkeypatch, capsys, windows, name
):
    """The message stays one message: a line break in the path does not
    break it. The rest of the path is still named."""
    launcher = TEMPLATE[windows].format(f"a{CONTROL[name]}b")
    code, out, err, _ = run_main_at(module, monkeypatch, capsys, launcher, windows)
    assert_refused(code, out, err)
    assert "bmcspec.py" in err


@pytest.mark.parametrize("user", ["a\\b", "a\\\\b", "ab\\", "\\ab", "a\\ b"])
def test_a_posix_path_with_a_backslash_gets_no_rule(module, monkeypatch, capsys, user):
    launcher = POSIX.format(user)
    with pytest.raises(ValueError):
        module.pattern(launcher, False)
    code, out, err, seen = run_main_at(module, monkeypatch, capsys, launcher, False)
    assert_refused(code, out, err)
    assert seen in err


@pytest.mark.parametrize("name", sorted(SAFE))
def test_other_characters_still_get_a_rule_in_quotes_only(module, windows, name):
    launcher = TEMPLATE[windows].format(SAFE[name])
    slashed = launcher.replace("\\", "/")
    rule = re.compile(module.pattern(launcher, windows))
    assert rule.fullmatch(f'python "{launcher}"')
    assert rule.fullmatch(f'python "{launcher}" catalog --family ipmi')
    assert rule.fullmatch(f'python "{slashed}" catalog --family ipmi')
    assert not rule.fullmatch(f"python {launcher} catalog --family ipmi")
    assert not rule.fullmatch(f"python {slashed} catalog --family ipmi")
    assert not rule.fullmatch(f'python "{launcher}" catalog; hostname')
    other = TEMPLATE[windows].format("someone-else")
    assert not rule.fullmatch(f'python "{other}" catalog')


@pytest.mark.parametrize("name", sorted(SAFE))
def test_main_prints_a_rule_for_other_characters(
    module, monkeypatch, capsys, windows, name
):
    launcher = TEMPLATE[windows].format(SAFE[name])
    code, out, err, seen = run_main_at(module, monkeypatch, capsys, launcher, windows)
    assert code == 0, err
    assert err == ""
    rule = re.compile(regex_of(out))
    assert rule.fullmatch(f'python "{seen}" catalog')
    assert not rule.fullmatch(f"python {seen} catalog")


@pytest.mark.parametrize(
    "folder",
    ["a$b", "${HOME}", "a`b", "O\u2019Brien"],
    ids=["dollar", "dollar-brace", "backtick", "typographic-apostrophe"],
)
def test_a_real_copy_in_an_unsafe_folder_prints_no_rule(tmp_path, folder):
    """The script itself, from a folder a user could have on Windows or
    Linux: nothing on stdout, one message naming the launcher, exit 1."""
    done, launcher = run_copy_in(folder, tmp_path)
    assert_refused(done.returncode, done.stdout, done.stderr)
    assert launcher in done.stderr


# ------------------------------------------------------------------- AC-3


@pytest.mark.parametrize("user", SPACED)
def test_a_space_is_written_as_x20_and_nothing_else_changes(module, windows, user):
    launcher = TEMPLATE[windows].format(user)
    before = develop_rule(launcher, windows)
    assert "\\ " in before
    text = module.pattern(launcher, windows)
    assert text == before.replace("\\ ", "\\x20")
    assert "\\ " not in text
    rule = re.compile(text)
    assert rule.fullmatch(f'python "{launcher}" catalog')
    assert not rule.fullmatch(f'python "{launcher.replace(" ", "x20")}" catalog')
    assert not rule.fullmatch(f'python "{launcher.replace(" ", "")}" catalog')


@pytest.mark.parametrize("user", NO_SPACE)
def test_a_path_without_a_space_keeps_develops_rule(module, windows, user):
    launcher = TEMPLATE[windows].format(user)
    assert module.pattern(launcher, windows) == develop_rule(launcher, windows)


def test_a_real_copy_in_a_folder_with_a_space_prints_x20(tmp_path):
    done, launcher = run_copy_in("Ann B", tmp_path)
    assert done.returncode == 0, done.stderr
    text = regex_of(done.stdout)
    assert "Ann\\x20B" in text
    assert "Ann\\ B" not in text and "Ann B" not in text
    assert text == develop_rule(launcher, os.name == "nt").replace("\\ ", "\\x20")
    rule = re.compile(text)
    assert rule.fullmatch(f'python "{launcher}" catalog --family ipmi')
    assert not rule.fullmatch(f"python {launcher} catalog --family ipmi")
    assert not rule.fullmatch(f'python "{launcher}" catalog; hostname')


def test_the_rule_printed_from_this_checkout_is_develops(tmp_path):
    """Byte-identical when the checkout's path holds no space; with one,
    only the space differs. A checkout the script refuses is not the case
    this test is about."""
    launcher = str((AGY / "allow_rule.py").resolve().with_name("bmcspec.py"))
    done = subprocess.run(
        [sys.executable, str(AGY / "allow_rule.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=120,
    )
    if done.returncode == 1 and not done.stdout:
        pytest.skip("this checkout lies under a path that gets no rule")
    assert done.returncode == 0, done.stderr
    before = develop_rule(launcher, os.name == "nt")
    assert regex_of(done.stdout) == before.replace("\\ ", "\\x20")
