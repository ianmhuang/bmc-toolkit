"""Vendor Code Trees: the catalog's ``owner`` field, the vendor entries the
shipped catalog lists, and how clone, grep and code treat a vendor tree
(no Release, no guessing). Local bare repositories stand in for the vendor
remotes; skipped when git is not on PATH."""

import json
import shutil

import pytest

from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.catalog import (
    DEFAULT_CATALOG,
    CatalogError,
    load_catalog,
    parse_catalog,
)
from tests.conftest import MINI_CATALOG
from tests.test_code import THING_FILES, commit, git, make_repo, push

# library and remotes are pytest fixtures; a test naming them as parameters
# is not a redefinition
# ruff: noqa: F811
from tests.test_code_cli import library, remotes, run  # noqa: F401

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")


def _catalog(repos):
    return {
        "schema_version": 1,
        "families": {"x": {"title": "X", "publisher": "P"}},
        "documents": [],
        "repos": repos,
    }


def _repo(repo_id, **extra):
    return {
        "id": repo_id,
        "url": f"https://github.com/acme/{repo_id}.git",
        "topics": ["kernel"],
        **extra,
    }


# ------------------------------------------------------------ owner field


def test_owner_is_optional_and_carried_on_the_repo():
    catalog = parse_catalog(
        _catalog([_repo("bmcweb"), _repo("acme-linux", owner="acme")])
    )
    assert catalog.get_repo("bmcweb").owner == ""
    assert catalog.get_repo("acme-linux").owner == "acme"
    assert catalog.owners == {"acme"}


@pytest.mark.parametrize("repo_id", ["linux", "acmelinux", "other-linux", "acme-"])
def test_an_owned_id_must_carry_the_owner_prefix(repo_id):
    with pytest.raises(CatalogError, match=r"repos\[0\]\.id"):
        parse_catalog(_catalog([_repo(repo_id, owner="acme")]))


@pytest.mark.parametrize("owner", ["", "  ", 3, "Acme", "ac me"])
def test_owner_must_be_a_lowercase_name(owner):
    with pytest.raises(CatalogError, match=r"repos\[0\]\.owner"):
        parse_catalog(_catalog([_repo("acme-linux", owner=owner)]))


def test_ref_is_optional_and_carried_on_the_repo():
    catalog = parse_catalog(
        _catalog([_repo("bmcweb"), _repo("acme-linux", owner="acme", ref="sdk-2")])
    )
    assert catalog.get_repo("bmcweb").ref == ""
    assert catalog.get_repo("acme-linux").ref == "sdk-2"


@pytest.mark.parametrize("ref", ["", "  ", 3])
def test_ref_must_be_a_non_empty_string(ref):
    with pytest.raises(CatalogError, match=r"repos\[0\]\.ref"):
        parse_catalog(_catalog([_repo("acme-linux", owner="acme", ref=ref)]))


# ------------------------------------------------------------ shipped catalog

VENDOR_TREES = {
    "aspeed-linux": "https://github.com/AspeedTech-BMC/linux.git",
    "aspeed-u-boot": "https://github.com/AspeedTech-BMC/u-boot.git",
    "aspeed-openbmc": "https://github.com/AspeedTech-BMC/openbmc.git",
    "aspeed-socsec": "https://github.com/AspeedTech-BMC/socsec.git",
    "nuvoton-linux": "https://github.com/Nuvoton-Israel/linux.git",
    "nuvoton-u-boot": "https://github.com/Nuvoton-Israel/u-boot.git",
    "nuvoton-openbmc": "https://github.com/Nuvoton-Israel/openbmc.git",
    "nuvoton-bootblock": "https://github.com/Nuvoton-Israel/bootblock.git",
    "nuvoton-npcm8xx-bootblock": "https://github.com/Nuvoton-Israel/npcm8xx-bootblock.git",
    "nuvoton-igps": "https://github.com/Nuvoton-Israel/igps-npcm8xx.git",
}

KERNEL_DIRS = {
    "aspeed": [
        "arch/arm/boot/dts/aspeed",
        "arch/arm64/boot/dts/aspeed",
        "arch/arm/mach-aspeed",
        "drivers/soc/aspeed",
        "drivers/jtag",
        "drivers/peci",
    ],
    "nuvoton": [
        "arch/arm/boot/dts/nuvoton",
        "arch/arm64/boot/dts/nuvoton",
        "arch/arm/mach-npcm",
        "drivers/soc/nuvoton",
    ],
}


@pytest.fixture(scope="module")
def shipped():
    return load_catalog()


def test_shipped_catalog_lists_the_ten_vendor_trees(shipped):
    vendor = {r.id: r for r in shipped.repos if r.owner}
    assert {i: r.url for i, r in vendor.items()} == VENDOR_TREES
    for repo in vendor.values():
        assert repo.owner == repo.id.split("-", 1)[0]
        assert repo.owner in repo.topics
    assert shipped.owners == {"aspeed", "nuvoton"}
    # T76.2: the six external libraries a Release pins have their own URLs;
    # T76.3: so do the four built from tarballs; T117.2: and linux-stable
    external = {"libspdm", "spdm-emu", "mctp", "nvme-cli", "libnvme", "ipmitool"}
    external |= {"i2c-tools", "ethtool", "tpm2-tss", "tpm2-tools", "linux-stable"}
    for repo in shipped.repos:
        if not repo.owner and repo.id not in external:
            assert repo.url.startswith("https://github.com/openbmc/"), repo.id


def test_vendor_kernels_add_only_their_own_directories(shipped):
    upstream = list(shipped.get_repo("linux").sparse)
    for owner, other in (("aspeed", "nuvoton"), ("nuvoton", "aspeed")):
        sparse = list(shipped.get_repo(f"{owner}-linux").sparse)
        assert sparse == upstream + [d for d in KERNEL_DIRS[owner] if d not in upstream]
        assert not set(KERNEL_DIRS[other]) - set(upstream) & set(sparse)


def test_nuvoton_kernel_is_held_at_the_branch_windows_can_check_out(shipped):
    assert shipped.get_repo("nuvoton-linux").ref == "NPCM-6.18-OpenBMC"
    assert [r.id for r in shipped.repos if r.ref] == ["nuvoton-linux"]


def test_vendor_openbmc_layers_are_sparse(shipped):
    assert shipped.get_repo("aspeed-openbmc").sparse == ("/meta-aspeed*/", "/meta-evb/")
    assert shipped.get_repo("nuvoton-openbmc").sparse == (
        "/meta-nuvoton*/",
        "/meta-evb/",
    )
    for repo_id in VENDOR_TREES:
        if "linux" not in repo_id and "openbmc" not in repo_id:
            if repo_id != "nuvoton-igps":
                assert shipped.get_repo(repo_id).sparse == ()


IGPS_TEXT = ("py", "xml", "bat", "md", "txt", "csv", "json", "ps1")


def test_igps_holds_its_scripts_without_the_prebuilt_images(shipped):
    sparse = shipped.get_repo("nuvoton-igps").sparse
    assert sparse == tuple(f"/**/*.{ext}" for ext in IGPS_TEXT)
    for binary in ("bin", "exe", "pyc", "gz", "der", "pem"):
        assert not any(p.endswith(f".{binary}") for p in sparse)


def test_igps_pattern_sparse_checks_out_text_only(library, tmp_path, capsys):
    files = {
        "GenerateAll.bat": "@echo off\n",
        "README.md": "igps\n",
        "py_scripts/ImageGeneration/build.py": "print(1)\n",
        "py_scripts/ImageGeneration/inputs/BootBlockAndHeader.xml": "<x/>\n",
        "py_scripts/ImageGeneration/inputs/bootblock.bin": "\x00" * 16,
        "py_scripts/tools/tool.exe": "MZ\n",
        "py_scripts/keys/key.der": "0\n",
    }
    (tmp_path / "igps").mkdir()
    work, bare, url = make_repo(tmp_path / "igps", "nuvoton-igps", files)
    sparse = ", ".join(f'"/**/*.{ext}"' for ext in IGPS_TEXT)
    path = tmp_path / "igps.toml"
    path.write_text(
        MINI_CATALOG
        + f'\n[[repos]]\nid = "nuvoton-igps"\nowner = "nuvoton"\nurl = "{url}"\n'
        + f'topics = ["nuvoton"]\nsparse = [{sparse}]\n',
        encoding="utf-8",
        newline="",
    )
    code, out = run(capsys, "clone", "nuvoton-igps", catalog_file=path)
    assert code == 0, out
    tree = next(p for p in (library / "code" / "nuvoton-igps").iterdir() if p.is_dir())
    held = {
        p.relative_to(tree).as_posix()
        for p in tree.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(tree).parts
    }
    held.discard(code_mod.TREE_META)
    assert held == {
        "GenerateAll.bat",
        "README.md",
        "py_scripts/ImageGeneration/build.py",
        "py_scripts/ImageGeneration/inputs/BootBlockAndHeader.xml",
    }


def test_soc_topics_find_the_vendor_trees(shipped):
    def ids(topic):
        return {r.id for r in shipped.by_topic(topic)}

    assert {"aspeed-linux", "aspeed-u-boot", "aspeed-socsec"} <= ids("ast2600")
    assert "aspeed-linux" in ids("ast2700")
    assert {"nuvoton-linux", "nuvoton-bootblock"} <= ids("npcm7xx")
    assert {"nuvoton-linux", "nuvoton-npcm8xx-bootblock", "nuvoton-igps"} <= ids(
        "npcm8xx"
    )
    assert not {i for i in ids("ast2600") if i.startswith("nuvoton-")}
    assert not {i for i in ids("npcm8xx") if i.startswith("aspeed-")}


def test_repos_comment_no_longer_says_upstream_only():
    text = DEFAULT_CATALOG.read_text("utf-8")
    assert "Upstream OpenBMC only" not in text


# ------------------------------------------------------------ CLI


@pytest.fixture
def vendor(tmp_path):
    (tmp_path / "vendor").mkdir()
    return make_repo(tmp_path / "vendor", "acme-thing", THING_FILES)


@pytest.fixture
def catalog_file(tmp_path, remotes, vendor):
    text = (
        MINI_CATALOG
        + f"""
[[repos]]
id = "openbmc"
url = "{remotes["openbmc"][1]}"
topics = ["release", "recipes"]
sparse = ["meta-phosphor"]

[[repos]]
id = "thing"
url = "{remotes["thing"][1]}"
topics = ["power", "state"]

[[repos]]
id = "acme-thing"
owner = "acme"
url = "{vendor[2]}"
topics = ["acme", "power"]
"""
    )
    path = tmp_path / "catalog.toml"
    path.write_text(text, encoding="utf-8", newline="")
    return path


def _config_release(library):
    library.mkdir(exist_ok=True)
    (library / "config.toml").write_text(
        '[code]\nrelease = "1.0.0"\n', encoding="utf-8"
    )


def test_vendor_tree_clones_at_default_and_ref(
    library,
    catalog_file,
    vendor,
    capsys,
):
    head = git("rev-parse", "HEAD", cwd=vendor[0])
    code, out = run(capsys, "clone", "acme-thing", catalog_file=catalog_file)
    assert code == 0, out
    assert out.startswith(f"cloned acme-thing {head[:7]} (main ")
    argv = ["clone", "acme-thing", "--ref", "main", "--force"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and f"acme-thing {head[:7]} (main " in out
    code, out = run(
        capsys, "grep", "acme-thing", "powerState", catalog_file=catalog_file
    )
    assert code == 0 and out.splitlines()[0].startswith(f"acme-thing@{head[:7]} ")
    code, out = run(capsys, "repos", "--topic", "acme", catalog_file=catalog_file)
    assert code == 0 and out.startswith("acme-thing\t")


@pytest.mark.parametrize(
    "argv",
    [
        ["clone", "acme-thing", "--release", "1.0.0"],
        ["grep", "acme-thing", "x", "--release", "1.0.0"],
        ["code", "acme-thing", "README.md", "--release", "1.0.0"],
    ],
)
def test_release_on_a_vendor_tree_is_refused(
    library,
    catalog_file,
    capsys,
    monkeypatch,
    argv,
):
    def no_git(*a, **k):
        raise AssertionError("git must not run")

    monkeypatch.setattr(code_mod, "run_git", no_git)
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 2
    assert (
        out.strip() == "acme-thing has no Release; use --ref with an SDK branch or tag"
    )
    assert not (library / "code" / "acme-thing").exists()


def test_config_release_is_not_used_for_a_vendor_tree(
    library,
    catalog_file,
    remotes,
    vendor,
    capsys,
):
    _config_release(library)
    note = "note: acme-thing has no Release; config.toml release 1.0.0 not used"
    code, out = run(capsys, "clone", "acme-thing", catalog_file=catalog_file)
    assert code == 0, out
    assert out.splitlines()[0] == note
    assert out.splitlines()[1].startswith("cloned acme-thing ")
    assert "(main " in out
    code, out = run(
        capsys, "grep", "acme-thing", "powerState", catalog_file=catalog_file
    )
    assert code == 0 and out.splitlines()[0] == note
    assert out.splitlines()[1].startswith("acme-thing@")
    argv = ["code", "acme-thing", "README.md"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and out.splitlines()[0] == note
    # an upstream tree still follows the configured Release
    code, out = run(capsys, "clone", "thing", catalog_file=catalog_file)
    assert code == 0 and out.splitlines()[0] == "release: 1.0.0 (from config.toml)"
    first = remotes["thing"][2]
    assert f"cloned thing {first[:7]} (release 1.0.0)" in out


def test_unlisted_vendor_id_is_not_guessed(
    library,
    catalog_file,
    capsys,
    monkeypatch,
    tmp_path,
):
    (tmp_path / "guess").mkdir()
    make_repo(tmp_path / "guess", "acme-zephyr", {"a.txt": "hello\n"})
    make_repo(tmp_path / "guess", "extra", {"a.txt": "hello\n"})
    monkeypatch.setattr(code_mod, "GUESS_BASE", (tmp_path / "guess").as_uri() + "/")
    code, out = run(capsys, "clone", "acme-zephyr", catalog_file=catalog_file)
    assert code == 2
    assert out.strip() == (
        "acme-zephyr is not in the catalog; vendor repositories are cloned "
        "only from catalog entries (bmcspec repos lists them)"
    )
    assert not (library / "code" / "acme-zephyr").exists()
    code, out = run(capsys, "clone", "ACME-Zephyr", catalog_file=catalog_file)
    assert code == 2 and "vendor repositories" in out
    # an id whose prefix is no owner is still guessed under openbmc
    code, out = run(capsys, "clone", "extra", catalog_file=catalog_file)
    assert code == 0 and out.splitlines()[1].startswith("cloned extra ")


def _pinned_catalog(tmp_path, url, ref):
    path = tmp_path / "pinned.toml"
    text = MINI_CATALOG + (
        f'\n[[repos]]\nid = "acme-pinned"\nowner = "acme"\nurl = "{url}"\n'
        f'topics = ["acme"]\nref = "{ref}"\n'
    )
    path.write_text(text, encoding="utf-8", newline="")
    return path


def test_catalog_ref_replaces_the_remote_default_branch(
    library, vendor, capsys, tmp_path
):
    work, bare, url = vendor
    main_head = git("rev-parse", "HEAD", cwd=work)
    git("checkout", "-q", "-b", "sdk-2", cwd=work)
    sdk_head = commit(work, {"src/sdk.c": "int sdk2;\n"}, "sdk 2")
    push(work, "sdk-2")
    git("checkout", "-q", "main", cwd=work)

    catalog_file = _pinned_catalog(tmp_path, url, "main")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"cloned acme-pinned {main_head[:7]} (main ")

    catalog_file = _pinned_catalog(tmp_path, url, "sdk-2")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0, out
    assert out.startswith(f"cloned acme-pinned {sdk_head[:7]} (sdk-2 ")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"held acme-pinned {sdk_head[:7]} (sdk-2 ")
    # the reading commands pick the tree the catalog's ref names, not the
    # one an earlier ref left behind
    code, out = run(capsys, "grep", "acme-pinned", "sdk2", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"acme-pinned@{sdk_head[:7]} src/sdk.c:1")
    argv = ["code", "acme-pinned", "README.md"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and f"| acme-pinned {sdk_head[:7]} | sdk-2 " in out
    # --ref still reaches any branch
    argv = ["grep", "acme-pinned", "powerState", "--ref", "main"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"acme-pinned@{main_head[:7]} ")


def _sdk_branch(work):
    git("checkout", "-q", "-b", "sdk-2", cwd=work)
    sdk_head = commit(work, {"src/sdk.c": "int sdk2;\n"}, "sdk 2")
    push(work, "sdk-2")
    git("checkout", "-q", "main", cwd=work)
    return sdk_head


def test_a_changed_catalog_ref_supersedes_the_old_tree_and_prune_removes_it(
    library, vendor, capsys, tmp_path
):
    work, bare, url = vendor
    main_head = git("rev-parse", "HEAD", cwd=work)
    sdk_head = _sdk_branch(work)
    catalog_file = _pinned_catalog(tmp_path, url, "main")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0, out
    catalog_file = _pinned_catalog(tmp_path, url, "sdk-2")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0, out
    lines = out.splitlines()
    assert lines[0].startswith(f"cloned acme-pinned {sdk_head[:7]} (sdk-2 ")
    assert lines[1].startswith(f"superseded acme-pinned {main_head[:7]} (main ")
    old_dir = library / "code" / "acme-pinned" / main_head
    meta = json.loads((old_dir / code_mod.TREE_META).read_text("utf-8"))
    assert meta["superseded_by"] == sdk_head

    code, out = run(capsys, "prune", "--yes", catalog_file=catalog_file)
    assert code == 0, out
    assert not old_dir.exists()
    assert (library / "code" / "acme-pinned" / sdk_head).is_dir()
    code, out = run(capsys, "grep", "acme-pinned", "sdk2", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"acme-pinned@{sdk_head[:7]} src/sdk.c:1")
    argv = ["code", "acme-pinned", "README.md"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and f"| acme-pinned {sdk_head[:7]} | sdk-2 " in out


def test_reading_without_a_current_default_tree_prefers_one_prune_keeps(
    library, catalog_file, vendor, capsys
):
    # --ref main held; a plain clone fetches main's next commit; main moves
    # back and clone --force lands on the --ref tree, retiring the default
    # tree: reading must not pick the superseded one although it is newer
    work, bare, url = vendor
    first = git("rev-parse", "HEAD", cwd=work)
    argv = ["clone", "acme-thing", "--ref", "main"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0, out
    ref_dir = library / "code" / "acme-thing" / first
    meta_path = ref_dir / code_mod.TREE_META
    meta = json.loads(meta_path.read_text("utf-8"))
    meta["fetched_at"] = "2026-01-01T00:00:00+00:00"  # certainly the older one
    meta_path.write_text(json.dumps(meta), encoding="utf-8", newline="")
    second = commit(work, {"README.md": "moved\n"}, "second")
    push(work)
    code, out = run(capsys, "clone", "acme-thing", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"cloned acme-thing {second[:7]} ")
    git("reset", "-q", "--hard", first, cwd=work)
    git("push", "-q", "-f", "origin", "main", cwd=work)
    argv = ["clone", "acme-thing", "--force"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0, out
    assert f"superseded acme-thing {second[:7]} " in out
    argv = ["code", "acme-thing", "README.md"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and f"| acme-thing {first[:7]} | main " in out


def _no_git(*a, **k):
    raise AssertionError("git must not run")


def test_a_ref_clone_answers_the_catalog_ref(
    library, vendor, capsys, tmp_path, monkeypatch
):
    work, bare, url = vendor
    sdk_head = _sdk_branch(work)
    catalog_file = _pinned_catalog(tmp_path, url, "sdk-2")
    argv = ["clone", "acme-pinned", "--ref", "sdk-2"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"cloned acme-pinned {sdk_head[:7]} ")
    with monkeypatch.context() as m:
        m.setattr(code_mod, "run_git", _no_git)
        code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0, out
    assert out.startswith(f"held acme-pinned {sdk_head[:7]} (sdk-2 ")
    assert "superseded" not in out
    code, out = run(capsys, "grep", "acme-pinned", "sdk2", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"acme-pinned@{sdk_head[:7]} src/sdk.c:1")
    argv = ["code", "acme-pinned", "README.md"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0 and f"| acme-pinned {sdk_head[:7]} | sdk-2 " in out


def test_the_catalog_ref_answers_a_ref_clone(
    library, vendor, capsys, tmp_path, monkeypatch
):
    work, bare, url = vendor
    sdk_head = _sdk_branch(work)
    catalog_file = _pinned_catalog(tmp_path, url, "sdk-2")
    code, out = run(capsys, "clone", "acme-pinned", catalog_file=catalog_file)
    assert code == 0 and out.startswith(f"cloned acme-pinned {sdk_head[:7]} ")
    monkeypatch.setattr(code_mod, "run_git", _no_git)
    argv = ["clone", "acme-pinned", "--ref", "sdk-2"]
    code, out = run(capsys, *argv, catalog_file=catalog_file)
    assert code == 0, out
    assert out.startswith(f"held acme-pinned {sdk_head[:7]} (sdk-2 ")


def test_golden_questions_cover_the_vendor_trees():
    text = (DEFAULT_CATALOG.parents[2] / "docs" / "golden-questions.md").read_text(
        "utf-8"
    )
    rows = {
        line.split("|")[1].strip(): line
        for line in text.splitlines()
        if line.startswith("| V")
    }
    for gid, tree in (
        ("V1", "aspeed-linux"),
        ("V2", "nuvoton-linux"),
        ("V3", "aspeed-u-boot"),
        ("V4", "linux"),
    ):
        assert f"`clone {tree}`" in rows[gid], gid
        assert "(2026-09-22)" in rows[gid], gid
