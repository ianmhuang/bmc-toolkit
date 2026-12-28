"""Review tests for T119 on the agy side: AC-1 and AC-5.

AC-1: ``rules/AGENTS.md`` tells the model to put an argument holding ``,``
or ``@`` in quotes and shows an example; the permission rule that
``hosts/agy/allow_rule.py`` prints takes that example as written and refuses
it without its quotes. The pattern itself is the one develop prints.

AC-5: a Windows path in the ``\\\\.\\`` form or a volume path gets a reason of
its own, neither the network one nor the long-path one; the message printed
with no rule speaks of the plugin's path. Which paths get a rule is as on
develop.

Black box: ``pattern`` and ``print_rule`` of the script, and the text of
``rules/AGENTS.md`` only as far as the example it shows.
"""

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGY = ROOT / "hosts" / "agy"

if (ROOT / "hosts").is_dir() and not (AGY / "host.toml").is_file():
    pytest.skip("the agy adapter is not in this tree", allow_module_level=True)

POSIX = "/home/you/.gemini/config/plugins/bmc-toolkit/hosts/agy/bmcspec.py"
WINDOWS = r"C:\Users\you\.gemini\config\plugins\bmc-toolkit\hosts\agy\bmcspec.py"

# The argument part of the pattern as develop prints it (BARE, DOUBLE and
# SINGLE of allow_rule.py): AC-1 leaves the pattern alone.
PLAIN = r"[!*+\-./0-9:=?A-Z\[\]\^_a-z~]"
ARGUMENTS = (
    r"(?: +(?:(?:\\*" + PLAIN + r")"
    r'|"(?:[\x20!#%-\[\]-_a-~]|\\[\x20!#%-_a-~])*"'
    r"|'[\x20-&(-~]*')+)* *"
)

TAIL = r"bmc-toolkit\hosts\agy\bmcspec.py"
VOLUME = "Volume{b75e2c83-0000-0000-0000-602f00000000}"
DEVICE = {
    "dot-drive": "\\\\.\\C:\\Users\\you\\" + TAIL,
    "dot-slashes": "//./C:/Users/you/bmc-toolkit/hosts/agy/bmcspec.py",
    "volume": "\\\\?\\" + VOLUME + "\\" + TAIL,
    "volume-slashes": "//?/" + VOLUME + "/bmc-toolkit/hosts/agy/bmcspec.py",
}
NETWORK = "\\\\server\\share\\" + TAIL
VERBATIM_UNC = "\\\\?\\UNC\\server\\share\\" + TAIL
LONG = "\\\\?\\C:\\Users\\you\\" + TAIL


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location(
        "review_t119_allow_rule", AGY / "allow_rule.py"
    )
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


@pytest.fixture(scope="module", params=[False, True], ids=["posix", "windows"])
def allows(module, request):
    """Whether the rule of an installed launcher allows a helper call with
    these arguments, written as ``rules/AGENTS.md`` asks for the call."""
    launcher = WINDOWS if request.param else POSIX
    rule = re.compile(module.pattern(launcher, request.param))
    return lambda arguments: bool(rule.fullmatch(f'python "{launcher}" {arguments}'))


def spans():
    """The code spans of ``rules/AGENTS.md``, line breaks folded."""
    text = " ".join((ROOT / "rules" / "AGENTS.md").read_text("utf-8").split())
    return re.findall(r"`([^`]+)`", text)


def examples():
    """The helper calls the rules show with a double-quoted argument that
    holds a comma or an at sign."""
    return [span for span in spans() if re.search(r'"[^"]*[,@][^"]*"', span)]


def reason(module, launcher):
    """Why a Windows launcher path gets no rule, the path itself taken out."""
    with pytest.raises(ValueError) as caught:
        module.pattern(launcher, True)
    text = str(caught.value)
    assert launcher in text, text
    return text.replace(launcher, "<path>")


# ------------------------------------------------------------------- AC-1


def test_ac1_the_rules_show_an_example_the_rule_takes_only_in_quotes(allows):
    """AC-1: the example is accepted as written and refused without its
    quotes. On develop the rules show no such example."""
    found = examples()
    assert found, "rules/AGENTS.md shows no call with a quoted `,` or `@` argument"
    for example in found:
        assert allows(example), example
        assert not allows(example.replace('"', "")), example


def test_ac1_the_rules_name_the_comma_and_the_at_sign():
    """AC-1: both characters are named, each as a code span."""
    assert {",", "@"} <= set(spans())


@pytest.mark.parametrize(
    ("bare", "quoted"),
    [
        (
            "grep aspeed-linux aspeed,ast2600-espi",
            'grep aspeed-linux "aspeed,ast2600-espi"',
        ),
        (
            "grep openbmc obmc-console@.service",
            "grep openbmc 'obmc-console@.service'",
        ),
        (
            "code linux bindings/vendor,soc/a.yaml --lines 1-20",
            'code linux "bindings/vendor,soc/a.yaml" --lines 1-20',
        ),
        ("grep linux getty@ -i", 'grep linux "getty@" -i'),
    ],
    ids=["compatible", "template-unit", "binding-path", "at-then-flag"],
)
def test_ac1_the_rule_still_refuses_the_bare_argument(allows, bare, quoted):
    """AC-1 leaves the pattern alone (accepting `,` or `@` bare is out of
    scope): what the new bullet tells the model is what the rule takes."""
    assert not allows(bare)
    assert allows(quoted)


def test_ac1_what_the_rules_leave_bare_the_rule_takes_bare(allows):
    """Letters, digits and ``. _ - / : =`` need no quotes."""
    assert allows("code linux-stable drivers/usb/gadget/f_ncm.c --lines 10-40")
    assert allows("clone linux --ref v6.6_rc-1 --path net/mctp")
    assert allows("grep bmcweb a:b=c_d-e.f/g")


@pytest.mark.parametrize(
    ("launcher", "windows"), [(POSIX, False), (WINDOWS, True)], ids=["posix", "windows"]
)
def test_ac1_the_printed_pattern_is_develops(module, launcher, windows):
    """AC-1: the pattern ``allow_rule.py`` prints does not change."""
    assert module.pattern(launcher, windows).endswith(ARGUMENTS)


# ------------------------------------------------------------------- AC-5


@pytest.mark.parametrize("name", sorted(DEVICE))
def test_ac5_a_device_or_volume_path_is_neither_network_nor_long(module, name):
    """AC-5: on develop ``\\\\.\\C:\\`` is called a long path and a volume
    path a network path."""
    said = reason(module, DEVICE[name])
    assert "network" not in said.lower() and "UNC" not in said, said
    assert "long" not in said.lower() and "260" not in said, said


@pytest.mark.parametrize("name", sorted(DEVICE))
def test_ac5_a_device_or_volume_path_has_a_reason_of_its_own(module, name):
    said = reason(module, DEVICE[name])
    assert said != reason(module, NETWORK)
    assert said != reason(module, LONG)


def test_ac5_a_share_and_a_long_path_keep_their_reasons(module):
    assert "network" in reason(module, NETWORK)
    assert "network" in reason(module, VERBATIM_UNC)
    long_form = reason(module, LONG)
    assert "network" not in long_form.lower() and "UNC" not in long_form
    assert long_form != reason(module, NETWORK)


@pytest.mark.parametrize(
    "launcher",
    [*DEVICE.values(), NETWORK, VERBATIM_UNC, LONG],
    ids=[*DEVICE, "share", "verbatim-share", "long"],
)
def test_ac5_the_same_paths_get_no_rule(module, capsys, launcher):
    """AC-5: which paths get a rule does not change."""
    capsys.readouterr()
    assert module.print_rule(launcher, True) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert len(err.strip().splitlines()) == 1, err
    assert launcher in err


@pytest.mark.parametrize(
    ("launcher", "windows"), [(POSIX, False), (WINDOWS, True)], ids=["posix", "windows"]
)
def test_ac5_a_plain_path_still_gets_its_rule(module, capsys, launcher, windows):
    capsys.readouterr()
    assert module.print_rule(launcher, windows) == 0
    out, err = capsys.readouterr()
    assert err == ""
    entry = json.loads(out)
    assert entry.startswith("command(regex:") and entry.endswith(")")


@pytest.mark.parametrize(
    ("launcher", "windows"),
    [
        ("/srv/build/a$b/bmc-toolkit/hosts/agy/bmcspec.py", False),
        (DEVICE["volume"], True),
        (NETWORK, True),
    ],
    ids=["dollar", "volume", "share"],
)
def test_ac5_the_message_speaks_of_the_plugins_path(
    module, capsys, launcher, windows
):
    """AC-5: run from a folder that is not the installed copy, the script
    has nothing to say about the user's home folder as the thing to change:
    what the rule needs is said of the plugin's path. On develop it reads
    "the rule needs a home folder on a local drive"."""
    capsys.readouterr()
    assert module.print_rule(launcher, windows) == 1
    err = capsys.readouterr().err
    needs = re.search(r"rule needs ([^.;]*)", err, re.IGNORECASE)
    assert needs, err
    assert "plugin" in needs.group(1), err
    assert "home folder" not in needs.group(1), err
    # what happens without a rule is still said
    assert "agy -p" in err
