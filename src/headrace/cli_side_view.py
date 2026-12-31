"""
CLI side view - the view of a side of git (a revision, or the index): the four questions answered from git's objects

SideView answers what is at a path, what a directory lists, where a path really lies and the bytes of a file, from what
git holds of that side, with no checkout made. It reads through cli_side_objects. What is new beside the operating
system is one thing, the walk (_walk, the one resolver): a name looked up in a tree of git, and a link followed there.
Which place the words of a path name is host.enter's to say; a path outside the repository is this machine's to answer.

WHAT IS ANSWERED FOR WHICH INPUT, where a bound is met and where the systems differ, is said in one place, by the tables
and the tests of tests/test_views_conform.py, and an input that has no row there has no claim. The texts of this module
say what a thing is and why it is there, and point to a row or a test only where that is why the code reads as it does.

A limit of a side is said by file_view.Untold: which limit it is, by its kind (the names below), and the paths of the
side it is about, both set where it is raised. A name that a link ABOVE the top wrote and a `..` cancelled
(host.Entered.pairs) is asked of the side all the same, since a link's own text is never a person's words: the
designer's letter (N) of 2026-12-24, "where the two readings agree, answer; where they differ, "not compared" with the
names, never a pass", decided at _both_readings_agree. The design is K1 line B, shape V, section 2.6; the designer's
answer 1 (a) of 2026-12-22.
"""
import errno
import os
import re
import unicodedata
from typing import Dict, Iterable, List, NamedTuple, Optional, Set, Tuple, Union

from headrace import host
from headrace.budgets import limit, over_budget_cut, over_budget_words
from headrace.cli_git import CUT_SHORT, CannotRead, full_id, git_text
from headrace.cli_git_revision import LINK_MODE
from headrace.cli_side_objects import (INDEX_FILES, MERGING, MERGING_REASON, SPELT_OTHERWISE, SUBMODULE,
                                       SUBMODULE_ON_THE_WAY, TREE, TWINS, Objects, asked_of_git, attributes, command,
                                       one_name, regular, true_or_false)
from headrace.file_view import DIRECTORY, FILE, LINK, Keep, Listing, Look, Untold, View, kept
from headrace.safe_io import _component_key, name_key

# The limits of one walk, each said with its own reason (D1, D16). The bound of steps, the cap of a tree object and
# the bound of the trees a side reads are the package's own: rows of the table of limits (budgets.TABLE), which holds
# their numbers and their words
NO_PATH = "a symbolic link whose text is no path on every system"
# The longest text of a link that a side reads: the smallest bound of a path in host's table, less the NUL
TEXT_MAX = host.EVERY_SYSTEMS_PATH - 1
STEPS = limit("steps of a side's walk")  # of the names of every text read for a question (host.Links.steps)
LINKS_NOT_MADE = "links cannot be made on this system"
REFUSED_BY_GIT = "a name git refuses to check out: {name}"
# The whole of what a side answers on Windows, where no lane compares the view with a checkout (the lead's ruling of
# 2026-12-23 on the second look's k1bsb-2; his Ruled 3: it says WHICH side was not compared and that no rule set was
# judged by it here)
NOT_READ_ON_WINDOWS = ("the rules of {side} were not compared: a side of git is not read on Windows, where no checkout "
                       "has been compared with the view, so no rule set was judged by the rules of {side} on this "
                       "system")
# A file whose checkout is not its stored form (D8), by the side's own attributes
THROUGH_A_FILTER = "git stores it through the filter {driver}"
IN_ANOTHER_ENCODING = "git stores it in another encoding than the working tree's"
# Which limit an Untold of this module is (Untold.kind), set where it is raised with the paths of the side it is about
# (Untold.names: a twin's own path first, then the names beside it; a submodule's, a link's, a refused entry's or a
# directory's path), so that what a result says of the way forward turns on the kind and never on a sentence
TWIN, SPELT_ANOTHER_WAY, IN_SUBMODULE = "a folding twin", "a name spelt otherwise", "a submodule"
REFUSED_NAME, MERGING_ENTRY, OVER_A_BOUND = "a name git refuses", "an entry being merged", "a bound of the walk"
NOT_A_PATH, NO_LINKS_HERE, ON_WINDOWS = "a link's text that is no path", "links are not made here", "not read on Windows"
CONVERTED = "converted by a checkout"
# Where git's record of the volume leaves open whether two names are one there (the designer's letter 1 (c) of
# 2026-12-23): a key not set, or names that differ only in characters some volume ignores
MAY_BE_TWINS, MAY_BE_SPELT = "names a volume may take for one", "a name a volume may load in another's place"
# A name a link above the repository's top wrote below it and a `..` cancelled, where this side reads the two otherwise
# than their text (the designer's letter (N) of 2026-12-24); its names: that one name
READ_TWO_WAYS = "a name read two ways"
READ_TWO_WAYS_SAID = ("a link above the repository leads to {name}, and the `..` after it is read two ways: by its "
                      "text it leaves {place}, and on {side} {found}")
# A path that a walk comes to, with the names left to read after it, whose whole text is longer than this system takes
# (host.Platform.too_long_to_ask): the system
# may come there name by name, so its refusal of that text is no answer to the words that were asked (the lead's rulings
# R20 and R20a of 2026-12-26). Its names: the path asked, and the side's link by whose text the walk left the
# repository, where there is one
NOT_BY_ITS_PATH = "a path longer than the system takes"
NOT_BY_ITS_PATH_SAID = ("the lookup of {asked} on {side} comes to a path of {length} bytes, longer than this system "
                        "takes ({most} at most), so what is there cannot be asked for by that path on this system")
# What this machine refuses to show (host.Entered.refused), where a name is to be compared: a directory that the user
# may not search, or a name in one, since the system refuses every name after it, `..` too; and a place with any other
# refusal (the lead's rulings R20b and R20d of 2026-12-26). The names of both: the path asked
NOT_ENTERED = "a directory that may not be entered"
NOT_ENTERED_SAID = ("the lookup of {asked} on {side} leads through {place}, a directory of this machine that may not "
                    "be entered, or cannot be asked, or a place in one, so where it goes on from there cannot be told")
REFUSED_HERE = "a place this machine refuses to show"
REFUSED_HERE_SAID = ("the lookup of {asked} on {side} comes to {place}, which this machine refuses to show ({words}), "
                     "so what is there cannot be told")
# A link of this machine whose text the system refuses to give. The system itself follows it, perhaps back into the
# repository, so this machine is never asked for a path through it (the lead's ruling R20d of 2026-12-26). Its names:
# that link
NOT_READ = "a link that may not be read"
NOT_READ_SAID = ("the lookup of {asked} on {side} comes to {link}, a link of this machine whose text cannot be read, "
                 "so where it leads cannot be told")
NOT_RECORDED_TWINS = ("git holds {name} beside {other}, and a checkout here may take them for one or hold them apart: "
                      "{why}")
NOT_RECORDED_ONLY_AS = ("git holds it only as {other}, and a checkout here may load that in its place or hold nothing "
                        "there: {why}")
UNSET_KEY = "git's record of this volume does not say whether it folds ({key} is not set)"
IGNORED_CHARACTERS = ("a volume that ignores some characters of a name, as HFS+ does, cannot be told from one that "
                      "does not")
# What the result adds beside the side's own answer (NothingThere) where its link leads to a target the side does not
# hold (D3; the designer's objection to R-11 of 2026-12-23, his 3 (a))
TARGET_NOT_COMPARED = "not compared: a file nobody in git holds (the link's target)"
# Who holds the target of a link that a side does not hold (SideView.target_of): no side of the run; another side, which
# then decides what is found there; or it cannot be told, and that is never taken for nobody
NOBODY, ANOTHER, CANNOT_BE_TOLD = "nobody", "another side", "cannot be told"
# How another side holds it (Target.how): an entry of any kind is at the place itself; a link or a file of that side stands
# on the way to it; or that side's lookup of the place leaves the repository
HOLDS_AN_ENTRY, STANDS_ON_THE_WAY, LEAVES_THE_REPOSITORY = "an entry at the place", "on the way", "out of the repository"
TARGET_THE_CHANGE_HOLDS = "not compared: the base does not hold the link's target, the change does"
TARGET_NOT_TOLD = "not compared: whether git holds {place}, the target of {link}, cannot be told ({reason})"
CLIMBS_OVER_A_NAME = "its text climbs with .. over a name that git does not hold"
# What the result says of a file of a side that this machine answered (D2)
LEADS_OUTSIDE = "{file} on {side} leads outside the repository, where nothing has a revision: read as this machine has it"
# What the result says of a file outside the repository whose bytes a side was given and no link of the side led to (the
# second road of the designer's condition 4 of 2026-12-22): by its own path, whoever wrote the words that led there
READ_OUTSIDE = ("{file} lies outside the repository, where nothing has a revision: read as this machine has it, for {side} as "
                "for every rule set, so a change of it is not compared")
# The empty blob (SHA-1, SHA-256): what the index holds for a path git only intends to add
EMPTY_BLOBS = ("e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
               "473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813")
INTENT_TO_ADD = 1 << 29  # the flag of an entry of the index that `git add -N` made
_FLAGS = re.compile(rb"flags: ([0-9a-f]+)\n")
_IN_A_SUBMODULE = "in a submodule"  # stands for the tree of a submodule, which the side does not read
_ASCII_LOWER = {ord(letter): ord(letter.lower()) for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
_CONVERTING = ("filter", "working-tree-encoding")  # the attributes that make a checkout hold other bytes (converted)
_NOT_AN_ENCODING = ("unspecified", "unset", "set", "utf-8", "utf8")
# The code points HFS+ ignores in a name (refused_by_git, _fold)
_HFS_IGNORED = dict.fromkeys((0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x206A, 0x206B,
                              0x206C, 0x206D, 0x206E, 0x206F, 0xFEFF))
# The fall-back 8.3 names NTFS may give `.gitmodules`: a lead of "gi7eba", a tilde, a number that begins with no
# zero, eight characters in all
_NTFS_FALLBACK = re.compile("|".join("gi7eba"[:lead] + "~[1-9][0-9]{%d}" % (6 - lead) for lead in range(7)))


class NothingThere(FileNotFoundError):
    """Nothing is at the place on this side. Where the missing name came from the text of a link of the side, link is
    that link's path in the repository and place the path its text leads to (_Way.place_named); both None for a name
    of the asked path itself. The two are the side's own statement of what it loads and does not hold (D3; the
    designer's objection to R-11 of 2026-12-23)"""

    def __init__(self, number: int, words: str, path: str, link: Optional[str] = None, place: Optional[str] = None):
        super().__init__(number, words, path)
        self.link, self.place = link, place


class NotADirectoryThere(NotADirectoryError):
    """A file of the side stands where a directory is asked for: place is the file's path in the repository, link the
    link of the side from whose text its name came (None: from the asked path)"""

    def __init__(self, number: int, words: str, path: str, place: str, link: Optional[str]):
        super().__init__(number, words, path)
        self.place, self.link = place, link


class Target(NamedTuple):
    """Who holds the target of a link of a side that does not hold it itself (SideView.target_of): the link and the place its
    text leads to, as NothingThere has them; the holder (NOBODY, ANOTHER or CANNOT_BE_TOLD); the side that holds it, or that
    cannot tell, as a result names it (None for nobody, and where it is the text of the link that leaves it open); how
    another side holds it (HOLDS_AN_ENTRY, STANDS_ON_THE_WAY, LEAVES_THE_REPOSITORY; "" for the other two); and the sentence
    a result adds beside the side's own answer, None where there is none to give"""
    link: str
    place: str
    holder: str
    side: Optional[str]
    how: str
    sentence: Optional[str]


class Outside(NamedTuple):
    """A question this machine answered for a side: the path asked, this machine's path as the walk reached it, and
    the side's link whose text left the repository (its path in the repository; None for a path asked with no link).
    Where the answer is an error met before a place was found (_MetHere), reached is the path that error names"""
    path: str
    reached: str
    link: Optional[str]


class _MetHere(OSError):
    """An error of the system that this machine's reading of a path met before it found a place: its number, words and
    path as they were, and link, as Outside.link. It is an answer of this machine, so a question it ends is recorded
    (_asked)"""

    def __init__(self, met: OSError, link: Optional[str] = None):
        super().__init__(met.errno, met.strerror, met.filename)
        self.link = link


class _NotRead(Untold):
    """The limit of a link of this machine that may not be read. itself: whether the lookup ended at that link, with no
    name left behind it"""

    def __init__(self, reason: str, link: str, itself: bool):
        super().__init__(reason, kind=NOT_READ, names=(link,))
        self.itself = itself


class _Reached(NamedTuple):
    """Where a walk arrived: on the side (parts: the path from the top in the tree's own spelling; the entry's mode
    and object id, TREE for a directory), or on this machine (host: its path; link: as Outside.link; ended, refused, at,
    leads: as host.Entered has them; where ended is set, it is the answer, and this machine is not asked)"""
    parts: Tuple[str, ...] = ()
    mode: str = TREE
    oid: str = ""
    host: Optional[str] = None
    link: Optional[str] = None
    ended: Optional[Exception] = None
    refused: bool = False
    at: str = ""
    leads: Optional[str] = None


class _Name(NamedTuple):
    """What `real` finds at one name of a path: text, of a link that is followed; None for whatever else is there, and
    where the name stands. refused: whether this machine refuses to show what is there, or what lies behind it, and
    then at, as host.Entered has it ("" where the name itself could not be looked at), with the error it said, if any"""
    text: Optional[str] = None
    refused: bool = False
    at: str = ""
    error: Optional[Exception] = None


class _There(NamedTuple):
    """What a lookup of a directory came to: the directory (kept), or None and the error the lookup met (fault).
    refused: the place of this machine at which that error is a refusal, which says nothing of what is there"""
    kept: Optional[_Reached] = None
    fault: Optional[BaseException] = None
    refused: Optional[str] = None


class _Way:
    """One walk on its way: the components left (the next one last); which of them came from the text of which link
    (frames: from which height of left on, the link's path); the directory it stands in (parts, in the tree's own
    spelling, and the tree of each directory on it); the links followed and the steps, the link by whose text the
    walk left the repository, and whether the path closed with a separator (closing: a directory is asked for, and
    a link at the end is followed; separators: how many were taken off). links is the question's: a question that makes
    more than one walk counts its links and its steps together"""

    def __init__(self, links: host.Links):
        self.left: List[str] = []
        self.frames: List[Tuple[int, str]] = []
        self.parts: List[str] = []
        self.oids: List[str] = []
        self.links, self.leaving, self.closing, self.separators = links, None, False, 0

    def inside(self, entered: host.Entered, top: str) -> None:
        """Stand at the top, with the place entered left to walk; a closing `/` that is no character of a text is taken
        off and remembered (closing), so that it is no byte of what is left after a link, and the heights by which a
        name is known for a link's (frames) are the text's"""
        self.parts, self.oids, self.left = [], [top], entered.text.split("/")[::-1]
        self.leaving, self.closing, self.separators = None, entered.closing, entered.separators

    def next(self) -> Tuple[str, Optional[str]]:
        """(the next component, the link whose text it came from). Separators that close the path after it are taken
        off with it, and remembered (closing; separators: how many)"""
        name = self.left.pop()
        while self.frames and self.frames[-1][0] > len(self.left):
            self.frames.pop()
        if self.left and not any(self.left):
            self.separators += len(self.left)
            self.left.clear()
            self.closing = True
        return name, (self.frames[-1][1] if self.frames else None)

    def rest(self, before: str) -> str:
        """before (a path of this machine the walk leaves the tree by) and what is left to walk, as one path. A
        separator that was taken off is not in it: closing says it"""
        left = self.left
        return (before if before.endswith("/") else before + "/") + "/".join(reversed(left)) if left else before

    def place_named(self, name: str) -> str:
        """The place a link's text leads to from here (D3's place): the directory the walk stands in, then the missing
        name and what is left of the link's text as it is, with nothing of it cancelled (a link's text is no person's
        words)"""
        height = self.frames[-1][0] if self.frames else len(self.left)
        return "/".join([*self.parts, name, *reversed(self.left[height:])])


def _intents(out: bytes) -> List[str]:
    """The paths of the index that are intents to add, by `git ls-files --debug -s -z`. Each entry is its line, closed by
    NUL, then its details, which end with its flags; a ValueError for details that do not come so, and for a last entry
    whose line has no NUL"""
    found: List[str] = []
    at = 0  # where the next entry begins: one pass, so that nothing but a name is cut out of the answer
    while True:
        end = out.find(b"\0", at)
        if end < 0:
            break
        flags = _FLAGS.search(out, end + 1)  # behind the name, which may hold such a text itself
        if flags is None:
            raise ValueError("git ls-files --debug gave no flags")
        if int(flags.group(1), 16) & INTENT_TO_ADD:
            tab = out.find(b"\t", at, end)
            found.append(git_text(out[end if tab < 0 else tab + 1:end]))
        at = flags.end()
    if at < len(out):
        raise ValueError(CUT_SHORT.format(what=INDEX_FILES))
    return found


def places(project, *typed) -> host.Places:
    """The places of a run, made once: git's spelling of the top (rev-parse --show-toplevel, asked in the project: one
    answer, closed by one newline, so a newline in the path is the path's own) and the paths a person gave the call,
    told as words (host.places_from). typed: every OTHER path a person gave the call that is placed in a side (the
    file `--config` names; the values of HEADRACE_CONFIG and HEADRACE_PROJECT), AS IT WAS TYPED, not made absolute or
    tidied by its text first. Git's prefix of the project is not asked: it is the physical current directory's and
    follows a link of the working tree. CannotRead where git does not answer for the project (the rule of IT-3)"""
    top = asked_of_git(["rev-parse", "--show-toplevel"], project, one_name, "the root of the repository")
    return host.places_from(project, top, typed)


def _names_left(left: list) -> List[str]:
    """The names that `real` has still to read (SideView._really), in their order: what is left, without the marks that
    stand where the text of a link ends"""
    names: List[str] = []
    waiting = iter(reversed(left))
    for name in waiting:
        if name is None:
            next(waiting)  # the link whose text ends here
        else:
            names.append(name)
    return names


def _fold(name: str, case: bool, forms: bool, ignored: bool = False) -> str:
    """name in the form by which two names are compared: with letter case folded (case), with the Unicode forms of a
    name taken for one (forms), or both (safe_io's form for comparing names by name), and, with ignored, without the
    code points HFS+ ignores. No volume's own table is imitated, and no file is read by such a form. The key that
    FINDS the names spelt alike (safe_io._component_key) drops more; it does not decide"""
    if ignored:
        name = name.translate(_HFS_IGNORED)
    if case and forms:
        return name_key(name)
    if forms:
        return unicodedata.normalize("NFC", name)
    return name.casefold() if case else name


def _twins(shown: str, others: List[str]) -> Untold:
    """The limit of a name git holds beside others this volume may take for one with it: its path, then theirs"""
    return Untold(TWINS.format(name=shown, other=", ".join(others)), kind=TWIN, names=(shown, *others))


_KINDS = {0o100000: "100644", 0o120000: LINK_MODE, 0o040000: TREE}  # the kind of a mode, as git masks it


def _as_git_takes(mode: str) -> str:
    """The mode of an entry as git takes it, by its kind: a file and an entry being merged as they stand, a link, a directory,
    and a submodule for whatever is none of these (a tree written by hand can hold any number). So no entry that git holds is
    "nothing there" to a side"""
    if mode == MERGING or regular(mode):
        return mode
    try:
        return _KINDS.get(int(mode, 8) & 0o170000, SUBMODULE)
    except ValueError:  # digits that are no octal number
        return SUBMODULE


def _closes(rest: str, ends: str) -> bool:
    """Whether rest holds nothing but periods and spaces up to its end or to the first character of ends"""
    for letter in rest:
        if letter in ends:
            return True
        if letter not in ". ":
            return False
    return True


def _ntfs_reads(tail: str, link: bool) -> bool:
    """Whether tail (its ASCII letters lowered) begins, by git's rule for NTFS, with the git directory, or, of a link,
    with `.gitmodules`: the name or an 8.3 short name of it, and after it nothing but periods and spaces up to the
    end, a colon (a stream of the file) or, for the git directory, a backslash"""
    if any(tail.startswith(lead) and _closes(tail[len(lead):], "\\:") for lead in (".git", "git~1")):
        return True
    if not link:
        return False
    if tail.startswith(".gitmodules"):
        return _closes(tail[11:], ":")
    short = tail[:7] == "gitmod~" and tail[7:8] in ("1", "2", "3", "4") or _NTFS_FALLBACK.fullmatch(tail[:8]) is not None
    return short and _closes(tail[8:], ":")


def refused_by_git(name: str, link: bool, hfs: bool, ntfs: bool) -> bool:
    """Whether git refuses to check out an entry of this name (link: the entry is a symbolic link). hfs, ntfs: whether
    core.protectHFS and core.protectNTFS apply. The ONE predicate of it, after git's own rule: verify_path and
    verify_dotfile (git's read-cache.c), is_hfs_dotgit and is_hfs_dotgitmodules (utf8.c), is_ntfs_dotgit and
    is_ntfs_dotgitmodules (path.c):

    - always: `.git` in any ASCII letter case; of a link, `.gitmodules` in any ASCII letter case; `.`, `..`, no name;
    - with hfs: the same two names with the code points HFS+ ignores anywhere in them (_HFS_IGNORED);
    - with ntfs: at the start of the name and after every backslash in it, `.git` or its short name `git~1`, of a link
      `.gitmodules` or a short name of it (`gitmod~1` to `gitmod~4`, _NTFS_FALLBACK), followed by nothing but periods
      and spaces (_ntfs_reads).

    The rule is written as its author knows git's source, which was not read for it; git itself is its judge, for the
    names of test_a_name_git_refuses_to_check_out_is_not_told_and_every_other_path_is_answered"""
    lowered = name.translate(_ASCII_LOWER)
    plain = lowered.translate(_HFS_IGNORED)
    if name in ("", ".", ".."):
        return True
    if "git" not in plain and "~" not in plain:
        return False
    needles = (".git", ".gitmodules") if link else (".git",)
    if lowered in needles or (hfs and plain in needles):
        return True
    starts = [0, *(at + 1 for at, letter in enumerate(lowered) if letter == "\\")]
    return ntfs and any(_ntfs_reads(lowered[start:], link) for start in starts)


class SideView:
    """The view of a side of git: of the index (index: its entries, cli_side_objects.index_entries) or of a revision
    (revision: its commit). objects: the run's reader of git's objects; places: where the run stands; shown: the
    side as a result names it; machine: the view of this machine, asked for a path outside the repository alone;
    platform: the facts of the system the run is on"""

    def __init__(self, objects: Objects, places: host.Places, shown: str, machine: View,
                 revision: Optional[str] = None, index: Optional[Dict[str, Dict[str, Tuple[str, str]]]] = None,
                 platform: host.Platform = host.PLATFORM):
        self.objects, self.places, self.name, self.machine = objects, places, shown, machine
        # the places with nothing told, for every text the walk itself meets (a link's text is never a person's
        # words, also where it is spelt as they were) and for each name `real` asks of
        self._nobodys = places._replace(said=())
        self.revision, self.index, self.platform = revision, index, platform
        self.outside: List[Outside] = []
        self._recorded_outside: set = set()
        self._bytes_from_outside: Dict[str, None] = {}  # the files of read_outside, by this machine's path, in their order
        self.attributes_not_asked = False  # a git that cannot give a revision's attributes: read as git stores it
        self._top_oid: Optional[str] = None
        self._read: Set[str] = set()  # the trees this view has read, by their ids, and their bytes together
        self._tree_bytes = 0
        self._alike: Dict[str, Dict[str, List[str]]] = {}  # of the index's directories, by their paths
        self._folds: Optional[Tuple[Optional[bool], Optional[bool]]] = None
        self._protections: Optional[Tuple[bool, bool]] = None
        self._links: Optional[bool] = None
        self._intents: Optional[frozenset] = None
        self._converted: Dict[str, Optional[str]] = {}
        self._drivers: Dict[str, bool] = {}

    # ------------------------------------------------------------------------------------------ the four questions

    def look(self, path, follow: bool, hint=None) -> Look:
        """What the side holds at path (links followed, or the entry itself), or the error that ended the question"""
        try:
            reached = self._asked(path, host.FOLLOWED if follow else host.NOT_FOLLOWED)
            if reached.host is not None:
                return self.machine.look(reached.host, follow)
            return self._looked(reached)
        except CannotRead:
            raise
        except (OSError, ValueError) as error:
            return Look(None, None, 0, (), error)

    def names(self, directory, keep: Keep) -> Listing:
        """The names of the side's directory that keep takes, or the error that ended the question. A name that can be
        no entry of a checkout here (_one_name, _refused) is left out"""
        try:
            reached = self._asked(directory, host.FOLLOWED)
            if reached.host is not None:
                return self.machine.names(reached.host, keep)
            if reached.mode != TREE:
                raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), os.fspath(directory))
            return Listing(self._listed(reached, keep), None)
        except CannotRead:
            raise
        except (OSError, ValueError) as error:
            return Listing((), error)

    def real(self, path) -> str:
        """Where path really lies: the view's os.path.realpath. The place is host.enter's, asked REAL. Inside the
        repository it is read from the top as that reading reached it (host.Entered.top), by _really; outside, it is
        this machine's path, and recorded. Not as os.path.realpath, it can raise Untold, and a caller owes an answer
        to that: the limit of Windows, a limit of _both_readings_agree, a link of this machine that may not be read
        (NOT_READ), or a bound of the package's own, since a budget that is reached is said (the lead's ruling R19 of
        2026-12-25). The place has a count of steps of its own, apart from that of the names compared.

        On a plain path, for the place after the names that are compared, and above the top, a name stands whose path is
        too long to be asked for, or that this machine refuses to show, as with os.path.realpath; a link that may not be
        read is the one refusal that ends the question there (the lead's ruling R20e of 2026-12-27, 2). A path given
        past a refusal is a guess, and no statement that anything is there. So whoever reads, lists or decides by a path
        of `real` owes `look` of the words themselves first, whose error is the answer, and goes on with the path only
        where `look` of it has the same identity; else the words are what is read"""
        if self.platform.windows:
            raise self._on_windows()
        text = host.absolute(path)
        entered = host.enter(self.places, text, host.REAL, host.Links(self.platform), self.platform)
        if entered.unread:
            raise self._not_read(entered.unread, False, text)
        if entered.where == host.OUTSIDE:
            self._record(path, entered.path)
            return entered.path
        self._both_readings_agree(entered.pairs, None, text)
        return self._really(entered.text, entered.top, host.Links(self.platform), text)[0]

    def _really(self, place: str, reached: str, count: host.Links, asked: str,
                compared: bool = False) -> Tuple[str, bool]:
        """(where place, a path of the repository, really lies, read from the directory reached; whether it stands at,
        or behind, a loop of links whose text was read): the one loop of `real`, name by name. The text of each link
        is read once and its place remembered (seen), and its names are counted in count (asked: the path a limit
        names). A name behind such a loop is not looked up, since the lookup would follow the loop (looped). compared:
        place is the directory before a name that is to be compared, so a name the side cannot tell raises its limit
        there and does not stand (the lead's ruling R18 of 2026-12-25). A name whose path is too long to be asked for is
        such a name once a `..` climbs over it, by that length alone, whatever is there (R20 and R20a); at the end of
        place it stands, and _directory_real_reads asks what is there. So is a directory of this machine that may not be
        entered, and a name in one (NOT_ENTERED). The length is asked first, where such a refusal is met, of its place
        with the names that are left to read of the directory, as they are written: only a text too long ends the
        reading there (R20c, and R20e, 5); separators alone behind a directory are no names in it"""
        left: list = place.split("/")[::-1]
        seen: Dict[str, Optional[str]] = {}
        looped: Set[str] = set()  # the loops that stand, and the names met behind them
        stood: Dict[str, _Name] = {}  # compared: the names that stand for a refusal, as it was first said
        self._read_for(count, place, asked)
        while left:
            name = left.pop()
            if name is None:  # a link's text is resolved: its place is kept
                seen[left.pop()] = reached
            elif name == "..":
                if compared:
                    self._climbs(reached, stood.get(reached), asked)
                reached = os.path.dirname(reached)
            elif name not in ("", "."):
                found = reached + name if reached.endswith(os.sep) else reached + os.sep + name
                text = None
                if reached in looped or seen.get(found, "") is None:
                    looped.add(found)
                else:
                    met = self._met(found, asked, compared)
                    text = met.text
                    if compared and met.refused:
                        stood[found] = met
                        names = _names_left(left)
                        too_long = self.platform.too_long_to_ask("/".join([found, *names]), found)
                        if too_long and (any(names) or met.at != host.CLOSED):
                            raise self._not_by_its_path(too_long, asked)
                if text is None:
                    reached = found  # no link, nothing there, a loop, or one that cannot be told: the name stands
                elif found in seen:
                    reached = seen[found]
                else:
                    self._read_for(count, text, asked)
                    seen[found] = None
                    left.extend((found, None))
                    reached = os.sep if text.startswith("/") else reached
                    left.extend(text.split("/")[::-1])
        return reached, reached in looped

    def _climbs(self, reached: str, stood: Optional[_Name], asked: str) -> None:
        """A `..` before a name that is to be compared climbs over reached, a real path so far whose last name may be
        one that stands: the limit is raised where the side cannot tell where that leads, since the path to reached is
        too long to be asked for, or this machine refuses to show what is there, or every name after it. stood: what was
        found at reached when it was met, where that was a refusal: a link there was not followed, and is said with that
        refusal, though it may be shown by now. A link that stands for a loop is told by the system, and is none; and a
        name of which the system first told something else, such as nothing there, was no refusal, and stands"""
        too_long = self.platform.too_long_to_ask(reached)
        if too_long:
            raise self._not_by_its_path(too_long, asked)
        try:
            there = self._walk(reached, host.NOT_FOLLOWED, self._nobodys)
        except (CannotRead, _NotRead):
            raise
        except (OSError, ValueError):  # what the system, or the side, says there: the name stands, as it did when met
            return
        if there.refused or there.at == host.CLOSED:
            raise self._refused_here(there.host, there.ended, asked)
        if stood is not None and there.at in (host.LINK, host.UNREAD):
            raise self._not_read(there.host, True, asked) if stood.at == host.UNREAD else self._refused_here(
                there.host, stood.error, asked)

    def content(self, path, limit: Optional[int], nofollow: bool, looked: Optional[Look] = None,
                judged: Optional[str] = None) -> bytes:
        """The first limit bytes of the file the side holds at path, as git stores them (whether a checkout holds
        other bytes is converted's question). looked and judged are not used: an object does not change under a read"""
        reached = self._asked(path, host.NOT_FOLLOWED if nofollow else host.FOLLOWED)
        if reached.host is not None:
            data = self.machine.content(reached.host, limit, nofollow, looked, judged)
            if reached.link is None:
                self._bytes_from_outside[reached.host] = None
            return data
        shown = "/".join(reached.parts)
        if reached.mode == LINK_MODE:  # asked not to follow, and a link is there: what the open answers
            raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), os.fspath(path))
        if reached.mode == TREE:
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), os.fspath(path))
        keep = self._size(reached) if limit is None else limit
        return self.objects.read(reached.oid, keep, self.name, shown, index=self.index is not None)[2]

    def leads_outside(self) -> List[str]:
        """The sentence for each link of the side whose text left the repository and was answered by this machine"""
        links = dict.fromkeys(record.link for record in self.outside if record.link is not None)
        return [LEADS_OUTSIDE.format(file=link, side=self.name) for link in links]

    def read_outside(self) -> List[str]:
        """The sentence for each file outside the repository whose bytes this side was given by this machine and to which no
        link of the side led (leads_outside names the link), once for a file, by the path at which this machine was reached.
        Whether a person typed that path is not asked: a sentence that turned on it would be silent for a path that a loader
        hands on in another spelling. A question that read no byte gives none"""
        return [READ_OUTSIDE.format(file=file, side=self.name) for file in self._bytes_from_outside]

    def target_of(self, error: BaseException, others: Iterable["SideView"]) -> Optional[Target]:
        """Who holds the target of a link that this side does not hold: error, what a question of this side met (NothingThere,
        with the link and the place); others, the OTHER sides of the run, at least one, since nobody is no answer of somebody
        who asked nobody. None for an error that names no such link. The one place that decides it, and it reads no file.

        Every other side is asked. One that holds an entry at the place, or has something on the way to it, decides what is
        found there, and goes before one that cannot tell; and one that cannot tell goes before nobody, which is said only
        where every side says plainly that nothing is there. Of several that hold an entry the index is named. Where the place
        holds a `..`, that is not told either: the lookup then turns on directories that git does not hold, and may come to a
        file that it does"""
        # the side itself is no other side, and neither is a second view of its commit, or of the index (whose revision is None)
        asked = tuple(side for side in others if side is not self and side.revision != self.revision)
        if not asked:
            raise ValueError("who holds a link's target is asked of the other sides of the run")
        if not isinstance(error, NothingThere) or error.link is None or error.place is None:
            return None
        link, place = error.link, error.place
        answers = [(side, *side._holds(place)) for side in asked]
        for how in (HOLDS_AN_ENTRY, STANDS_ON_THE_WAY, LEAVES_THE_REPOSITORY):
            holders = [side for side, found, _ in answers if found == how]
            if how == HOLDS_AN_ENTRY:
                holders.sort(key=lambda side: side.index is None)  # the index first, whatever the order of others
            if holders:
                side = holders[0]
                # the change is the index, and the base a revision: of any other two sides the sentence is not true
                said = how == HOLDS_AN_ENTRY and self.index is None and side.index is not None
                return Target(link, place, ANOTHER, side.name, how, TARGET_THE_CHANGE_HOLDS if said else None)
        untold = [(side.name, reason) for side, found, reason in answers if found == CANNOT_BE_TOLD]
        if not untold and ".." in place.split("/"):
            untold = [(None, CLIMBS_OVER_A_NAME)]
        if untold:
            name, reason = untold[0]
            return Target(link, place, CANNOT_BE_TOLD, name, "", TARGET_NOT_TOLD.format(
                place=place, link=link, reason=reason))
        return Target(link, place, NOBODY, None, "", TARGET_NOT_COMPARED)

    def holds_nothing_at(self, path) -> bool:
        """Whether plainly nothing of this side is at path, so that no entry of the side decides what a reader of the disk finds
        there: the lookup, the last name not followed, ends in "nothing there", and it followed no link of the side, also
        none that leads to a directory without the name (a link above the repository is this machine's, and no change writes
        it). Never where a limit is met, where the way leaves the repository, for any other error, or for words that hold a
        `..` (what they lead to can turn on a directory that git does not hold); CannotRead goes up. `look` cannot be asked
        for it: its answer is the same with a link on the way and without one. No question of a loader: nothing is recorded"""
        above, links = host.Links(self.platform), host.Links(self.platform)
        try:
            self._walk(path, host.NOT_FOLLOWED, links=links)
        except CannotRead:
            raise
        except NothingThere:
            entered = host.enter(self.places, host.absolute(path), host.NOT_FOLLOWED, above, self.platform)
            return links.followed == above.followed and ".." not in entered.text.split("/")
        except (OSError, ValueError):
            pass
        return False

    def _holds(self, place: str) -> Tuple[str, str]:
        """(what this side has at place, the target of a link of another side: how it holds it, NOBODY where it says plainly
        that nothing is there, or CANNOT_BE_TOLD; the reason of the last). Asked from the side's own top, the last name not
        followed, and as nobody's words, since a link's text is no person's. No question of a loader: nothing is recorded"""
        links = host.Links(self.platform)
        try:
            reached = self._walk(os.path.join(self.places.real, place), host.NOT_FOLLOWED, self._nobodys, links)
        except CannotRead:
            raise
        except Untold as limit_met:
            return CANNOT_BE_TOLD, limit_met.reason
        except NothingThere as nothing:
            # a link that was followed decides what is found there, also where the directory it leads to lacks the name
            return (STANDS_ON_THE_WAY if nothing.link is not None or links.followed else NOBODY), ""
        except NotADirectoryThere:
            return STANDS_ON_THE_WAY, ""
        except (OSError, ValueError) as met:
            if getattr(met, "link", None) is not None:  # this machine's error, met behind a link of the side (_MetHere)
                return LEAVES_THE_REPOSITORY, ""
            if getattr(met, "errno", None) == errno.ELOOP:
                return STANDS_ON_THE_WAY, ""
            return CANNOT_BE_TOLD, getattr(met, "strerror", None) or str(met)
        if reached.host is not None:
            return LEAVES_THE_REPOSITORY, ""
        return (STANDS_ON_THE_WAY if links.followed else HOLDS_AN_ENTRY), ""

    # --------------------------------------------------------------------------------------------------- the walk

    def _asked(self, path, asking: str) -> _Reached:
        """Where the path of a QUESTION leads (_walk), the question recorded where this machine answered it, with a
        place or with its own error (_MetHere; the lead's ruling R12 of 2026-12-25). The one site where a walk is a
        question: a step of `real` and the reading of a pair are none, and they ask _walk and _arrive"""
        try:
            reached = self._walk(path, asking)
        except _MetHere as met:
            self._record(path, host.absolute(met.filename), met.link)
            raise OSError(met.errno, met.strerror, met.filename) from None  # of the class its number has
        if reached.host is not None:
            self._record(path, reached.host, reached.link)
        if reached.ended is not None:
            raise reached.ended
        return reached

    def _enter_by_the_host(self, places: host.Places, text: str, asking: str, links: host.Links,
                           link: Optional[str] = None, closing: bool = False, separators: int = 0) -> host.Entered:
        """host.enter for this side's walk; an error of this machine that it raises goes up as _MetHere, with link, the
        side's link by whose text the walk left the tree. closing, separators: as host.enter takes them"""
        try:
            return host.enter(places, text, asking, links, self.platform, closing, separators)
        except OSError as met:
            raise _MetHere(met, link) from None

    def _walk(self, path, asking: str, places: Optional[host.Places] = None,
              links: Optional[host.Links] = None) -> _Reached:
        """Where path leads on this side, the one resolver: the place its words name (host.enter; asking: FOLLOWED or
        NOT_FOLLOWED; places: self.places, or those with nothing told), then that place walked in the side's own tree,
        and between the two the names that are to be compared (_both_readings_agree). An answer that is an error is
        raised. links: the count of the links followed, for a caller that reads it afterwards"""
        if self.platform.windows:
            raise self._on_windows()
        text = host.absolute(path)
        if "\0" in text:
            raise ValueError("embedded null byte")
        if not self.platform.takes_path(path):  # the text as it was asked: the system refuses it before any name of it
            raise _MetHere(OSError(errno.ENAMETOOLONG, os.strerror(errno.ENAMETOOLONG), os.fspath(path)))
        links = host.Links(self.platform) if links is None else links
        entered = self._enter_by_the_host(self.places if places is None else places, text, asking, links)
        links.steps = 0  # what was read above the top, before the side is asked, is no step of its walk
        self._both_readings_agree(entered.pairs, links, text)
        if entered.where == host.INSIDE:
            self._read_for(links, entered.text, text)
        return self._arrive(_Way(links), entered, asking, text)

    def _arrive(self, way: _Way, entered: host.Entered, asking: str, asked: str) -> _Reached:
        """Walk from where a path entered, one component at a time in the side's own tree; a text that leaves the
        tree is handed to host.enter again, with nothing told, and continues in the side's tree where it meets the
        top. A path of this machine too long to be asked for is the limit NOT_BY_ITS_PATH, whichever words led there,
        and a link of it that may not be read is the limit NOT_READ.
        The bound of steps is said before that limit, and before an error of this machine's own that was met past it
        (the lead's ruling R20 of 2026-12-26)"""
        while True:
            if entered.where == host.OUTSIDE:
                if entered.too_long:
                    raise self._not_by_its_path(entered.too_long, asked, way.leaving)
                if entered.unread:
                    raise self._not_read(entered.unread, entered.path.rstrip(os.sep) == entered.unread, asked)
                return _Reached(host=entered.path, link=way.leaving, ended=entered.ended, refused=entered.refused,
                                at=entered.at, leads=entered.leads)
            way.inside(entered, self._top())
            arrived = self._inside(way, asking != host.NOT_FOLLOWED, asked)
            if isinstance(arrived, _Reached):
                return arrived
            try:
                entered = self._enter_by_the_host(self._nobodys, arrived, asking, way.links, way.leaving, way.closing,
                                                  way.separators)
            finally:
                self._within_the_steps(way.links, asked)

    def _both_readings_agree(self, pairs: Tuple[str, ...], links: Optional[host.Links], asked: str) -> None:
        """Whether this side reads each of pairs (host.Entered.pairs: names a link above the top wrote and a `..`
        cancelled, in order) as the text does, by which `<names>/<name>/..` is the directory `<names>`. The one walk
        reads a name with the `..` after it, and compared is where it arrives: the limit READ_TWO_WAYS is raised for
        the first that is read otherwise, and where that walk ends in a limit of the side, that limit. The words
        behind the `..` are no part of what is compared. The rules are the lead's rulings R16 and R18 of 2026-12-25.

        links: the count of the question, for every question but `real`. The names before a name are read twice, by
        themselves and with the name after them, and are counted once. None for `real`: a name is then compared from
        the directory `real` itself comes to (_directory_real_reads), and its links are counted from nought.

        Where the names before a name lead to no directory, nothing is compared, and the reading goes on: they are
        still a part of the place, or of the next pair. Where they lead to a path too long to be asked for, through a
        link that may not be read, or to a place this machine refuses to show, the question ends there (R20a, R20d): a
        second look at the place could be given what the first was refused, and the name would not be compared"""
        steps = 0
        for name in pairs:
            before, _, last = name.rpartition("/")
            count = host.Links(self.platform, steps) if links is None else links
            before_it, made, climb, names_read = count.followed, count.steps, name + "/..", name + "/.."
            if links is None:
                kept, unread, _ = self._directory_real_reads(before, count, asked)
                if kept is not None:  # from that directory, whose names were counted as they were read
                    names_read = last + "/.."
                    climb = "/".join([*(kept.parts if kept.host is None else [kept.host]), names_read])
            else:
                self._read_for(count, before, asked)
                kept, unread, refused = self._directory_at(count, before, asked, closing=True)
                self._within_the_steps(count, asked)
                if isinstance(unread, Untold) and (unread.kind == NOT_BY_ITS_PATH or (
                        isinstance(unread, _NotRead) and not unread.itself)):
                    raise unread
                if refused is not None:  # this machine's own error is the answer, and is recorded (_asked)
                    raise _MetHere(unread)
                if kept is not None:  # they are read again, with the name after them, and count then
                    count.steps = made
            of_the_names_before, count.followed = count.followed - before_it, before_it
            if isinstance(unread, _NotRead) and unread.itself:  # the name is looked up in a link that may not be read
                raise self._two_ways(name, before, f"it cannot be looked up ({unread.reason})")
            if kept is not None:
                self._read_for(count, names_read, asked)
                climbed, fault, _ = self._directory_at(count, climb, asked)
                self._within_the_steps(count, asked)
                if isinstance(fault, Untold) and not isinstance(fault, _NotRead):
                    raise fault
                if fault is not None or not self._one_directory(kept, climbed):
                    raise self._two_ways(name, before, self._found_instead(kept, fault, climbed))
                count.followed -= of_the_names_before
            steps = count.steps

    def _directory_real_reads(self, before: str, count: host.Links, asked: str) -> _There:
        """The directory at before, a path of the repository, as `real` reads it (_really), or nothing where it comes to
        none. That what it comes to is a directory is asked by one lookup with a count of its own. `real` leaves a
        link unread whose place is too long to be looked up whole (_met). In the side's tree this lookup goes
        name by name and can then meet it; of this machine it ends in the limit NOT_BY_ITS_PATH: so a limit of this
        lookup is raised too (the rows of a long place in the table MET), but for a link that may not be read and is
        itself the directory. Where this machine refuses to show what is there, that is not told either"""
        reached, in_a_loop = self._really(before, self.places.real, count, asked, compared=True)
        if in_a_loop:
            return _There()
        there = self._directory_at(host.Links(self.platform), reached, asked, closing=True)
        if isinstance(there.fault, Untold) and not getattr(there.fault, "itself", False):
            raise there.fault
        if there.refused is not None:
            raise self._refused_here(there.refused, there.fault, asked)
        return there

    def _directory_at(self, links: host.Links, place: str, asked: str, closing: bool = False) -> _There:
        """The directory at place by the one walk, every link followed and counted in links; or the error a lookup of it
        meets. place: a path of the repository, or an absolute path of this machine, which host.enter places with
        nothing told; its own names are the caller's to count. closing: a directory is asked for by no character of
        place, so that its bytes are its own. Where the walk leaves the repository, this machine's view says whether a
        directory is there"""
        try:
            closes = closing and place != ""
            entered = self._enter_by_the_host(
                self._nobodys, place, host.FOLLOWED, links, closing=closing) if place.startswith("/") else host.Entered(
                host.INSIDE, place + "/" if closes else place, host.BY_TEXT, closing=closes)
            reached = self._arrive(_Way(links), entered, host.FOLLOWED, asked)
        except CannotRead:
            raise
        except (OSError, ValueError) as error:
            return _There(fault=error)
        if reached.host is None:
            return _There(reached)
        if reached.ended is not None:
            return _There(fault=reached.ended, refused=reached.host if reached.refused else None)
        looked = self.machine.look(reached.host, True)
        if looked.error is not None:
            told = isinstance(looked.error, FileNotFoundError)
            return _There(fault=looked.error, refused=None if told else reached.host)
        if looked.kind != DIRECTORY:
            return _There(fault=NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), reached.host))
        return _There(reached)

    def _one_directory(self, one: _Reached, other: _Reached) -> bool:
        """Whether two walks arrived at one directory: of the side, or of this machine (whose closing separator is no
        difference, nor another spelling of its name). Where this machine refuses to say it, they are not one"""
        if one.host is None or other.host is None:
            return one.host is None and other.host is None and one.parts == other.parts
        if one.host.rstrip(os.sep) == other.host.rstrip(os.sep):
            return True
        identity = self.machine.look(one.host, True).identity
        return identity is not None and identity == self.machine.look(other.host, True).identity

    @staticmethod
    def _found_instead(kept: _Reached, fault: Optional[BaseException], climbed: Optional[_Reached]) -> str:
        """What the side has at a name that is read two ways, as the reason of the limit says it (kept: the directory
        the name is looked up in; climbed: where the `..` after it arrived, None where it met fault)"""
        if climbed is not None:
            place = "/".join(climbed.parts) if climbed.host is None else climbed.host
            return f"a link is there, and the `..` after it leads to {place or 'the top of the repository'}"
        if kept.host is not None and isinstance(fault, (NotADirectoryError, FileNotFoundError)):
            return "outside the repository " + ("a file is there, or on its way" if isinstance(
                fault, NotADirectoryError) else "nothing is there, or where it leads")
        if isinstance(fault, NotADirectoryThere):
            return "a file is there" if fault.link is None else (
                f"a link is there, and a file, {fault.place}, is on its way")
        if isinstance(fault, NotADirectoryError):  # met by this machine
            return "a link is there that leads out of the repository, and a file is on its way"
        if isinstance(fault, NothingThere):
            return "nothing is there" if fault.link is None else (
                f"a link is there that leads to {fault.place}, where nothing is")
        if isinstance(fault, FileNotFoundError):
            return "it leads out of the repository, to a place where nothing is"
        if getattr(fault, "errno", None) == errno.ELOOP:
            return "more links are there than one lookup follows"
        return f"it cannot be looked up ({getattr(fault, 'strerror', None) or fault})"

    def _on_windows(self) -> Untold:
        """The one stated limit of a side on Windows: it is about every path, and names none"""
        return Untold(NOT_READ_ON_WINDOWS.format(side=self.name), kind=ON_WINDOWS)

    def _inside(self, way: _Way, follow_last: bool, asked: str):
        """Walk the components left in the side's tree: where the walk arrives (_Reached), or this machine's path by
        which it left the tree (a `..` at the top, a link's absolute text)"""
        while way.left:
            name, origin = way.next()
            if name in ("", "."):
                continue
            if name == "..":
                if not way.parts:
                    way.leaving = origin
                    return way.rest(os.path.dirname(self.places.real))
                way.parts.pop()
                way.oids.pop()
                continue
            if not self.platform.takes_name(name):
                raise OSError(errno.ENAMETOOLONG, os.strerror(errno.ENAMETOOLONG), asked)
            found = self._find(way.parts, way.oids[-1], name)
            if found is None:
                raise NothingThere(errno.ENOENT, os.strerror(errno.ENOENT), asked, origin,
                                   None if origin is None else way.place_named(name))
            held, mode, oid = found[0], _as_git_takes(found[1]), found[2]
            link = self._shown(way.parts, held)
            if self._refused(held, mode):
                raise Untold(REFUSED_BY_GIT.format(name=link), kind=REFUSED_NAME, names=(link,))
            if mode in (TREE, SUBMODULE):
                way.parts.append(held)
                way.oids.append(oid if mode == TREE else _IN_A_SUBMODULE)
            elif mode == MERGING:
                raise Untold(MERGING_REASON, kind=MERGING_ENTRY, names=(link,))
            elif mode == LINK_MODE:
                text = self._text(oid, link)
                if not (way.left or way.closing or follow_last):
                    return _Reached((*way.parts, held), mode, oid)
                way.links.follow(asked, text, way.left)
                self._within_the_steps(way.links, asked)
                way.frames.append((len(way.left), link))
                if text.startswith("/"):
                    way.leaving = link
                    return way.rest(text)
                way.left.extend(text.split("/")[::-1])
            elif way.left or way.closing:  # a file with a name, a `.`, a `..` or a closing separator after it
                raise NotADirectoryThere(errno.ENOTDIR, os.strerror(errno.ENOTDIR), asked, link, origin)
            else:
                return _Reached((*way.parts, held), mode, oid)
        return _Reached(tuple(way.parts), TREE, way.oids[-1])

    def _read_for(self, links: host.Links, text: str, asked: str) -> None:
        """The names of text are read for the question of the path asked: steps, within their bound"""
        links.read(text)
        self._within_the_steps(links, asked)

    def _within_the_steps(self, links: host.Links, asked: str) -> None:
        """The limit of a question of more steps than one makes is raised, for the path asked"""
        if links.steps <= STEPS:
            return
        shown = self._as_asked(asked)
        raise Untold(over_budget_words("steps of a side's walk"), over_budget_cut(
            shown, "steps of a side's walk", self._not_told()), OVER_A_BOUND, (shown,))

    def _not_by_its_path(self, length: int, asked: str, link: Optional[str] = None) -> Untold:
        """The limit of a walk for the path asked that came to a path of length bytes, longer than this system takes;
        link: the side's link by whose text it left the repository"""
        shown = self._as_asked(asked)
        return Untold(NOT_BY_ITS_PATH_SAID.format(
            asked=shown, side=self.name, length=length, most=self.platform.path_bytes - 1),
            kind=NOT_BY_ITS_PATH, names=(shown,) if link is None else (shown, link))

    def _refused_here(self, place: str, error: Optional[BaseException], asked: str) -> Untold:
        """The limit of a walk for the path asked that came to place, which this machine refuses to show, with error;
        None: a directory that may not be entered"""
        shown = self._as_asked(asked)
        if error is None or getattr(error, "errno", None) == errno.EACCES:
            return Untold(NOT_ENTERED_SAID.format(asked=shown, side=self.name, place=place), kind=NOT_ENTERED,
                          names=(shown,))
        return Untold(REFUSED_HERE_SAID.format(asked=shown, side=self.name, place=place, words=getattr(
            error, "strerror", None) or error), kind=REFUSED_HERE, names=(shown,))

    def _not_read(self, link: str, itself: bool, asked: str) -> _NotRead:
        """The limit of a walk for the path asked that came to link, a link of this machine that may not be read"""
        return _NotRead(NOT_READ_SAID.format(asked=self._as_asked(asked), side=self.name, link=link), link, itself)

    def _two_ways(self, name: str, before: str, found: str) -> Untold:
        """The limit of a name that is read two ways, looked up in the directory before; found: what the side has"""
        return Untold(READ_TWO_WAYS_SAID.format(name=name, place=before or "the top of the repository", side=self.name,
                                                found=found), kind=READ_TWO_WAYS, names=(name,))

    def _as_asked(self, asked: str) -> str:
        """The path asked as a limit names it: from the project's directory where its text begins so"""
        shown = host.below(self.places.project, asked)
        return asked if shown is None else shown or "."

    def _top(self) -> str:
        """The tree of the side's top ("" for the index, whose directories are listed by their paths)"""
        if self._top_oid is None:
            self._top_oid = "" if self.index is not None else self.objects.tree_of(self.revision, self.name)
        return self._top_oid

    def _entries(self, parts, oid: str) -> Dict[str, Tuple[str, str]]:
        """{name: (mode, object id)} of the side's directory at parts, or the limit that keeps it from being read: a
        submodule's inside, the cap of one tree object, the bound of the trees one view reads (the size is asked
        first, and each view counts for itself, so that no view's answer turns on what another one read). A tree is
        parsed once a run, for every view of it (Objects.tree)"""
        shown = "/".join(parts)
        if oid == _IN_A_SUBMODULE:
            raise Untold(SUBMODULE_ON_THE_WAY, kind=IN_SUBMODULE, names=(shown,))
        if self.index is not None:
            return self.index.get(shown, {})
        if self.objects.over_the_cap(oid, self.name, shown):
            raise Untold(over_budget_words("tree objects of a side"), over_budget_cut(
                shown, "tree objects of a side", self._not_told()), OVER_A_BOUND, (shown,))
        if oid not in self._read:
            size = self.objects.size(oid, self.name, shown, kind="tree")
            if self._tree_bytes + size > limit("trees a side reads"):
                raise Untold(over_budget_words("trees a side reads"), over_budget_cut(
                    shown, "trees a side reads", self._not_told()), OVER_A_BOUND, (shown,))
            self._read.add(oid)
            self._tree_bytes += size
        return self.objects.tree(oid, self.name, shown)

    def _not_told(self) -> str:
        """What a bound of the walk leaves short, as the record of its cut says it"""
        return f"what {self.name} holds there is not told"

    # ----------------------------------------------------------------------- D5: a name folding could change

    def _find(self, parts, oid: str, name: str) -> Optional[Tuple[str, str, str]]:
        """(the name git holds, its mode, its object id) of name in the side's directory at parts; None when the side
        holds no entry by it. A name is looked up by its exact bytes; what another name of the directory that this
        volume may take for the same makes of the answer is the rule of the designer's letter 1 (c) of 2026-12-23, and
        its cases are the rows of SPELLINGS in the table. An entry the index lists only as an intent to add is no
        entry of the side"""
        entries = self._entries(parts, oid)
        if not self._one_name(name):
            return None
        held = entries.get(name)
        found = None if held is None else (name, *held)
        one, may = self._taken_for_one(parts, oid, entries, name)
        if may != one:
            raise self._not_recorded(parts, name, may, held is not None)
        if one and held is None and len(one) == 1 and self._folding()[0] and \
                one[0].translate(_ASCII_LOWER) == name.translate(_ASCII_LOWER):
            found = (one[0], *entries[one[0]])
        elif one:
            others = [self._shown(parts, other) for other in one]
            if held is None:
                raise Untold(SPELT_OTHERWISE.format(other=", ".join(others)), kind=SPELT_ANOTHER_WAY,
                             names=tuple(others))
            raise _twins(self._shown(parts, name), others)
        return None if found is None or self._intended(parts, *found) else found

    def _taken_for_one(self, parts, oid: str, entries, name: str) -> Tuple[List[str], List[str]]:
        """(the other names of the directory that this volume takes for one with name by what git's record SAYS it
        folds, the other names it MAY take for one: also by a kind of folding whose key is not set, and by the code
        points HFS+ ignores, whatever the record says), each sorted: none where the directory holds no name spelt
        alike on any system; git is asked only when such a name is met. The names of a tree that are spelt alike are
        found once a run, for every view of it (Objects.alike); those of the index's directories, once a view"""
        store, key = (self.objects.alike, oid) if self.index is None else (self._alike, "/".join(parts))
        if key not in store:
            alike: Dict[str, List[str]] = {}
            for other in entries:
                alike.setdefault(_component_key(other), []).append(other)
            store[key] = alike
        twins = [other for other in store[key].get(_component_key(name), ()) if other != name]
        if not twins:
            return [], []
        case, forms = self._folding()
        said = sorted(other for other in twins if (case or forms) and _fold(other, bool(case), bool(forms)) ==
                      _fold(name, bool(case), bool(forms)))
        may_case, may_forms = case is not False, forms is not False
        may = sorted(other for other in twins if _fold(other, may_case, may_forms, True) ==
                     _fold(name, may_case, may_forms, True))
        return said, may

    def _not_recorded(self, parts, name: str, may: List[str], held: bool) -> Untold:
        """The limit where the readings of git's record differ for name (the designer's letter 1 (c) of 2026-12-23).
        Its words say why, by one rule (the sixth look's k1bsf-3): each other name is looked at by itself, the code
        points HFS+ ignores left out, and a key that is not set is named where, for one of them, turning it on or off
        changes whether the two names are taken for one. The code points themselves are named where a name of may is
        one with name only without them"""
        case, forms = self._folding()
        cases, all_forms = ((True, False) if key is None else (key,) for key in (case, forms))

        def one(other: str, fold_case: bool, fold_forms: bool, ignored: bool = True) -> bool:
            return _fold(other, fold_case, fold_forms, ignored) == _fold(name, fold_case, fold_forms, ignored)
        by_case = any(one(other, True, kept) != one(other, False, kept) for other in may for kept in all_forms)
        by_form = any(one(other, kept, True) != one(other, kept, False) for other in may for kept in cases)
        why = [UNSET_KEY.format(key=key) for key, value, bears in (
            ("core.ignorecase", case, by_case), ("core.precomposeunicode", forms, by_form)) if value is None and bears]
        if not all(one(other, case is not False, forms is not False, ignored=False) for other in may):
            why.append(IGNORED_CHARACTERS)
        others = [self._shown(parts, other) for other in may]
        if held:
            return Untold(NOT_RECORDED_TWINS.format(name=self._shown(parts, name), other=", ".join(others),
                                                    why="; ".join(why)), kind=MAY_BE_TWINS,
                          names=(self._shown(parts, name), *others))
        return Untold(NOT_RECORDED_ONLY_AS.format(other=", ".join(others), why="; ".join(why)), kind=MAY_BE_SPELT,
                      names=tuple(others))

    def _folding(self) -> Tuple[Optional[bool], Optional[bool]]:
        """(whether this volume folds letter case, whether it takes the Unicode forms of a name for one), by git's own
        record of the repository's volume (core.ignorecase, core.precomposeunicode). A key that is not set is NOT
        KNOWN (None), on every system (the designer's letter 1 (c) of 2026-12-23)"""
        if self._folds is None:
            self._folds = (self._record_of("core.ignorecase"), self._record_of("core.precomposeunicode"))
        return self._folds

    def _recorded(self, key: str, default: bool) -> bool:
        said = self._record_of(key)
        return default if said is None else said

    def _record_of(self, key: str) -> Optional[bool]:
        """What git's record of the repository says of the key: true, false, or None where it is not set"""
        return asked_of_git(["config", "--type=bool", "--get", key], self.objects.top, true_or_false, key,
                            absent=1)

    def _one_name(self, name: str) -> bool:
        """Whether name can be the name of one entry on this system (host.Platform: separators, takes_name)"""
        return not any(separator in name for separator in self.platform.separators) and self.platform.takes_name(name)

    def _refused(self, name: str, mode: str) -> bool:
        """Whether git refuses to check out the entry of this name and mode on this system (refused_by_git), by git's
        record of the two protections, asked once a view and only for a name they decide. Where a key is not set,
        core.protectHFS is the platform's (host.Platform.protects_hfs) and core.protectNTFS is true"""
        link = mode == LINK_MODE
        if not refused_by_git(name, link, True, True):
            return False
        if refused_by_git(name, link, False, False):
            return True
        if self._protections is None:
            self._protections = (self._recorded("core.protectHFS", self.platform.protects_hfs),
                                 self._recorded("core.protectNTFS", True))
        return refused_by_git(name, link, *self._protections)

    @staticmethod
    def _shown(parts, name: str) -> str:
        return "/".join([*parts, name])

    # ------------------------------------------------------------------------------------- what an entry is

    def _text(self, oid: str, link: str) -> str:
        """The text of the side's link, or the limit that keeps it from being told: git's record says that links are
        not made here, or the text is no path on every system (empty, holding NUL, or longer than TEXT_MAX bytes; its
        size is asked first)"""
        if self._links is None:
            self._links = self._recorded("core.symlinks", True)
        if not self._links:
            raise Untold(LINKS_NOT_MADE, kind=NO_LINKS_HERE, names=(link,))
        index = self.index is not None
        if 0 < self.objects.size(oid, self.name, link, index=index) <= TEXT_MAX:
            data = self.objects.read(oid, TEXT_MAX, self.name, link, index=index)[2]
            if b"\0" not in data:
                return git_text(data)
        raise Untold(NO_PATH, kind=NOT_A_PATH, names=(link,))

    def _size(self, reached: _Reached) -> int:
        """The size of the side's file or link, by git's own word: its bytes do not cross the pipe for it, so a
        reader can refuse a file by its size before it reads one byte of it"""
        return self.objects.size(reached.oid, self.name, "/".join(reached.parts), index=self.index is not None)

    def _looked(self, reached: _Reached) -> Look:
        identity = ("git", "/".join(reached.parts))
        if reached.mode == TREE:
            return Look(DIRECTORY, identity, 0, (reached.oid, 0, 0, 0), None)
        size = self._size(reached)
        return Look(LINK if reached.mode == LINK_MODE else FILE, identity, size, (reached.oid, size, 0, 0), None)

    def _listed(self, reached: _Reached, keep: Keep) -> Tuple[str, ...]:
        entries = self._entries(reached.parts, reached.oid)
        names = kept((name for name in entries if self._one_name(name) and not self._refused(
            name, _as_git_takes(entries[name][0]))), keep)
        for name in names:
            one, may = self._taken_for_one(reached.parts, reached.oid, entries, name)
            if may != one:
                raise self._not_recorded(reached.parts, name, may, True)
            if one:  # which of the names a checkout lists cannot be told from git
                raise _twins(self._shown(reached.parts, name), [self._shown(reached.parts, other) for other in one])
        return tuple(name for name in names if not self._intended(reached.parts, name, *entries[name]))

    def _intended(self, parts, name: str, mode: str, oid: str) -> bool:
        """Whether the index lists the entry only as an intent to add (git add -N of a file or of a link): it holds
        the empty blob there and a commit does not record it. Read from the entries' own flags in the index, never
        from the working tree: the whole index is asked once, and only when an empty file or link of it is met"""
        if self.index is None or oid not in EMPTY_BLOBS or not (regular(mode) or mode == LINK_MODE):
            return False
        if self._intents is None:
            self._intents = frozenset(self._intents_of_the_index())
        return self._shown(parts, name) in self._intents

    def _intents_of_the_index(self) -> List[str]:
        """The paths of the index that are intents to add. An answer that is not whole stops the command (_intents): what
        the index holds is then not told"""
        return asked_of_git(["ls-files", "--debug", "-s", "-z"], self.objects.top, _intents, "the index")

    # ------------------------------------------------------------------- D8: a file its checkout would convert

    def converted(self, path) -> Optional[Untold]:
        """Whether a checkout of the side holds the file at path otherwise than git stores it: the limit, with its
        reason, where the side's OWN attributes (never the working tree's, which the change writes) give the file a
        filter with a command on this machine, or another encoding than UTF-8. A limit of the side that is met on the
        way is handed back in its place. None says only that no conversion was found: for a path that leads to no file
        of the side, or whose lookup ends in an error of the system, look says what is there; and a git that cannot
        give a revision's attributes is remembered (attributes_not_asked). A question of its own, apart from content:
        it belongs where the bytes of a file are found to differ between two rule sets (line L3 asks it there), and
        costs one `git check-attr` (kept), which converted_each asks once for the files of a whole set"""
        return self.converted_each([path])[0]

    def converted_each(self, paths: Iterable) -> List[Optional[Untold]]:
        """What converted answers for each of paths, in their order, with one `git check-attr` for all their files that it
        was not asked about before; none where there is no such file"""
        found = [self._file_to_convert(path) for path in paths]
        files = [file for file in dict.fromkeys(each for each in found if isinstance(each, str)) if file not in self._converted]
        if files:
            self._converted.update(self._conversions(files))
        return [each if not isinstance(each, str) else None if self._converted[each] is None else Untold(
            self._converted[each], kind=CONVERTED, names=(each,)) for each in found]

    def _file_to_convert(self, path) -> Union[str, Untold, None]:
        """The file of the side that path leads to, by its path in the repository; the limit met on the way; None for no file"""
        try:
            reached = self._asked(path, host.FOLLOWED)
        except CannotRead:
            raise
        except Untold as untold:
            return untold
        except (OSError, ValueError):
            return None
        return "/".join(reached.parts) if reached.host is None and regular(reached.mode) else None

    def _conversions(self, files: List[str]) -> Dict[str, Optional[str]]:
        """{file: the reason of its limit, or None} for files of the side, each named once. Their paths go to git by standard
        input: so their number has no bound, and git reads each as the bytes it holds. A ValueError for a view whose revision is
        no full id: git could read it as an option (cli_git.full_id)"""
        source = ["--cached"] if self.index is not None else ["--source", full_id(self.revision)]
        told = asked_of_git(["check-attr", "-z", *source, "--stdin", *_CONVERTING], self.objects.top,
                            lambda out: attributes(out, files, _CONVERTING), "the attributes of a file",
                            absent=129,  # git's usage error, for an option it does not know
                            given=b"".join(os.fsencode(file) + b"\0" for file in files))
        if told is None:
            self.attributes_not_asked = True
            return dict.fromkeys(files)
        return {file: self._conversion(*(told[file][name] for name in _CONVERTING)) for file in files}

    def _conversion(self, driver: str, encoding: str) -> Optional[str]:
        if encoding.lower() not in _NOT_AN_ENCODING:
            return IN_ANOTHER_ENCODING
        if driver not in ("unspecified", "unset", "set") and self._runs(driver):
            return THROUGH_A_FILTER.format(driver=driver)
        return None

    def _runs(self, driver: str) -> bool:
        """Whether a command of this machine's configuration runs for the filter at a checkout (smudge or process)"""
        if driver not in self._drivers:
            self._drivers[driver] = any(
                (asked_of_git(["config", "--get", key], self.objects.top, command, key, absent=1) or "").strip()
                for key in (f"filter.{driver}.smudge", f"filter.{driver}.process"))
        return self._drivers[driver]

    # ------------------------------------------------------------------------ this machine, and the real path

    def _record(self, path, reached: str, link: Optional[str] = None) -> None:
        """Record that this machine answered a question about path (Outside), once for one record"""
        record = Outside(os.fspath(path), reached, link)
        if record not in self._recorded_outside:
            self._recorded_outside.add(record)
            self.outside.append(record)

    def _met(self, place: str, asked: str, compared: bool = False) -> _Name:
        """What is at place (a real path so far, and one more name), for the one loop of `real`. A link of this machine
        that may not be read is raised (NOT_READ) but where compared, at that link itself, which may be the whole
        directory before the name. compared: place is on the way to a name that is to be compared, so what the side
        cannot tell is raised too; a bound of the package's own (it carries a cut) is always raised (the lead's ruling
        R19 of 2026-12-25). asked: the path a limit names. The one resolver answers, the last name not followed and
        nothing told, since a name `real` meets is no person's word; this machine is asked for a place outside the
        repository alone"""
        try:
            reached = self._walk(place, host.NOT_FOLLOWED, self._nobodys)
            if reached.host is None:
                return _Name(self._text(reached.oid, "/".join(reached.parts)) if reached.mode == LINK_MODE else None)
        except CannotRead:
            raise
        except _NotRead as met:
            raise self._not_read(met.names[0], met.itself, asked) from None
        except Untold as limit_met:
            if compared or limit_met.cut is not None:
                raise
            return _Name()
        except (OSError, ValueError):
            return _Name()
        if reached.at == host.UNREAD and not compared:
            raise self._not_read(reached.host, True, asked)
        return _Name(reached.leads, reached.refused or reached.at in (host.CLOSED, host.UNREAD), reached.at,
                     reached.ended)
