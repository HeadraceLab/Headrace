"""
Source masking - blanks out the comments and the contents of string and character literals of the languages parsed
with regexes, keeping offsets and line breaks, plus the small lexical helpers the regex recognizers share

Apart from the masking modules split out of it (masking_*.py), which import only each other and the leaf languages
(masking_r, for is_r_document), it depends on nothing else in Headrace (as js_masking does for JS/TS), so the scanner,
the symbol recognizers (go_symbols, jvm_symbols) and the checkers can all use it without depending on each other.
Python's comments and strings are read by its one lexer, python_syntax, which is none of this family.
mask_source is a driver over a per-language table of token handlers (_TOKEN_HANDLERS), keyed by the last character of
the token found; the common handlers are in masking_lexicon, each language's own beside its string lexer.
"""

import re
from bisect import bisect_left
from typing import Dict, List, Optional, Tuple

# The lexical helpers and each language's literal lexers live in the masking modules split out of this one (they import
# nothing else from Headrace); every name is re-exported from here, and mask_source calls them
from .masking_lexicon import (IMPORT_HEAD, _Masking, _blank, _block_comment, _block_comment_close,  # noqa: F401
                              _block_comment_end, _char, _escaped_run, _line_comment, _matching_bracket, _quote_stop,
                              _quoted_end, _skip_to, _string, _word)
from .masking_jvm_php import (_DOLLARS, _KOTLIN_RAW_STOP, _KOTLIN_REGULAR_STOP, _KOTLIN_TEMPLATE_STOP,  # noqa: F401
                              _PHP_HALT_CALL, _PHP_HEREDOC, _PHP_INTERPOLATION_STOP, _PHP_OPEN_TAG, _PHP_STRING_STOP,
                              _kotlin_name, _kotlin_string, _kotlin_string_end, _kotlin_template_start,
                              _php_backtick, _php_close_tag, _php_code_start, _php_halt, _php_heredoc,
                              _php_line_comment, _php_string, _php_string_end)
from .masking_csharp import (_CS_CLOSING_BRACES, _CS_DIRECTIVE_NAME, _CS_FORMAT_STOP, _CS_HOLE_STOP,  # noqa: F401
                             _CS_PLAIN_STOP, _CS_RAW_PLAIN_STOP, _CS_RAW_STOP, _CS_REGULAR_STOP,
                             _CS_VERBATIM_PLAIN_STOP, _CS_VERBATIM_STOP, _csharp_directive, _csharp_string,
                             _csharp_string_end)
from .masking_swift import (_SW_BARE_REGEX_STOP, _SW_HASHES, _SW_HOLE_STOP, _SW_KEYWORD_BEFORE,  # noqa: F401
                            _SW_OPERAND_END, _SW_SINGLE_STOP, _SW_TRIPLE_STOP, _merge_spans, _swift_bare_regex_end,
                            _swift_literal, _swift_slash, _swift_string)
from .masking_cpp import (_CPP_DEAD_TOKEN, _CPP_DIRECTIVE_STOP, _CPP_IF_ZERO, _CPP_PP_CHARS,  # noqa: F401
                          _cpp_block_comment, _cpp_char, _cpp_directive, _cpp_directive_end, _cpp_if_zero_end,
                          _cpp_line_comment, _cpp_pp_number_start, _cpp_raw_string, _line_comment_end)
from .masking_translation import before_lexing, written_as_spaces
# R: the script form serves mask_source(code, "r"); every R caller that has the path masks through mask_r_path, which
# takes the document form for R Markdown and Quarto files
from .masking_r import is_r_document, mask_r, mask_r_document, mask_r_path, r_chunks  # noqa: F401


# How each language writes comments and literals
_LEXICONS = {
    "rust": {"nested": True, "char": "rust", "multiline": True, "lone_cr": True},
    "go": {"char": "c", "backtick": True},
    # Java: Unicode escapes are translated before anything else (JLS, "Unicode Escapes"), a row of
    # masking_translation._BEFORE_LEXING
    "java": {"char": "c", "triple": "escaped", "lone_cr": True},
    # Swift: raw strings #"..."# and their multi-line form, interpolation holes followed with code kept (see
    # _swift_literal; which languages keep the code of holes is the table of languages' hole_notations), extended
    # regex literals #/.../# (swift_extended_regex), bare regex literals /.../ by the SE-0354 heuristic (see
    # _swift_bare_regex_end), and a lone CR is a line break
    "swift": {"nested": True, "triple": "escaped", "swift_raw": True, "swift_extended_regex": True,
              "swift_bare_regex": True, "lone_cr": True},
    # Kotlin: a string's prefix of dollars, one-line or raw, is one token with the string's quote (multi_dollar), so
    # that its handler counts every dollar of the run (_kotlin_string: a hole opens with as many; ledger row N-78)
    "kotlin": {"nested": True, "char": "c", "triple": "raw", "multi_dollar": True, "lone_cr": True,
               "backtick_name": True},
    # C#: raw strings close with as many quotes as they opened with, verbatim strings escape a quote by doubling
    # it, interpolation holes are followed (see _csharp_string_end), a lone CR is a line break, and preprocessor
    # directives are blanked after their name (see _csharp_directive); a line comment and a directive end at any C#
    # new-line character, U+0085, U+2028 and U+2029 included (masking_lexicon.LINE_ENDS)
    "csharp": {"char": "c", "triple": "csharp", "verbatim": True, "directives": True,
               "lone_cr": True, "line_ends": "csharp"},
    # C++: raw strings R"x(...)x", digit separators told from character literals by the pp-number they stand in, a
    # lone CR is a line break, a // comment ending in a backslash continues on the next line, and preprocessor
    # directives are blanked after their name (#include operands keep their delimiters) with #if 0 groups blanked
    # (see _cpp_directive)
    "cpp": {"char": "cpp", "cpp_raw": True, "lone_cr": True, "cpp_directives": True},
    "php": {"hash": True, "single": "string", "multiline": True, "backtick": "escaped", "heredoc": True, "php": True,
            "lone_cr": True},
}


# PHP's __halt_compiler, in any case of its ASCII letters (the a flag: no dotless or dotted i), as code writes it (not
# a method or static call, not part of a longer name)
_PHP_HALT_NAME = r"(?<![\w$\\])(?<!->)(?<!::)(?ai:__halt_compiler)(?!\w)"


def _lexicon_pattern(lexicon: Dict, run_start: bool = False) -> "re.Pattern":
    """Opening tokens of comments and literals. With run_start True, the tokens that begin with a run of $ or # start only at the beginning of the run (see _lexicon_next)"""
    dollars = r"(?<!\$)" if run_start else ""
    parts = [r"//", r"/\*"]
    if lexicon.get("hash"):
        parts.append(r"#(?!\[)")
    if lexicon.get("directives") or lexicon.get("cpp_directives"):
        parts.append(r"#")
    if lexicon.get("char") == "rust":
        parts.append(r"(?<![\w])[bc]?r#*\"")  # r"...", r#"..."#, br#"..."#, cr#"..."#
    if lexicon.get("cpp_raw"):
        parts.append(r"(?<![\w])(?:u8|[uUL])?R\"[^\s()\\]{0,16}\(")
    if lexicon.get("swift_raw"):
        parts.append((r"(?<!#)" if run_start else "") + r"#+\"")
    if lexicon.get("swift_extended_regex"):
        parts.append((r"(?<!#)" if run_start else "") + r"#+/")
    if lexicon.get("swift_bare_regex"):
        parts.append(r"/(?![\s/*])")  # A bare regex literal may open here (after // and /*, which come first)
    if lexicon.get("verbatim"):
        parts.append(dollars + r"\$*@\$*\"")
    if lexicon.get("triple"):
        parts.append(dollars + r"\$*\"\"\"")
    if lexicon.get("multi_dollar"):
        parts.append(dollars + r"\$+\"")  # A one-line string with its whole run of dollars (after the raw ones)
    parts.append(r"\$?\"")
    if lexicon.get("char") or lexicon.get("single"):
        parts.append(r"'")
    if lexicon.get("backtick") or lexicon.get("backtick_name"):
        parts.append(r"`")
    if lexicon.get("heredoc"):
        parts.append(r"<<<")
    if lexicon.get("php"):
        parts.append(r"\?>")
        parts.append(_PHP_HALT_NAME)
    return re.compile("|".join(parts))


_LEXICON_PATTERNS = {name: _lexicon_pattern(lexicon) for name, lexicon in _LEXICONS.items()}
_LEXICON_RUN_START_PATTERNS = {name: _lexicon_pattern(lexicon, run_start=True) for name, lexicon in _LEXICONS.items()}


def _lexicon_next(language: str, code: str, i: int) -> "Optional[re.Match]":
    """The next comment or literal token from i on, the same as _LEXICON_PATTERNS[language].search(code, i).

    The tokens that begin with a run of $ or # (triple-quoted strings with an optional $ prefix, C#'s $@ verbatim strings, Swift's # raw strings) must scan to the end of the run from wherever
    in the run they start: when a long run of $ is not followed by a quote, a position-by-position search costs the square of the run length. Whatever succeeds from the middle of the run also
    succeeds from its start, and earlier, so search tries only the start of a run (_LEXICON_RUN_START_PATTERNS uses a lookbehind to skip positions preceded by
    $ or #). Only when the start position i itself falls in the middle of a run (the previous token ended with $ or #, for example a Swift raw string's closing # immediately
    followed by the next raw string) does the run start before i, and the original regex is tried once at i first."""
    if i and code[i - 1] in "$#":
        match = _LEXICON_PATTERNS[language].match(code, i)
        if match is not None:
            return match
    return _LEXICON_RUN_START_PATTERNS[language].search(code, i)


_RUST_CHAR = re.compile(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]{1,6}\}|.)|[^\\'\n])'")
_LONE_CR = re.compile(r"\r(?!\n)")


def _rust_char(masking: _Masking, k: int, token: str) -> int:
    """A ' in Rust: a character literal, or else a lifetime or a label, which is code"""
    char = _RUST_CHAR.match(masking.code, k)
    if char is None:
        return k + 1
    masking.blank(k + 1, char.end() - 1)
    return char.end()


def _rust_string(masking: _Masking, k: int, token: str) -> int:
    """A Rust string: a raw one (r"...", r#"..."#, a b or c before the r) closes with its quote and # run and has
    no escapes; any other is an ordinary string"""
    if not token.lstrip("bc").startswith("r"):
        return _string(masking, k, token)
    code = masking.code
    hashes = token.lstrip("bc")[1:-1]
    body = k + len(token)
    j = code.find('"' + hashes, body)
    j = len(code) if j == -1 else j
    masking.blank(body, j)
    return min(j + 1 + len(hashes), len(code))


def _go_raw_string(masking: _Masking, k: int, token: str) -> int:
    """A Go raw string between backticks: it has no escapes"""
    code = masking.code
    j = code.find("`", k + 1)
    j = len(code) if j == -1 else j
    masking.blank(k + 1, j)
    return min(j + 1, len(code))


def _java_string(masking: _Masking, k: int, token: str) -> int:
    """A Java string: a text block between triple quotes, in which \\\"\"\" is an escape (an odd run of backslashes;
    \\\\\"\"\" closes), or an ordinary string"""
    if not token.endswith('"""'):
        return _string(masking, k, token)
    code = masking.code
    body = k + len(token)
    j = body
    while True:
        j = code.find('"""', j)
        if j <= 0 or _escaped_run(code, body, j) % 2 == 0:
            break
        j += 1
    while 0 <= j and code.startswith('""""', j):
        j += 1  # Quotes before the closing triple quote belong to the content
    j = len(code) if j == -1 else j
    masking.blank(body, j)
    return min(j + 3, len(code))


# What each token opens, per language, by the last character of the token (a token may begin with a run of $ or #
# or with the head of a raw string; its last character tells its kind): the handler takes (masking, offset, token)
# and returns the offset the reading goes on from (see masking_lexicon._Masking)
_TOKEN_HANDLERS = {
    "rust": {"/": _line_comment, "*": _block_comment, '"': _rust_string, "'": _rust_char},
    "go": {"/": _line_comment, "*": _block_comment, '"': _string, "'": _char, "`": _go_raw_string},
    "java": {"/": _line_comment, "*": _block_comment, '"': _java_string, "'": _char},
    "swift": {"/": _swift_slash, "*": _block_comment, '"': _swift_string},
    "kotlin": {"/": _line_comment, "*": _block_comment, '"': _kotlin_string, "'": _char, "`": _kotlin_name},
    "csharp": {"/": _line_comment, "*": _block_comment, "#": _csharp_directive, '"': _csharp_string, "'": _char},
    "cpp": {"/": _cpp_line_comment, "*": _cpp_block_comment, "#": _cpp_directive, '"': _string,
            "(": _cpp_raw_string, "'": _cpp_char},
    "php": {"/": _php_line_comment, "#": _php_line_comment, "*": _block_comment, '"': _php_string, "'": _char,
            "`": _php_backtick, "<": _php_heredoc, ">": _php_close_tag, "r": _php_halt, "R": _php_halt},
}


def _closes(masking: _Masking, language: str, k: int, token: str, end: int) -> bool:
    """Whether what the token at k opened closes, its handler having returned end (queue row AZL-31). A literal or
    block comment that closes keeps its closer as code after the text its handler blanked, so it does not close when
    the blanking reached end (a one-line literal cut by its line break, or one that runs to the end of the text).
    Line comments, the C++ and C# directives (and PHP's # comments), PHP's ?> and __halt_compiler close by nature,
    except a C++ #if 0 whose group is never closed and a C++ directive that holds a block comment left open; a block comment closes when its */ is found; a Kotlin backticked name does not close when its handler read it as
    one character"""
    code = masking.code
    last = token[-1]
    if last == "#" and masking.state.get("open_directive") == k:
        return False  # a C++ #if 0 group or a directive's comment that reaches the end of the text (_cpp_directive)
    if code.startswith("//", k) or last == "#" or (language == "php" and last in ">rR"):
        return True
    if last == "*":
        return end < len(code) or _block_comment_close(code, k, masking.nested) != -1
    if last == "`" and language == "kotlin":
        return end != k + 1
    return masking.last != end


def mask_source(code: str, language: str, comments: Optional[List[Tuple[int, int]]] = None,
                directives: Optional[List[Tuple[int, int]]] = None, unclosed: Optional[List[int]] = None,
                to_end: Optional[List[int]] = None) -> str:
    """Replace comments with whitespace and the contents of string and character literals with whitespace (keeping quotes, newlines and offsets), for extracting declarations and dependencies with regexes.

    Covers each language's line and block comments (block comments nest in Rust, Swift and Kotlin), escapes, Rust's r#"..."# and lifetimes 'a,
    backtick strings in Go (raw) and PHP (with the escapes of a double-quoted string) (a Kotlin backticked identifier is kept as written), triple-quoted strings in Java/Kotlin/Swift/C#, C#'s @"...", C++'s R"x(...)x" and digit separators,
    Swift's #"..."#, PHP heredoc/nowdoc, # comments, and HTML outside <?php ... ?> (all of a PHP file without an
    open tag), PHP {$...} interpolations (see _php_string_end), and everything after a PHP __halt_compiler(); call
    (in any case, ended by ; or ?>), which PHP reads as data. Linear overall.
    In Rust, Java, Kotlin, PHP, C# and Swift a lone \r (not followed by \n) is a line break: it is read as \n first, one character for one,
    so a // comment ends there and the masked text numbers lines as count_lines does (as the JS/TS masking does).
    Kotlin string templates ${...} and $name (see _kotlin_string_end), C# interpolation holes in $"...", $@"..." and
    raw $$"..." strings (see _csharp_string_end) and PHP interpolations (see _php_string_end) are followed: the text
    of the string around them is blanked and their code stays, read as any other code (the designer's answer 5 of
    2026-12-12), the strings, character literals and comments inside them blanked again, so a string nested in a
    hole never unmasks the text after it.
    Swift interpolation holes \\(...) in "...", triple-quoted and raw #"...\\#(...)..."# strings are followed too, and stay
    code while the text around them is blanked; Swift extended regex literals #/.../# are masked as strings (see
    _swift_literal), and so are bare /.../ ones the SE-0354 heuristic recognizes (see _swift_bare_regex_end); Swift #if
    lines are code.
    A C# preprocessor directive (a # with only whitespace before it on its line) is blanked after its name (#region
    text, #pragma warning disable IDE1006, #if DEBUG, #error, #warning, #line, #nullable, #define, #undef), so the
    code of every #if branch stays; a # elsewhere on a line is text.
    When a list is given as comments, the (start, end) offsets of each comment are appended to it in source order;
    when a list is given as directives, the (start, end) offsets of each C# preprocessor directive line (without its
    line break) are appended to it the same way (csharp_symbols reads the #pragma warning lines for suppressions).
    When a list is given as unclosed, the offset of each literal or block comment that does not close (_closes) is
    appended to it in source order (source_closure reads it); so is the # of a C++ #if 0 whose group is never closed.
    When a list is given as to_end, those of them that run to the end of the text are appended to it (the code of a
    hole may stand after the line of such a literal, so whether code follows its line does not tell).
    In Java, Unicode escapes are translated first, as javac does (masking_translation): an escape becomes its
    character, the word it stands in kept whole, the characters saved put back as spaces at the end of its line, and
    an escaped line terminator ends a // comment and is written as a space; the readers that slice the source at
    these offsets slice masking_translation.readers_text(code, language). A line comment and a directive end at the
    lexicon's line ends (masking_lexicon.LINE_ENDS: for C#, U+0085, U+2028 and U+2029 too). The comments and literals
    of a C++ #if 0 group are lexed as in live code to find the group's end (masking_cpp._cpp_if_zero_end).
    """
    lexicon = _LEXICONS.get(language)
    if lexicon is None:  # R has a lexer of its own: the script form (a document is masked through mask_r_path)
        return mask_r(code, comments) if language == "r" else code
    if lexicon.get("lone_cr") and "\r" in code:  # a lone CR of the file is a line break, an escape after it or not
        code = _LONE_CR.sub("\n", code)
    code, escaped_breaks = before_lexing(code, language)  # what the language translates first (masking_translation)
    if escaped_breaks and lexicon.get("lone_cr") and "\r" in code:  # an escaped lone CR ends a line too
        code = _LONE_CR.sub("\n", code)
    masking = _Masking(code, lexicon, comments, directives)
    handlers = _TOKEN_HANDLERS[language]
    n = len(code)
    i = _php_code_start(masking) if lexicon.get("php") else 0  # A PHP file is HTML up to its first open tag
    while i < n:
        match = _lexicon_next(language, code, i)
        if match is None:
            break
        token = match.group()
        k = match.start()
        i = handlers[token[-1]](masking, k, token)
        if unclosed is not None and not _closes(masking, language, k, token, i):
            unclosed.append(k)
            if to_end is not None and i >= n:
                to_end.append(k)
    return written_as_spaces(masking.text(), escaped_breaks)


def newline_offsets(text: str) -> list:
    """Offsets of the newline characters in text (ascending). Used with line_at to turn offsets into line numbers: one
    scan, after which each conversion is a binary search (counting one at a time is quadratic on large files)."""
    return [m.start() for m in re.finditer("\n", text)]


def line_at(newlines: list, pos: int) -> int:
    """Line number (1-based) of offset pos; newlines comes from newline_offsets"""
    return bisect_left(newlines, pos) + 1


# A line break: \r\n, \r or \n and nothing else (str.splitlines also breaks at a form feed, \x1c-\x1e, \x85 and
# U+2028/U+2029); the one pattern of the regex recognizers, file_info and content_hash
_LINE_BREAK = re.compile(r"\r\n?|\n")
# What _split_top_level reads: the brackets and the comma
_TOP_LEVEL_SPLIT = re.compile(r"[()\[\]{},]")


def _head(code: str, lines: int) -> str:
    """The first lines lines of code (the generated-file readers of C++, C#, Java/Kotlin, PHP, Rust and Swift read
    their markers there)"""
    for count, found in enumerate(_LINE_BREAK.finditer(code), 1):
        if count == lines:
            return code[:found.end()]
    return code


def _split_top_level(text: str) -> List[Tuple[int, str]]:
    """(offset, part) for the comma-separated parts of text at bracket depth 0 (the text is masked; the C# and the PHP
    recognizers split attribute lists and argument lists with it)"""
    parts, depth, start = [], 0, 0
    for found in _TOP_LEVEL_SPLIT.finditer(text):
        ch = found.group()
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            parts.append((start, text[start:found.start()]))
            start = found.end()
    parts.append((start, text[start:]))
    return parts


def _matching(text: str, start: int, opening: str, closing: str) -> int:
    """text[start] is opening; returns the index of the matching closing (the end of the text when there is none)"""
    depth = 0
    pattern = re.compile("[" + re.escape(opening + closing) + "]")
    for found in pattern.finditer(text, start):
        depth += 1 if found.group() == opening else -1
        if depth == 0:
            return found.start()
    return len(text)
