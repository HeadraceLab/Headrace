"""
Core directory summary - what the summary of headrace check <dir> holds beside the results of the files, in report's
words

The findings on the files no check reads (the r section's renv.lock, .gitignore and artifacts) are counted and listed
apart from the source files, a file that does not exist written as missing (end-to-end campaign 1, P-017); with
several project languages, the languages of the files the check read, the primary first, and the sub-projects that
hold one of them per family, with report's languages and subprojects keys for these files (P-015, final check K2); the
skipped checks of a directory, each note once and the notes of several files merged. The summary is built once by the
directory result (core_directory.directory_result) and holds data only: the files to leave out of "Files that do not
pass", the JSON keys, the part of the combined summary, and what the lines of the text and the Markdown output are
written from (cli_check_summary.summary_lines).

Moved out of the command line (cli_check_summary and cli_report_languages, which re-export every name) with the
directory result, so that the MCP tools may use it as well (stream dir-move of 2026-11-29).
"""
import os
from typing import Dict, Iterable, List, Set

from headrace.visible import verb_for
from headrace.core_directory_counts import (add_counts, add_layer_violations, add_unmeasured_functions,
                                          counted_unread_notes)
from headrace.core_not_checked import is_not_checked, not_checked_counts
from headrace.utils import count_noun

MISSING_FILE = "{file} (missing)"
# The files a directory's note names, the rest written as "..." (P-014)
NO_LAYER_NAMES = 3


def _several_languages(scan_result) -> bool:
    """Whether the scan covered several project languages (the report then names them and the sub-projects)"""
    return len(scan_result.get("project_languages") or ()) > 1


def _subproject_roots(scan_result) -> dict:
    """The sub-project roots of the scan, per family: {family: [{"root", "manifest", "kind"}, ...]}"""
    return (scan_result.get("subprojects") or {}).get("roots") or {}


# The project language javascript names the JS/TS family as detected without tsconfig.json: the TypeScript files of
# such a project are the primary's own, while the JavaScript files beside a TypeScript primary stay a language of
# their own (final check L3)
PRIMARY_OWN_LANGUAGES = {"javascript": ("typescript",)}


def _checked_languages(scan_result) -> list:
    """The languages whose files the report checks: the project languages (primary first), then the others of the
    scan, such as the JavaScript files beside a Python primary, by name (end-to-end campaign 1, P-016), but for those
    that count as the primary's own (PRIMARY_OWN_LANGUAGES)"""
    names = list(scan_result["project_languages"])
    own = PRIMARY_OWN_LANGUAGES.get(names[0], ()) if names else ()
    return names + sorted(set(scan_result.get("languages") or ()) - set(names) - set(own))


def _shown(root, rel: str) -> str:
    """A project file as the summary lists it: its path, with " (missing)" when it does not exist"""
    from .unsearchable import ABSENT, presence  # a file that cannot be told to be there is not said to be missing
    gone = presence(os.path.join(os.fspath(root), *rel.split("/")), root).answer == ABSENT
    return MISSING_FILE.format(file=rel) if gone else rel


def check_summary(root, file_results: Iterable, checked: Iterable[str], scan_result=None) -> Dict:
    """The summary of a directory check whose source files are checked: project_files (the files of the other results
    that hold a finding), projects (each as listed), project_findings (their findings, as report's summary counts
    them), json (keys) and sentence (the part of the combined summary); with several project languages in scan_result
    (the scan the check read), the languages of the checked files (_languages); all empty without project findings
    and with one language"""
    checked = set(checked)
    projects = [result for result in file_results if result.file not in checked and result.violations]
    listed = [_shown(root, result.file) for result in projects]
    count = sum(len(result.violations) for result in projects)
    summary: Dict = {"project_files": frozenset(result.file for result in projects), "projects": listed,
                     "project_findings": count, "json": {}, "sentence": ""}
    if projects:
        add_counts(summary, project_findings=count)
        summary["sentence"] = f"{count_noun(count, 'project finding', plural='project findings')} ({', '.join(listed)})"
    _languages(summary, scan_result or {}, checked)
    # The layer violations per pair (W8) and the functions tree-sitter could not read (W11)
    return add_unmeasured_functions(add_layer_violations(summary, file_results), file_results)


def _languages(summary: Dict, scan_result: Dict, checked: Set[str]) -> None:
    """With several project languages, add what the languages line says in report's words over the files the check
    read (checked), as languages_line: their languages (names), in the order of the report's Languages line
    (_checked_languages), the primary (marked when it is one of them), the sub-projects that hold one of these files (a
    root holds the files inside its directory, so check . names the report's sub-projects) per family (roots), and the
    scan's language marks; and report's summary keys languages (checked files per language) and subprojects (those
    sub-projects per family)"""
    from headrace.subprojects import _ancestors, _shown
    if not _several_languages(scan_result):
        return
    language_of = {entry.get("path"): entry.get("language") for entry in scan_result.get("files") or ()
                   if isinstance(entry, dict)}
    primary = scan_result["project_languages"][0]
    counts: Dict[str, int] = {}
    shown = set()
    holders = set()
    for rel in sorted(checked):
        language = language_of.get(rel)
        if language:
            counts[language] = counts.get(language, 0) + 1
            # The TypeScript files of a javascript primary count as the primary's, as in the report's line (L3)
            shown.add(primary if language in PRIMARY_OWN_LANGUAGES.get(primary, ()) else language)
            # Every directory that contains the file, as a sub-project root writes it ("." for the project root)
            holders.update(_shown(directory) for directory in _ancestors(rel))
    roots = {family: held for family, entries in _subproject_roots(scan_result).items()
             if (held := [entry for entry in entries if entry.get("root") in holders])}
    names = [name for name in _checked_languages(scan_result) if name in shown]
    marks = scan_result.get("language_marks")  # scan.detect_by_files true (answer 31)
    if names:
        summary["languages_line"] = {"names": names, "primary": primary, "roots": roots, "marks": marks}
    add_counts(summary, languages=dict(sorted(counts.items())),
               subprojects={family: len(entries) for family, entries in roots.items()},
               **({"language_marks": dict(marks)} if marks is not None else {}))


def source_results(file_results: List, summary) -> List:
    """The results of the source files: file_results without those of the summary's project files"""
    projects = (summary or {}).get("project_files") or ()
    return [result for result in file_results if result.file not in projects]


def no_layer_note(files: List[str], hint: str = "") -> str:
    """The directory's note for the files that match no layer: their count and the first NO_LAYER_NAMES names, for
    example "layer dependencies: 4 files match no layer (src/shop/__init__.py, tests/a.py, tests/b.py, ...)", followed
    by "; " and hint when one is given"""
    shown = ", ".join(files[:NO_LAYER_NAMES]) + (", ..." if len(files) > NO_LAYER_NAMES else "")
    verb = verb_for(len(files), "matches")
    return f"layer dependencies: {count_noun(len(files), 'file')} {verb} no layer ({shown})" + (
        f"; {hint}" if hint else "")


def directory_skips(file_results: Iterable, unmeasured: bool = False, change: bool = False) -> List[str]:
    """The skipped checks of a directory: each note of the files once, in order of first appearance, the note of the
    files that match no layer (skip_notes.NO_LAYER_NOTE) given as no_layer_note of those files (end-to-end campaign 1,
    P-014), the note of the files whose check stopped at a parse_error given with their count and names
    (counted_parse_error_notes), the notes of functions tree-sitter could not read counted per check and language
    (core_directory_counts.counted_unread_notes, W11), and the notes of code whose structure does not close folded per
    check and language (counted_unclosed_notes, AZL-31); each file's result keeps its own note. With unmeasured,
    only the notes that something of a file could not be measured (skip_notes.Unmeasured, the distinction of
    cli_baseline.fully_checked), which pre-commit prints (queue row AZL-16); a note that a check is off, not
    configured or does not exist for the language is left out. The lines of the entries of import_roots and installed_names
    are made once for each entry over all the files; with change (the files of a commit, or of check --base) such a line
    names each import (checkers.stated_imports)"""
    from headrace.checkers.stated_imports import restated
    from headrace.core_language_notes import counted_language_notes
    from headrace.skip_notes import DEFAULT_LAYERS_HINT, NO_DEFAULT_LAYER_NOTE, NO_LAYER_NOTE, Unmeasured
    results = list(file_results)
    notes = dict.fromkeys(note for result in results for note in (getattr(result, "skipped_checks", None) or []))
    kinds = (NO_LAYER_NOTE, NO_DEFAULT_LAYER_NOTE)
    unmatched = [result.file for result in results
                 if any(kind in (getattr(result, "skipped_checks", None) or []) for kind in kinds)]
    hint = DEFAULT_LAYERS_HINT if NO_DEFAULT_LAYER_NOTE in notes else ""
    counted = [no_layer_note(unmatched, hint) if note in kinds else note for note in notes]
    # The notes of functions tree-sitter could not read, counted per check and language (W11), and those of code whose
    # brackets or quoting do not close, per check and language with the first names (AZL-31)
    merged = counted_unclosed_notes(results, counted_unread_notes(results, list(dict.fromkeys(counted))))
    # The checks not made for a language, one note per language with its files, and the unmeasured shapes per
    # language label (ruling Q10)
    merged = with_files_over_budget(results, counted_language_notes(results, counted_parse_error_notes(results, merged)))
    if unmeasured:
        return [note for note in merged if isinstance(note, Unmeasured)]
    return restated(merged, (record for result in results for record in getattr(result, "skips", None) or ()), change)


def counted_parse_error_notes(file_results: Iterable, notes: List[str]) -> List[str]:
    """notes (the directory's notes, each once) with the note of a check that stopped at a parse_error
    (skip_notes.ParseErrorNote) given once for the files that have it, with their count and names (visible.bounded_names:
    as many of the first five as fit, and how many more), for example "all checks that need the code's syntax (not made for 2 files with a
    parse_error: src/a.py, src/b.py)" """
    from headrace.skip_notes import PARSE_ERROR_FILES_NOTE, ParseErrorNote, Unmeasured
    from headrace.visible import bounded_names
    names = list(dict.fromkeys(result.file for result in file_results if any(
        isinstance(note, ParseErrorNote) for note in getattr(result, "skipped_checks", None) or [])))
    counted = Unmeasured(PARSE_ERROR_FILES_NOTE.format(files=count_noun(len(names), "file"),
                                                       shown=bounded_names(names)))
    return [counted if isinstance(note, ParseErrorNote) else note for note in notes]


def with_files_over_budget(file_results: List, notes: List[str]) -> List[str]:
    """notes with the note of a second opinion the call's budget left unasked followed by the files it left (their
    count and the first NO_LAYER_NAMES names, as the other counted notes), for example "second opinion of 'reviewer'
    (the command has run for more than 0.5 seconds in this call; ...) for 3 files: src/c.py, src/d.py, src/e.py": a
    directory's note says which files are over the budget (queue BG-1), as check --format json's files[] does"""
    from headrace.core_second_opinion_reasons import OVER_BUDGET
    over = [result for result in file_results
            if (getattr(result, "second_opinion", None) or {}).get("reason") == OVER_BUDGET]
    said = {note for result in over for note in (getattr(result, "skipped_checks", None) or [])
            if str(note).startswith("second opinion of ")}
    names = [result.file for result in over]
    shown = ", ".join(names[:NO_LAYER_NAMES]) + (", ..." if len(names) > NO_LAYER_NAMES else "")
    return [f"{note} for {count_noun(len(names), 'file')}: {shown}" if note in said else note for note in notes]


def counted_unclosed_notes(file_results: Iterable, notes: List[str]) -> List[str]:
    """notes (the directory's notes, each once) with the notes of code whose brackets or quoting do not close
    (skip_notes.UnclosedNote) merged per check and language label into one note at the place of the first, with the
    count of the files and their first NO_LAYER_NAMES names, for example "naming for Rust (the code's brackets or
    quoting do not close in 2 files: src/a.rs, src/b.rs)" """
    from headrace.skip_notes import UNCLOSED_FILES_NOTE, UnclosedNote, Unmeasured
    files: Dict[tuple, List[str]] = {}
    for result in file_results:
        for note in getattr(result, "skipped_checks", None) or []:
            if isinstance(note, UnclosedNote) and result.file not in files.setdefault((note.check, note.label), []):
                files[(note.check, note.label)].append(result.file)
    merged = []
    for note in notes:
        if not isinstance(note, UnclosedNote):
            merged.append(note)
        elif (note.check, note.label) in files:
            names = files.pop((note.check, note.label))
            shown = ", ".join(names[:NO_LAYER_NAMES]) + (", ..." if len(names) > NO_LAYER_NAMES else "")
            merged.append(Unmeasured(UNCLOSED_FILES_NOTE.format(check=note.check, label=note.label,
                                                                files=count_noun(len(names), "file"), shown=shown)))
    return merged


def report_skips(file_results, single: bool, notes=(), results=()) -> List[str]:
    """The skipped checks of report as check gives them (queue row AZL-20, ruling U2): for a single file its own notes,
    for a directory every note of the files merged and counted by directory_skips; file_results are report's dicts.
    Then the project's notes (notes: the guard's not_read_notes, the rules' settings not read and the files not used),
    each once, as a directory check adds them: so a report that checks no file still names them (ruling D of
    2026-12-18 on F1 of the third look at line R-C). results: the files' raw results, whose records join the lines of the
    entries of import_roots and installed_names into one for each entry (checkers.stated_imports.restated)"""
    from headrace.checkers.stated_imports import restated
    from types import SimpleNamespace
    from headrace.config_not_read import add_not_read_notes
    if single:
        skipped = list(file_results[0].get("skipped_checks") or []) if file_results else []
    else:
        skipped = directory_skips(SimpleNamespace(file=r["file"], skipped_checks=r.get("skipped_checks") or [])
                                  for r in file_results)
    add_not_read_notes(skipped, notes)
    return restated(skipped, (record for result in results for record in getattr(result, "skips", None) or ()))


def directory_reason(guard, root, target) -> str:
    """Why nothing under the directory target is checked, whatever files it holds: it is, or lies under, a directory
    the scan's skip list names (ruling RV1), or the repository's .gitignore files ignore it; "" otherwise"""
    from headrace.core_scope import SWITCHED_OFF_SHOWN, skipped_directory_reason
    from headrace.source_walk import switched_off_by_a_file
    rel = target.relative_to(root).as_posix()
    if rel == ".":
        return ""
    reason = skipped_directory_reason(root, rel + "/-")
    if reason is not None:  # a directory a file switched off: its path and that file (design K5, line L1)
        shown = (SWITCHED_OFF_SHOWN.format(covers=reason.covers, source=reason.source)
                 if switched_off_by_a_file(reason) else reason.covers.rsplit("/", 1)[-1])
        return f"under a directory the scan skips ({shown})"
    index = guard.gitignore_index
    return "ignored by .gitignore" if index is not None and index.ignores_path(rel, is_dir=True) else ""


def add_not_checked(summary: Dict, sources: List) -> Dict:
    """The summary of a directory check with its count of the files no check ran for (ruling RV2): the JSON keys
    files_checked, files_not_checked and analysis_modes (the checked files per analysis mode) always, from which the
    lines "1 checked file passes" and "2 files not checked (exempt 1, ...)" of the text and the Markdown output are
    written (cli_check_summary.summary_lines)"""
    from headrace.core_analysis_mode import analysis_modes
    counts = not_checked_counts(sources, summary.get("links") or ())  # the links the scan did not enter (AZ14-2)
    checked = sum(1 for result in sources if not is_not_checked(result))
    add_counts(summary, files_checked=checked, files_not_checked=counts, analysis_modes=analysis_modes(sources))
    return summary
