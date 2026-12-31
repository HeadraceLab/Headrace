"""
CLI git - how the command line calls git: run_git, a thin name over the one runner (git_runs), and what pre-commit and
check --base ask of it (the repository root, the changed and staged files, the staged contents, the files that differ from a
revision). Every call here is bound (git_seconds, list_cap), and an answer that is not whole is a failure as well; the readers
raise, asked_or_refused says a failure for pre-commit, and changed_since for check --base

Split out of cli_commands.py, which re-exports the names pre-commit used there.
"""

import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Dict, FrozenSet, List, NamedTuple, Optional, Tuple, Union

from headrace import children, git_runs
from headrace.git_runs import (ANSWER_CUT_SHORT, CANNOT_START, CUT_SHORT, NOT_EVERY_CONTENT, list_cap, not_given,  # noqa: F401
                               whole_line as _whole_line, whole_list as _whole, whole_name)
from headrace.repository_files import FILE_KINDS, OverCap
from headrace.ts_worker_io import positive_setting
from headrace.unsearchable import CannotTell, untold_git
from headrace.utils import error_reason
from headrace.visible import visible

# Changed file list: -z outputs non-ASCII paths verbatim (no quoting or escaping); --no-renames makes renamed
# files show up as added (A) so rename detection cannot make --diff-filter miss them; T is a type change (for
# example a symlink replaced by a regular file)
GIT_CHANGED_FILES_ARGS = ["--name-only", "-z", "--no-renames", "--diff-filter=ACMT"]
# Regular file modes in the staging area; symlinks (120000) and submodules (160000) are not source code content
REGULAR_FILE_MODES = ("100644", "100755")
# The message when there is no git command (a container image without git), the repository being there, and the start
# of the one for a git that is there and cannot be started (no execute permission, another architecture)
GIT_NOT_FOUND = "error: the git command was not found; pre-commit needs git on PATH"
GIT_CANNOT_START = f"error: {CANNOT_START}"


def run_git(args: List[str], where: Optional[Union[str, Path]] = None, stdin: Optional[bytes] = None,
            index_file: Optional[Path] = None, seconds: Optional[float] = None, cap: Optional[int] = None) -> bytes:
    """git_runs.git_answer under the name the command line's modules import: the standard output of `git [-C where] <args>`;
    raises CalledProcessError (git_runs.GitFailed) when git gives no answer and OSError when it cannot be started
    (FileNotFoundError: there is no git command). seconds and cap bind the call (git_seconds, list_cap)"""
    return git_runs.git_answer(args, where, stdin=stdin, index_file=index_file, seconds=seconds, cap=cap)


def git_seconds() -> float:
    """The limit of time of one bound call of git: HEADRACE_GIT_TIMEOUT, else the default of its row in children.LIMITS;
    a value that cannot be used (no positive number, or more than a thread can wait) gives the default, with a warning"""
    limit = children.LIMITS["git time"]
    return positive_setting(limit.variable, limit.default, largest=threading.TIMEOUT_MAX)


# An answer of git that ended with exit status 0 and is not whole, by what it was asked for (with those of git_runs)
NOT_LISTED = "git's list of the staged files does not hold {path}"


def _bound(args: List[str], where: Optional[Union[str, Path]] = None) -> bytes:
    """git's answer to one question of the command line, bound by the limit of time and the cap of a list"""
    return run_git(args, where, seconds=git_seconds(), cap=list_cap())


def git_text(raw: bytes) -> str:
    """A name (or words) git gives, as text: the ONE decode of what comes from git (k1b6tree-3). It is os.fsdecode,
    the inverse of what every os call does to a text path (os.fsencode); where that raises (Windows, on bytes that are
    not UTF-8) the other bytes are kept as surrogates, so that such a name does not end the run"""
    try:
        return os.fsdecode(raw)
    except UnicodeDecodeError:
        return raw.decode("utf-8", "surrogateescape")


def _names(out: bytes) -> List[str]:
    """The paths of a -z listing"""
    return [os.fsdecode(name) for name in out.split(b"\0") if name]


def _git_toplevel(where: Optional[Union[str, Path]] = None) -> Path:
    """The root of the repository the working directory (or where) is in, as git gives it: its line end alone is taken off,
    since a blank may begin or end a directory's name. Raises where git gives none: CalledProcessError (outside a
    repository too: git_runs.no_repository), OSError, or ValueError for an answer that is not whole"""
    top = whole_name(_bound(["rev-parse", "--show-toplevel"], where))
    if top is None:
        raise ValueError(ANSWER_CUT_SHORT.format(what="the root of the repository"))
    return Path(top)


# The error line of a read of pre-commit that git did not serve, and why (not_given)
CHANGED_FILES = "error: cannot get the changed files: {reason}"
UNMERGED_FILES = "error: cannot get the unmerged files: {reason}"
STAGED_CONTENT = "error: cannot read the staged content: {reason}"
NOT_A_REPOSITORY = "error: cannot get the changed files; make sure this runs in a Git repository"


def _refusal(refusal: str, error: Exception) -> str:
    """The error line of a read of pre-commit that git did not serve; a git that was not started has a line of its own:
    GIT_NOT_FOUND where there is none (git_runs.no_git), else the line "error: cannot start git: <reason>"."""
    if isinstance(error, OSError):
        return GIT_NOT_FOUND if git_runs.no_git(error) else GIT_CANNOT_START + error_reason(error)
    return refusal.format(reason=not_given(error))


def say_names_not_given(error: Exception) -> None:
    """The one error line of a staged check for which git did not give a package's file (package_names.IndexSource.failure),
    after everything else the command says: what standard output holds goes out first"""
    sys.stdout.flush()
    print(visible(_refusal(STAGED_CONTENT, error)), file=sys.stderr)


def asked_or_refused(refusal: str, question: Callable, *args):
    """question(*args), a read of pre-commit; None with one error line on standard error where git did not serve it (the
    command then ends with 1), or CannotTell for a .git here that cannot be told (IT-2). refusal: CHANGED_FILES, UNMERGED_FILES,
    STAGED_CONTENT"""
    try:
        return question(*args)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        if isinstance(e, (subprocess.CalledProcessError, OSError)):
            untold_git(os.curdir)  # the .git here cannot be told: its state, exit 2 (IT-2)
        line = _refusal(refusal, e)
        if isinstance(e, subprocess.CalledProcessError) and git_runs.no_repository(e):
            line = NOT_A_REPOSITORY
        print(visible(line), file=sys.stderr)
        return None


def _get_git_changed_files(staged: bool) -> Optional[List[str]]:
    """The files changed in Git, relative to the repository root; None, with an error line, where git does not give them"""
    return asked_or_refused(CHANGED_FILES, _changed_files, staged)


def _changed_files(staged: bool) -> List[str]:
    """git is run at the repository root, so even when the user has set diff.relative, running from a subdirectory still
    lists the changes of the whole repository, with paths still relative to the repository root. The root is asked first:
    where git refuses the repository, git diff has no word of that"""
    top = _git_toplevel()
    return _names(_whole(_bound(["diff"] + (["--cached"] if staged else []) + GIT_CHANGED_FILES_ARGS, top),
                         "changed files"))


def only_deleted(root: Path, staged: bool) -> List[str]:
    """Of a commit for which _changed_files gives nothing: the files that it deletes (staged: the index against HEAD; else those
    gone from the working tree, against the index), relative to the repository root, root. They have no content to check, but
    such a commit is still compared for new dependency cycles. Without staged none where the tree holds an untracked file that
    git does not ignore: until it is added a moved file is such a pair, and an old cycle through it would read as a new one"""
    deleted = _names(_whole(_bound(["diff"] + (["--cached"] if staged else [])
                                   + ["--name-only", "-z", "--no-renames", "--diff-filter=D"], root), "deleted files"))
    if deleted and not staged and _names(_whole(_bound(["ls-files", "-z", "--others", "--exclude-standard"], root),
                                                "untracked files")):
        return []
    return deleted


def unmerged_files(root: Path) -> List[str]:
    """The files that the index lists as unmerged (at a stage other than 0: a merge, a cherry-pick or the like left them for a
    person to resolve), relative to the repository root, each once, in git's order. The list of the changed files leaves them
    out (--diff-filter=ACMT). git gives an entry for each stage of a path, "mode object stage<tab>path", and gives them below
    the directory it runs in alone, so it runs at root, the repository's"""
    entries = _whole(_bound(["ls-files", "--unmerged", "-z"], root), "unmerged files").split(b"\0")[:-1]
    return list(dict.fromkeys(os.fsdecode(entry.partition(b"\t")[2]) for entry in entries))


def _staged_entries(root: Path) -> dict:
    """Staging area entries that differ from HEAD: {path: (mode, object name)}; raises where git does not give them, or
    gives a part of one"""
    out = _bound(["diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=ACMT"], root)
    entries = {}
    fields = _whole(out, "staged files").split(b"\0")[:-1]
    if len(fields) % 2:
        raise ValueError(CUT_SHORT.format(what="staged files"))
    # Each entry is ":old-mode new-mode old-object new-object status" followed by one path (with --no-renames
    # there is no second path)
    for meta, path in zip(fields[0::2], fields[1::2]):
        parts = meta.decode("ascii", "replace").lstrip(":").split()
        if len(parts) >= 4 and path:
            entries[os.fsdecode(path)] = (parts[1], parts[3])
    return entries


def _read_staged_blobs(root: Path, paths: List[str]) -> dict:
    """Read the content of these files from the staging area: {path: bytes}; symlinks and submodules map to
    None, content over the cap on a source file to OverCap (never fetched: read_objects); a path whose content git says
    it does not hold is left out. Raises where git does not serve the read: a call fails, or an answer is short (the
    paths are git's own list of staged files, so the number of entries is known). Content is read by object name (git
    cat-file --batch), so colons, newlines and similar characters in a path are never taken as revision syntax."""
    entries = _staged_entries(root)
    wanted, result = {}, {}
    for path in paths:
        if path not in entries:
            raise ValueError(NOT_LISTED.format(path=path))
        mode, sha = entries[path]
        if mode not in REGULAR_FILE_MODES:
            result[path] = None
        else:
            wanted.setdefault(sha, []).append(path)
    for sha, data in read_objects(root, list(wanted), cap=FILE_KINDS["source"].cap).items():
        for path in wanted[sha]:
            result[path] = data
    return result


class Objects(NamedTuple):
    """What git gave of the objects it was asked for"""
    held: Dict[str, Union[bytes, OverCap]]  # {object name: content, or OverCap(its size) for one over the cap}
    missing: FrozenSet[str]  # the names git answered without a content: it says missing, or it is no blob
    short: FrozenSet[str]  # the names it did not answer, or not whole

    @property
    def not_given(self) -> FrozenSet[str]:
        return self.missing | self.short


def read_objects(root: Path, names: List[str], cap: int) -> dict:
    """{object name: content} of the blobs of these names, for the staged read of pre-commit; a name git does not hold, or
    one that is no blob, is left out, and the others are read all the same. Raises where git gives no answer or a short
    one. git is asked the size of each object first, and a blob over cap is never fetched: it maps to OverCap(its size)"""
    found = _objects(root, names, cap)
    if found.short:
        raise ValueError(NOT_EVERY_CONTENT)
    return found.held


def objects_of_step(root: Path, names: List[str], cap: int) -> Objects:
    """The blobs of these names for the commit-time cycle step, which needs them all: raises where git gives no answer, and
    names in not_given every object git did not give whole. Where one has no size, no content is fetched"""
    return _objects(root, names, cap, all_or_none=True)


def _objects(root: Path, names: List[str], cap: int, all_or_none: bool = False) -> Objects:
    """The one reading of objects from git (git cat-file --batch-check, then --batch), each call bound; the callers say what
    each does with an answer that is not whole. The contents are read up to the length the sizes foretell. all_or_none:
    no content is fetched where one object is missing; it is what is asked that differs, never the limit"""
    if not names:
        return Objects({}, frozenset(), frozenset())
    sizes, missing = _sizes(run_git(["cat-file", "--batch-check"], root, _asked(names), seconds=git_seconds(),
                                    cap=list_cap()))
    missing &= frozenset(names)
    short = frozenset(names) - sizes.keys() - missing
    if short or (all_or_none and missing):
        return Objects({}, missing, short)
    held: Dict[str, Union[bytes, OverCap]] = {name: OverCap(sizes[name]) for name in names if sizes.get(name, 0) > cap}
    wanted = [name for name in names if name in sizes and name not in held]
    if not wanted:
        return Objects(held, missing, frozenset())
    # each answer: its header line, which is the line of --batch-check, the content, one newline
    length = sum(len(f"{name} blob {sizes[name]}\n") + sizes[name] + 1 for name in wanted)
    out = run_git(["cat-file", "--batch"], root, _asked(wanted), seconds=git_seconds(), cap=length)
    pos, lost = 0, set()
    for name in wanted:
        end = out.find(b"\n", pos)
        header = out[pos:end].split() if end != -1 else []
        if header[:1] != [name.encode("ascii")]:
            break  # no answer on this object, so none on those after it
        pos = end + 1
        if len(header) != 3 or header[1] != b"blob":
            lost.add(name)  # "<object name> missing": gone since its size was given
            continue
        size = int(header[2])
        if pos + size + 1 <= len(out):  # the content is followed by one more newline
            held[name] = out[pos:pos + size]
        pos += size + 1
    return Objects(held, missing | lost, frozenset(wanted) - held.keys() - lost)


CANNOT_READ = "cannot read {revision}:{path}"
CANNOT_READ_INDEX = "cannot read {path} in the index"


class CannotRead(CannotTell):
    """An object of a revision or of the index that git does not hold or cannot give: what that side holds cannot be
    told"""


def _asked(names: List[str]) -> bytes:
    """The input of git cat-file: one object name a line"""
    return "".join(name + "\n" for name in names).encode("ascii")


def _sizes(out: bytes) -> Tuple[Dict[str, int], FrozenSet[str]]:
    """({object name: size} of the blobs, the names answered without one) of a `git cat-file --batch-check` answer (one line a
    name: "<name> blob <size>", or "<name> missing"); a last line without its end is cut short and says nothing"""
    headers = [line.split() for line in out.decode("ascii", "replace").split("\n")[:-1]]
    sizes = {header[0]: int(header[2]) for header in headers
             if len(header) == 3 and header[1] == "blob" and header[2].isdigit()}
    return sizes, frozenset(header[0] for header in headers if len(header) > 1 and header[0] not in sizes)


# The messages of check --base when git cannot answer: each one sentence, and the command ends as for a wrong argument
BASE_NO_GIT = "error: the git command was not found; check --base needs git on PATH"
BASE_NOT_A_REPOSITORY = "error: check --base needs a git repository, and {path} is not in one"
BASE_UNKNOWN_REVISION = "error: git does not know the revision {revision}, or does not hold the commit it names"
BASE_GIT_FAILED = "error: git failed: {line}"  # any other failure, in the runner's words (git_runs.failure)
BASE_CUT_SHORT = "error: {reason}"  # an answer that is not whole (_whole, _git_toplevel)
# The changed files: added, copied, modified, renamed and of a changed type (a symlink replaced by a file)
BASE_DIFF_FILTER = "--diff-filter=ACMRT"
# git's answer on a revision that is whole and is no id of a commit (full_id)
NO_FULL_ID = "git's answer on {what} is no full id: {answer}"
_FULL_ID = re.compile("[0-9a-f]{40}|[0-9a-f]{64}")


class Changes(NamedTuple):
    commit: str  # the full id of the commit the revision names
    changed: List[Path]  # the absolute paths of the files that differ from the revision, and the untracked ones
    deleted: List[Path]  # those of the files deleted since the revision


def _failure(error: subprocess.CalledProcessError) -> str:
    """BASE_GIT_FAILED with the words of the failure (git_runs.failure)"""
    return BASE_GIT_FAILED.format(line=git_runs.failure(error))


def full_id(value: str) -> str:
    """value, where the whole of it is the full id of an object: 40 or 64 hexadecimal digits in lower case; else a ValueError.
    git cannot read an id as an option, so every function that gives git a commit asks this at the call"""
    if not isinstance(value, str) or _FULL_ID.fullmatch(value) is None:
        raise ValueError(f"no full id: {value}")
    return value


def commit_named(top: Path, revision: str) -> str:
    """The full id of the commit that revision names in the repository at top. The one place that gives git a revision as a
    person typed it: everything else asks with the id. The text goes to git alone, with nothing appended to it, since
    `:/text` takes everything to its end for the text to look for; the commit of the object it names (a tag is one) is a
    second question, asked of the id. rev-parse of git 2.20.1 tolerates --end-of-options and does not obey it (measured): a
    branch named -x is unknown there, and a text that is an option of rev-parse gives no id; other commands of that git
    refuse it. Raises CalledProcessError (exit status 1: git does not know the revision, or does not hold its commit), OSError,
    or ValueError for an answer that is not whole or no id. For a revision that excludes a commit (^HEAD) git answers ^ and the
    id, and compares with that commit: so does Headrace"""
    named = _id_in(_bound(["rev-parse", "--verify", "--quiet", "--end-of-options", revision], top), revision)
    return _id_in(_bound(["rev-parse", "--verify", "--quiet", f"{full_id(named)}^{{commit}}"], top), revision)


def _id_in(out: bytes, revision: str) -> str:
    """The full id that git answered on a revision, without the ^ of one that excludes a commit; ValueError for no id"""
    what, line = f"the revision {revision}", _whole_line(out)
    if line is None:
        raise ValueError(ANSWER_CUT_SHORT.format(what=what))
    try:
        return full_id(line[1:] if line.startswith("^") else line)
    except ValueError:
        raise ValueError(NO_FULL_ID.format(what=what, answer=line)) from None


def changed_since(where: Path, revision: str, shown: str) -> Tuple[Optional[Changes], Optional[str]]:
    """(the changes since revision, None) for the repository where is in: the files `git diff --name-only
    --diff-filter=ACMRT <revision>` names (the working tree against the revision, staged and unstaged changes alike)
    and the untracked files git does not ignore, and apart the files deleted since; (None, the error) when git cannot
    be run, where is in no repository, git does not know the revision or does not hold its commit (exit status 1 of
    that question says both, and nothing tells them apart), or git fails otherwise (its line that says so, the limit
    of time included) or gives an answer that is not whole. shown: the path as given"""
    try:
        top = _git_toplevel(where)
    except OSError as e:
        return None, BASE_NO_GIT if git_runs.no_git(e) else GIT_CANNOT_START + error_reason(e)
    except subprocess.CalledProcessError as e:
        untold_git(where)  # the .git there cannot be told: its state, exit 2 (IT-2)
        return None, BASE_NOT_A_REPOSITORY.format(path=shown) if git_runs.no_repository(e) else _failure(e)
    except ValueError as e:
        return None, BASE_CUT_SHORT.format(reason=e)
    try:
        commit = commit_named(top, revision)
    except subprocess.CalledProcessError as e:
        return None, BASE_UNKNOWN_REVISION.format(revision=revision) if e.returncode == 1 else _failure(e)
    except OSError as e:
        return None, GIT_CANNOT_START + error_reason(e)
    except ValueError as e:
        return None, BASE_CUT_SHORT.format(reason=e)
    try:
        names = _names(_whole(_bound(["diff", "--name-only", "-z", BASE_DIFF_FILTER, full_id(commit), "--"], top),
                              "changed files"))
        names += _names(_whole(_bound(["ls-files", "-z", "--others", "--exclude-standard"], top), "untracked files"))
        # The files gone from their path since the revision: deleted, or moved away (without rename detection a
        # move is the deletion of the old path; the list above names the new one)
        deleted = _names(_whole(_bound(["diff", "--name-only", "-z", "--no-renames", "--diff-filter=D", full_id(commit),
                                        "--"], top), "deleted files"))
    except subprocess.CalledProcessError as e:
        return None, _failure(e)
    except OSError as e:
        return None, GIT_CANNOT_START + error_reason(e)
    except ValueError as e:
        return None, BASE_CUT_SHORT.format(reason=e)
    root = top.resolve()
    return Changes(commit, sorted(dict.fromkeys(root / name for name in names)), [root / name for name in deleted]), None
