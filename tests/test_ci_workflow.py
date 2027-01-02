"""CI workflow (M12, AC-1 to AC-7): the GitHub Actions file lints and tests
on Linux, Windows and macOS for every pull request and every push to main
or develop. No YAML parser is a dependency, so the checks read the text."""

import os
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"

INSTALL = "python -m pip install -r requirements.txt -r requirements-dev.txt"
STEPS = [INSTALL, "ruff check .", "ruff format --check .", "python -m pytest -q"]


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _job(name: str) -> str:
    """The lines of one job: from ``  <name>:`` to the next two-space key."""
    lines = _text().splitlines()
    start = lines.index(f"  {name}:")
    body = [lines[start]]
    for ln in lines[start + 1 :]:
        if re.match(r"  \S", ln):
            break
        body.append(ln)
    return "\n".join(body)


def test_ac1_triggers_on_pull_request_and_push_to_main_or_develop():
    text = _text()
    on = text[text.index("\non:") : text.index("\nconcurrency:")]
    assert "pull_request:" in on
    assert re.search(r"push:\n\s+branches: \[main, develop\]", on)
    assert "tags" not in on and "schedule" not in on


def test_ac2_test_job_matrix_is_ubuntu_windows_and_macos():
    job = _job("test")
    combos = re.findall(r"- os: (\S+)\n\s+python: \"([\d.]+)\"", job)
    assert combos == [
        ("ubuntu-latest", "3.11"),
        ("ubuntu-latest", "3.13"),
        ("windows-latest", "3.13"),
        ("windows-latest", "3.13"),
        ("macos-latest", "3.13"),
    ]
    assert "runs-on: ${{ matrix.os }}" in job
    assert "fail-fast: false" in job


def test_ac2_python_floor_matches_pyproject():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    floor = re.search(r'requires-python = ">=([\d.]+)"', pyproject).group(1)
    assert f'python: "{floor}"' in _job("test")


def test_ac3_macos_is_a_matrix_entry_not_a_push_only_job():
    # T4 (2026-09-23): the repository is public, so macOS minutes are free
    # and macOS runs on every pull request like the other two systems.
    text = _text()
    jobs = text[text.index("\njobs:") :]
    assert re.findall(r"^  (\S+):$", jobs, re.M) == ["test"]
    assert "test-macos" not in text
    # no condition on the job; the one on a step is the Windows folder (T135)
    conditions = re.findall(r"^ .*\bif: .*$", _job("test"), re.M)
    assert conditions == ["      - if: runner.os == 'Windows'"]


def test_ac4_the_job_runs_the_same_steps_in_order():
    job = _job("test")
    assert "uses: actions/checkout@v7" in job
    assert "uses: actions/setup-python@v7" in job
    positions = [job.index(f"- run: {step}") for step in STEPS]
    assert positions == sorted(positions)


def test_the_test_step_alone_runs_parallel_workers():
    # T109: the option comes from the step's environment, so the command is
    # the one a contributor runs, and only CI needs pytest-xdist.
    job = _job("test")
    step = job[job.index("- run: python -m pytest -q") :]
    assert step.splitlines()[1:] == [
        "        env:",
        '          PYTEST_ADDOPTS: "-n auto --dist loadfile --max-worker-restart 0"',
        "          TEST_PART: ${{ matrix.part }}",
    ]
    assert _text().count("PYTEST_ADDOPTS") == 1


def test_the_two_windows_jobs_run_the_two_parts_and_no_other_job_has_one():
    # T135: the parts come from tests/conftest.py (tests/test_ci_parts.py).
    job = _job("test")
    entry = r"- os: windows-latest\n +python: \"3.13\"\n +part: (\S+)\n"
    windows = re.findall(entry, job)
    assert windows == ["1/2", "2/2"]
    assert len(re.findall(r"^ +part:", job, re.M)) == 2


def test_windows_alone_moves_temp_before_anything_is_installed():
    # T135: RUNNER_TEMP is on the other drive, where many small files are
    # written faster; the other systems keep their own folder.
    job = _job("test")
    start = job.index("      - if: runner.os == 'Windows'")
    step = job[start : job.index(f"- run: {INSTALL}")]
    assert "printf 'TEMP=%s\\nTMP=%s\\n'" in step
    assert '"$RUNNER_TEMP" "$RUNNER_TEMP" >> "$GITHUB_ENV"' in step
    assert job.count("RUNNER_TEMP") == step.count("RUNNER_TEMP")


def test_xdist_is_a_development_requirement_only():
    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert re.search(r"^pytest-xdist>=", dev, re.M)
    assert "xdist" not in (ROOT / "requirements.txt").read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extra = project["project"]["optional-dependencies"]["dev"]
    assert any(name.startswith("pytest-xdist>=") for name in extra)
    assert not any("xdist" in name for name in project["project"]["dependencies"])


def test_pytest_runs_in_one_process_unless_asked():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["pytest"]["ini_options"] == {"testpaths": ["tests"]}


@pytest.fixture(scope="module")
def ci_options():
    """The variable as CI sets it, before the fixtures of a single test run.

    The module scope is what puts this ahead of the function-scoped autouse
    fixture in conftest.py that removes the variable. At function scope that
    fixture would run first, so the variable would stay set and the test
    would fail on every machine."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PYTEST_ADDOPTS", "-n auto")
        yield


def test_a_pytest_started_by_a_test_does_not_inherit_the_workers(ci_options):
    assert "PYTEST_ADDOPTS" not in os.environ


def test_ac5_utf8_and_timeout():
    text = _text()
    assert re.search(r"^env:\n  PYTHONUTF8: \"1\"", text, re.M)
    timeouts = [int(m) for m in re.findall(r"timeout-minutes: (\d+)", text)]
    assert len(timeouts) == 1 and all(t <= 15 for t in timeouts)


def test_ac6_concurrency_cancels_superseded_runs():
    text = _text()
    assert re.search(
        r"concurrency:\n  group: \$\{\{ github.workflow \}\}-\$\{\{ github.ref \}\}\n"
        r"  cancel-in-progress: \$\{\{ github.event_name == 'pull_request' \}\}",
        text,
    )


def test_ac6_token_is_read_only():
    assert re.search(r"^permissions:\n  contents: read", _text(), re.M)


def test_ac7_contributing_mentions_actions():
    # since T124 the README's Development section is this one
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    dev = text[text.index("## Changing the code") :]
    for step in STEPS[1:]:
        assert step in dev, step
    assert "GitHub Actions" in dev
    assert "Linux" in dev and "Windows" in dev and "macOS" in dev
    assert "badge" not in dev.lower() and "shields.io" not in dev
