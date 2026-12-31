"""
Result notes - what a check did not use of the project, named in its result (the designer's sentences of 2026-12-12:
"non-regular non-source files refused with a warning", "Each is either 'cannot be loaded' or 'not used, and said so'",
and, whole: "The recurring condition is the one you already wrote into the list: a pattern dropped, a budget reached or
a file not used must be **named in the result**, never dropped in silence."; the lead's rulings of 2026-12-18 on M1 of
the second look and on ruling A of the third look at line R-C)

A result names what the readers of ITS OWN check refused or cut: the reads that check made and the reads of the kept
things it uses. One mechanism carries them, the collector in hand:
- every road opens one (core_road.road(): a command, an MCP tool call, a call of the API), and a check within a check
  opens its own (check_in_hand), which gives its notes to the outer one when it ends;
- the one reader of repository files hands every refusal of a kind marked `named` to the collector in hand
  (note_in_hand), and does nothing else with it;
- the OWNER of a thing kept beyond one check (the scan's detection, the scan's map) collects the notes of its build and
  keeps them with the thing, in the one place it stores it; handing the thing out hands its notes (hand()).
So a note is as old as the data the check used: there is no store of notes for the process, no rule of freshness of
its own and no cap that drops a note in silence.

A note is text only: a sentence, with any measure and limit in its words, never the contents of a file and never a
path of this machine. Every note leaves this module (notes_in_hand, its one exit) as visible.visible writes it: a
control character, a line feed or a format character is written as its escape, on one line.

A cut (design K3, "a reader's cut is recorded once and named in the result", Shape B, with the lead's ruling of
2026-12-19) is the one record of a check that ran on less than the file holds: Cut, whose note() is the one place its
sentence is made. It comes in by two ways: a reader of a file's own content keeps its cuts on the scan entry
(file_info.FileInfo.cuts, each as Cut.as_entry gives it), and a step of a check hands one to the collector in hand
(cut). The collector keeps the record beside its note, so the notes are made as before, and gives the records by one
exit (cuts_in_hand), from which a check's result takes them (core.CheckResult.skips).

Whose a record is, is judged in one place, of_the_file (design K6, section 2.2, "The one judge", with the lead's ruling
of its section 8, points 6 to 9): a record belongs to the entry of file F when its file is F; a record with no file, or
another file's, is not F's own. It reads the record's field and stores nothing; an answer of many results asks it
where it gives each entry its own (the MCP tool check_project: the designer's answer 9 (c) of 2026-12-22).

This module imports only visible (which imports nothing from Headrace), so every module (the one reader of repository
files first) can hand it a note.
"""

import contextlib
import threading
from contextvars import ContextVar
from typing import Callable, Dict, Iterable, Iterator, NamedTuple, Optional, Tuple, Union

from .visible import visible


# Why a check ran on less, a closed list: a row of budgets.TABLE reached (budget); a file not read, of a kind of
# repository_files.FILE_KINDS marked named (not_read); a step of a check that did not run (step_not_run); an error met
# while an input was read (error); a role a file is given that switches checks off (role); content not read as its
# language reads it (not_as_language); and one that is no cut: an entry of the rules file decided what an import loads
# (stated), and nothing was left unread
CAUSES = ("budget", "not_read", "step_not_run", "error", "role", "not_as_language", "stated")
# The rules of the records of that cause, the keys of the entries (checkers.stated_imports). No exemption of a file leaves
# them out: one record speaks for the imports of many files (config_exemptions.exempt_cut)
STATED_RULES = ("import_roots", "installed_names")
# The rule of the one record that is no cut of what a check read: the commit-time dependency cycle step that did not run
# (core_cycles.not_run_record). No exemption of a file leaves it out (config_exemptions.exempt_cut)
COMMIT_STEP = "commit-time cycle step"
# The rule of the record of a commit whose cycle step cannot tell an old cycle from a new one, since the scan cannot read a
# file of the old side, where no changed file can take the finding, or where the commit counts the cycle as old
# (cli_cycles.place_unread); no exemption leaves it out either. Not COMMIT_STEP, whose files are changed files of which the
# NEW content was not read (cli_cycles.note_the_rest)
OLD_SIDE = "old side of the commit-time cycle step"
# The rule of the same record of code about to be written, whose old side is the last scan (core_cycles._hand_undetermined): an
# exemption of the file covers it, as it covers the finding of a cycle that the write closes
OLD_SCAN = "old side of the cycle step"
# The rule of the record of code about to be written that still holds a merge conflict, over a file on the disk that holds one
# (core.CoreChecker._hand_open_conflict): the check had the whole text, or, of Python, one that its parser refuses for the marks
OPEN_CONFLICT = "open merge conflict in the text"
# The causes whose words name the file themselves, in the place their reader has always put it: a file not read
# (repository_files.Refusal.words: "cannot read <file>: <reason>", "<file> is larger than <cap> bytes"), so that its
# note does not name the file again before them (its source, the file, is a field all the same)
NAMED_IN_THE_WORDS = ("not_read",)


class _CutFields(NamedTuple):
    """The fields of a cut; the first of them (ENTRY_FIELDS), in their order, are its list on a scan entry
    (Cut.as_entry); a cached entry is read by the code that wrote it alone (derived.program_token)"""
    cause: str  # one of CAUSES
    rule: str  # the row the cut is decided by: a budget's name in budgets.TABLE, a kind of FILE_KINDS, a cause's row
    words: str  # why, in the words of that row, as its owner gives them for this cut (budgets.over_budget_words)
    consequence: str = ""  # what is not used because of it, as the reader says it ("" when the words say it all)
    # the checks left short, by their KIND names (core_findings); () for every check, and in the record of an open merge conflict
    # (OPEN_CONFLICT) for none that was cut where the text could be read: its words say which case it is
    checks: Tuple[str, ...] = ()
    file: str = ""  # the file whose checks ran on less (project-relative); "" when no one file
    source: str = ""  # the input that was read on less when it is not that file (a manifest, a marker file)
    covers: str = ""  # a directory or file whose checks the cut switches off; "" for none
    at: Optional[int] = None  # the line it was met at
    limit: Optional[int] = None  # the limit reached
    measure: Optional[int] = None  # what was reached
    files: Tuple[str, ...] = ()  # every file, where the words count cuts, in one file or in several; never on an entry


# The fields a scan entry keeps: all but files, which only a record that counts cuts of the edges has (resolution.edge_cut),
# made when an output is, so that no entry ever holds it
ENTRY_FIELDS = tuple(name for name in _CutFields._fields if name != "files")


class Cut(_CutFields):
    """A check that ran on less than the file holds: reading source (or file) for checks of file, a reader stopped short
    by rule, for cause; what those checks did not get is consequence. Hashable (checks and files are always tuples) and
    made only with a cause of CAUSES and with its words"""
    __slots__ = ()

    def __new__(cls, *args, **kwargs):
        made = super().__new__(cls, *args, **kwargs)
        if made.cause not in CAUSES:
            raise ValueError(f"a cut's cause is one of {', '.join(CAUSES)}, not {made.cause!r}")
        if not made.words:
            raise ValueError("a cut says why in the words of its row: words is given")
        if type(made.checks) is tuple and type(made.files) is tuple:
            return made
        return made._replace(checks=tuple(made.checks), files=tuple(made.files))

    def note(self, shown=None) -> str:
        """The cut's sentence, the one place it is made: the file (the source, else the file), its words and what is not
        used, as a budget reached has always been said (budgets.say_over_budget); a cause whose words name the file
        (NAMED_IN_THE_WORDS) is not preceded by it. The path stands whole at any length: it is the only way to find
        the source in a text that has no key for the file (the designer's letter 8 (a) of 2026-12-24, a stated exception
        to the 48 characters of a list of names). shown writes it (the notes of generate_rules quote it: design K12, line
        Q); as it is otherwise"""
        place = "" if self.cause in NAMED_IN_THE_WORDS else (self.source or self.file)
        place = shown(place) if place and shown is not None else place
        said = f"{place}: {self.words}" if place else self.words
        return f"{said}; {self.consequence}" if self.consequence else said

    def line(self, shown=None) -> str:
        """The note as an output gives it, on one line: each control or format character of a name as its escape
        (visible.visible): what its key note and a note of the edges hold. A line of skipped_checks is the same string,
        whether made here or by visible(record.note()), as the readers of a result's lines do"""
        return visible(self.note(shown))

    def leaves_edges_short(self) -> bool:
        """Whether the cut leaves the dependency edges of the scan's results short (its checks are every check, or name
        the cycles): the one predicate the build of the map (through budgets.travels_with_the_map) and the outputs that
        show the edges (resolution.edge_cut) ask"""
        return not self.checks or "dependency_cycle" in self.checks

    def as_entry(self) -> list:
        """The cut as a scan entry keeps it: its fields (ENTRY_FIELDS) in their order, checks as a list (JSON's form);
        ValueError for a record that counts files, which no scan entry keeps"""
        if self.files:
            raise ValueError("a scan entry keeps no record that counts files")
        return [list(value) if isinstance(value, tuple) else value for value in self[:len(ENTRY_FIELDS)]]

    def as_object(self) -> Dict:
        """The cut as an answer a program reads gives it: its fields in their order (checks a list), then note, its line
        among skipped_checks as visible writes it, and last, only for a record that counts cuts, in one file or in
        several, files, every one of them (the whole of what its sentence names in part: the designer's letter 22 (c) of
        2026-12-22)"""
        named = {name: list(value) if isinstance(value, tuple) else value
                 for name, value in zip(self._fields, self) if name != "files"}
        return {**named, "note": self.line(), **({"files": list(self.files)} if self.files else {})}

    @classmethod
    def from_entry(cls, values) -> "Cut":
        """The cut a scan entry keeps as values (as_entry)"""
        return cls(*values)


class Own(NamedTuple):
    """What of a result is its file's own (of_the_file): its notes and its records, each in the order given, and the
    number of its records that are not"""
    notes: Tuple[str, ...]
    records: Tuple[Cut, ...]
    others: int


def of_the_file(file: str, notes: Iterable[str], records: Iterable[Cut], loader_notes: Iterable[str] = (), *,
                normalize: Callable[[str], str]) -> Own:
    """The one judge of whose a record is (design K6, section 2.2): of a result of file (its notes, as skipped_checks
    gives them, and its records), what is the file's own. A record is the file's own when its file is file, both
    compared as normalize gives them (the product's form of a name it judged, checkers.path_globs.normalize_name,
    which its caller passes: this leaf imports none); a record with no file ("": a manifest kept with the scan's map, a directory a file switched off) or
    another file's is not. A note with a record is judged by its record (by its line, as visible writes it; a line that
    is also an own record's stays); a note of the loader (loader_notes: about the rules files) is no file's own; every
    other note is the file's own, whatever road it came by. Nothing is stored and nothing changed: the result keeps
    every note and record (an answer of one file IS its result)"""
    found = tuple(records)
    mine = normalize(file)
    own = tuple(record for record in found if record.file and normalize(record.file) == mine)
    kept = {visible(record.note()) for record in own}
    elsewhere = {visible(record.note()) for record in found if record not in own}
    elsewhere |= {said for note in loader_notes for said in (note, visible(note))}
    return Own(tuple(note for note in notes if note in kept or note not in elsewhere), own, len(found) - len(own))


def _in_order(cuts: Iterable[Cut]) -> Tuple[Cut, ...]:
    """Cuts in their one order, by their sentence (the order of the notes), then by their fields (a number not given
    before every number)"""
    return tuple(sorted(cuts, key=lambda record: (record.note(), tuple(-1 if value is None else value
                                                                         for value in record))))


class Collector:
    """The notes of one check in hand: each once, given in one order (sorted, so the order does not depend on which
    thread handed a note first); safe when several threads hand notes at once (a lock, not the atomicity of append).
    Two kinds: the notes its own reads met (add), and those of the kept things handed to it (keep: hand()); a check
    opened inside another starts with the outer one's kept things, since a thing handed to a call is used by every check
    in it, and never with what the outer one's other checks met. A cut (cut, or keep of a Cut) is kept as its record
    beside its note, of the same kind, and its records are given in one order too (cuts)"""

    def __init__(self, kept: Iterable[Union[str, Cut]] = ()) -> None:
        # The lock: on today's interpreters (with the GIL) a mapping's setdefault and copy are atomic, so no test here
        # can tell the lock from none (the fourth look's mutant o-03); it stays for an interpreter without the GIL
        # (free-threaded 3.13 and later), where the pool's threads hand notes truly at once (w73 ruling 9: the reason
        # written at the code, put to the lead)
        self._lock = threading.Lock()
        # each once, in the order handed, kept unique by a mapping (never by searching a list: the fourth look's F10)
        self._notes: Dict[str, None] = {}
        self._kept: Dict[str, None] = {}
        self._cuts: Dict[Cut, None] = {}
        self._kept_cuts: Dict[Cut, None] = {}
        for item in kept:
            self.keep(item)

    def add(self, text: str) -> None:
        with self._lock:
            self._notes.setdefault(text)

    def cut(self, record: Cut) -> None:
        with self._lock:
            self._cuts.setdefault(record)
            self._notes.setdefault(record.note())

    def keep(self, item: Union[str, Cut]) -> None:
        with self._lock:
            if isinstance(item, Cut):
                self._kept_cuts.setdefault(item)
                self._kept.setdefault(item.note())
            else:
                self._kept.setdefault(item)

    def kept(self) -> Tuple[Union[str, Cut], ...]:
        with self._lock:
            return tuple(self._kept) + tuple(self._kept_cuts)

    def notes(self) -> Tuple[str, ...]:
        with self._lock:
            return tuple(sorted(set(self._notes) | set(self._kept)))

    def cuts(self) -> Tuple[Cut, ...]:
        with self._lock:
            return _in_order(set(self._cuts) | set(self._kept_cuts))


# The collector of the check in hand (check_in_hand), None outside one
_IN_HAND: ContextVar[Optional[Collector]] = ContextVar("headrace_result_notes_in_hand", default=None)


@contextlib.contextmanager
def check_in_hand() -> Iterator[Collector]:
    """A check under way, with a collector of its own: the notes handed to it (note_in_hand, hand) are given by
    notes_in_hand while it runs; a check within a check collects its own and, when it ends, gives them to the outer one
    as well (the lead's ruling A of 2026-12-18, condition 1), also when it ends by an exception"""
    outer = _IN_HAND.get()
    collector = Collector(outer.kept() if outer is not None else ())
    token = _IN_HAND.set(collector)
    try:
        yield collector
    finally:
        _IN_HAND.reset(token)
        if outer is not None:
            for text in collector.notes():  # its own and its kept things' notes: the one path outward (w73 ruling 5)
                outer.add(text)
            for record in collector.cuts():  # and the records of its cuts, by the same path
                outer.cut(record)


def not_yet_named(records: Iterable[Cut], held: Iterable[Cut],
                  lines: Iterable[str]) -> Tuple[Tuple[Cut, ...], Tuple[str, ...]]:
    """What naming records adds to a result that holds the records held and the lines lines: the records it does not hold,
    and of their lines, as visible writes them (as every note leaves this module, so that a line and its record's note
    are one string), those it does not have; each once. The one question of the two steps that add a record to a
    result themselves: the cycle step of a check (core_cycles._check_cycles) and the commit-time one
    (cli_cycles.note_cut_edges)"""
    named, said = set(held), set(lines)
    new = tuple(record for record in dict.fromkeys(records) if record not in named)
    return new, tuple(line for line in dict.fromkeys(record.line() for record in new) if line not in said)


def note_in_hand(text: str) -> bool:
    """Name text (a whole sentence, never content of the code) in the result of the check in hand, once; False when no
    check is in hand, so nothing carries it"""
    collector = _IN_HAND.get()
    if collector is None:
        return False
    collector.add(text)
    return True


def cut(record: Cut) -> bool:
    """Name the cut record in the result of the check in hand, once, with its note (a step of a check that ran on
    less: the second way in); False when no check is in hand, so nothing carries it"""
    collector = _IN_HAND.get()
    if collector is None:
        return False
    collector.cut(record)
    return True


def hand(notes: Iterable[Union[str, Cut]]) -> bool:
    """A kept thing handed to a check gives its kept notes, and the records of its kept cuts (each with its note), to
    the collector in hand; False outside a check"""
    collector = _IN_HAND.get()
    if collector is None:
        return False
    for item in notes:
        collector.keep(item)
    return True


def in_a_check() -> bool:
    """Whether a check (a road) is in hand, so that its collector speaks for the result being made"""
    return _IN_HAND.get() is not None


def notes_in_hand() -> Tuple[str, ...]:
    """The notes of the check in hand, in their one order, each as visible writes it (the road's one exit)"""
    collector = _IN_HAND.get()
    return tuple(visible(text) for text in collector.notes()) if collector is not None else ()


def cuts_in_hand() -> Tuple[Cut, ...]:
    """The records of the cuts of the check in hand, in their one order (the exit of the records; a record's note
    leaves as notes_in_hand writes it, through visible)"""
    collector = _IN_HAND.get()
    return collector.cuts() if collector is not None else ()
