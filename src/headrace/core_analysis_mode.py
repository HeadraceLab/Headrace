"""The analysis mode of a file (step 5b of the design of the result of a check, section 4.7; the designer's Part B 10):
how the check read the file, a field of the result (CheckResult.analysis_mode, EnforcementResult.analysis_mode), the
files per mode of a directory (analysis_modes), and the line for a person (the designer's answer 7 A).

The value is decided per file from the language table's reader column (language_table) and the measurement that
gives the function length note (checkers.duplication.measured_function_report, through function_lengths_unavailable),
so the mode and the note cannot disagree: "ast" (Python's parser read the file), "own" (Headrace's own reader alone: R
always, and a language with a grammar when tree-sitter did not read the file: the extra not installed, the file over
the size limit, the grammar missing or failing, the worker timed out, over memory, failed or disabled) and
"own+tree-sitter" (the own reader, and the grammar measured the functions and the bodies). A file whose functions
the rules do not see (none, or a generated file, which is not measured) is handed to no grammar; its mode is
own+tree-sitter when tree-sitter can read it and own otherwise.
"""
from typing import Dict, Iterable, Optional, Tuple

from headrace.language_table import AST as AST_READER, FAMILY_ROW, ROW

AST, OWN, OWN_TREE_SITTER = "ast", "own", "own+tree-sitter"
MODES = (AST, OWN, OWN_TREE_SITTER)
# The words of each mode in the line for a person (smaller choice 14: the language table's words, shortened)
MODE_WORDS = {AST: "ast", OWN: "own reader", OWN_TREE_SITTER: "own reader and tree-sitter"}
ANALYSIS_LINE = "Analysis: {modes}"


def analysis_mode(rel: str, code: str, language: Optional[str], measured=None) -> str:
    """The mode of a file of language that a check read: measured is the check's measurement of its functions
    (measured_function_report: lengths, reason, unread functions, tests), None when the check made none"""
    from headrace import tree_sitter_parser
    row = ROW.get(language or "")
    if row is not None and row.reader == AST_READER:
        return AST
    if row is None or not row.grammars:
        return OWN
    reason = measured[1] if measured is not None else None
    if reason is not None and reason != tree_sitter_parser.UNREADABLE:
        return OWN  # the function length note says why tree-sitter did not measure the file
    if tree_sitter_parser.function_lengths_unavailable(rel, code) is not None:
        return OWN
    # the class-method note of a JS/TS file is the own reader's where its parse failed (the review of class-walk, M1)
    from headrace.core_function_shapes import read_by_the_own_reader
    return OWN if read_by_the_own_reader(code, language or "", rel) else OWN_TREE_SITTER


def function_length_unmeasured_here(language: str, file_path: str, parser=None) -> Optional[str]:
    """Why no function of the language is measured in this environment: the reason tree-sitter can read no file of
    file_path's kind (tree_sitter_parser.unreadable_here) where the language's function length is tree-sitter's
    (language_checks); None where some can be, or where another engine measures it. The one home of the fact: the
    writer of the extra's note asks the same reason (through function_lengths_unavailable), init's count
    (config_proposals._counted) asks this"""
    from headrace import tree_sitter_parser
    from headrace.language_checks import TREE_SITTER, engine
    if engine(language, "function length") != TREE_SITTER:
        return None
    return tree_sitter_parser.unreadable_here(file_path, parser)


def analysis_modes(results: Iterable) -> Dict[str, int]:
    """The number of files per mode of the results (a result without a mode, of a file no check ran for, is not
    counted), by count and then by mode: {"own+tree-sitter": 12, "own": 3}"""
    counts: Dict[str, int] = {}
    for result in results:
        mode = getattr(result, "analysis_mode", None)
        if mode:
            counts[mode] = counts.get(mode, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _has_grammar(path: str) -> bool:
    """Whether the language of the file at path has a grammar (its family's row names one)"""
    from headrace.languages import family_of_path
    family = FAMILY_ROW.get(family_of_path(path) or "")
    return family is not None and any(ROW[name].grammars for name in family.languages)


def analysis_line(files: Iterable[Tuple[str, Optional[str]]], counted: bool = False) -> Optional[str]:
    """The line for a person of the files [(path, mode)] (answer 7 A): None unless a file of a language whose row
    names a grammar was read by the own reader alone; then "Analysis: own reader" for one file, and with counted (a
    directory) the files per mode, "Analysis: own reader and tree-sitter 12 files, own reader 3 files". The one
    function every output for a person calls (check's text and Markdown, both reports and pre-commit)"""
    from headrace.utils import count_noun
    files = [(path, mode) for path, mode in files if mode]
    if not any(mode == OWN and _has_grammar(path) for path, mode in files):
        return None
    if not counted:
        return ANALYSIS_LINE.format(modes=MODE_WORDS[OWN])
    counts = analysis_modes(_Mode(mode) for _, mode in files)
    return ANALYSIS_LINE.format(modes=", ".join(f"{MODE_WORDS[mode]} {count_noun(count, 'file')}"
                                                for mode, count in counts.items()))


class _Mode:
    __slots__ = ("analysis_mode",)

    def __init__(self, mode: str):
        self.analysis_mode = mode
