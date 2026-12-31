"""
Git state - the locations the enforcement layer protects: the Git directory, every config file Git reads, the hooks
directories, and the comparison forms of project-relative paths

One git query collects them (_collect_git_state); the result is cached until the files it depends on change. Where git
is there, or a repository stands or is named, and git cannot answer, what it would protect is not known: the result says so
(GitUnanswered), and no write is allowed on it (the designer's answers of 2026-12-22 and 2026-12-26). Split out
of enforcement.py, which re-exports every name.
"""

import functools
import os
import subprocess
from pathlib import Path
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Tuple
from dataclasses import dataclass

from . import children
from .git_runs import CUT_SHORT, git_answer, git_line, list_cap, no_git, no_repository, not_given, whole_list
from .project_place import contains
from .safe_io import _identity, path_is_dir  # the one identity function, in safe_io since w79
# The comparison form of a path component and the Git directory's names live in safe_io (foundation), where the rules
# key baseline reads them too (baseline.baseline_path, line R-B of 2026-12-12)
from .safe_io import _component_key, _strip_format_chars
from .unsearchable import (ABSENT, CANNOT_TELL, NAMED, Repository, across_file_systems, git_closed, nearest_git, presence,
                           repository_at)
from .utils import PathOutsideProject, error_reason, name_key
from .git_config import _read_small_file, _scan_git_configs, _listed_config, _unique


GIT_AREA = "git"
GUARD_AREA = "guard"
CONFIG_AREA = "config"


# Environment variables that affect which repository git finds and which configuration it reads: a change
# invalidates the cached git results
_GIT_ENV_NAMES = ("HOME", "XDG_CONFIG_HOME", "PATH", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")


def _keys(parts: Iterable[str]) -> Tuple[str, ...]:
    return tuple(_component_key(part) for part in parts)


def _is_hidden(name: str) -> bool:
    """A file or directory name starting with . (format characters removed first, compared by name_key); . and .. are
    not names"""
    return name not in (".", "..") and name_key(_strip_format_chars(name)).startswith(".")


def _rel_parts(path: Path, bases: Iterable[Path]) -> Optional[Tuple[str, ...]]:
    """Components of path relative to the first directory in bases that contains it; None when none of them does"""
    for base in bases:
        try:
            return path.relative_to(base).parts
        except ValueError:
            continue
    return None


def _lexical_parts(root_abs: Path, root_real: Path, requested: str) -> Optional[Tuple[str, ...]]:
    """Literal in-project components of the path the caller gave: . and .. are normalized, symlinks are not resolved.

    When an absolute path is given through an alias of the project root (a link outside the project pointing into
    it), the components are counted from the in-project location the alias resolves to.
    """
    candidate = Path(requested)
    if not candidate.is_absolute():
        candidate = root_abs / candidate
    normalized = Path(os.path.normpath(str(candidate)))
    parts = _rel_parts(normalized, (root_abs, root_real))
    if parts is not None:
        return parts
    anchors = normalized.parts
    for i in range(1, len(anchors)):
        try:
            resolved = Path(*anchors[:i]).resolve()
        except (OSError, RuntimeError):
            return None
        inner = _rel_parts(resolved, (root_real,))
        if inner is not None:
            return inner + tuple(anchors[i:])
    return None


def _raw_parts(requested: str) -> Tuple[str, ...]:
    """All components of the relative path the caller gave, before normalization (including those before ..); empty
    for an absolute path"""
    if Path(requested).is_absolute():
        return ()
    text = requested
    for sep in (os.sep, os.altsep):
        if sep and sep != "/":
            text = text.replace(sep, "/")
    return tuple(part for part in text.split("/") if part not in ("", ".", ".."))


PLACES_CUT_SHORT = "git's answer on where the repository lies is cut short"
PLACES_MORE_LINES = "git's answer on where the repository lies holds more lines than were asked for"
NEARER_NOT_TOLD = "it cannot be told whether a nearer .git stands ({reason})"
NOT_READ = "{place} cannot be read ({reason})"
# The ways out where git did not answer, one for each state, each before what is to be done again (", then write it again";
# the hooks commands: ", then run the command again"). way_out: git says "not a git repository" (unsearchable.repository_at)
# No message advises to remove a .git: it may be intact (the designer, 2026-12-27)
MEND_OR_MOVE = "mend {place}, which git cannot use, or move it away"
UNSET = "correct or unset {names} in the environment"
UNSET_OR_MEND = UNSET + "; if {place} itself cannot be used, mend it or move it away"
# A .git that this user may not look into (the designer's Y3 of 2026-12-27)
OPEN = "make {place} one that can be looked into"
UNSET_AND_OPEN = UNSET + "; " + OPEN
LOOK_UP = "make the directories above the project ones that can be looked into"
# _way: every other failure. By the line of git that the message shows (git_runs.git_line), where a sign tells it
MEND_PROGRAM = "mend the git program on PATH"
_NEWER = "use a git that knows this repository's format"
_SIGNS = (
    (("fatal: detected dubious ownership",),
     "if you trust the repository, add the repository's top to git's setting safe.directory"),
    (("fatal: Expected git repo version",), _NEWER),
    (("fatal: unknown repository extension found:", "fatal: unknown repository extensions found:"),
     f"{_NEWER}, or correct the extension named in its configuration"),
    (("xcrun: error:",), "make Apple's developer tools available (xcode-select, DEVELOPER_DIR)"),
    (("fatal: bad config", "fatal: invalid gitfile format"), "mend what git names"))  # a line that names a file to correct
SEE_LINE = "see git's own line"
SEE_WHY = "see why git does not answer"
SEE_ANSWER = "see git's answer to the same question yourself"
RENAME = "a directory name that holds a line break can give such an answer; if so, rename that directory"
# The variables that name a repository, or a part of one, for git
_NAMING = ("GIT_DIR", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")


class GitUnanswered(NamedTuple):
    """git is there, or a repository stands or is named, and git did not say which files it runs or reads: why, and the
    way out. git's own line is quoted as git gave it; the words of Headrace hold no absolute path"""
    reason: str
    way: str

    def refusal(self, shown: str) -> str:
        return (f"refusing to write {shown}: git cannot say which files it runs or reads here, and this could be one of "
                f"them: {self.reason}; {self.way}, then write it again")


def _run_git(root: Path, *args: str) -> bytes:
    """git's whole answer to a read-only question asked in the project; raises OSError where it was not started
    and GitFailed for every other end"""
    return git_answer(list(args), root, seconds=children.default("git state time"), cap=list_cap())


def _way(error: Exception) -> str:
    """The way out of a failure of git, but for its "not a git repository" (way_out): it fits what the message shows"""
    if isinstance(error, OSError):
        return MEND_PROGRAM
    if not isinstance(error, subprocess.CalledProcessError):  # git answered, and the answer is not whole
        return RENAME if str(error) == PLACES_MORE_LINES else SEE_ANSWER
    line = git_line(error)
    if line is None:
        return SEE_WHY
    return next((way for begins, way in _SIGNS if line.startswith(begins)), SEE_LINE)


def _unanswered(error: Exception, way: str = "") -> GitUnanswered:
    """The words of a failure of git; way: the way out where the caller knows it"""
    return GitUnanswered(not_given(error), way or _way(error))


def way_out(repository: Repository, shown: Callable[[str], str] = str) -> str:
    """The way out where git says "not a git repository" and one is not absent. A variable that names a part of a repository
    may be wrong, or the .git damaged, and nothing tells the two apart: the variable stands first. A .git that this user
    may not look into (repository.closed) has words of its own. With GIT_DIR git looks for no .git, so the variables alone are
    named, every one set. shown: the words for the place of a .git, given from the directory asked about (as it is for
    safe_write)"""
    names = " and ".join(name for name in _NAMING if name in os.environ)
    if repository.answer == NAMED:
        return UNSET.format(names=names)
    if repository.answer == CANNOT_TELL:
        return LOOK_UP
    if repository.closed:
        way = UNSET_AND_OPEN if names else OPEN
    else:
        way = UNSET_OR_MEND if names else MEND_OR_MOVE
    return way.format(names=names, place=shown(repository.place))


def _absent_or_unanswered(error: Exception, root: Path) -> Optional[GitUnanswered]:
    """What the failure of git's first question means: None where there is no git program, or no repository (git says so,
    and unsearchable.repository_at confirms it); GitUnanswered for everything else"""
    if no_git(error):
        return None
    if not isinstance(error, subprocess.CalledProcessError) or not no_repository(error):
        return _unanswered(error)
    repository = repository_at(root)
    return None if repository.answer == ABSENT else _unanswered(error, way_out(repository))


def passed_over(root: Path, used: Path, ask: Callable[..., bytes],
                shown: Callable[[str], str] = str) -> Optional[GitUnanswered]:
    """git answered, for the repository at used: whether a nearer .git stands that git cannot use and passed over (what that
    one would protect is not known). It is asked of git in one more question, only where the nearest .git is not the one
    used, and not where git found the one used before it came to that .git: git takes each directory on the way up for a
    repository itself (a bare one) before it goes on. Where the search for it meets an error, the project's own .git is the one asked about, and without one it cannot be
    told. ask(*args): git's whole answer to a question in root; what it raises is raised, but for git's "no" (status 128).
    shown: as in way_out"""
    try:
        place = nearest_git(root, across_file_systems())
    except (OSError, ValueError) as error:
        if presence(root / ".git", root).answer == ABSENT:
            return GitUnanswered(NEARER_NOT_TOLD.format(reason=error_reason(error)), LOOK_UP)
        place = ".git"
    if place is None:
        return None
    nearest, repository = root / place, _identity(used)
    pointer = _gitdir_from_file(nearest)  # one that cannot be read is asked of git like every other
    here = Path(os.path.realpath(root))
    before = [here, *here.parents][:place.count("../")]  # from root up, strictly below the directory that holds nearest
    if repository is not None and repository in (_identity(nearest), _identity(pointer.target) if pointer.target else None,
                                                 *map(_identity, before)):
        return None
    try:
        ask("rev-parse", "--resolve-git-dir", place)
    except subprocess.CalledProcessError as error:
        if error.returncode != 128:
            raise
        return _unanswered(error, (OPEN if git_closed(root, place) else MEND_OR_MOVE).format(place=shown(place)))
    return _cannot_be_read(place, pointer.untold, shown) if pointer.untold else None


def _cannot_be_read(place: str, reason: str, shown: Callable[[str], str] = str) -> GitUnanswered:
    """The .git at place cannot be read (Pointer.untold): what it protects is not known, whatever git said. It may
    be intact, whatever the cause"""
    return GitUnanswered(NOT_READ.format(place=shown(place), reason=reason), OPEN.format(place=shown(place)))


def _entries(directory: Path) -> List[Path]:
    """All entries of a directory (not followed, not recursive); an empty list when it cannot be read"""
    try:
        with os.scandir(directory) as it:
            return [Path(entry.path) for entry in it]
    except OSError:
        return []


class Pointer(NamedTuple):
    """The answer of _gitdir_from_file: the directory a .git file points to (None where the .git is no such file), or untold:
    why the .git cannot be read, which is neither of the two (a link to a place below a closed directory, a file closed to
    this user)"""
    target: Optional[Path] = None
    untold: str = ""


def _gitdir_from_file(dot_git: Path) -> Pointer:
    """When .git is a file (a gitdir: pointer, for a worktree or --separate-git-dir), the directory it points to. A .git that
    cannot be read is said as that: a caller that goes on without its target refuses the write"""
    unread: List[str] = []
    try:
        text = _read_small_file(dot_git, unread) if not path_is_dir(dot_git) else None
    except OSError as error:
        return Pointer(untold=error_reason(error))
    if unread:
        return Pointer(untold=unread[0])
    lines = text.splitlines() if text else []
    first = lines[0].strip() if lines else ""
    if not first.startswith("gitdir:"):
        return Pointer()
    target = Path(first[len("gitdir:"):].strip())
    return Pointer(target if target.is_absolute() else dot_git.parent / target)


def _stat_key(func: Callable, path: Path) -> Optional[Tuple[int, int, int, int, int]]:
    try:
        st = func(str(path))
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size, st.st_mode)


def _signature(paths: Iterable[Path]) -> Tuple:
    """Current state of these paths (device, inode, modification time, size, and type of the path itself and of its
    link target)"""
    return tuple((_stat_key(os.lstat, path), _stat_key(os.stat, path)) for path in paths)


def _git_env_key() -> Tuple[Tuple[str, str], ...]:
    return tuple(sorted((k, v) for k, v in os.environ.items() if k.startswith("GIT_") or k in _GIT_ENV_NAMES))


def _global_config_candidates() -> List[Path]:
    """Possible locations of the user-level git config: one created later also invalidates the cache"""
    candidates = [Path(os.path.expanduser("~/.gitconfig"))]
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    candidates.append(Path(xdg) / "git" / "config")
    explicit = os.environ.get("GIT_CONFIG_GLOBAL")
    if explicit and explicit != os.devnull:
        candidates.append(Path(explicit))
    return candidates


class _Protected:
    """Protected locations: comparison forms of the project-relative components (literal and resolved) and the file
    identities of existing locations, each tagged with its area"""

    def __init__(self, root_abs: Path, root_real: Path):
        self._bases = (root_abs, root_real)
        self.areas: List[Tuple[Tuple[str, ...], str]] = []
        self.identities: Dict[Tuple[int, int], str] = {}
        # Set where git did not say what it runs or reads: the locations here are then not all of them
        self.unanswered: Optional[GitUnanswered] = None

    def add(self, path: Path, area: str) -> None:
        absolute = Path(os.path.abspath(str(path)))
        forms = [absolute]
        try:
            forms.append(absolute.resolve())
        except (OSError, RuntimeError):
            pass
        for form in forms:
            parts = _rel_parts(form, self._bases)
            if parts is not None:
                self.areas.append((_keys(parts), area))
        identity = _identity(absolute)
        if identity is not None:
            self.identities.setdefault(identity, area)

    def extend(self, other: "_Protected") -> None:
        self.areas.extend(other.areas)
        self.unanswered = self.unanswered or other.unanswered
        for identity, area in other.identities.items():
            self.identities.setdefault(identity, area)


@dataclass
class _GitState:
    """The result of one git query and the information needed to tell whether it is stale (never a query that failed)"""
    key: Tuple
    created: float
    watched: List[Path]
    signature: Tuple
    protected: _Protected


def _collect_git_state(root_abs: Path, root_real: Path) -> Tuple[_Protected, List[Path]]:
    """Git-related protected locations, and the paths that decide when this result becomes stale.

    - The repository directory, common directory, and hooks directory git actually uses (including core.hooksPath);
      the project's .git alone when there is no git program or no repository. Where git is there, or a repository
      stands or is named, and git cannot answer, the result says so (_Protected.unanswered);
    - Every entry in these directories (and its resolved location, e.g. the target of
      hooks/pre-commit -> ../../tools/hooks/pre-commit);
    - The config files git reads, and the files pulled in via include / includeIf in any config file (whether or not
      the condition holds or the file exists);
    - Any core.hooksPath written in these config files (whether or not it takes effect).
    """
    protected = _Protected(root_abs, root_real)
    # The repository, common and hooks directories git reports, and the project's .git
    dot_git, git_dirs, hooks_dirs, answered, protected.unanswered = _git_directories(root_abs, root_real)
    # The config files git reads and the files they include, with every core.hooksPath written in them
    config_files, includes, hooks_values, failure = _git_config_files(root_real, git_dirs, answered)
    protected.unanswered = protected.unanswered or failure

    # A relative core.hooksPath is relative to the top of the working tree: the project root, and the parent of
    # any repository directory named .git
    tops = _unique([root_real] + [d.parent for d in git_dirs if name_key(d.name) == ".git"])
    for value in hooks_values:
        path = Path(os.path.expanduser(value))
        hooks_dirs.extend([path] if path.is_absolute() else [top / path for top in tops])
    hooks_dirs = _unique(hooks_dirs + [d / "hooks" for d in git_dirs])

    # A directory that only a .git file names, git recognizing no repository there (not answered), and that holds the
    # project (a .git file gitdir: .. or /) protects nothing inside the project: neither it nor its entries (one of
    # which is the project, or holds it) are areas (12-6; the walk of identities in enforcement_policy would otherwise
    # meet it above every target). A Git directory git itself reports stays protected wherever the project lies in it (a
    # project inside .git/info is refused, tests/test_review3_r3_security_bypass.py). What a hooks directory protects is
    # what git can run, the files directly in it, and a directory is never run as a hook: a hooks directory that holds
    # the project (core.hooksPath ..) protects its direct entries, not the directory itself and not the entry that is
    # the project or holds it, so not the project's tree (N-85, the lead's ruling of 2026-12-20); one that is the
    # project's root or lies inside it stays protected as before
    for directory in git_dirs:
        if not answered and _holds_project(directory, root_real):
            continue
        _add_with_entries(protected, directory, root_real, holds=False)
    for directory in hooks_dirs:
        _add_with_entries(protected, directory, root_real, holds=_holds_project(directory, root_real))
    for path in config_files + includes:
        protected.add(path, GIT_AREA)

    watched = [dot_git] + git_dirs + [d / "HEAD" for d in git_dirs]
    watched = _unique(watched + hooks_dirs + config_files + includes + _global_config_candidates())
    return protected, watched


def _add_with_entries(protected: "_Protected", directory: Path, root_real: Path, holds: bool) -> None:
    """directory and its entries as Git areas; holds (directory holds the project): its entries alone, without the one
    that is the project or holds it"""
    if not holds:
        protected.add(directory, GIT_AREA)
    for entry in _entries(directory):
        if not (holds and _holds_project(entry, root_real, itself=True)):
            protected.add(entry, GIT_AREA)


def _holds_project(path: Path, root_real: Path, itself: bool = False) -> bool:
    """Whether path, its links followed, holds the project above it (itself: or is the project), as project_place
    judges a place; a place that cannot be examined does not"""
    try:
        judged = contains(os.path.realpath(path), os.path.realpath(root_real))
    except (OSError, ValueError):
        return False
    return judged.inside and (itself or judged.rel != ".")


def _git_directories(root_abs: Path, root_real: Path) -> Tuple[Path, List[Path], List[Path], bool,
                                                               Optional[GitUnanswered]]:
    """_collect_git_state's directories: the project's .git, the repository directories (git's, then .git and the
    directory a .git file points to), the hooks directory git reports, whether git answered (not outside a repository or
    without git), and why it did not say what it runs or reads, where git or a repository is there. The three lines of
    git's answer are taken with their blanks, since one may begin or end a directory's name"""
    dot_git = root_abs / ".git"
    git_dirs: List[Path] = []
    hooks_dirs: List[Path] = []
    unanswered = None
    try:
        out = _run_git(root_real, "rev-parse", "--git-dir", "--git-common-dir", "--git-path", "hooks")
        lines = os.fsdecode(out).split("\n")
        if len(lines) > 4 and not lines[-1]:
            raise ValueError(PLACES_MORE_LINES)  # which of them is which cannot be told
        if len(lines) != 4 or lines[3] or not all(lines[:3]):
            raise ValueError(PLACES_CUT_SHORT)
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        unanswered = _absent_or_unanswered(error, root_real)
    else:
        git_dirs, hooks_dirs = [root_real / line for line in lines[:2]], [root_real / lines[2]]
        try:
            unanswered = passed_over(root_real, git_dirs[0], functools.partial(_run_git, root_real))
        except (OSError, subprocess.CalledProcessError) as error:
            unanswered = _unanswered(error)
    answered = bool(git_dirs)
    if os.path.lexists(dot_git):
        git_dirs.append(dot_git)
        pointer = _gitdir_from_file(dot_git)
        if pointer.target is not None:
            git_dirs.append(pointer.target)
        if pointer.untold:  # refused also where git, or no git program, gave no reason to
            unanswered = unanswered or _cannot_be_read(".git", pointer.untold)
    git_dirs = _unique(git_dirs)
    return dot_git, git_dirs, hooks_dirs, answered, unanswered


def _git_config_files(root_real: Path, git_dirs: List[Path], answered: bool) -> Tuple[
        List[Path], List[Path], List[str], Optional[GitUnanswered]]:
    """_collect_git_state's config files: those of the repository directories and those git lists, the files pulled
    in via include / includeIf, the core.hooksPath values written in any of them, and why git did not list them, where it
    was asked and did not"""
    config_files = [d / name for d in git_dirs for name in ("config", "config.worktree")]
    listed_includes: List[Path] = []
    unanswered = None
    # List config origins only when git recognizes the repository (outside a repository git does not read the
    # project's config either)
    if answered:
        try:
            listing = whole_list(_run_git(root_real, "config", "--list", "--show-origin", "-z"), "configuration")
            if listing.count(b"\0") % 2:  # an origin without its setting
                raise ValueError(CUT_SHORT.format(what="configuration"))
            origins, listed_includes = _listed_config(os.fsdecode(listing), root_real)
            config_files += origins
        except (OSError, subprocess.CalledProcessError, ValueError) as error:
            unanswered = _unanswered(error)
    config_files = _unique(config_files)
    includes, hooks_values = _scan_git_configs(config_files + listed_includes)
    includes = _unique(listed_includes + includes)
    return config_files, includes, hooks_values, unanswered


def _describe_write_error(error: Exception) -> str:
    """Why a write failed, without absolute paths"""
    if isinstance(error, UnicodeError):
        start = getattr(error, "start", None)
        where = f" at character {start + 1}" if isinstance(start, int) else ""
        return f"content contains characters that cannot be encoded as UTF-8{where}"
    if isinstance(error, OSError) and not isinstance(error, PathOutsideProject):
        return error.strerror or error.__class__.__name__
    return str(error)
