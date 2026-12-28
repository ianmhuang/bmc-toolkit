"""T119: the arguments agy's permission rule takes only in quotes, and the
reasons ``hosts/agy/allow_rule.py`` gives for a path without a rule."""

import importlib.util
import re
from pathlib import Path

import pytest

from bmc_toolkit.spec import fetch as fetch_mod

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"
LAUNCHER = "/home/you/plugins/bmc-toolkit/hosts/agy/bmcspec.py"


@pytest.fixture(scope="module")
def allow_rule():
    spec = importlib.util.spec_from_file_location(
        "t119_agy_allow_rule", AGY / "allow_rule.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def allows(allow_rule):
    rule = re.compile(allow_rule.pattern(LAUNCHER, False))
    return lambda arguments: bool(rule.fullmatch(f'python "{LAUNCHER}" {arguments}'))


# ------------------------------------------------------------------- AC-1


def test_the_rules_show_a_quoted_argument_the_rule_needs_quoted(allows):
    rules = " ".join((ROOT / "rules" / "AGENTS.md").read_text("utf-8").split())
    bullet = rules[rules.index("- Put an argument in quotes") :].split(" - ", 1)[0]
    assert "`,`" in bullet and "`@`" in bullet
    example = re.search(r"`(grep [^`]+)`", bullet).group(1)
    assert '"' in example
    assert allows(example)
    assert not allows(example.replace('"', ""))


def test_the_characters_the_rules_leave_bare_are_taken_bare(allows):
    rules = " ".join((ROOT / "rules" / "AGENTS.md").read_text("utf-8").split())
    named = re.search(r"letters, digits and ((?:`.` ?)+)", rules)
    # the last one is followed by the colon that ends the clause
    bare = re.findall(r"`(.)`", rules[named.start() :].split(": the", 1)[0])
    assert bare == list("._-/:=")
    assert allows("grep REPO a9" + "".join(bare) + "Z")


# ------------------------------------------------------------------- AC-2


@pytest.mark.parametrize("code", range(0x20, 0x7F))
def test_a_printed_value_is_quoted_when_the_rule_needs_it(allows, code):
    value = f"a{chr(code)}b"
    printed = fetch_mod.shell_quote(value)
    assert allows(f"clone REPO --ref {printed}")
    # a backslash before a letter passes the rule, but sh drops it
    if allows(f"clone REPO --ref {value}") and chr(code) not in " \\":
        assert printed == value
    else:
        assert printed[1:-1] == value and printed[0] == printed[-1]


# ------------------------------------------------------------------- AC-5


@pytest.mark.parametrize(
    "launcher",
    [
        r"\\.\C:\Users\you\bmc-toolkit\hosts\agy\bmcspec.py",
        r"\\?\Volume{b75e2c83-0000-0000-0000-602f00000000}\hosts\agy\bmcspec.py",
        "//./C:/Users/you/bmc-toolkit/hosts/agy/bmcspec.py",
    ],
    ids=["device", "volume", "slashes"],
)
def test_a_device_path_has_its_own_reason(allow_rule, launcher):
    with pytest.raises(ValueError) as caught:
        allow_rule.pattern(launcher, True)
    message = str(caught.value)
    assert launcher in message and "device path" in message
    assert "network" not in message and "UNC" not in message, message
    assert "long form" not in message and "260" not in message, message


@pytest.mark.parametrize("prefix", ["\\\\?\\UNC\\", "\\\\.\\UNC\\", "//?/unc/", "\\\\"])
def test_a_share_is_still_called_a_network_path(allow_rule, prefix):
    with pytest.raises(ValueError, match="network"):
        allow_rule.pattern(prefix + r"server\share\hosts\agy\bmcspec.py", True)


def test_the_message_speaks_of_the_plugins_path(allow_rule, capsys):
    assert allow_rule.print_rule("/srv/a$b/bmc-toolkit/hosts/agy/bmcspec.py", False)
    err = capsys.readouterr().err
    assert "needs the plugin at a short, plain path" in err
    assert len(err.strip().splitlines()) == 1


def test_the_readme_says_how_agy_gets_another_home_folder():
    text = " ".join((AGY / "README.md").read_text("utf-8").split())
    assert "set `HOME` and `USERPROFILE` to it" in text
