"""
Core class methods - the count of a class-like type's methods against the limit in effect for its family, and the
notes of what the reader could not read, for the languages whose check runs off by default (the seven beyond Python:
JavaScript/TypeScript, Java, Kotlin, C#, Swift, PHP and C++; the designer's answer 13 of 2026-12-03, entry 4, and his
answers of 2026-12-05, entries 1 and 2; the design of 2026-12-04, stream C)

One function, class_methods, answers for a file: the findings and the notes, in the order a result lists them. The
check of a file asks it (core_skips._CoreSkips._check_size), and Headrace.skipped_checks gives that check's own notes,
so nothing else decides them. In order: the check is off where no level writes a value of
size.max_class_methods for the file (config_class_methods.class_methods_limit: "set means written"; the note names
the key); a generated file is skipped; test code is left out (checkers.project_tests.ProjectTestLocations.is_test_file:
the path rule and the project's own test locations, the lead's ruling L7 and NS5 A); the records come from the parse
that measures the file's function length (ts_class_report.class_method_report, one reader for the size checks of a
language), and where tree-sitter cannot read the file the note says so in function length's words; where the
worker's answer names no classes at all, the check did not run, and the record of that names it (ledger row C05a-7).

Its reason to change is this check's own: a new family's reader, a new note of what the reader cannot read, the
designer's rules for the check (its default, test code); core_skips changes when the order or the set of a file's
checks changes.
"""
from typing import Callable, Dict, List, Optional, Tuple, Union

from .checkers.base import Unmeasured, Violation
from .core_findings import KIND
from .language_checks import CELLS, default_off_families
from .languages import language_family
from .result_notes import Cut, cut
from .visible import visible

CHECK = "methods per class"
# The families the check runs for off by default: the cells of the table of languages that say so (no second list)
OFF_BY_DEFAULT = default_off_families(CHECK)
# The words of the record of a check that did not run because the worker's answer carries no records (_no_records)
NO_RECORDS_WORDS = "methods per class for {label} (the tree-sitter worker's answer for this file names no classes)"


def runs_off_by_default(language: Optional[str]) -> bool:
    """Whether the check of methods per class runs off by default for a file of the language"""
    cell = CELLS.get((language, CHECK)) if language else None
    return bool(cell and cell.engine is not None and cell.default_off)


def limit_for(core, rel: str, language: str) -> Optional[int]:
    """The limit of methods per class in effect for the file at rel of language (None: the check is off), from the
    rules the core's ConfigManager reads (none without one: nothing is written)"""
    manager = getattr(core, "config_manager", None)
    if manager is None:
        return None
    from .config_class_methods import class_methods_limit
    return class_methods_limit(manager, rel, language_family(language), OFF_BY_DEFAULT)


def off_titles(manager, languages) -> List[str]:
    """The titles of the languages (the project's) whose methods per class runs off by default and is off for a file
    of theirs under no per-path entry, under the rules manager (a ConfigManager) reads: the lines of headrace rules check
    (config_lint; the designer's 11f of 2026-12-07)"""
    from .config_class_methods import class_methods_limit
    from .language_table import ROW
    return [ROW[name].title for name in languages if runs_off_by_default(name)
            and class_methods_limit(manager, None, language_family(name), OFF_BY_DEFAULT) is None]


def _is_test_code(core, rel: str, language: str, project_map: Union[None, Dict, Callable]) -> bool:
    """The one predicate of test code (ProjectTestLocations.is_test_file); project_map: the scan results, a callable
    that gives them (read only for a family whose test locations need them), or None (then the path rule alone decides,
    as for duplicate bodies: the lead's ruling NS6 A)"""
    from .checkers.base import is_test_path
    if is_test_path(rel):
        return True
    from .checkers.project_tests import ProjectTestLocations
    scan = project_map() if callable(project_map) else project_map
    return ProjectTestLocations(scan or {}, core.project_path).is_test_file(rel, language)


def size_step(core, rel: str, code: str, language: str, generated: bool, project_map,
              skipped: Optional[List[str]]) -> List[Violation]:
    """The findings of methods per class in the size step of a file's check (core_skips._CoreSkips._check_size), its
    notes added to skipped (None: none kept)"""
    found, notes = class_methods(core, rel, code, language, generated, project_map)
    if skipped is not None:
        skipped.extend(notes)
    return found


def _no_records(rel: str, label: str) -> Unmeasured:
    """The note of a file whose reading gave no class records and no reason (the worker's answer does not carry the
    field: ts_class_report.ClassReport), its record handed to the check in hand: the line of the record itself, so that
    the result holds it once, as a note that something of the file could not be measured (Unmeasured: the baseline
    keeps the file's entries)"""
    record = Cut(cause="step_not_run", rule="class records", words=NO_RECORDS_WORDS.format(label=label),
                 checks=(KIND.size,), file=rel)
    cut(record)
    return Unmeasured(visible(record.note()))


def class_methods(core, rel: str, code: str, language: str, generated: bool,
                  project_map: Union[None, Dict, Callable] = None) -> Tuple[List[Violation], List[str]]:
    """(findings, notes) of methods per class for the file at rel of language (see the module docstring); ([], [])
    for a language the check does not run for off by default (Python's check is SizeChecker.check's)"""
    from . import skip_notes
    if not runs_off_by_default(language):
        return [], []
    limit = limit_for(core, rel, language)
    if limit is None:
        return [], [skip_notes.class_methods_off_note(language)]
    if generated:
        return [], [skip_notes.CLASS_METHODS_GENERATED_NOTE]
    if _is_test_code(core, rel, language, project_map):
        return [], [skip_notes.CLASS_METHODS_TEST_NOTE]
    from .ts_class_report import class_method_report
    report = class_method_report(rel, code)
    label = skip_notes.FUNCTION_LENGTH_LABELS[language]
    if report.records is None:
        if report.reason is None:
            return [], [_no_records(rel, label)]
        return [], [skip_notes.class_methods_skip(label, report.reason, core._load_failure(rel, report.reason))]
    found = core.file_sizes.for_path(rel)[0].check_class_methods(report.records, limit, rel)
    # A class the grammar could not read completely within the limit, and a file whose reading leaves an error (a
    # class may be lost whole): one note (his answers of 2026-12-05, entry 2; "A class over the limit gets its finding
    # unchanged")
    unread = sum(1 for record in report.records if record["incomplete"] and record["members"] <= limit)
    note = skip_notes.unread_classes_note(label, unread, report.error_left)
    return found, [note] if note else []
