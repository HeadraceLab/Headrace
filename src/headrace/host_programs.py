"""
Host programs - the one lookup of a program Headrace starts by its name: the absolute directories of PATH, in order

A name handed bare to the system is looked up in the current directory first on Windows, and on any system through an
empty or relative entry of PATH, so a program a repository holds at its root (a git.exe) would run at a command started
there (finding 12-2 of the reading of 2026-12-11, and the verifier's broader sites). Every place that starts git asks
git_program; init looks up headrace-mcp, and the second opinion its program on every system, with command_on_path (the
review's M2 of 2026-12-12). A program Headrace starts by an absolute path it builds is no lookup and is not here:
its own interpreter (sys.executable) and taskkill (built from %SystemRoot%). tests/test_program_starts_listed.py holds
every start of a program to a listed origin, a looked-up one to this module.
"""
import errno
import os
import sys
from typing import Iterable, List, Optional

GIT = "git"
WINDOWS = sys.platform == "win32"


def command_in(place: Optional[str], name: str, windows: bool) -> Optional[str]:
    """The absolute path of the command name in the directory place, when it is a file (and executable, outside
    Windows); None otherwise"""
    candidate = os.path.join(place, name) if place else ""
    if candidate and os.path.isfile(candidate) and (windows or os.access(candidate, os.X_OK)):
        return os.path.abspath(candidate)
    return None


def search_path() -> List[str]:
    """The directories a program is looked up in, in order: the absolute entries of PATH, or of the system's default
    path (os.defpath) when PATH is not set, as the system itself looks; empty and relative entries are skipped in both,
    so the working directory never counts (the review's L1 of 2026-12-12: with PATH unset git was not found; on
    Windows os.defpath is ".;C:\\bin", whose "." is skipped: the lead's ruling of 2026-12-17)"""
    value = os.environ.get("PATH")
    return [place for place in (os.defpath if value is None else value).split(os.pathsep) if os.path.isabs(place)]


# The endings Windows tries when PATHEXT is not set
DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"


def endings(windows: bool) -> List[str]:
    """The endings a bare name is tried with, in order: the name as it is, then on Windows each of PATHEXT (its default
    when it is not set); one answer for the lookup and for whatever asks about the same places (the second look's L9
    of 2026-12-17)"""
    if not windows:
        return [""]
    return [""] + [ending for ending in os.environ.get("PATHEXT", DEFAULT_PATHEXT).split(";") if ending]


def command_on_path(name: str, windows: bool, endings: Iterable[str] = ("",)) -> Optional[str]:
    """The command name (with each of endings in turn, PATHEXT's on Windows) in the first directory of search_path that
    holds it, read in order (shutil.which looks in the working directory first on Windows, and takes an empty or
    relative entry of PATH everywhere)"""
    endings = tuple(endings)
    for place in search_path():
        for ending in endings:
            found = command_in(place, name + ending, windows)
            if found:
                return found
    return None


def git_program() -> Optional[str]:
    """The absolute path of the git program on the search path (git.exe on Windows), None when there is none"""
    return command_on_path(GIT + (".exe" if WINDOWS else ""), WINDOWS)


def git_command() -> str:
    """git_program, or the error the system gives when it starts a program it cannot find there, so that every
    caller's road of "git is not available" is taken as before: PermissionError when the first absolute entry that
    holds a file named git holds one that cannot be run (the system then names the reason: review R12, F21), else
    FileNotFoundError"""
    found = git_program()
    if found is not None:
        return found
    name = GIT + (".exe" if WINDOWS else "")
    if any(os.path.isfile(os.path.join(place, name)) for place in search_path()):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), GIT)
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), GIT)
