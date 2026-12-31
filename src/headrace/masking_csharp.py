"""
Masking of C# strings - where a C# string literal ends: regular, verbatim and raw strings, interpolated or not, with
their holes, format clauses and nested strings followed

Moved unchanged out of source_masking, which re-exports every name and calls these from mask_source. The lexer is a
driver (_csharp_string_end) over one handler per kind of frame (_CS_FRAMES), which keeps its position in a local while
its frame is the innermost and reads a hole it opens itself. The C# token handlers mask_source reaches through its
table (_csharp_directive, _csharp_string with _csharp_raw_string and _csharp_verbatim_string) sit here too. It imports
only masking_lexicon from Headrace.
"""

import re
from typing import Dict, List, Optional, Tuple

from .masking_lexicon import (LINE_ENDS, _Masking, _Step, _block_comment_end, _close_string, _crossed_line,
                              _cut_in_hole, _quoted_end, _string, _unclosed)


# Where a C# string may change state (see _csharp_string_end): in a regular interpolated string the closing quote, an
# escape, a brace and the end of the line; in a verbatim one the closing quote (doubled for an escape) and a brace; in
# a plain nested string the closing quote, an escape and the end of the line (no brace: it has no holes); in a raw
# string a run of quotes or of braces; in a hole the braces, parentheses and brackets, the start of a string,
# character literal or comment, a : (a format clause) and the end of the line; in a format clause the closing brace
# (and the end of the line, which ends a regular string)
_CS_REGULAR_STOP = re.compile(r'["\\{}\n]')
_CS_VERBATIM_STOP = re.compile(r'["{}]')
_CS_PLAIN_STOP = re.compile(r'["\\\n]')
_CS_VERBATIM_PLAIN_STOP = re.compile(r'"')
_CS_RAW_STOP = re.compile(r'"+|\{+')
_CS_RAW_PLAIN_STOP = re.compile(r'"+')
_CS_HOLE_STOP = re.compile(r'[{}()\[\]"\'/:$@\n]')
_CS_FORMAT_STOP = re.compile(r'[}\n]')
_CS_CLOSING_BRACES = re.compile(r"}+")
# A preprocessor directive's name: the # and the word after it (#region, # region)
_CS_DIRECTIVE_NAME = re.compile(r"#[ \t]*[A-Za-z]*")
# What ends a // comment in the code of a hole: what ends one in code, C#'s row of the lexicons' line ends (every
# new-line character of C#: repair line R-F, 17-3)
_CS_LINE_END = LINE_ENDS["csharp"]


def _csharp_string_end(code: str, start: int, dollars: int, kind: str, quotes: int = 3,
                       state: Optional[Dict[str, bool]] = None,
                       spans: Optional[List[Tuple[int, int]]] = None) -> Tuple[int, int]:
    """A C# string literal whose body starts at start (just after the opening quotes): (end of the body, where the
    literal ends). kind is regular ($"..."), verbatim ($@"..." or @$"...") or raw (three or more quotes with one or
    more $ signs before them), dollars the number of $ signs, quotes the number of quotes a raw string opened with.
    The interpolation holes are followed: a hole opens with as many { as the string has $ signs (in a regular or
    verbatim string {{ and }} are escaped braces, and in a raw string a run of fewer braces than $ signs is text)
    and closes with as many }, with the strings (of every kind, raw strings and their holes included), character
    literals, comments, braces, parentheses and brackets inside it read, and a format clause after a : at the
    hole's own level (not a ::) read as text up to the closing brace. When a list is given as spans, the spans to
    blank are appended to it (masking_lexicon, answer 5 of 2026-12-12): the text of each string outside its holes,
    with the braces of a raw string's run beyond the innermost one, a hole's format clause, and the comments,
    character literals and strings inside a hole; the code of a hole stays, its alignment after a comma included
    (an expression: the lead's ruling Q5), with one { and one } around it.
    A raw string closes with the first run of at least quotes quotes (the quotes before the last quotes of the run
    are text); a verbatim string with the first single quote; a regular string with its closing quote, or at the
    end of its line when unclosed. A hole of a regular string may span lines (C# 11): it runs to its closing brace,
    and when the string never closes, it ends at the first line break inside the hole after all (the hole then
    masked with its string), and state["multiline"] (one state per masking of a file) turns the spanning off for
    the rest of the file, so a file of unclosed holes is read at most twice. An unclosed verbatim or raw string runs
    to the end of the text. One pass with an explicit stack of the open strings, holes and format clauses, each
    character looked at a bounded number of times: linear."""
    # Frames: ["str", dollars, verbatim, start of the text run] (a regular or verbatim string; dollars 0 for one
    # without holes), ["raw", dollars, quotes, start of the text run], ["hole", brace depth, bracket depth, dollars,
    # the kind of its string, the number of spans when it opened] and ["fmt", dollars, the kind of its string, the
    # offset of its :]; each is read by its handler in _CS_FRAMES
    stack = [["raw", dollars, quotes, start] if kind == "raw" else ["str", dollars, kind == "verbatim", start]]
    state = {"multiline": True} if state is None else state
    spans = [] if spans is None else spans
    crossed: list = []  # the first line break a hole of a regular string crossed (see _crossed_line)
    j = start
    while stack:  # a handler returns the offset to read on from; the one that empties the stack, the result
        j = _CS_FRAMES[stack[-1][0]](code, j, stack, state, crossed, spans)
    return j


def _cs_in_string(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                  spans: List[Tuple[int, int]]) -> _Step:
    """In a regular or verbatim string, frame ["str", dollars, verbatim, start of the text run]: read on to its
    closing quote (for a regular string the end of its line too) or to the { that opens a hole"""
    frame = stack[-1]
    dollars, verbatim = frame[1], frame[2]
    if verbatim:
        stop = _CS_VERBATIM_STOP if dollars else _CS_VERBATIM_PLAIN_STOP
    else:
        stop = _CS_REGULAR_STOP if dollars else _CS_PLAIN_STOP
    while True:
        found = stop.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        ch = code[j]
        if ch == "\\":
            j += 2
        elif ch == '"':
            if verbatim and code.startswith('""', j):
                j += 2  # An escaped quote
                continue
            return _close_string(stack, spans, j, j + 1)
        elif ch == "{":
            if code.startswith("{{", j):
                j += 2  # An escaped brace
                continue
            stack.append(["hole", 0, 0, 1, "verbatim" if verbatim else "regular", len(spans)])
            spans.append((frame[-1], j))  # the text before the hole; its { stays
            j = _cs_in_hole(code, j + 1, stack, state, crossed, spans)
            if not stack or stack[-1] is not frame:
                return j  # The literal is over, or another frame is the innermost: the driver goes on
        elif ch == "}":
            j += 2 if code.startswith("}}", j) else 1
        else:  # The end of the line ends an unclosed regular string (and stays for the hole it is in)
            return _close_string(stack, spans, j, j)


def _cs_in_raw(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
               spans: List[Tuple[int, int]]) -> _Step:
    """In a raw string, frame ["raw", dollars, quotes, start of the text run]: read on to the run of quotes that
    closes it or to the run of braces that opens a hole"""
    frame = stack[-1]
    dollars, opened = frame[1], frame[2]
    stop = _CS_RAW_STOP if dollars else _CS_RAW_PLAIN_STOP
    while True:
        found = stop.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.end()
        run = j - found.start()
        if code[found.start()] == '"':
            if run >= opened:  # The quotes before the last opened quotes of the run are text
                return _close_string(stack, spans, j - opened, j)
        elif run >= dollars:
            stack.append(["hole", 0, 0, dollars, "raw", len(spans)])
            spans.append((frame[-1], j - 1))  # the text and the braces of the run but the last, which stays
            j = _cs_in_hole(code, j, stack, state, crossed, spans)
            if not stack or stack[-1] is not frame:
                return j


def _cs_close_hole(stack: List[list], j: int, dollars: int) -> int:
    """The hole closes with the run of dollars braces at j: the first stays, the others are text of its string,
    whose text resumes after the first; the offset to read on from"""
    stack.pop()
    stack[-1][-1] = j + 1
    return j + dollars


def _cs_in_hole(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                spans: List[Tuple[int, int]]) -> _Step:
    """In a hole, frame ["hole", brace depth, bracket depth, dollars, the kind of its string, the number of spans
    when it opened]: code, read through its braces, parentheses and brackets to the braces that close it or to the
    : that opens a format clause; anything else a hole holds is read by _cs_hole_item, one item at a time"""
    frame = stack[-1]
    while True:
        found = _CS_HOLE_STOP.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        ch = code[j]
        if ch == "{":
            frame[1] += 1
            j += 1
        elif ch == "}":
            if frame[1]:
                frame[1] -= 1
                j += 1
                continue
            run = _CS_CLOSING_BRACES.match(code, j).end() - j
            if run >= frame[3]:
                return _cs_close_hole(stack, j, frame[3])
            j += run
        elif ch in "([":
            frame[2] += 1
            j += 1
        elif ch in ")]":
            frame[2] = max(0, frame[2] - 1)
            j += 1
        elif ch == ":":
            if frame[1] == 0 and frame[2] == 0 and not code.startswith(":", j + 1) and code[j - 1] != ":":
                stack.append(["fmt", frame[3], frame[4], j])
                return j + 1
            j += 1
        else:
            return _cs_hole_item(code, j, stack, state, crossed, spans, ch)


def _cs_hole_item(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                  spans: List[Tuple[int, int]], ch: str) -> _Step:
    """What a hole holds besides brackets, starting with ch at j: a character literal, a comment (a // comment ends
    at any new-line character of C#, as one in code does), a line break (which ends a regular string, with its hole,
    unless its holes may span lines) or a quote, $ or @, with which a string literal opens, or which is the text of
    an identifier such as @class"""
    n = len(code)
    if ch == "'":
        end = _quoted_end(code, j + 1, "'", False)
        spans.append((j + 1, end))
        return end + 1 if end < n and code[end] == "'" else end
    if ch == "/":
        if code.startswith("//", j):
            found = _CS_LINE_END.search(code, j)
            end = n if found is None else found.start()
        elif code.startswith("/*", j):
            end = _block_comment_end(code, j, False)
        else:
            return j + 1
        spans.append((j, end))
        return end
    if ch == "\n":
        if stack[-1][4] != "regular":
            return j + 1
        if state["multiline"]:
            # The hole of a regular string may span lines: the first line break it crosses is remembered in case
            # the string never closes
            _crossed_line(stack, j, crossed, spans)
            return j + 1
        return _cut_in_hole(stack, spans, j)  # A regular string cannot span lines: it ends here, with its hole
    opening = _cs_string_opening(code, j)
    if opening is None:
        return _past_dollars(code, j)
    count, length, verbatim, end = opening
    if length >= 3:
        stack.append(["raw", count, length, end])
    elif length == 1:
        stack.append(["str", count, verbatim, end])
    return end  # Two quotes: an empty string literal


def _cs_string_opening(code: str, j: int) -> Optional[Tuple[int, int, bool, int]]:
    """The string literal that opens inside a hole at j: the $ signs and the @ in either order, then the quotes (one
    for a regular or verbatim string, two for an empty one, three or more for a raw string): (its $ count, its quote count,
    whether an @ makes it verbatim, where its quotes end); None when no quote follows. One pass over the run, where
    the regex (\\$*)(@?)(\\$*)("+) split a run of $ between its two \\$* in every way before failing"""
    n, k = len(code), j
    while k < n and code[k] == "$":
        k += 1
    count, verbatim = k - j, False
    if k < n and code[k] == "@":
        verbatim, k = True, k + 1
        start = k
        while k < n and code[k] == "$":
            k += 1
        count += k - start
    quotes = k
    while k < n and code[k] == '"':
        k += 1
    return (count, k - quotes, verbatim, k) if k > quotes else None


def _past_dollars(code: str, j: int) -> int:
    """Where to go on after a $ or @ at j that opens no string: past the run of $ that starts at j (no $ of the run opens
    one either, since what follows the run is the same), or after an @ the next character (finding N-7: each $ of a
    long run tried the opening over the rest of the run, cubic)"""
    k = j + 1
    while code[j] == "$" and k < len(code) and code[k] == "$":
        k += 1
    return k


def _cs_in_format(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                  spans: List[Tuple[int, int]]) -> _Step:
    """In a format clause, frame ["fmt", dollars, the kind of its string, the offset of its :]: text up to the
    closing brace of its hole, or in a regular string to the line break that cuts it, blanked from its :"""
    frame = stack[-1]
    stop = _CS_FORMAT_STOP if frame[2] == "regular" else _CS_CLOSING_BRACES
    while True:
        found = stop.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        if code[j] == "\n":
            # The end of the line cuts the clause, which is text up to there; the hole frame decides what the line
            # break means (an unclosed regular string, or a hole that spans lines)
            spans.append((frame[3], j))
            stack.pop()
            return j
        if frame[2] == "raw":
            run = _CS_CLOSING_BRACES.match(code, j).end() - j
            if run < frame[1]:
                j += run
                continue
        spans.append((frame[3], j))
        stack.pop()
        return _cs_close_hole(stack, j, frame[1])


# The handler of each frame of a C# string literal (see _csharp_string_end)
_CS_FRAMES = {"str": _cs_in_string, "raw": _cs_in_raw, "hole": _cs_in_hole, "fmt": _cs_in_format}


def _csharp_directive(masking: _Masking, k: int, token: str) -> int:
    """A # in C#: a preprocessor directive when only whitespace stands before it on its line, blanked after its name
    to the end of the line (a line ends at any C# new-line character) (its offsets appended to the directives list); elsewhere on a line it is text"""
    code = masking.code
    j = k
    while j > 0 and code[j - 1] in " \t":
        j -= 1
    if j > 0 and not masking.line_end.match(code, j - 1):
        return k + 1
    found = masking.line_end.search(code, k)  # any C# new-line ends it (see masking_lexicon.line_end_pattern)
    j = len(code) if found is None else found.start()
    masking.blank(_CS_DIRECTIVE_NAME.match(code, k).end(), j)
    if masking.directives is not None:
        masking.directives.append((k, j))
    return j


def _csharp_string(masking: _Masking, k: int, token: str) -> int:
    """A C# string literal: raw (three or more quotes), verbatim (an @ before the quote), interpolated (a $ before
    it, its holes followed, see _csharp_string_end) or ordinary"""
    if token.endswith('"""'):
        return _csharp_raw_string(masking, k, token)
    if "@" in token:
        return _csharp_verbatim_string(masking, k, token)
    if not token.startswith("$"):
        return _string(masking, k, token)
    return _csharp_interpolated(masking, k + len(token), 1, "regular")


def _csharp_interpolated(masking: _Masking, body: int, dollars: int, kind: str, quotes: int = 3) -> int:
    """An interpolated string whose body starts at body: its text blanked, the code of its holes kept (see
    _csharp_string_end); the offset after it"""
    spans: List[Tuple[int, int]] = []
    _, end = _csharp_string_end(masking.code, body, dollars, kind, quotes, masking.state, spans)
    masking.blank_spans(spans)
    return end


def _csharp_raw_string(masking: _Masking, k: int, token: str) -> int:
    """A raw string: it closes with as many quotes as it opened with; with $ signs before them its holes are
    followed"""
    code = masking.code
    dollars = token.count("$")
    closing = re.match(r'"{3,}', code[k + dollars:k + dollars + 64]).group()
    body = k + dollars + len(closing)
    if dollars:
        return _csharp_interpolated(masking, body, dollars, "raw", len(closing))
    j = code.find(closing, body)
    j = len(code) if j == -1 else j
    masking.blank(body, j)
    return min(j + len(closing), len(code))


def _csharp_verbatim_string(masking: _Masking, k: int, token: str) -> int:
    """A verbatim string: a doubled quote is an escaped quote; with a $ its holes are followed"""
    code = masking.code
    body = k + len(token)
    if "$" in token:
        return _csharp_interpolated(masking, body, token.count("$"), "verbatim")
    j = body
    while True:
        j = code.find('"', j)
        if j == -1 or not code.startswith('""', j):
            break
        j += 2
    j = len(code) if j == -1 else j
    masking.blank(body, j)
    return min(j + 1, len(code))
