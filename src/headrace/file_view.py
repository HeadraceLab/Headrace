"""
File view - the four questions a loader asks about files, of one object: the interface and its records

A view answers what is at a path (look), what a directory lists (names), where a path really lies (real) and the bytes
of a file (content). The working tree's view answers from the disk; the view of a side of git (a revision, or the
index: cli_side_view) answers from git's objects and writes nothing. This module holds the interface and its records
only: it asks nothing of any system (design K1 line B, shape V, section 2.2; the designer's answer 1 (a) of
2026-12-22). What a side answers for which input is said in one place, tests/test_views_conform.py, and not here.
"""
from typing import Callable, NamedTuple, Optional, Protocol, Tuple

# What a look finds at a path (Look.kind): a regular file, a directory, a symbolic link, or anything else
FILE, DIRECTORY, LINK, OTHER = "file", "directory", "link", "other"
# The hint of a look whose caller listed the directory and saw no entry of the name: the question is asked of the view
# all the same, and a view that answers from a listing answers it with no further call
ABSENT_IN_LISTING = "absent in the listing"
# The name of a family file: FAMILY_FILE.format(family), beside the shared rules file
FAMILY_FILE = "rules.{}.yaml"
_LEAD, _TAIL = FAMILY_FILE.split("{}")


class Look(NamedTuple):
    """What a view finds at a path: its kind (None with an error); an identity that is equal for two looks exactly
    when they are one entry (a look that follows no link) or one file (a look that follows links), None where the view
    gives none; its size; a stamp that changes when the content may have changed; and the error the lookup met (an
    OSError or ValueError as the system raises it; Untold for a view's own limit)"""
    kind: Optional[str]
    identity: Optional[tuple]
    size: int
    stamp: tuple
    error: Optional[BaseException]


class Listing(NamedTuple):
    """What a directory lists, of the names that were asked for; or the error the listing met"""
    names: Tuple[str, ...]
    error: Optional[BaseException]


class Untold(OSError):
    """A view's stated limit: what is at the path cannot be told as a checkout would hold it, for the reason given. An
    OSError with no number, so every table that sorts errors by their number takes it as a look that failed, which
    says nothing of what is there; its strerror is the reason, so error_reason says it whole. cut: where the limit is
    a bound of the package's own (a row of budgets.TABLE), the record of that cut, which a result names; else None.
    kind: which limit it is, a name of the view that states it, and names: the paths that limit is about, as that
    view spells them; both are set where the limit is raised, so that no caller reads either out of the sentence"""

    def __init__(self, reason: str, cut=None, kind: str = "", names: Tuple[str, ...] = ()):
        super().__init__(reason)
        self.reason = reason
        self.strerror = reason
        self.cut = cut
        self.kind = kind
        self.names = tuple(names)


class Keep(NamedTuple):
    """Which names of a listing are handed over: a row of the closed table KEEPS"""
    name: str
    takes: Callable[[str], bool]


def family_name(file_name: str) -> Optional[str]:
    """x of a file name rules.<x>.yaml, None for any other name"""
    if len(file_name) >= len(_LEAD) + len(_TAIL) and file_name.startswith(_LEAD) and file_name.endswith(_TAIL):
        return file_name[len(_LEAD):len(file_name) - len(_TAIL)]
    return None


def _is_family_file(name: str) -> bool:
    return family_name(name) is not None


# The closed table of what a listing keeps. A loader's module may ask with FAMILY_FILE_NAMES only, so a name it did not
# ask for never reaches it; EVERY_NAME is the host's and the working tree's
EVERY_NAME = Keep("every name", lambda name: True)
FAMILY_FILE_NAMES = Keep("the names of family files", _is_family_file)
KEEPS = (EVERY_NAME, FAMILY_FILE_NAMES)


def kept(names, keep: Keep) -> Tuple[str, ...]:
    """The names keep takes, in their order; ValueError for a keep that is no row of the closed table"""
    if not any(keep is row for row in KEEPS):
        raise ValueError("a listing keeps the names of a row of file_view.KEEPS")
    return tuple(name for name in names if keep.takes(name))


class View(Protocol):
    """The four questions. name: the view as a result names it ("the working tree", "the index", "HEAD", a revision as
    given)"""
    name: str

    def look(self, path, follow: bool, hint=None) -> Look:
        """What is at path: os.stat (follow) or os.lstat"""

    def names(self, directory, keep: Keep) -> Listing:
        """The names of directory that keep takes, or the error: os.scandir"""

    def real(self, path) -> str:
        """Where path really lies, every link resolved: os.path.realpath, which never raises. The view of a side of
        git can raise Untold here, where a path handed over would not be the side's to give (cli_side_view,
        SideView.real)"""

    def content(self, path, limit: Optional[int], nofollow: bool, looked: Optional[Look],
                judged: Optional[str]) -> bytes:
        """The first limit bytes of the file at path (all of it without a limit); raises the error of the open or
        of the read"""


def same_bytes(working: bytes, side: bytes) -> bool:
    """Whether the working tree's bytes of a file are a side's: equal, or the side's once the working tree's CRLF is
    read as LF (a checkout under autocrlf or an eol attribute writes CRLF). Anything else differs: the safe side, a
    second judgement, never a silence"""
    return working == side or working.replace(b"\r\n", b"\n") == side
