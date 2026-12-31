"""The skipped-check notes of code whose brackets or quoting do not close (queue row AZL-31): in a language read
without a parser, each check that runs for the file and reads its code says that the structure it reads is lost
after a line (skip_notes.unclosed_note), so that a check that finds less does not do so in silence. No finding is
added and no verdict changes. The checks: naming, layer dependencies, function length, duplicate names (the
"duplicate detection" of its notes), duplicate bodies, forbidden patterns, the r section's script structure,
implicit globals and side effects, the test-file check; not file length, which counts lines, and not artifact
placement, which reads paths. A note says that the code's structure does not close after its line and that the
named check reads the code after it by that structure, so it may have found less. It is given only for a check whose
reading the shape affects in the language (AFFECTED, measured on the probe of tests/conformance/unclosed_probe.py and
held by tests/test_unclosed_probe.py); a check that reads tree-sitter's tree (function length, duplicate bodies) gets
none when the tree has no error node (tree_reads_cleanly); none is given when nothing but comments follows the line,
none for function length or duplicate bodies after a one-line literal in a file that declares no function, and none
for a check that is exempt for the file, does not run for it, or already carries a note of its own for it."""
import re
from pathlib import PurePosixPath
from typing import Dict, List, Optional

from .checker import DuplicationChecker, TestCoverageChecker
from .checkers.duplication import LANGUAGE_LABELS
from .core_findings import BY_NAME, KIND
from .language_checks import CELLS, FUNCTION_CHECKS, R_SECTION_CELLS, R_SECTION_CHECKS, TREE_SITTER
from .language_table import OWN, language_row, read_again_by_tsx, read_by_ast
from .languages import language_family
from .skip_notes import nesting_depth_note, unclosed_note
from .source_closure import BRACKETS, LINE, OPEN, unclosed_structure

# The checks of a note by short name, as their notes name them
_CHECKS = {code: BY_NAME[kind].note_label for code, kind in
           (("N", KIND.naming), ("L", KIND.dependency), ("F", KIND.size), ("DN", KIND.duplication),
            ("DB", KIND.duplicate_content), ("P", KIND.pattern), ("T", KIND.test_presence), ("IG", KIND.implicit_global))}
# The r section's checks whose kinds have no notes of their own (core_findings: note_label None)
_CHECKS.update({"SS": "script structure", "SE": "side effects"})
NAMING = _CHECKS["N"]
# The key of the forbidden-pattern checker of a language (core_languages.checker_of)
_PATTERN_CHECKER = "pattern"
_JS = {BRACKETS: "F DB", LINE: "DB", OPEN: "N L F DN DB P"}
# language -> shape -> the checks whose reading that shape affects: exactly those that find less in some variant of
# the shape in the probe (tests/conformance/unclosed_probe.py: each language's sample, brackets alone and in
# combinations, each language's literals and comments, six positions, both environments, R with and without the r
# section; for Go, Java, Kotlin, Rust and R, whose readers find some dangerous calls only by their arguments, a file
# that ends inside such a call, ledger row C09-20), held both ways by tests/test_unclosed_probe.py. A shape a language
# cannot produce (a one-line literal in Rust, PHP and R, whose literals span lines) has no cell: no note
AFFECTED: Dict[str, Dict[str, str]] = {
    "javascript": _JS, "typescript": _JS,
    "go": {BRACKETS: "F DB P", LINE: "", OPEN: "N L F DN DB P"},
    "java": {BRACKETS: "N F DN DB P", LINE: "F DB", OPEN: "N L F DN DB P"},
    "kotlin": {BRACKETS: "F DN DB P", LINE: "F DN DB P", OPEN: "N L F DN DB P"},
    "rust": {BRACKETS: "N L F DN DB P", OPEN: "N L F DN DB P"},
    "php": {BRACKETS: "N L F DN DB", OPEN: "N L F DN DB P T"},
    "csharp": {BRACKETS: "N L F DN DB P T", LINE: "F", OPEN: "N L F DN DB P T"},
    "swift": {BRACKETS: "N L F DN DB P", LINE: "F DB", OPEN: "N L F DN DB P T"},
    "cpp": {BRACKETS: "N F DN DB P T", LINE: "N", OPEN: "N L F DN DB P T"},
    "r": {BRACKETS: "F DN DB SS P", OPEN: "N L F DN DB P T SS SE"},
}


# The checks that read the parse tree where tree-sitter is installed (language_checks.FUNCTION_CHECKS): the tree
# decides for them, so a file tree-sitter reads without an error node gets no note of theirs, whatever the count says
_TREE_CHECKS = FUNCTION_CHECKS


# JSX in a JavaScript file without the .jsx extension: a closing tag or a self-closing one
_JSX_TAG = re.compile(r"</[A-Za-z]|/>")
# The extensions of files written in JSX
_JSX_SUFFIXES = (".jsx", ".tsx")


def _counter_decides(rel: str, code: str, language: str) -> bool:
    """Whether the text counter may speak for a file: always outside JS/TS; in JS/TS, whose JSX text the counter cannot
    tell from code, only where tree-sitter reads the file and its tree holds an error node (JavaScript: also in the TSX
    grammar), and, without tree-sitter, only in a file that cannot hold JSX: not a .jsx or .tsx file, nor a JavaScript
    file whose text holds a closing tag (</x) or a self-closing one (/>) (the language rows' may_hold_jsx; a language
    whose files may hold JSX whatever their extension, JavaScript: jsx_in_any_extension)"""
    row = language_row(language)
    if row is None or not row.may_hold_jsx:
        return True
    from . import tree_sitter_parser
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if parser.is_available() and tree_sitter_parser.function_lengths_unavailable(rel, code, parser) is None:
        return not tree_reads_cleanly(rel, code, language)
    suffix = PurePosixPath(rel or "a").suffix.lower()
    return suffix not in _JSX_SUFFIXES and not (row.jsx_in_any_extension and _JSX_TAG.search(code))


def _tree_may_have_lost(rel: str, code: str, language: str, shape: str) -> bool:
    """Whether function length and duplicate bodies, which measure the functions in tree-sitter's tree (R's from its
    own reader aside), may have found less: not where tree-sitter does not read the file (they measure nothing then,
    and say why in a note of their own), and not where its tree has no error node (the tree decides), except for a
    literal or comment left open outside JS/TS, which hides the functions after it from the rules that tell which
    functions to measure (the Swift grammar, for one, reads an unclosed comment without an error node); JS/TS: the
    language rows' may_hold_jsx"""
    from . import tree_sitter_parser
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not parser.is_available() or tree_sitter_parser.function_lengths_unavailable(rel, code, parser) is not None:
        return False
    row = language_row(language)
    if shape == OPEN and (row is None or not row.may_hold_jsx):
        return True
    return not tree_reads_cleanly(rel, code, language)


def tree_reads_cleanly(rel: str, code: str, language: str) -> bool:
    """Whether tree-sitter reads code (the content of rel) without an error node, in the grammar of its extension or,
    for JavaScript, whose Flow its own grammar cannot read, in the TSX grammar (language_table.read_again_by_tsx); False
    where tree-sitter cannot read the file (its own note stands then)"""
    from . import tree_sitter_parser
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not parser.is_available() or tree_sitter_parser.function_lengths_unavailable(rel, code, parser) is not None:
        return False
    path = PurePosixPath(rel or "a")
    paths = [str(path.with_suffix(path.suffix.lower()))] + ([str(path.with_suffix(".tsx"))]
                                                             if read_again_by_tsx(language) else [])
    for parse_path in paths:
        try:
            result = parser.parse_file(parse_path, code)
        except tree_sitter_parser.TreeSitterFailure:
            continue
        if result is not None and not result.has_error:
            return True
    return False


def affected_checks(language: str, shape: str) -> List[str]:
    """The checks (named as their notes name them) whose reading the shape affects in the language"""
    return [_CHECKS[name] for name in AFFECTED[language].get(shape, "").split()]


def unclosed_notes(checker, rel: str, code: str, language: str, generated: bool, notes: List[str],
                   project_map: Optional[Dict] = None) -> List[str]:
    """The notes of the checks of checker (a CoreChecker) that read code, the content of rel, when its structure does
    not close (source_closure.unclosed_structure), in the order the checks run; notes are the file's notes so far"""
    if read_by_ast(language):
        return []
    found = unclosed_structure(code, language, rel)
    if found is None or not found.followed or not _counter_decides(rel, code, language):
        return []
    affected = affected_checks(language, found.shape)
    if found.shape == LINE and not checker._declared_functions(code, language):
        affected = [check for check in affected if check not in _TREE_CHECKS]
    if CELLS[(language, "function length")].engine == TREE_SITTER \
            and any(check in _TREE_CHECKS for check in affected) \
            and not _tree_may_have_lost(rel, code, language, found.shape):
        affected = [check for check in affected if check not in _TREE_CHECKS]
    label = LANGUAGE_LABELS[language]
    found_notes = [unclosed_note(check, label, found.kind, found.line)
                   for check in _reading_checks(checker, rel, code, language, generated, notes, project_map or {},
                                                found.quoting)
                   if check in affected]
    if not checker._nesting_limited(language, rel):
        return found_notes
    # the depth is measured with the lengths: where a nesting limit is in effect its note follows the length's (N8)
    return [item for note in found_notes
            for item in ([note, nesting_depth_note(note)] if note.check == _CHECKS["F"] else [note])]


def unclosed_naming_note(code: str, language: str, rel: str = "") -> List[str]:
    """The naming note of code of language whose structure does not close, for the check_naming tool, which checks
    the names of every path it is given (AZL-27's naming_skips); [] when it closes"""
    found = None if read_by_ast(language) else unclosed_structure(code, language, rel)
    if found is None or not found.followed or NAMING not in affected_checks(language, found.shape) \
            or not _counter_decides(rel, code, language):
        return []
    return [unclosed_note(NAMING, LANGUAGE_LABELS[language], found.kind, found.line)]


def _reading_checks(checker, rel: str, code: str, language: str, generated: bool, notes: List[str],
                    project_map: Dict, quoting: bool) -> List[str]:
    """The checks that run for the file and read its code by the structure that does not close, named as their notes
    name them (quoting: source_closure.Unclosed.quoting, whether a literal or comment is left open in the code as far
    as it is read); the forbidden-pattern check as it says itself (ForbiddenPatternChecker.reads_by_structure)"""
    from .scanner import FUNCTION_LENGTH_FAMILIES
    exempt = checker.partly_exempt(rel)
    duplication = checker._checkers_for(language)[2]

    def said(words: str) -> bool:
        """Whether a note of the check says why it is not made; a note of the shapes it does not measure, or that the
        kinds of a file whose tree holds an error are not named, says nothing of that, so the note that the code does
        not close is said beside it (the review of kinds-named, H1)"""
        from .core_language_notes import KindsUnreadNote, ShapesNote
        return any(str(note).startswith(words) and not isinstance(note, (ShapesNote, KindsUnreadNote))
                   for note in notes)

    runs = {
        _CHECKS["N"]: not generated and KIND.naming not in exempt and not said(_CHECKS["N"] + " ("),
        _CHECKS["L"]: KIND.dependency not in exempt and not said(_CHECKS["L"]),
        _CHECKS["F"]: not generated and KIND.size not in exempt and not said(_CHECKS["F"])
        and language_family(language) in FUNCTION_LENGTH_FAMILIES,
        _CHECKS["DN"]: KIND.duplication not in exempt and duplication.enabled
        and DuplicationChecker.supports(language) and not said(_CHECKS["DN"]),
        _CHECKS["DB"]: KIND.duplicate_content not in exempt and not said(_CHECKS["DB"])
        and duplication.content_applies(code, project_map, rel, generated),
        _CHECKS["P"]: KIND.pattern not in exempt
        and checker.checker_of(language, _PATTERN_CHECKER).reads_by_structure(language, quoting),
    }
    checks = [check for check, running in runs.items() if running]
    if any(R_SECTION_CELLS.get((language, check)) == OWN for check in R_SECTION_CHECKS):  # the r section runs (table)
        checks += _r_section_checks(checker, exempt, generated)
    test = checker.checker_of(language, "test")
    if not generated and KIND.test_presence not in exempt and test.enabled and TestCoverageChecker.has_patterns(language) \
            and not test._leaves_out_as_test_code(rel, code, project_map):  # the check's own predicate of test code
        checks.append(_CHECKS["T"])
    return checks


def _r_section_checks(checker, exempt, generated: bool) -> List[str]:
    """The checks of the r section that read an R file's code, as configured (a generated file: the entry-point rule
    of script structure only)"""
    settings = checker._r_structure().settings
    if not settings:
        return []
    structure = settings.get("entry_points") if generated else \
        settings.get("top_level") or settings.get("targets_file") or settings.get("entry_points")
    runs = {_CHECKS["SS"]: structure and KIND.script_structure not in exempt,
            _CHECKS["IG"]: not generated and (settings.get("implicit_globals") or {}).get("enabled")
            and KIND.implicit_global not in exempt,
            _CHECKS["SE"]: not generated and (settings.get("side_effects") or settings.get("read_only"))
            and KIND.side_effect not in exempt}
    return [check for check, running in runs.items() if running]
