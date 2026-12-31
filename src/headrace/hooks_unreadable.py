"""
What the hooks commands cannot read (AZL-48)

A pre-commit or post-commit file that cannot be read, named by `headrace hooks status`, `install` and `uninstall`, and a
hooks directory whose contents cannot be told, which stops `headrace hooks status` with the state's sentence. Split out
of hooks.py, which uses these.
"""
import os
import stat
from pathlib import Path
from typing import Optional

from .repository_files import FILE_KINDS, UNREADABLE, read_repository_file
from .utils import error_reason

# The most of a hook file that is read (its head: the marker and the format line are its second and third lines)
HOOK_READ_BYTES = FILE_KINDS["git_hook"].cap


def hook_head(path: Path) -> Optional[bytes]:
    """The head of the hook file at path (at most HOOK_READ_BYTES), read by the one reader of repository files without
    following a link; None for a link, what is no regular file, and a file that cannot be read"""
    return read_repository_file(path.parent, path.name, FILE_KINDS["git_hook"]).data


def unreadable_reason(path: Path) -> Optional[str]:
    """The system's reason when the hook file at path is a regular file that cannot be read; None for a file that can
    be read, for what is no regular file, and for a file the lookup does not find (absent, or in a directory that
    cannot be searched, which unsearchable_reason names instead)"""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
    except OSError:
        return None
    refusal = read_repository_file(path.parent, path.name, FILE_KINDS["git_hook"]).refusal
    if refusal is None or refusal.kind != UNREADABLE:
        return None
    return error_reason(refusal.error) if isinstance(refusal.error, OSError) else refusal.reason


def unreadable(hooks_dir: Path, names) -> dict:
    """name -> reason of the hooks among names whose file cannot be read (unreadable_reason)"""
    reasons = {name: unreadable_reason(hooks_dir / name) for name in names}
    return {name: reason for name, reason in reasons.items() if reason is not None}


def noted(result: dict, reasons: dict, backed_up=None, sep: str = "; ") -> dict:
    """result with "unreadable: <hook> (<reason>)" for each hook file that cannot be read (reasons) at the end of its
    message; with backed_up (the hooks install backed up, or an empty list), each is followed by what was done with
    it: backed up unread, or left in place"""
    if reasons:
        done = {name: "" if backed_up is None else ", backed up unread" if name in backed_up else ", left in place"
                for name in reasons}
        listed = ", ".join(f"{name} ({reason}){done[name]}" for name, reason in reasons.items())
        result["message"] += f"{sep}unreadable: {listed}"
    return result


def told_or_stopped(hooks_dir: Path, names, base: Path) -> None:
    """Nothing when the one function (unsearchable.presence) can tell whether each hook file of names is in hooks_dir;
    otherwise unsearchable.CannotTell raised with the state's sentence (told_or_refused: no search permission, or a
    hooks directory that is a symbolic link leading nowhere or in a loop): `hooks status`, which cannot tell what is
    installed, stops as `sync status` does (IT-1; a status that cannot tell never exits 0)"""
    from .unsearchable import told_or_refused
    for name in names:
        told_or_refused(hooks_dir / name, base)


def project_error(project_path: str) -> Optional[str]:
    """None when project_path is a directory whose contents can be told; else the sentence the hooks commands stop
    with: "cannot access path: <path> (<the state>)" for one that cannot be listed or is a symbolic link that leads
    nowhere or in a loop (unsearchable.listing: one answer for the three ways, IT-2), "path does not exist or is not a
    directory: <path>" for one that is not there or is no directory"""
    from .unsearchable import CANNOT_TELL, PRESENT, access_words, listing, untold
    reason = untold(project_path)  # the path itself a link: said without "the directory" (round 2, L1)
    if reason is not None:
        return access_words(project_path, reason)
    told = listing(project_path)
    if told.answer == CANNOT_TELL:
        return access_words(project_path, told.reason)
    return None if told.answer == PRESENT else f"path does not exist or is not a directory: {project_path}"
