"""
CLI git revision - what the commit-time cycle check (cli_cycles) asks of git: the base commit of pre-commit, the
differences between a revision and the index or the working tree with their object names and rename pairs, the
differences between the index and the working tree, the paths of the index, the untracked files, and an extraction of
a revision or of the index into a directory (both with checkout-index, so that a revision's export attributes never
apply) (design-cycle-followups.md, 1.3)

Every call here is bound (_ask: git_seconds and list_cap), and one that gives no answer raises: the step did not run, and
cli_cycles._findings says so. Where the number of answers is known, a short one raises too (a commit, _whole_line; a list
that ends within a record, _whole). A revision is the full id of its commit here (cli_git.commit_named gave it, or
head_commit), and git gets nothing else for one (cli_git.full_id).
"""

import os
import subprocess
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from headrace.cli_git import CUT_SHORT, _names, _whole, _whole_line, full_id, git_seconds, list_cap, run_git
from headrace.git_runs import SideBySide
from headrace.safe_io import NotRegularFile, name_key, read_small_file
from headrace.unsearchable import ABSENT, presence

# git's switch for a command that takes no lock it can do without. The calls are made side by side. `git diff` writes the
# index with it all the same, to refresh it, where a file's time has changed and its content has not (measured, git 2.54.0);
# a lock that another program holds is no failure of any of these calls
QUIET = ["--no-optional-locks"]
# A record of a raw diff whose object is not known (the working tree side) or absent (an added or deleted side)
NO_OBJECT = "0" * 40


class Change(NamedTuple):
    """One record of `git diff --raw`: the status letter (A, M, T, D, R; a copy is read as an addition), the path on
    the old side (None for an addition), the path on the new side (None for a deletion), and the old side's object
    name and mode (None for an addition)"""
    status: str
    old_path: Optional[str]
    path: Optional[str]
    old_object: Optional[str]
    old_mode: Optional[str]


class Diff(NamedTuple):
    """The changes between two sides, by kind"""
    changes: List[Change]

    @property
    def renames(self) -> Dict[str, str]:
        """{old path: new path} of the pairs git reports as renamed"""
        return {change.old_path: change.path for change in self.changes if change.status == "R"}

    @property
    def new_paths(self) -> FrozenSet[str]:
        """The paths of the new side that differ from the old side: added, modified, of a changed type, renamed"""
        return frozenset(change.path for change in self.changes if change.path is not None)

    @property
    def paths(self) -> FrozenSet[str]:
        """Every path a record names, on either side"""
        return frozenset(path for change in self.changes for path in (change.old_path, change.path) if path)


def _ask(root: Path, args: List[str], index_file: Optional[Path] = None) -> bytes:
    """git's answer to one question of the step, bound by the limit of time and the cap of a list"""
    return run_git(QUIET + args, root, index_file=index_file, seconds=git_seconds(), cap=list_cap())


# HEAD names a commit (or named one) that git does not give
NO_HEAD_COMMIT = "git cannot give the commit HEAD names"
# HEAD names a branch without a commit, and its reflog holds an entry (HeadUntold): what is said of it is true of a branch
# that was lost and of a new one alike; and the way on, since to run it again changes nothing
HEAD_UNTOLD = ("the branch {branch} that HEAD names has no commit, while a record of earlier commits stands under its name "
               "(its reflog), so it cannot be told whether the branch is new or was lost")
HEAD_FOLDED = (" (git lists the branch {other}, whose name differs from it in letter case alone: on a volume that folds "
               "letter case the record may be that branch's)")
HEAD_WAY_ON = ("if the branch was lost, restore it; if it is new, commit once with dependency_cycles.commits: false, or give "
               "it another name, one that no other branch has in any letter case")
BRANCHES = "refs/heads/"


class HeadUntold(ValueError):
    """Whether the branch HEAD names is new or was lost cannot be told: a state that lasts"""


def head_commit(root: Path) -> Optional[str]:
    """The commit HEAD names; None in a repository without one (before its first commit). git ends that question with 1 and
    no word both there and where the commit, or the branch that names it, is lost: _no_commit_yet tells them apart, and
    everything else raises (ValueError, HeadUntold among them; CalledProcessError or OSError where git gave no answer)"""
    try:
        commit = _whole_line(_ask(root, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"]))
    except subprocess.CalledProcessError as e:
        if e.returncode != 1:
            raise
        if _no_commit_yet(root):
            return None
        raise ValueError(NO_HEAD_COMMIT) from e
    if commit is None:
        raise ValueError(NO_HEAD_COMMIT)
    return commit


def _no_commit_yet(root: Path) -> bool:
    """Whether HEAD names a branch that never had a commit: HEAD itself names no object, it names a branch, and that branch
    has no reflog, or one that holds no entry. By the exit statuses alone, since a repository before its first commit may
    have words of git on standard error too. Raises HeadUntold where the reflog holds an entry. A branch whose file is
    lost in a repository that keeps no reflogs, or has emptied that one, is not told from a new one"""
    if _status(root, ["rev-parse", "--verify", "--quiet", "HEAD"])[0] != 1:
        return False  # it names an object: a commit that is lost
    status, out = _status(root, ["symbolic-ref", "--quiet", "HEAD"])
    branch = _whole_line(out)
    if status != 0 or branch is None:
        return False  # the branch's file holds no name of a commit, or cannot be read
    kept = _status(root, ["reflog", "exists", branch])[0]
    if kept == 0 and _holds_an_entry(root, branch):
        name = branch[len(BRANCHES):] if branch.startswith(BRANCHES) else branch
        other = _folded_alike(root, name)
        raise HeadUntold(HEAD_UNTOLD.format(branch=name) + (HEAD_FOLDED.format(other=other) if other is not None else ""))
    return kept in (0, 1)


def _holds_an_entry(root: Path, branch: str) -> bool:
    """Whether the reflog git keeps for a branch without a commit holds an entry. No question of git that takes the name
    says so (measured, git 2.54.0: each needs the branch to have a commit; `reflog expire --dry-run --all` tells it, and
    takes the lock of every branch), so git is asked for the place of the reflog's file, which is empty where `git
    checkout -l --orphan` made it. A store that keeps its reflogs in no such file (reftable) loses a branch and its
    reflog together: a reflog that is there without the branch is that command's empty one"""
    place = _whole_line(_ask(root, ["rev-parse", "--git-path", f"logs/{branch}"]))
    if place is None:
        raise ValueError(NO_HEAD_COMMIT)
    file = Path(root, place)  # git names it from root, or whole
    if presence(file).answer == ABSENT:
        return False
    try:
        return bool(read_small_file(file, max_bytes=0))
    except NotRegularFile:  # longer than nothing
        return True


def _folded_alike(root: Path, name: str) -> Optional[str]:
    """The first branch git lists whose name differs from name in letter case alone; None without one"""
    listed = os.fsdecode(_ask(root, ["for-each-ref", "--format=%(refname)", BRANCHES])).splitlines()
    others = [each[len(BRANCHES):] for each in listed if each.startswith(BRANCHES)]
    return next((each for each in others if each != name and each.casefold() == name.casefold()), None)


def _status(root: Path, args: List[str]) -> Tuple[int, bytes]:
    """(the exit status git ended a question with, its answer where that is 0); raises for an end that has none (a signal, a
    limit) and where git cannot be started"""
    try:
        return 0, _ask(root, args)
    except subprocess.CalledProcessError as e:
        if e.returncode is None or e.returncode <= 0:
            raise
        return e.returncode, b""


def _parse_raw(out: bytes) -> List[Change]:
    """The records of a `git diff --raw -z` output; ValueError for one that is cut short within a record, or holds what
    is no record, so that no change is read under a part of its name. A list cut between two records cannot be told"""
    fields, found, at = _whole(out, "changes").split(b"\0"), [], 0
    while at < len(fields) and fields[at].startswith(b":"):
        meta = fields[at].decode("ascii", "replace").lstrip(":").split()
        status = meta[4][:1] if len(meta) > 4 else "M"
        paths = fields[at + 1:at + (3 if status in "RC" else 2)]
        if len(meta) < 3 or not all(paths):
            raise ValueError(CUT_SHORT.format(what="changes"))
        old_mode, old_object = meta[0], meta[2]
        if status in "RC":
            old, new = os.fsdecode(paths[0]), os.fsdecode(paths[1])
            at += 3
            found.append(Change("R", old, new, old_object, old_mode) if status == "R"
                         else Change("A", None, new, None, None))
            continue
        path = os.fsdecode(paths[0])
        at += 2
        if status == "A":
            found.append(Change("A", None, path, None, None))
        elif status == "D":
            found.append(Change("D", path, None, old_object, old_mode))
        else:
            found.append(Change(status, path, path, old_object, old_mode))
    if any(fields[at:]):
        raise ValueError("git's list of the changes cannot be read")
    return found


def revision_diff(root: Path, commit: str, cached: bool) -> Diff:
    """The changes from commit to the index (cached) or to the working tree, renames paired by git's default
    similarity (--find-renames); untracked files are not among them (untracked_paths)"""
    args = ["diff", "--raw", "-z", "--no-abbrev", "--find-renames", "--no-ext-diff"] + (["--cached"] if cached else [])
    return Diff(_parse_raw(_ask(root, args + [full_id(commit), "--"])))


def index_diff(root: Path) -> Diff:
    """The changes from the index to the working tree (the old side's object is the index's), without renames"""
    args = ["diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff", "--"]
    return Diff(_parse_raw(_ask(root, args)))


def untracked_paths(root: Path) -> FrozenSet[str]:
    """The untracked files git does not ignore"""
    out = _ask(root, ["ls-files", "-z", "--others", "--exclude-standard"])
    return frozenset(_names(_whole(out, "files")))


def index_paths(root: Path) -> FrozenSet[str]:
    """The paths of the index"""
    return frozenset(_names(_whole(_ask(root, ["ls-files", "-z", "--cached"]), "files")))


class ListedFiles:
    """The files of a project that git tracks or lists as untracked (tracked, untracked: project-relative paths). A file that
    is in neither list, one that .gitignore names and git does not track, is on no side of a commit"""

    def __init__(self, tracked: FrozenSet[str], untracked: FrozenSet[str]):
        self.tracked, self.untracked = tracked, untracked

    @classmethod
    def of(cls, root: Path) -> "ListedFiles":
        """git's two lists for the repository whose root is root, asked side by side"""
        with SideBySide(2) as asked:
            tracked, untracked = asked.submit(index_paths, root), asked.submit(untracked_paths, root)
        return cls(tracked.result(), untracked.result())

    def missing(self, paths: Iterable[str]) -> FrozenSet[str]:
        """Those of the paths that git holds in no way: neither listed as they are nor in another spelling of the same name
        (letter case, NFC and NFD: a disk may show a tracked file so), nor below a directory that git lists as one path (a
        submodule, a repository inside this one)"""
        left = [path for path in paths if path not in self.tracked and path not in self.untracked]
        if not left:
            return frozenset()
        held = {name_key(path.rstrip("/")) for paths in (self.tracked, self.untracked) for path in paths}
        return frozenset(path for path in left if held.isdisjoint((name_key(path), *map(name_key, _above([path])))))


# The mode of a symbolic link in git's trees and index
LINK_MODE = "120000"


def link_paths(root: Path, commit: Optional[str] = None) -> FrozenSet[str]:
    """The paths of the symbolic links of a commit (git ls-tree), or of the index without one (git ls-files)"""
    if commit is None:
        out = _ask(root, ["ls-files", "-z", "--stage"])
    else:
        out = _ask(root, ["ls-tree", "-r", "-z", "--full-tree", f"{full_id(commit)}^{{tree}}"])
    found = set()
    for record in _whole(out, "links").split(b"\0"):
        meta, _, name = record.partition(b"\t")
        if name and meta.split(b" ")[0].decode("ascii", "replace") == LINK_MODE:
            found.add(os.fsdecode(name))
    return frozenset(found)


def _above(paths: Iterable[str]) -> Set[str]:
    """Every directory on the way to one of these paths"""
    found: Set[str] = set()
    for path in paths:
        at = path.rfind("/")
        while at > 0 and path[:at] not in found:
            found.add(path[:at])
            at = path.rfind("/", 0, at)
    return found


def extract_revision(root: Path, commit: str, into: Path) -> None:
    """Write the files of a commit under into, its real content: read into an index of its own (git read-tree with
    GIT_INDEX_FILE) and checked out from there (git checkout-index), so that no export attribute of the revision
    (export-ignore, export-subst) changes what is written, as git archive would; the repository's index is not used"""
    index = into.parent / (into.name + ".index")
    _ask(root, ["read-tree", f"{full_id(commit)}^{{tree}}"], index_file=index)
    _ask(root, ["checkout-index", "--all", "--force", f"--prefix={into.as_posix().rstrip('/')}/"], index_file=index)


def extract_index(root: Path, into: Path) -> None:
    """Write the files of the index under into (git checkout-index; the index itself is not changed)"""
    _ask(root, ["checkout-index", "--all", "--force", f"--prefix={into.as_posix().rstrip('/')}/"])
