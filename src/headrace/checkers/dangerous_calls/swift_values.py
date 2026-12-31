"""The argument and literal readers of the dangerous Swift calls (checkers/dangerous_calls/swift.py): the arguments of
a call with their labels, string literals and array literals read from the source, and whether a text is built from
values. Split out of checkers/patterns.py unchanged; checkers/patterns re-exports every name."""

import re
from typing import Dict, List, Optional, Tuple


_SWIFT_NAMED_ARGUMENT = re.compile(r"\s*([^\W\d]\w*)\s*:(?!:)")
_SWIFT_PLUS = re.compile(r"[+(\[{]")
# A single string literal of the masked source: its # run, its quotes, text that is all whitespace (no hole)
_SWIFT_LITERAL = re.compile(r'(#*)("""|")(\s*)\2\1', re.DOTALL)
_SWIFT_LITERAL_START = re.compile(r'#*"')


def _swift_operands(masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int,
                    end: int) -> List[Tuple[int, int]]:
    """The + operands of the Swift expression between start and end, at its own level (brackets, interpolation holes
    among them, jumped over through spans; += is no operator), with the parentheses around the whole expression taken
    off; one pass"""
    while True:
        while start < end and masked[start].isspace():
            start += 1
        while end > start and masked[end - 1].isspace():
            end -= 1
        if start < end and masked[start] == "(" and spans.get(start, (None,))[0] == end - 1:
            start, end = start + 1, end - 1
            continue
        break
    operands: List[Tuple[int, int]] = []
    first = position = start
    while position < end:
        found = _SWIFT_PLUS.search(masked, position, end)
        if found is None:
            break
        position = found.start()
        if masked[position] != "+":
            position = spans[position][0] + 1 if position in spans else position + 1
            continue
        if masked[position + 1:position + 2] in ("+", "="):
            position += 2
            continue
        operands.append((first, position))
        first = position = position + 1
    operands.append((first, end))
    return operands


def _swift_literal(code: str, masked: str, start: int, end: int) -> Optional[str]:
    """The text of the Swift expression between start and end when it is a single string literal without
    interpolation holes (a single-line, triple-quoted or raw string; the text as written, escapes not read), else
    None"""
    while start < end and masked[start].isspace():
        start += 1
    while end > start and masked[end - 1].isspace():
        end -= 1
    match = _SWIFT_LITERAL.fullmatch(masked, start, end)
    if match is None:
        return None
    return code[match.start(3):match.end(3)]


def _swift_has_holes(masked: str, start: int, end: int) -> bool:
    """Whether the operand between start and end is a string literal with interpolation holes: it starts with a
    string's quote (after its # run) and its masked text is more than whitespace between the quotes"""
    while start < end and masked[start].isspace():
        start += 1
    while end > start and masked[end - 1].isspace():
        end -= 1
    opening = _SWIFT_LITERAL_START.match(masked, start, end)
    return opening is not None and _SWIFT_LITERAL.fullmatch(masked, start, end) is None \
        and masked[end - 1:end] in ('"', "#")


def _swift_built(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int) -> bool:
    """Whether the Swift expression between start and end is text built from values: a string literal with
    interpolation holes as an operand, or a + concatenation with an operand that is no string literal (a literal
    alone, or literals joined by +, is constant)"""
    operands = _swift_operands(masked, spans, start, end)
    constant = True
    for left, right in operands:
        if _swift_has_holes(masked, left, right):
            return True
        if _swift_literal(code, masked, left, right) is None:
            constant = False
    return len(operands) > 1 and not constant


def _swift_arguments(masked: str, spans: Dict[int, Tuple[int, List[int]]],
                     opening: int) -> Optional[List[Tuple[Optional[str], int, int]]]:
    """The arguments of the Swift call whose ( is at opening: (label or None, start, end) of each value, split at the
    call's own commas (comments are blank in the masked source); None when the call does not close"""
    if opening not in spans:
        return None
    closing, commas = spans[opening]
    bounds = [opening] + commas + [closing]
    found = []
    for left, right in zip(bounds, bounds[1:]):
        start = left + 1
        label = _SWIFT_NAMED_ARGUMENT.match(masked, start, right)
        if label is not None:
            found.append((label.group(1), label.end(), right))
        elif masked[start:right].strip():
            found.append((None, start, right))
    return found


def _swift_labelled(arguments: List[Tuple[Optional[str], int, int]], label: str) -> Optional[Tuple[int, int]]:
    """The (start, end) of the argument with the label (labels bind by name, in any order)"""
    return next(((start, end) for name, start, end in arguments if name == label), None)


def _swift_array(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int,
                 end: int) -> Optional[List[Optional[str]]]:
    """The elements of an array literal [a, b, ...] between start and end (each a string literal's text, or None for
    any other element); None when the expression is no array literal"""
    while start < end and masked[start].isspace():
        start += 1
    while end > start and masked[end - 1].isspace():
        end -= 1
    if start >= end or masked[start] != "[" or spans.get(start, (None,))[0] != end - 1:
        return None
    closing, commas = spans[start]
    bounds = [start] + commas + [closing]
    elements = []
    for left, right in zip(bounds, bounds[1:]):
        if masked[left + 1:right].strip():
            elements.append(_swift_literal(code, masked, left + 1, right))
    return elements
