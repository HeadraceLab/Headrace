"""
Project place - the one judgement of whether a place on disk lies in the project, and of whether two paths are the
same file (K2 line 1; the designer's answer 9 of 2026-12-19, the lead's ruling of the same day).

contains(project_real, real) judges a real path (links resolved by the caller, once) in three steps:
1. the text: the real path is the project's real path or begins with it and a separator: inside;
2. the project has no identity (a file system that gives no inode number): outside, by the text alone, and the
   answer names the reason (NO_IDENTITY), "outside unless the text says inside", the safer side of the gate;
3. else each directory from the real path up, by text, is compared by identity (safe_io._identity: device and inode)
   with the project: equal, inside (another spelling of the project's directory, another letter case on a
   case-insensitive file system); none, outside. A directory on the way that cannot be examined is passed.
The project that cannot be examined raises OSError: no place is judged against a project nobody can look at.

is_project is step 1 and 3 for one directory, for a caller that walks a way down component by component
(cli_output_file); same_file is "the same file" by identity, and by the text of the real paths where the file system
gives none (never os.path.samefile or samestat, which answer True for any two files with the inode 0).
"""
import os
from pathlib import Path
from typing import NamedTuple, Optional, Tuple, Union

from headrace.safe_io import _identity, path_is_dir

INSIDE = "inside"
OUTSIDE = "outside"
BY_TEXT = "text"
BY_IDENTITY = "identity"
BY_TEXT_NO_IDENTITY = "text (no identity)"
NO_IDENTITY = ("the file system gives no identity of a file, so a place is judged by the text of its real path alone, "
               "which does not begin with the project's")


class Inside(NamedTuple):
    """The answer (INSIDE or OUTSIDE), how it was found (BY_TEXT, BY_IDENTITY, BY_TEXT_NO_IDENTITY), the reason a
    person is told (NO_IDENTITY when the text alone decided for want of an identity; else None), and, inside, the
    place's POSIX path relative to the project's directory it was found under ("." for the project itself)"""
    answer: str
    by: str
    reason: Optional[str]
    rel: Optional[str]

    @property
    def inside(self) -> bool:
        return self.answer == INSIDE


class Project(NamedTuple):
    """A project's real path and its identity (None where the file system gives none), taken once"""
    real: str
    identity: Optional[Tuple[int, int]]


def project(root: Union[str, os.PathLike]) -> Project:
    """The project at root: its real path and identity. Raises OSError when it cannot be examined"""
    real = os.path.realpath(os.fspath(root))
    os.stat(real)
    return Project(real, _identity(real))


def is_project(place: Project, directory: str) -> Optional[str]:
    """How directory is the project's directory (BY_TEXT: the same text as its real path; BY_IDENTITY: the same device
    and inode), or None. A directory that cannot be examined is not"""
    if directory == place.real:
        return BY_TEXT
    if place.identity is not None and _identity(directory) == place.identity:
        return BY_IDENTITY
    return None


def within_text(top: str, path: str) -> bool:
    """Whether the text path is the text top or begins with it and a separator (no link followed, nothing examined):
    step 1 of contains, and the one text form for a caller that judges texts on purpose (mcp_roots on a root's text)"""
    return path == top or path.startswith(os.path.join(top, ""))


def _rel(real: str, directory: str) -> str:
    return os.path.relpath(real, directory).replace(os.sep, "/")


def contains(project_real: str, real: str) -> Inside:
    """Whether the real path real lies in the project whose real path is project_real (module docstring)"""
    if within_text(project_real, real):
        return Inside(INSIDE, BY_TEXT, None, _rel(real, project_real))
    place = project(project_real)
    if place.identity is None:
        return Inside(OUTSIDE, BY_TEXT_NO_IDENTITY, NO_IDENTITY, None)
    here = real
    while True:
        if is_project(place, here) is not None:
            return Inside(INSIDE, BY_IDENTITY, None, _rel(real, here))
        parent = os.path.dirname(here)
        if parent == here:
            return Inside(OUTSIDE, BY_IDENTITY, None, None)
        here = parent


def same_file(one: Union[str, os.PathLike], other: Union[str, os.PathLike]) -> bool:
    """Whether the two paths, links followed, are one file: by identity where the system gives one for both; else by
    the text of their real paths (a file that cannot be examined has no identity)"""
    first, second = _identity(os.fspath(one)), _identity(os.fspath(other))
    if first is not None and second is not None:
        return first == second
    return os.path.realpath(os.fspath(one)) == os.path.realpath(os.fspath(other))


def named_place(path: Union[str, os.PathLike]) -> Path:
    """The absolute place a person or a listing names: resolved (links followed, as Path.resolve), except a last
    component that is a symbolic link to something that is no directory (a file, or nothing), which stands under its
    own name in the directory it lies in. So a file that is a link belongs to the project where the link stands: its
    root and its rules are that place's, wherever it leads (N-99, K2 line 2). A directory a person names is the
    directory reached, as on main: its project root, its rules and check --base are those of the place it reaches
    (k2-1, the lead's ruling of 2026-12-22). The last component is a link exactly when the path resolves elsewhere
    than its resolved directory and its name; whether it reaches a directory is asked once, of the place reached"""
    given = Path(path)
    resolved = given.resolve()
    if given.name in ("", ".", ".."):
        return resolved
    standing = given.absolute().parent.resolve() / given.name
    if resolved == standing or path_is_dir(resolved):
        return resolved
    return standing
