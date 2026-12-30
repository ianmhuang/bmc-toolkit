"""Launcher paths the agy permission rule cannot express (T99).

``hosts/agy/allow_rule.py`` builds a rule that allows the launcher by its
absolute path. A path that a shell would read as another file, quoted or
not, gets no rule: a UNC path (AC-1), or one holding a character a shell
reads inside double quotes (AC-2). A space is written as ``\\x20`` so the
pattern means the same in every regex engine (AC-3).
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)

POSIX = "/home/{}/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"
WINDOWS = r"C:\Users\{}\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"
TEMPLATE = {False: POSIX, True: WINDOWS}

UNC = (
    r"\\server\share\bmc-toolkit\hosts\agy\bmcspec.py",
    r"\\?\C:\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    r"\\?\UNC\server\share\bmc-toolkit\hosts\agy\bmcspec.py",
    "//server/share/bmc-toolkit/hosts/agy/bmcspec.py",
)

# A shell reads these inside double quotes: PowerShell expands `$` and
# takes the backtick as its escape and the typographic quotes as quotes; sh
# and bash expand `$` and run a backtick; `"` ends the string.
UNSAFE = {
    "dollar": "a$b",
    "dollar-brace": "a${HOME}",
    "backtick": "a`b",
    "double-quote": 'a"b',
    "left-single-quote": "a\u2018b",
    "right-single-quote": "a\u2019b",
    "low-single-quote": "a\u201ab",
    "reversed-single-quote": "a\u201bb",
    "left-double-quote": "a\u201cb",
    "right-double-quote": "a\u201db",
    "low-double-quote": "a\u201eb",
    "tab": "a\tb",
    "line-break": "a\nb",
    "carriage-return": "a\rb",
    "delete": "a\x7fb",
    "c1-control": "a\x85b",
}

# Fine inside double quotes in every shell, so the rule is still printed.
SAFE = {
    "space": "Ann B",
    "apostrophe": "o'brien",
    "hash": "a#b",
    "ampersand": "a&b",
    "parentheses": "a(b)",
    "cjk": "\u738b\u5c0f\u660e",
    "accented": "Jos\u00e9",
    "u201f": "a\u201fb",
}


def load():
    spec = importlib.util.spec_from_file_location(
        "t99_agy_allow_rule", AGY / "allow_rule.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def module():
    return load()


@pytest.fixture(params=[False, True], ids=["posix", "windows"])
def windows(request):
    return request.param


# ------------------------------------------------------------------- AC-1


@pytest.mark.parametrize(
    "launcher", UNC, ids=["unc", "verbatim", "verbatim-unc", "slashes"]
)
def test_a_unc_path_gets_no_rule(module, launcher):
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, True)
    assert launcher in str(caught.value)


def test_main_refuses_a_unc_path_with_a_message(module, capsys):
    launcher = UNC[0]
    assert module.print_rule(launcher, True) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert len(err.strip().splitlines()) == 1, err
    assert launcher in err
    assert "local" in err


@pytest.mark.parametrize("prefix", ["\\\\?\\", "//?/"])
def test_a_long_form_local_path_is_not_called_a_network_path(module, prefix):
    """PR #159 F1: ``\\\\?\\C:\\...`` is refused like a UNC path, but the
    message says what it is."""
    launcher = prefix + r"C:\Users\you\bmc-toolkit\hosts\agy\bmcspec.py"
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, True)
    message = str(caught.value)
    assert "network" not in message and "UNC" not in message, message
    assert "long form" in message, message
    assert launcher in message


@pytest.mark.parametrize(
    "launcher",
    [
        r"\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
        "/Users/you/bmc-toolkit/hosts/agy/bmcspec.py",
        r"C:Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
        r"Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
    ],
    ids=["root-backslash", "root-slash", "drive-relative", "relative"],
)
def test_a_windows_path_without_a_drive_gets_no_rule(module, launcher):
    """PR #159 review follow-up: without a drive the rule lost the path's
    root, as it did a UNC path's leading separators."""
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, True)
    assert "drive letter" in str(caught.value)


def test_a_relative_posix_path_gets_no_rule(module):
    with pytest.raises(ValueError) as caught:
        module.pattern("you/bmc-toolkit/hosts/agy/bmcspec.py", False)
    assert "absolute" in str(caught.value)


def test_the_message_says_what_happens_without_a_rule(module, capsys):
    """PR #159 F2: agy installs under the home folder, so the message names
    that and what agy does without a rule, not only where to install."""
    assert module.print_rule(POSIX.format("a$b"), False) == 1
    err = capsys.readouterr().err
    assert "home folder" in err
    assert "agy -p" in err


# ------------------------------------------------------------------- AC-2


@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_a_path_with_a_character_shells_read_in_quotes_gets_no_rule(
    module, windows, name
):
    """The message names the character by its code point, which also shows
    one that cannot be seen (a control character, a typographic quote)."""
    launcher = TEMPLATE[windows].format(UNSAFE[name])
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, windows)
    char = UNSAFE[name][1]
    assert f"U+{ord(char):04X}" in str(caught.value)


def test_a_posix_path_with_a_backslash_gets_no_rule(module):
    """Inside double quotes bash turns ``\\\\`` into ``\\`` and drops a
    backslash before ``$``, a backtick, ``"`` or another backslash."""
    for user in ("a\\b", "a\\\\b", "a\\"):
        with pytest.raises(ValueError):
            module.pattern(POSIX.format(user), False)


@pytest.mark.parametrize("name", sorted(SAFE))
def test_a_path_with_other_characters_still_gets_a_quoted_rule(module, windows, name):
    launcher = TEMPLATE[windows].format(SAFE[name])
    rule = re.compile(module.pattern(launcher, windows))
    assert rule.fullmatch(f'python "{launcher}" catalog'), launcher
    assert not rule.fullmatch(f"python {launcher} catalog"), launcher
    assert not rule.fullmatch(f'python "{launcher}" catalog; hostname'), launcher


def test_main_refuses_a_copy_in_a_folder_with_a_dollar(tmp_path):
    """The real path of a copy of the script: a folder name with ``$`` is
    allowed on every system this runs on."""
    folder = tmp_path / "a$b" / "hosts" / "agy"
    folder.mkdir(parents=True)
    script = Path(shutil.copy(AGY / "allow_rule.py", folder))
    done = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        # A non-ASCII temp path would come back in the ANSI code page.
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=120,
    )
    assert done.returncode == 1, done.stdout
    assert done.stdout == ""
    assert str(script.resolve().with_name("bmcspec.py")) in done.stderr


# ------------------------------------------------------------------- AC-3


def test_a_space_is_written_as_x20(module, windows):
    launcher = TEMPLATE[windows].format("Ann B")
    text = module.pattern(launcher, windows)
    assert "\\ " not in text
    assert "Ann\\x20B" in text


def old_path_forms(launcher, windows):
    """How develop (bb04179) wrote the path part of a rule."""
    parts = [p for p in re.split(r"[\\/]", launcher) if p]
    slashed = "/".join(re.escape(p) for p in parts)
    if windows:
        path = r"[\\/]".join(re.escape(p) for p in parts)
    else:
        path = slashed = "/" + slashed
    return f'(?:"{path}"|{slashed})'


def test_a_path_without_a_space_gives_the_same_rule_as_before(module, windows):
    launcher = TEMPLATE[windows].format("you")
    assert module.pattern(launcher, windows).startswith(
        f"python3? {old_path_forms(launcher, windows)}(?: +"
    )


def test_the_rule_printed_here_is_unchanged(module):
    """The checkout this runs from has no space in its path on CI or on the
    maintainer's machine; the printed rule keeps develop's path part. The
    program before it is `python3?` since T125."""
    launcher = str((AGY / "bmcspec.py").resolve())
    if " " in launcher or launcher.startswith("\\\\"):
        pytest.skip("this checkout's path is not the plain case")
    windows = sys.platform == "win32"
    done = subprocess.run(
        [sys.executable, str(AGY / "allow_rule.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    entry = json.loads(done.stdout)
    assert entry.startswith(
        f"command(regex:python3? {old_path_forms(launcher, windows)}(?: +"
    )
