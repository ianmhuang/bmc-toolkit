"""Reviewer acceptance tests for AC-3 to AC-5: ``invocation pldm
--subcommand`` reads a constructor's options when a help text, a character
literal or a comment holds a ``;``, a brace or a quote.

Black box: the CLI runs against a Library laid out by hand whose one pldm
Code Tree holds one synthetic source. Only the body of the constructor
differs between the cases, so the lines the cite must name follow from the
number of lines put in, and the lines printed must be the source's own.
Every case fails on develop (ac83363)."""

import json

import pytest

from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG

ORIGIN = "https://github.com/openbmc/pldm.git"
COMMIT = "5d1c7e9a3b2f4c6d8e0f1a2b3c4d5e6f7a8b9c0d"
SOURCE = "pldmtool/pldm_base_cmd.cpp"
FIELDS = ["Rq:1=0x80", "Type:1=0x00", "Cmd:1=0x02"]

HEAD = """\
namespace pldmtool
{
namespace base
{
const std::map<const char*, int> speedNames{
    {"slow", 1},
    {"fast", 2},
};

class Probe : public CommandInterface
{
  public:
    explicit Probe(const char* type, const char* name, CLI::App* app) :
        CommandInterface(type, name, app)
    {
"""
# a member function after the constructor: its option is never the
# subcommand's, so a span that runs on past the constructor shows
TAIL = """\
    }

    void addLater(CLI::App* app)
    {
        app->add_option("-z, --later", later, "set afterwards")->required();
    }
};

void registerCommand(CLI::App& app)
{
    auto base = app.add_subcommand("base", "base type command");
    auto probe = base->add_subcommand("Probe", "probe it");
    commands.push_back(std::make_unique<Probe>("base", "probe", probe));
}
} // namespace base
} // namespace pldmtool
"""
MAP_LINES = (5, 8)  # speedNames in HEAD
FIRST = 13  # `explicit Probe(` in HEAD

NEXT = '        app->add_option("-n, --next", next, "the next one")->required();\n'


def probe(tmp_path, monkeypatch, capsys, body):
    """The CLI's answer for a constructor with ``body``: the template after
    `-m <eid>`, and the (first, last) lines of every cite after the first.
    The constructor's own cite and lines are checked here for every case."""
    library = tmp_path / "lib"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(library))
    text = HEAD + body + TAIL
    tree = library / "code" / "pldm" / COMMIT
    path = tree.joinpath(*SOURCE.split("/"))
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8", newline="")
    meta = {
        "repo": "pldm",
        "url": ORIGIN,
        "commit": COMMIT,
        "provenance": {"kind": "default", "name": "master"},
        "fetched_at": "2026-12-01T00:00:00.000000+00:00",
    }
    (tree / ".bmc-tree.json").write_text(
        json.dumps(meta), encoding="utf-8", newline=""
    )
    catalog = tmp_path / "catalog.toml"
    catalog.write_text(
        MINI_CATALOG
        + f'\n[[repos]]\nid = "pldm"\nurl = "{ORIGIN}"\ntopics = ["pldm"]\n',
        encoding="utf-8",
        newline="",
    )
    argv = ["--catalog", str(catalog), "invocation", "pldm"]
    code = main([*argv, "--subcommand", "Probe", *FIELDS])
    out = capsys.readouterr().out.splitlines()
    assert code == 0, out

    source = text.splitlines()
    assert source[FIRST - 1].startswith("    explicit Probe(")
    # `explicit Probe(`, the base call, `{`, the body, `}`
    last = FIRST + 3 + body.count("\n")
    assert source[last - 1] == "    }"
    cites = [i for i, ln in enumerate(out) if ln.startswith("cite: code | ")]
    assert f"{SOURCE} lines {FIRST}-{last} |" in out[cites[0]], out
    printed = out[cites[0] + 1 : cites[0] + 1 + last - FIRST + 1]
    assert printed == [
        f"{n}  {source[n - 1]}".rstrip() for n in range(FIRST, last + 1)
    ]

    others = []
    for i in cites[1:]:
        span = out[i].split(f"{SOURCE} lines ")[1].split(" ")[0]
        first, end = (int(n) for n in span.split("-"))
        others.append((first, end))
        assert [ln.split("  ", 1)[1] for ln in out[i + 1 : i + 2 + end - first]] == (
            source[first - 1 : end]
        )
    template = next(ln for ln in out if ln.startswith("subcommand: "))
    start = "subcommand: pldmtool base Probe -m <eid>"
    assert template.startswith(start), out
    return template[len(start) :].strip(), others


# ------------------------------------------------------------------ AC-3


@pytest.mark.parametrize(
    "body",
    [
        '        app->add_option("-x, --xid", x, "first; second")->required();\n',
        (
            '        app->add_option("-x, --xid", x,\n'
            '                        "one; two; "\n'
            '                        "three;")\n'
            "            ->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "the id")  // one; two\n'
            "            ->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, /* one;\n'
            '                        two; */ "the id")\n'
            "            ->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "the ids")\n'
            "            ->delimiter(';')\n"
            "            ->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "see https://example.test; id")\n'
            "            ->required();\n"
        ),
    ],
    ids=["string", "strings", "line-comment", "block-comment", "char", "url"],
)
def test_ac3_a_required_option_stays_required(tmp_path, monkeypatch, capsys, body):
    template, others = probe(tmp_path, monkeypatch, capsys, body + NEXT)
    assert template == "-x <xid> -n <next>"
    assert others == []


def test_ac3_an_optional_one_does_not_take_the_next_ones_required(
    tmp_path, monkeypatch, capsys
):
    body = (
        '        app->add_option("-o, --opt", o, "may; be; left out");\n'
        '        app->add_option("-x, --xid", x, "must; be given")->required();\n'
        '        app->add_option("-p, --plain", p, "left out too");  // one; two\n'
        + NEXT
    )
    template, _ = probe(tmp_path, monkeypatch, capsys, body)
    assert template == "[-o <opt>] -x <xid> [-p <plain>] -n <next>"


def test_ac3_a_transformer_after_the_text_is_found_and_its_map_printed(
    tmp_path, monkeypatch, capsys
):
    body = (
        '        app->add_option("-s, --speed", speed, "slow; or fast")\n'
        "            ->required()\n"
        "            ->transform(\n"
        "                CLI::CheckedTransformer(speedNames, CLI::ignore_case));\n"
        + NEXT
    )
    template, others = probe(tmp_path, monkeypatch, capsys, body)
    assert template == "-s <speed> -n <next>"
    assert others == [MAP_LINES]


@pytest.mark.parametrize(
    "body",
    [
        '        app->add_option(/* one; two */ "-x, --xid", x, "id")->required();\n',
        (
            '        app->add_option(// the "id"; hex\n'
            '                        "-x, --xid", x, "the id")\n'
            "            ->required();\n"
        ),
        '        app->add_option("-x, " /* a; b */ "--xid", x, "id")->required();\n',
        (
            '        app->add_option("-x, "  // "short"; one\n'
            '                        "--xid", x, "the id")->required();\n'
        ),
    ],
    ids=["block-before", "line-before", "block-between", "line-between"],
)
def test_ac3_a_comment_around_the_spelling_keeps_the_option(
    tmp_path, monkeypatch, capsys, body
):
    template, _ = probe(tmp_path, monkeypatch, capsys, body + NEXT)
    assert template == "-x <xid> -n <next>"


def test_ac3_a_commented_out_call_does_not_take_the_next_ones_required(
    tmp_path, monkeypatch, capsys
):
    body = '        // app->add_option("-o, --old", o, "gone");\n' + NEXT
    template, _ = probe(tmp_path, monkeypatch, capsys, body)
    assert template == "-n <next>"


def test_ac3_a_map_with_a_comment_after_its_brace_is_printed_to_that_brace(
    tmp_path, monkeypatch, capsys
):
    body = (
        "        static const std::map<const char*, int> modeNames{\n"
        '            {"a; }", 1},  // };\n'
        '            {"b", 2},\n'
        "        };  // the modes\n"
        '        app->add_option("-m, --mode", mode, "a; or b")\n'
        "            ->required()\n"
        "            ->transform(CLI::CheckedTransformer(modeNames));\n"
    )
    template, others = probe(tmp_path, monkeypatch, capsys, body + NEXT)
    assert template == "-m <mode> -n <next>"
    # the body starts three lines under `explicit Probe(`
    assert others == [(FIRST + 3, FIRST + 6)]


# ------------------------------------------------------------------ AC-4


@pytest.mark.parametrize(
    "body",
    [
        '        app->add_option("-x, --xid", x, "ends } early")->required();\n',
        '        app->add_option("-x, --xid", x, "opens { only")->required();\n',
        (
            '        app->add_option("-x, --xid", x, "the ids")\n'
            "            ->delimiter('}')->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "the ids")\n'
            "            ->delimiter('{')->required();\n"
        ),
        (
            "        // not the end: }\n"
            '        app->add_option("-x, --xid", x, "the id")->required();\n'
        ),
        (
            "        /* opens {\n           and { again */\n"
            '        app->add_option("-x, --xid", x, "the id")->required();\n'
        ),
        (  # the code's own braces still count
            "        if (type)\n        {\n"
            '            app->add_option("-x, --xid", x, "a } b")->required();\n'
            "        }\n"
        ),
    ],
    ids=[
        "close-in-string",
        "open-in-string",
        "close-in-char",
        "open-in-char",
        "close-in-line-comment",
        "open-in-block-comment",
        "nested-block",
    ],
)
def test_ac4_the_constructor_ends_at_the_brace_that_closes_it(
    tmp_path, monkeypatch, capsys, body
):
    template, _ = probe(tmp_path, monkeypatch, capsys, body + NEXT)
    assert template == "-x <xid> -n <next>"


# ------------------------------------------------------------------ AC-5


@pytest.mark.parametrize(
    "body",
    [
        r'        app->add_option("-x, --xid", x, "say \"a; b\" here")->required();'
        "\n",
        r'        app->add_option("-x, --xid", x, "say \"}\" here")->required();' "\n",
        r'        app->add_option("-x, --xid", x, "one \" only; {")->required();' "\n",
        r'        app->add_option("-x, --xid", x, "a; path C:\\")->required();' "\n",
        (
            '        app->add_option("-x, --xid", x, "a; b")\n'
            r"            ->delimiter('\'')->required();"
            "\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "the id")  // the host\'s; id\n'
            "            ->required();\n"
        ),
        (
            '        app->add_option("-x, --xid", x, "the id")  /* a 5" one; */\n'
            "            ->required();\n"
        ),
        (
            "        // don't stop at this }\n"
            '        app->add_option("-x, --xid", x, "the id")->required();\n'
        ),
        (
            '        // a lone " and then {\n'
            '        app->add_option("-x, --xid", x, "the id")->required();\n'
        ),
    ],
    ids=[
        "escaped-quotes-semicolon",
        "escaped-quotes-brace",
        "one-escaped-quote",
        "escaped-backslash-at-the-end",
        "escaped-apostrophe-char",
        "apostrophe-in-comment-semicolon",
        "quote-in-comment-semicolon",
        "apostrophe-in-comment-brace",
        "quote-in-comment-brace",
    ],
)
def test_ac5_escaped_quotes_and_quotes_in_comments(tmp_path, monkeypatch, capsys, body):
    template, _ = probe(tmp_path, monkeypatch, capsys, body + NEXT)
    assert template == "-x <xid> -n <next>"
