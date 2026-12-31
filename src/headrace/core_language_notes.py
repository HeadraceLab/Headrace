"""
Language notes - the skipped_checks notes a file's language decides (ruling Q10 of the designer's reply of 2026-11-24)

(a) The checks not made for a file's language (language_checks.checks_not_made: methods per class and unused imports
for every language but Python) in one note, for example "methods per class and unused imports: not made for this
language"; a directory gives one note per language with the count of its files. (b) The shapes of function the
function length check does not measure (language_checks.UNMEASURED_SHAPES), for a file that holds one
(core_function_shapes), for example "function length for Swift (computed properties are not measured)"; a directory gives
one note per language label naming every shape its files hold, with the count of those files. Neither is a note that
something of the file could not be measured (skip_notes.Unmeasured): the baseline and pre-commit read them as before.
"""
from typing import Dict, Iterable, List, Optional, Tuple

from .language_checks import UNMEASURED_BY_CHECK, UNMEASURED_SHAPES, checks_not_made
from .language_table import ROW
from .utils import count_noun

NOT_MADE_NOTE = "{checks}: not made for this language"
NOT_MADE_FILES_NOTE = "{checks}: not made for {title} ({files})"
SHAPES_NOTE = "function length for {label} ({shapes} are not measured)"
SHAPES_FILES_NOTE = "function length for {label} ({shapes} are not measured in {files})"
# A Swift or C# file whose tree holds an error: no kind of it is named, which it says (the lead's ruling 2 of round 3)
KINDS_UNREAD_NOTE = "function length for {label} (tree-sitter could not read all of this file: {words})"
KINDS_UNREAD_FILES_NOTE = "function length for {label} (tree-sitter could not read all of {files}: {words})"


class NotMadeNote(str):
    """The note of the checks not made for a file's language, with the language and the checks a directory folds by"""

    def __new__(cls, text: str, language: str, checks: Tuple[str, ...]):
        note = super().__new__(cls, text)
        note.language, note.checks = language, checks
        return note

    def __reduce__(self):
        return NotMadeNote, (str(self), self.language, self.checks)


class ShapesNote(str):
    """The function length note of the unmeasured shapes a file holds, with the language and the shapes a directory
    folds by, and the check it is of (function length, or nesting depth beside it: nesting_shapes_note)"""

    def __new__(cls, text: str, language: str, shapes: Tuple[str, ...], check: str = "function length"):
        note = super().__new__(cls, text)
        note.language, note.shapes, note.check = language, shapes, check
        return note

    def __reduce__(self):
        return ShapesNote, (str(self), self.language, self.shapes, self.check)


class KindsUnreadNote(str):
    """The note of a Swift or C# file whose tree holds an error, that its kinds of function are not named, with the
    check it is of and the language label a directory folds by. Like the notes of the shapes, no note that something
    of the file could not be measured: its functions are measured"""

    def __new__(cls, text: str, check: str, label: str):
        note = super().__new__(cls, text)
        note.check, note.label = check, label
        return note

    def __reduce__(self):
        return KindsUnreadNote, (str(self), self.check, self.label)


def kinds_unread_notes(code: str, language: str, notes: List[str], nesting: bool, path: str = "") -> None:
    """Where the file's tree holds an error and no kind of it is therefore named (core_function_shapes.kinds_unread),
    say so in one note: the note of its unread functions with the words added where notes hold it (with its nesting
    depth note), else KINDS_UNREAD_NOTE (with nesting depth's beside it where a nesting limit is in effect)"""
    from .core_function_shapes import kinds_unread
    from .skip_notes import KINDS_NOT_NAMED, NESTING_DEPTH, UnreadNote, kinds_unread_joined
    if not kinds_unread(code, language, path):
        return
    label = ROW[language].label
    joined = False
    for index, note in enumerate(notes):
        if isinstance(note, UnreadNote) and note.label == label and note.check in ("function length", NESTING_DEPTH):
            notes[index] = kinds_unread_joined(note)
            joined = True
    if joined:
        return
    note = KindsUnreadNote(KINDS_UNREAD_NOTE.format(label=label, words=KINDS_NOT_NAMED), "function length", label)
    notes.append(note)
    if nesting:
        notes.append(KindsUnreadNote(note.replace("function length", NESTING_DEPTH, 1), NESTING_DEPTH, label))


def nesting_shapes_note(note: ShapesNote) -> Optional[ShapesNote]:
    """The nesting depth note of the shapes a function length note names (size.max_nesting, ruling N8) that nesting
    depth does not measure either; None when no shape is left (second look of engine-matrix, L4)"""
    from .skip_notes import NESTING_DEPTH
    shapes = tuple(shape for shape in note.shapes if shape in UNMEASURED_BY_CHECK[NESTING_DEPTH].get(note.language, ()))
    if not shapes:
        return None
    text = SHAPES_NOTE.format(label=ROW[note.language].label, shapes=_shape_words(note.language, shapes))
    return ShapesNote(text.replace("function length", NESTING_DEPTH, 1), note.language, shapes, NESTING_DEPTH)


def shape_notes(note: ShapesNote, nesting: bool) -> List[ShapesNote]:
    """A function length note of unmeasured shapes, and its nesting depth note where a nesting limit is in effect and
    a shape is left for it: the notes a file's result lists (core_skips)"""
    nested = nesting_shapes_note(note) if nesting else None
    return [note, nested] if nested else [note]


def not_made_note(language: str, exempt: Iterable[str] = ()) -> Optional[NotMadeNote]:
    """The note of the checks not made for a file of the language, None when every check is made for it. exempt: the
    kinds of finding the file is exempt from (CoreChecker.partly_exempt); a check of an exempt kind is left out of the
    note, since the exemption's sentence stands in place of the check's own notes (none left: no note)"""
    from .core_findings import KINDS
    exempt = set(exempt)
    covered = {check for kind in KINDS if kind.name in exempt for check in kind.runs_as or ()}
    checks = tuple(check for check in checks_not_made(language) if check not in covered)
    return NotMadeNote(NOT_MADE_NOTE.format(checks=" and ".join(checks)), language, checks) if checks else None


def not_made_notes(language: str, exempt: Iterable[str] = ()) -> List[str]:
    """The note of the checks not made for the language as a list (see not_made_note), empty when there is none; a
    file's result lists it after the checks' other notes"""
    note = not_made_note(language, exempt)
    return [note] if note else []


def _shape_words(language: str, shapes: Iterable[str]) -> str:
    """The words of the shapes, in the order of the table, as a list is written: "a", "a and b", "a, b and c" """
    held = set(shapes)
    words = [words for shape, words in UNMEASURED_SHAPES[language].items() if shape in held]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def shapes_note(code: str, language: str, tree=None, path: str = "") -> Optional[ShapesNote]:
    """The function length note of the unmeasured shapes a file of the language holds, None when it holds none
    (tree: a Python file's syntax tree where the caller has it; path: the file's, where the caller has it)"""
    from .core_function_shapes import shapes_in
    held = shapes_in(code, language, tree, path)
    shapes = tuple(shape for shape in UNMEASURED_BY_CHECK["function length"].get(language, ()) if shape in held)
    if not shapes:
        return None
    return ShapesNote(SHAPES_NOTE.format(label=ROW[language].label, shapes=_shape_words(language, shapes)),
                      language, shapes)


def counted_language_notes(file_results: Iterable, notes: List[str]) -> List[str]:
    """notes (the directory's notes, each once) with the notes of this module folded at the place of the first: the
    checks not made per language and named checks with its count of files (in the order of their first file), the
    unmeasured shapes per language label with every shape the files hold and the count of those files, the files whose
    methods-per-class check is off by default per language with its count of files (ClassMethodsOffNote), and the
    files whose kinds are not named per check and label (KindsUnreadNote, and the unread functions' notes that carry
    its words, whose place core_directory_counts.counted_unread_notes marks with one)"""
    from .skip_notes import KINDS_NOT_NAMED, UnreadKindsNote
    notes = counted_class_methods_notes(file_results, notes)
    languages: Dict[Tuple[str, Tuple[str, ...]], int] = {}
    labels: Dict[Tuple[str, str], Tuple[str, set, List[int]]] = {}
    unread: Dict[Tuple[str, str], int] = {}  # the files whose kinds are not named, per check and label
    for result in file_results:
        for key in dict.fromkeys((note.check, note.label) for note in getattr(result, "skipped_checks", None) or []
                                 if isinstance(note, (KindsUnreadNote, UnreadKindsNote))):
            unread[key] = unread.get(key, 0) + 1
        for note in getattr(result, "skipped_checks", None) or []:
            if isinstance(note, NotMadeNote):
                key = (note.language, note.checks)
                languages[key] = languages.get(key, 0) + 1
            elif isinstance(note, ShapesNote):
                entry = labels.setdefault((note.check, ROW[note.language].label),
                                          (note.language, set(), [0]))
                entry[1].update(note.shapes)
                entry[2][0] += 1
    folded: List[str] = []
    for note in notes:
        if isinstance(note, NotMadeNote):  # every language's at the place of the first (equal notes are kept once)
            folded.extend(NOT_MADE_FILES_NOTE.format(checks=" and ".join(checks), title=ROW[language].title,
                                                     files=count_noun(count, "file"))
                          for (language, checks), count in languages.items())
            languages.clear()
        elif isinstance(note, ShapesNote):
            label = ROW[note.language].label
            if (note.check, label) in labels:
                language, shapes, count = labels.pop((note.check, label))
                text = SHAPES_FILES_NOTE.format(label=label, shapes=_shape_words(language, shapes),
                                                files=count_noun(count[0], "file"))
                folded.append(text.replace("function length", note.check, 1))
        elif isinstance(note, KindsUnreadNote):  # one per check and label, at the place of the first
            if (note.check, note.label) in unread:
                text = KINDS_UNREAD_FILES_NOTE.format(label=note.label, words=KINDS_NOT_NAMED,
                                                      files=count_noun(unread.pop((note.check, note.label)), "file"))
                folded.append(text.replace("function length", note.check, 1))
        else:
            folded.append(note)
    return folded


def counted_class_methods_notes(file_results: Iterable, notes: List[str]) -> List[str]:
    """notes (the directory's notes, each once) with the notes of methods per class folded at the place of the first
    (part of counted_language_notes): the files whose check is off by default per language with its count of files
    (skip_notes.ClassMethodsOffNote), and per language label the classes the reader could not read completely with
    the count of their files and the files whose tree holds an error (skip_notes.UnreadClassesNote: "could not read 2
    classes completely in 2 files", "could not read all of 3 files: the check may have missed classes of these files")"""
    from .skip_notes import (CLASS_METHODS_OFF_FILES_NOTE, CLASSES_MISSED_FILES_NOTE, ClassMethodsOffNote,
                             UNREAD_CLASSES_FILES_NOTE, UnreadClassesNote, Unmeasured)
    classes: Dict[str, List[int]] = {}  # per label: classes read incompletely, their files, the files with an error
    off: Dict[str, int] = {}
    for result in file_results:
        for note in getattr(result, "skipped_checks", None) or []:
            if isinstance(note, ClassMethodsOffNote):
                off[note.language] = off.get(note.language, 0) + 1
            if isinstance(note, UnreadClassesNote):
                entry = classes.setdefault(note.label, [0, 0, 0])
                entry[0] += note.count
                entry[1] += 1 if note.count else 0
                entry[2] += 1 if note.missed else 0
    folded: List[str] = []
    for note in notes:
        if isinstance(note, ClassMethodsOffNote):  # every language's at the place of the first
            folded.extend(CLASS_METHODS_OFF_FILES_NOTE.format(title=ROW[language].title, files=count_noun(count, "file"))
                          for language, count in off.items())
            off.clear()
        elif isinstance(note, UnreadClassesNote):  # one or two per label, at the place of the first
            if note.label in classes:
                count, files, missed = classes.pop(note.label)
                if count:
                    folded.append(Unmeasured(UNREAD_CLASSES_FILES_NOTE.format(
                        label=note.label, classes=count_noun(count, "class", plural="classes"),
                        files=count_noun(files, "file"))))
                if missed:
                    folded.append(Unmeasured(CLASSES_MISSED_FILES_NOTE.format(label=note.label,
                                                                               files=count_noun(missed, "file"))))
        else:
            folded.append(note)
    return folded
