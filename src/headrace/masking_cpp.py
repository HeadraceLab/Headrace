"""
Masking of C++ preprocessor text - where a // comment ends (line continuations included), where a directive ends,
where an #if 0 group ends, and whether a ' is a digit separator inside a pp-number

Moved unchanged out of source_masking, which re-exports every name and calls these from mask_source. It also holds the
C++ token handlers mask_source reaches through its table (_cpp_line_comment, _cpp_block_comment, _cpp_directive,
_cpp_char, _cpp_raw_string) and the patterns they read. It imports only masking_lexicon from Headrace.
"""

import re
from typing import Dict, List, Optional, Tuple

from .masking_lexicon import _Masking, _block_comment, _char, _quoted_end


# The characters a C++ pp-number is made of (signs only after an exponent letter, see _cpp_pp_number_start)
_CPP_PP_CHARS = frozenset("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_.")
# What the reading of a dead #if 0 group stops at (_cpp_if_zero_end): comments, literals (a raw string with its head,
# as the lexicon of mask_source reads it) and a # that may open a directive
_CPP_DEAD_TOKEN = re.compile(r"//|/\*|(?<![\w])(?:u8|[uUL])?R\"[^\s()\\]{0,16}\(|\"|'|#")
# A directive's name in a dead group: the identifier after the #, its blanks and closed block comments
# (_cpp_dead_directive_name, _cpp_after_comments; #endif0 is no #endif)
_CPP_DEAD_DIRECTIVE = re.compile(r"\w*")
# The directives that end an #if 0 group at its own depth (an #endif nested deeper closes a nested conditional)
_CPP_GROUP_ENDS = frozenset(("else", "elif", "elifdef", "elifndef", "endif"))
# The pieces of a directive's text that change how its end is found
_CPP_DIRECTIVE_STOP = re.compile(r"\n|//|/\*|\"|'")
# A live directive's name: the letters after the #, its blanks and closed block comments (_cpp_after_comments:
# #include, # include, # /* c */ include), and the operand of an #include, which keeps its delimiters
_CPP_DIRECTIVE_NAME = re.compile(r"[A-Za-z]*")
_CPP_INCLUDE_OPERAND = re.compile(r"\"[^\"\n]*\"|<[^>\n]*>")
# A line splice: a backslash right before a line break (LF or CR LF), deleted in translation phase 2, before comments
# (phase 3) and directives (phase 4) are read ([lex.phases]; the second look at rf3, H1)
_CPP_SPLICE = re.compile(r"\\\r?\n")
# An integer literal of value zero by the preprocessor's integer-constant grammar: octal 0 and 00, hexadecimal 0x0,
# binary 0b0, digit separators between the digits, and the u, l, ll, z (C++23), and wb (C23) suffixes in either order
_CPP_ZERO_LITERAL = (r"(?:0[xXbB])?0(?:'?0)*"
                     r"(?:[uU](?:ll|LL|[lLzZ]|wb|WB)?|(?:ll|LL|[lLzZ]|wb|WB)[uU]?)?")
# An #if 0 or #if false: the condition token alone in any number of parentheses (balanced, see _cpp_if_zero); only
# comments follow it (_only_comments_after)
_CPP_IF_ZERO = re.compile(r"#[ \t]*if(?=[ \t(])[ \t]*((?:\([ \t]*)*)(?:" + _CPP_ZERO_LITERAL
                          + r"|false)[ \t]*((?:\)[ \t]*)*)")


def _cpp_if_zero(directive: str) -> bool:
    """Whether a directive's text is an #if whose condition is a zero literal or false, its parentheses balanced"""
    match = _CPP_IF_ZERO.match(directive)
    return match is not None and match.group(1).count("(") == match.group(2).count(")") and \
        _only_comments_after(directive, match.end())


def _only_comments_after(text: str, at: int) -> bool:
    """Whether text holds only comments from at to its line end: closed block comments on the line, each with the
    blanks after it, then a line comment or one block comment left open on the line, or nothing; a CR before the line
    end (a directive's text stops at the LF of a CR LF line end, AZL-65). Read once, where the regex's tail
    (?:/\\*...\\*/[ \\t]*)*(?://.*|/\\*(?!.*\\*/).*)?\\r?$ tried an open comment from each closed one before it failed
    (finding 17-15)"""
    n = len(text)
    line_end = text.find("\n", at)
    line_end = n if line_end < 0 else line_end
    while text.startswith("/*", at):
        closer = text.find("*/", at + 2, line_end)
        if closer < 0:
            break
        at = closer + 2
        while at < n and text[at] in " \t":
            at += 1
    if text.startswith("//", at) or text.startswith("/*", at):
        at = line_end
    return text[at:] in ("", "\r", "\n", "\r\n")


def _line_comment_end(code: str, start: int, continuation: bool) -> int:
    """The end of a // comment starting at start: its line break, or with continuation the first line break not
    directly preceded by a backslash (a backslash before a CR LF counts too); the end of the text without one"""
    n = len(code)
    j = start
    while True:
        j = code.find("\n", j)
        if j == -1:
            return n
        if not continuation:
            return j
        back = j - 1 if j > 0 and code[j - 1] == "\r" else j
        if back > start and code[back - 1] == "\\":
            j += 1
            continue
        return j


def _cpp_directive_end(code: str, k: int, comments: Optional[List[Tuple[int, int]]]) -> int:
    """The end of the C++ directive whose # is at k: the first line break not preceded by a backslash, read past
    block comments (a comment inside a directive is part of it), string literals and closed character literals on
    the line; a // comment ends the directive at its own end. The comments met are appended to comments"""
    n = len(code)
    j = k
    while True:
        found = _CPP_DIRECTIVE_STOP.search(code, j)
        if found is None:
            return n
        p, token = found.start(), found.group()
        if token == "\n":
            back = p - 1 if p > 0 and code[p - 1] == "\r" else p
            if back > k and code[back - 1] == "\\":
                j = p + 1
                continue
            return p
        if token == "//":
            end = _line_comment_end(code, p, True)
            if comments is not None:
                comments.append((p, end))
            return end
        if token == "/*":
            end = code.find("*/", p + 2)
            end = n if end == -1 else end + 2
            if comments is not None:
                comments.append((p, end))
            j = end
            continue
        if token == "'":
            close = _quoted_end(code, p + 1, "'", False)
            j = close + 1 if close < n and code[close] == "'" else p + 1
            continue
        close = _quoted_end(code, p + 1, '"', False)
        j = close + 1 if close < n and code[close] == '"' else close


def _cpp_if_zero_end(code: str, start: int) -> int:
    """The offset of the directive that ends the #if 0 group starting at start: the matching #else, #elif,
    #elifdef, #elifndef or #endif (nested conditionals counted); the end of the text when there is none. The group is
    lexed as live code is, since the comments and literals of a skipped group are formed before its directives are
    read (C++ translation phase 3 before phase 4, [lex.phases]; repair line R-F, 17-1): a // comment (continued by a
    backslash) and a block comment, a string or character literal to its closing quote or, left open, to the end of
    its line, a raw string to its own delimiter, a ' inside a pp-number as a digit separator; and a # opens a
    directive only as the first token of its line, after whitespace and closed block comments (_first_on_line), its
    name read past the blanks and closed block comments after the # (_cpp_dead_directive_name). A
    block comment or a raw string that never closes leaves the group open. Linear: one forward scan"""
    depth = 0
    j = start
    n = len(code)
    block_starts: Dict[int, int] = {}
    separator = [-1, 0]
    while True:
        found = _CPP_DEAD_TOKEN.search(code, j)
        if found is None:
            return n
        p, token = found.start(), found.group()
        if token == "#":
            if not _first_on_line(code, p, block_starts):
                j = p + 1
                continue
            name, name_end = _cpp_dead_directive_name(code, p)
            if name in ("if", "ifdef", "ifndef"):
                depth += 1
            elif name in _CPP_GROUP_ENDS and depth == 0:
                return p
            elif name == "endif":
                depth -= 1
            j = name_end
        elif token == "/*":
            end = code.find("*/", p + 2)
            if end == -1:
                return n
            j = end + 2
            block_starts[j] = p
        else:
            j = _cpp_dead_token_end(code, found, separator)
            if j is None:
                return n


def _cpp_after_comments(code: str, j: int) -> int:
    """The offset, from j on, of the first character that is no blank, no line splice and opens no closed block
    comment: where the next token of a directive stands. A splice is deleted in translation phase 2 and a comment is
    one space in phase 3, before phase 4 reads the directive ([lex.phases]): # /* c */ endif is #endif, # /* c */ if 0
    is #if 0, #include /* c */ "a.h" includes a.h (the look at repair/rf2, HIGH-1, for a dead group; ledger N-25 for a
    live directive), and #\\ newline endif is #endif (the second look at rf3, H1). The one reading of it, for the dead
    group's directives and the live ones alike. A block comment left open runs to the end of the text, so nothing
    stands after it: the offset is the end of the text (the lead's ruling of 2026-12-18 on the mutant l2-m09). Each
    character is passed once: linear"""
    n = len(code)
    while True:
        while j < n and code[j] in " \t\\":
            if code[j] == "\\":
                splice = _CPP_SPLICE.match(code, j)
                if splice is None:
                    return j
                j = splice.end()
                continue
            j += 1
        if not code.startswith("/*", j):
            return j
        end = code.find("*/", j + 2)
        if end == -1:
            return n  # a block comment left open runs to the end of the text: nothing stands after it
        j = end + 2


def _cpp_dead_directive_name(code: str, k: int) -> Tuple[str, int]:
    """(the name of the directive whose # at k is first on its line in a dead group, the offset after it): the
    identifier after the blanks, line splices and closed block comments that follow the # (_cpp_after_comments),
    read across the splices inside it (_cpp_spliced_name). After a block comment left open there is no name, and
    the reading goes on from the end of the text: the group runs to the end"""
    return _cpp_spliced_name(code, _cpp_after_comments(code, k + 1), _CPP_DEAD_DIRECTIVE, len(code))


def _cpp_spliced_name(code: str, j: int, pattern: "re.Pattern", stop: int) -> Tuple[str, int]:
    """(the name that pattern matches from j, before stop, read as translation phase 2 leaves it, the offset after
    it): a line splice between two of its characters is deleted (#el\\ newline se is #else; the second look at rf3,
    H1), one after its last character is not part of it. Each character is passed once: linear"""
    pieces, end = [], j
    while True:
        piece = pattern.match(code, end, stop)
        pieces.append(piece.group())
        end = piece.end()
        splice = _CPP_SPLICE.match(code, end, stop)
        if splice is None or not piece.group() or pattern.match(code, splice.end(), stop).end() == splice.end():
            return "".join(pieces), end
        end = splice.end()


def _cpp_directive_text(code: str, k: int, j: int, found: List[Tuple[int, int]]) -> str:
    """The text of the directive from k to j as translation phases 2 and 3 hand it to phase 4: its line splices
    deleted (the second look at rf3, H1: #if \\ newline 0 is #if 0, and #if 0 \\ newline && FEATURE is another
    condition) and each block comment that closes on its logical line as one space (found: the comments of the
    directive, as _cpp_directive_end met them, which reads the directive's literals, so a /* in a string is none). A
    // comment, a block comment left open at the end, and a block comment that spans lines stay as written: the
    pattern of an #if 0 reads the first two, and the third leaves the condition read as another condition (the guide,
    "C++ recognition is approximate": the comments of the condition must close on the line of the #if; AZL-67)"""
    pieces, last = [], k
    for a, b in found:
        if code.startswith("/*", a) and b - a >= 4 and code.endswith("*/", a, b) and \
                "\n" not in _CPP_SPLICE.sub("", code[a:b]):
            pieces.extend((code[last:a], " "))
            last = b
    pieces.append(code[last:j])
    return _CPP_SPLICE.sub("", "".join(pieces))


def _cpp_dead_token_end(code: str, found: "re.Match", separator: List[int]) -> Optional[int]:
    """Where the reading of a dead #if 0 group goes on after a // comment, a literal or a ' (see _cpp_if_zero_end):
    None when a raw string never closes"""
    n, p, token = len(code), found.start(), found.group()
    if token == "//":
        return _line_comment_end(code, p, True)
    if token == "'" and _cpp_pp_number_start(code, p, separator):
        return p + 1
    if token in ("'", '"'):
        close = _quoted_end(code, p + 1, token, False)
        return close + 1 if close < n and code[close] == token else close
    delimiter = token[token.index('"') + 1:-1]
    end = code.find(")" + delimiter + '"', found.end())
    return None if end == -1 else end + len(delimiter) + 2


def _first_on_line(code: str, k: int, block_starts: Dict[int, int]) -> bool:
    """Whether the # at k is the first token of its line: only whitespace and closed block comments (block_starts maps
    the end of each to its start) stand before it on the line (a comment is one space, behaviour-A 9)"""
    j = k
    while True:
        while j > 0 and code[j - 1] in " \t\ufeff":
            j -= 1
        if j not in block_starts:
            break
        j = block_starts[j]
    return j == 0 or code[j - 1] == "\n"


def _cpp_pp_number_start(code: str, k: int, memo: List[int]) -> bool:
    """Whether the ' at k stands in a pp-number (a digit separator): the characters back to the previous
    non-identifier character start with a digit, or with . and a digit. memo holds [the offset just after the last
    digit separator, the start of its token]: a back-scan stops there and reuses the start, so a run 1'1'1'... is
    read once (linear)"""
    j = k
    floor, known = memo
    while j > 0:
        if j == floor:
            start = known
            break
        ch = code[j - 1]
        if ch in _CPP_PP_CHARS or ch in "+-" and j > 1 and code[j - 2] in "eEpP" or ch == "'" and j - 1 >= floor > 0:
            j -= 1
            continue
        start = j
        break
    else:
        start = 0
    if start >= k:
        return False
    first = code[start]
    number = first.isdigit() or first == "." and start + 1 < k and code[start + 1].isdigit()
    if number:
        memo[0], memo[1] = k + 1, start
    return number


def _cpp_line_comment(masking: _Masking, k: int, token: str) -> int:
    """A // comment: one that ends in a backslash continues on the next line"""
    j = _line_comment_end(masking.code, k, True)
    masking.blank(k, j)
    if masking.comments is not None:
        masking.comments.append((k, j))
    return j


def _cpp_block_comment(masking: _Masking, k: int, token: str) -> int:
    """A block comment, its start remembered by its end for the directive that may follow it on its line (see
    _cpp_directive)"""
    j = _block_comment(masking, k, token)
    masking.block_starts[j] = k
    return j


def _cpp_directive(masking: _Masking, k: int, token: str) -> int:
    """A # in C++: a preprocessor directive when it is the first character of its line that is no whitespace and no
    closed block comment, blanked after its name to its end (an #include operand keeps its delimiters), its offsets
    appended to the directives list, and the group of an #if 0 blanked after it as a comment; elsewhere it is text.
    The directive is read as the compiler's first phases leave it (ledger N-25; the second look at rf3, H1): its name
    and the operand of an #include stand after the blanks, line splices and closed block comments before them
    (_cpp_after_comments), which are blanked, the name is read across the splices inside it (_cpp_spliced_name), and
    an #if 0 is told on the directive's text with its splices deleted and each closed block comment as one space
    (_cpp_directive_text)"""
    code, comments = masking.code, masking.comments
    if not _first_on_line(code, k, masking.block_starts):
        return k + 1  # Not the first non-blank character of its line: text
    found: List[Tuple[int, int]] = []
    j = _cpp_directive_end(code, k, found)
    if comments is not None:
        comments.extend(found)
    if any(code.startswith("/*", a) and not (b - a >= 4 and code.endswith("*/", a, b)) for a, b in found):
        # A block comment left open inside the directive masks the rest of the text: _closes reports it among the
        # code that does not close (ledger N-26, the second look at rf3, L7)
        masking.state["open_directive"] = k
    name_start = _cpp_after_comments(code, k + 1)
    name, name_end = _cpp_spliced_name(code, name_start, _CPP_DIRECTIVE_NAME, j)
    across = code.find("\n", k + 1, name_end) != -1
    if across:
        # A comment that spans lines or a line splice stands before or inside the name: the masked text cannot show
        # the directive on one line for its line-by-line readers, so nothing after the # is kept (the recognizer
        # reads it from the source; docs/GUIDE.md, "C++ recognition is approximate")
        name_start = name_end = j
    if across or code.find("/*", k + 1, name_start) != -1:
        masking.blank(k + 1, name_start)  # the comments (and splices) between the # and the name
    if name == "include" and name_end < j:
        operand = _CPP_INCLUDE_OPERAND.match(code, _cpp_after_comments(code, name_end), j)
        if operand is not None:  # The delimiters stay, the text between them is blanked
            masking.blank(name_end, operand.start())
            masking.blank(operand.start() + 1, operand.end() - 1)
            name_end = operand.end()
    masking.blank(name_end, j)
    if masking.directives is not None:
        masking.directives.append((k, j))
    if name != "if" or not _cpp_if_zero(_cpp_directive_text(code, k, j, found)):
        return j
    end = _cpp_if_zero_end(code, j)
    if end == len(code):
        masking.state["open_directive"] = k  # never closed: _closes reports it (ruling 8 of repair line R-F)
    masking.blank(j, end)
    if comments is not None:
        comments.append((j, end))
    return end


def _cpp_char(masking: _Masking, k: int, token: str) -> int:
    """A ' in C++: a digit separator when it stands in a pp-number (1'000'000, 0xFF'FF), else a character literal"""
    if _cpp_pp_number_start(masking.code, k, masking.separator):
        return k + 1
    return _char(masking, k, token)


def _cpp_raw_string(masking: _Masking, k: int, token: str) -> int:
    """A raw string R"x(...)x": it closes with ), its delimiter and a quote"""
    code = masking.code
    delimiter = token[token.index('"') + 1:-1]
    body = k + len(token)
    j = code.find(")" + delimiter + '"', body)
    j = len(code) if j == -1 else j
    masking.blank(body, j)
    return min(j + len(delimiter) + 2, len(code))
