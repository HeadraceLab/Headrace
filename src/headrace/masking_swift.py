"""
Masking of Swift literals - where a Swift string, raw string or regex literal ends, with the holes \\(...) of a string
followed, and whether a / opens a bare regex literal or is division

Moved unchanged out of source_masking, which re-exports every name and calls these from mask_source. The literal lexer
is a driver (_swift_literal) over one handler per kind of frame (_SW_FRAMES), which keeps its position in a local while
its frame is the innermost and reads a hole it opens itself; _swift_open reads the opening of a literal and _sw_at_end
the end of the text. The Swift token handlers mask_source reaches through its table (_swift_slash, _swift_string) sit
here too. It imports only masking_lexicon from Headrace.
"""

import re
from typing import Dict, List, Optional, Tuple

from .masking_lexicon import _Masking, _block_comment_end, _line_comment


# Where a Swift string may change state (see _swift_literal): in its text a backslash (an escape or a hole), a quote and,
# for a single-line string, the end of the line; in a hole the parentheses, the start of a string, a raw string or a
# regex literal (a run of #), a comment and the end of the line
_SW_SINGLE_STOP = re.compile(r'[\\"\n]')
_SW_TRIPLE_STOP = re.compile(r'[\\"]')
_SW_HOLE_STOP = re.compile(r'[()"#/\n]')
_SW_HASHES = re.compile(r"#+")
# Where the text of a bare regex literal may change state: an escape, a slash, the end of the line
_SW_BARE_REGEX_STOP = re.compile(r"[\\/\n]")
# The characters after which a / is division (an operand ends there): identifier characters and digits (\w), ), ], }
_SW_OPERAND_END = re.compile(r"[\w)\]}]")
_SW_KEYWORD_BEFORE = re.compile(r"(?<![\w$])(?:return|case|try|await|in)$")


def _swift_bare_regex_end(code: str, k: int, memo: List[int]) -> int:
    """The offset of the / that closes a bare regex literal opening with the / at k, or -1 when the / is division:
    the SE-0354 heuristic (follow-up item 13). The / opens a literal in prefix position, when the nearest character
    before it that is no space or tab is the start of the text or of a line, or is none of an identifier character,
    a digit, ), ] and } (an operand ends there), or ends the keyword return, case, try, await or in (follow-up
    item 9); and when it is followed by no space, tab, line break, / or *. The literal closes at the next / on its line that no backslash escapes and no
    space or tab precedes; without one on the line, the / is division. memo ([start, stop, close], one per masking of a file)
    keeps the last scan, so a line of many slashes that never close is scanned once: linear."""
    n = len(code)
    after = k + 1
    if after >= n or code[after] in " \t\n/*":
        return -1
    j = k
    while j > 0 and code[j - 1] in " \t":
        j -= 1
    if j > 0 and code[j - 1] != "\n" and _SW_OPERAND_END.match(code, j - 1) and \
            not _SW_KEYWORD_BEFORE.search(code, max(0, j - 7), j):
        return -1
    if memo[0] < k < memo[1]:
        return memo[2] if memo[2] > k else -1
    j = after
    close = -1
    while True:
        found = _SW_BARE_REGEX_STOP.search(code, j)
        if found is None or code[found.start()] == "\n":
            j = n if found is None else found.start()
            break
        j = found.start()
        if code[j] == "\\":
            j += 2
            continue
        if code[j - 1] not in " \t":
            close = j
            break
        j += 1
    memo[0], memo[1], memo[2] = k, j, close
    return close


def _sw_at_end(code: str, stack: List[list], spans: List[Tuple[int, int]], state: Dict[str, bool],
               crossed: list) -> int:
    """At the end of the text: go back to the first line break a hole crossed, if any (holes then stop crossing
    lines for the rest of the file); otherwise the text being read runs to the end (an open hole is code) and the
    reading is over"""
    n = len(code)
    if crossed:
        j, stack[:], kept = crossed
        del spans[kept:]
        del crossed[:]
        state["multiline"] = False
        return j
    top = stack[-1]
    if top[0] != "hole":
        spans.append((top[3] if top[0] == "str" else top[2], n))
    del stack[:]
    return n


def _swift_open(code: str, j: int, stack: List[list]) -> int:
    """Push the literal whose token starts at j (a run of # or a quote); the offset after its opening, or -1 when
    the # run opens nothing"""
    n = len(code)
    hashes = 0
    if code[j] == "#":
        hashes = _SW_HASHES.match(code, j).end() - j
        j += hashes
        if j < n and code[j] == "/":
            stack.append(["regex", hashes, j + 1])
            return j + 1
        if j >= n or code[j] != '"':
            return -1
    run = "#" * hashes
    if code.startswith('"""', j):
        stack.append(["str", hashes, True, j + 3, run, '"""' + run])
        return j + 3
    stack.append(["str", hashes, False, j + 1, run, '"' + run])
    return j + 1


def _swift_literal(code: str, k: int, state: Optional[Dict[str, bool]] = None) -> Tuple[int, List[Tuple[int, int]]]:
    """A Swift string or extended regex literal whose opening token starts at k: (where the literal ends, the spans to
    blank). The token is a run of # (the raw delimiter) followed by " or \"\"\" (a string) or by / (a regex literal),
    or " or \"\"\" without #.

    A string's interpolation holes are followed: a hole opens at a backslash followed by exactly as many # as the
    string's delimiter and (, and closes at the ) that balances that (; inside a hole the reading is in code mode,
    with the strings (each form, raw or not, their holes pushed on the same stack), the regex literals and the
    comments (block comments nested) inside it read, so a quote or parenthesis in them neither closes the hole nor the
    string. The spans to blank are the string text around the holes (with the backslash and # that open a hole), the
    text of the strings and regex literals nested in holes, and the comments in holes; a hole itself, with its
    parentheses, stays code. Any other backslash followed by the delimiter's # is an escape (the next character is
    text, so \\" closes nothing and \\\"\"\" is text in a multi-line string); a \\( with the wrong number of # is
    text. A string closes with its quote (or three quotes) followed by its # run; a single-line string left open
    ends at its line break. A hole of a single-line string may cross a line break (which the language forbids): when
    the string closes later it is read so, and when it never closes, the reading goes back to the first line break a
    hole crossed and the string ends there, and state["multiline"] (one state per masking of a file) stops holes from
    crossing line breaks for the rest of the file, so the file is read at most twice. A regex literal closes with /
    followed by its # run (the same count), its content holding quotes and line breaks; an unclosed one runs to the
    end of the text. One pass with an explicit stack of the open strings, holes and regex literals: linear."""
    # Frames: ["str", hashes, triple, start of the current text run, the # run, the closing token], ["hole",
    # parenthesis depth, single-line string, the number of spans when it opened], ["regex", hashes, start of its
    # text]; the # run and the closing token are built once per literal, so a long delimiter costs nothing per
    # escape; each frame is read by its handler in _SW_FRAMES
    n = len(code)
    state = {"multiline": True} if state is None else state
    spans: List[Tuple[int, int]] = []
    stack: List[list] = []
    crossed: list = []  # the first line break a hole of a single-line string crossed: offset, stack, number of spans
    j = _swift_open(code, k, stack)
    if j == -1:  # the # run opens nothing (mask_source never asks for that): the IndexError of an empty stack
        raise IndexError("list index out of range")
    while stack:
        if j >= n:
            j = _sw_at_end(code, stack, spans, state, crossed)
        else:
            j = _SW_FRAMES[stack[-1][0]](code, j, stack, spans, state, crossed)
    return j, _merge_spans(spans)


def _sw_in_string(code: str, j: int, stack: List[list], spans: List[Tuple[int, int]], state: Dict[str, bool],
                  crossed: list) -> int:
    """In the text of a string, frame ["str", hashes, triple, start of the current text run, the # run, the closing
    token]: read on to its closing quote (for a single-line string the end of its line too) or to the backslash, #
    run and ( that open a hole"""
    frame, n = stack[-1], len(code)
    hashes, triple = frame[1], frame[2]
    stop = _SW_TRIPLE_STOP if triple else _SW_SINGLE_STOP
    while True:
        found = stop.search(code, j)
        if found is None:
            return n
        j = found.start()
        ch = code[j]
        if ch == "\\":
            if not code.startswith(frame[4], j + 1):
                j += 1
                continue
            after = j + 1 + hashes
            j = after + 1  # After an escape the next character is text
            if after < n and code[after] == "(":
                stack.append(["hole", 1, not triple, len(spans)])
                spans.append((frame[3], after))
                j = _sw_in_hole(code, j, stack, spans, state, crossed)
                if j >= n or not stack or stack[-1] is not frame:
                    return j  # The end of the text, or another frame is the innermost: the driver goes on
        elif ch == '"':
            closing = frame[5]
            if not code.startswith(closing, j):
                j += 1
                continue
            if triple and not hashes:
                while code.startswith('""""', j):
                    j += 1  # Quotes before the closing three belong to the text
            spans.append((frame[3], j))
            stack.pop()
            return j + len(closing)
        else:  # The end of the line ends an open single-line string
            spans.append((frame[3], j))
            stack.pop()
            return j


def _sw_in_regex(code: str, j: int, stack: List[list], spans: List[Tuple[int, int]], state: Dict[str, bool],
                 crossed: list) -> int:
    """In an extended regex literal, frame ["regex", hashes, start of its text]: it closes with / and its # run"""
    frame = stack[-1]
    closing = "/" + "#" * frame[1]
    end = code.find(closing, j)
    if end == -1:
        return len(code)
    spans.append((frame[2], end))
    stack.pop()
    return end + len(closing)


def _sw_in_hole(code: str, j: int, stack: List[list], spans: List[Tuple[int, int]], state: Dict[str, bool],
                crossed: list) -> int:
    """In a hole, frame ["hole", parenthesis depth, single-line string, the number of spans when it opened]: code,
    read through its parentheses to the ) that closes it, where the text of its string resumes; a comment, a regex
    literal, a line break or the start of a nested literal is read by _sw_hole_item, one item at a time"""
    frame = stack[-1]
    while True:
        found = _SW_HOLE_STOP.search(code, j)
        if found is None:
            return len(code)
        j = found.start()
        ch = code[j]
        if ch == "(":
            frame[1] += 1
            j += 1
        elif ch == ")":
            frame[1] -= 1
            j += 1
            if frame[1] == 0:
                stack.pop()
                stack[-1][3] = j  # The string text resumes after the closing parenthesis, which stays
                return j
        else:
            return _sw_hole_item(code, j, stack, spans, state, crossed, ch)


def _sw_hole_item(code: str, j: int, stack: List[list], spans: List[Tuple[int, int]], state: Dict[str, bool],
                  crossed: list, ch: str) -> int:
    """What a hole holds besides parentheses, starting with ch at j: a comment, a bare regex literal or a division
    sign, a line break (which ends a single-line string, with its hole, unless holes may cross lines), or a quote or
    a run of #, with which a nested literal opens or which is code"""
    n = len(code)
    if ch == "/":
        if code.startswith("//", j):
            newline = code.find("\n", j)
            end = n if newline == -1 else newline
        elif code.startswith("/*", j):
            end = _block_comment_end(code, j, True)
        else:
            close = _swift_bare_regex_end(code, j, state.setdefault("regex_memo", [-1, -1, -1]))
            if close == -1:
                return j + 1
            spans.append((j + 1, close))
            return close + 1
        spans.append((j, end))
        return end
    if ch == "\n":
        if not stack[-1][2]:
            return j + 1
        if state["multiline"]:
            if not crossed:
                crossed.extend((j, [list(item) for item in stack], len(spans)))
            return j + 1
        hole = stack.pop()  # A single-line string's hole cannot cross the line: the string ends here, with its hole
        owner = stack.pop()
        del spans[hole[3]:]  # The string's span covers its text before the hole and everything inside it
        spans.append((owner[3], j))
        return j
    after = _swift_open(code, j, stack)  # A quote or a run of #: a nested literal, or code
    return after if after != -1 else _SW_HASHES.match(code, j).end()


# The handler of each frame of a Swift literal (see _swift_literal)
_SW_FRAMES = {"str": _sw_in_string, "regex": _sw_in_regex, "hole": _sw_in_hole}


def _merge_spans(spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """The spans in source order without empty ones"""
    return [(a, b) for a, b in sorted(spans) if b > a]


def _swift_slash(masking: _Masking, k: int, token: str) -> int:
    """A Swift token that ends in /: a // comment, an extended regex literal #/.../#, or a lone /, which opens a bare
    regex literal by the SE-0354 heuristic (masked like #/.../# with no #) or is division"""
    if token == "//":
        return _line_comment(masking, k, token)
    if token != "/":
        return _swift_string(masking, k, token)
    close = _swift_bare_regex_end(masking.code, k, masking.state.setdefault("regex_memo", [-1, -1, -1]))
    if close == -1:
        return k + 1
    masking.blank(k + 1, close)
    return close + 1


def _swift_string(masking: _Masking, k: int, token: str) -> int:
    """A Swift string or regex literal: its holes stay code, the text around them is blanked (see _swift_literal)"""
    end, spans = _swift_literal(masking.code, k + token.count("$"), masking.state)
    masking.blank_spans(spans)  # the one way every interpolating language masks a literal (masking_lexicon)
    return end
