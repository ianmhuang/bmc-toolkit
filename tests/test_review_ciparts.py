"""Acceptance tests for the two Windows CI jobs (T135, AC-1 to AC-3).

AC-1 reads the workflow file. AC-2 and AC-3 run pytest for real, in a small
copy of the project: the package, the real ``tests/conftest.py`` and test files
of a few lines, so that a whole "suite" takes a second. AC-4 to AC-6 are
measurements on GitHub and AC-7 is about wording; neither is covered here.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"

PARTS = ("1/2", "2/2")
CI_OPTIONS = "-n 2 --dist loadfile --max-worker-restart 0"
TWO_TESTS = "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n"
SMALL_SUITE = [f"test_{name}.py" for name in ("alpha", "beta", "gamma", "delta", "eps")]


# --- the workflow file --------------------------------------------------------


def workflow_lines():
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    return [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def matrix_entries():
    text = "\n".join(workflow_lines())
    block = text.split("include:\n", 1)[1].split("runs-on:", 1)[0]
    entries = []
    for chunk in re.split(r"^ *- ", block, flags=re.M)[1:]:
        pairs = re.findall(r"^\s*(\w+): (.+)$", chunk, re.M)
        entries.append({key: value.strip().strip("\"'") for key, value in pairs})
    return entries


def steps():
    text = "\n".join(workflow_lines())
    block = text.split("    steps:\n", 1)[1]
    return re.split(r"^      - ", block, flags=re.M)[1:]


def test_ac1_windows_has_two_jobs_with_one_part_each_and_the_others_have_none():
    entries = matrix_entries()
    windows = [e for e in entries if e["os"].startswith("windows")]
    assert sorted(e.get("part", "") for e in windows) == list(PARTS), windows
    assert {e["python"] for e in windows} == {"3.13"}
    others = [e for e in entries if e not in windows]
    assert sorted((e["os"], e["python"]) for e in others) == [
        ("macos-latest", "3.13"),
        ("ubuntu-latest", "3.11"),
        ("ubuntu-latest", "3.13"),
    ]
    assert not [e for e in others if "part" in e]


def test_ac1_the_part_reaches_pytest_and_the_steps_stay_the_same():
    always = [s for s in steps() if not re.search(r"^\s*if: ", s, re.M)]
    guarded = [s for s in steps() if s not in always]
    assert [s.split("@")[0] for s in always[:2]] == [
        "uses: actions/checkout",
        "uses: actions/setup-python",
    ]
    assert [s.splitlines()[0] for s in always[2:]] == [
        "run: python -m pip install -r requirements.txt -r requirements-dev.txt",
        "run: ruff check .",
        "run: ruff format --check .",
        "run: python -m pytest -q",
    ]
    assert re.search(r"^ +TEST_PART: \$\{\{ *matrix\.part *\}\}$", always[-1], re.M)
    # The only other step is the one of AC-6, and only Windows runs it.
    assert len(guarded) <= 1
    for step in guarded:
        assert re.search(r"^\s*if: runner\.os == 'Windows'$", step, re.M), step
        assert "RUNNER_TEMP" in step


# --- pytest in a small copy of the project ------------------------------------


@pytest.fixture
def project(tmp_path):
    """The project with its real conftest.py and, so far, no test file."""
    root = tmp_path / "project"
    (root / "tests").mkdir(parents=True)
    shutil.copytree(
        ROOT / "bmc_toolkit",
        root / "bmc_toolkit",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy(ROOT / "pyproject.toml", root)
    for name in ("__init__.py", "conftest.py"):
        if (ROOT / "tests" / name).is_file():
            shutil.copy(ROOT / "tests" / name, root / "tests")
    return root


def add_tests(project, names, text=TWO_TESTS):
    for name in names:
        path = project / "tests" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def run_pytest(project, part=None, options=None):
    dropped = ("TEST_PART", "PYTEST_ADDOPTS")
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in dropped and not key.startswith("PYTEST_XDIST")
    }
    if part is not None:
        env["TEST_PART"] = part
    if options is not None:
        env["PYTEST_ADDOPTS"] = options
    command = [sys.executable, "-m", "pytest", "-q", "-rA", "--color=no"]
    command += ["-p", "no:cacheprovider", f"--basetemp={project.parent / 'base'}"]
    return subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )


def passed(done):
    """The ids of the tests that ran, sorted; every one of them passed."""
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    return sorted(re.findall(r"^PASSED (\S+)", done.stdout, re.M))


def files_of(ids):
    return {test_id.split("::")[0].removeprefix("tests/") for test_id in ids}


def assert_split(project, names, options=None):
    """Both parts run something, no file is in both, and together they run
    what a run without the setting does. Returns the files of each part."""
    everything = passed(run_pytest(project, options=options))
    assert files_of(everything) == set(names)
    first, second = (passed(run_pytest(project, p, options)) for p in PARTS)
    assert first and second
    assert not files_of(first) & files_of(second)
    assert sorted(first + second) == everything
    return files_of(first), files_of(second)


def test_ac2_every_file_of_this_repository_is_in_exactly_one_part(project):
    names = sorted(path.name for path in (ROOT / "tests").glob("test_*.py"))
    assert len(names) > 100
    add_tests(project, names, "def test_one():\n    pass\n")
    assert_split(project, names)


@pytest.mark.parametrize("new", ["test_aaa_new.py", "test_ccc_new.py", "test_zzz_new.py"])
def test_ac2_a_new_file_is_in_exactly_one_part_without_an_entry(project, new):
    add_tests(project, [*SMALL_SUITE, new])
    first, second = assert_split(project, [*SMALL_SUITE, new])
    assert (new in first) != (new in second)


@pytest.mark.parametrize(
    "new", ["alpha_test.py", "zzz_test.py", "sub/test_below.py", "sub/test_alpha.py"]
)
def test_ac2_a_file_pytest_finds_by_another_name_or_folder_is_in_one_part(project, new):
    # Round 1 F2: pytest collects `*_test.py` and subfolders too. The last case
    # shares its file name with a test file one folder up.
    add_tests(project, [*SMALL_SUITE, new])
    first, second = assert_split(project, [*SMALL_SUITE, new])
    assert (new in first) != (new in second)


def test_ac2_the_parts_hold_with_the_parallel_workers_of_ci(project):
    pytest.importorskip("xdist")
    add_tests(project, SMALL_SUITE)
    parallel = assert_split(project, SMALL_SUITE, CI_OPTIONS)
    assert parallel == assert_split(project, SMALL_SUITE)


def test_ac3_unset_and_empty_run_every_test_and_a_part_runs_fewer(project):
    # Empty is what the Ubuntu and macOS jobs get: their entry has no part.
    add_tests(project, SMALL_SUITE)
    everything = sorted(
        f"tests/{name}::{test}" for name in SMALL_SUITE for test in ("test_one", "test_two")
    )
    assert passed(run_pytest(project)) == everything
    assert passed(run_pytest(project, "")) == everything
    assert 0 < len(passed(run_pytest(project, "1/2"))) < len(everything)


@pytest.mark.parametrize(
    "value", ["0/2", "3/2", "1/0", "0/0", "2", "1/", "/2", "1-2", "one/two", "1/2/2", " "]
)
def test_ac3_a_value_that_is_no_part_stops_pytest_with_an_error(project, value):
    add_tests(project, SMALL_SUITE)
    done = run_pytest(project, value)
    # 5 is "no tests collected": that would be the silence AC-3 rules out.
    assert done.returncode not in (0, 1, 5), done.stdout
    assert "PASSED" not in done.stdout
    assert "TEST_PART" in done.stdout + done.stderr


def test_ac3_a_wrong_value_stops_the_parallel_run_of_ci_too(project):
    pytest.importorskip("xdist")
    add_tests(project, SMALL_SUITE)
    done = run_pytest(project, "3/2", CI_OPTIONS)
    assert done.returncode not in (0, 1, 5), done.stdout
    assert "PASSED" not in done.stdout
    assert "TEST_PART" in done.stdout + done.stderr


def test_ac3_a_pytest_that_a_test_starts_does_not_run_fewer_tests(project):
    # tests/test_hosts.py starts pytest on a copy of the repository: with the
    # part of the outer run it would leave out files and still pass.
    probe = 'import os\n\n\ndef test_probe():\n    assert "TEST_PART" not in os.environ\n'
    add_tests(project, SMALL_SUITE, probe)
    for part in PARTS:
        assert passed(run_pytest(project, part))
