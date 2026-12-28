"""Code Trees: shallow checkouts of the Source Catalog's repositories, held
in the Library one directory per commit, reached by a Ref, a Release or the
default branch, searched and read with ``git``.

Layout::

    <library>/code/<repo>/<commit>/     the checkout (a git work tree)
    <library>/code/<repo>/<commit>/.bmc-tree.json
        {"repo": id, "url": ..., "commit": full sha,
         "provenance": {"kind": "default" | "ref" | "release", "name": ...,
                        "openbmc_commit": sha (release only)},
         "fetched_at": ISO 8601 UTC, "superseded_by": sha (optional),
         "default_branch": name (optional; a ref or release tree the
                           latest default-branch clone resolved to),
         "also": [provenance, ...] (optional; ref and release names a
                 later clone resolved to this commit),
         "catalog_known": false when the repository is not in the catalog
                          and its URL was guessed under GUESS_BASE,
         "sparse": [path or pattern, ...] the paths checked out ([] for
                   the whole repository; absent in a tree written before
                   trees recorded them)}
    <library>/config.toml
        [code]
        release = "2.18.0"          default Release for every repository
        [code.checkouts]
        bmcweb = "/path/to/bmcweb"  a user checkout, wins over the Library

A Release is a tag or branch of ``openbmc/openbmc``; the recipes of its
layers pin every component with ``SRCREV``: the top-level ``meta-*``
layers, and the Yocto layers under ``upstream-layers/`` (``master`` since
2026-03) or ``poky/`` (2.18.0 and before). ``openbmc/openbmc`` is held as a
sparse Code Tree of its own (the recipe files of every layer) so a Release
resolves without the network once fetched. A held tree whose recorded
paths differ from the catalog's is brought to them in place
(``CodeLibrary.ensure_sparse``).

Standard library only; ``git`` and ``gh`` run as subprocesses with UTF-8.
"""

import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from bmc_toolkit.spec.library import atomic_write_json

CODE_DIRNAME = "code"
TREE_META = ".bmc-tree.json"
CONFIG_NAME = "config.toml"
OPENBMC_REPO = "openbmc"  # catalog id of openbmc/openbmc, the release source
GUESS_BASE = "https://github.com/openbmc/"  # where an unlisted repository is looked for
GIT_TIMEOUT = 600  # seconds for one git command
MAX_WHOLE_FILE = 200  # ``code`` prints a longer file only with --lines

_SHA = re.compile(r"^[0-9a-f]{7,40}$")
_SRC_URI = re.compile(r'SRC_URI\s*(?:=|\?=|:=|\+=)\s*"([^"]*)"', re.MULTILINE)


def _fetch_time() -> str:
    """A tree's fetched_at: ISO 8601 UTC with microseconds, so two clones in
    one second still sort newest first (a whole-second stamp from an older
    version sorts before a same-second one with a fraction)."""
    return datetime.now(UTC).isoformat(timespec="microseconds")


class CodeError(Exception):
    """A git or gh operation failed, or an input cannot be used; the message
    is for the user (exit 2 unless stated)."""


class SparseError(CodeError):
    """A held tree could not take the catalog's paths (exit 1, not 2: the
    user has nothing to change; the next command tries again)."""


class NoRecipe(CodeError):
    """No recipe of the Release names the repository."""


class GitMissing(CodeError):
    """git is not on PATH."""


@dataclass(frozen=True)
class Provenance:
    kind: str  # default | ref | release | checkout
    name: str  # branch, ref, release name, or the checkout path
    openbmc_commit: str | None = None

    def label(self, fetched_at: str | None = None) -> str:
        """The provenance as it appears in a cite: line."""
        if self.kind == "checkout":
            return "user checkout"
        if self.kind == "release":
            return f"release {self.name}"
        day = f" {fetched_at[:10]}" if fetched_at else ""
        return f"{self.name}{day}"

    def to_dict(self) -> dict:
        out = {"kind": self.kind, "name": self.name}
        if self.openbmc_commit:
            out["openbmc_commit"] = self.openbmc_commit
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Provenance":
        return cls(
            str(data.get("kind", "ref")),
            str(data.get("name", "")),
            data.get("openbmc_commit"),
        )


@dataclass
class Tree:
    """One held Code Tree, or a user checkout."""

    repo: str
    url: str
    commit: str
    path: Path
    provenance: Provenance
    fetched_at: str = ""
    superseded_by: str | None = None
    catalog_known: bool = True
    default_branch: str | None = None
    also: list[Provenance] = field(default_factory=list)
    sparse: tuple[str, ...] | None = None  # None: not recorded
    added: tuple[str, ...] = ()  # directories `clone --path` added to them

    @property
    def short(self) -> str:
        return self.commit[:7]

    def name_for(self, asked: Provenance) -> Provenance | None:
        """The name the tree answers ``asked`` with: its own provenance or
        an ``also`` entry of the same moving name; None when neither is.
        Cloning uses this: a --ref and a default tree of one branch are one
        name (``_one_branch``), so either answers the other."""
        for name in (self.provenance, *self.also):
            if _one_branch(name, asked):
                return name
        return None

    def answers(self, kinds: tuple[str, ...], name: str) -> Provenance | None:
        """Its own provenance or an ``also`` entry of one of ``kinds``
        called ``name``; None when neither is. Reading commands use this:
        each lookup names the kinds it accepts (``--release`` takes only
        release trees, the openbmc release source only ref trees)."""
        for held in (self.provenance, *self.also):
            if held.kind in kinds and held.name == name:
                return held
        return None

    def as_asked(self, name: Provenance) -> "Tree":
        """The tree as a reading command cites it when ``name`` found it:
        an ``also`` entry stands in for the provenance."""
        return replace(self, provenance=name) if name in self.also else self

    @property
    def is_default(self) -> bool:
        """The tree answers a default-branch clone: fetched as one, or a ref
        or release tree the latest default-branch clone resolved to."""
        return self.provenance.kind == "default" or bool(self.default_branch)

    @property
    def label(self) -> str:
        return f"{self.repo} {self.short}"

    @property
    def superseded(self) -> bool:
        return bool(self.superseded_by)

    def to_meta(self) -> dict:
        meta = {
            "repo": self.repo,
            "url": self.url,
            "commit": self.commit,
            "provenance": self.provenance.to_dict(),
            "fetched_at": self.fetched_at,
        }
        if self.superseded_by:
            meta["superseded_by"] = self.superseded_by
        if self.default_branch:
            meta["default_branch"] = self.default_branch
        if self.also:
            meta["also"] = [name.to_dict() for name in self.also]
        if not self.catalog_known:
            meta["catalog_known"] = False
        if self.sparse is not None:
            meta["sparse"] = list(self.sparse)
        if self.added:
            meta["added"] = list(self.added)
        return meta


@dataclass
class Config:
    release: str | None = None
    checkouts: dict[str, Path] = field(default_factory=dict)


# ------------------------------------------------------------------ git


def git_path() -> str:
    path = shutil.which("git")
    if not path:
        raise GitMissing("git is not on PATH; install git to work with Code Trees")
    return path


def run_git(
    args: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
    timeout: int = GIT_TIMEOUT,
):
    """Run git with UTF-8 text; CodeError with the last output line on
    failure when ``check``, and after ``timeout`` seconds."""
    # longpaths: the Library path plus a 40-character commit plus a recipe
    # path passes Windows' 260-character limit; autocrlf off keeps files as
    # the repository has them, so line numbers and text match on every OS.
    cmd = [git_path(), "-c", "core.longpaths=true", "-c", "core.autocrlf=false", *args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired as exc:
        raise CodeError(f"git {args[0]} took longer than {timeout}s") from exc
    except OSError as exc:
        raise CodeError(f"cannot run git: {exc}") from exc
    if check and proc.returncode != 0:
        raise CodeError(f"git {args[0]} failed: {_last_line(proc.stderr, proc.stdout)}")
    return proc


def _last_line(*streams: str) -> str:
    for stream in streams:
        lines = [ln.strip() for ln in (stream or "").splitlines() if ln.strip()]
        if lines:
            return lines[-1]
    return "no output"


def default_branch(url: str) -> str | None:
    """The remote's default branch name, from its symbolic HEAD."""
    proc = run_git(["ls-remote", "--symref", url, "HEAD"])
    for line in proc.stdout.splitlines():
        if line.startswith("ref:"):
            ref = line.split()[1]
            return ref.removeprefix("refs/heads/")
    return None


def head_commit(work: Path) -> str:
    return run_git(["rev-parse", "HEAD"], cwd=work).stdout.strip()


# -------------------------------------------------------------- config


def load_config(root: Path) -> Config:
    """``config.toml`` at the Library root; missing keys are None/empty.
    A relative checkout path is taken from the Library root."""
    path = root / CONFIG_NAME
    if not path.is_file():
        return Config()
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise CodeError(f"{path}: {exc}") from exc
    code = data.get("code", {})
    if not isinstance(code, dict):
        raise CodeError(f"{path}: [code] must be a table")
    release = code.get("release")
    if release is not None and (not isinstance(release, str) or not release.strip()):
        raise CodeError(f"{path}: code.release must be a non-empty string")
    raw = code.get("checkouts", {})
    if not isinstance(raw, dict):
        raise CodeError(f"{path}: [code.checkouts] must be a table")
    checkouts = {}
    for repo, value in raw.items():
        if not isinstance(value, str) or not value.strip():
            raise CodeError(f"{path}: code.checkouts.{repo} must be a path string")
        given = Path(value).expanduser()
        checkouts[repo.lower()] = given if given.is_absolute() else root / given
    return Config(release.strip() if release else None, checkouts)


# ------------------------------------------------------------ the store


class CodeLibrary:
    def __init__(self, root: Path):
        self.root = Path(root)

    @property
    def code(self) -> Path:
        return self.root / CODE_DIRNAME

    def repo_dir(self, repo: str) -> Path:
        return self.code / repo

    def trees(self, repo: str | None = None) -> list[Tree]:
        """Held Code Trees, newest fetched first; one repository or all."""
        out = []
        if not self.code.is_dir():
            return out
        repos = [self.code / repo] if repo else sorted(p for p in self.code.iterdir())
        for rdir in repos:
            if not rdir.is_dir():
                continue
            for tdir in sorted(p for p in rdir.iterdir() if p.is_dir()):
                tree = self.read_tree(tdir)
                if tree:
                    out.append(tree)
        out.sort(key=lambda t: t.fetched_at, reverse=True)
        return out

    def read_tree(self, tdir: Path) -> Tree | None:
        path = tdir / TREE_META
        if not path.is_file():
            return None
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return Tree(
            repo=str(meta.get("repo", tdir.parent.name)),
            url=str(meta.get("url", "")),
            commit=str(meta.get("commit", tdir.name)),
            path=tdir,
            provenance=Provenance.from_dict(meta.get("provenance", {})),
            fetched_at=str(meta.get("fetched_at", "")),
            superseded_by=meta.get("superseded_by"),
            catalog_known=bool(meta.get("catalog_known", True)),
            default_branch=meta.get("default_branch") or None,
            also=[
                Provenance.from_dict(name)
                for name in meta.get("also") or []
                if isinstance(name, dict)
            ],
            sparse=_recorded_sparse(meta.get("sparse")),
            added=_recorded_sparse(meta.get("added")) or (),
        )

    def write_tree(self, tree: Tree) -> None:
        atomic_write_json(tree.path / TREE_META, tree.to_meta(), sort_keys=True)

    def ensure_sparse(self, tree: Tree, sparse: tuple[str, ...]) -> str | None:
        """Bring a held tree to the catalog's paths in place, keeping its
        commit and the directories ``add_paths`` gave it; the ``note:``
        line to print, or None when the checkout did not change. A tree
        whose recorded paths match costs no git call.
        Paths are compared as sets: git lists cone-mode directories sorted,
        a catalog entry need not be. The caller holds the repository's
        clone lock.

        SparseError when git cannot (the blobs of the new paths are fetched
        from the tree's origin): the old paths are put back and the meta is
        not written, so the next command tries again; when putting them back
        fails too, the message says so."""
        wanted = tuple(sparse)
        if same_paths(tree.sparse, wanted):
            return None
        recorded = tree.sparse if tree.added else None
        if not wanted or has_patterns(wanted):
            tree.added = ()  # the whole repository, or no directories to add to
        both = _outermost(wanted + tree.added) if tree.added else wanted
        before = _checked_out_sparse(tree.path)
        changed = not same_paths(before, both)
        if changed:
            self._check_out(tree, before, both, "the catalog's paths")
        tree.sparse = wanted
        self.write_tree(tree)
        if not changed:
            return None  # an unrecorded tree that already had them
        # an added directory may hold one of the catalog's old paths, and git
        # then lists only the outer one
        old = before if recorded is None else recorded
        return (
            f"note: {tree.label} now holds the catalog's paths "
            f"({_paths_text(wanted)}) instead of ({_paths_text(old)})"
        )

    def _check_out(self, tree: Tree, before, wanted, what: str) -> None:
        """The tree's paths from ``before`` to ``wanted``; SparseError, with
        the old paths put back, when git cannot."""
        try:
            _set_sparse(tree.path, wanted)
        except CodeError as exc:
            try:
                _set_sparse(tree.path, before)
                after = "the tree is as it was"
            except CodeError as undo:
                after = f"putting the old paths back failed too ({undo})"
            raise SparseError(
                f"cannot check out {what} in {tree.label} "
                f"({exc}); {after}; the next command tries again"
            ) from exc

    def add_paths(self, tree: Tree, paths: list[str]) -> str:
        """Check out more directories of the held commit in place, besides
        the catalog's; a file stands for its directory. The ``note:`` line
        to print. CodeError, with nothing changed, for a path the commit does
        not have, or a tree held by file patterns; SparseError as
        ``ensure_sparse``. The caller holds the repository's clone lock and
        has brought the tree to the catalog's paths."""
        if tree.sparse and has_patterns(tree.sparse):
            raise CodeError(patterns_text(tree.repo))
        wanted = []
        for given in paths:
            clean = str(clean_path(given))
            kind = _kind_in_commit(tree, clean)
            if kind is None:
                raise CodeError(f"{given} is not in {tree.label}")
            wanted.append(clean if kind == "tree" else clean.rpartition("/")[0])
        if not tree.sparse:
            return f"note: {tree.label} holds the whole repository; nothing to add"
        have = tree.sparse + tree.added
        # "" is the top directory, whose files are always there
        new = [
            path for path in dict.fromkeys(wanted) if path and not _under(path, have)
        ]
        if not new:
            return f"note: {tree.label} already holds {', '.join(paths)}"
        both = _outermost((*have, *new))
        self._check_out(tree, _checked_out_sparse(tree.path), both, ", ".join(new))
        tree.added = _outermost((*tree.added, *new))
        self.write_tree(tree)
        return f"note: {tree.label} now also holds {', '.join(new)}"

    def held(self, repo: str, commit: str) -> Tree | None:
        for t in self.trees(repo):
            if t.commit == commit or (
                len(commit) >= 7 and t.commit.startswith(commit.lower())
            ):
                return t
        return None

    # -------------------------------------------------------- cloning

    def clone(
        self,
        repo: str,
        url: str,
        provenance: Provenance,
        *,
        ref: str | None = None,
        commit: str | None = None,
        sparse: tuple[str, ...] = (),
        force: bool = False,
        catalog_known: bool = True,
        tag: bool = False,
    ) -> tuple[Tree, bool]:
        """Bring the repository in at ``ref`` (branch or tag), at ``commit``,
        or at the default branch; returns (tree, fetched). With ``tag``,
        ``ref`` is only a tag name (``refs/tags/<ref>``): never a branch of
        that name, never a commit id however it reads. A tree already
        held at the resolved commit is returned with fetched False. A
        default-branch clone leaves its tree the one current default tree."""
        # a tag is found by its name only: never as a commit prefix
        held = self._already_held(repo, provenance, None if tag else ref, commit)
        if held is not None and not force:
            name = held.name_for(provenance)
            if name is None and provenance.kind != "default":
                # a pin or commit held under another name
                self._name(held, provenance)
            elif name is not None and name in held.also:
                pass  # held answers the name already; nothing moved
            elif not held.superseded:
                # a Library written before --ref and default trees were one
                # branch may hold two current trees of it: the newest answers
                # and the older one is superseded
                held = self._take_newest(held)
                self._supersede(held)
                if held.is_default:  # a --ref tree retires no default tree
                    self._retire_defaults(held, provenance)
            return held, False
        if ref and not tag and _SHA.match(ref) and len(ref) < 40:
            raise CodeError(
                f"{ref} looks like a commit; fetching one needs its full "
                f"40-character id (a branch or tag name is fine as it is)"
            )
        rdir = self.repo_dir(repo)
        rdir.mkdir(parents=True, exist_ok=True)
        tmp = rdir / f".tmp-{os.getpid()}-{secrets.token_hex(4)}"
        try:
            if commit:
                _fetch_commit(url, commit, tmp, sparse)
            elif tag and ref:
                _fetch_commit(url, f"refs/tags/{ref}", tmp, sparse)
            else:
                _clone_ref(url, ref, tmp, sparse)
            sha = head_commit(tmp)
            if provenance.kind == "default" and not provenance.name:
                branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=tmp)
                provenance = Provenance("default", branch.stdout.strip())
            target = rdir / sha
            existing = self.read_tree(target) if target.exists() else None
            if existing is not None:  # the same commit again: keep what we hold
                _rmtree(tmp)
                tree, fetched = existing, False
            else:
                if target.exists():  # a directory without its meta: a leftover
                    _rmtree(target)
                tree = Tree(
                    repo,
                    url,
                    sha,
                    target,
                    provenance,
                    _fetch_time(),
                    catalog_known=catalog_known,
                    sparse=tuple(sparse),
                )
                # The meta goes into the temp directory first, so the rename
                # publishes a complete tree: a reader never sees one without it.
                atomic_write_json(tmp / TREE_META, tree.to_meta(), sort_keys=True)
                os.replace(tmp, target)
                fetched = True
        except BaseException:
            try:
                _rmtree(tmp)
            except CodeError:
                pass  # the original error matters more
            raise
        if fetched:
            self._supersede(tree)
        else:
            self._land(tree, provenance)
        if not tree.superseded:  # never point a tree at a superseded one
            self._retire_defaults(tree, provenance)
        return tree, fetched

    def _land(self, tree: Tree, provenance: Provenance) -> None:
        """A fetch resolved to a commit already held in ``tree``. A name
        that moved back makes it current again. A default-branch clone makes
        it the default tree under the branch name it resolved: a default
        tree takes that name, a superseded tree of another branch becomes a
        default tree, a live ref or release tree is marked default_branch. A
        ref or release the tree does not answer yet is named on it."""
        was = tree.superseded
        default = provenance.kind == "default"
        if default and tree.provenance.kind == "default":
            if not was and tree.provenance.name == provenance.name:
                return
            tree.provenance = provenance
        elif default and was and not _one_branch(tree.provenance, provenance):
            tree.provenance = provenance
            tree.default_branch = None
        elif default:
            if not was and tree.default_branch == provenance.name:
                return
            tree.default_branch = provenance.name
        elif not (was and _one_branch(tree.provenance, provenance)):
            self._name(tree, provenance)
            return
        tree.superseded_by = None
        self.write_tree(tree)
        # a marked tree is also the current tree of the branch it marks
        self._supersede(
            tree, Provenance("default", provenance.name) if default else None
        )

    def _name(self, tree: Tree, provenance: Provenance) -> None:
        """A ref or release resolved to a commit held under another name: the
        tree answers that name too (an ``also`` entry), or takes it as its
        own provenance when it is superseded, and the older trees of the name
        step aside. The tree's own commit id is not a name to record."""
        if provenance.kind not in ("ref", "release") or tree.name_for(provenance):
            return
        given = provenance.name.lower()
        if (
            provenance.kind == "ref"
            and _SHA.match(given)
            and tree.commit.startswith(given)
        ):
            return
        if tree.superseded:
            tree.provenance = provenance
            tree.superseded_by = None
        else:
            tree.also.append(provenance)
        self.write_tree(tree)
        self._supersede(tree, name=provenance)

    def newest_of_branch(self, tree: Tree) -> Tree:
        """The newest current tree of the tree's branch (the tree itself
        when no other current tree shares its branch)."""
        for t in self.trees(tree.repo):  # newest fetched first
            if t.superseded:
                continue
            if t.commit == tree.commit or _one_branch(t.provenance, tree.provenance):
                return t
        return tree

    def _take_newest(self, held: Tree) -> Tree:
        """The newest current tree of the held tree's branch; when that is
        another tree, it takes over the default-branch role of the held one,
        so a plain clone still finds it without the network."""
        newest = self.newest_of_branch(held)
        if newest.commit == held.commit:
            return held
        if held.is_default and not newest.is_default:
            newest.default_branch = held.default_branch or held.provenance.name
            self.write_tree(newest)
        if held.default_branch:
            held.default_branch = None
            self.write_tree(held)
        return newest

    def _already_held(self, repo, provenance, ref, commit) -> Tree | None:
        """The tree that answers without the network: the same commit, or
        the same moving name (branch, tag, default) not yet superseded."""
        if commit:
            return self.held(repo, commit)
        if ref and _SHA.match(ref):
            return self.held(repo, ref)
        for t in self.trees(repo):
            if t.superseded:
                continue
            if provenance.kind == "default" and not provenance.name:
                if t.is_default:
                    return t
                continue
            if provenance.kind == "default" and t.default_branch == provenance.name:
                return t
            if t.name_for(provenance):
                return t
        return None

    def _supersede(
        self,
        new: Tree,
        branch: Provenance | None = None,
        name: Provenance | None = None,
    ) -> None:
        """Older trees of the same branch or release point at the new one,
        and so do those of ``branch`` (the branch a landed tree was just
        marked with); ``name`` is the one just named on a held tree, in place
        of its provenance. A tree the default branch resolved to stays, as a
        default tree, unless that branch is the one that moved: then the new
        tree takes over the default-branch role. A release is never that
        branch, whatever it is called. A tree that answers another name
        (``also``) takes that name instead of being superseded, and an
        ``also`` entry of a moved name leaves the older tree."""
        fetched = name or new.provenance
        moved = fetched.name if fetched.kind != "release" else None
        names = [fetched] + ([branch] if branch is not None else [])
        for old in self.trees(new.repo):
            if old.commit == new.commit or old.superseded_by:
                continue
            kept = [a for a in old.also if not any(_one_branch(a, n) for n in names)]
            dropped = kept != old.also
            old.also = kept
            if not any(_one_branch(old.provenance, n) for n in names):
                if dropped:
                    self.write_tree(old)
                continue
            if old.default_branch and old.default_branch != moved:
                old.provenance = Provenance("default", old.default_branch)
                old.default_branch = None
            else:
                if old.is_default and not new.is_default:
                    new.default_branch = old.default_branch or old.provenance.name
                    self.write_tree(new)
                old.default_branch = None  # a superseded tree is never marked
                if old.also:
                    old.provenance = old.also.pop(0)
                else:
                    old.superseded_by = new.commit
            self.write_tree(old)

    def _retire_defaults(self, tree: Tree, provenance: Provenance) -> None:
        """After a default-branch clone, older default trees point at the
        tree it resolved to, whatever branch they were fetched under (a
        changed catalog ref, a renamed remote default), and no other tree
        stays marked default_branch. Trees held under --ref or --release
        stay, and so does a default tree that answers another name (it takes
        that name)."""
        if provenance.kind != "default":
            return
        for old in self.trees(tree.repo):
            if old.commit == tree.commit or old.superseded_by:
                continue
            if old.provenance.kind == "default":
                if old.also:
                    old.provenance = old.also.pop(0)
                else:
                    old.superseded_by = tree.commit
                self.write_tree(old)
            elif old.default_branch:
                old.default_branch = None
                self.write_tree(old)


def _one_branch(a: Provenance, b: Provenance) -> bool:
    """The same moving name: equal kind and name, or a branch held under
    --ref and as a default tree (the catalog's ref, the remote's default)."""
    if not a.name or a.name != b.name:
        return False
    kinds = {a.kind, b.kind}
    return len(kinds) == 1 or kinds == {"default", "ref"}


def _rmtree(path: Path) -> None:
    """Remove a work tree, clearing the read-only bit git sets on objects
    and pack files (Windows refuses to unlink them otherwise)."""

    def retry(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=retry)
        else:
            shutil.rmtree(path, onerror=retry)  # onexc arrived in 3.12
    except OSError as exc:
        raise CodeError(f"cannot remove {path}: {exc}") from exc
    if path.exists():
        raise CodeError(f"cannot remove {path}: still there")


def _clone_args(sparse: tuple[str, ...]) -> list[str]:
    args = ["--depth", "1", "--quiet"]
    if sparse:
        # no checkout yet: the paths, and the sparse index, are set first
        args += ["--filter=blob:none", "--sparse", "--no-checkout"]
    return args


def has_patterns(sparse: tuple[str, ...]) -> bool:
    return any(ch in entry for entry in sparse for ch in "*?[")


def _apply_sparse(work: Path, sparse: tuple[str, ...]) -> None:
    """Directories in cone mode; entries with a glob (``/**/*.bb``) switch
    to pattern mode so recipe files of every layer come without the
    layers' sources. Directories get a sparse index too: git then never
    looks at a path outside them, such as a kernel's
    ``include/soc/arc/aux.h``, a name Windows reserves and git refuses to
    check out there. The setting, not the flag: a git before 2.32 ignores
    it."""
    if not sparse:
        return
    args = ["sparse-checkout", "set"]
    if has_patterns(sparse):
        args.append("--no-cone")
    else:
        run_git(["config", "index.sparse", "true"], cwd=work)
    run_git([*args, *sparse], cwd=work)


def _set_sparse(work: Path, sparse: tuple[str, ...]) -> None:
    """A held work tree to exactly these paths; () is the whole repository."""
    if sparse:
        try:
            _apply_sparse(work, sparse)
        except CodeError as exc:
            # git's own words: run_git sets LC_ALL=C, so they are English
            if "invalid path" not in str(exc) or has_patterns(sparse):
                raise
            _rebuild_sparse(work, sparse)
    elif _checked_out_sparse(work):
        run_git(["sparse-checkout", "disable"], cwd=work)


def _rebuild_sparse(work: Path, sparse: tuple[str, ...]) -> None:
    """The directories set with a new index. To add one below a directory
    the sparse index holds as a single entry, git reads every path of the
    commit into the index first, and on Windows one reserved name stops it.
    The paths no longer wanted go first, while the old index still says
    which files are git's. When the new files cannot be fetched the old
    index is put back: without one, git would set paths and check out
    nothing."""
    kept = [path for path in _checked_out_sparse(work) if path in sparse]
    run_git(["sparse-checkout", "set", *kept], cwd=work)
    index = work / ".git" / "index"
    old = index.read_bytes()
    index.unlink()
    try:
        _apply_sparse(work, sparse)
        run_git(["checkout", "--quiet", "--force"], cwd=work)
    except CodeError:
        index.write_bytes(old)
        raise


def _checked_out_sparse(work: Path) -> tuple[str, ...]:
    """The paths git has checked out in the work tree; () when it holds the
    whole repository."""
    proc = run_git(["config", "--bool", "core.sparseCheckout"], cwd=work, check=False)
    if proc.stdout.strip() != "true":
        return ()
    listed = run_git(["sparse-checkout", "list"], cwd=work).stdout
    return tuple(line.strip() for line in listed.splitlines() if line.strip())


def same_paths(held: tuple[str, ...] | None, wanted: tuple[str, ...]) -> bool:
    """Whether a tree's paths (None: not recorded) are the catalog's, in
    any order."""
    return held is not None and sorted(held) == sorted(wanted)


def _under(path: str, directories) -> bool:
    return any(path == d or path.startswith(f"{d}/") for d in directories)


def _outermost(directories: tuple[str, ...]) -> tuple[str, ...]:
    """Without repeats and without a directory another one contains, as
    git lists them."""
    once = tuple(dict.fromkeys(directories))
    return tuple(
        path for path in once if not _under(path, [d for d in once if d != path])
    )


def patterns_text(repo: str) -> str:
    return (
        f"{repo} is held by file patterns, not by directories; --path cannot add to it"
    )


def clean_path(given: str) -> PurePosixPath:
    """A path inside a repository, normalised; CodeError for one that is
    absolute, climbs out, names nothing or holds a glob."""
    clean = PurePosixPath(given.strip().replace("\\", "/"))
    if (
        not clean.parts
        or clean.is_absolute()
        or ".." in clean.parts
        or any(ch in given for ch in ":*?[")
    ):
        raise CodeError(
            f"{given or 'an empty path'} is not a directory or file of the "
            f"repository; --path takes one path inside it, without a glob"
        )
    return clean


def _kind_in_commit(tree: Tree, path: str) -> str | None:
    """``tree`` or ``blob`` for a path of the tree's commit, checked out or
    not; None when the commit does not have it."""
    listed = run_git(["ls-tree", "-z", "HEAD", "--", path], cwd=tree.path, check=False)
    for entry in listed.stdout.split("\0"):
        head, _tab, name = entry.partition("\t")
        if name == path and head.count(" ") == 2:
            kind = head.split(" ")[1]
            return kind if kind in ("tree", "blob") else None
    return None


def left_out(tree: Tree, rel: str) -> str | None:
    """The directory of a file that the commit has and the checkout leaves
    out, "" for one at the top; None for any other path, a file missing from
    a directory that is checked out included."""
    if not tree.sparse:
        return None
    try:
        clean = str(clean_path(rel))
        if _kind_in_commit(tree, clean) != "blob":
            return None
    except CodeError:
        return None
    directory = clean.rpartition("/")[0]
    if has_patterns(tree.sparse):
        return directory  # patterns pick files, at the top as anywhere
    if not directory or _under(directory, tree.sparse + tree.added):
        return None  # a checkout of directories holds the files at the top
    return directory


def _recorded_sparse(value) -> tuple[str, ...] | None:
    if not isinstance(value, list):
        return None
    return tuple(str(entry) for entry in value)


def _paths_text(sparse: tuple[str, ...]) -> str:
    return ", ".join(sparse) if sparse else "the whole repository"


def _clone_ref(url: str, ref: str | None, tmp: Path, sparse: tuple[str, ...]) -> None:
    args = ["clone", *_clone_args(sparse)]
    if ref:
        args += ["--branch", ref]
    proc = run_git([*args, url, str(tmp)], check=False)
    if proc.returncode != 0:
        if ref and _SHA.match(ref):
            if tmp.exists():
                _rmtree(tmp)
            _fetch_commit(url, ref, tmp, sparse)
            return
        raise CodeError(f"git clone failed: {_last_line(proc.stderr, proc.stdout)}")
    if sparse:
        _apply_sparse(tmp, sparse)
        run_git(["checkout", "--quiet"], cwd=tmp)


def _fetch_commit(url: str, commit: str, tmp: Path, sparse: tuple[str, ...]) -> None:
    """A shallow fetch of one commit by its id, or of a full ref name
    (``refs/tags/v4.4``). For an id the remote must serve a commit that no
    ref names; GitHub and Codeberg do."""
    tmp.mkdir(parents=True, exist_ok=True)
    run_git(["init", "--quiet", str(tmp)])
    run_git(["remote", "add", "origin", url], cwd=tmp)
    fetch = ["fetch", "--depth", "1", "--quiet"]
    if sparse:
        fetch.append("--filter=blob:none")
        _apply_sparse(tmp, sparse)
    proc = run_git([*fetch, "origin", commit], cwd=tmp, check=False)
    if proc.returncode != 0:
        what = commit if commit.startswith("refs/") else commit[:12]
        raise CodeError(
            f"git fetch of {what} failed: {_last_line(proc.stderr, proc.stdout)}"
        )
    run_git(["checkout", "--quiet", "FETCH_HEAD"], cwd=tmp)


# ------------------------------------------------------------ releases


def find_pin(
    openbmc_tree: Path, repo: str, url: str | None = None, moved_from=()
) -> str:
    """The SRCREV a Release's recipes give for the repository."""
    return find_pin_recipe(openbmc_tree, repo, url, moved_from)[0]


def find_pin_recipe(
    openbmc_tree: Path,
    repo: str,
    url: str | None = None,
    moved_from: tuple[str, ...] = (),
    *,
    prefer: str = "",
    left_out: list[tuple[str, str]] | None = None,
) -> tuple[str, str]:
    """(SRCREV, recipe path relative to the tree) for the repository.

    The recipe is a ``.bb`` of any layer (top-level ``meta-*``,
    ``upstream-layers/``, ``poky/``), read with the ``.inc`` files it
    ``require``s or ``include``s in place, or an ``.inc`` no recipe pulls
    in, whose SRC_URI names the repository. With the catalog ``url`` of a
    hosted repository (``https://github.com/openbmc/bmcweb.git``) an entry
    names it when its host and path are the same
    (``git://github.com/openbmc/bmcweb;...``); without one, or for a
    ``file://`` URL, when its last path segment is ``repo``; an entry
    fetching one of ``moved_from`` (the repository's earlier URLs) names it
    too, and an entry that is one variable (``${KSRC}``) stands for the
    entries of its value. An entry's
    commit is ``SRCREV_<name>`` for an entry with ``name=``, else (or when
    that is not set) ``SRCREV``, with bitbake's ``=``/``:=``/``?=``/``??=``
    order, and the file holding the assignment that counts is the recipe
    reported. Several recipes may name it (a layer
    overriding another); they must agree on the commit, otherwise the
    recipe called ``prefer`` (``linux-aspeed`` for
    ``linux-aspeed_git.bb``) decides and the others go into ``left_out`` as
    (path, commit), and without one the CodeError lists them all.
    """
    hosted = _uri_location(url) if url and not url.startswith("file:") else None
    moved = {_uri_location(old) for old in moved_from}
    candidates = []
    pins: dict[str, list[str]] = {}
    preferred: dict[str, str] = {}  # what the recipe called prefer pins
    parts: dict[Path, list[tuple[Path, str]]] = {}
    pulled_in: set[Path] = set()
    for path in sorted(openbmc_tree.rglob("*.bb")):
        if ".git" in path.parts or not path.is_file():
            continue
        found = _recipe_parts(openbmc_tree, path, pulled_in)
        if found:
            parts[path] = found
    for path in sorted(openbmc_tree.rglob("*.inc")):
        if ".git" in path.parts or not path.is_file() or path in pulled_in:
            continue
        text = _read_recipe(path)
        if text is not None:
            parts[path] = [(path, text)]
    for path in sorted(parts):
        names = _source_names(parts[path], repo, hosted, moved)
        if names is None:
            continue
        found = _last_srcrev(parts[path], names)
        if found is None:
            rel = path.relative_to(openbmc_tree).as_posix()
            candidates.append(f"{rel} has no SRCREV")
            continue
        rev, holder = found
        rel = holder.relative_to(openbmc_tree).as_posix()
        if rev and "${" not in rev:
            if rel not in pins.setdefault(rev, []):
                pins[rev].append(rel)
            if prefer and _recipe_name(path) == prefer:
                preferred.setdefault(rev, rel)
            continue
        candidates.append(f"{rel} pins {rev or 'nothing'}")
    if len(pins) > 1 and len(preferred) == 1:
        chosen = next(iter(preferred.items()))
        if left_out is not None:
            left_out += [
                (rel, rev) for rev in pins if rev != chosen[0] for rel in pins[rev]
            ]
        return chosen
    if len(pins) > 1:
        listed = "; ".join(
            f"{', '.join(paths)} pins {rev[:12]}" for rev, paths in pins.items()
        )
        raise CodeError(
            f"the recipes of this release pin {repo} at different commits: {listed}"
        )
    if pins:
        rev, paths = next(iter(pins.items()))
        return rev, paths[0]
    if candidates:
        raise CodeError(
            f"no fixed SRCREV for {repo} in this release: {'; '.join(candidates)}"
        )
    raise NoRecipe(f"no recipe in this release names {repo}")


_REQUIRE = re.compile(r"^[ \t]*(?:require|include)[ \t]+(\S+)[ \t]*$", re.MULTILINE)
_ONE_VARIABLE = re.compile(r"\$\{([A-Za-z0-9_.+-]+)\}")
_REQUIRE_DEPTH = 4  # an .inc may pull in another; a loop stops here


def _read_recipe(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _recipe_name(recipe: Path) -> str:
    """``linux-aspeed`` for ``linux-aspeed_git.bb``."""
    return recipe.name.split("_", 1)[0].removesuffix(".bb")


def _recipe_parts(
    tree: Path, recipe: Path, pulled_in: set[Path], depth: int = 0, name: str = ""
) -> list[tuple[Path, str]]:
    """The recipe as (file, text) pieces in bitbake's reading order: each
    ``require``/``include`` of an ``.inc`` is replaced by that file's
    pieces (``${BPN}``/``${PN}`` taken from the ``.bb``'s name; the path
    from the including file's directory, else from a directory above it, as
    a layer-relative path). Every ``.inc`` read goes into ``pulled_in``."""
    text = _read_recipe(recipe)
    if text is None:
        return []
    if depth >= _REQUIRE_DEPTH:
        return [(recipe, text)]
    name = name or _recipe_name(recipe)
    out: list[tuple[Path, str]] = []
    pos = 0
    for m in _REQUIRE.finditer(text):
        rel = m.group(1).replace("${BPN}", name).replace("${PN}", name)
        if not rel.endswith(".inc") or "${" in rel:
            continue
        target = None
        for base in (recipe.parent, *recipe.parent.parents):
            # normalised, so pulled_in and the reported path match rglob's
            candidate = Path(os.path.normpath(base / rel))
            if candidate.is_file():
                target = candidate
                break
            if base == tree:
                break
        if target is None:
            continue
        out.append((recipe, text[pos : m.start()]))
        pulled_in.add(target)
        out += _recipe_parts(tree, target, pulled_in, depth + 1, name)
        pos = m.end()
    out.append((recipe, text[pos:]))
    return out


def _uri_location(uri: str) -> str:
    """host/path of a fetch URI, lowercase, without scheme, user, the
    ``;`` parameters, a trailing ``/`` or ``.git``."""
    loc = uri.split(";", 1)[0].strip()
    loc = loc.split("://", 1)[-1]
    loc = loc.split("@", 1)[-1] if "@" in loc.split("/", 1)[0] else loc
    loc = loc.rstrip("/").lower()
    return loc.removesuffix(".git")


def _uri_entries(
    value: str, parts: list[tuple[Path, str]], seen: frozenset[str] = frozenset()
) -> list[str]:
    """The entries of a SRC_URI value; one that is a variable and nothing
    else is replaced by the entries of the variable's value in the recipe
    (none when it is not set, or refers to itself)."""
    entries = []
    for entry in value.replace("\\", " ").split():
        variable = _ONE_VARIABLE.fullmatch(entry)
        if variable is None:
            entries.append(entry)
            continue
        name = variable.group(1)
        found = None if name in seen else _variable_value(parts, name)
        if found is not None:
            entries += _uri_entries(found[0], parts, seen | {name})
    return entries


def _source_names(
    parts: list[tuple[Path, str]],
    repo: str,
    hosted: str | None,
    moved: set[str] = frozenset(),
) -> list[str] | None:
    """The ``name=`` of every SRC_URI entry of the recipe that names the
    repository ("" for an unnamed entry); None when no entry does."""
    names = []
    for _path, text in parts:
        for value in _SRC_URI.findall(text):
            for entry in _uri_entries(value, parts):
                if "://" not in entry:
                    continue
                loc = _uri_location(entry)
                if loc in moved:
                    pass
                elif hosted is not None:
                    if loc != hosted:
                        continue
                elif loc.rsplit("/", 1)[-1] != repo.lower():
                    continue
                m = re.search(r";name=([^;]+)", entry)
                names.append(m.group(1) if m else "")
    return names or None


def _last_srcrev(
    parts: list[tuple[Path, str]], names: list[str]
) -> tuple[str, Path] | None:
    """(commit, file holding it) for the first of the entries' names that
    has one: ``SRCREV_<name>`` for a named entry, falling back to
    ``SRCREV`` as bitbake does, and ``SRCREV`` for an unnamed entry or
    ``name=default``."""
    for name in dict.fromkeys(names):
        found = None
        if name not in ("", "default"):
            found = _variable_value(parts, f"SRCREV_{name}")
        if found is None:
            found = _variable_value(parts, "SRCREV")
        if found is not None:
            return found
    return None


def _variable_value(
    parts: list[tuple[Path, str]], variable: str
) -> tuple[str, Path] | None:
    """(value, file holding it) of a plain variable in reading order, the
    way bitbake applies the operators: ``=`` and ``:=`` set it, ``?=`` only
    while nothing has, ``??=`` only when nothing else ever does."""
    assign = re.compile(
        rf'^[ \t]*{re.escape(variable)}[ \t]*(\?\?=|\?=|:=|=)[ \t]*"([^"]*)"',
        re.MULTILINE,
    )
    value = None
    weakest = None
    for path, text in parts:
        for m in assign.finditer(text):
            op, found = m.group(1), (m.group(2).strip(), path)
            if op in ("=", ":="):
                value = found
            elif op == "?=":
                if value is None:
                    value = found
            else:
                weakest = found
    return value if value is not None else weakest


@dataclass(frozen=True)
class Kernel:
    """What a kernel recipe of a release builds."""

    recipe: str
    url: str
    branch: str
    commit: str
    version: str


def _expanded(text: str, parts: list[tuple[Path, str]]) -> str:
    """``${NAME}`` replaced by the recipe's value, one level deep; a name
    the recipe does not set stays as it is."""

    def value(m: re.Match) -> str:
        found = _variable_value(parts, m.group(1))
        return found[0] if found else m.group(0)

    return _ONE_VARIABLE.sub(value, text)


def kernels(openbmc_tree: Path) -> list[Kernel]:
    """The kernel of every recipe that fetches one through ``KSRC``, the
    way OpenBMC's platform layers do, by recipe path. A value the recipe
    does not set is ``-``."""
    out = []
    for path in sorted(openbmc_tree.rglob("*.bb")):
        if ".git" in path.parts or not path.is_file():
            continue
        parts = _recipe_parts(openbmc_tree, path, set())
        if not any(
            "${KSRC}" in value.split()
            for _path, text in parts
            for value in _SRC_URI.findall(text)
        ):
            continue
        version = _variable_value(parts, "LINUX_VERSION")
        for entry in _uri_entries("${KSRC}", parts):
            if "://" not in entry:
                continue
            address, *options = _expanded(entry, parts).split(";")
            given = dict(o.split("=", 1) for o in options if "=" in o)
            scheme, _sep, rest = address.partition("://")
            commit = _last_srcrev(parts, [given.get("name", "")])
            out.append(
                Kernel(
                    path.relative_to(openbmc_tree).as_posix(),
                    f"{given.get('protocol', scheme)}://{rest}",
                    given.get("branch", "-"),
                    commit[0] if commit and commit[0] else "-",
                    version[0] if version and version[0] else "-",
                )
            )
    return out


def fetches(url: str, repo_url: str, moved_from=()) -> bool:
    """Whether a recipe's URL is the repository's, or one of its earlier
    ones; for a ``file://`` repository the last path segment decides."""
    loc = _uri_location(url)
    if repo_url.startswith("file:"):
        return loc.rsplit("/", 1)[-1] == _uri_location(repo_url).rsplit("/", 1)[-1]
    return loc in {_uri_location(known) for known in (repo_url, *moved_from)}


def find_recipe_version(openbmc_tree: Path, repo: str) -> tuple[str, str]:
    """(version, recipe path relative to the tree) of the recipe named like
    the repository: ``<repo>_<version>.bb`` in any layer, its version from
    the file name unless the recipe, or an ``.inc`` it requires, sets
    ``PV``. For a component built from a tarball, with no SRCREV to pin.
    Recipes of that name in several layers must agree on the version,
    otherwise the CodeError lists them all."""
    versions: dict[str, list[str]] = {}
    candidates = []
    prefix = f"{repo}_".lower()
    for path in sorted(openbmc_tree.rglob("*.bb")):
        name = path.name.lower()
        if ".git" in path.parts or not name.startswith(prefix) or not path.is_file():
            continue
        rel = path.relative_to(openbmc_tree).as_posix()
        version = path.name[len(prefix) : -len(".bb")]
        found = _variable_value(_recipe_parts(openbmc_tree, path, set()), "PV")
        if found is not None:
            version = found[0]
        if not version or "${" in version or version == "git":
            candidates.append(f"{rel} gives no version ({version or 'empty'})")
            continue
        versions.setdefault(version, []).append(rel)
    if len(versions) > 1:
        listed = "; ".join(
            f"{', '.join(paths)} is version {version}"
            for version, paths in versions.items()
        )
        raise CodeError(
            f"the recipes of this release build {repo} at different versions: {listed}"
        )
    if versions:
        version, paths = next(iter(versions.items()))
        return version, paths[0]
    if candidates:
        raise CodeError(
            f"no version for {repo} in this release: {'; '.join(candidates)}"
        )
    raise NoRecipe(f"no recipe in this release names {repo}")


def release_tag(template: str, version: str) -> str:
    """The tag a recipe version names, from the catalog's ``release_tag``."""
    return template.replace("{version}", version, 1)


def remote_has_tag(url: str, tag: str) -> bool:
    """Whether the remote has the tag (``git ls-remote``); CodeError when
    the remote cannot be asked."""
    proc = run_git(["ls-remote", "--tags", url, f"refs/tags/{tag}"])
    return any(
        line.split("\t", 1)[-1].strip() == f"refs/tags/{tag}"
        for line in proc.stdout.splitlines()
    )


# -------------------------------------------------------------- reading


def checkout_tree(repo: str, url: str, path: Path) -> Tree:
    """A user checkout as a Tree: HEAD is read, provenance is the path."""
    if not path.is_dir():
        raise CodeError(f"user checkout for {repo} is not a directory: {path}")
    proc = run_git(["rev-parse", "HEAD"], cwd=path, check=False)
    if proc.returncode != 0:
        raise CodeError(f"user checkout for {repo} is not a git checkout: {path}")
    return Tree(repo, url, proc.stdout.strip(), path, Provenance("checkout", str(path)))


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    text: str
    context: bool = False  # a context line, not a match


def grep(
    tree: Tree,
    pattern: str,
    *,
    regex: bool = False,
    glob: str | None = None,
    context: int = 0,
    ignore_case: bool = False,
) -> list[Hit]:
    """``git grep -n`` over the tree; hits and, with ``context``, the lines
    around them (a ``--`` separator becomes a Hit with line 0).
    Case-sensitive unless ``ignore_case``.

    Two passes: the matches alone, then with context; ``-z`` puts NUL after
    the path and the line number, which is unambiguous, but loses the
    match/context mark, so the first pass supplies it.
    """
    base = ["grep", "-n", "-I", "-z", "-E" if regex else "-F"]
    if ignore_case:
        base.append("-i")
    base += ["-e", pattern]
    if glob:
        base += ["--", glob]
    matches = {(h.path, h.line) for h in _grep_pass(tree, base)}
    if not matches:
        return []
    if not context:
        return _grep_pass(tree, base)
    with_context = base[:1] + ["-C", str(context)] + base[1:]
    return [
        Hit(h.path, h.line, h.text, h.line != 0 and (h.path, h.line) not in matches)
        for h in _grep_pass(tree, with_context)
    ]


def _grep_pass(tree: Tree, args: list[str]) -> list[Hit]:
    proc = run_git(args, cwd=tree.path, check=False)
    if proc.returncode == 1:
        return []
    if proc.returncode != 0:
        raise CodeError(f"git grep failed: {_last_line(proc.stderr, proc.stdout)}")
    hits = []
    for raw in proc.stdout.split(chr(10)):
        if raw == "--":
            hits.append(Hit("", 0, "", False))
            continue
        parts = raw.split(chr(0), 2)
        if len(parts) != 3 or not parts[1].isdigit():
            continue
        hits.append(Hit(parts[0], int(parts[1]), parts[2].rstrip(chr(13))))
    return hits


def read_lines(tree: Tree, rel: str) -> tuple[str, list[str]]:
    """(normalised path, lines) of a file inside the tree."""
    clean = PurePosixPath(rel.replace("\\", "/"))
    if (
        clean.is_absolute()
        or ".." in clean.parts
        or any(":" in part for part in clean.parts)  # a Windows drive
    ):
        raise CodeError(f"{rel} is not a path inside the tree")
    path = tree.path.joinpath(*clean.parts)
    try:
        inside = path.resolve().is_relative_to(tree.path.resolve())
    except OSError:
        inside = False
    if not inside:
        raise CodeError(f"{rel} is not a path inside the tree")
    if not path.is_file():
        raise CodeError(f"{clean} is not a file in {tree.label}")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise CodeError(f"cannot read {clean}: {exc}") from exc
    return str(clean), text.split("\n")


def cite(tree: Tree, path: str, first: int, last: int, origin: str) -> str:
    return " | ".join(
        [
            f"cite: {CODE_DIRNAME}",
            tree.label,
            tree.provenance.label(tree.fetched_at),
            f"{path} lines {first}-{last}",
            "-",
            origin,
            str(tree.path),
        ]
    )


# ------------------------------------------------------------------- gh


def gh_search(
    pattern: str, owner: str = "openbmc", limit: int = 20
) -> list[tuple[str, str]]:
    """(repository, path) pairs from ``gh search code``; CodeError when gh
    is missing or not logged in."""
    gh = shutil.which("gh")
    if not gh:
        raise CodeError("gh is not on PATH; install GitHub CLI and run: gh auth login")
    try:
        proc = subprocess.run(
            [
                gh,
                "search",
                "code",
                pattern,
                "--owner",
                owner,
                "--limit",
                str(limit),
                "--json",
                "repository,path",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodeError(f"cannot run gh: {exc}") from exc
    if proc.returncode != 0:
        raise CodeError(f"gh search failed: {_last_line(proc.stderr, proc.stdout)}")
    try:
        items = json.loads(proc.stdout or "[]")
    except ValueError as exc:
        raise CodeError(f"gh returned something other than JSON: {exc}") from exc
    out = []
    for item in items:
        repo = item.get("repository", {})
        name = repo.get("nameWithOwner") or repo.get("name") or "?"
        out.append((str(name), str(item.get("path", ""))))
    return out


def guess_url(repo_id: str) -> str:
    """The URL an unlisted repository is looked for at."""
    return f"{GUESS_BASE}{repo_id}.git"


__all__ = [
    "CODE_DIRNAME",
    "CONFIG_NAME",
    "GUESS_BASE",
    "MAX_WHOLE_FILE",
    "OPENBMC_REPO",
    "TREE_META",
    "CodeError",
    "CodeLibrary",
    "Config",
    "GitMissing",
    "Hit",
    "NoRecipe",
    "Provenance",
    "SparseError",
    "Tree",
    "checkout_tree",
    "cite",
    "default_branch",
    "find_pin",
    "find_pin_recipe",
    "find_recipe_version",
    "gh_search",
    "grep",
    "guess_url",
    "load_config",
    "read_lines",
    "release_tag",
    "remote_has_tag",
    "run_git",
    "same_paths",
]
