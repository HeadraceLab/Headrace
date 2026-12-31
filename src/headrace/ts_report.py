"""Matching the function records of a tree-sitter parse to the functions the regex rules declare (used by
tree_sitter_parser.declared_function_report): the details of the matched records, the declarations without a body, and
the second, TSX parse of a JavaScript file (D11.3)."""
import bisect
import itertools
import re
from pathlib import Path
from typing import Dict, Iterable, Optional, Set, Tuple

from .language_table import grammar_row
from .source_masking import _LINE_BREAK
from .ts_languages import HAS_ERROR, START_COLUMN
from .ts_nesting import NESTING_DEPTH, nesting_asked

# A start column no record has: the key of a record is not asked (ruling RJ-8)
_NO_START = object()


def _chosen_records(records, wanted) -> Dict[Tuple[str, int], dict]:
    """{(name, line): record} of the records that match a wanted declaration with a length; when several match one
    declaration, the longest one is chosen (the first of equally long ones)"""
    chosen: Dict[Tuple[str, int], dict] = {}
    for record in records:
        key = (record.get("name"), record.get("line"))
        length = int(record.get("length") or 0)
        if key in wanted and length > 0 and (key not in chosen or length > int(chosen[key].get("length") or 0)):
            chosen[key] = record
    return chosen


def _record_details(record) -> tuple:
    """(lines, nested functions, own lines) of a function record, and its nesting depth after them when the parse
    measured it (ts_nesting: asked for, the record holds NESTING_DEPTH)"""
    length = int(record.get("length") or 0)
    nested = int(record.get("nested_functions") or 0)
    own = record.get("own_lines")
    details = (length, nested, int(own) if own is not None else (None if nested else length))
    return details + (int(record[NESTING_DEPTH]),) if NESTING_DEPTH in record else details


def _matched_details(records, wanted) -> Dict[Tuple[str, int], Tuple[int, int, Optional[int]]]:
    """{(name, line): (lines, nested functions, own lines)} of the records that match a wanted declaration with a
    length; when several match one declaration, the longest one counts (the first of equally long ones)"""
    return {key: _record_details(record) for key, record in _chosen_records(records, wanted).items()}


def _first_parse_details(result, wanted):
    """The details of the first parse's records that match a wanted declaration, and, for a JavaScript file, apart
    from them those of the records whose node holds errors that RJ7's rule does not accept (HAS_ERROR; rework RJ,
    ruling RJ-2): such a function is asked of the second (TSX) parse, and its first-parse length is used only when
    that parse gives none, as on main (error recovery can run the node far past the function's end). Among several
    records of one declaration the choice is main's, the longest; the rule applies to the chosen one (ruling RJ-6)"""
    chosen = _chosen_records(result.functions if result else [], wanted)
    grammar = grammar_row(result.language) if result is not None else None
    second_parse = grammar is not None and grammar.tsx_second_parse
    details = {key: _record_details(record) for key, record in chosen.items()
               if not (second_parse and record.get(HAS_ERROR))}
    fallback = {key: _record_details(record) for key, record in chosen.items() if key not in details}
    # where each asked record starts (ruling RJ-8): a second-parse record must start at the same line and column
    starts = {key: chosen[key].get(START_COLUMN) for key in fallback}
    return details, fallback, starts


def _bodiless(result, wanted) -> Set[Tuple[str, int]]:
    """The wanted declarations the grammar read as declarations without a body (D11.4: an overload signature, declare
    function, a .d.ts declaration), which have no length to measure"""
    found = {(name, int(line)) for name, line in (getattr(result, "bodiless_functions", None) or [])}
    return found & wanted


def _tsx_details(parser, path: Path, content: str, missing, asked=None, nesting: bool = False):
    """D11.3: the details the TSX grammar gives for the declarations the JavaScript grammar left without a record (Flow
    signatures) whose node holds no error or missing node (RJ1: error recovery can run a node far past the function's
    end), and the ones it reads without a body (Flow's declare function). For the declarations in asked (measured by
    the first parse from a node with errors, rework RJ, ruling RJ-2), the longest TSX record of the name and line is
    chosen whatever its errors, and its length is used only when that record holds none that RJ7's rule refuses
    (ruling RJ-7), among the records that start at the line and column of the first parse's (asked maps each key to
    that column; ruling RJ-8). The other declarations are chosen the same way (the longest record whatever its errors,
    used only when it holds none; ruling P1a), so a nested function of the same name on the declaration line gives
    the outer one no length. A failure of the parse is raised (TreeSitterFailure) and treated like a failure of the
    first parse (RJ2)"""
    result = parser.parse_file(str(path.with_suffix(".tsx")), content, **nesting_asked(nesting))
    bodiless = _bodiless(result, missing)
    asked = asked or {}
    every = result.functions if result else []
    errors = list(getattr(result, "error_lines", None) or [])
    # the older path too chooses before it refuses (ruling P1a): a nested same-named record gives no length
    details = {key: _record_details(record) for key, record in
               _chosen_records(every, missing - bodiless - set(asked)).items() if not record.get(HAS_ERROR)}
    same_start = [record for record in every
                  if asked.get((record.get("name"), record.get("line")), _NO_START) == record.get(START_COLUMN)]
    details.update((key, _record_details(record)) for key, record in
                   _chosen_records(same_start, (missing & set(asked)) - bodiless).items() if not record.get(HAS_ERROR))
    return details, bodiless, errors


def _within(spans):
    """Whether a line lies in one of the [first, last] line spans"""
    spans = sorted((int(span[0]), int(span[1])) for span in spans)
    starts = [first for first, _ in spans]
    ends = list(itertools.accumulate((last for _, last in spans), max))

    def within(line: int) -> bool:
        before = bisect.bisect_right(starts, line) - 1
        return before >= 0 and ends[before] >= line

    return within


def _unread_count(result, missing: Iterable[Tuple[str, int]], more_errors: Iterable = (), content: str = "") -> int:
    """The number of the missing declarations (no record, not bodiless) that are functions the grammar could not
    read: all but those on a line of a Rust macro invocation or definition (result.token_tree_lines), and for JS/TS
    only those whose line lies in or touches an error or missing node of the tree (result.error_lines, and
    more_errors, those of the TSX parse of a JavaScript file; rework RJ5): on a clean line the rules and the grammar
    merely disagree on what a function is (var X = function () { ... }(); holds the function's result). On a line of
    content with several recognized declarations, the node must touch the declaration's own stretch (ruling J3); the
    grammar rows' unread_counted_by_error_lines says which grammars count by the error lines"""
    in_token_tree = _within(result.token_tree_lines)
    grammar = grammar_row(result.language)
    if grammar is not None and grammar.unread_counted_by_error_lines:
        spans = list(getattr(result, "error_lines", None) or []) + list(more_errors)
        on_error = _within(spans)
        candidates = [key for key in missing if on_error(key[1])]
        stretches = _stretches(content, {line for _, line in candidates}) if candidates else {}
        touched = _touched_stretches(spans, stretches)
        return sum(1 for name, line in candidates
                   if len(stretches.get(line, ())) <= 1 or (name, line) in touched)
    return sum(1 for key in missing if not in_token_tree(key[1]))


def _stretches(content: str, lines: Set[int]) -> Dict[int, list]:
    """J3: for each of the lines (numbered from 1) of content, its recognized function declarations as [(name, first
    byte column, first byte column of the next declaration on the line or None)], in the grammar's columns (bytes of
    the UTF-8 text, lone carriage returns read as line breaks, as tree_sitter_parser parses it)"""
    from .checkers.js_source import JS_FUNCTION_DECL, mask_js
    from .js_masking import normalize_lone_cr
    text = normalize_lone_cr(content)
    masked = mask_js(text)
    starts = [0] + [match.end() for match in re.finditer("\n", text)]
    found: Dict[int, list] = {}
    for line in lines:
        if not 0 < line <= len(starts):
            continue
        begin = starts[line - 1]
        end = starts[line] - 1 if line < len(starts) else len(text)
        heads = []
        for match in JS_FUNCTION_DECL.finditer(masked, begin, end):
            name = next((group for group in match.groups() if group), None)
            if name:
                heads.append((name, len(text[begin:match.start()].encode("utf-8", "replace"))))
        found[line] = [(name, column, heads[i + 1][1] if i + 1 < len(heads) else None)
                       for i, (name, column) in enumerate(heads)]
    return found


def _touched_stretches(spans, stretches: Dict[int, list]) -> Set[Tuple[str, int]]:
    """J3: the (name, line) declarations of the lines with several declarations whose stretch an error or missing
    node touches. A node covers every line strictly between its first and last line whole, and on its first and last
    line the bytes [first column, max(first column, end column - 1)] (from the line's start on its last line, to the
    line's end on its first line when it ends later); a stretch is [its column, the next declaration's column - 1].
    The whole-line cover is summed over the sorted lines once, each line's partial nodes are sorted once and each
    stretch is looked up by bisection, so the work stays near linear in the nodes and declarations"""
    lines = sorted(line for line, heads in stretches.items() if len(heads) > 1)
    if not lines:
        return set()
    partial: Dict[int, list] = {line: [] for line in lines}
    cover = [0] * (len(lines) + 1)
    for span in spans:
        first, last = int(span[0]), int(span[1])
        start, end = (int(span[2]), int(span[3])) if len(span) > 3 else (0, None)
        whole_from, whole_to = (first + 1, last - 1) if end is not None else (first, last)
        if whole_from <= whole_to:
            cover[bisect.bisect_left(lines, whole_from)] += 1
            cover[bisect.bisect_right(lines, whole_to)] -= 1
        if end is None:
            continue
        if first in partial:
            partial[first].append((start, max(start, end - 1) if last == first else float("inf")))
        if last != first and last in partial:
            partial[last].append((0, max(0, end - 1)))
    touched = set()
    for line, whole in zip(lines, itertools.accumulate(cover)):
        nodes = sorted(partial[line])
        firsts = [node[0] for node in nodes]
        reach = list(itertools.accumulate((stop for _, stop in nodes), max))
        for name, column, following in stretches[line]:
            # The nodes starting before the stretch ends; one of them must reach its start
            count = len(nodes) if following is None else bisect.bisect_left(firsts, following)
            if whole > 0 or (count and reach[count - 1] >= column):
                touched.add((name, line))
    return touched


# RJ6: the modifiers that may stand before `function` in one statement, `declare` among them; a line break may follow
# export and default, not declare or async, which a line break ends as an identifier statement (automatic semicolon
# insertion; rework RF5)
_MODIFIERS_BEFORE = re.compile(r"(?:^|[^\w$])((?:(?:export|default)\s+|(?:async|declare)[^\S\r\n\u2028\u2029]+){1,4})$")
_MODIFIER_WINDOW = 200
_FUNCTION_NAME = re.compile(r"\bfunction\s*(?:\*\s*)?([\w$]+)")


def _declared_without_body(content: str, missing: Set[Tuple[str, int]], every: bool = False) -> Set[Tuple[str, int]]:
    """RJ6: the missing JS/TS declarations that are declarations without a body by their text, the keyword declare
    before function in the same statement with no line break after it (rework RF5): declare function, export declare
    function, Flow's declare export function, read on the code with comments and strings masked; also inside a
    declare module block the grammars cannot read. With every, only those whose every occurrence on the line is such
    a declaration and that no const/let/var function of the name on the line joins (ruling P1b and its rework:
    `declare function f(): void; function f() {` and `...; const f = () => {` keep the function's length)"""
    if not missing:
        return set()
    from .checkers.js_source import mask_js
    masked = mask_js(content)
    starts = [0] + [match.end() for match in _LINE_BREAK.finditer(masked)]
    by_line: Dict[int, Set[str]] = {}
    for name, line in missing:
        if 0 < line <= len(starts):
            by_line.setdefault(line, set()).add(name)
    found, bodied = set(), set()
    for line, names in by_line.items():
        end = starts[line] if line < len(starts) else len(masked)
        for match in _FUNCTION_NAME.finditer(masked, starts[line - 1], end):
            if match.group(1) not in names:
                continue
            before = _MODIFIERS_BEFORE.search(masked[max(0, match.start() - _MODIFIER_WINDOW):match.start()])
            (found if before and "declare" in before.group(1).split() else bodied).add((match.group(1), line))
        if every:  # a const/let/var function of the name on the line is a real one too (rework of P1b)
            bodied.update((name, line) for name in _value_functions(masked, starts[line - 1], end) & names)
    return found - bodied if every else found


def _value_functions(masked: str, begin: int, end: int) -> Set[str]:
    """The names the JS/TS rules recognize in masked[begin:end] as functions assigned to const, let or var"""
    from .checkers.js_source import JS_FUNCTION_DECL
    return {match.group(match.lastindex) for match in JS_FUNCTION_DECL.finditer(masked, begin, end)
            if match.lastindex and match.lastindex > 1}


def _drop_declared(content: str, details: dict) -> Set[Tuple[str, int]]:
    """Ruling P1b: the measured JS/TS declarations that are declarations without a body by their text (RJ6's rule,
    _declared_without_body), removed from details and returned: a Flow declare function whose return type spans
    several lines can give the grammar a node that runs over the next function"""
    if "declare" not in content:
        return set()
    found = _declared_without_body(content, set(details), every=True)
    for key in found:
        del details[key]
    return found
