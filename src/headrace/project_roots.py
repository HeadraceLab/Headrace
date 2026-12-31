"""
Project roots - the project root the command line uses for a path: the nearest directory with a project marker on the
way up, else the outermost one with a build file of another supported language, else a fallback with a note

Split out of cli_commands.py, which re-exports every name.
"""

import os
import sys
from pathlib import Path
from typing import Callable, Optional, Tuple

from .repository_files import FILE_KINDS, read_repository_file
from .result_notes import Cut
from .safe_io import path_is_dir, path_is_symlink
from .project_place import contains, named_place, same_file
from .unsearchable import CANNOT_TELL, PRESENT, here, presence, searchable
from .visible import visible
from .utils import refused_name


# Project root markers. A .headrace directory that holds only the cache does not count (otherwise a single
# run inside a subdirectory would hijack project root detection).
ROOT_MARKERS = (".headrace/rules.yaml", ".headrace/enforcement.json", ".git",
                "pyproject.toml", "setup.cfg", "setup.py", "package.json")
PROJECT_MARKERS = ROOT_MARKERS
# The rules files among ROOT_MARKERS: a directory that holds one is a project with rules of its own
RULES_MARKERS = (".headrace/rules.yaml", ".headrace/enforcement.json")
# A project root that lies below a directory whose rules file is not used (row C13-3; design K5, line L1: a file anyone
# can commit, an empty package.json, chooses the root and with it the rules) is said in every result (the designer's
# letter 10 (a) of 2026-12-22: "every result - text, JSON, SARIF and the MCP answers - carries a record naming the
# marker, the root it chose, and the rules file not used"): one record, result_notes.Cut of cause ROOT_ROLE and rule
# ROOT_BELOW_RULES, whose covers is the root, whose consequence names the rules file and, where a marker chose the
# root, whose source is that marker; decided by root_below_rules alone. The guard of a root holds what chose it
# (guard.Headrace.root_taken_from, told by the road that chose it) and asks root_below_rules once in each call, with
# the rules file it reads itself, so every result of that call names the record (core.CoreChecker.root_cuts); the
# command line also says it on standard error (ROOT_BELOW_RULES_NOTE). Paths are from the directory that holds the
# rules file. Not said where that file is the rules file in use all the same (--config or HEADRACE_CONFIG names it:
# the caller asks config_files.shared_file_path, the one place that decides it, and hands its answer in as
# rules_in_use)
ROOT_ROLE = "role"  # result_notes.CAUSES: a role a file is given that switches checks off (here, the project's rules)
ROOT_BELOW_RULES = "project root below a rules file"
ROOT_BELOW_RULES_WORDS = "makes {root} the project root"
ROOT_BELOW_RULES_CONSEQUENCE = "the rules file {rules} of the project above it is not used"
ROOT_BELOW_RULES_NOTE = "note: {by} {words}; {consequence}"
# What chose a root that no marker file chose, told by the road that chose it (the lead's ruling on N-223: the
# decider decides that a root lies below an unused rules file; what chose the root only its caller knows), and the
# words of such a record: no file is named as the chooser where no file chose
BY_GIT_TOP = "the top of its git repository"  # pre-commit and the hook (git rev-parse --show-toplevel)
BY_START = "the directory the MCP server was started in"
BY_ENV = "HEADRACE_PROJECT"
BY_CLIENT = "the MCP client's workspace root"
BY_API = "the path given to the Python API"  # Headrace(project_path), its default
BY_ARGUMENT = "the directory named on the command line"  # the commands that take a directory as the project
# A root chosen by a project marker it holds (the command line's root of a path, _marked_root_and_marker; a nested
# checkout's .git on the MCP server): the record names that marker as its source
BY_MARKER = "a project marker"
ROOT_TAKEN_WORDS = "the project root {root} was taken from {what}"
# The marker _marked_root_and_marker gives for the third tier, which is never below a rules file (the first tiers win)
FAMILY_TIER = "a build file of another language family"
# The build files of the other language families (follow-up item 14): a third tier, consulted only when no marker
# of ROOT_MARKERS lies anywhere on the way up, the outermost directory holding one winning (a nested CMakeLists.txt,
# crate Cargo.toml or module pom.xml never splits a project); a marker with "*" is a file-name glob, matched by one
# directory listing per ancestor; the R markers are those of the detection (source_walk.R_MARKER_FILES)
FAMILY_ROOT_MARKERS = ("Package.swift", "go.mod", "Cargo.toml", "composer.json", "*.csproj", "*.sln", "*.slnx",
                       "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts",
                       "CMakeLists.txt", "DESCRIPTION", "renv.lock", "*.Rproj", "_targets.R")
_EXACT_FAMILY_MARKERS = tuple(marker for marker in FAMILY_ROOT_MARKERS if "*" not in marker)
_GLOB_FAMILY_SUFFIXES = tuple(marker[1:] for marker in FAMILY_ROOT_MARKERS if marker.startswith("*"))


def _marked(directory: Path, marker: str) -> bool:
    """Whether the marker is in directory: there, or there for all one can tell (IT-2, H1: a .headrace that cannot be
    searched, or a symbolic link that leads nowhere or in a loop, still marks its directory, whose rules then cannot
    be loaded and say so); a directory that cannot itself be searched, and a name too long (utils.refused_name: its
    presence cannot be told since IT-3's round 2), hold no marker"""
    told = presence(directory / marker, directory).answer
    return told == PRESENT or (told == CANNOT_TELL and searchable(directory) and refused_name(directory, marker) is None)


def _is_dir(path: Path) -> bool:
    try:
        return path_is_dir(path)
    except (OSError, ValueError):
        return False


def _has_glob_marker(directory: Path) -> bool:
    """Whether the directory holds a file whose name ends in a glob marker's suffix (App.csproj), from one
    directory listing; a listing that fails counts as no marker"""
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.endswith(_GLOB_FAMILY_SUFFIXES) and entry.is_file():
                    return True
    except (OSError, ValueError):
        return False
    return False


def _has_strong_marker(directory: Path) -> bool:
    """Whether the directory holds one of ROOT_MARKERS (the first two tiers)"""
    return any(_marked(directory, marker) for marker in ROOT_MARKERS)


def _has_family_marker(directory: Path) -> bool:
    """Whether the directory holds one of FAMILY_ROOT_MARKERS (the third tier)"""
    return any(_marked(directory, marker) for marker in _EXACT_FAMILY_MARKERS) or _has_glob_marker(directory)


def _marked_root(target: Path) -> Optional[Path]:
    """The nearest directory with a marker, walking up from target (_marked_root_and_marker); None when there is none"""
    found = _marked_root_and_marker(target)
    return None if found is None else found[0]


def _marked_root_and_marker(target: Path) -> Optional[Tuple[Path, str]]:
    """(the project root, the marker that made it the root), walking up from target (resolved; for a file, from its
    directory): the nearest directory holding any of ROOT_MARKERS, with the first of them it holds, so a nested project
    is not swallowed by a distant ancestor that has rules.yaml. Only when none lies on the way up, the outermost
    directory holding one of FAMILY_ROOT_MARKERS (follow-up item 14), with FAMILY_TIER. None when there is none. A
    marker that cannot be probed (directory without permission, etc.) counts as absent."""
    start = target if _is_dir(target) else target.parent
    chain = (start, *start.parents)
    for directory in chain:
        marker = next((marker for marker in ROOT_MARKERS if _marked(directory, marker)), None)
        if marker is not None:
            return directory, marker
    for directory in reversed(chain):
        if _has_family_marker(directory):
            return directory, FAMILY_TIER
    return None


def _rules_above(root: Path) -> Optional[Tuple[Path, str]]:
    """(the nearest directory above root that holds a rules file, that file of RULES_MARKERS); None when none does"""
    for directory in root.parents:
        rules = next((marker for marker in RULES_MARKERS if _marked(directory, marker)), None)
        if rules is not None:
            return directory, rules
    return None


def root_below_rules(root: Path, marker: Optional[str] = None,
                     rules_in_use: Optional[Callable[[Path], Optional[str]]] = None, *,
                     taken_from: Optional[str] = None) -> Optional[Cut]:
    """The record of marker, a project marker that is no rules file, making root the project root below a directory
    whose rules file is therefore not used; None where there is none to make. The one place this is decided: the guard
    of the root asks it in each call (guard.Headrace, root_taken_from), and the command line's _project_root_noted for
    its note on standard error. marker: the marker that made root the root, by default the first of ROOT_MARKERS root
    holds (a rules file first, so a root with rules of its own gives none). rules_in_use(root): the shared rules file a
    configuration of root reads (the command's config_files.shared_file_path with its --config); where that is the
    file above, it is used and there is no record. taken_from: what chose root when no marker file did, as its road
    tells it (BY_GIT_TOP, BY_START, BY_ENV, BY_CLIENT, BY_API, BY_ARGUMENT; BY_MARKER is the marker form): the record then names it in its words, no file as its source,
    and a root that holds a rules file of its own has none (marker is not asked)"""
    taken_from = None if taken_from == BY_MARKER else taken_from
    if taken_from is not None:
        if any(_marked(root, name) for name in RULES_MARKERS):
            return None
    else:
        if marker is None:
            marker = next((name for name in ROOT_MARKERS if _marked(root, name)), None)
        if marker is None or marker in RULES_MARKERS or marker not in ROOT_MARKERS:
            return None
    above = _rules_above(root)
    if above is None:
        return None
    top, rules = above
    used = rules_in_use(root) if rules_in_use is not None else None
    if used is not None and same_file(used, top / rules):  # the one judge of one file (project_place)
        return None
    shown = root.relative_to(top).as_posix()
    consequence = ROOT_BELOW_RULES_CONSEQUENCE.format(rules=rules)
    if taken_from is not None:
        return Cut(ROOT_ROLE, ROOT_BELOW_RULES, ROOT_TAKEN_WORDS.format(root=shown, what=taken_from), consequence,
                   covers=shown)
    return Cut(ROOT_ROLE, ROOT_BELOW_RULES, ROOT_BELOW_RULES_WORDS.format(root=shown), consequence,
               source=f"{shown}/{marker}", covers=shown)


def _note_rules_above(root: Path, marker: str, rules_in_use: Optional[Callable[[Path], Optional[str]]] = None) -> None:
    """Say the record of root_below_rules, where there is one, on stderr (ROOT_BELOW_RULES_NOTE: the file that chose
    the root, the root, and the rules file left aside); the results of the call name it through the guard of the
    root (guard.Headrace.root_taken_from BY_MARKER)"""
    record = root_below_rules(root, marker, rules_in_use)
    if record is None:
        return
    print(visible(ROOT_BELOW_RULES_NOTE.format(by=record.source, words=record.words, consequence=record.consequence)),
          file=sys.stderr)


def nested_checkout(root: Path, directory: Path) -> Optional[Path]:
    """The linked worktree a directory lies in (ruling W30 of 2026-11-15, narrowed after the review of wave 2): the
    nearest directory from directory up to root, root excluded, that is a linked worktree of root's own repository
    (_is_linked_worktree), both resolved; None when directory is not below root, root has no repository, or no such
    worktree lies on the way. Any other .git entry (a submodule, a nested repository, an empty, broken or planted .git
    file) makes no root. A directory whose path below root passes through a Git or Headrace directory
    (_OWN_DIRECTORIES) is never one."""
    try:
        top = root.resolve()
        judged = contains(str(top), str(directory.resolve()))  # the one judgement of inside (K2)
    except (OSError, ValueError, RuntimeError):
        return None
    if not judged.inside:
        return None
    parts = Path(judged.rel).parts
    common = _git_common_dir(top) if parts else None
    if common is None:
        return None
    for level in range(len(parts), 0, -1):
        if any(part.casefold() in _OWN_DIRECTORIES for part in parts[:level]):
            continue
        candidate = top.joinpath(*parts[:level])
        if _is_linked_worktree(candidate, common):
            return candidate
    return None


# The directories inside which no nested checkout is taken: there the protected locations of the checkout around them
# (its Git directory, git~1 its Windows short name, its .headrace) stay what they are for safe_write
_OWN_DIRECTORIES = (".git", "git~1", ".headrace")
# The longest .git, commondir or gitdir file read; Git writes one short line
_POINTER_MAX_BYTES = FILE_KINDS["git_pointer"].cap


def _pointer(path: Path) -> Optional[str]:
    """The one line a regular file of Git's holds (a .git file, commondir, gitdir), stripped; None for a missing,
    unreadable, oversized, non-UTF-8, empty or multi-line file"""
    data = read_repository_file(None, path, FILE_KINDS["git_pointer"]).data  # the one reader: regular, at most the cap
    if data is None:
        return None
    try:
        text = data.decode("utf-8").strip()
    except ValueError:
        return None
    return text if text and "\n" not in text and "\0" not in text else None


def _named(base: Path, text: Optional[str]) -> Optional[Path]:
    """The directory a pointer names, relative to base, resolved (symbolic links followed); None when it names none"""
    if not text:
        return None
    try:
        return (base / text).resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def _gitdir(checkout: Path) -> Optional[Path]:
    """The directory a .git FILE of checkout names ("gitdir: <path>"); None for a .git directory or any other file"""
    if _is_dir(checkout / ".git"):  # the common case, never read (the one reader would record a directory)
        return None
    text = _pointer(checkout / ".git")
    return _named(checkout, text[len("gitdir:"):].strip()) if text and text.startswith("gitdir:") else None


def _git_common_dir(top: Path) -> Optional[Path]:
    """The common git directory of top's repository: top's .git directory, or, when top is itself a linked worktree,
    the directory its git directory's commondir file names; None otherwise"""
    git = top / ".git"
    if _is_dir(git) and not path_is_symlink(git):
        return git.resolve()
    named = _gitdir(top)
    return _named(named, _pointer(named / "commondir")) if named is not None else None


def _is_linked_worktree(candidate: Path, common: Path) -> bool:
    """Whether candidate is a linked worktree of the repository whose common git directory is common, proved by Git's
    two files: its .git file names a directory directly under common/worktrees, and that directory's gitdir file
    names candidate's .git file back"""
    named = _gitdir(candidate)
    if named is None or named.parent != common / "worktrees":
        return False
    back = _named(named, _pointer(named / "gitdir"))
    return back is not None and back == _named(candidate, ".git")


def _unmarked_root(target: Path) -> Path:
    """The project root when no marker is found: a directory (resolved) is its own root, so a run never reaches the
    siblings of the current directory or writes a cache there; a file uses the current directory when it lies below
    it, otherwise its containing directory, since a file outside the current directory cannot belong to it."""
    if _is_dir(target):
        return target
    current = here()  # None while the current directory cannot be found: the file is not below it
    if current is None:
        return target.parent
    cwd = Path(current).resolve()
    try:
        target.relative_to(cwd)
        return cwd
    except ValueError:
        return target.parent


def _find_project_root(path: Path) -> Path:
    """Locate the project root: the nearest directory with a marker (see _marked_root); with no marker found, a
    directory itself, and for a file the current directory when the file is inside it, otherwise the file's own
    directory (see _unmarked_root). A file that is a symbolic link is placed where the link stands (named_place)."""
    target = named_place(path)
    marked = _marked_root(target)
    return marked if marked is not None else _unmarked_root(target)


def _project_root_noted(path: Path, rules_in_use: Optional[Callable[[Path], Optional[str]]] = None) -> Path:
    """_find_project_root, saying on stderr which directory became the root when no marker was found (see
    _note_unmarked_root), and when a marker that is no rules file made a directory below a rules file the root (see
    _note_rules_above; rules_in_use: which rules file a root's configuration reads, the command's answer)"""
    target = named_place(path)
    found = _marked_root_and_marker(target)
    if found is None:
        root = _unmarked_root(target)
        _note_unmarked_root(root)
        return root
    _note_rules_above(*found, rules_in_use)  # a planted marker that takes the root away from the rules above it (row C13-3)
    return found[0]


def _note_unmarked_root(root: Path) -> None:
    """Say on stderr which directory became the project root when no marker was found"""
    current = here()
    if current is not None and root == Path(current).resolve():
        print("note: no project marker found; using the current directory as the project root", file=sys.stderr)
    else:
        print(visible(f"note: no project marker found; using {root} as the project root"), file=sys.stderr)
