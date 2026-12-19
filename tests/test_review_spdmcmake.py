"""Independent acceptance tests for libspdm Code Trees holding ``cmake/``
(T106: AC-3).

Black-box, through the ``bmcspec`` CLI, against a local bare git repository
shaped like libspdm: tag 3.8.3 has no ``cmake/`` directory, tag 4.0.0 adds
``cmake/toolchain/``. The catalog under test carries the shipped ``libspdm``
entry's ``sparse`` list, its URL swapped for the local remote; a tree "held
from before" is one cloned with the list the entry had until this change.
No network. The tests that clone are skipped when git is not on PATH.
"""

import json
import shutil

import pytest

from bmc_toolkit.spec import catalog as catalog_mod
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import commit, git, make_repo, push

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")

SHIPPED = catalog_mod.load_catalog().get_repo("libspdm")
BEFORE = ("include", "library", "os_stub", "doc")  # what trees were held with
TOOLCHAIN = "cmake/toolchain/AARCH64_GCC.cmake"

# tag 3.8.3: the toolchain settings sit in CMakeLists.txt, there is no cmake/
V383 = {
    "CMakeLists.txt": 'set(TOOLCHAIN "GCC")\nproject(review_spdm_383)\n',
    "include/library/spdm_lib_config.h": "#define REVIEW_SPDM_CONFIG 383\n",
    "library/spdm_common_lib/common.c": "int review_spdm_common;\n",
    "os_stub/memlib/mem.c": "int review_spdm_mem;\n",
    "doc/build.md": "review spdm build notes\n",
    "unit_test/vectors.txt": "review spdm vectors\n",
}
# tag 4.0.0: CMakeLists.txt loads cmake/toolchain/<TOOLCHAIN>.cmake
V400 = {
    "CMakeLists.txt": "include(cmake/toolchain/${TOOLCHAIN}.cmake)\n",
    TOOLCHAIN: "set(REVIEW_SPDM_COMPILER aarch64-linux-gnu-gcc)\n",
    "cmake/toolchain/GCC.cmake": "set(REVIEW_SPDM_COMPILER gcc)\n",
    "include/library/spdm_lib_config.h": "#define REVIEW_SPDM_CONFIG 400\n",
}
AT_400 = {**V383, **V400}


@pytest.fixture
def remote(tmp_path):
    work, bare, url = make_repo(tmp_path, "libspdm", V383)
    old = git("rev-parse", "HEAD", cwd=work)
    git("tag", "3.8.3", cwd=work)
    push(work, "3.8.3")
    new = commit(work, V400, "4.0.0")
    git("tag", "4.0.0", cwd=work)
    push(work, "main")
    push(work, "4.0.0")
    return {"url": url, "bare": bare, "3.8.3": old, "4.0.0": new}


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path / "lib"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(root))
    return root


def _catalog(tmp_path, name, remote, sparse):
    """The shipped libspdm entry's id and topics at the local remote, with
    the given ``sparse`` list."""
    lines = [
        MINI_CATALOG,
        "[[repos]]",
        f'id = "{SHIPPED.id}"',
        f'url = "{remote["url"]}"',
        f"topics = {json.dumps(list(SHIPPED.topics))}",
        f"sparse = {json.dumps(list(sparse))}",
    ]
    path = tmp_path / f"catalog-{name}.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    return path


def run(capsys, catalog_file, *argv):
    code = main(["--catalog", str(catalog_file), *argv])
    return code, capsys.readouterr().out


def _trees(library):
    rdir = library / "code" / "libspdm"
    if not rdir.is_dir():
        return []
    return sorted(p for p in rdir.iterdir() if (p / code_mod.TREE_META).is_file())


def _meta(tree):
    return json.loads((tree / code_mod.TREE_META).read_text(encoding="utf-8"))


def _files(tree):
    """Every checked-out file of the tree, without git's own and the meta."""
    return sorted(
        p.relative_to(tree).as_posix()
        for p in tree.rglob("*")
        if p.is_file()
        and p.relative_to(tree).parts[0] != ".git"
        and p.name != code_mod.TREE_META
    )


def _expected(files, paths):
    """What a checkout of these directories holds: the files at the root
    (they come with any directory list) and the ones under a listed
    directory."""
    return sorted(
        rel for rel in files if "/" not in rel or rel.split("/", 1)[0] in paths
    )


def _notes(out):
    return [ln for ln in out.splitlines() if ln.startswith("note: libspdm ")]


def _hold_as_before(tmp_path, library, remote, capsys, *, recorded=True):
    """A 4.0.0 tree cloned with the list the entry had before: no cmake/."""
    old = _catalog(tmp_path, "before", remote, BEFORE)
    code, out = run(capsys, old, "clone", "libspdm", "--ref", "4.0.0")
    assert code == 0, out
    (tree,) = _trees(library)
    assert _files(tree) == _expected(AT_400, BEFORE)
    assert not (tree / "cmake").exists()
    if not recorded:  # a tree written before trees recorded their paths
        meta = _meta(tree)
        del meta["sparse"]
        (tree / code_mod.TREE_META).write_text(
            json.dumps(meta), encoding="utf-8", newline=""
        )
    return tree


# --------------------------------------------------------------- AC-3


def test_the_shipped_entry_lists_cmake_beside_the_paths_it_had():
    """AC-3: '`sparse` of `libspdm` includes `cmake`'. The four directories
    held until now stay, and unit_test/ (the test vectors the entry leaves
    out) does not come back with it.
    """
    assert "cmake" in SHIPPED.sparse
    assert set(BEFORE) <= set(SHIPPED.sparse)
    assert "unit_test" not in SHIPPED.sparse
    assert len(set(SHIPPED.sparse)) == len(SHIPPED.sparse)


@needs_git
def test_clone_at_4_0_0_holds_the_toolchain_files(tmp_path, library, remote, capsys):
    """AC-3: '`clone libspdm --ref 4.0.0` holds `cmake/toolchain/`'. With the
    shipped list the tree at tag 4.0.0 holds the toolchain file its
    CMakeLists.txt names, beside the directories held before and still
    without unit_test/; `code` prints the file from the held tree.
    """
    cat = _catalog(tmp_path, "shipped", remote, SHIPPED.sparse)
    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "4.0.0")
    assert code == 0, out
    assert "cloned libspdm " in out
    (tree,) = _trees(library)
    assert tree.name == remote["4.0.0"]
    assert (tree / "cmake" / "toolchain").is_dir()
    assert (tree / TOOLCHAIN).read_text(encoding="utf-8") == V400[TOOLCHAIN]
    assert _files(tree) == _expected(AT_400, SHIPPED.sparse)
    assert not (tree / "unit_test").exists()
    assert sorted(_meta(tree)["sparse"]) == sorted(SHIPPED.sparse)

    code, out = run(capsys, cat, "code", "libspdm", TOOLCHAIN, "--ref", "4.0.0")
    assert code == 0, out
    assert "aarch64-linux-gnu-gcc" in out


@needs_git
def test_a_release_without_cmake_still_clones(tmp_path, library, remote, capsys):
    """AC-3: '3.8.3 (which has no such directory) still clones'. The shipped
    list names cmake, the commit at tag 3.8.3 has no such directory: exit 0,
    the other directories are held, nothing named cmake appears, and the
    tree records the list it was asked for.
    """
    cat = _catalog(tmp_path, "shipped", remote, SHIPPED.sparse)
    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "3.8.3")
    assert code == 0, out
    assert "cloned libspdm " in out
    (tree,) = _trees(library)
    assert tree.name == remote["3.8.3"]
    assert "cmake" in _meta(tree)["sparse"]
    assert not (tree / "cmake").exists()
    assert _files(tree) == _expected(V383, SHIPPED.sparse)
    assert (tree / "include/library/spdm_lib_config.h").read_text(
        encoding="utf-8"
    ) == V383["include/library/spdm_lib_config.h"]

    # held now: the same command again finds it and has nothing to widen
    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "3.8.3")
    assert code == 0, out
    assert "held libspdm " in out and "cloned libspdm" not in out
    assert _notes(out) == []
    assert _trees(library) == [tree]


@needs_git
@pytest.mark.parametrize("recorded", [True, False], ids=["recorded", "unrecorded"])
def test_a_tree_held_from_before_is_widened_by_the_next_clone(
    tmp_path, library, remote, capsys, recorded
):
    """AC-3: 'a tree held from before is widened by the next `clone`'. A
    4.0.0 tree held with include, library, os_stub and doc (with that list
    recorded, or written before trees recorded one) takes cmake/ in place
    on the next `clone libspdm --ref 4.0.0`: one note: line, no second
    clone, the same commit, and the toolchain file is there. The clone
    after that has nothing left to do.
    """
    tree = _hold_as_before(tmp_path, library, remote, capsys, recorded=recorded)
    before = _meta(tree)

    cat = _catalog(tmp_path, "shipped", remote, SHIPPED.sparse)
    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "4.0.0")
    assert code == 0, out
    notes = _notes(out)
    assert len(notes) == 1, out
    assert "cmake" in notes[0]
    assert "held libspdm " in out and "cloned libspdm" not in out
    assert _trees(library) == [tree]
    after = _meta(tree)
    assert after["commit"] == before["commit"] == remote["4.0.0"]
    assert sorted(after["sparse"]) == sorted(SHIPPED.sparse)
    assert (tree / TOOLCHAIN).read_text(encoding="utf-8") == V400[TOOLCHAIN]
    assert _files(tree) == _expected(AT_400, SHIPPED.sparse)
    assert not (tree / "unit_test").exists()

    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "4.0.0")
    assert code == 0, out
    assert _notes(out) == []
    assert _files(tree) == _expected(AT_400, SHIPPED.sparse)


@needs_git
def test_widening_without_the_remote_fails_and_the_next_clone_widens(
    tmp_path, library, remote, capsys
):
    """AC-3, the failure path of 'widened by the next `clone`': the files
    of cmake/ are fetched from the tree's origin. While the origin cannot
    be reached the clone exits 1 naming the repository and the commit, and
    the tree and its meta stay as they were; with the origin back, the next
    clone widens the tree.
    """
    tree = _hold_as_before(tmp_path, library, remote, capsys)
    files = _files(tree)
    meta_bytes = (tree / code_mod.TREE_META).read_bytes()

    cat = _catalog(tmp_path, "shipped", remote, SHIPPED.sparse)
    bare = remote["bare"]
    away = bare.with_name("libspdm-unreachable.git")
    bare.rename(away)
    try:
        code, out = run(capsys, cat, "clone", "libspdm", "--ref", "4.0.0")
    finally:
        away.rename(bare)
    assert code == 1, out
    assert "libspdm" in out and tree.name[:7] in out
    assert _files(tree) == files
    assert (tree / code_mod.TREE_META).read_bytes() == meta_bytes
    assert _trees(library) == [tree]

    code, out = run(capsys, cat, "clone", "libspdm", "--ref", "4.0.0")
    assert code == 0, out
    assert len(_notes(out)) == 1, out
    assert (tree / TOOLCHAIN).is_file()
    assert sorted(_meta(tree)["sparse"]) == sorted(SHIPPED.sparse)
