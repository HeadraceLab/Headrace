"""
CLI baseline moves - the entries of a path that no longer exists moved to the path the file has now, before headrace
baseline --update or --force pairs anything (design of the identities, section 2.2; ruling 3)

Each gone path with entries is looked up in this order: `--moved OLD NEW` (a file, or a directory whose files move
by prefix); the digest rule (a checked file without entries whose text has the digest recorded for the gone path, the
same file name first, else the first in path order); git, when it runs and finds a repository it can use there (the
renames git reports between the commit that last changed the baseline file and the working tree). A pair is taken
only when OLD is gone and has entries and NEW exists and has none; git is never required, and a baseline file git
does not track asks nothing of it. The entries then get the new path and the run pairs them as usual.

Where git is there and does not say which files were renamed (a call fails, or its answer is not whole), a gone path that
the first two did not move may be a renamed one: its entries wait (Waiting), and --update keeps them and says so
(waiting_lines; ledger row N-428). They would go as fixed otherwise.
"""

import os
import subprocess
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple, Union

from headrace.baseline import Baseline
from headrace.cli_git import (ANSWER_CUT_SHORT, CUT_SHORT, _bound, _git_toplevel, _whole, _whole_line, full_id,
                              not_given)
from headrace.cli_git_revision import head_commit
from headrace.git_runs import no_git, no_repository
from headrace.project_place import contains
from headrace.utils import count_noun
from headrace.visible import named_then_counted, verb_for

SAME_CONTENT, GIT, OPTION = "same content", "git", "--moved"
MOVED = "moved the entries of {count}: {moves}"
MOVED_NEEDS_A_MODE = "error: --moved needs --force or --update"
MOVED_NO_ENTRIES = "error: --moved {old} {new}: {old} has no entries in {file}"
MOVED_NEW_MISSING = "error: --moved {old} {new}: {new} does not exist"
MOVED_NEW_HAS_ENTRIES = "error: --moved {old} {new}: {new} has entries of its own in {file}"
MOVED_OLD_EXISTS = "error: --moved {old} {new}: {old} still exists (a copied file is new debt)"
MOVED_OUTSIDE = "error: --moved names a path outside the project: {text}"
# The closing lines where git did not say which files were renamed: their entries are in the baseline written, or not
# (--force, which takes today's findings under the path a file has now)
KEPT_WAITING = ("warning: kept {entries} of {files} as they were: git could not be asked for renames ({reason}): {listed}; run "
                "headrace baseline --update again before you commit the baseline, or name the move with --moved")
NOT_LOOKED_FOR = ("warning: the new path of {files} that no longer {exists} was not looked for: git could not be asked for "
                  "renames ({reason}): {listed}")


class RenamesNotGiven(Exception):
    """git is there, the project lies in a repository, and git did not say which files were renamed; its text is why"""


class Waiting(NamedTuple):
    """The gone paths whose entries may belong to a renamed file, git not having said it, and why it did not"""
    files: Tuple[str, ...]
    reason: str


def option_path(root: Path, text: str) -> Optional[str]:
    """A path of an option (--only, --moved) as a project-relative path: resolved from the current directory and
    normalised; None for a path outside the project. One whose contents cannot be told (a directory on its way, or
    itself, at mode 0, a symbolic link that leads nowhere or in a loop) raises unsearchable.CannotTell with "cannot
    access path: <path> (<the state>)", so the command stops with exit 2 rather than touch 0 files under it (IT-2)"""
    from .unsearchable import access_words, cannot_tell_error, here_or_refused, untold_state_within
    absolute = os.path.normpath(os.path.join(here_or_refused(), text))
    rel = Path(os.path.relpath(absolute, root)).as_posix()
    if rel == ".." or rel.startswith("../") or rel.startswith("/"):
        return None
    told = untold_state_within(root, rel)
    if told is not None:
        raise cannot_tell_error(access_words(text, told.reason), told)
    return rel


def _exists(root: Path, rel: str) -> bool:
    """Not gone (a file that cannot be told to be gone is not: the second look's L4)"""
    from headrace.core_directory import gone_from
    return not gone_from(os.fspath(root), rel)


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def _takes(root: Path, held: Baseline, old: str, new: str, taken: Dict[str, str]) -> bool:
    """Whether a pair may be taken: OLD gone with entries, NEW existing without entries, neither taken yet"""
    return (old in held.by_file and not _exists(root, old) and new not in held.by_file and _exists(root, new)
            and old not in taken and new not in taken.values())


def option_moves(root: Path, held: Baseline, pairs: List[Tuple[str, str]], rel: str) -> Union[Dict[str, str], str]:
    """The moves `--moved OLD NEW` states: {old path: new path}, a directory's files by prefix; or the line of the
    first pair that cannot be used (OLD without entries, NEW that does not exist, NEW with entries of its own, OLD
    that still exists)"""
    found: Dict[str, str] = {}
    for old, new in pairs:
        old, new = old.strip("/"), new.strip("/")
        files = [file for file in held.files if _under(file, old)]
        if not files:
            return MOVED_NO_ENTRIES.format(old=old, new=new, file=rel)
        if not _exists(root, new):
            return MOVED_NEW_MISSING.format(old=old, new=new)
        if any(_under(file, new) for file in held.files):
            return MOVED_NEW_HAS_ENTRIES.format(old=old, new=new, file=rel)
        if _exists(root, old):
            return MOVED_OLD_EXISTS.format(old=old, new=new)
        for file in files:
            target = new + file[len(old):]
            if _exists(root, target):
                found[file] = target
    return found


def content_moves(root: Path, held: Baseline, digests: Dict[str, str]) -> Dict[str, str]:
    """The digest rule: for each gone path with entries, the checked file (digests: file -> the digest of its text
    as this run read it) without entries that has its recorded digest, the same file name first, else the first in
    path order; a checked file is taken once"""
    found: Dict[str, str] = {}
    for old in held.files:
        digest = held.digests.get(old)
        if digest is None or _exists(root, old):
            continue
        candidates = sorted(file for file, value in digests.items() if value == digest
                            and _takes(root, held, old, file, found))
        same = [file for file in candidates if file.rsplit("/", 1)[-1] == old.rsplit("/", 1)[-1]]
        if same or candidates:
            found[old] = (same or candidates)[0]
    return found


def _git_renames(root: Path, rel: str) -> List[Tuple[str, str]]:
    """(old, new) of the renames git reports between the commit that last changed the baseline file and the working
    tree, project-relative; [] when the file is in no commit. Raises where git gives no answer, or one that is not whole"""
    top = _git_toplevel(root)
    judged = contains(str(top.resolve()), str(Path(root).resolve()))  # the one judgement of inside (K2)
    if not judged.inside:
        return []
    prefix = judged.rel
    prefix = "" if prefix == "." else prefix + "/"
    # a plumbing command: settings of the user change what git log prints (log.showSignature)
    last = _bound(["rev-list", "-1", "HEAD", "--", prefix + rel], top)
    if not last:
        return []
    commit = _whole_line(last)
    if commit is None:
        raise ValueError(ANSWER_CUT_SHORT.format(what="the last change of the baseline"))
    out = _bound(["diff", "-M", "--name-status", "-z", full_id(commit), "--"], top)
    fields, found = _whole(out, "renames").split(b"\0")[:-1], []
    index = 0
    while index < len(fields):
        status = os.fsdecode(fields[index])
        size = 3 if status.startswith(("R", "C")) else 2  # the status, and one path or two
        paths = [os.fsdecode(field) for field in fields[index + 1:index + size]]
        if len(paths) != size - 1:
            raise ValueError(CUT_SHORT.format(what="renames"))
        if status.startswith("R") and all(path.startswith(prefix) for path in paths):
            found.append((paths[0][len(prefix):], paths[1][len(prefix):]))
        index += size
    return found


def git_moves(root: Path, held: Baseline, rel: str) -> Dict[str, str]:
    """The renames git reports (_git_renames) that may be taken: OLD gone with entries, NEW existing without entries. {} where
    there is nothing to ask: no git program, no repository, no commit yet (cli_git_revision.head_commit decides that, since
    git rev-list ends there as it does over a lost commit). Raises RenamesNotGiven where git is asked and does not say"""
    try:
        renames = _git_renames(root, rel)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        if no_git(e) or isinstance(e, subprocess.CalledProcessError) and no_repository(e):
            return {}
        if isinstance(e, subprocess.CalledProcessError) and e.returncode == 128:
            try:
                if head_commit(root) is None:
                    return {}
            except (subprocess.CalledProcessError, OSError, ValueError):
                pass  # HEAD cannot be told either: the first failure is the reason
        raise RenamesNotGiven(not_given(e)) from e
    found: Dict[str, str] = {}
    for old, new in renames:
        if _takes(root, held, old, new, found):
            found[old] = new
    return found


def move_entries(root: Path, held: Baseline, digests: Dict[str, str], pairs: List[Tuple[str, str]],
                 rel: str) -> Tuple[Baseline, List[Tuple[str, str, str]], Optional[str], Optional[Waiting]]:
    """The baseline with its entries and digests under the paths the files have now, the moves made as (old, new,
    how) in old-path order, the error line of a misused --moved (then nothing is moved), and the gone paths git was asked
    about and did not say (None: it said, or was not asked)"""
    stated = option_moves(root, held, pairs, rel)
    if isinstance(stated, str):
        return held, [], stated, None
    gone = [file for file in held.files if not _exists(root, file)]
    if not gone:
        return held, [], None, None  # no path with entries is gone: nothing to look up, and git is not asked
    moves = {old: (new, OPTION) for old, new in stated.items()}
    waiting = None
    for finder, how in ((content_moves, SAME_CONTENT), (git_moves, GIT)):
        left = Baseline([e for e in held.entries if e["file"] not in moves], digests=held.digests)
        taken = {new for new, _ in moves.values()}
        if how == GIT and all(file in moves for file in gone):
            break  # every one has its new path
        try:
            found = finder(root, left, digests) if how == SAME_CONTENT else finder(root, left, rel)
        except RenamesNotGiven as e:
            waiting, found = Waiting(tuple(file for file in gone if file not in moves), str(e)), {}
        moves.update({old: (new, how) for old, new in found.items() if old not in moves and new not in taken})
    if not moves:
        return held, [], None, waiting
    found = sorted((old, new, how) for old, (new, how) in moves.items())
    return held.with_paths({old: new for old, new, _ in found}), found, None, waiting


def waiting_lines(waiting: Waiting, entries: List[Dict]) -> List[str]:
    """The command's lines on the gone paths git did not say a new path of: those whose entries stay in the baseline
    written (entries), and those whose entries --force replaced"""
    kept = [entry["file"] for entry in entries if entry["file"] in waiting.files]
    stay, replaced = sorted(set(kept)), sorted(set(waiting.files) - set(kept))
    lines = []
    if stay:
        lines.append(KEPT_WAITING.format(entries=count_noun(len(kept), "entry"), files=count_noun(len(stay), "file"),
                                         reason=waiting.reason, listed=named_then_counted(stay)))
    if replaced:
        lines.append(NOT_LOOKED_FOR.format(files=count_noun(len(replaced), "file"), exists=verb_for(len(replaced), "exists"),
                                           reason=waiting.reason, listed=named_then_counted(replaced)))
    return lines


def moved_line(moves: List[Tuple[str, str, str]]) -> str:
    """The command's line on the moves it made: `moved the entries of 1 file: a.py -> b.py (same content)`"""
    return MOVED.format(count=count_noun(len(moves), "file"),
                        moves=", ".join(f"{old} -> {new} ({how})" for old, new, how in moves))
