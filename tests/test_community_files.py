"""Community files (T93): CONTRIBUTING.md and the issue forms. No YAML parser
is a dependency, so the checks read the text, as tests/test_ci_workflow.py
does."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRIBUTING = ROOT / "CONTRIBUTING.md"
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
SECURITY_URL = "https://github.com/ianmhuang/bmc-toolkit/security/advisories/new"


def _fields(name: str) -> dict[str, dict[str, str]]:
    """Each input of an issue form by id: its type, label and required flag."""
    text = (FORMS / name).read_text(encoding="utf-8")
    fields = {}
    for item in re.split(r"\n  - type: ", text)[1:]:
        kind = item.split("\n", 1)[0].strip()
        if kind == "markdown":
            continue
        ident = re.search(r"\n    id: (\S+)", item).group(1)
        label = re.search(r"\n      label: (.+)", item).group(1).strip()
        required = re.search(r"\n      required: (true|false)", item).group(1)
        fields[ident] = {"type": kind, "label": label, "required": required}
    return fields


def _flat(path: Path) -> str:
    """The file's text with every run of whitespace as one space, so a
    re-wrapped paragraph still matches."""
    return " ".join(path.read_text(encoding="utf-8").split())


def test_ac1_contributing_says_how_a_change_lands():
    text = _flat(CONTRIBUTING)
    assert "from `develop`" in text
    assert "pull request into `develop`" in text
    for label in ("`major`", "`minor`", "`patch`", "`docs`"):
        assert label in text, label
    for check in ("ruff check .", "ruff format --check .", "pytest -q"):
        assert f".venv/bin/python -m {check}" in text
    assert ".venv\\Scripts\\python" in text
    assert "(CONVENTIONS.md)" in text
    assert SECURITY_URL in text


def test_ac1_contributing_points_to_conventions_instead_of_repeating_it():
    text = _flat(CONTRIBUTING)
    assert "release/v" not in text and "gh release" not in text
    assert "fails without it" not in text and "not weakened" not in text


def test_ac2_wrong_answer_form_asks_for_what_reproduces_it():
    fields = _fields("wrong-answer.yml")
    assert {"version", "model", "question", "answer", "expected"} <= set(fields)
    for ident in ("version", "question", "answer"):
        assert fields[ident]["required"] == "true", ident
    for ident in ("model", "expected"):
        assert fields[ident]["required"] == "false", ident
    assert "claude plugin list" in _flat(FORMS / "wrong-answer.yml")


def test_ac3_catalog_request_form_asks_for_document_version_url_access():
    fields = _fields("catalog-request.yml")
    for ident in ("document", "doc-version", "access"):
        assert fields[ident]["required"] == "true", ident
    # Review 1 F2: a members-only or NDA document may have no public page.
    assert fields["url"]["required"] == "false"
    assert fields["access"]["type"] == "dropdown"
    text = (FORMS / "catalog-request.yml").read_text(encoding="utf-8")
    assert "- Public download" in text and "- Under NDA" in text


def test_ac4_config_keeps_blank_issues_and_links_private_reporting():
    text = (FORMS / "config.yml").read_text(encoding="utf-8")
    assert re.search(r"^blank_issues_enabled: true$", text, re.M)
    assert f"url: {SECURITY_URL}" in text


def test_forms_have_unique_ids_and_a_name_and_description():
    for path in FORMS.glob("*.yml"):
        if path.name == "config.yml":
            continue
        text = path.read_text(encoding="utf-8")
        assert re.search(r"^name: \S", text, re.M), path.name
        assert re.search(r"^description: \S", text, re.M), path.name
        ids = re.findall(r"\n    id: (\S+)", text)
        assert len(ids) == len(set(ids)), path.name


def test_agy_users_are_asked_for_the_installed_version():
    """`agy plugin install` copies the plugin: after a pull without a
    reinstall the clone's manifest is not the version that answered (T104)."""
    for path in (CONTRIBUTING, FORMS / "wrong-answer.yml"):
        text = _flat(path)
        assert "`agy plugin list`" in text, path.name
        assert "plugin.json" not in text and "clone" not in text, path.name


def test_conventions_say_host_toml_reaches_no_user():
    text = _flat(ROOT / "CONVENTIONS.md")
    assert "`host.toml` itself does not count either: only the tests read it" in text
    assert "a change to it alone is labelled `docs`" in text
