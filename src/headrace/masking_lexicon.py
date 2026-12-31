"""
Masking lexicon - the small lexical helpers the maskers and the regex recognizers share: the keyword fragment, the
blanking that keeps offsets and line breaks, the end of a quoted literal, the run of backslashes before a position,
the end of a block comment, and the bracket scans of the PHP and Rust walkers (_skip_to, _matching_bracket)

These helpers moved unchanged out of source_masking, which re-exports them; the bracket scans moved unchanged out of
php_syntax, rust_walk and rust_syntax, which read them through source_masking. It also holds the masking in
progress that mask_source hands its token handlers (_Masking), the token handlers every lexicon shares (_line_comment,
_block_comment, _string, _char), and the helpers the frame handlers of the C# and Kotlin string lexers share
(_crossed_line, _close_string, _cut_in_hole, _unclosed, with the _Step they return).

And it holds the facts of a language that its maskers and readers share, each table keyed by the lexicon's
language: LINE_ENDS (the characters that end a line, read through line_end_pattern), HARD_KEYWORDS (the words that
are never identifiers), TEMPLATE_KEYWORDS (the hard keywords a string template reads as keywords) and IMPORT_HEAD
(the word that heads a language's import shape). source_masking re-exports IMPORT_HEAD, which the recognizers read
through it; the maskers and content_keywords import the other tables from here. NAMES (what a name is, by the
identifier grammar of each language of the table of languages; design K13) is asked by the readers of Go's names
(go_symbols, scan_entries/go) and by the string lexers of Kotlin and PHP (masking_jvm_php). It imports nothing from
Headrace.
"""

import functools
import re
from typing import Dict, List, NamedTuple, Optional, Tuple, Union


def _word(keyword: str) -> str:
    """Regex fragment equivalent to r"\\b" + keyword: the literal comes first (so re can look it up quickly by its prefix, about 4 times faster than starting with \\b),
    then a fixed-width lookbehind checks that the character before the keyword is not a word character"""
    return keyword + r"(?<!\w" + keyword + ")"


def _blank(text: str) -> str:
    """Whitespace of the same length with newlines kept (offsets and line numbers unchanged). Building spaces line by line is an order of magnitude faster than a per-character regex substitution"""
    if "\n" not in text:
        return " " * len(text)
    return "\n".join(" " * len(line) for line in text.split("\n"))


@functools.lru_cache(maxsize=None)
def _quote_stop(quote: str, multiline: bool, escapes: bool) -> "re.Pattern":
    """Stop characters for _quoted_end: the closing quote, the escape character (when escapes apply), and newline (for single-line literals)"""
    return re.compile("[" + re.escape(quote) + ("\\\\" if escapes else "") + ("" if multiline else "\n") + "]")


def _quoted_end(code: str, start: int, quote: str, multiline: bool, escapes: bool = True) -> int:
    """Find the closing quote starting at start (just after the opening quote); returns the index of the closing quote, or of the newline or the end of the text when unclosed"""
    stop = _quote_stop(quote, multiline, escapes)
    j, n = start, len(code)
    while j < n:
        found = stop.search(code, j)
        if found is None:
            return n
        j = found.start()
        if code[j] == "\\":
            j += 2
            continue
        return j
    return n


def _escaped_run(code: str, start: int, end: int) -> int:
    """The number of backslashes right before end, counted back no further than start"""
    j = end
    while j > start and code[j - 1] == "\\":
        j -= 1
    return end - j


def _block_comment_end(code: str, start: int, nested: bool) -> int:
    """start points at /*; returns the index just past the end of the comment (the end of the text when it never ends)"""
    end = _block_comment_close(code, start, nested)
    return len(code) if end == -1 else end


def _block_comment_close(code: str, start: int, nested: bool) -> int:
    """start points at /*; returns the index just past the end of the comment, or -1 when it never ends"""
    if not nested:
        j = code.find("*/", start + 2)
        return -1 if j == -1 else j + 2
    depth, j = 0, start
    marks = re.compile(r"/\*|\*/")
    while True:
        found = marks.search(code, j)
        if found is None:
            return -1
        depth += 1 if found.group() == "/*" else -1
        j = found.end()
        if depth == 0:
            return j


# The brackets and the statement end _skip_to stops at
_TOKEN = re.compile(r"[{}()\[\];]")


def _skip_to(masked: str, pos: int, stops: str, count_braces: bool) -> Tuple[int, str]:
    """From pos, the first character of stops at bracket depth 0, with ( and [ (and { when count_braces) nested; a
    closing bracket that closes nothing opened here ends the search as well. Returns (index, the character), or
    (len, "") at the end of the text"""
    depth = 0
    n = len(masked)
    while True:
        found = _TOKEN.search(masked, pos)
        if found is None:
            return n, ""
        k, ch = found.start(), found.group()
        if depth == 0 and ch in stops:
            return k, ch
        if ch in "([" or (ch == "{" and count_braces):
            depth += 1
        elif ch in ")]" or (ch == "}" and count_braces):
            if depth == 0:
                return k, ch
            depth -= 1
        elif ch == "}":
            return k, ch
        pos = k + 1


def _matching_bracket(masked: str, start: int) -> int:
    """masked[start] opens a bracket; the index just past the bracket that closes it (the end of the text when none
    does), counting the brackets of that kind only"""
    opening = masked[start]
    closing = {"{": "}", "(": ")", "[": "]"}[opening]
    pattern = re.compile("[" + re.escape(opening + closing) + "]")
    depth = 0
    for found in pattern.finditer(masked, start):
        depth += 1 if found.group() == opening else -1
        if depth == 0:
            return found.end()
    return len(masked)


# What ends a line, by the lexicon key "line_ends": a line feed by default (a lone CR has become one first where the
# lexicon says so), and for C# every new-line character of its specification ("Line terminators": CR, LF, CR LF,
# U+0085, U+2028 and U+2029); compiled at module level (ruling D-lexers)
LINE_ENDS = {"lf": re.compile("\n"), "csharp": re.compile("[\n\u0085\u2028\u2029]")}


# A language's hard keywords, by the lexicon's language: the words that are never identifiers in its code. Kotlin's
# are its documentation's list ("Keywords and operators", section "Hard keywords"; `as?`, `!in` and `!is` are
# operators). Written down 2026-12-17 by the builder of repair/rf3 and compared word for word with the documented
# list by the line's independent look on 2026-12-18; both read the page as they knew it: it was not fetched here
# (this machine has no network) and no Kotlin compiler ran. Read the page again when Kotlin adds a keyword (its
# release notes, "What's new in Kotlin"), and change this table and the pin together
# (tests/test_interpolation_holes.py, KOTLIN_DOCUMENTED_HARD_KEYWORDS)
HARD_KEYWORDS = {"kotlin": frozenset(
    "as break class continue do else false for fun if in interface is null object package return super this throw "
    "true try typealias typeof val var when while".split())}
# The hard keywords a $name template reads as a keyword, the name after its $ being an identifier whatever its word
# otherwise: Kotlin's lexer (Kotlin.flex, SHORT_TEMPLATE_ENTRY) reads "$this" as the keyword this, "$class" as the
# identifier code writes `class` (read, not run: no Kotlin compiler on this machine)
TEMPLATE_KEYWORDS = {"kotlin": frozenset({"this"})}
# The word that heads a language's import shape, as its reader reads it: Kotlin's reader takes "import" then a path,
# at the start of a line or after a ;, in the file's header alone (kotlin_symbols._KOTLIN_IMPORT is built from this
# word, and kotlin_symbols.kotlin_imports reads it before the header's end). It is a soft keyword (Kotlin
# documentation, "Keywords and operators", Soft keywords; grammar, importHeader), an ordinary identifier outside the
# file's header, so "$import" in a string names a variable; masking_jvm_php blanks such a name with the string's text, since "$import $foo" at the
# start of a line of a raw string would otherwise read as this shape, a false import (the lead's ruling of 2026-12-17;
# the designer, 2026-12-18: "Restricting it to this one soft keyword follows from the reader"). Java's is a keyword
# (JLS, "Import Declarations" and "Keywords"); jvm_symbols reads both words for the declaration lines it leaves out of
# the names a file uses (c_family._JAVA_IMPORT, Java's import reader, still writes its own)
IMPORT_HEAD = {"java": "import", "kotlin": "import"}


class IdentifierRule(NamedTuple):
    """What a name is in a language (NAMES): the pattern a whole name matches (fullmatch), the section of the
    language's specification it is written from, and whether that section was read against a copy of the
    specification when it was written (False: written from the specification's text as known, no copy fetched)"""
    pattern: "re.Pattern"
    section: str
    confirmed: bool


# Swift's identifier-head and identifier-character (The Swift Programming Language, Lexical Structure, Identifiers):
# the ASCII letters and _, then the Unicode ranges the grammar lists; a character adds the digits and the combining
# ranges. The ranges are written as escapes the pattern itself reads (raw text), so that no literal of this module
# holds the characters themselves
_SWIFT_HEAD = (r"A-Za-z_\u00a8\u00aa\u00ad\u00af\u00b2-\u00b5\u00b7-\u00ba\u00bc-\u00be\u00c0-\u00d6\u00d8-\u00f6"
               r"\u00f8-\u00ff\u0100-\u02ff\u0370-\u167f\u1681-\u180d\u180f-\u1dbf\u1e00-\u1fff\u200b-\u200d"
               r"\u202a-\u202e\u203f-\u2040\u2054\u2060-\u206f\u2070-\u20cf\u2100-\u218f\u2460-\u24ff\u2776-\u2793"
               r"\u2c00-\u2dff\u2e80-\u2fff\u3004-\u3007\u3021-\u302f\u3031-\u303f\u3040-\ud7ff\uf900-\ufd3d"
               r"\ufd40-\ufdcf\ufdf0-\ufe1f\ufe30-\ufe44\ufe47-\ufffd"
               + "".join(f"\\U{plane << 16:08x}-\\U{(plane << 16) + 0xfffd:08x}" for plane in range(1, 15)))
_SWIFT_CHARACTER = _SWIFT_HEAD + r"0-9\u0300-\u036f\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f"
_SWIFT_NAME = f"[{_SWIFT_HEAD}][{_SWIFT_CHARACTER}]*"
# A name of the C family, of Python and C++ alike (Go's, which refuses the other numerals, is _GO_NAME below): a
# Unicode letter or _ first, then letters, digits and _ (Python's re reads \w as Unicode: wider than XID_Continue at
# numerals such as U+00B2 and U+00BD, which Kotlin's and Go's grammars refuse too (their entries read them
# out, below), and narrower at combining marks such as U+0301, which XID_Continue and C# take; an entry that is asked
# reads its grammar again first)
_LETTER_NAME = r"[^\W\d]\w*"
# The characters of Unicode's category No (other numerals: U+00B2, U+00BD, the circled and parenthesized numbers, the
# fractions, the numerals of historic scripts), which Python's \w takes and Kotlin's grammar refuses in a name (its
# Letter and UnicodeDigit, NAMES["kotlin"]), every range up to Unicode 16, written as escapes the pattern reads (raw
# text: no literal of this module holds the characters themselves). tests/test_kotlin_hole_names.py holds
# NAMES["kotlin"] to the interpreter's own database at every character, so a range missed, or one a later Unicode
# adds, is a red there
_KOTLIN_NOT_IN_NAMES = (r"\u00b2\u00b3\u00b9\u00bc-\u00be\u09f4-\u09f9\u0b72-\u0b77\u0bf0-\u0bf2\u0c78-\u0c7e"
                        r"\u0d58-\u0d5e\u0d70-\u0d78\u0f2a-\u0f33\u1369-\u137c\u17f0-\u17f9\u19da\u2070\u2074-\u2079"
                        r"\u2080-\u2089\u2150-\u215f\u2189\u2460-\u249b\u24ea-\u24ff\u2776-\u2793\u2cfd\u3192-\u3195"
                        r"\u3220-\u3229\u3248-\u324f\u3251-\u325f\u3280-\u3289\u32b1-\u32bf\ua830-\ua835"
                        r"\U00010107-\U00010133\U00010175-\U00010178\U0001018a-\U0001018b\U000102e1-\U000102fb"
                        r"\U00010320-\U00010323\U00010858-\U0001085f\U00010879-\U0001087f\U000108a7-\U000108af"
                        r"\U000108fb-\U000108ff\U00010916-\U0001091b\U000109bc-\U000109bd\U000109c0-\U000109cf"
                        r"\U000109d2-\U000109ff\U00010a40-\U00010a48\U00010a7d-\U00010a7e\U00010a9d-\U00010a9f"
                        r"\U00010aeb-\U00010aef\U00010b58-\U00010b5f\U00010b78-\U00010b7f\U00010ba9-\U00010baf"
                        r"\U00010cfa-\U00010cff\U00010e60-\U00010e7e\U00010f1d-\U00010f26\U00010f51-\U00010f54"
                        r"\U00010fc5-\U00010fcb\U00011052-\U00011065\U000111e1-\U000111f4\U0001173a-\U0001173b"
                        r"\U000118ea-\U000118f2\U00011c5a-\U00011c6c\U00011fc0-\U00011fd4\U00016b5b-\U00016b61"
                        r"\U00016e80-\U00016e96\U0001d2c0-\U0001d2d3\U0001d2e0-\U0001d2f3\U0001d360-\U0001d378"
                        r"\U0001e8c7-\U0001e8cf\U0001ec71-\U0001ecab\U0001ecad-\U0001ecaf\U0001ecb1-\U0001ecb4"
                        r"\U0001ed01-\U0001ed2d\U0001ed2f-\U0001ed3d\U0001f100-\U0001f10c")
# The characters \w takes that are neither a letter, nor a decimal digit, nor _ (the numerals of the categories No
# and Nl, such as U+00B2, U+00BD and U+2160), read from the running interpreter's own table of characters, the one
# \w reads, so that the two never disagree: the reading of a Go name follows the Unicode table of the interpreter
# that runs the product, as the tails of the names did before. Only the planes below U+40000 hold letters or
# numerals (the planes above are unassigned, tags, variation selectors and private use; tests/test_go_names.py reads
# every code point)
_WORD_NOT_LETTER_OR_DIGIT = re.compile(r"[\W\d_]+")


# Computed at import, not written as a list: the set differs between the interpreters of the matrix (counted on
# each of them on 2026-12-23: 1131 code points on the two oldest, 1151 on the three after them, 1154 on the newest),
# so a written list would be wrong on some of them. The lead measured the cost on
# 2026-12-23 (import headrace, seven fresh starts a side): this scan 6.7 to 7.9 ms, and with the compiling of the Go
# patterns that now hold it, 10 to 11 ms a start (about 8 %)
def _numerals_not_digits(end: int = 0x40000, step: int = 0x400) -> str:
    """The characters below end that \\w takes and that are no letter (str.isalpha) and no decimal digit
    (str.isdecimal), as the body of a character class: escapes the pattern reads, a range where they run on"""
    found: List[int] = []
    for start in range(0, end, step):
        kept = _WORD_NOT_LETTER_OR_DIGIT.sub("", "".join(map(chr, range(start, start + step))))
        if kept and not kept.isalpha():
            found += [ord(ch) for ch in kept if not ch.isalpha()]
    runs: List[List[int]] = []
    for code in found:
        if runs and code == runs[-1][1] + 1:
            runs[-1][1] = code
        else:
            runs.append([code, code])
    return "".join(f"\\U{first:08x}" if first == last else f"\\U{first:08x}-\\U{last:08x}" for first, last in runs)


# Go's name (The Go Programming Language Specification, Identifiers and Characters): a letter (a Unicode letter, the
# categories Lu, Ll, Lt, Lm and Lo, or _) then letters and decimal digits (Nd): \w without the other numerals, which
# Go's grammar refuses (design K13, line L9; ledger N-192)
_GO_NUMERALS = _numerals_not_digits()
_GO_NAME = f"[^\\W\\d{_GO_NUMERALS}][^\\W{_GO_NUMERALS}]*"
# What a name is in each language of the table of languages (design K13, the frame L0; the lead's ruling of
# 2026-12-22, point 8): the identifier grammar of the language's specification, one entry per language. Asked
# by every Go name but an import alias (line L9) and by the interpolations of Kotlin's and PHP's strings (line LH): the
# places that still decide a name by a literal of their own are listed, family by family, in
# NAME_SITES of tests/conformance/lexical_forms_<family>.py (tests/test_names_ask_the_lexicon.py), a list that only
# shrinks as the lines of design K13 make them ask this table. Every section was written from the specification's
# text as known: none was read against a copy (no copy was fetched: no download without the user's word, and this
# machine has no network), so every entry says confirmed=False until a copy is read
NAMES: Dict[str, IdentifierRule] = {
    # The Python Language Reference, 2.3 Identifiers and keywords: xid_start xid_continue* (after NFKC)
    "python": IdentifierRule(re.compile(_LETTER_NAME), "Python reference 2.3, Identifiers and keywords", False),
    # ECMAScript, 12.7 Names and Keywords: IdentifierStart is ID_Start, $ or _; IdentifierPart adds ID_Continue,
    # ZWNJ and ZWJ (a \u escape in a name is not read here)
    "javascript": IdentifierRule(re.compile("(?:[^\\W\\d]|\\$)[\\w$\u200c\u200d]*"),
                                 "ECMAScript 12.7, Names and Keywords", False),
    # TypeScript's names are ECMAScript's (the TypeScript specification's Identifiers defers to ECMAScript)
    "typescript": IdentifierRule(re.compile("(?:[^\\W\\d]|\\$)[\\w$\u200c\u200d]*"),
                                 "ECMAScript 12.7, Names and Keywords (TypeScript defers to it)", False),
    # The Go Programming Language Specification, Identifiers: letter { letter | unicode_digit }, a letter being a
    # Unicode letter or _ and a unicode_digit a decimal digit (its section Characters); read again by line L9 of
    # design K13, which made every Go name site ask it: the other numerals are refused (_GO_NAME)
    "go": IdentifierRule(re.compile(_GO_NAME), "Go specification, Identifiers", False),
    # The Java Language Specification, Lexical Structure, Identifiers: a Java letter
    # (Character.isJavaIdentifierStart: letters, $, _, other currency symbols and connector punctuation, which are
    # not read here) then Java letters or digits
    "java": IdentifierRule(re.compile(r"(?:[^\W\d]|\$)[\w$]*"), "JLS, Lexical Structure, Identifiers", False),
    # Kotlin grammar, Identifier: (Letter | _) {Letter | _ | UnicodeDigit}, or any characters but a backtick and a line
    # break between backticks. Letter is a character of Lu, Ll, Lt, Lm, Lo or Nl and UnicodeDigit one of Nd, so the
    # numerals of No that \w takes are no part of a name (_KOTLIN_NOT_IN_NAMES; read again by line LH of design K13,
    # the first to ask this entry, ledger N-56)
    "kotlin": IdentifierRule(re.compile(r"[^\W\d" + _KOTLIN_NOT_IN_NAMES + r"][^\W" + _KOTLIN_NOT_IN_NAMES + r"]*"
                                        r"|`[^`\r\n]+`"), "Kotlin grammar, Identifier", False),
    # The Rust Reference, Identifiers: XID_Start XID_Continue* or _ XID_Continue+, and a raw identifier r#name
    "rust": IdentifierRule(re.compile(r"(?:r#)?" + _LETTER_NAME), "Rust reference, Identifiers", False),
    # PHP manual, Variables, Basics: [a-zA-Z_\x80-\xff][a-zA-Z0-9_\x80-\xff]* over the bytes, so every character of
    # a UTF-8 text beyond ASCII
    "php": IdentifierRule(re.compile("[a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*"),
                          "PHP manual, Variables, Basics", False),
    # C# specification (ECMA-334), Identifiers: a letter (Lu, Ll, Lt, Lm, Lo, Nl) or _ first, then letters, decimal
    # digits, connecting, combining and formatting characters; @ makes a keyword a name (a \u escape is not read here)
    "csharp": IdentifierRule(re.compile(r"@?" + _LETTER_NAME), "C# specification, Identifiers", False),
    # The Swift Programming Language, Lexical Structure, Identifiers: identifier-head identifier-character*, a name
    # between backticks, an implicit parameter $0 and a property wrapper's projection $name
    "swift": IdentifierRule(re.compile(f"{_SWIFT_NAME}|`{_SWIFT_NAME}`|\\$[0-9]+|\\${_SWIFT_NAME}"),
                            "Swift reference, Lexical Structure, Identifiers", False),
    # C++ [lex.name]: an identifier-start (a nondigit or an XID_Start character) then identifier-continue characters
    "cpp": IdentifierRule(re.compile(_LETTER_NAME), "C++ [lex.name]", False),
    # R Language Definition, 10.3.2 Identifiers: letters, digits, . and _, not starting with a digit or _, nor with .
    # and a digit; any name between backticks
    "r": IdentifierRule(re.compile(r"(?:[^\W\d_]|\.(?!\d))[\w.]*|`[^`\r\n]+`"), "R language definition, 10.3.2 "
                        "Identifiers", False),
}


def line_end_pattern(lexicon: Dict) -> "re.Pattern":
    """The pattern of the characters that end a line in a language with this lexicon"""
    return LINE_ENDS[lexicon.get("line_ends", "lf")]


class _Masking:
    """One masking in progress (see source_masking.mask_source): the text, the masked pieces so far and where the
    next one starts, the lists the caller asked for, and what the token handlers share while one file is read: whether
    strings span lines and block comments nest, the state of the string lexers, and the memos of the C++ handlers.
    A token handler takes (masking, the offset of the token, the token) and returns the offset the reading goes on
    from, blanking what the token opens on its way"""

    __slots__ = ("code", "out", "last", "comments", "directives", "multiline", "nested", "line_end", "state",
                 "block_starts", "separator")

    def __init__(self, code: str, lexicon: Dict, comments: Optional[List[Tuple[int, int]]],
                 directives: Optional[List[Tuple[int, int]]]):
        self.code = code
        self.out: List[str] = []
        self.last = 0
        self.comments = comments
        self.directives = directives
        self.multiline = bool(lexicon.get("multiline"))
        self.nested = bool(lexicon.get("nested"))
        self.line_end = line_end_pattern(lexicon)  # what ends a line comment or a directive (see line_end_pattern)
        self.state = {"multiline": True}  # see _kotlin_string_end, _csharp_string_end and _swift_literal
        self.block_starts: Dict[int, int] = {}  # the end of each C++ block comment -> its start
        self.separator = [-1, 0]  # see _cpp_pp_number_start

    def blank(self, a: int, b: int) -> None:
        """Blank out code[a:b]; the text between the last blanked span and a stays as written"""
        self.out.append(self.code[self.last:a])
        self.out.append(_blank(self.code[a:b]))
        self.last = b

    def blank_spans(self, spans: List[Tuple[int, int]]) -> None:
        """Blank out each (start, end) span, in source order: the spans of a literal (see _close_string). An empty
        span still moves the end of the blanking to its place, so the last span says where the literal's text ended
        (source_masking._closes reads it: a literal does not close when its text ran to where it ends)"""
        for a, b in sorted(spans):
            a = max(a, self.last)
            if b >= a:
                self.blank(a, b)

    def text(self) -> str:
        """The masked text: the pieces so far and the rest of the text as written"""
        self.out.append(self.code[self.last:])
        return "".join(self.out)


def _line_comment(masking: _Masking, k: int, token: str) -> int:
    """A comment that runs to the end of its line: the first of the language's line ends (see line_end_pattern)"""
    code = masking.code
    found = masking.line_end.search(code, k)
    j = len(code) if found is None else found.start()
    masking.blank(k, j)
    if masking.comments is not None:
        masking.comments.append((k, j))
    return j


def _block_comment(masking: _Masking, k: int, token: str) -> int:
    """A block comment (nested ones counted where the language nests them)"""
    j = _block_comment_end(masking.code, k, masking.nested)
    masking.blank(k, j)
    if masking.comments is not None:
        masking.comments.append((k, j))
    return j


def _string(masking: _Masking, k: int, token: str) -> int:
    """An ordinary string (a $ before its quote kept as written): its content is blanked up to the closing quote, or
    to the end of its line where strings do not span lines"""
    code = masking.code
    body = k + len(token)
    j = _quoted_end(code, body, '"', masking.multiline)
    masking.blank(body, j)
    return j + 1 if j < len(code) and code[j] == '"' else j


def _char(masking: _Masking, k: int, token: str) -> int:
    """A character literal or a single-quoted string, blanked like an ordinary string"""
    code = masking.code
    j = _quoted_end(code, k + 1, "'", masking.multiline)
    masking.blank(k + 1, j)
    return j + 1 if j < len(code) and code[j] == "'" else j


# What a frame handler of the C# and Kotlin string lexers returns: the offset to read on from or, from the handler
# that empties the stack, the result (end of the body, end of the literal), which the driver then returns. That hands
# the pair over without an allocation per step or an extra parameter
_Step = Union[int, Tuple[int, int]]

# The spans of a literal (answer 5 of 2026-12-12: the code inside the hole of an interpolated string is code): the
# string lexers of Kotlin, C#, PHP and Swift append to a list the (start, end) spans to blank, which are the text of
# each string outside its holes (with the marks that open a hole and are no code: Kotlin's and PHP's $ of ${, a C#
# raw string's braces beyond the innermost, Swift's \ and #), the format clause of a C# hole, and the comments,
# character literals and nested strings inside a hole; the code of a hole, with the brackets that delimit it, is
# not among them. A string frame keeps the start of its current text run as its last item, a hole frame the number
# of spans when it opened as its last item. _Masking.blank_spans blanks them: the one way the token handlers of every
# interpolating language mask a literal.


def _crossed_line(stack: List[list], j: int, crossed: list, spans: List[Tuple[int, int]]) -> None:
    """The hole of a one-line string crosses the line break at j: the first one is remembered in crossed, as the
    offset, a copy of the stack there and the number of spans, in case the string never closes (see _unclosed)"""
    if not crossed:
        crossed.extend((j, [list(item) for item in stack], len(spans)))


def _close_string(stack: List[list], spans: List[Tuple[int, int]], body_end: int, end: int) -> _Step:
    """The innermost string closes, its text run ending at body_end: the offset its hole is read on from, or, when it
    is the literal itself (the stack is then empty), the result (end of the body, end of the literal)"""
    spans.append((stack.pop()[-1], body_end))
    return end if stack else (body_end, end)


def _cut_in_hole(stack: List[list], spans: List[Tuple[int, int]], j: int) -> _Step:
    """A one-line string ends at the line break j inside its hole (its holes may not cross lines): the hole is dropped
    with what was read in it, and the string's text, from the start of the run before the hole to j, is blanked"""
    del spans[stack.pop()[-1]:]
    return _close_string(stack, spans, j, j)


def _unclosed(code: str, stack: List[list], state: Dict[str, bool], crossed: list,
              spans: List[Tuple[int, int]], text: Tuple[str, ...] = ("str", "raw")) -> _Step:
    """At the end of the text: go back to the first line break a hole crossed, if any (the offset to read on from,
    with the stack and the spans as they were there; holes then stop crossing lines for the rest of the file);
    otherwise the literal runs to the end of the text: the innermost frame's text, when it is a string (a frame kind
    of text) or a format clause, is blanked to the end, an open hole stays code, the stack is emptied and the result
    is (end of the text, end of the text)"""
    if not crossed:
        top = stack[-1]
        # the text runs to the end; an open hole's code stays, and an empty span marks that the literal ran there
        spans.append((top[-1] if top[0] in text or top[0] == "fmt" else len(code), len(code)))
        del stack[:]
        return len(code), len(code)
    j, stack[:], kept = crossed
    del spans[kept:]
    del crossed[:]
    state["multiline"] = False
    return j
