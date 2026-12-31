"""The second parse of a C# file with its preprocessor directive lines blanked (used by
tree_sitter_parser.declared_function_report).

A directive inside an expression (an #if in the middle of a condition, between the arms of a switch expression)
gives the C# grammar errors that span lines, so the trust rule (ts_visit._error_is_local) leaves the function that
holds it unread; with tree-sitter-c-sharp 0.24.0 the error recovery can turn a whole file into one error node. When
the first parse leaves a declared function of a C# file unread and the file has a directive line, the copy of the
source with each directive line replaced by spaces (the same byte offsets and line numbers; the directive lines are
those mask_source finds, so an #if inside a string or a comment is none) is parsed once more, through the same
worker process, time limit and trust rule, under a path of its own (copy_path: the worker forgets the failures
remembered for a path when a parse of that path succeeds, so a copy whose parse failed is not tried again on each
request). An unread function takes the second parse's length when that parse reads it; every length of the first
parse stays. A second parse that fails changes nothing.

Blanking the directives runs the branches of each #if group together. A branch that opens or closes a brace the
other branches open or close too (#if A, one opening line, #else, another, one shared body) makes the copy's braces
differ from those of every real configuration, and the grammar can then read it without an error and with a wrong
length. A second-parse record is therefore used only when every conditional group (#if, #elif, #else, #endif) with
a directive line inside the record's lines lies wholly inside them and each of its branches is balanced in braces in
the masked source (no } before its {, as many { as }): then removing the branches a configuration does not take
leaves the record's braces paired as in the copy. An #if without #endif, or an #elif, #else or #endif without #if,
refuses every record that holds it.
"""
import re
from bisect import bisect_left, bisect_right
from itertools import accumulate
from pathlib import Path
from typing import Dict, List, Tuple

from .language_table import grammar_row
from .source_masking import line_at, newline_offsets
from .ts_nesting import nesting_asked
from .ts_report import _chosen_records, _record_details
from .ts_worker import TreeSitterFailure

_DIRECTIVE_NAME = re.compile(r"\s*#\s*(\w*)")
_OPENING, _BRANCHES, _CLOSING = "if", ("elif", "else"), "endif"
_NOWHERE = float("inf")  # the line of a group's missing #if (negated) or #endif
_BRACE = re.compile("[{}]")


def _directives(content: str) -> Tuple[str, List[Tuple[int, int]]]:
    """The masked source and the (start, end) offsets of its directive lines (mask_source)"""
    from .source_masking import mask_source
    spans: List[Tuple[int, int]] = []
    masked = mask_source(content, "csharp", directives=spans)
    return masked, spans


def _blanked(content: str, spans) -> str:
    """content with each directive span replaced by as many spaces as its UTF-8 bytes (the offsets the grammar sees)"""
    pieces, done = [], 0
    for start, end in spans:
        pieces.append(content[done:start])
        pieces.append(" " * len(content[start:end].encode("utf-8", "replace")))
        done = end
    pieces.append(content[done:])
    return "".join(pieces)


def blank_directives(content: str) -> str:
    """The copy of a C# source with each preprocessor directive line replaced by spaces (content itself without one)"""
    return _blanked(content, _directives(content)[1])


def copy_path(parse_path: str) -> str:
    """The path the copy is parsed under: one of its own with the same suffix (the same grammar), so that a success
    of the first parse, which makes the worker forget the failures remembered for its path, keeps the copy's"""
    path = Path(parse_path)
    return str(path.with_name(f"{path.stem}.directives-blanked{path.suffix}"))


def _line(breaks: List[int], offset: int) -> int:
    """The line (from 1) of an offset of the masked source, where a lone carriage return is a line break; breaks is
    newline_offsets(masked), built once a file (a count from the start for every directive was quadratic)"""
    return line_at(breaks, offset)


def _groups(content: str, masked: str, spans) -> List[Tuple[Tuple[float, ...], bool]]:
    """(lines, balanced) of each conditional group: the lines of its directives in order (-inf for a missing #if,
    inf for a missing #endif), and whether each branch is balanced in braces in the masked source (False when a
    directive is missing; _balanced_groups, for all closed groups at once)"""
    open_groups: List[List[int]] = []  # per open group: the offsets of its directives
    groups: List[Tuple[Tuple[float, ...], bool]] = []
    closed: List[Tuple[int, List[int]]] = []  # per closed group: its place in groups and the offsets of its directives
    breaks = newline_offsets(masked)
    for start, end in spans:
        name = _DIRECTIVE_NAME.match(content, start, end)
        kind = name.group(1) if name else ""
        if kind == _OPENING:
            open_groups.append([start])
        elif kind in _BRANCHES or kind == _CLOSING:
            if not open_groups:
                groups.append(((-_NOWHERE, _line(breaks, start)), False))
            elif kind == _CLOSING:
                offsets = open_groups.pop() + [start]
                closed.append((len(groups), offsets))
                groups.append((tuple(_line(breaks, offset) for offset in offsets), False))
            else:
                open_groups[-1].append(start)
    for offsets in open_groups:
        groups.append((tuple(_line(breaks, offset) for offset in offsets) + (_NOWHERE,), False))
    for (place, _), balanced in zip(closed, _balanced_groups(masked, breaks, [offsets for _, offsets in closed])):
        groups[place] = (groups[place][0], balanced)
    return groups


def _balanced_groups(masked: str, breaks: List[int], groups: List[List[int]]) -> List[bool]:
    """Whether each branch of each closed group (the text from the line after one of its directives to the next) is
    balanced in braces: no } before its {, as many { as }. In steps linear in the braces and the branches (row C11-1:
    a scan of each branch's text read a nested group's braces again for every group around it): the depth after each
    brace of the file is summed once, and a branch is balanced when the depth after its last brace is the depth before
    its first and no depth between is below it (the least of a run of depths: _range_minima)"""
    offsets = [brace.start() for brace in _BRACE.finditer(masked)]
    depths = list(accumulate(1 if masked[offset] == "{" else -1 for offset in offsets))
    runs: List[Tuple[int, int]] = []  # per branch with a brace: the run of the braces' indexes it holds
    owners: List[int] = []  # the group of each run
    for group, directives in enumerate(groups):
        for start, end in zip(directives, directives[1:]):
            # the branch begins after its directive's line break (masked.find("\n", start) + 1, as the rule has read
            # it: none after it reads from the file's start)
            following = bisect_left(breaks, start)
            begin = breaks[following] + 1 if following < len(breaks) else 0
            low, high = bisect_left(offsets, begin), bisect_left(offsets, end)
            if begin < end and low < high:
                runs.append((low, high))
                owners.append(group)
    balanced = [True] * len(groups)
    for (low, high), least, group in zip(runs, _range_minima(depths, runs), owners):
        before = depths[low - 1] if low else 0
        if least < before or depths[high - 1] != before:
            balanced[group] = False
    return balanced


def _range_minima(values: List[float], runs: List[Tuple[int, int]]) -> List[float]:
    """min(values[low:high]) of each (low, high) of runs (low < high), in one sweep: the runs by their end, a stack of
    the indexes whose values are below every value after them (each index pushed and popped at most once), and the
    first index of the stack at or after low, found by a binary search"""
    minima: List[float] = [0] * len(runs)
    stack: List[int] = []
    done = 0
    ends = [high for _, high in runs]
    for which in sorted(range(len(runs)), key=ends.__getitem__):
        low, high = runs[which]
        while done < high:
            while stack and values[stack[-1]] >= values[done]:
                stack.pop()
            stack.append(done)
            done += 1
        minima[which] = values[stack[bisect_left(stack, low)]]
    return minima


def _consistent_records(records: List[Tuple[int, int]], groups) -> List[bool]:
    """Whether the lines [first, last] of each record pass the group rule: every group with a directive line in them
    lies wholly inside them with balanced branches. The groups are indexed by their directive lines (row C11-1: each
    record was compared with every group): over the directive lines of a record, the least first line of their groups
    must not be before first (an unbalanced group's first line counts as -inf, so it refuses every record that holds
    a line of it) and the greatest last line not after last"""
    marks = sorted((line, lines[0] if balanced else -_NOWHERE, lines[-1])
                   for lines, balanced in groups for line in lines if abs(line) != _NOWHERE)
    lines_in_order = [line for line, _, _ in marks]
    runs: List[Tuple[int, int]] = []
    held: List[int] = []  # the records with a directive line, by their place in records
    for place, (first, last) in enumerate(records):
        low, high = bisect_left(lines_in_order, first), bisect_right(lines_in_order, last)
        if low < high:
            runs.append((low, high))
            held.append(place)
    consistent = [True] * len(records)
    starts = _range_minima([start for _, start, _ in marks], runs)
    ends = _range_minima([-end for _, _, end in marks], runs)
    for place, (first, last), start, end in zip(held, (records[place] for place in held), starts, ends):
        consistent[place] = first <= start and -end <= last
    return consistent


def directive_details(parser, parse_path: str, content: str, first, missing, nesting: bool = False
                      ) -> Dict[Tuple[str, int], tuple]:
    """The details the second parse (of the copy with the directive lines blanked) gives the missing declarations
    {(name, line)}, those the first parse (first, its result) left unread: {} unless first is the result of a parse by
    a grammar whose files get the second parse (the grammar row's directive_second_parse: C#'s) and some are missing,
    without a directive line, and when the parse fails or gives no result. Among the records of one declaration the
    longest is chosen, then used only when its lines pass the group rule"""
    grammar = grammar_row(first.language) if first is not None else None
    if grammar is None or not grammar.directive_second_parse or not missing:
        return {}
    masked, spans = _directives(content)
    if not spans:
        return {}
    try:
        result = parser.parse_file(copy_path(parse_path), _blanked(content, spans), **nesting_asked(nesting))
    except TreeSitterFailure:
        return {}
    if result is None:
        return {}
    groups = _groups(content, masked, spans)
    chosen = _chosen_records(getattr(result, "functions", None) or [], set(missing))
    lines = [(key[1], key[1] + int(record.get("length") or 0) - 1) for key, record in chosen.items()]
    kept = _consistent_records(lines, groups)
    return {key: _record_details(record) for (key, record), keep in zip(chosen.items(), kept) if keep}
