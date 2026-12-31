"""
Host - this machine as every rule set of a run finds it: where a path enters the repository, and the platform's facts

The view of a side of git (cli_side_view) answers from git's objects. Three things it cannot take from them, and takes
here, the same for every side: the place a path names (enter), a path made absolute (absolute: the current directory
is asked of the one place that says it, unsearchable, until line L1 moves that lookup here), and the facts of the
platform the run is on (PLATFORM). What a side answers for which input is said in tests/test_views_conform.py, and not
here: this module says the rule by which a path is read, and what a fact is.

enter is the ONE place that turns a person's words into a place (design K1 B, line S, 2026-12-24, section 2; the rule
as it was put to the designer on 2026-12-23, his "no objection, with a caution", and his letter (N) of 2026-12-24). It
reads a path as a row of names from the root of the file system, and it is always in one of two states:

- OUTSIDE, in a directory of this machine. This machine reads, as it reads any path: a link is followed, `..` is the
  real directory above, a name that is not there ends the reading (asked REAL, it stands). Nothing cancels by text.
  When the directory it stands in is the repository's top (at the start, after a name, after a `..`), it is INSIDE.
- INSIDE, at the top with the names kept so far. No entry of the working tree is looked at. A person's names are text,
  as git reads a pathspec: `.` and an empty name are dropped, `name/..` cancels, and nothing is looked up for the
  cancelled name, on this machine or in a side. A `..` with no name left climbs out, to the real directory above the
  top, OUTSIDE again with the words that are left; it may enter again.

Every name has a writer. The PERSON's are the words given to the call, known by comparing NAMES with the paths the run
was told (Places.said), never by a prefix of a text. The LOADER's are all others: INSIDE, the first of them ends the
reading, and it and what follows go to the side as they stand, for its own reader to read as a checkout does. The names
of a link belong to the writer of the name that named the link; those a person's word named are read by text as the
person's are, and keep a mark (A_LINK): where a `..` cancels such a name, its path is noted (Entered.pairs), since a
side may read it otherwise than the text does. Whether it does is a side's to say, not this module's.

Words that end with a separator, `.` or `..` ask for a directory: the place is closed by `/`. The place is found with no
side asked, so it is one place for all of them. A path passes the top unseen where the top is known neither by its text
nor by its identity. On Windows no walk of a side runs, and a path is placed by its text alone.
"""
import errno
import os
import stat
import sys
from typing import Dict, List, NamedTuple, Optional, Tuple, Union

from headrace.safe_io import _identity


class Platform(NamedTuple):
    """The facts of a system a side's walk needs: links, how many one lookup follows; case_folds and forms_one,
    whether its volumes fold letter case and take the Unicode forms of a name for one by default (facts of the
    platform that no line of the package reads: an unset key of git's record is "not known", the designer's letter 1
    (c) of 2026-12-23); the separators of its paths; windows, whether it is the system on which no walk of a side
    runs; path_bytes, the bytes of a path it takes, the closing NUL counted (takes_path), and name_longest, the length
    of one name (None: not known here), counted in bytes or, with name_in_units, in UTF-16 units of the name as it is
    spelt (takes_name); text_joins, whether a link's text and what is left of the path after it are one text to it,
    under the bound of a path together; protects_hfs, whether git, where the repository's record does not say
    (core.protectHFS), refuses to check out the names HFS+ takes for the git directory"""
    name: str
    links: int
    case_folds: bool
    forms_one: bool
    separators: Tuple[str, ...]
    windows: bool
    path_bytes: Optional[int] = None
    name_longest: Optional[int] = None
    text_joins: bool = False
    protects_hfs: bool = False
    name_in_units: bool = False

    def takes_name(self, name: str) -> bool:
        """Whether name is no longer than a name of one entry may be on this system"""
        if self.name_longest is None:
            return True
        length = len(name.encode("utf-16-le", "surrogatepass")) // 2 if self.name_in_units else len(os.fsencode(name))
        return length <= self.name_longest

    def takes_path(self, path) -> bool:
        """Whether the whole text of path, its closing NUL counted, is no longer than a path this system takes. A place
        whose path is longer can be there all the same: the system comes to it name by name"""
        return self.path_bytes is None or len(os.fsencode(path)) < self.path_bytes

    def refuses_a_name_of(self, path: str) -> bool:
        """Whether the first name of path, an absolute text with no link left in it, that this system cannot be asked
        for is refused for the length of the name itself (takes_name), and not for that of the text up to it
        (takes_path). Its own answer is known then without asking: come to the directory before it name by name, it
        refuses the name"""
        length = 0
        for name in path.split(os.sep)[1:]:
            if not self.takes_name(name):
                return True
            length += len(os.fsencode(os.sep + name))
            if self.path_bytes is not None and length >= self.path_bytes:
                return False
        return False

    def too_long_to_ask(self, path: str, ended: Optional[str] = None) -> int:
        """The bytes of path where what is there cannot be asked for by that text, and the system's own answer is not
        known without asking (the lead's rulings R20 and R20a of 2026-12-26); else 0. ended: the path of the name at
        which a reading ended, where path goes on with the names left behind it. The one place that decides it"""
        known = self.takes_path(path) or self.refuses_a_name_of(path if ended is None else ended)
        return 0 if known else len(os.fsencode(path))


# Each system's MAXSYMLINKS, PATH_MAX and longest name (on macOS as APFS counts it). text_joins: macOS puts a link's
# text and the rest of the path into one buffer of PATH_MAX bytes, Linux reads the text by itself. The facts of Linux
# and macOS are held against real checkouts, each on its lane, by tests/test_views_conform.py; those of Windows are by
# reading only, and no walk reads them (the lead's ruling of 2026-12-23)
_PLATFORMS = (Platform("linux", 40, False, False, ("/",), False, 4096, 255, False),
              Platform("darwin", 32, True, True, ("/",), False, 1024, 255, True, protects_hfs=True,
                       name_in_units=True),
              Platform("win32", 63, True, False, ("\\", "/"), True))
# The bytes of a path that every system of the table takes, the closing NUL counted: the smallest of their bounds
# (the one copy of it: the view's bound of a link's text is this, less the NUL)
EVERY_SYSTEMS_PATH = min(row.path_bytes for row in _PLATFORMS if row.path_bytes is not None)


def platform_of(name: str) -> Platform:
    """The facts of the system sys.platform names so. A system the table does not name takes the smaller bounds of the
    two measured ones, a path read as macOS reads it, and folds nothing: by reading only"""
    for row in _PLATFORMS:
        if name.startswith(row.name):
            return row
    return Platform(name, 32, False, False, ("/",), False, 1024, 255, True)


PLATFORM = platform_of(sys.platform)


# The three ways of asking for a path: with a link at its last name followed, or not; and for where it really lies
# (every link followed, and a name that is not there stands and the reading goes on)
FOLLOWED, NOT_FOLLOWED, REAL = "followed", "not followed", "real"


class Places(NamedTuple):
    """Where a run stands, taken once: the project's own path, absolute, as it was typed; git's spelling of the
    repository's top; the real path of the top on this machine; the top's identity (device and inode; None where
    the file system gives none); and said: the paths a person gave the call, each as its names from the root (`.` and
    empty names dropped), the one with the most names first: the project's path, every other path a person gave the
    call (the file `--config` names), and the directory of each such file, which is its names less the last. said
    holds words alone: what they name is decided by enter when it is asked, so no answer to one question is used for
    another"""
    project: str
    top: str
    real: str
    identity: Optional[Tuple[int, int]]
    said: Tuple[Tuple[str, ...], ...] = ()

    @property
    def prefix(self) -> Optional[str]:
        """The project's place below the top, asked FOLLOWED: "" for the top itself, else closed by `/`; None where
        its words end outside the top, or cannot be placed. It is the place by the TEXT, and does not say that a side
        may be asked there: whoever reads a side by this prefix, and not through the side's view, loses the answer
        "not compared" (Entered.pairs; the designer's letter (N) of 2026-12-24)"""
        try:
            entered = enter(self, self.project, FOLLOWED, Links(PLATFORM))
        except OSError:
            return None
        if entered.where == OUTSIDE:
            return None
        return entered.path + "/" if entered.path and not entered.path.endswith("/") else entered.path


def places_from(project, top: str, typed=()) -> Places:
    """The places of a run from the project's path as it was typed, git's spelling of the top, and every other
    path a person gave the call (typed: files, such as the one `--config` names). The project is told, and so are each
    typed file and its directory (the one whose family files a loader lists: the file's names less the last). Git's
    prefix of the project is not taken: it is the physical current directory's, so a link of the working tree below
    the top, which a change writes, would decide which path of a side is asked. The top's identity is asked of the one
    identity function (None where the file system gives none). Where the system refuses to look at the top, its error is
    raised: a path that comes to the top by another spelling would pass it unseen"""
    whole = absolute(project)
    said = [_names(whole)]
    for path in typed:
        names = _names(absolute(path))
        said.extend((names, names[:-1]))
    real, identity = os.path.realpath(top), _identity(top)
    if identity is None:  # the file system gives none, or the system refuses to say: the refusal is raised here
        identity = _entry(real)[1]
    return Places(whole, top, real, identity,
                  tuple(sorted(dict.fromkeys(said), key=len, reverse=True)))


def _names(path: str) -> Tuple[str, ...]:
    """The names of an absolute path, from the root: `.` and empty names name nothing and are dropped"""
    return tuple(name for name in path.split(os.sep) if name not in ("", os.curdir))


def absolute(path) -> str:
    """path as an absolute text with nothing of it resolved or tidied (a `..` after a link is not the link's own
    directory). A relative path starts at the current directory, asked of the one place every reader asks where the
    process stands: CannotTell, an OSError, while it cannot be found"""
    path = os.fspath(path)
    if os.path.isabs(path):
        return path
    from headrace.unsearchable import here_or_refused
    return os.path.join(here_or_refused(), path)


def below(top: str, path: str) -> Optional[str]:
    """The text of path after top and one separator ("" for top itself); None when path's text does not begin so.
    Nothing is looked at"""
    if path == top:
        return ""
    lead = top if top.endswith(os.sep) else top + os.sep
    return path[len(lead):] if path.startswith(lead) else None


class Links:
    """The links one lookup has followed, in a side's tree and on this machine together, against the bounds of the
    system the run is on; and steps, the names of the texts that were read for it. A text costs the same number of
    steps whoever reads it, a side or this machine (the lead's ruling R18 of 2026-12-25); which texts a question reads
    can differ by system, and so can their sum. read is the one place that counts: follow hands it the text of each
    link a lookup follows, and the view the words themselves and the texts a real path is read by; the bound of steps
    is the view's own"""

    def __init__(self, platform: Platform, steps: int = 0):
        self.platform, self.followed, self.steps = platform, 0, steps

    def read(self, text: str) -> None:
        """Count the names of text, a path or the text of a link: `.`, `..` and empty ones too; no text has none. A text
        counts whole when it is taken up, before the first of its names is looked at"""
        self.steps += text.count(os.sep) + 1 if text else 0

    def follow(self, path: str, text: str, left: List[str]) -> None:
        """One more link is followed: its text is put before the components left (the next one last). Raises the
        system's own answer where it follows no more (ELOOP), and where it reads the text and what is left as one
        text that is longer than a path it takes (ENAMETOOLONG; the separators right after the link count as one,
        and as none at the end of the path). The names of a text that is followed are counted (steps)"""
        self.followed += 1
        if self.followed > self.platform.links:
            raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), path)
        if self.platform.text_joins:
            rest = list(left)
            while rest and rest[-1] == "":
                rest.pop()
            after = len(os.fsencode(os.sep.join(reversed(rest)))) + 1 if rest else 0
            if len(os.fsencode(text)) + after + 1 > self.platform.path_bytes:
                raise OSError(errno.ENAMETOOLONG, os.strerror(errno.ENAMETOOLONG), path)
        self.read(text)


INSIDE, OUTSIDE = "inside", "outside"
# How enter found the top: by the text of the path, which begins with the top's real path; or by looking at the
# directories above the top. A record for the result (the designer's condition 4 of 2026-12-22 asks for a named result
# where a path comes in through an alias of a directory above the repository); no rule reads it. The second does NOT say
# that a link was met: every other text is found so, a plain one through a neighbour (`<beside>/../<top>/x`) included
BY_TEXT, BY_THE_DIRECTORIES_ABOVE = "by its text", "by the directories above the top"
_DIRECTORY, LINK, _ELSE = "directory", "link", "else"
# A directory that the user may not search: it is there, and no name in it can be looked up, `..` and `.` neither
CLOSED = "a directory that may not be entered"
# A link whose text the system refuses to give, though it follows the link itself (macOS: a link has a mode of its own)
UNREAD = "a link that may not be read"
# Who wrote a name of a path: the person who gave the call; a link above the top that a person's word named; or
# whoever else (a loader, the text of a link that a loader's name or a side named)
PERSON, A_LINK, LOADER = "the person", "a link a person's word named", "the loader"


class NotAbsolute(Exception):
    """enter was handed a text that is not absolute: a fault of its caller, who owes it an absolute one (absolute). No
    OSError and no ValueError, so that no question takes it for an answer of the system"""


class Entered(NamedTuple):
    """Where a path lies. INSIDE the repository: path is the place there ("" for the top; closed by `/` where the words
    ask for a directory), then the loader's names as they stand; it was not looked at. OUTSIDE it: path is this
    machine's, as the walk reached it, and the words left as they stand. by: how it was found. pairs: the path in the
    repository of each name that a link above the top wrote and a `..` cancelled ("sub", "d/gone"), in the order they
    were cancelled: the place is right by the text, and a side answers for it only where its own reader reads each of
    them so too (cli_side_view); always () OUTSIDE, where no side is asked. top: INSIDE and asked REAL, the top as the
    reading reached it: what os.path.realpath gives for the words up to it, every link followed and a plain name spelt
    as it was typed; "" for every other question. A view's `real` begins its answer with it, and nothing else reads
    it. closing: INSIDE, whether the `/` that closes path asks for a directory and is no character of the text that is
    left to read (after a last `..`; a separator the system took off with a link before it): a walk counts the bytes
    of a text at the system's bound without it. separators: INSIDE, how many separators were taken off so: they were
    written, and count where the walk ends on this machine. too_long: OUTSIDE, the bytes of path where it is too long
    to ask this system for what is there, though the system may come there name by name (the lead's ruling R20 of
    2026-12-26); 0 where it can be asked, and where the system refuses the name at which the reading ended for its own
    length.

    OUTSIDE, where the reading came to an end before its last name, or at a name it could not look at, ended is the
    error that ended it, and the answer to every question: this machine is not asked for path, since a name that it refuses
    may lead back into the repository, and its own lookup would go on there (the lead's ruling R20d of 2026-12-26).
    refused: whether that error is a refusal, which says nothing of what is there. at: what the last name is, where the
    reading came to it and did not go in (a link that is not followed, a directory that may not be entered, a link that
    may not be read), and leads, the text of that link. unread: the link that may not be read which ended the reading"""
    where: str
    path: str
    by: str
    pairs: Tuple[str, ...] = ()
    top: str = ""
    closing: bool = False
    separators: int = 0
    too_long: int = 0
    ended: Optional[Exception] = None
    refused: bool = False
    at: str = ""
    leads: Optional[str] = None
    unread: str = ""

    @property
    def text(self) -> str:
        """path without the `/` that is no character of a text (closing): what is left to read, and to count"""
        return self.path[:-1] if self.closing else self.path


def _entry(path: str) -> Tuple[str, Optional[Tuple[int, int]], str]:
    """(what is at path, no link followed: a directory, one that may not be entered, a link, one that may not be read,
    or anything else; a directory's identity; a link's text). Raises what the system raises. Whether a directory may be
    entered is what os.access says: it says no for want of permission, and for any other cause that keeps it from
    telling, and does not say which. So where a name is left behind such a directory, the questions `look`, `names` and
    `content` answer "Permission denied" for every no, and the limit of `real` says that it may not be entered, or
    cannot be asked"""
    status = os.lstat(path)
    if stat.S_ISLNK(status.st_mode):
        try:
            return LINK, None, os.readlink(path)
        except OSError:
            return UNREAD, None, ""
    if stat.S_ISDIR(status.st_mode):
        identity = (status.st_dev, status.st_ino) if status.st_ino else None
        return _DIRECTORY if os.access(path, os.X_OK) else CLOSED, identity, ""
    return _ELSE, None, ""


def _is_told(error: Exception, path: str, system: Platform) -> bool:
    """Whether error, met by a look at path from the directory it lies in, tells what is there: that nothing is, or that
    the name is longer than a name may be. Every other error is a refusal, which says nothing of what is there"""
    return isinstance(error, FileNotFoundError) or (
        getattr(error, "errno", None) == errno.ENAMETOOLONG and system.refuses_a_name_of(path))


class _Word(NamedTuple):
    """One name of a path on its way to be read, and who wrote it"""
    name: str
    writer: str


class _TextEnds(NamedTuple):
    """Stands behind the names of a link's text where REAL is asked: when it is met, that text is read. link: the
    link's path and whether a loader's name named it; noted: how many pairs were noted before the text"""
    link: Tuple[str, bool]
    noted: int


def _written(places: Places, path: str) -> List[Union[_Word, _TextEnds]]:
    """The names of the absolute path as they stand, each with its writer, the next one last. They are the person's as
    far as a told path begins them, compared NAME BY NAME (a path that is asked may be spelt otherwise than the told
    one: pathlib drops `.` and doubled separators); of the told paths that fit, the one with the most names counts"""
    names = _names(path)
    told = next((len(said) for said in places.said if names[:len(said)] == said), 0)
    words: List[Union[_Word, _TextEnds]] = []
    for name in path.split(os.sep):
        words.append(_Word(name, PERSON if told > 0 else LOADER))
        told -= name not in ("", os.curdir)
    return words[::-1]


class _Reader:
    """The one reader of a path, for one question. left: the names not read yet, the next one last. OUTSIDE it stands
    in place, and kept is None; INSIDE place is the top as it was reached, kept is the names kept below it, each with
    its writer, and closed says whether the last word read asks for a directory. closing: whether a directory is asked
    for by a separator that is not left any more (outside); separators: how many separators were taken off so"""

    def __init__(self, places: Places, path: str, way: str, links: Links, closing: bool, separators: int):
        self.places, self.way, self.links, self.closing = places, way, links, closing
        self.separators = separators
        self.left = _written(places, path)
        self.place, self.closed = os.sep, False
        self.kept: Optional[List[_Word]] = None
        self.by = BY_THE_DIRECTORIES_ABOVE
        self.pairs: List[str] = []
        self.unknown: Optional[Exception] = None  # the refusal to say whether the place stood in is the top (stand)
        # REAL alone, which has no bound of links: what the text of each link followed came to (None while it is read)
        self.read: Dict[Tuple[str, bool], Optional[tuple]] = {}

    def start_at_the_top(self, top: str, count: int) -> None:
        """Start INSIDE, with the last count names of the path to read: those before are the top's own text (top), and
        nothing is looked at for them"""
        self.place, self.left = top, self.left[:count]
        self.enter()
        self.by = BY_TEXT

    def enter(self) -> None:
        self.kept, self.closed = [], False

    def stand(self, place: str, identity: Optional[Tuple[int, int]] = None) -> None:
        """Stand in the directory place of this machine, which may be the top: by its real path, by git's spelling, or
        by its identity (asked here where the caller did not look at place; where that is refused, it is not known
        whether place is the top: unknown)"""
        self.place, top = place, self.places
        if place not in (top.real, top.top) and top.identity is not None and identity is None:
            try:
                identity = _entry(place)[1]
            except (OSError, ValueError) as error:
                self.unknown = error
        if place in (top.real, top.top) or (identity is not None and identity == top.identity):
            self.enter()

    def names_left(self) -> List[str]:
        return [word.name for word in self.left if isinstance(word, _Word)]

    def inside(self, word: _Word) -> Optional[Entered]:
        """One name read INSIDE, by its text; the answer where it is the first of the loader's, whose names are the
        side's to read: it and all that follow as they stand (closed by `/` after a last `..`, which asks for a
        directory as a separator does)"""
        name, kept = word.name, self.kept
        self.closed = name in ("", os.curdir, os.pardir)
        if word.writer == LOADER and name not in ("", os.curdir):
            rest = [name, *reversed(self.names_left())]
            return self.found([*(one.name for one in kept), *rest], rest[-1] == os.pardir or self.closing)
        if name == os.pardir and not kept:  # the words climb out: this machine's again, from the real directory above
            self.kept, self.by = None, BY_THE_DIRECTORIES_ABOVE
            # REAL keeps the spelling the top was reached by, as os.path.realpath does
            self.stand(os.path.dirname(self.place if self.way == REAL else self.places.real))
        elif name == os.pardir:
            cancelled = kept.pop()
            if cancelled.writer == A_LINK:
                self.pairs.append("/".join([*(one.name for one in kept), cancelled.name]))
        elif not self.closed:
            kept.append(word)
        return None

    def outside(self, word: _Word) -> Optional[Entered]:
        """One name read OUTSIDE, as this machine reads it; the answer where the lookup ends there. The separators that
        close the path after the name are taken off with it, as the system takes them, and remembered (closing): the
        text of a link that is followed is not read with them behind it. Where the lookup ends they are written again,
        as many as they were (separators), since the words left are counted as they stand. Not asked REAL, which refuses
        no text.

        A directory that may not be entered (CLOSED) is found, with the separators behind it, which are no names in it;
        it is the end of the lookup where any name is left behind it, `..` and `.` too: the system refuses each of them
        there. Not so where it is the repository's top, whose own permission is not asked once a place is the top, or
        where it is refused to say whether it is (the lead's ruling R20e of 2026-12-27). A link that may not be read
        (UNREAD) is the end of the lookup where it would be followed, asked REAL too, and so is a name that cannot be
        looked at (end)"""
        name, writer = word
        if self.left and self.way != REAL and not any(left.name for left in self.left):  # stops at the first name
            self.separators += len(self.left)
            self.left, self.closing = [], True
        if name in ("", os.curdir):
            return None
        if name == os.pardir:
            self.stand(os.path.dirname(self.place))
            return None
        found = os.path.join(self.place, name)
        try:
            kind, identity, text = _entry(found)
        except (OSError, ValueError) as error:
            if self.way != REAL:
                return self.end(found, error, not _is_told(error, found, self.links.platform))
            kind, identity, text = None, None, ""
        followed = bool(self.left) or self.closing or self.way != NOT_FOLLOWED
        if kind == LINK and followed:
            self.follow(found, text, writer == LOADER)
        elif kind == _DIRECTORY or (kind == CLOSED and self.way == REAL):
            self.stand(found, identity)
        elif self.way == REAL and kind != UNREAD:
            self.place = found  # nothing there, a file, or a name that cannot be looked at: the name stands
        elif kind == CLOSED:
            self.stand(found, identity)
            if self.kept is not None or self.unknown is not None:
                return None  # it is the top, or may be: read on, as for any other directory (enter says the refusal)
            if self.left:
                return self.end(found, errno.EACCES, True)
            self.separators = 0
            return self.end(found)._replace(at=kind)
        elif kind == _ELSE and (self.left or self.closing):
            return self.end(found, errno.ENOTDIR, False)
        else:
            return self.end(found)._replace(at=kind, leads=text if kind == LINK else None,
                                            unread=found if kind == UNREAD and followed else "")
        return None

    def end(self, found: str, error: Union[Exception, int, None] = None, refused: bool = False) -> Entered:
        """The reading ends OUTSIDE at found, with the names left as they stand; error (or its number): what ended it
        there, None where found is the last name and was come to; refused: as Entered.refused"""
        path = os.sep.join([found, *self.names_left()[::-1]]) + os.sep * self.separators
        number = error if isinstance(error, int) else getattr(error, "errno", None)
        return Entered(OUTSIDE, path, BY_THE_DIRECTORIES_ABOVE,
                       too_long=self.links.platform.too_long_to_ask(path, found), refused=refused,
                       ended=error if number is None else OSError(number, os.strerror(number), path))

    def follow(self, found: str, text: str, loaders: bool) -> None:
        """Put the names of the text of the link at found before those left. They are a loader's where a loader's name
        named the link; else they are read as the person's and marked, through every link of a chain"""
        if self.way != REAL:
            self.links.follow(found, text, self.names_left())
        elif (found, loaders) in self.read:
            self.again(found, self.read[(found, loaders)])
            return
        else:
            self.read[(found, loaders)] = None
            self.left.append(_TextEnds((found, loaders), len(self.pairs)))
        if text.startswith(os.sep):
            self.stand(os.sep)
        self.left.extend(_Word(name, LOADER if loaders else A_LINK) for name in reversed(text.split(os.sep)))

    def ends(self, text: _TextEnds) -> None:
        """The text of a link is read (REAL): what it came to is kept for the next time that link is met"""
        kept = None if self.kept is None else tuple(self.kept)
        self.read[text.link] = (self.place, kept, self.closed, tuple(self.pairs[text.noted:]))

    def again(self, found: str, came_to: Optional[tuple]) -> None:
        """A link met again (REAL): it comes to what its text came to; while that text is still being read it is a
        loop, and stands"""
        if came_to is None:
            self.place = found
            return
        self.place, kept, self.closed, pairs = came_to
        self.kept = None if kept is None else list(kept)
        self.pairs.extend(pairs)

    def found(self, names: List[str], closing: bool) -> Entered:
        """INSIDE, at names; closing: a directory is asked for, by no name and no separator among them"""
        closing = closing and bool(names) and names[-1] != ""
        return Entered(INSIDE, "/".join(names) + ("/" if closing else ""), self.by, tuple(self.pairs),
                       self.place if self.way == REAL else "", closing, self.separators)

    def answer(self) -> Entered:
        """Where the path lies once every name of it is read"""
        if self.kept is None:
            return Entered(OUTSIDE, self.place, self.by)
        names = [word.name for word in self.kept]
        return self.found([*names, ""] if names and self.closed else names, self.closing)


def enter(places: Places, path: str, way: str, links: Links, platform: Platform = PLATFORM,
          closing: bool = False, separators: int = 0) -> Entered:
    """Where the absolute path lies: the ONE place that decides it, for every question of a view, for every side and
    for every path a person gave the call, by the rule at the head of this module. way: FOLLOWED, NOT_FOLLOWED or
    REAL; they differ OUTSIDE alone (a last name that is a link of this machine and is not followed is this machine's
    entry, wherever it leads; asked REAL, a name that is not there stands and may be climbed out of).

    path is an ABSOLUTE text: relative words are made absolute by whoever asks (absolute), and a relative one is
    refused, NotAbsolute, since read from the root it would be a wrong place in silence. A text is read name by name,
    whatever its length: a side's view refuses one too long for the system before it asks, and whoever asks enter
    alone owes that.

    links counts the links followed here against the bound of one lookup, and is not used by REAL, which has none.
    Where a bound of the system is passed no place is found, and the system's own answer is raised, an OSError whose
    filename is the link at which that was met. OUTSIDE a name is looked at by its whole path from the root, with
    every link before it resolved. closing: a directory is asked for, by no character of path; separators: how many
    separators a walk took off before the text it hands on, so that they are no bytes of path.

    A path whose text begins with the top's real path starts at the top: a real path passes no link, so a reading from
    the root comes to the same"""
    if not platform.windows and not os.path.isabs(path):
        raise NotAbsolute(f"the path handed to host.enter must be absolute (host.absolute makes it so): {path!r}")
    reader = _Reader(places, path, way, links, closing, separators)
    for top in (places.real, places.top) if platform.windows else (places.real,):
        rest = below(top, path)
        if rest is not None:
            reader.start_at_the_top(top, 0 if path == top else len(rest.split(os.sep)))
            break
    else:
        if not platform.windows:
            reader.stand(os.sep)
    while reader.left:
        if platform.windows and reader.kept is None:
            break
        word = reader.left.pop()
        if isinstance(word, _TextEnds):
            reader.ends(word)
            continue
        entered = reader.outside(word) if reader.kept is None else reader.inside(word)
        if entered is not None:
            return entered
        if reader.unknown is not None and way != REAL:
            return reader.end(reader.place, reader.unknown, True)
    if platform.windows and reader.kept is None:
        return Entered(OUTSIDE, path, BY_TEXT)
    return reader.answer()
