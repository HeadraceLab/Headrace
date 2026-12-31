"""
JS/TS lexical masking: blanks out comments and finds string, template and regex literal spans.

It depends on nothing else in Headrace, so both the scanner (import and symbol extraction) and the checkers (naming and
duplicate checks) can use it without depending on each other.
"""

import re
from typing import Dict, Iterator, List, Optional, Tuple


# Regex literals: when the character before / (skipping whitespace and comments) is one of these characters or one of these keywords, or there is no code before it, / starts a regex literal; otherwise it is division
# (except a / after a postfix ++ or --, which is division; see _js_regex_end)
_JS_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};+-*%<>~^")
_JS_REGEX_KEYWORDS = frozenset("return typeof instanceof in of new delete void throw case do else yield await".split())
# Regex body (from just after the opening / up to the closing /): \ escapes the next character, a / inside [...] does not end the regex, it cannot span lines, and it is at most _JS_REGEX_MAX
# characters long. Matched in segments of "consecutive ordinary characters and escapes" (no segment backtracks); see _js_regex_body_end
_JS_REGEX_MAX = 1000
_JS_REGEX_RUN = re.compile(r"(?:[^\\/\[\n\r\u2028\u2029]|\\[^\n\r\u2028\u2029])*")
_JS_REGEX_CLASS_RUN = re.compile(r"(?:[^\\\]\n\r\u2028\u2029]|\\[^\n\r\u2028\u2029])*")


def _js_regex_run(code: str, j: int, limit: int, pattern: "re.Pattern", memo: Dict[int, tuple]) -> int:
    """End position of the match of pattern (_JS_REGEX_RUN or _JS_REGEX_CLASS_RUN) starting at j and not beyond limit.

    When the previous match on the same pattern ran from q to e, a match starting within [q, e] (start positions are always on character or escape-pair boundaries: a regex body starts after /,
    a character class after [, and what follows a character class after ]; none of these characters can be the first of an escape pair) agrees with the previous one character for character before e,
    so matching resumes directly from e (a later attempt's limit can only be larger). Each character is scanned at most once per pattern: even a line with repeated
    "regexes" that open but never close (for example x=/[ in minified code) stays linear overall."""
    key = id(pattern)
    last = memo.get(key)
    begin = j
    if last is not None and last[0] <= j <= last[1]:
        begin, j = last
    end = pattern.match(code, j, limit).end()
    memo[key] = (begin, end)
    return end


def _js_regex_body_end(code: str, start: int, memo: Dict[int, tuple]) -> Optional[int]:
    """Regex body starting at start (just after the opening /): returns the index of the closing /; returns None on a newline, an escape at the end of a line,
    or when no closing / is found within _JS_REGEX_MAX characters. memo is shared between the attempts within one masking pass (see _js_regex_run)"""
    limit = min(len(code), start + _JS_REGEX_MAX)
    j = start
    while True:
        j = _js_regex_run(code, j, limit, _JS_REGEX_RUN, memo)
        if j >= limit:
            return None
        if code[j] == "/":
            return j
        if code[j] != "[":
            return None  # Newline, or an escape followed by a newline
        j = _js_regex_run(code, j + 1, limit, _JS_REGEX_CLASS_RUN, memo)
        if j >= limit or code[j] != "]":
            return None
        j += 1


def _is_js_word_char(ch: str) -> bool:
    return ch.isalnum() or ch in "_$"


def _js_code_before(code: str, p: int, comments: List[tuple], index: int) -> tuple:
    """The last index at or before p that is neither whitespace nor inside one of comments ((start, end) pairs in ascending order of start),
    with the comment index to resume from (-1 for p when there is none). Called with falling p, so index only moves down."""
    while p >= 0:
        if code[p].isspace():
            p -= 1
            continue
        while index >= 0 and comments[index][0] > p:
            index -= 1
        if index >= 0 and comments[index][1] > p:
            p = comments[index][0] - 1  # Skip the comment
            continue
        break
    return p, index


_JS_LINE_BREAK = re.compile("[\n\r\u2028\u2029]")
# Where a // comment ends: a LineTerminator (ECMAScript, "Line Terminators": LF, CR, U+2028, U+2029), the text's lone
# CRs having become LFs first (normalize_lone_cr), so the CR of a CR LF stays inside the comment, as before
_JS_COMMENT_END = re.compile("[\n\u2028\u2029]")


def _js_postfix_operand(code: str, q: int) -> bool:
    """code[q] ends an operand a postfix ++ or -- can follow: ) ] or a name that is not a keyword of _JS_REGEX_KEYWORDS (unless preceded by .)"""
    if code[q] in ")]":
        return True
    if not _is_js_word_char(code[q]):
        return False
    start = q
    while start > 0 and _is_js_word_char(code[start - 1]):
        start -= 1
    return code[start:q + 1] not in _JS_REGEX_KEYWORDS or (start > 0 and code[start - 1] == ".")


def _js_regex_end(code: str, k: int, comments: List[tuple], memo: Dict[int, tuple]) -> Optional[int]:
    """code[k] is a / that does not start a comment: returns the index of the closing / when it starts a regex literal, None when it is division (or no end is found on the same line).

    Looks at the first meaningful character before / (skipping whitespace and the already recognized comments, given as (start, end) pairs in ascending order of start):
    when there is none, when it is one of _JS_REGEX_PRECEDERS, or when it ends a keyword in _JS_REGEX_KEYWORDS (not preceded by .), it is treated as a regex literal;
    after ) ] quotes, identifiers, numbers and the like it is division, and so is a / after a postfix ++ or -- (as in i++ / 2): one that follows ), ] or a name
    that is not such a keyword, with no line break between them (after a keyword or a line break the ++ is prefix).
    A division taken for a regex literal affects at most one line: a regex literal cannot span lines and is at most _JS_REGEX_MAX characters long (see _js_regex_body_end).
    A regex literal taken for division (as after if (...)) is read on as code, so a quote, a backtick or a /* in it opens a literal or comment, and one opened by a backtick
    or a /* can run to the end of the file. For memo, see _js_regex_run."""
    p, index = _js_code_before(code, k - 1, comments, len(comments) - 1)
    if p >= 1 and code[p] in "+-" and code[p - 1] == code[p]:
        q = _js_code_before(code, p - 2, comments, index)[0]
        if q >= 0 and _js_postfix_operand(code, q) and not _JS_LINE_BREAK.search(code, q + 1, p - 1):
            return None  # Postfix ++ or --: the / is division
    if p >= 0 and code[p] not in _JS_REGEX_PRECEDERS:
        if not _is_js_word_char(code[p]):
            return None
        start = p
        while start > 0 and _is_js_word_char(code[start - 1]):
            start -= 1
        if code[start:p + 1] not in _JS_REGEX_KEYWORDS or (start > 0 and code[start - 1] == "."):
            return None
    return _js_regex_body_end(code, k + 1, memo)


_LONE_CR = re.compile(r"\r(?!\n)")


def normalize_lone_cr(text: str) -> str:
    """text with every \r that is not followed by \n replaced by \n: one character for one, so offsets, the length and
    the UTF-8 size stay the same, and lines are numbered as count_lines counts them (\n, \r\n and \r)"""
    return _LONE_CR.sub("\n", text) if "\r" in text else text


# The scan's stops: a quote or a slash, and per quote the end of the quoted run (its quote, an escape, or a line
# break; a template's end is found by _js_template_end)
_JS_SPECIAL = re.compile(r"['\"`/]")
_JS_STOPS = {"'": re.compile(r"['\\\n]"), '"': re.compile(r'["\\\n]')}
# In the text of a template: its closing backtick, an escape, or the ${ that opens a hole; in the code of a hole: the
# quotes, a slash, and the brackets (the braces decide where the hole ends; the scan of brackets counts every one)
_JS_TEMPLATE_STOP = re.compile(r"`|\\|\$\{")
_JS_HOLE_STOP = re.compile(r"['\"`/(){}\[\]]")


def _js_quoted_end(code: str, k: int) -> int:
    """The end of the '...' or "..." string whose quote is at k: the index of its closing quote, or of the line break
    or the end of the text that cuts it"""
    stop, j, n = _JS_STOPS[code[k]], k + 1, len(code)
    while j < n:
        found = stop.search(code, j)
        if found is None:
            return n
        j = found.start()
        if code[j] != "\\":
            return j
        j += 2  # Skip the escape and the escaped character (which may be a quote or a newline)
    return j


def _js_template_walk(code: str, k: int, comments: List[tuple], memo: Dict[int, tuple]) -> Iterator[tuple]:
    """Where the template literal whose backtick is at k ends, and what it holds, as events in source order: the one
    answer to "where does this template end" that both JS lexers read (_js_template_end for the masking, the scan of
    quoting and brackets of js_closure; T-M3d of design-repair-rf-20261212.md). The holes ${...} are followed as
    ECMAScript reads them: the code of a hole, with its braces, strings, comments, regex literals and nested
    templates, runs to the } that closes it, so a backtick inside it ends nothing (repair line R-F, 17-2). The events:
      ("text", start, end, template): a piece of a template's text, from its backtick or the } that closed a hole to
        the { of the next hole or its closing backtick; end is len(code) when the text runs to the end of the code,
        len(code) + 1 when an escape stands at the very end; template is the offset of the piece's backtick;
      ("hole", p): the { at p opens a hole;
      ("string", p, end) and ("regex", p, end): a quoted string (end its closing quote, or the line break or the end
        of the code that cuts it) and a regex literal (end its closing /) in the code of a hole;
      ("comment", p, end, closed): a comment in the code of a hole, already appended to comments (closed is False for
        a block comment that runs to the end);
      ("open", p) and ("close", p): a bracket of the code of a hole, ( [ { and ) ] } (a } that closes no hole);
      ("hole end", p): the } at p closes the innermost hole;
      ("end", end): last, the index of the closing backtick, or the end of the code (len + 1 after a final escape).
    frames holds, innermost last, [None, start of the text piece, its template's backtick] for the text of a template
    and [the count of braces open] for the code of a hole; regex literals are told from division as in code (memo as
    for _js_regex_end). A template left open runs to the end, and a hole left open stays code. Linear: each character
    is read once."""
    n = len(code)
    frames: List[list] = [[None, k, k]]
    j = k + 1
    while j < n:
        frame = frames[-1]
        if frame[0] is None:  # the text of a template
            found = _JS_TEMPLATE_STOP.search(code, j)
            if found is None:
                break
            mark, j = found.group(), found.end()
            if mark == "`":
                yield "text", frame[1], found.start(), frame[2]
                frames.pop()
                if not frames:
                    yield "end", found.start()
                    return
            elif mark == "${":
                yield "text", frame[1], j - 1, frame[2]
                yield "hole", j - 1
                frames.append([0])
            else:
                j += 1  # an escape: the next character is text
                if j > n:
                    yield "text", frame[1], j, frame[2]
                    yield "end", j  # an escape at the very end: len + 1, as for a quoted string (_mask_js_comments)
                    return
            continue
        found = _JS_HOLE_STOP.search(code, j)  # the code of a hole
        if found is None:
            yield "end", n
            return
        p, ch = found.start(), found.group()
        if ch in "'\"":
            end = _js_quoted_end(code, p)
            yield "string", p, end
            j = end + 1
        elif ch == "`":
            frames.append([None, p, p])
            j = p + 1
        elif ch == "}" and not frame[0]:
            frames.pop()  # the hole closes: back to the text of its template, from this }
            frames[-1][1] = p
            yield "hole end", p
            j = p + 1
        elif ch in "([{":
            frame[0] += ch == "{"
            yield "open", p
            j = p + 1
        elif ch in ")]}":
            frame[0] -= ch == "}"
            yield "close", p
            j = p + 1
        else:
            j, event = _js_slash_in_hole(code, p, comments, memo)
            if event is not None:
                yield event
    if frames[-1][0] is None:
        yield "text", frames[-1][1], n, frames[-1][2]
    yield "end", n


def _js_template_end(code: str, k: int, strings: List[tuple], comments: List[tuple], memo: Dict[int, tuple],
                     texts: Optional[List[tuple]] = None) -> int:
    """The index of the backtick that closes the template literal whose backtick is at k (the end of the text when
    none does), as _js_template_walk finds it. The code of a hole is code (the designer's answer 5 of 2026-12-12): the
    literal's ranges, appended to strings in source order, are the pieces of its text (so the $ of ${ is masked and the
    braces stay), and the strings, regex literals and the pieces of nested templates inside its holes; the comments of
    its holes are appended to comments. texts, where it is given, receives each piece of text with its template
    (template_texts)"""
    for event in _js_template_walk(code, k, comments, memo):
        kind = event[0]
        if kind == "text" and texts is not None:
            texts.append(event[1:])
        if kind in ("text", "string", "regex"):
            strings.append((event[1], event[2]))
        elif kind == "end":
            return event[1]
    return len(code)  # not reached: the walk ends with its "end"


def _js_slash_in_hole(code: str, p: int, comments: List[tuple], memo: Dict[int, tuple]) -> Tuple[int, Optional[tuple]]:
    """A / in the code of a template hole: (the offset after the comment, which is appended to comments, or after the
    regex literal it opens, or after itself when it is division; the event of _js_template_walk, None for division)"""
    if code.startswith("//", p):
        found = _JS_COMMENT_END.search(code, p)
        end, closed = (len(code), True) if found is None else (found.start(), True)
    elif code.startswith("/*", p):
        end = code.find("*/", p + 2)
        end, closed = (len(code), False) if end == -1 else (end + 2, True)
    else:
        end = _js_regex_end(code, p, comments, memo)
        if end is None:
            return p + 1, None
        return end + 1, ("regex", p, end)
    comments.append((p, end))
    return end, ("comment", p, end, closed)


def template_texts(code: str) -> List[Tuple[int, int, int]]:
    """The pieces of the text of every template literal of code, as (start, end, template), in source order: a piece runs from
    its backtick or the } that closed a hole to the { of the next hole or the closing backtick, and template is the offset
    of the backtick of the literal whose text it is, the nearest one round it (_js_template_walk)"""
    texts: List[Tuple[int, int, int]] = []
    _js_literals(normalize_lone_cr(code), texts)
    return texts


def _js_literals(code: str, texts: Optional[List[tuple]] = None):
    """The string, template and regex literal ranges of code and its comment ranges, both as (start, end) pairs in
    ascending order (see _mask_js_comments for what a string range ends at). It stops only at quotes and / (the regex
    skips every other character), so it is linear overall. texts: as for _js_template_end"""
    special = _JS_SPECIAL
    strings, comments = [], []
    regex_memo: Dict[int, tuple] = {}
    i = 0
    n = len(code)
    while True:
        match = special.search(code, i)
        if match is None:
            break
        k = match.start()
        quote = code[k]
        if quote == "`":
            i = _js_template_end(code, k, strings, comments, regex_memo, texts) + 1
            continue
        if quote != "/":
            j = _js_quoted_end(code, k)
            strings.append((k, j))
            i = j + 1
            continue
        if code.startswith("//", k):  # it ends at any LineTerminator, U+2028 and U+2029 included (ECMAScript)
            found = _JS_COMMENT_END.search(code, k)
            j = n if found is None else found.start()
        elif code.startswith("/*", k):
            j = code.find("*/", k + 2)
            j = n if j == -1 else j + 2
        else:
            end = _js_regex_end(code, k, comments, regex_memo)
            if end is None:
                i = k + 1  # Division
            else:
                strings.append((k, end))
                i = end + 1
            continue
        comments.append((k, j))
        i = j
    return strings, comments


def _mask_js_comments(code: str):
    """Return (code with comments removed, string literal ranges). Comments become spaces with newlines kept, so offsets and line numbers are unchanged.

    A string range is (index of the opening quote, end position): the end position is the index of the closing quote; for single- and double-quoted strings that hit an unescaped newline
    it is the index of the newline; a template literal gives one range for each piece of its text, from its backtick or the } that closes a hole to the { of the next hole or its own closing backtick, the code of its holes left out of them, with the strings, regex literals and templates inside the holes ranged as everywhere else (_js_template_end); a piece left open runs to the end of the text (len + 1 when an escape is at the very end). Regex literals (see _js_regex_end) are recorded as ranges too,
    (index of the opening /, index of the closing /), and the quotes, backticks and // inside them no longer count as the start of a string or comment. Ranges are in ascending order of start and do not overlap.
    A lone \r (a line break in JavaScript, as for count_lines) is read as \n, so the returned code numbers lines as
    count_lines does; this keeps every offset, since one character replaces one.
    """
    code = normalize_lone_cr(code)
    strings, comments = _js_literals(code)
    out, last = [], 0
    for k, j in comments:
        comment = code[k:j]
        out.append(code[last:k])
        out.append(" " * len(comment) if "\n" not in comment else re.sub(r"[^\n]", " ", comment))
        last = j
    out.append(code[last:])
    return "".join(out), strings


# Every character but a line break (blank_text)
_NOT_NEWLINE = re.compile(r"[^\n]")


def blank_text(text: str) -> str:
    """Replace every character in text except newlines with a space (length and newline positions unchanged)"""
    return " " * len(text) if "\n" not in text else _NOT_NEWLINE.sub(" ", text)


def blank_literals(masked: str, strings) -> str:
    """Result of _mask_js_comments (code with comments removed, string spans) -> string contents also replaced with
    spaces (keeping quotes and newlines)"""
    out, last = [], 0
    for start, end in strings:
        # Keep the opening quote; the character at the end position (closing quote or newline) is kept as is
        out.append(masked[last:start + 1])
        out.append(blank_text(masked[start + 1:end]))
        last = min(end, len(masked))
    out.append(masked[last:])
    return "".join(out)


def mask_js_code(code: str) -> str:
    """JS/TS code with its comments and the contents of its string, template and regex literals replaced with spaces
    (keeping quotes and newlines), offsets and line numbers unchanged: the masking every JS/TS reader reads
    (checkers.js_source.mask_js) and source_decoding's code test, in one place"""
    return blank_literals(*_mask_js_comments(code))
