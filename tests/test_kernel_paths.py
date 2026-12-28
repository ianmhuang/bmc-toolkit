"""T117.2: ``clone --path`` adds directories to a sparse Code Tree in place,
``code`` says when a file is only not checked out, ``repos --kernels`` lists
the kernel of each platform layer of a Release. ``file://`` remotes only.
"""

import json
from types import SimpleNamespace

import pytest

from bmc_toolkit.spec import catalog as catalog_mod
from bmc_toolkit.spec import cli
from bmc_toolkit.spec import code as code_mod
from bmc_toolkit.spec.cli import main
from tests.conftest import MINI_CATALOG
from tests.test_code import commit, git, make_repo, make_scenario, push

FILES = {
    "README": "r\n",
    "net/mctp/route.c": "int route;\n",
    "drivers/usb/gadget/composite.c": "int gadget;\n",
    "drivers/usb/gadget/udc/aspeed.c": "int udc;\n",
    "drivers/usb/core/hub.c": "int hub;\n",
    "drivers/i2c/i2c.c": "int i2c;\n",
}
ASPEED = "meta-aspeed/recipes-kernel/linux"


def _build(root):
    kernel, _bare, _url = make_repo(root, "linux", FILES)
    first = git("rev-parse", "HEAD", cwd=kernel)
    git("tag", "v1", cwd=kernel)
    second = commit(kernel, {"net/mctp/route.c": "int newer;\n"}, "second")
    git("push", "-q", "origin", "main", "--tags", cwd=kernel)
    recipes = {
        f"{ASPEED}/linux-aspeed_git.bb": 'KBRANCH ?= "dev-6.6"\n'
        f'LINUX_VERSION ?= "6.6.92"\nSRCREV="{first}"\nrequire linux-aspeed.inc\n',
        f"{ASPEED}/linux-aspeed.inc": 'KSRC ?= "git://example.org/openbmc/linux;'
        'protocol=https;branch=${KBRANCH}"\nSRC_URI += "${KSRC}"\n',
        "meta-hpe/recipes-kernel/linux/linux-obmc_5.14.bb": 'KSRC = "git://'
        'github.com/HewlettPackard/gxp-linux.git;branch=gxp;protocol=https"\n'
        f'SRCREV = "{"c" * 40}"\nSRC_URI = "${{KSRC}} file://defconfig"\n',
        "meta-x/recipes-kernel/linux/linux-direct_git.bb": "SRC_URI = "
        f'"git://example.org/x/linux-tools"\nSRCREV = "{second}"\n',
    }
    distro, _bare, _url = make_repo(root, "openbmc", recipes)
    git("tag", "1.0", cwd=distro)
    git("push", "-q", "origin", "--tags", cwd=distro)
    make_repo(root, "whole", {"src/a.c": "int a;\n"})
    return first, second


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    first, second = make_scenario(tmp_path, "kernel-paths", _build)
    library = tmp_path / "library"
    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(library))

    class World:
        commits = (first, second)
        root = library

        def catalog(self, sparse='["net/mctp"]'):
            entries = {
                "openbmc": 'sparse = ["/**/*.bb", "/**/*.inc"]',
                "linux": f"sparse = {sparse}",
                "whole": "",
            }
            text = MINI_CATALOG
            for name, more in entries.items():
                url = (tmp_path / f"{name}.git").as_uri()
                text += f'\n[[repos]]\nid = "{name}"\nurl = "{url}"\n'
                text += f'topics = ["x"]\n{more}\n'
            path = tmp_path / "catalog.toml"
            path.write_text(text, encoding="utf-8", newline="")
            return str(path)

        def run(self, *argv, sparse='["net/mctp"]'):
            code = main(["--catalog", self.catalog(sparse), *argv])
            return code, capsys.readouterr().out

        def tree(self, sha, repo="linux"):
            return library / "code" / repo / sha

        def meta(self, sha):
            path = self.tree(sha) / code_mod.TREE_META
            return json.loads(path.read_text(encoding="utf-8"))

    return World()


def _files(tree):
    return sorted(
        p.relative_to(tree).as_posix()
        for p in tree.rglob("*")
        if p.is_file() and ".git" not in p.parts and p.name != code_mod.TREE_META
    )


CATALOG_FILES = ["README", "net/mctp/route.c"]
GADGET = ["drivers/usb/gadget/composite.c", "drivers/usb/gadget/udc/aspeed.c"]


# ------------------------------------------------------------- AC-1, AC-2


@pytest.mark.parametrize("how", [[], ["--ref", "v1"], ["--release", "1.0"]])
def test_a_path_is_checked_out_besides_the_catalogs(world, how):
    sha = world.commits[1] if not how else world.commits[0]
    argv = ["clone", "linux", *how, "--path", "drivers/usb/gadget"]
    code, out = world.run(*argv)
    assert code == 0, out
    note = f"note: linux {sha[:7]} now also holds drivers/usb/gadget"
    assert out.splitlines()[-1] == note
    assert _files(world.tree(sha)) == sorted(CATALOG_FILES + GADGET)
    assert world.meta(sha)["sparse"] == ["net/mctp"]
    assert world.meta(sha)["added"] == ["drivers/usb/gadget"]
    code, out = world.run("grep", "linux", "gadget", *how)
    assert f"linux@{sha[:7]} drivers/usb/gadget/composite.c:1 | int gadget;" in out


def test_a_held_tree_gains_paths_in_place(world):
    sha = world.commits[1]
    assert world.run("clone", "linux")[0] == 0
    code, out = world.run(
        "clone", "linux", "--path", "drivers/usb/gadget/", "--path", "drivers\\i2c"
    )
    assert code == 0
    assert out.startswith(f"held linux {sha[:7]}")
    assert "now also holds drivers/usb/gadget, drivers/i2c" in out
    assert _files(world.tree(sha)) == sorted(
        [*CATALOG_FILES, *GADGET, "drivers/i2c/i2c.c"]
    )
    tree = world.tree(sha)
    assert git("rev-parse", "HEAD", cwd=tree) == sha
    assert git("status", "--porcelain", "-uno", cwd=tree) == ""


def test_a_file_brings_its_directory(world):
    argv = ["clone", "linux", "--path", "drivers/usb/gadget/composite.c"]
    code, out = world.run(*argv)
    assert code == 0 and "now also holds drivers/usb/gadget\n" in out
    assert world.meta(world.commits[1])["added"] == ["drivers/usb/gadget"]


@pytest.mark.parametrize("path", ["README", "net/mctp", "net/mctp/route.c"])
def test_a_path_already_there_changes_nothing(world, path):
    code, out = world.run("clone", "linux", "--path", path)
    assert code == 0
    assert out.splitlines()[-1].endswith(f"already holds {path}")
    assert "added" not in world.meta(world.commits[1])


def test_a_wider_path_takes_in_the_narrower_one(world):
    sha = world.commits[1]
    world.run("clone", "linux", "--path", "drivers/usb/gadget")
    assert world.run("clone", "linux", "--path", "drivers")[0] == 0
    assert world.meta(sha)["added"] == ["drivers"]
    assert _files(world.tree(sha)) == sorted(FILES)
    code, out = world.run("clone", "linux", "--path", "drivers/usb/core")
    assert code == 0 and "already holds drivers/usb/core" in out


def test_added_paths_survive_later_clones_and_a_changed_catalog(world):
    sha = world.commits[1]
    world.run("clone", "linux", "--path", "drivers/usb/gadget")
    code, out = world.run("clone", "linux")
    assert code == 0 and "note:" not in out
    assert _files(world.tree(sha)) == sorted(CATALOG_FILES + GADGET)
    wider = '["net/mctp", "drivers/i2c"]'
    code, out = world.run("clone", "linux", sparse=wider)
    assert code == 0
    assert (
        "now holds the catalog's paths (net/mctp, drivers/i2c) instead of (net/mctp)"
        in out
    )
    assert _files(world.tree(sha)) == sorted(
        [*CATALOG_FILES, *GADGET, "drivers/i2c/i2c.c"]
    )
    assert world.meta(sha)["added"] == ["drivers/usb/gadget"]


def test_the_note_names_the_catalogs_old_path_inside_an_added_one(world):
    world.run("clone", "linux", "--path", "net")
    code, out = world.run("clone", "linux", sparse='["drivers/i2c"]')
    assert code == 0
    assert "the catalog's paths (drivers/i2c) instead of (net/mctp)" in out


def test_a_catalog_that_wants_everything_drops_the_added_paths(world):
    sha = world.commits[1]
    world.run("clone", "linux", "--path", "drivers/usb/gadget")
    assert world.run("clone", "linux", sparse="[]")[0] == 0
    assert _files(world.tree(sha)) == sorted(FILES)
    assert "added" not in world.meta(sha)


def test_a_tree_of_an_older_version_has_no_added_paths(world):
    world.run("clone", "linux")
    library = code_mod.CodeLibrary(world.root)
    assert "added" not in world.meta(world.commits[1])
    assert library.trees("linux")[0].added == ()


# ------------------------------------------------------------- AC-3, AC-4


@pytest.mark.parametrize(
    "path",
    ["/etc", "../x", "a/../../x", "C:/x", "drivers/*", "drivers/?sb", "[a]", "", "."],
)
def test_a_path_that_is_none_is_refused_before_anything_is_fetched(world, path):
    code, out = world.run("clone", "linux", "--path", "net/mctp", "--path", path)
    assert code == 2
    assert (path or "an empty path") in out and "--path takes one path" in out
    assert not world.root.exists() or not list(world.root.rglob(code_mod.TREE_META))


@pytest.mark.parametrize("path", ["drivers/usb/gone", "Drivers/usb", "README/x"])
def test_a_path_the_commit_lacks_leaves_the_tree_alone(world, path):
    sha = world.commits[1]
    world.run("clone", "linux", "--path", "drivers/i2c")
    before, meta = _files(world.tree(sha)), world.meta(sha)
    code, out = world.run(
        "clone", "linux", "--path", "drivers/usb/gadget", "--path", path
    )
    assert code == 2
    assert out.splitlines()[-1] == f"{path} is not in linux {sha[:7]}"
    assert _files(world.tree(sha)) == before and world.meta(sha) == meta


def test_an_unreachable_remote_leaves_the_tree_and_the_next_clone_adds(world):
    sha = world.commits[1]
    world.run("clone", "linux")
    before, meta = _files(world.tree(sha)), world.meta(sha)
    bare = world.root.parent / "linux.git"
    away = bare.rename(bare.with_name("away.git"))
    code, out = world.run("clone", "linux", "--path", "drivers/usb/gadget")
    assert code == 1 and "cannot check out drivers/usb/gadget in linux" in out
    assert _files(world.tree(sha)) == before and world.meta(sha) == meta
    away.rename(bare)
    assert world.run("clone", "linux", "--path", "drivers/usb/gadget")[0] == 0
    assert _files(world.tree(sha)) == sorted(CATALOG_FILES + GADGET)


def test_a_repository_held_whole_has_nothing_to_add(world):
    code, out = world.run("clone", "whole", "--path", "src")
    assert code == 0
    assert "holds the whole repository; nothing to add" in out
    code, out = world.run("clone", "whole", "--path", "nowhere")
    assert code == 2 and "nowhere is not in whole" in out


def test_a_repository_held_by_patterns_takes_no_path(world):
    code, out = world.run("clone", "openbmc", "--path", "meta-aspeed")
    assert code == 2 and "held by file patterns" in out
    assert not list(world.root.rglob(code_mod.TREE_META))


# ------------------------------------------------------------------- AC-5


@pytest.mark.parametrize("how", ["", "--ref v1", "--release 1.0"])
def test_code_names_the_clone_that_fetches_the_file(world, how):
    world.run("clone", "linux", *how.split())
    argv = ["code", "linux", "drivers/usb/gadget/composite.c", *how.split()]
    code, out = world.run(*argv)
    assert code == 2 and "it is not checked out; run: bmcspec clone linux" in out
    command = out.strip().rpartition("run: bmcspec ")[2].split()
    assert command == ["clone", "linux", *how.split(), "--path", "drivers/usb/gadget"]
    assert world.run(*command)[0] == 0
    code, out = world.run(*argv)
    assert code == 0 and "int gadget;" in out


@pytest.mark.parametrize("how", ["--ref v1", "--release 1.0"])
def test_code_without_a_flag_names_the_tree_it_read(world, how):
    world.run("clone", "linux", *how.split())
    argv = ["code", "linux", "drivers/usb/gadget/composite.c"]
    command = world.run(*argv)[1].strip().rpartition("run: bmcspec ")[2].split()
    assert command == ["clone", "linux", *how.split(), "--path", "drivers/usb/gadget"]
    assert world.run(*command)[0] == 0
    code, out = world.run(*argv)
    assert code == 0 and f"linux {world.commits[0][:7]}" in out
    assert [t.commit for t in code_mod.CodeLibrary(world.root).trees("linux")] == [
        world.commits[0]
    ]


def test_code_names_a_superseded_tree_by_its_commit(world):
    world.run("clone", "linux", "--ref", "v1")
    library = code_mod.CodeLibrary(world.root)
    tree = library.trees("linux")[0]
    tree.superseded_by = "f" * 40
    library.write_tree(tree)
    argv = ["code", "linux", "drivers/usb/gadget/composite.c"]
    command = world.run(*argv)[1].strip().rpartition("run: bmcspec ")[2].split()
    assert command[2:4] == ["--ref", world.commits[0]]
    assert world.run(*command)[0] == 0
    assert world.run(*argv)[0] == 0


@pytest.mark.parametrize("path", ["README", "net/mctp/route.c"])
def test_code_names_no_clone_for_a_file_missing_from_a_held_directory(world, path):
    world.run("clone", "linux")
    (world.tree(world.commits[1]) / path).unlink()
    code, out = world.run("code", "linux", path)
    assert code == 2 and "run:" not in out and "is not a file in" in out


def test_code_quotes_a_directory_with_a_space(world):
    class Args:
        path = "a b/c.c"
        ref, release = "v1", None

    name = code_mod.Provenance("ref", "v1")
    tree = code_mod.Tree("linux", "", "a" * 40, world.root, name, sparse=("net/mctp",))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(code_mod, "left_out", lambda tree, path: "a b")
        said = cli._not_checked_out(Args, tree, SimpleNamespace(id="linux"))
    assert said.endswith('--ref v1 --path "a b"')


@pytest.mark.parametrize("path", ["drivers/usb/none.c", "drivers/usb", "net/mctp"])
def test_code_keeps_its_message_for_what_is_no_file(world, path):
    world.run("clone", "linux")
    code, out = world.run("code", "linux", path)
    assert code == 2
    assert out.strip() == f"{path} is not a file in linux {world.commits[1][:7]}"


def test_code_on_a_pattern_tree_says_why_there_is_no_command(world):
    make = world.root.parent
    distro, _bare, _url = make_repo(
        make / "p", "openbmc", {"meta-x/a.bb": "A\n", "meta-x/a.patch": "P\n"}
    )
    push(distro)
    library = code_mod.CodeLibrary(world.root)
    library.clone(
        "openbmc",
        _url,
        code_mod.Provenance("default", ""),
        sparse=("/**/*.bb",),
    )
    code, out = world.run("code", "openbmc", "meta-x/a.patch")
    assert code == 2 and "not checked out" in out and "file patterns" in out


# ------------------------------------------------------------------- AC-6


def test_the_catalog_lists_the_stable_kernel():
    catalog = catalog_mod.load_catalog()
    stable = catalog.get_repo("linux-stable")
    assert stable.url == "https://github.com/gregkh/linux.git"
    assert stable.sparse == catalog.get_repo("linux").sparse
    assert not stable.owner and not stable.release_recipe
    assert "linux-stable" in {r.id for r in catalog.by_topic("mctp")}


# ------------------------------------------------------------------- AC-7


def test_kernels_of_a_release(world):
    first, _second = world.commits
    code, out = world.run("repos", "--kernels", "--release", "1.0")
    assert code == 0
    lines = out.splitlines()
    assert lines[-3].startswith("release: 1.0 -> openbmc ")
    assert lines[-2:] == [
        f"{ASPEED}/linux-aspeed_git.bb\tlinux\tdev-6.6\t{first}\t6.6.92",
        "meta-hpe/recipes-kernel/linux/linux-obmc_5.14.bb\t"
        "https://github.com/HewlettPackard/gxp-linux.git (not in catalog)\tgxp\t"
        f"{'c' * 40}\t-",
    ]
    held = {p.parent.parent.name for p in world.root.rglob(code_mod.TREE_META)}
    assert held == {"openbmc"}


def test_kernels_uses_the_configured_release(world):
    world.root.mkdir(exist_ok=True)
    config = world.root / "config.toml"
    config.write_text('[code]\nrelease = "1.0"\n', encoding="utf-8", newline="")
    code, out = world.run("repos", "--kernels")
    assert code == 0 and "release: 1.0 (config.toml) -> openbmc " in out
    assert "linux-aspeed_git.bb\tlinux\t" in out


@pytest.mark.parametrize(
    ("argv", "said"),
    [
        (["--kernels"], "--kernels needs a release"),
        (["--release", "1.0"], "--release goes with --kernels"),
        (["--kernels", "--release", "1.0", "--topic", "x"], "not two of them"),
        (["--kernels", "--release", "9.9"], "git clone failed"),
    ],
)
def test_kernels_refused(world, argv, said):
    code, out = world.run("repos", *argv)
    assert code == 2 and said in out


def test_a_kernel_value_the_recipe_does_not_set_is_a_dash(tmp_path):
    recipe = tmp_path / "meta-x" / "linux-x_git.bb"
    recipe.parent.mkdir()
    text = 'KSRC = "git://h/x/linux;branch=${NOPE}"\nSRC_URI = "${KSRC}"\n'
    recipe.write_text(text, encoding="utf-8", newline="")
    (kernel,) = code_mod.kernels(tmp_path)
    assert kernel == code_mod.Kernel(
        "meta-x/linux-x_git.bb", "git://h/x/linux", "${NOPE}", "-", "-"
    )
