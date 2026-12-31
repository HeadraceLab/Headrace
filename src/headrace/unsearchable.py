"""The sentence for a file that cannot be read because a directory on its way cannot be searched (item 1 of stream
tail-5: a `.headrace` directory at mode 0 or 0o644 stopped every command that reads a file under it with "internal
error (PermissionError)" and the MCP server with a traceback). Used where such an error ends a command or the
server's start; it changes no outcome, only the words."""
import os
from pathlib import Path
from typing import NamedTuple, Optional, Tuple

from .utils import REFUSED_NAME_ERRNOS, error_reason
from .source_links import leads_nowhere

# The three answers to "is it there" (IT-1 of the queue, invariant C of stream three-files): yes, no, and cannot tell
PRESENT, ABSENT, CANNOT_TELL = "there", "absent", "cannot tell"


class Presence(NamedTuple):
    """The answer to "is it there": PRESENT, ABSENT or CANNOT_TELL, with the reason of CANNOT_TELL (a sentence that
    names what cannot be searched or found)"""
    answer: str
    reason: Optional[str] = None
    denied: bool = False  # CANNOT_TELL for want of a permission: the CannotTell raised is a PermissionError too


def presence(path, base=None, follow: bool = False) -> Presence:
    """Whether path is there, the one function every reader that answers a person asks. It answers one of two
    questions (the lead's ruling of 2026-12-05 on IT-3's round 2):

    - "is there an entry by this name" (follow False, the default: the walk, the listings, the markers, the writers
      and every other caller): PRESENT when it exists or is a symbolic link (also one that leads nowhere, to itself or
      in a loop: the link is an entry that is there, the designer's reading 8); ABSENT when the system says nothing is
      there (also a name it refuses or longer than a name it takes, or under a file); CANNOT_TELL when it cannot be
      looked up: a directory on its way
      cannot be searched (the reason names it, relative to base, else the current directory: unsearchable_directory), or
      is a symbolic link that leads nowhere or in a loop (the ruling of 2026-12-02; the rule of 2026-12-05 makes it
      "not there", a change the lead rules on from IT-3's table of callers), the whole path is longer than the system
      takes while each name fits (REFUSED_NAME_ERRNOS: the system's reason; the review's H1 of IT-3), the path is
      relative and the current directory is gone, or the look fails for another cause (EIO, ESTALE ...: design K1,
      row 12-5);
    - "is there something to read at this path" (follow True: what a reader of a file asks; the external graph's
      readers, graph_json.graph_place): a symbolic link answers for what it leads to, so a link that leads nowhere or
      in a loop, the path itself or a directory on its way, is ABSENT (nothing can be behind it, the rule of
      2026-12-05); no search permission, a name too long and a look that fails are CANNOT_TELL as above.

    Built on safe_io, whose answers are the same on every Python version; it never raises"""
    from .safe_io import path_exists, path_is_symlink
    gone = _current_directory_gone(path)
    if gone is not None:
        return gone
    try:
        if path_exists(path) or (not follow and path_is_symlink(path)):
            return Presence(PRESENT)
        return _refused(None, None, path, base, follow=follow)
    except (OSError, ValueError) as e:
        return _refused(e, unsearchable_directory(e, base) if isinstance(e, PermissionError) else None, path, base,
                        follow=follow)


def searchable(directory) -> bool:
    """Whether the names in directory can be looked up (search permission; a project marker below it then has an
    answer that is about the marker's own way, IT-2): never raises"""
    try:
        os.stat(os.path.join(directory, os.curdir))
        return True
    except (OSError, ValueError):
        return False


def directory_presence(path, base=None) -> Tuple[str, bool]:
    """presence's answer for path and whether it is a directory there (False unless PRESENT; a link to one counts).
    Each reader takes its own stricter side of CANNOT_TELL: the second opinion's floor closes such a path as a
    directory; rules check's reading of what its command loads keeps it a file (the lead's ruling of 2026-12-02)"""
    told = presence(path, base).answer
    return told, told == PRESENT and os.path.isdir(path)


def here() -> Optional[str]:
    """The current directory, None when it cannot be found (it was removed after the start of the process): the one
    place every reader asks "where am I" (IT-1, the grid's cells G-4); gone_sentence says why"""
    return _where()[0]


def gone_sentence() -> Optional[str]:
    """"the current directory cannot be found (<reason>)" while it cannot be found, None while it can"""
    return _where()[1]


def here_or_refused() -> str:
    """here(), or CannotTell(gone_sentence()) raised: a reader that cannot go on without the current directory"""
    found, gone = _where()
    if found is None:
        raise CannotTell(gone)
    return found


def _where() -> Tuple[Optional[str], Optional[str]]:
    try:
        return os.getcwd(), None
    except OSError as e:
        return None, f"the current directory cannot be found ({error_reason(e)})"


class CannotTell(OSError):
    """A state the program cannot go on in, its text the one sentence that names it: a command stops with it and exit
    2 (cli.main, through error_words), an MCP tool answers it as its error (stated). An OSError (the state of the file
    system), so a caller's `except OSError` catches it as it caught main's PermissionError; its strerror is the
    sentence, so error_reason says it whole"""

    def __init__(self, sentence: str):
        super().__init__(sentence)
        self.strerror = sentence


class CannotTellPermission(CannotTell, PermissionError):
    """A CannotTell whose cause is a permission (a directory that cannot be listed or searched): a PermissionError too,
    so a caller's `except PermissionError` catches it as it caught the system's error before (the designer's
    correction to reading 6 of 2026-12-04, his rule 4); a link that leads nowhere or in a loop is a CannotTell alone"""


def cannot_tell_error(sentence: str, told) -> CannotTell:
    """The CannotTell of sentence for the state told (a Presence or Listing): a CannotTellPermission where its cause is
    a permission (told.denied); the one choice of the class, for every place that raises it"""
    return (CannotTellPermission if getattr(told, "denied", False) else CannotTell)(sentence)


def _current_directory_gone(path) -> Optional[Presence]:
    """CANNOT_TELL for a relative path while the current directory is gone, None otherwise"""
    if os.path.isabs(os.fspath(path)):
        return None
    gone = gone_sentence()
    return None if gone is None else Presence(CANNOT_TELL, gone)


def _refused(error: Optional[BaseException], reason: Optional[str], path, base, itself: bool = False,
             follow: bool = False) -> Presence:
    """The one table of a look that found nothing or was refused (presence and listing): no permission and a whole
    path longer than the system takes (each name fitting) are CANNOT_TELL with reason (else the system's); a
    directory on the way (itself too for a listing) that is a symbolic link leading nowhere or in a loop is
    CANNOT_TELL, naming it (the lead's ruling of 2026-12-02 06:10: what it may hold cannot be told), unless follow
    (presence's second question: nothing can be behind such a link, so it is not there); a look that failed for any
    other cause (EIO, ESTALE, ETIMEDOUT ...: _look_failed) is CANNOT_TELL, with reason or "<path> cannot be looked up
    (<the system's reason>)" (design K1, line A2, row 12-5); anything else (nothing is there: the errnos safe_io
    counts as absent) is ABSENT, as os.path.lexists answers"""
    if isinstance(error, PermissionError):
        return Presence(CANNOT_TELL, reason or error_reason(error), True)
    if getattr(error, "errno", None) in REFUSED_NAME_ERRNOS and not _name_refused(path):  # the whole path too long
        return Presence(CANNOT_TELL, reason or error_reason(error))
    if _look_failed(error):  # the look failed, which says nothing of what is there
        return Presence(CANNOT_TELL, reason or _not_looked_up(path, base, error))
    if follow:
        return Presence(ABSENT)
    dead = _dead_link_on_way(path, base, itself)
    return Presence(CANNOT_TELL, dead) if dead is not None else Presence(ABSENT)


def _look_failed(error: Optional[BaseException]) -> bool:
    """Whether a look was refused by a failure that says nothing of what is there: an OSError whose errno is none of
    those safe_io counts as "nothing is there" (_ABSENT_ERRNOS, _ABSENT_WINERRORS: the one table of it) and no refused
    name (REFUSED_NAME_ERRNOS, which _refused decides before)"""
    from .safe_io import _ABSENT_ERRNOS, _ABSENT_WINERRORS
    if not isinstance(error, OSError) or error.errno in REFUSED_NAME_ERRNOS:
        return False
    return error.errno not in _ABSENT_ERRNOS and getattr(error, "winerror", None) not in _ABSENT_WINERRORS


def _not_looked_up(path, base, error: OSError) -> str:
    """"<path> cannot be looked up (<the system's reason>)", the path relative to base (else the current directory)
    when it lies below it"""
    try:
        shown = _shown(Path(os.path.abspath(os.fspath(path))),
                       Path(os.path.abspath(here_or_refused() if base is None else base)))
    except (OSError, ValueError):
        shown = os.fspath(path)
    return f"{shown} cannot be looked up ({error_reason(error)})"


def too_long(path) -> bool:
    """Whether the system refuses path for its length (REFUSED_NAME_ERRNOS): a path a person or a writer names is then
    the caller's refused name (the designer's Q12), not a state; it never raises"""
    try:
        os.lstat(path)
    except OSError as error:
        return error.errno in REFUSED_NAME_ERRNOS
    except ValueError:
        pass
    return False


def _name_refused(path) -> bool:
    """Whether a name of path is longer than a name the system takes (nothing can be there by that name, AZL-34),
    where a path too long as a whole may lead to a file a shorter path reaches (what is there cannot be told)"""
    try:
        longest = os.pathconf(os.sep, "PC_NAME_MAX")
    except (OSError, ValueError, AttributeError):
        longest = 255
    return any(len(os.fsencode(name)) > longest for name in Path(os.fspath(path)).parts)


def _dead_link_on_way(path, base, itself: bool) -> Optional[str]:
    """"the directory <dir> is a symbolic link that leads nowhere (<reason>)" for the nearest directory on path's way
    (path itself when itself) that is a link the system cannot follow, None when there is none"""
    import stat as stat_module
    try:
        start = Path(os.path.abspath(os.fspath(path)))
        root = Path(os.path.abspath(here_or_refused() if base is None else base))
    except (OSError, ValueError, CannotTell):
        return None
    for place in ([start] if itself else []) + list(start.parents):
        try:
            if not stat_module.S_ISLNK(os.lstat(place).st_mode):
                continue
            os.stat(place)
        except (OSError, ValueError) as e:
            if isinstance(e, OSError) and getattr(e, "filename", None) is not None and os.path.lexists(place):
                return f"the directory {_shown(place, root)} is {leads_nowhere(error_reason(e))}"
    return None


class Listing(NamedTuple):
    """The answer to "can this directory be listed": PRESENT (names: what it lists), ABSENT, or CANNOT_TELL (reason)"""
    answer: str
    reason: Optional[str] = None
    names: tuple = ()
    denied: bool = False  # CANNOT_TELL for want of a permission (Presence.denied)


def listing(directory, base=None) -> Listing:
    """Whether a directory can be listed, the one function every reader of a listing asks (the rules files' family
    files, an MCP session's retry: the second look's L1): its names, or ABSENT / CANNOT_TELL by presence's table
    (_refused), the reason "the directory <dir> cannot be listed (<reason>)" named relative to base when inside it"""
    path = directory or os.curdir
    gone = _current_directory_gone(path)
    if gone is not None:
        return Listing(gone.answer, gone.reason)
    try:
        with os.scandir(path) as entries:
            return Listing(PRESENT, None, tuple(entry.name for entry in entries))
    except (OSError, ValueError) as e:
        told = _refused(e, _unlisted(path, base, e) if isinstance(e, OSError) else None, path, base, itself=True)
        return Listing(told.answer, told.reason, (), told.denied)


def _unlisted(directory, base, error: OSError) -> str:
    try:
        shown = os.path.relpath(os.path.abspath(directory), os.path.abspath(base if base is not None else os.curdir))
    except (OSError, ValueError):
        shown = str(directory)
    shown = str(directory) if shown == ".." or shown.startswith(".." + os.sep) else shown.replace(os.sep, "/")
    return f"the directory {shown} cannot be listed ({error_reason(error)})"


def _shown(path: Path, base: Path) -> str:
    """path relative to base (POSIX form) when it lies below it, else as it is"""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def untold_line(path_arg: str) -> Optional[str]:
    """The command line's error line for a path a person names whose contents cannot be told (untold), None
    otherwise"""
    reason = untold(path_arg)
    return None if reason is None else access_line(path_arg, reason)


def untold(path, base=None) -> Optional[str]:
    """The state's sentence of a path a person names whose contents cannot be told, None when it can be used or is
    simply not there (IT-2: one answer for the three ways, the path itself included): presence's CANNOT_TELL (a
    directory on its way); the path itself a symbolic link that leads nowhere or in a loop; a directory that cannot be
    listed (listing)"""
    told = untold_state(path, base)
    return None if told is None else told.reason


def untold_state(path, base=None, told: Optional[Presence] = None):
    """untold's state, a Presence or Listing whose answer is CANNOT_TELL (with its reason and whether a permission is
    its cause), None where untold says None (also a path the system refuses for its length: a person named it, and
    the caller answers the refused name, utils.refused_name). told: presence's answer the caller already holds"""
    told = presence(path, base) if told is None else told
    if told.answer != PRESENT:  # a name too long is the caller's refused name (the designer's Q12: the path finding)
        return told if told.answer == CANNOT_TELL and not too_long(path) else None
    try:
        os.stat(path)
    except OSError as e:  # the path itself a link the system cannot follow (it is there: presence)
        where = Path(os.path.abspath(here_or_refused() if base is None else base))
        return Presence(CANNOT_TELL, f"{_shown(Path(os.path.abspath(os.fspath(path))), where)} is "
                                     f"{leads_nowhere(error_reason(e))}", isinstance(e, PermissionError))
    except (ValueError, CannotTell):
        return None
    listed = listing(path, base) if os.path.isdir(path) else None
    return listed if listed is not None and listed.answer == CANNOT_TELL else None


def project_or_refused(project_path) -> Path:
    """Path(project_path) made absolute (against the current directory, links not resolved: C06-2, K2 line 2, so that
    every reader of the project, a program started with the project as its directory included, takes one place), or
    CannotTell("cannot access path: <path> (<the state>)") raised when its contents cannot be
    told (untold: no listing, a symbolic link that leads nowhere or in a loop): the API's constructors that take a
    project (Headrace, ProjectScanning, ProjectScanner) refuse it alike in the three ways and on every Python version,
    never a scan of 0 files nor an internal error (IT-2)"""
    told = untold_state(project_path)
    if told is not None:
        raise cannot_tell_error(access_words(os.fspath(project_path), told.reason), told)
    return absolute_project(project_path)


def absolute_project(project_path) -> Path:
    """Path(project_path) made absolute against the current directory, links not resolved: the one form of a project's
    place that its readers join a project-relative name to (project_or_refused, and a checker given its project)"""
    return Path(os.path.abspath(os.fspath(project_path)))


def untold_within(root, text) -> Optional[str]:
    """untold of text read against the project root, only where it stays inside the project (stays_within: no state
    of a place outside the project is told, the review's L7 of IT-1); None otherwise. It never raises"""
    told = untold_state_within(root, text)
    return None if told is None else told.reason


def untold_state_within(root, text):
    """untold_within's state (untold_state), None where it says None. It never raises"""
    try:
        return untold_state(Path(os.path.abspath(Path(root) / text)), os.path.abspath(root)) \
            if stays_within(root, text) else None
    except (OSError, ValueError, RuntimeError, CannotTell):
        return None


def untold_git(where) -> None:
    """CannotTell(".git cannot be read: <the state>") when git cannot answer and the .git of where cannot
    be told (no search permission, a symbolic link that leads nowhere or in a loop): which repository this is cannot be
    told, never "not in a Git repository" (IT-2); nothing otherwise"""
    told = untold_state(Path(where) / ".git", where)
    if told is not None:
        raise cannot_tell_error(f".git cannot be read: {told.reason}", told)


# What repository_at answers beside ABSENT and CANNOT_TELL: the environment names a repository; a .git stands
NAMED, STANDS = "named", "stands"


class Repository(NamedTuple):
    """The answer of repository_at: NAMED, STANDS (place: that .git, as a path from where: ".git", "../.git"; closed: this
    user may not look into it, so it may be intact), CANNOT_TELL (reason: the system's) or ABSENT"""
    answer: str
    place: str = ""
    reason: str = ""
    closed: bool = False


def repository_at(where) -> Repository:
    """Whether a repository is absent at where: the one question of every reader whose git has answered "not a git
    repository", which git says too where GIT_DIR names one that is not there, and where a .git stands that it cannot use (no
    HEAD in it, no permission to look into it, a link that leads nowhere): git passes over it (the lead's rulings of
    2026-12-26 on n101b-1 and of 2026-12-27). ABSENT alone means that there is none; what could not be told is never taken
    for it. With GIT_DIR, an empty value included, git looks for no .git, so none is looked for here. untold_git asks less
    (whether the project's own .git can be read)"""
    if "GIT_DIR" in os.environ:
        return Repository(NAMED)
    try:
        place = nearest_git(where, across_file_systems())
    except (OSError, ValueError) as error:
        return Repository(CANNOT_TELL, reason=error_reason(error))
    return Repository(ABSENT) if place is None else Repository(STANDS, place, closed=git_closed(where, place))


def across_file_systems() -> bool:
    """Whether git looks for a repository past the bound of the file system"""
    return os.environ.get("GIT_DISCOVERY_ACROSS_FILESYSTEM", "").lower() not in ("", "0", "false", "no", "off")


def nearest_git(where, across: bool = False) -> Optional[str]:
    """The nearest .git that stands at where or above it, as a path from where, None when none does. Any entry there counts,
    and one that cannot be told: git, which looked at the same places, used none of them. Looked for where git looks: from
    the real directory upwards, not at a ceiling (GIT_CEILING_DIRECTORIES) or above it, and not past the bound of the file
    system, but with across. Raises (OSError, ValueError) where a directory on the way up cannot be looked up"""
    place = os.path.realpath(where)
    device = os.stat(place).st_dev
    ceilings = {os.path.realpath(ceiling) for ceiling in
                os.environ.get("GIT_CEILING_DIRECTORIES", "").split(os.pathsep) if os.path.isabs(ceiling)}
    up = ""
    while presence(os.path.join(place, ".git"), place).answer == ABSENT:
        above = os.path.dirname(place)
        if above == place or above in ceilings or (not across and os.stat(above).st_dev != device):
            return None
        place, up = above, up + "../"
    return up + ".git"


def git_closed(where, place: str) -> bool:
    """Whether this user may not look into the .git at place, a path from where (nearest_git): the permission to search it is
    missing, so it may be intact, which git's own words do not say. Asked only of one that git could not use, or passed over.
    False for every other answer, a .git file and a look that fails for another cause included; it never raises"""
    try:
        os.stat(os.path.join(where, place, os.curdir))
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return False


def within_or_refused(root, text) -> None:
    """CannotTell("<text> cannot be read: <the state>") when text, read against the project root, stays inside it and
    its contents cannot be told (untold_within); nothing otherwise: an API reader of a path in the project answers the
    three ways alike, as the MCP tools do (round 2 of IT-2, H1)"""
    told = None if os.fspath(text) in ("", ".") else untold_state_within(root, text)
    if told is not None:
        shown = Path(os.path.relpath(os.path.abspath(Path(root) / text), os.path.abspath(root))).as_posix()
        raise cannot_tell_error(f"{shown} cannot be read: {told.reason}", told)


def stays_within(root, text) -> bool:
    """Whether text read against the project root stays inside it by its spelling, with its links followed as far as
    they lead, and by its nearest directory that can be looked up. It never raises"""
    from .safe_io import is_lexically_within
    try:
        root = Path(os.path.abspath(root))
        full = Path(os.path.abspath(root / text))
        nearest = full.parent
        while nearest != root and nearest != nearest.parent and not _looked_up(nearest):
            nearest = nearest.parent
        return all(is_lexically_within(root, place) for place in (full, os.path.realpath(full),
                                                                   os.path.realpath(nearest)))
    except (OSError, ValueError, RuntimeError):
        return False


def _looked_up(path: Path) -> bool:
    try:
        os.stat(path)
    except (OSError, ValueError):
        return False
    return True


def told_or_refused(path, base=None) -> Presence:
    """presence(path, base) when it is PRESENT or ABSENT; CannotTell("<path> cannot be read: <the state>") raised when
    it cannot be told, the path named relative to base when below it (the one sentence of a reader that cannot go on
    without the answer: a command then stops with exit 2, an MCP tool answers it as its error)"""
    told = presence(path, base)
    if told.answer == CANNOT_TELL:
        where = Path(os.path.abspath(here_or_refused() if base is None else base))
        shown = _shown(Path(os.path.abspath(os.fspath(path))), where)
        raise cannot_tell_error(f"{shown} cannot be read: {told.reason}", told)
    return told


def refused_write(path, base=None) -> Optional[str]:
    """Why Headrace does not write a file of its own at path (the lead's ruling on IT-2: its writers do not write
    through a directory whose contents cannot be told, a symbolic link that leads nowhere or in a loop included):
    presence's reason when it is CANNOT_TELL, the directory named relative to base; None when it may write (a path too
    long is the write's own refusal, too_long). It never raises"""
    told = presence(path, base)
    return told.reason if told.answer == CANNOT_TELL and not too_long(path) else None


def own_directory_untold(root, path) -> bool:
    """Whether the first directory of path below root (Headrace's own `.headrace` for the default graph) cannot be told
    (untold_state: no listing, a link that leads nowhere, a loop, a link to such a link). It is the state "cannot be
    loaded" (the invariant of 2026-11-30), named by the readers, never "not there": the rule that a link which leads
    nowhere is not there holds for a path that is looked for, not for Headrace's own directory (the lead's correction
    of IT-3 round 3). It never raises"""
    parts = Path(os.fspath(path)).parts
    try:
        return len(parts) > 1 and untold_state(Path(os.path.abspath(root)) / parts[0], root) is not None
    except (OSError, ValueError, CannotTell):
        return False


def read_or_refused(path, shown: str, base=None) -> None:
    """CannotTell(read_refusal's sentence) raised when whether there is something to read at path cannot be told (a
    status that cannot tell stops: the designer's reading 7, IT-3 round 3 L-b); nothing otherwise"""
    told = presence(path, base, follow=True)
    if told.answer == CANNOT_TELL:
        raise cannot_tell_error(access_words(shown, told.reason), told)


def access_line(path_arg: str, reason: str) -> str:
    """The command line's one line for a path a person names that cannot be used: "error: cannot access path: <path>
    (<reason>)", the reason the state's sentence (untold_line) or the system's words; the one writer of the form"""
    return f"error: {access_words(path_arg, reason)}"


def access_words(path_arg: str, reason: str) -> str:
    """access_line's words without "error: ", for a caller that puts its own start (the hooks commands' path_error)"""
    return f"cannot access path: {path_arg} ({reason})"


def read_refusal(path, shown: str, base=None) -> Optional[str]:
    """"cannot access path: <shown> (<the state>)" when whether there is something to read at path cannot be told
    (presence's second question, follow: no search permission, a name too long), None otherwise: the one sentence of
    a reader that cannot go on (the external graph's readers, IT-3 round 2)"""
    told = presence(path, base, follow=True)
    return access_words(shown, told.reason) if told.answer == CANNOT_TELL else None


def missing_words(path, base=None) -> Optional[str]:
    """The words a person is told of a path named as a directory to use that is not there to be used, from one answer
    of presence (invariant 45: a state that changes between two reads cannot word it twice): "cannot be used (<the
    state>)" when its contents cannot be told (untold_state), "cannot be examined (<the reason>)" when it cannot be told
    and untold leaves it to the caller (too_long), "does not exist" when it is not there, None when it is"""
    told = presence(path, base)
    state = untold_state(path, base, told)
    if state is not None:
        return f"cannot be used ({state.reason})"
    if told.answer == CANNOT_TELL:
        return f"cannot be examined ({told.reason})"
    return None if told.answer == PRESENT else "does not exist"


def unsearchable_directory(error: BaseException, base=None) -> Optional[str]:
    """"the directory <dir> cannot be searched (<reason>)" for a PermissionError on a file (error.filename, read against
    base) below a directory that cannot be searched, the outermost such directory on its way up to the first one that
    can be, named relative to base when below it; base None: the current directory. None for any other error, and
    when the base cannot be found (a current directory that was removed): it never raises. The reason a loaded file
    whose answer to "is it there" is "cannot tell" cannot be loaded (config_loaded_files.presence, stream three-files)"""
    found = _blocked(error, base)
    return None if found is None else (f"the directory {_shown(found[1], found[0])} cannot be searched "
                                       f"({error_reason(error)})")


def _blocked(error: BaseException, base):
    """(the base, the file, the outermost directory on the file's way that cannot be searched) or None"""
    if not isinstance(error, PermissionError) or not error.filename or not isinstance(error.filename, (str, bytes)):
        return None
    try:
        base_path = Path(os.path.abspath(here_or_refused() if base is None else base))
        path = base_path / os.fsdecode(error.filename)
        blocked, directory = None, path.parent
        while directory != directory.parent:
            try:
                os.stat(os.path.join(directory, os.curdir))
                break
            except PermissionError:
                blocked, directory = directory, directory.parent
        return None if blocked is None else (base_path, blocked, path)
    except Exception:  # noqa: BLE001 (OSError, ValueError: no directory)
        return None


def unsearchable_sentence(error: BaseException, base=None) -> Optional[str]:
    """"<file> cannot be read: the directory <dir> cannot be searched (<reason>)" for a PermissionError on a file
    (error.filename, read against base) below a directory that cannot be searched (unsearchable_directory), the file
    named relative to base when below it. None for any other error: it never raises, since the command line's last
    handler words its line with it (the lead's ruling on H1)"""
    try:
        found = _blocked(error, base)
        if found is None:
            return None
        return f"{_shown(found[2], found[0])} cannot be read: {unsearchable_directory(error, base)}"
    except Exception:  # noqa: BLE001 (a reason that cannot be worded: no sentence)
        return None


def error_words(error: BaseException, base=None) -> str:
    """What the command line says of an error that ends a command: unsearchable_sentence, else "internal error
    (<type>): <reason>"; it never raises (a reason that cannot be worded is left out)"""
    try:
        reason = error_reason(error) if isinstance(error, OSError) else (str(error) or "")
    except Exception:  # noqa: BLE001 (an exception whose text cannot be made)
        reason = ""
    return stated(error, base) or f"internal error ({type(error).__name__}){(': ' + reason) if reason else ''}"


def stated(error: BaseException, base=None) -> Optional[str]:
    """The one sentence of the state an error comes from, None when it names none: a CannotTell's own text; a file
    under a directory that cannot be searched (unsearchable_sentence); a file the system does not find while the
    current directory cannot be found (gone_sentence: every relative path is then unknown). It never raises"""
    if isinstance(error, CannotTell):
        return str(error)
    if isinstance(error, FileNotFoundError) and gone_sentence() is not None:
        return gone_sentence()
    return unsearchable_sentence(error, base)


def built_or_refused(build, path: str, refusal):
    """build(path), or refusal(the sentence) raised from a PermissionError that unsearchable_sentence names (the MCP
    server's start: it then ends with the sentence and exit code 2, as for a project path that does not exist)"""
    try:
        return build(path)
    except PermissionError as e:
        if isinstance(e, CannotTell):
            raise  # the state's own sentence, as before it was a PermissionError too
        sentence = unsearchable_sentence(e, path)
        if sentence is None:
            raise
        raise refusal(sentence) from e


def current_directory(refusal) -> str:
    """The current directory, or refusal(a sentence) raised when it cannot be found (it was removed after the start
    of the process): the MCP server's start (H1's search on the review of tail-5)"""
    found, gone = _where()
    if found is None:
        raise refusal(f"{gone}: start the server in the project, or set HEADRACE_PROJECT")
    return found
