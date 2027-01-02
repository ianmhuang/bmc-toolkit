"""The Windows tests run as two CI jobs (T135): ``TEST_PART=1/2`` makes pytest
run one of two parts of the test files, and no variable runs them all."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import conftest
from tests.conftest import every_test_file, files_of_part, read_part

ROOT = Path(__file__).resolve().parents[1]


def collect(files, part=None):
    env = {
        k: v for k, v in os.environ.items() if k not in ("TEST_PART", "PYTEST_ADDOPTS")
    }
    if part is not None:
        env["TEST_PART"] = part
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--collect-only",
            "-p",
            "no:cacheprovider",
            *files,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def collected(done):
    assert done.returncode in (0, 5), done.stdout + done.stderr
    return [line for line in done.stdout.splitlines() if "::" in line]


@pytest.mark.parametrize("parts", [1, 2, 3])
def test_every_test_file_is_in_exactly_one_part(parts):
    shares = [files_of_part(every_test_file(), n, parts) for n in range(1, parts + 1)]
    assert all(shares)
    assert sorted(name for share in shares for name in share) == every_test_file()


def test_the_files_come_from_the_folder():
    on_disk = {path.name for path in (ROOT / "tests").glob("test_*.py")}
    assert on_disk and on_disk <= set(every_test_file())


def test_every_file_pytest_collects_is_in_one_part(tmp_path, monkeypatch):
    # a subfolder and the name `*_test.py` count too (PR #202 F2)
    monkeypatch.setattr(conftest, "TESTS", tmp_path)
    names = ["a_test.py", "sub/test_b.py", "sub/test_c.py", "test_b.py"]
    (tmp_path / "sub").mkdir()
    for name in [*names, "sub/helper.py"]:
        (tmp_path / name).write_text("", encoding="utf-8")
    assert every_test_file() == names
    config = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda items: None))
    ran = []
    for part in ("1/2", "2/2"):
        items = [SimpleNamespace(path=tmp_path / name) for name in names]
        monkeypatch.setenv("TEST_PART", part)
        conftest.pytest_collection_modifyitems(config, items)
        assert items
        ran += [item.path.relative_to(tmp_path).as_posix() for item in items]
    assert sorted(ran) == names


def test_a_new_file_gets_a_part():
    files = sorted([*every_test_file(), "test_zz_new.py"])
    holders = [n for n in (1, 2) if "test_zz_new.py" in files_of_part(files, n, 2)]
    assert len(holders) == 1


@pytest.mark.parametrize("value", [None, ""])
def test_no_part_means_all(value):
    assert read_part(value) is None


def test_a_part_is_number_of_parts():
    assert read_part("2/2") == (2, 2)


@pytest.mark.parametrize(
    "value",
    [
        "0/2",
        "3/2",
        "1/0",
        "1",
        "/2",
        "1/",
        "a/b",
        "1/2/3",
        "-1/2",
        " ",
        "1/999",
        "1.0/2",
    ],
)
def test_a_wrong_part_is_refused(value):
    with pytest.raises(pytest.UsageError, match="TEST_PART"):
        read_part(value)


def test_pytest_runs_the_named_part_and_all_without_one():
    files = [
        "tests/test_ci_workflow.py",
        "tests/test_release.py",
        "tests/test_hosts.py",
    ]
    everything = collected(collect(files))
    first, second = collected(collect(files, "1/2")), collected(collect(files, "2/2"))
    assert everything and sorted(first + second) == sorted(everything)
    names = files_of_part(every_test_file(), 1, 2)
    assert {line.split("::")[0] for line in first} == {
        f for f in files if f[6:] in names
    }


def test_pytest_stops_at_a_wrong_part():
    done = collect(["tests/test_release.py"], "3/2")
    assert done.returncode == pytest.ExitCode.USAGE_ERROR
    assert "TEST_PART" in done.stderr and "3/2" in done.stderr


@pytest.fixture(scope="module")
def ci_part():
    """The variable as CI sets it, before the fixtures of a single test run
    (see ``ci_options`` in tests/test_ci_workflow.py for the scope)."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TEST_PART", "1/2")
        yield


def test_a_pytest_started_by_a_test_does_not_inherit_the_part(ci_part):
    assert "TEST_PART" not in os.environ
