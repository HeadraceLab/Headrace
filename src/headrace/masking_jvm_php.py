"""
Masking of Kotlin and PHP strings - where a Kotlin string literal ends, its templates ${...} followed, and where a PHP
double-quoted string ends, its interpolations {$...} followed

Moved unchanged out of source_masking, which re-exports every name and calls these from mask_source. The Kotlin
lexer is a driver (_kotlin_string_end) over one handler per kind of frame (_KOTLIN_FRAMES), which keeps its position in
a local while its frame is the innermost and reads a template it opens itself. The Kotlin and PHP token handlers
mask_source reaches through its table (_kotlin_string, _kotlin_name; _php_line_comment, _php_close_tag, _php_halt,
_php_heredoc, _php_string, _php_backtick, with _php_code_start for the HTML before the first open tag) sit here too,
with the patterns they read. It imports only masking_lexicon from Headrace.
"""

import re
from typing import Dict, List, Optional, Tuple

from .masking_lexicon import (HARD_KEYWORDS, IMPORT_HEAD, NAMES, TEMPLATE_KEYWORDS, _Masking, _Step, _block_comment_end,
                              _close_string, _crossed_line, _cut_in_hole, _quoted_end, _unclosed)


_DOLLARS = re.compile(r"\$+")
# Where a Kotlin literal or template may change state: in a regular string the closing quote, an escape, a $ (a
# template may start) and the end of the line (a regular string cannot span lines); in a raw string the closing
# triple quote and a $; in a template ${...} the braces, the start of a nested string, character literal or comment,
# and the end of the line (which ends a regular string the template is in)
_KOTLIN_REGULAR_STOP = re.compile(r'["\\\n$]')
_KOTLIN_RAW_STOP = re.compile(r'"""|\$')
_KOTLIN_TEMPLATE_STOP = re.compile(r"[{}\"'\n/]")


def _kotlin_template_start(code: str, j: int, dollars: int) -> int:
    """code[j] is a $ inside a Kotlin string whose interpolation prefix is dollars characters long: the index just
    after the { of the template ${...} that the run of $ starting at j opens (the last dollars $ of the run and a {),
    or -1 when it opens none (the run is literal text, or a $name template, see _kotlin_name_template)"""
    end = _DOLLARS.match(code, j).end()
    return end + 1 if end < len(code) and code[end] == "{" and end - j >= dollars else -1


# The name of a $name template: a Kotlin identifier, as Kotlin's lexer reads the one after a $ (Kotlin grammar,
# lineStrRef, FieldIdentifier: $ and an Identifier), so a name written in backticks ($`name`) is one name and stays
# code with its backticks, as the readers take it on its own line, and a numeral that is no letter (U+00BD) is no part
# of it: the pattern of masking_lexicon.NAMES, asked (ledger N-56, line LH of design K13)
_KOTLIN_TEMPLATE_NAME = NAMES["kotlin"].pattern
# The names of a $name template the masked text cannot show, each blanked with the string's text: Kotlin's hard
# keywords but the ones a template reads as keywords (the lexicon's HARD_KEYWORDS and TEMPLATE_KEYWORDS: "$class"
# names the identifier code writes `class`, and the masked text has no room for the backticks, while a bare class
# would be a keyword to every reader, " class foo" a declaration; the look at repair/rf3, L3, the lead's ruling of
# 2026-12-17, confirmed by the designer 2026-12-18), and the word that heads the reader's import shape (the
# lexicon's IMPORT_HEAD: "$import $foo" at the start of a line of a raw string would read as an import of foo, which
# no two names side by side form in code). Every other soft keyword or modifier (data, value, open) is an ordinary
# identifier and stays: every other head a reader knows is a hard keyword, or needs a bracket or an @ of code beside it
_KOTLIN_NAMES_NOT_SHOWN = HARD_KEYWORDS["kotlin"] - TEMPLATE_KEYWORDS["kotlin"] | {IMPORT_HEAD["kotlin"]}


def _kotlin_name_template(code: str, j: int, dollars: int) -> Tuple[int, int]:
    """code[j] is a $ inside a Kotlin string: (the end of the run of $, the end of the name of the $name template the
    run opens), or (the end of the run, -1) when it opens none (fewer $ than the string's prefix, or no name)"""
    end = _DOLLARS.match(code, j).end()
    name = _KOTLIN_TEMPLATE_NAME.match(code, end) if end - j >= dollars else None
    return end, (-1 if name is None else name.end())


def _kotlin_string_end(code: str, start: int, raw: bool, dollars: int = 1,
                       state: Optional[Dict[str, bool]] = None,
                       spans: Optional[List[Tuple[int, int]]] = None) -> Tuple[int, int]:
    """A Kotlin string literal whose body starts at start (just after the opening quotes): (end of the body, where the
    literal ends). Templates ${...} are followed, with the strings, character literals, comments and braces inside
    them, so a quote or brace inside a nested string neither closes the template nor the literal. When a list is
    given as spans, the spans to blank are appended to it (masking_lexicon, answer 5 of 2026-12-12): the text of
    each string outside its templates with the $ signs that open one, and the comments, character literals and
    strings inside a template; the code of a template ${...} with its braces, and the name of a $name template
    (but a name it cannot show: see _KOTLIN_NAMES_NOT_SHOWN), stay. A regular string ends at the end of its
    line when unclosed (so does a regular string nested in a template, and the template with it); an unclosed raw
    string runs to the end of the text.
    A template of a regular string may span lines ("${x.let {\n...\n}}"): it runs to its matching }. When it never
    closes, the string ends at the first line break inside the template after all (the template then masked with
    its string), and state["multiline"] (one state per masking of a file) turns the spanning off for the rest of
    the file, so a file of unclosed templates is read at most twice.
    Quotes before the closing triple quote of a raw string belong to the body. One pass with an explicit stack of
    the open strings and templates, each character looked at a bounded number of times: linear."""
    # Frames: ["str", dollars, start of the text run] (regular string), ["raw", dollars, start of the text run] (raw
    # string), ["tpl", brace depth, the number of spans when it opened]; each is read by its handler in _KOTLIN_FRAMES
    stack = [["raw" if raw else "str", max(1, dollars), start]]
    state = {"multiline": True} if state is None else state
    spans = [] if spans is None else spans
    crossed: list = []  # the first line break a template of a regular string crossed (see _crossed_line)
    j = start
    while stack:  # a handler returns the offset to read on from; the one that empties the stack, the result
        j = _KOTLIN_FRAMES[stack[-1][0]](code, j, stack, state, crossed, spans)
    return j


def _kotlin_dollar(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                   spans: List[Tuple[int, int]]) -> _Step:
    """A $ at j in the text of the innermost string: a template ${...} (its code read by _kotlin_in_template), a
    $name template (its name stays code, unless the masked text cannot show it, which stays text: see
    _KOTLIN_NAMES_NOT_SHOWN), or text; the offset to read on from, or the step of the template"""
    frame = stack[-1]
    opened = _kotlin_template_start(code, j, frame[1])
    if opened != -1:
        stack.append(["tpl", 1, len(spans)])
        spans.append((frame[-1], opened - 1))  # the text and the $ signs; the { stays
        return _kotlin_in_template(code, opened, stack, state, crossed, spans)
    end, name = _kotlin_name_template(code, j, frame[1])
    if name == -1:
        return end
    word = code[end:name]
    if word in _KOTLIN_NAMES_NOT_SHOWN:
        return name  # an identifier the masked text cannot show: it stays in the text run and is blanked with it
    spans.append((frame[-1], end))
    frame[-1] = name
    return name


def _kotlin_in_string(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                      spans: List[Tuple[int, int]]) -> _Step:
    """In a regular string, frame ["str", dollars, start of the text run]: read on to its closing quote, to the end
    of its line, which ends it unclosed (and stays for the template it is in), or to a $ that opens a template"""
    frame = stack[-1]
    while True:
        found = _KOTLIN_REGULAR_STOP.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        ch = code[j]
        if ch == "\\":
            j += 2
        elif ch == "$":
            j = _kotlin_dollar(code, j, stack, state, crossed, spans)
            if not stack or stack[-1] is not frame:
                return j  # The literal is over, or another frame is the innermost: the driver goes on
        else:  # The closing quote, or the end of the line, which ends an unclosed regular string
            return _close_string(stack, spans, j, j + 1 if ch == '"' else j)


def _kotlin_in_raw(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                   spans: List[Tuple[int, int]]) -> _Step:
    """In a raw string, frame ["raw", dollars, start of the text run]: read on to its closing triple quote (the
    quotes before it belong to the body) or to a $ that opens a template"""
    frame = stack[-1]
    while True:
        found = _KOTLIN_RAW_STOP.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        if code[j] != "$":
            while code.startswith('""""', j):
                j += 1
            return _close_string(stack, spans, j, j + 3)
        j = _kotlin_dollar(code, j, stack, state, crossed, spans)
        if not stack or stack[-1] is not frame:
            return j


def _kotlin_in_template(code: str, j: int, stack: List[list], state: Dict[str, bool], crossed: list,
                        spans: List[Tuple[int, int]]) -> _Step:
    """In a template, frame ["tpl", brace depth, the number of spans when it opened]: code, read through its braces,
    character literals and comments to the } that closes it, to the quote that opens a nested string (whose prefix is
    the run of $ before its quote: _dollars_before), or to a line break, which ends a regular string with its template
    unless templates may span lines"""
    frame, n = stack[-1], len(code)
    while True:
        found = _KOTLIN_TEMPLATE_STOP.search(code, j)
        if found is None:
            return _unclosed(code, stack, state, crossed, spans)
        j = found.start()
        ch = code[j]
        if ch == "{":
            frame[1] += 1
            j += 1
        elif ch == "}":
            frame[1] -= 1
            j += 1
            if frame[1] == 0:
                stack.pop()
                stack[-1][-1] = j  # The text of the string resumes after the closing brace, which stays
                return j
        elif ch == '"':
            raw = code.startswith('"""', j)
            body = j + 3 if raw else j + 1
            stack.append(["raw" if raw else "str", _dollars_before(code, j), body])
            return body
        elif ch == "'":
            end = _quoted_end(code, j + 1, "'", False)  # an unclosed one ends at the end of its line
            spans.append((j + 1, end))
            j = end + 1 if end < n and code[end] == "'" else end
        elif ch == "\n":
            if stack[-2][0] == "str" and not state["multiline"]:
                return _cut_in_hole(stack, spans, j)  # A regular string cannot span lines: it ends here
            if stack[-2][0] == "str":
                # The template of a regular string may span lines: the first line break it crosses is remembered
                # in case it never closes
                _crossed_line(stack, j, crossed, spans)
            j += 1
        elif code.startswith("//", j):
            newline = code.find("\n", j)
            end = n if newline == -1 else newline
            spans.append((j, end))
            j = end
        elif code.startswith("/*", j):
            end = _block_comment_end(code, j, True)
            spans.append((j, end))
            j = end
        else:
            j += 1


def _dollars_before(code: str, j: int) -> int:
    """The interpolation prefix of the Kotlin string whose opening quote is at j in the code of a template: the run of
    $ right before the quote or the triple quote ($$"..." and its raw form open with two, as such strings in code
    do), one when there is none (Kotlin, multi-dollar interpolation; ledger N-81, line LH of design K13). A $ is no
    part of a name in code, so a run that ends at a quote is that string's prefix; each run is read back once, by the
    string it opens: linear"""
    k = j
    while k > 0 and code[k - 1] == "$":
        k -= 1
    return max(1, j - k)


# The handler of each frame of a Kotlin string literal (see _kotlin_string_end)
_KOTLIN_FRAMES = {"str": _kotlin_in_string, "raw": _kotlin_in_raw, "tpl": _kotlin_in_template}


def _kotlin_string(masking: _Masking, k: int, token: str) -> int:
    """A Kotlin string, regular or raw (triple-quoted), with its templates followed and their code kept (see
    _kotlin_string_end)"""
    spans: List[Tuple[int, int]] = []
    _, end = _kotlin_string_end(masking.code, k + len(token), raw=token.endswith('"""'), dollars=token.count("$"),
                                state=masking.state, spans=spans)
    masking.blank_spans(spans)
    return end


def _kotlin_name(masking: _Masking, k: int, token: str) -> int:
    """A Kotlin backticked identifier (fun `doesn't crash`()): kept as written, and the quotes, braces and comment
    marks inside it are no literal or comment; it ends at the next backtick on its line, and an unclosed one is a
    single character"""
    code = masking.code
    j = code.find("`", k + 1)
    return j + 1 if j != -1 and code.find("\n", k + 1, j) == -1 else k + 1


# Where the text of a PHP string that interpolates may change state: an escape, the { of {$...} and a $ (of ${...} or
# of a simple interpolation), and its closing quote (a double quote, or the backtick of a shell command; a heredoc's
# body has no closing quote); in an interpolation the braces, the start of a nested string, a backtick, the / or #
# a comment may open with (the code of an interpolation is lexed as code: _php_hole_comment_end), and the < of a
# heredoc or nowdoc (_php_doc_in_hole)
_PHP_STRING_STOP = re.compile(r'["\\{$]')
_PHP_TEXT_STOPS = {'"': _PHP_STRING_STOP, "`": re.compile(r"[`\\{$]"), "": re.compile(r"[\\{$\n]")}
_PHP_INTERPOLATION_STOP = re.compile(r"[{}\"'`/#<]")
# A simple interpolation (PHP manual, Strings, "Simple syntax"): a variable, then at most one [key] (a number, a name
# or a variable) or ->name / ?->name. Every name of it is a PHP name, as the variable's is (PHP's scanner reads each
# with its one LABEL, bytes 0x80 to 0xff included, so every character beyond ASCII): the pattern of
# masking_lexicon.NAMES, asked (ledger N-197, line LH of design K13)
_PHP_NAME = NAMES["php"].pattern.pattern
_PHP_SIMPLE = re.compile(r"\$" + _PHP_NAME
                         + r"(?:\[(?:-?\d+|" + _PHP_NAME + r"|\$" + _PHP_NAME + r")\]|\??->" + _PHP_NAME + r")?")


def _php_hole_comment_end(code: str, j: int) -> int:
    """code[j] is a / or a # in the code of an interpolation: where the comment it opens ends, or j when it opens
    none. PHP lexes the code of {$...} and ${...} as any other code, comments included (the look at repair/rf3, H1
    and H2: a call or an include in such a comment was reported, and a backtick in one opened a shell command): a
    /* comment runs to its */ (to the end of the text when it never closes), a // or # comment to its line break or
    to a ?> before it (as _php_line_comment reads one in code), and #[ opens an attribute, which is code (as the
    lexicon of mask_source reads it). Each comment is read once: linear"""
    n = len(code)
    if code.startswith("/*", j):
        end = code.find("*/", j + 2)
        return n if end == -1 else end + 2
    if code.startswith("//", j) or code[j] == "#" and not code.startswith("#[", j):
        line = code.find("\n", j)
        line = n if line == -1 else line
        close = code.find("?>", j, line)
        return line if close == -1 else close
    return j


def _php_string_end(code: str, start: int, quote: str = '"',
                    spans: Optional[List[Tuple[int, int]]] = None,
                    label: Optional["re.Pattern"] = None) -> Tuple[int, int]:
    """A PHP string that interpolates, whose body starts at start (just after its opening quote): (end of the body,
    where the literal ends). quote is its closing quote: " for a double-quoted string, ` for a shell command, and ""
    for a heredoc's body, which ends at the start of the first line of its own text that label matches (the
    heredoc's closing name), so a label line inside a string of an interpolation, which PHP lexes as code, ends
    nothing (the second look at rf3, M1); without a label the body runs to the end of code. An interpolation {$...} or ${...} is followed to its
    matching }, with the single and double-quoted strings, the shell commands and the comments inside it, so a quote
    inside one ("{$a["key"]}"), or a quote or backtick in a comment of one, neither closes the interpolation nor the
    string; a simple interpolation ($name, $a[0], $a->b, $a?->b) is a variable in the text. A heredoc or nowdoc in
    the code of an interpolation is a literal there as in any code (_php_doc_in_hole; ledger N-58): its body is text,
    a heredoc's own interpolations followed, and it ends at its closing name, so a quote, brace or backtick in its body
    ends neither the interpolation nor the string. When a list is given as spans, the spans to blank are appended to
    it (masking_lexicon, answer 5 of 2026-12-12): the text of each string outside its interpolations, with the $ of
    ${, and the single-quoted strings, the bodies of the heredocs and nowdocs and the comments inside an interpolation
    (_php_hole_comment_end); the code of an interpolation stays, with its braces.
    An unclosed string runs to the end of the text (PHP strings span lines). One pass with an explicit stack of the
    open strings, heredocs and interpolations, nested to any depth without recursion: linear."""
    # Frames: ["text", closing quote, start of the text run, the closing name of a heredoc's text (None for a quoted
    # string's)] and ["hole", brace depth, the number of spans when it opened]
    n = len(code)
    spans = [] if spans is None else spans
    stack: List[list] = [["text", quote, start, label]]
    j = start
    closed = label.match(code, start) if label is not None else None
    if closed is not None:  # an empty body
        spans.append((start, start))
        return start, closed.end()
    while True:
        frame = stack[-1]
        if frame[0] == "text":
            found = _PHP_TEXT_STOPS[frame[1]].search(code, j)
            if found is None:
                spans.append((frame[2], n))
                return n, n
            j = found.start()
            ch = code[j]
            if ch == "\n":  # only a heredoc's text stops here: does the next line close it?
                j += 1
                closed = frame[3].match(code, j) if frame[3] is not None else None
                if closed is not None:
                    spans.append((frame[2], j))
                    stack.pop()
                    if not stack:
                        return j, closed.end()
                    j = closed.end()  # a heredoc of an interpolation: the interpolation's code reads on after it
            elif ch == "\\":
                j += 1 if code.startswith("\n", j + 1) or code.startswith("\r\n", j + 1) else 2
            elif ch == frame[1]:
                spans.append((frame[2], j))
                stack.pop()
                if not stack:
                    return j, j + 1
                j += 1
            elif ch == "{" and code.startswith("{$", j) or ch == "$" and code.startswith("${", j):
                stack.append(["hole", 1, len(spans)])
                spans.append((frame[2], j + 1 if ch == "$" else j))  # the text (and the $ of ${); the { stays
                j += 2
            elif ch == "$":
                simple = _PHP_SIMPLE.match(code, j)
                if simple is None:
                    j += 1
                else:
                    spans.append((frame[2], j))
                    j = frame[2] = simple.end()
            else:
                j += 1
        else:
            found = _PHP_INTERPOLATION_STOP.search(code, j)
            if found is None:
                spans.append((n, n))  # an interpolation left open: its code stays, the literal ran to the end
                return n, n
            j = found.start()
            ch = code[j]
            if ch == "{":
                frame[1] += 1
                j += 1
            elif ch == "}":
                frame[1] -= 1
                j += 1
                if frame[1] == 0:
                    stack.pop()
                    stack[-1][2] = j  # the text resumes after the closing brace, which stays
            elif ch == "'":
                end = _quoted_end(code, j + 1, "'", True)
                spans.append((j + 1, end))
                j = end + 1 if end < n else n
            elif ch in "/#":
                end = _php_hole_comment_end(code, j)
                if end == j:
                    j += 1  # a division, or the # of an attribute: code
                else:
                    spans.append((j, end))
                    j = end
            elif ch == "<":
                j = _php_doc_in_hole(code, j, stack, spans)
            else:  # a double-quoted string or a shell command nested in the interpolation
                stack.append(["text", ch, j + 1, None])
                j += 1


def _php_doc_label(heredoc: "re.Match") -> "re.Pattern":
    """The closing line of the heredoc or nowdoc a match of _PHP_HEREDOC opens, matched at the start of a line: its
    name, blanks and tabs before it allowed (PHP manual, Strings, Heredoc: the closing identifier may be indented), and
    no character of a name after it"""
    return re.compile(r"[ \t]*" + re.escape(heredoc.group(2)) + r"\b")


def _php_nowdoc_end(code: str, heredoc: "re.Match") -> Tuple[int, int]:
    """The nowdoc a match of _PHP_HEREDOC opens: (where its body ends, the offset after its closing name), its body
    running to the first line of its text that _php_doc_label's closing line matches (one place decides that line for
    heredocs and nowdocs alike); an unclosed one runs to the end of code. A nowdoc has no interpolation. Each line
    start is tried once: linear"""
    label, j = _php_doc_label(heredoc), heredoc.end()
    while True:
        closed = label.match(code, j)
        if closed is not None:
            return j, closed.end()
        line = code.find("\n", j)
        if line == -1:
            return len(code), len(code)
        j = line + 1


def _php_doc_in_hole(code: str, j: int, stack: List[list], spans: List[Tuple[int, int]]) -> int:
    """code[j] is a < in the code of an interpolation, which PHP lexes as any other code, so a heredoc or nowdoc there
    is a literal as anywhere (PHP manual, Strings, Heredoc and Nowdoc; ledger N-58, line LH of design K13): a nowdoc's
    body is appended to spans; a heredoc's body becomes the innermost text frame of stack, ended by its closing name
    (_php_string_end reads it, its own interpolations followed, as it reads a heredoc in code); any other < is code.
    The offset to read on from"""
    heredoc = _PHP_HEREDOC.match(code, j)
    if heredoc is None:
        return j + 1
    if heredoc.group(1) == "'":
        body_end, end = _php_nowdoc_end(code, heredoc)
        spans.append((heredoc.end(), body_end))
        return end
    label = _php_doc_label(heredoc)
    closed = label.match(code, heredoc.end())
    if closed is not None:  # an empty body
        return closed.end()
    stack.append(["text", "", heredoc.end(), label])
    return heredoc.end()


_PHP_OPEN_TAG = re.compile(r"<\?(?:php\b|=|(?=\s))", re.IGNORECASE)
# The rest of a __halt_compiler call: (), then ; or ?> (whitespace allowed between them)
_PHP_HALT_CALL = re.compile(r"\s*\(\s*\)\s*(?:;|\?>)")
_PHP_HEREDOC = re.compile(r"<<<[ \t]*([\"']?)([A-Za-z_]\w*)\1[ \t]*\r?\n")


def _php_code_start(masking: _Masking) -> int:
    """Where the PHP code of a file starts: after its first open tag, the HTML before it blanked; a file without an
    open tag is a template, all of it HTML"""
    code = masking.code
    opened = _PHP_OPEN_TAG.search(code) if "<?" in code else None
    start = opened.end() if opened else len(code)
    masking.blank(0, start)
    return start


def _php_line_comment(masking: _Masking, k: int, token: str) -> int:
    """A // or # comment: it ends at its line break, or at a ?> before that"""
    code = masking.code
    j = code.find("\n", k)
    j = len(code) if j == -1 else j
    close = code.find("?>", k, j)
    j = close if close != -1 else j
    masking.blank(k, j)
    if masking.comments is not None:
        masking.comments.append((k, j))
    return j


def _php_close_tag(masking: _Masking, k: int, token: str) -> int:
    """A ?>: HTML up to the next open tag, or to the end of the text"""
    opened = _PHP_OPEN_TAG.search(masking.code, k + 2)
    j = opened.end() if opened else len(masking.code)
    masking.blank(k, j)
    return j


def _php_halt(masking: _Masking, k: int, token: str) -> int:
    """__halt_compiler: a call ends the code, and everything after it is data; the name alone is code"""
    code = masking.code
    call = _PHP_HALT_CALL.match(code, k + len(token))
    if call is None:
        return k + len(token)
    masking.blank(call.end(), len(code))
    return len(code)


def _php_heredoc(masking: _Masking, k: int, token: str) -> int:
    """A <<<: a heredoc or nowdoc, blanked up to its closing name; any other <<< is code"""
    code = masking.code
    heredoc = _PHP_HEREDOC.match(code, k)
    if heredoc is None:
        return k + 3
    if heredoc.group(1) == "'":  # a nowdoc: no interpolation, its body ends at the first line of its closing name
        body_end, end = _php_nowdoc_end(code, heredoc)
        masking.blank(heredoc.end(), body_end)
        return end
    # A heredoc interpolates as a double-quoted string, and the lexer that reads its holes finds its end: the first
    # line of its own text that starts with the closing name (the second look at rf3, M1: a search for the name
    # before the holes were read ended it at a label line inside a string of a hole). It reads the source in place
    # and stops at the closing name, so nothing is copied (the look at repair/rf3, H3)
    spans: List[Tuple[int, int]] = []
    _, end = _php_string_end(code, heredoc.end(), "", spans, _php_doc_label(heredoc))
    masking.blank_spans(spans)
    return end


def _php_string(masking: _Masking, k: int, token: str) -> int:
    """A double-quoted string, its interpolations followed and their code kept (see _php_string_end)"""
    spans: List[Tuple[int, int]] = []
    _, end = _php_string_end(masking.code, k + len(token), '"', spans)
    masking.blank_spans(spans)
    return end


def _php_backtick(masking: _Masking, k: int, token: str) -> int:
    """A shell command: it takes the escapes and the interpolations of a double-quoted string, so \\` does not close
    it and the code of its interpolations is kept (see _php_string_end; the lead's ruling Q4)"""
    spans: List[Tuple[int, int]] = []
    _, end = _php_string_end(masking.code, k + 1, "`", spans)
    masking.blank_spans(spans)
    return min(end, len(masking.code))
