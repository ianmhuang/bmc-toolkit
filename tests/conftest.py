"""Shared fixtures: a tiny catalog, an isolated Library, a scripted HTTP client."""

import importlib.util
import io
import os
import re
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bmc_toolkit.spec import code, watch  # noqa: E402
from bmc_toolkit.spec import fetch as fetch_mod  # noqa: E402
from bmc_toolkit.spec.catalog import load_catalog  # noqa: E402
from bmc_toolkit.spec.library import Library  # noqa: E402

TESTS = Path(__file__).resolve().parent


def every_test_file():
    """Every file pytest collects tests from, as a path below ``tests/``."""
    found = {*TESTS.rglob("test_*.py"), *TESTS.rglob("*_test.py")}
    return sorted(path.relative_to(TESTS).as_posix() for path in found)


def files_of_part(files, part, parts):
    """Part ``part`` (from 1) of ``parts``: every ``parts``-th file, so a new
    file gets a part without a list to keep."""
    return files[part - 1 :: parts]


def read_part(value):
    """``TEST_PART``, such as ``1/2``, as numbers; None when it is unset or
    empty. Anything else stops pytest: a typo must not run fewer tests."""
    if not value:
        return None
    match = re.fullmatch(r"([0-9]+)/([0-9]+)", value)
    part, parts = map(int, match.groups()) if match else (0, 0)
    if not 1 <= part <= parts <= len(every_test_file()):
        raise pytest.UsageError(
            f"TEST_PART={value!r} is not a part of the test files: write 1/2 or 2/2"
        )
    return part, parts


def pytest_configure(config):
    read_part(os.environ.get("TEST_PART"))


def pytest_collection_modifyitems(config, items):
    """Keep the files of this part. CI sets ``TEST_PART`` for its two Windows
    jobs; every pytest-xdist worker makes the same choice."""
    chosen = read_part(os.environ.get("TEST_PART"))
    if chosen is None:
        return
    files = every_test_file()
    others = {TESTS / f for f in set(files) - set(files_of_part(files, *chosen))}
    dropped = {path for path in {i.path for i in items} if path.resolve() in others}
    config.hook.pytest_deselected(items=[i for i in items if i.path in dropped])
    items[:] = [i for i in items if i.path not in dropped]


@pytest.fixture(scope="session", autouse=True)
def a_pip_to_find(tmp_path_factory):
    """Tests that run ``hooks/install_deps.py``, here or in a subprocess, would
    fetch a real pip when this Python has none (a ``uv venv``, Debian's own):
    let such a Python find an empty one, which cannot start."""
    if importlib.util.find_spec("pip") is not None:
        yield
        return
    folder = tmp_path_factory.mktemp("pip")
    (folder / "pip").mkdir()
    (folder / "pip" / "__init__.py").write_text("", encoding="utf-8")
    sys.path.append(str(folder))
    importlib.invalidate_caches()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PYTHONPATH", str(folder), prepend=os.pathsep)
        yield
    sys.path.remove(str(folder))


MINI_CATALOG = """
schema_version = 1

[families.mctp]
title = "MCTP"
publisher = "DMTF"

[families.ipmi]
title = "IPMI"
publisher = "Intel"

[families.vendor]
title = "Vendor documents"
publisher = "various"

[[documents]]
id = "DSP0236"
family = "mctp"
title = "MCTP Base Specification"
access = "open"
fetch = "direct"

[[documents.versions]]
version = "1.3.2"
url = "https://example.test/DSP0236_1.3.2.pdf"
type = "pdf"
published = "2024-01-02"

[[documents.versions]]
version = "1.3.3"
url = "https://example.test/DSP0236_1.3.3.pdf"
type = "pdf"
published = "2024-03-25"

[[documents.versions]]
version = "1.4.0"
url = "https://example.test/DSP0236_1.4.0.pdf"
type = "pdf"
published = "2025-06-01"
wip = true

[[documents]]
id = "IPMI"
family = "ipmi"
title = "IPMI Specification v2.0"
access = "open"
fetch = "wayback"

[[documents.versions]]
version = "2.0 rev 1.1"
url = "https://example.test/ipmi-v2-rev1-1.pdf"
type = "pdf"
published = "2013-10-01"

[[documents]]
id = "BUNDLE"
family = "mctp"
title = "A zip bundle"
access = "open"
fetch = "direct"

[[documents.versions]]
version = "2026.1"
url = "https://example.test/bundle_2026.1.zip"
type = "zip"
published = "2026-01-15"

[[documents]]
id = "SECRET"
family = "vendor"
title = "A confidential datasheet"
access = "confidential"
fetch = "manual"

[[documents.versions]]
version = "0.9"
url = "https://example.test/secret.pdf"
type = "pdf"
published = "2020-01-01"
"""

PDF_BYTES = b"%PDF-1.7\n%fake\n" + b"x" * 200


def _zip_without_schemas() -> bytes:
    """A real archive with neither JSON Schema nor message registries
    (a privilege registry and a README): extract skips it. Since M9 a
    registries bundle is unpacked, so it cannot stand in here."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Redfish_1.0.0_PrivilegeRegistry.json", "{}")
        zf.writestr("README.md", "nothing to unpack")
    return buf.getvalue()


ZIP_BYTES = _zip_without_schemas()
HTML_BYTES = b"<html><body>Access Denied</body></html>"


@pytest.fixture
def catalog_file(tmp_path):
    path = tmp_path / "catalog.toml"
    path.write_text(MINI_CATALOG, encoding="utf-8", newline="")
    return path


@pytest.fixture
def catalog(catalog_file):
    return load_catalog(catalog_file)


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path / "lib"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))
    return Library(root)


class ScriptedClient:
    """Returns canned responses per URL and records every call."""

    def __init__(self, responses=None):
        self.responses = dict(responses or {})
        self.calls: list[str] = []

    def __call__(self, url):
        self.calls.append(url)
        if url not in self.responses:
            raise OSError(f"no route to {url}")
        item = self.responses[url]
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item()
        return item


def ok(body, ctype="application/pdf", length=None):
    headers = {"content-type": ctype}
    if length is not None:
        headers["content-length"] = str(length)
    return fetch_mod.Response(200, headers, body)


def wayback_hit(url, timestamp="20250101000000"):
    body = (
        '{"archived_snapshots": {"closest": {"available": true, "status": "200", '
        f'"url": "http://web.archive.org/web/{timestamp}/{url}", '
        f'"timestamp": "{timestamp}"}}}}}}'
    ).encode()
    return fetch_mod.Response(200, {"content-type": "application/json"}, body)


def wayback_miss():
    return fetch_mod.Response(
        200, {"content-type": "application/json"}, b'{"archived_snapshots": {}}'
    )


@pytest.fixture
def scripted(monkeypatch):
    """A ScriptedClient that the CLI will use instead of the network."""
    from bmc_toolkit.spec import cli

    client = ScriptedClient()
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: client)
    return client


def _no_network(url):
    raise OSError(f"the test suite has no network: {url}")


_read_remote_tags = watch.remote_tags


def _no_remote_tags(url):
    if url.startswith("file://"):
        return _read_remote_tags(url)
    raise code.CodeError(f"the test suite has no network: {url}")


@pytest.fixture(autouse=True)
def _network_off_by_default(monkeypatch):
    """The reading commands download a missing version and run a due
    Freshness Check on their own, so a test that never asked for a client
    could reach the real network: every test starts with a client that
    refuses, and with the after-output check off. A test that wants either
    installs its own client (``scripted``, or ``CLIENT_FACTORY``) and
    restores ``cli._check_when_due`` (see tests/test_ready.py)."""
    from bmc_toolkit.spec import cli

    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: _no_network)
    # `refresh` over the shipped catalog asks git for the remotes' tags.
    monkeypatch.setattr(cli.watch_mod, "remote_tags", _no_remote_tags)
    monkeypatch.setattr(cli, "_check_when_due", lambda args: None)


@pytest.fixture(autouse=True)
def _no_host_data_folder(monkeypatch):
    """``BMC_TOOLKIT_DATA`` takes precedence over ``CLAUDE_PLUGIN_DATA`` in
    the launcher and the installer. A user who exported it (the agy README
    allows that) must not have the hook tests install into their real folder,
    nor the bare-interpreter tests find their packages: every test starts
    without it and sets it when it means to."""
    monkeypatch.delenv("BMC_TOOLKIT_DATA", raising=False)


@pytest.fixture(autouse=True)
def _no_inherited_pytest_options(monkeypatch):
    """CI asks for parallel workers through ``PYTEST_ADDOPTS`` and for a part
    of the files through ``TEST_PART``. A pytest that a test starts on a copy
    of the repository must not start its own workers, and runs all it names."""
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.delenv("TEST_PART", raising=False)


# The session directory tests/test_code.make_repo keeps its templates in;
# None outside a pytest session, where make_repo builds every repository.
REPO_TEMPLATES = {"root": None}


@pytest.fixture(scope="session", autouse=True)
def _repo_templates(tmp_path_factory):
    """Building a repository takes about ten git subprocesses, which is most
    of the suite's time on Windows; make_repo builds each distinct one once
    here and copies it for every later test."""
    REPO_TEMPLATES["root"] = tmp_path_factory.mktemp("repo-templates")
    yield
    REPO_TEMPLATES["root"] = None
