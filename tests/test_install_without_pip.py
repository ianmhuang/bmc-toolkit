"""The SessionStart hook on a Python without ``pip`` (T126).

Debian and Ubuntu ship Python without it. ``hooks/install_deps.py`` then
fetches one fixed pip wheel, compares its SHA-256, runs pip from the wheel
and removes it. The tests serve a small stand-in wheel from a ``file:`` URL,
so nothing is downloaded, and run it in a real subprocess.
"""

import hashlib
import http.client
import importlib.util
import os
import re
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "install_deps.py"

# What the stand-in does: one "package" and its own arguments into --target.
INSTALLS = """\
import json, pathlib, sys
target = pathlib.Path(sys.argv[sys.argv.index("--target") + 1])
(target / "pkg.py").write_text("x = 1\\n", encoding="utf-8")
(target / "argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
"""
FAILS = 'import sys\nsys.exit("ERROR: no matching distribution")\n'


@pytest.fixture
def hook(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("install_deps_no_pip", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = tmp_path / "data"
    monkeypatch.delenv("BMC_TOOLKIT_DATA", raising=False)
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(data))
    monkeypatch.setattr(module, "has_pip", lambda: False)
    return module, data


def serve(monkeypatch, module, folder, code, sha256=None):
    """Let the hook find a wheel whose pip runs ``code``."""
    wheel = folder / "pip-0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("pip/__main__.py", code)
    monkeypatch.setattr(module, "PIP_URL", wheel.as_uri())
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    monkeypatch.setattr(module, "PIP_SHA256", sha256 or digest)


def test_the_packages_are_installed_and_no_pip_stays(
    hook, monkeypatch, tmp_path, capsys
):
    module, data = hook
    serve(monkeypatch, module, tmp_path, INSTALLS)
    assert module.main() == 0
    target = data / "site-packages"
    said = capsys.readouterr().out.strip()
    assert said == f"bmc-toolkit: dependencies installed into {target}"
    assert sorted(p.name for p in target.iterdir()) == sorted(
        [module.MARKER_NAME, "argv.json", "pkg.py"]  # and not the wheel
    )
    assert [p.name for p in data.iterdir()] == ["site-packages"]
    # the same request to pip as with a pip of the machine
    argv = (target / "argv.json").read_text("utf-8")
    assert '["install", "--quiet", "--upgrade", "--target"' in argv
    assert '"-r"' in argv and "requirements.txt" in argv
    # the next session does nothing: a dead address is not asked
    monkeypatch.setattr(module, "PIP_URL", (tmp_path / "gone").as_uri())
    assert module.main() == 0 and capsys.readouterr().out == ""


def test_with_pip_nothing_is_fetched_and_the_command_is_the_same(
    hook, monkeypatch, tmp_path
):
    module, data = hook
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(module, "has_pip", lambda: True)
    monkeypatch.setattr(module, "PIP_URL", (tmp_path / "gone").as_uri())
    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.main() == 0
    (cmd,) = calls
    assert cmd[:7] == [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--quiet",
        "--upgrade",
        "--target",
    ]
    assert cmd[8:] == ["-r", str(module.REQUIREMENTS)]
    assert (data / "site-packages" / module.MARKER_NAME).is_file()


def test_a_wheel_with_another_sha256_is_not_run(hook, monkeypatch, tmp_path, capsys):
    module, data = hook
    ran = tmp_path / "ran"
    code = f"open({str(ran)!r}, 'w').close()\n"
    serve(monkeypatch, module, tmp_path, code, sha256="0" * 64)
    assert module.main() == 0
    said = capsys.readouterr().out
    assert "SHA-256" in said
    assert_retry_is_announced(said)
    assert not ran.exists() and list(data.iterdir()) == []


def test_a_wheel_that_is_not_there(hook, monkeypatch, tmp_path, capsys):
    module, data = hook
    monkeypatch.setattr(module, "PIP_URL", (tmp_path / "gone.whl").as_uri())
    assert module.main() == 0
    assert_retry_is_announced(capsys.readouterr().out)
    assert list(data.iterdir()) == []


def test_an_answer_cut_short(hook, monkeypatch, tmp_path, capsys):
    """``http.client`` raises an error of its own, which is no OSError."""
    module, data = hook

    def cut(*args, **kwargs):
        raise http.client.IncompleteRead(b"PK")

    monkeypatch.setattr(urllib.request, "urlopen", cut)
    assert module.main() == 0
    assert_retry_is_announced(capsys.readouterr().out)
    assert list(data.iterdir()) == []


def assert_retry_is_announced(said):
    """One line, and no command that needs the pip which is missing."""
    assert len(said.splitlines()) == 1, said
    assert "no `pip`" in said and "next session tries again" in said
    assert "run by hand" not in said and "-m pip" not in said


def test_a_failed_install_names_no_command_with_the_removed_wheel(
    hook, monkeypatch, tmp_path, capsys
):
    module, data = hook
    serve(monkeypatch, module, tmp_path, FAILS)
    assert module.main() == 0
    said = capsys.readouterr().out
    assert "ERROR: no matching distribution" in said
    assert "next session tries again" in said
    assert "run by hand" not in said and ".whl" not in said
    assert list(data.iterdir()) == []


def test_a_wheel_that_cannot_be_removed_is_not_published(
    hook, monkeypatch, tmp_path, capsys
):
    """On Windows a scanner may still hold the file pip has just read."""
    module, data = hook
    serve(monkeypatch, module, tmp_path, INSTALLS)
    real, waits = Path.unlink, []

    def held(path, *args, **kwargs):
        if path.suffix == ".whl":
            raise PermissionError(13, "in use", str(path))
        real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", held)
    monkeypatch.setattr(module.time, "sleep", waits.append)
    assert module.main() == 0
    said = capsys.readouterr().out
    assert "could not remove" in said and "next session tries again" in said
    assert not (data / "site-packages").exists()
    assert 1 <= sum(waits) <= 3
    # what may stay behind is named
    assert re.search(re.escape(str(data / "site-packages.tmp-")) + r"\d+-\w+", said)


def test_a_wheel_held_for_a_moment_costs_no_install(
    hook, monkeypatch, tmp_path, capsys
):
    module, data = hook
    serve(monkeypatch, module, tmp_path, INSTALLS)
    real, tries = Path.unlink, []

    def held_twice(path, *args, **kwargs):
        if path.suffix == ".whl":
            tries.append(path)
            if len(tries) < 3:
                raise PermissionError(13, "in use", str(path))
        real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", held_twice)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    assert module.main() == 0
    assert "dependencies installed into" in capsys.readouterr().out
    assert len(tries) == 3 and not list(data.rglob("*.whl"))
    assert (data / "site-packages" / "pkg.py").is_file()


def test_the_hook_sees_that_a_real_python_has_no_pip(tmp_path):
    """A virtual environment without pip, and a proxy nobody listens on."""
    venv = tmp_path / "venv"
    subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True
    )
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    ours = ("http_proxy", "https_proxy", "all_proxy", "no_proxy", "pythonpath")
    env = {k: v for k, v in os.environ.items() if k.lower() not in ours}
    env |= {"BMC_TOOLKIT_DATA": str(tmp_path / "data")}
    env |= {"https_proxy": "http://127.0.0.1:9", "PYTHONUTF8": "1"}
    done = subprocess.run(
        [str(python), str(HOOK)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert done.returncode == 0 and done.stderr == ""
    assert_retry_is_announced(done.stdout)
    assert list((tmp_path / "data").iterdir()) == []


def test_the_wheel_is_one_fixed_version_from_pypi(hook):
    module, _ = hook
    assert re.fullmatch(
        r"https://files\.pythonhosted\.org/packages/[0-9a-f/]+/"
        r"pip-\d+(\.\d+)+-py3-none-any\.whl",
        module.PIP_URL,
    )
    assert re.fullmatch(r"[0-9a-f]{64}", module.PIP_SHA256)


def test_the_documents_ask_for_no_pip_and_name_the_download(hook):
    def flat(name):
        return " ".join((ROOT / name).read_text(encoding="utf-8").split())

    documents = ["README.md", "docs/INSTALL.md"]
    documents += [p.relative_to(ROOT) for p in ROOT.glob("hosts/*/README.md")]
    for name in documents:
        assert "with `pip`" not in flat(name), name
        assert "python3-pip" not in flat(name), name
    for name in ("README.md", "docs/COMMANDS.md", "docs/INSTALL.md"):
        assert "without `pip`" in flat(name), name
    # the whole URL, with a word in place of what a newer pip changes
    module, _ = hook
    form = re.sub(
        r"/packages/.*/pip-[\d.]+-", "/packages/<hash>/pip-<version>-", module.PIP_URL
    )
    assert "<version>" in form and f"`{form}`" in flat("docs/COMMANDS.md")
