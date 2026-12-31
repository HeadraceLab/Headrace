"""The reasons and remedies of a Python parse_error: the advice for each kind of reason and how a reason is classified.
Split out of checkers/base.py, which re-exports every name. How a source declares its encoding, and whether that can be
used, is source_decoding's, where the scan asks it too; this module goes on giving the two names."""
import sys
from typing import Optional

from ..parse_isolation import FILE_TOTAL_ESTIMATE, IMPORT_STATEMENT, NESTED_TOO_DEEP, TOO_COMPLEX, WORST_CASE_ESTIMATE
from ..source_decoding import declared_encoding, source_encoding_problem  # noqa: F401  (re-exported: moved there)
from ..utils import NO_PARSE_THREAD_PREFIX, PARSE_THREAD_DIED_PREFIX, SOURCE_TOO_LARGE_PREFIX


# The words below are imported from parse_isolation, whose "code too complex" reasons use the same words (tests check
# every reason there against these constants). When parse isolation judges that source would cost the parser a pathological amount, the reason starts
# with TOO_COMPLEX; when recursion goes too deep in the subprocess (a definitive result, independent of the limits), the
# reason also contains NESTED_TOO_DEEP.
# When the worst-case estimated memory of a name in an import statement is at least the built-in budget (or the memory
# limit) and it is rejected outright without a trial parse, the reason contains these words, whatever the transient
# flag of the exception
_WORST_CASE_ESTIMATE = WORST_CASE_ESTIMATE
# Of those, when the estimates for dotted import names across the whole file add up to at least the budget (rather than
# a single name), the reason also contains these words, and the advice speaks of the total
_FILE_TOTAL_ESTIMATE = FILE_TOTAL_ESTIMATE
# Of the other reasons that do not depend on the limits, a name in an import statement that has too many segments
# contains these words
_IMPORT_STATEMENT = IMPORT_STATEMENT
_PARSER_STACK_OVERFLOW = "Parser stack overflowed"
_SKIPPED_CHECKS = "when parsing fails, the naming, dependency, duplication, and other checks cannot be performed"
_SYNTAX_ADVICE = "fix the syntax errors, then check again"
_RAISE_LIMITS = "raise HEADRACE_PARSE_TIMEOUT (seconds) or HEADRACE_PARSE_MEMORY_MB"
_IGNORE_GENERATED = "generated files (large data tables, resource files, etc.) can be exempted with enforcement.ignore_patterns"
_NEWER_PYTHON = "or use a Python 3.11 or later interpreter (which has no such limit)"


def _memory_advice() -> str:
    """Remedy for a MemoryError without a message (or with an unrecognized explanation): the interpreter raised it while
    parsing directly in this process, so the trial-parse limit settings do not apply; before 3.12 the parser's own nesting
    limit is reported the same way, so nesting too deep cannot be told apart from out of memory"""
    if sys.version_info < (3, 12):
        return ("the interpreter reported out of memory while parsing; on this version the parser's own nesting limit is "
                "reported the same way, so nesting too deep cannot be told apart from out of memory: split up deeply nested "
                "expressions or statements, then check again (Python 3.12 and later can tell the two apart); if the code is "
                f"genuinely normal, split the file into smaller ones; {_IGNORE_GENERATED}")
    return ("the interpreter reported out of memory while parsing: split the file into smaller ones or split up overly long "
            f"statements, then check again; {_IGNORE_GENERATED}")


# Remedy for each kind of reason (without the trailing _SKIPPED_CHECKS)
_ADVICE = {
    "syntax": _SYNTAX_ADVICE,
    "limits": ("the trial parse did not finish within the limits (timeout, memory limit exceeded, or abnormal subprocess "
               "exit), which depends on machine load and the limit settings: if the code is genuinely normal, you can "
               f"{_RAISE_LIMITS}; {_IGNORE_GENERATED}"),
    "nesting": ("nesting too deep, beyond the interpreter's fixed nesting limit (a definitive result; raising the limits "
                f"does not help): split up the deeply nested expressions or statements, then check again; {_IGNORE_GENERATED}"),
    "long_name": ("a module name in the import statement has too many segments (real code contains no such names): "
                  "shorten the name, then check again"),
    # An estimate rejection never ran a trial parse, so it must not say "did not finish within the limits"; the budget is a
    # constant, so raising the time or memory limit does not help
    "heavy_name": ("the name in the import statement is abnormally long (real code contains no such names), and the "
                   "worst-case estimate of the memory to parse it is not below the built-in budget of 1 MB, so it was "
                   "rejected outright: shorten the name, then check again, or exempt this file with "
                   "enforcement.ignore_patterns"),
    "heavy_file": ("the worst-case estimates of the memory for the dotted import names across the whole file add up to at "
                   "least the built-in budget of 16 MB (real code contains no such files), so it was rejected outright: "
                   "spread these imports over several files, or exempt this file with enforcement.ignore_patterns"),
    # When the kind is unrecognized and there is no transient attribute, it cannot be determined: list every remedy
    "general": ("code too complex for the parser to handle: if a name in an import statement is too long, shorten it; if "
                "nesting is too deep, split up the expression or statement; if the trial parse times out or exceeds its "
                f"memory limit, you can {_RAISE_LIMITS}; {_IGNORE_GENERATED}"),
    # A MemoryError that does not start with "code too complex": the interpreter's own carries no message; the size limit and
    # parse thread problems on 3.10 carry an explanation
    "memory": _memory_advice(),
    "too_large": ("on Python 3.10 a single file exceeds the size limit for safe parsing (the parser on this "
                  f"version has no C stack protection): split the file into smaller ones, {_NEWER_PYTHON}; "
                  f"{_IGNORE_GENERATED}"),
    "no_thread": ("on Python 3.10 parsing is handed to a dedicated large-stack thread, which cannot be created now "
                  "(the thread count or address space is limited), so only source up to the size limit can be parsed in "
                  "the current thread: relax these limits, then check again, or split the file into smaller ones, "
                  f"{_NEWER_PYTHON}; {_IGNORE_GENERATED}"),
    "thread_died": ("on Python 3.10 the parse thread exited unexpectedly and this parse did not finish (the next "
                    "check recreates the thread): check again, and if it keeps happening, use a Python 3.11 or later "
                    "interpreter"),
}
# The advice for these kinds does not itself state the reason, so pre_flight_check prefixes it with "code too complex: "
_TOO_COMPLEX_KINDS = frozenset({"limits", "nesting", "long_name", "heavy_name", "heavy_file"})


def _memory_error_kind(detail: str) -> str:
    """Kind of a MemoryError that does not start with "code too complex": the ones utils.parse_python_ast raises itself on
    3.10 carry an explanation (starting with constants shared in utils), and the interpreter's own carry no message
    (detail is the type name); an unrecognized explanation is treated as out of memory"""
    if detail.startswith(SOURCE_TOO_LARGE_PREFIX):
        return "too_large"
    if detail.startswith(NO_PARSE_THREAD_PREFIX):
        return "no_thread"
    if detail.startswith(PARSE_THREAD_DIED_PREFIX):
        return "thread_died"
    return "memory"


def _parse_error_kind(detail: str, transient: bool, recursion: bool, memory: bool = False) -> str:
    """Kind of reason for a parse_error. transient is the parse exception's attribute of the same name (set when
    it depends on load and limits); recursion means the interpreter's nesting limit was hit while parsing directly in this
    process (also nesting too deep; see _hits_nesting_limit); memory means the exception is a MemoryError (when it does
    not start with "code too complex", see _memory_error_kind)"""
    if not detail.startswith(TOO_COMPLEX):
        if recursion:
            return "nesting"
        return _memory_error_kind(detail) if memory else "syntax"
    if _WORST_CASE_ESTIMATE in detail:     # before transient: estimate rejections are classified by wording, whatever their transient flag
        return "heavy_file" if _FILE_TOTAL_ESTIMATE in detail else "heavy_name"
    if transient:
        return "limits"
    if NESTED_TOO_DEEP in detail:
        return "nesting"
    if _IMPORT_STATEMENT in detail:
        return "long_name"
    return "general"


def _advice_kind(suggestion: str) -> Optional[str]:
    """Which _ADVICE kind a parse_error suggestion belongs to; None if unrecognized (for example, the suggestion from
    too_complex_violation when the check itself fails)"""
    for kind, advice in _ADVICE.items():
        if suggestion.startswith(advice):
            return kind
    return None


def _hits_nesting_limit(error: BaseException) -> bool:
    """The interpreter's fixed nesting limit was hit while parsing directly in this process: RecursionError, and from 3.12
    on the MemoryError reported by the parser's own stack limit (Parser stack overflowed). Consistent with the "nesting too deep"
    verdict in the parse isolation subprocess"""
    return isinstance(error, RecursionError) or (
        isinstance(error, MemoryError) and str(error).startswith(_PARSER_STACK_OVERFLOW))


def _first_two_lines(code: str) -> str:
    end = -1
    for _ in range(2):
        end = code.find("\n", end + 1)
        if end == -1:
            break
    return code if end == -1 else code[:end + 1]
