"""
Python syntax - the one lexer of Python's comments, strings, f-strings and t-strings and the fields of the last two,
pinned to the grammar of Python 3.14 (PEP 701 and PEP 750) on every interpreter (design K13, line L1; ledger rows N-54
and N-194; the lead's rulings 2, 3 and 5 of 2026-12-22). It asks the table of limits (budgets) and says its cuts, so it
is a syntax module as php_syntax and rust_syntax are, and none of the family masking_*.py, which imports nothing of the
engine

Every reader of Python's masked text asks it, so that they read one answer (the designer's rule 3): the custom
patterns (mask_python), the checks that read masked code (source_decoding.masked_code, the duplicate
body hash among them) and the pre-screen of Python parsing (prescreen._string_spans). Python's ast checks read the
syntax tree of the interpreter that runs Headrace.

lex(code) reads the code once, from its start to its end, and keeps what is open (a string, a field of an f-string or
t-string, a field's format specification) on a stack of its own: no function here calls itself, so no nesting of the
input deepens the interpreter's stack, and each step starts where the step before it stopped, so the work is linear
in the length of the code (Lexed.steps counts them: outside any f-string or t-string one for each comment, one for
each string that opens and one more for each escape in a plain string, and one for the search that finds the end of the
code; inside an f-string or t-string, its fields and their strings included, one for each step of run). It
raises on no input: what it cannot lex is the answer's failure (Failure), where the reading stops: a string or a field
left open, a format specification of a one-line string that crosses a line or holds the string's end, fields nested
deeper than Python 3.14 reads them in one string
(a field in the format specification of a field in the format specification of a field), and f-strings and t-strings
nested more deeply than the row "python string nesting" of budgets.TABLE, the limit of Python 3.14's own tokenizer.
A quote opens a string as Python 3.14's tokenizer reads it: the letters right before the quote are its prefix when
they are a whole word and a prefix of the grammar (r, u, b, f, t and the pairs of r with b, f or t, in either case),
the word being the one the tokenizer reads there: a number ends where its digits do (1f is the number 1 and the prefix
f, 0xf a number), and any other word takes every ASCII letter, digit and underscore and every character beyond ASCII
(CPython's potential identifier characters, wider than the names masking_lexicon.NAMES holds, which the tokenizer
judges only after it has read the word).
In a format specification a { opens a field, doubled or not, until a field of the specification has closed; after that
a doubled { is text, as it is outside a specification. These readings are the tokenizer's own answers
(tests/test_python_syntax.py asks it on 3.14) wherever it answers. What it refuses is read here by the same rule, and no
file that holds it parses: a word that is no prefix (bf"...") leaves the string plain, and a number ends where its digits
do, so 0b12f"..." opens an f-string as 1f"..." does and the string of 0or"..." is plain.

masked(code) is the code with each comment and the text of each literal blanked (an f-string's or t-string's text
around its fields, and a field's format specification), offsets and line breaks kept: prefixes, quotes and braces
stay, and so does the code of each field, read as any other code, its strings and comments blanked again. Code it
cannot lex is given unmasked (a pattern may find text there: a false finding, never a silence, as the designer's "a
mistake in a gate setting never loosens the gate" asks), and the reader that asked says so in the result through
say_unlexed, the one site that makes the record of that cut (unlexed_cut) for each road that reads the masked text
(ROADS).

string_pieces(code) says where the strings stand in the masked text, for a reader that takes a string as one thing (the
duplicate body hash, through source_decoding.places_of_strings), so that no second pattern decides where a string ends.
"""
import io
import re
from functools import lru_cache
from typing import List, NamedTuple, Optional, Tuple

from .budgets import checks_of, limit, over_budget_cut, say_cut
from .result_notes import Cut

# The grammar read, on every interpreter (the lead's ruling 3 of design K13: Python 3.14's, PEP 701 and PEP 750)
PINNED = "3.14"
# The rule of the cut of code the lexer cannot lex (design K13, section 3)
GRAMMAR = f"Python {PINNED} f-string grammar"
# The row of budgets.TABLE of the f-strings and t-strings nested one in a field of another; its checks name, for each
# road that reads the masked text, the checks whose answer that road's text can change (both kinds of cut ask them)
NESTING_ROW = "python string nesting"
# The roads that read Python's masked text, and what each reads when the code cannot be lexed: the consequence of the
# cut, in the words of the result (one site, so that a later ruling turns it here)
CUSTOM_PATTERNS = "custom patterns"
MASKED_CODE = "masked code"
ROADS = {
    CUSTOM_PATTERNS: "its custom patterns read its lines unmasked, so a pattern may find the text of a string or a "
                     "comment",
    MASKED_CODE: "its masked code is its code unmasked, so its duplicate body fingerprints take the text of its strings "
                 "and comments as code",
}
# The kinds of a failure: the grammar read no further (a cut of cause not_as_language), or the row of budgets.TABLE
# was reached (a cut of the row)
GRAMMAR_FAILURE, NESTING_FAILURE = "grammar", "nesting"
# Why the grammar read no further, in the words of the cut
_STRING_OPEN = "a string that is not closed"
_FIELD_OPEN = "a field of an f-string or t-string that is not closed"
_SPEC_LINE = "a format specification of a one-line f-string or t-string that crosses a line"
_SPEC_END = "an f-string or t-string that ends inside a format specification"
_FIELDS_DEEP = "fields nested more than three deep in one f-string or t-string"

# The prefixes of a string in the grammar (lower case; any case of each letter is the same prefix), each with what it
# makes of the string: (raw, formatted: an f-string or a t-string)
_PREFIXES = {"": (False, False), "u": (False, False), "b": (False, False), "r": (True, False), "br": (True, False),
             "rb": (True, False), "f": (False, True), "t": (False, True), "fr": (True, True), "rf": (True, True),
             "tr": (True, True), "rt": (True, True)}
# The words of a stretch of code that holds only their characters, dots and the signs of exponents: a number, or any
# other run (its first character is no digit there, or a number would have been read); a sign outside a number is no word
_WORDS = re.compile(r"(?:0[xX](?:_?[0-9a-fA-F])+|0[oO](?:_?[0-7])+|0[bB](?:_?[01])+"
                    r"|(?:[0-9](?:_?[0-9])*(?:\.(?:[0-9](?:_?[0-9])*)?)?|\.[0-9](?:_?[0-9])*)"
                    r"(?:[eE][+-]?[0-9](?:_?[0-9])*)?[jJ]?)|(?:\w|[^\x00-\x7f])+|\.")
# Fields nested in one string: a field, one in its format specification, one in that one's (the tokenizer of Python
# 3.14 reads no deeper: "f-string: expressions nested too deeply")
_FIELDS_IN_ONE_STRING = 3
# Code outside any string: what can open a comment or a string
_CODE = re.compile(r"[#'\"]")
# The code of a field: what can open a comment or a string, a bracket, the conversion, the format specification, a
# joined line
_FIELD_CODE = re.compile(r"[#'\"{}()\[\]!:\\]")
# The conversion of a field, from its !: !a, !r or !s, the grammar's three; the ! of != is none
_CONVERSION = re.compile(r"![ars](?!\w)")
_COMMENT_END = re.compile(r"[\r\n]")
# The text of a string, by (quote, triple-quoted, formatted): what can end it, escape, or open or double a brace; a
# format specification reads as the text of its string
_TEXT_STOPS = {
    ("'", False, False): re.compile(r"[\\'\r\n]"),
    ('"', False, False): re.compile(r'[\\"\r\n]'),
    ("'", True, False): re.compile(r"\\|'''"),
    ('"', True, False): re.compile(r'\\|"""'),
    ("'", False, True): re.compile(r"[\\'\r\n{}]"),
    ('"', False, True): re.compile(r'[\\"\r\n{}]'),
    ("'", True, True): re.compile(r"[\\{}]|'''"),
    ('"', True, True): re.compile(r'[\\{}]|"""'),
}
# The opening quotes of a triple-quoted string, by their quote
_TRIPLE = {"'": "'''", '"': '"""'}
# A named escape \N{...} of a string that is not raw, from its brace: the characters of a Unicode name
_NAMED_ESCAPE = re.compile(r"\{[A-Za-z0-9 \-]*\}")
# What is blanked of a text, a run at once: every character but a line break
_NO_BREAKS = re.compile(r"[^\r\n]+")
_LINE_BREAK = re.compile(r"\r\n?|\n")

# The tokens of string_pieces: a whole string (one with no field); of a string with a field, its opening and its closing
# quotes, its text (where it spans lines, and there its opening quotes with their prefix too), the braces of a field and
# the colon of its format specification; a conversion's token is an f and the conversion as written. No code of the language is written as one of them, so no
# reader takes a field's brace for a dict's
WHOLE, TEXT = "", "text"
_QUOTES, _OPENS, _SPECIFIES, _CLOSES = 'f"', "f{", "f:", "f}"

# The frames of the stack: a string (its quote, triple-quoted, raw, formatted, its index in Lexed.strings, where its
# text resumes, its closing quotes, its start, whether a { in a format specification opens a field even when it is
# doubled: from the colon of a field until a field closes) and a field (its bracket depth, whether its format
# specification is being read, its level in its string, where the specification's text resumes, the string it is in, its brace)
_STRING, _FIELD = 0, 1


class Failure(NamedTuple):
    """Where the reading stopped: kind (GRAMMAR_FAILURE or NESTING_FAILURE), the offset at and its line (1-based,
    lines ending at \\n, \\r\\n or a lone \\r), and why, in the words of the cut"""
    kind: str
    at: int
    line: int
    why: str


class Lexed(NamedTuple):
    """What lex read: blank, the regions blanked as (start, end, the index in strings of the string whose text it is,
    -1 for a comment), in order; strings, [start, the offset of its text, the offset of its closing quotes (None while
    open), triple-quoted, whether it has a field] of each string in the order they open; fields, the syntax of the
    fields as (start, end, token) of string_pieces, in order; failure, None when the whole code was read; steps, the
    count of the steps taken"""
    blank: List[Tuple[int, int, int]]
    strings: List[list]
    fields: List[Tuple[int, int, str]]
    failure: Optional[Failure]
    steps: int


class Masked(NamedTuple):
    """The masked text, and why it is the code unmasked (None when it is masked)"""
    text: str
    failure: Optional[Failure]


def _continues_word(character: str) -> bool:
    """Whether the tokenizer of Python 3.14 reads character as part of a word: an ASCII letter, digit or underscore,
    or any character beyond ASCII"""
    return not character.isascii() or character.isalnum() or character == "_"


def _word_before(code: str, quote: int) -> str:
    """The word that ends at quote, as the tokenizer reads the stretch of word characters, dots and signs after an e
    (an exponent's, 1e+5) before it: linear in that stretch, which no two quotes share"""
    start = quote
    while start and (code[start - 1] == "." or _continues_word(code[start - 1])
                     or code[start - 1] in "+-" and code[max(0, start - 2):start - 1] in ("e", "E")):
        start -= 1
    word = ""
    for found in _WORDS.finditer(code, start, quote):
        word = found.group()
    return word


def _prefix(code: str, quote: int) -> Tuple[int, bool, bool]:
    """(where the string whose quote is at quote starts, whether it is raw, whether it is an f-string or a t-string):
    its prefix is the one or two letters right before the quote when they are a whole word and a prefix of the
    grammar (_PREFIXES), else none"""
    for size in (2, 1):
        start = quote - size
        if start >= 0:
            word = code[start:quote].lower()
            if word in _PREFIXES and (start == 0 or not _continues_word(code[start - 1])
                                      or _word_before(code, quote).lower() == word):
                return (start, *_PREFIXES[word])
    return (quote, *_PREFIXES[""])


def _line_of(code: str, at: int) -> int:
    return 1 + sum(1 for _ in _LINE_BREAK.finditer(code, 0, at))


class _Lexer:
    """The state of one reading (lex): the code, the position, the stack of what is open and the count of the
    f-strings and t-strings among it, and what was found"""
    __slots__ = ("code", "pos", "stack", "nested", "deepest", "blank", "strings", "fields", "failure", "steps")

    def __init__(self, code: str):
        self.code, self.pos, self.stack, self.nested = code, 0, [], 0
        self.deepest = limit(NESTING_ROW)
        self.blank: List[Tuple[int, int, int]] = []
        self.strings: List[list] = []
        self.fields: List[Tuple[int, int, str]] = []
        self.failure: Optional[Failure] = None
        self.steps = 0

    def fail(self, kind: str, at: int, why: str) -> None:
        self.failure = Failure(kind, at, _line_of(self.code, at), why)

    def text(self, start: int, end: int, owner: int) -> None:
        if end > start:
            self.blank.append((start, end, owner))

    def run(self) -> None:
        """The steps, until the end of the code or a failure"""
        while self.failure is None:
            if not self.stack:
                if not self.top_level():
                    return
                continue
            self.steps += 1
            if self.stack[-1][0] == _STRING:
                self.text_step(self.stack[-1])
            elif self.stack[-1][2]:
                self.spec_step(self.stack[-1])
            else:
                self.field_step(self.stack[-1])

    def top_level(self) -> bool:
        """Code outside any string, to the next f-string or t-string, which is opened: True. The comments and the
        plain strings on the way are read in this one loop, a step for each and one for each escape in a string, since
        nearly every string of a file is one of them (the cost of a scan); False at the end of the code, or where a
        plain string is not closed, the failure"""
        code, strings, blank, steps, pos = self.code, self.strings, self.blank, self.steps, self.pos
        opener = _CODE.search
        while True:
            steps += 1
            found = opener(code, pos)
            if found is None:
                self.steps = steps
                return False
            quote = start = found.start()
            mark = code[quote]
            if mark == "#":
                self.comment(quote)
                pos = self.pos
                continue
            if quote and _continues_word(code[quote - 1]):  # else no prefix can stand there
                start, _, formatted = _prefix(code, quote)
                if formatted:
                    self.steps = steps
                    self.open_string(quote)
                    return True
            # A plain string outside any field is read here, whole; one in a field by open_string, text_step and escape.
            # The two hold one rule (its quotes, its escapes, its end, its failure): a change of one is owed to the other
            triple = code.startswith(_TRIPLE[mark], quote)
            body = quote + (3 if triple else 1)
            text_stop = _TEXT_STOPS[mark, triple, False].search
            found = text_stop(code, body)
            stop = "" if found is None else code[found.start()]
            while stop == "\\":  # it takes the character after it, a line break as one
                steps += 1
                escaped = found.end()
                found = text_stop(code, escaped + (2 if code.startswith("\r\n", escaped) else 1))
                stop = "" if found is None else code[found.start()]
            if stop != mark:  # the end of the code, or of a line that a one-line string does not cross
                strings.append([start, body, None, triple, False])
                self.steps = steps
                self.fail(GRAMMAR_FAILURE, start, _STRING_OPEN)
                return False
            close, pos = found.span()
            if close > body:
                blank.append((body, close, len(strings)))
            strings.append([start, body, close, triple, False])

    def comment(self, at: int) -> None:
        found = _COMMENT_END.search(self.code, at)
        end = len(self.code) if found is None else found.start()
        self.text(at, end, -1)
        self.pos = end

    def open_string(self, quote: int) -> None:
        code = self.code
        start, raw, formatted = _prefix(code, quote)
        mark = code[quote]
        triple = code.startswith(mark * 3, quote)
        body = quote + (3 if triple else 1)
        if formatted:
            if self.nested == self.deepest:
                self.fail(NESTING_FAILURE, start, "")
                return
            self.nested += 1
        self.strings.append([start, body, None, triple, False])
        self.stack.append([_STRING, mark, triple, raw, formatted, len(self.strings) - 1, body,
                           mark * 3 if triple else mark, start, False])
        self.pos = body

    def escape(self, at: int, raw: bool, formatted: bool) -> int:
        """Where the text goes on after the backslash at at: a backslash before a brace of a formatted string escapes
        nothing (the brace is read next); a named escape of a string that is not raw runs to its closing brace; any
        other backslash takes the character after it (a line break as one)"""
        code = self.code
        following = code[at + 1:at + 2]
        if formatted and following in ("{", "}"):
            return at + 1
        if formatted and not raw and following == "N":
            named = _NAMED_ESCAPE.match(code, at + 2)
            if named is not None:
                return named.end()
        return at + (3 if code.startswith("\r\n", at + 1) else 2)

    def text_step(self, string: list) -> None:
        """The text of a string: an escape, a brace of a formatted string, its end, or a line end where it has none"""
        # Of the plain strings only one in a field comes here: top_level reads every other by the same rule, in its loop
        code = self.code
        _, mark, triple, raw, formatted, index, resume, closer, start, _ = string
        found = _TEXT_STOPS[mark, triple, formatted].search(code, self.pos)
        if found is None:
            self.fail(GRAMMAR_FAILURE, start, _STRING_OPEN)
            return
        at = found.start()
        stop = code[at]
        if stop == "\\":
            self.pos = self.escape(at, raw, formatted)
        elif stop in "\r\n":
            self.fail(GRAMMAR_FAILURE, start, _STRING_OPEN)
        elif stop == "{" or stop == "}":
            if code.startswith(stop, at + 1):
                self.pos = at + 2  # a doubled brace is text
            elif stop == "{":
                self.text(resume, at, index)
                self.open_field(at, 1, string)
            else:
                self.pos = at + 1  # a single } the grammar does not allow, read as text
        else:
            self.text(resume, at, index)
            self.strings[index][2] = at
            self.stack.pop()
            if formatted:
                self.nested -= 1
            self.pos = at + len(closer)

    def open_field(self, brace: int, level: int, string: list) -> None:
        """The { at brace opens a field of string, the level-th of the fields nested in it"""
        self.strings[string[5]][4] = True
        self.fields.append((brace, brace + 1, _OPENS))
        self.stack.append([_FIELD, 0, False, level, brace + 1, string, brace])
        self.pos = brace + 1

    def field_step(self, field: list) -> None:
        """The code of a field: a comment, a string, a bracket, the conversion, the end of the field or its format
        specification"""
        code = self.code
        found = _FIELD_CODE.search(code, self.pos)
        if found is None:
            self.fail(GRAMMAR_FAILURE, field[6], _FIELD_OPEN)
            return
        at = found.start()
        stop = code[at]
        self.pos = at + 1
        if stop == "#":
            self.comment(at)
        elif stop in "'\"":
            self.open_string(at)
        elif stop in "{([":
            field[1] += 1
        elif stop in ")]":
            field[1] = max(0, field[1] - 1)
        elif stop == "}":
            if field[1]:
                field[1] -= 1
            else:
                self.close_field(at)
        elif stop == "!" and not field[1]:
            conversion = _CONVERSION.match(code, at)
            if conversion is not None:
                self.fields.append((at, conversion.end(), "f" + conversion.group()))
                self.pos = conversion.end()
        elif stop == ":" and not field[1]:
            self.fields.append((at, at + 1, _SPECIFIES))
            field[2], field[4] = True, at + 1
            field[5][9] = True

    def spec_step(self, field: list) -> None:
        """A field's format specification, text of its string: an escape, a field of its own, the end of the field,
        and, where the grammar has none there, a line end or the string's end"""
        code = self.code
        string = field[5]
        _, mark, triple, raw, _, index, _, closer, _, opens = string
        found = _TEXT_STOPS[mark, triple, True].search(code, self.pos)
        if found is None:
            self.fail(GRAMMAR_FAILURE, field[6], _FIELD_OPEN)
            return
        at = found.start()
        stop = code[at]
        if stop == "\\":
            self.pos = self.escape(at, raw, True)
        elif stop in "\r\n":
            self.fail(GRAMMAR_FAILURE, at, _SPEC_LINE)
        elif stop == "{" and not opens and code.startswith("{", at + 1):
            self.pos = at + 2  # a doubled brace is text once a field of a specification has closed
        elif stop == "{":
            self.text(field[4], at, index)
            if field[3] == _FIELDS_IN_ONE_STRING:
                self.fail(GRAMMAR_FAILURE, at, _FIELDS_DEEP)
                return
            self.open_field(at, field[3] + 1, string)
        elif stop == "}":
            self.text(field[4], at, index)
            self.close_field(at)
        else:
            self.fail(GRAMMAR_FAILURE, at, _SPEC_END)

    def close_field(self, brace: int) -> None:
        """The } at brace ends the field on top: what holds it reads its text again after it"""
        self.stack.pop()[5][9] = False
        self.fields.append((brace, brace + 1, _CLOSES))
        self.pos = brace + 1
        below = self.stack[-1]
        if below[0] == _STRING:
            below[6] = brace + 1
        else:
            below[4] = brace + 1


@lru_cache(maxsize=1)
def lex(code: str) -> Lexed:
    """What code holds of comments, strings and fields, read once by the grammar of Python 3.14 (the module's
    docstring); it raises on no input. The last reading is kept, since the readers of one file ask one after another
    (its masked text, then where its strings stand): what it gives is read, never changed"""
    lexer = _Lexer(code)
    lexer.run()
    return Lexed(lexer.blank, lexer.strings, lexer.fields, lexer.failure, lexer.steps)


def _blanked(text: str) -> str:
    """text with every character but its line breaks a space, a run at once"""
    if "\n" in text or "\r" in text:
        return _NO_BREAKS.sub(lambda run: " " * len(run.group()), text)
    return " " * len(text)


def masked(code: str) -> Masked:
    """code with its comments and the text of its literals blanked, offsets and line breaks kept, the code of every
    field kept; code that cannot be lexed is given unmasked, with the failure that its reader says (say_unlexed)"""
    lexed = lex(code)
    if lexed.failure is not None:
        return Masked(code, lexed.failure)
    parts, last = [], 0
    for start, end, _ in lexed.blank:
        parts.append(code[last:start])
        parts.append(_blanked(code[start:end]))
        last = end
    parts.append(code[last:])
    return Masked("".join(parts), None)


def mask_python(code: str, path: str = "") -> List[str]:
    """The lines of Python code the custom patterns read: its masked text (masked), so that a pattern finds the code of
    a field of an f-string or t-string as it finds the same code on its own line, at unchanged columns and line
    numbers. Lines end at \\n, \\r\\n, or a lone \\r, as the interpreter numbers them; each returned line ends in \\n
    (except a last line without a line break). When the code cannot be lexed, the lines are returned unmasked and the
    cut is said for the custom patterns of the file path (say_unlexed)"""
    found = masked(code)
    if found.failure is not None:
        say_unlexed(found.failure, path, CUSTOM_PATTERNS)
    return io.StringIO(found.text.replace("\r\n", "\n").replace("\r", "\n")).readlines()


def string_pieces(code: str) -> List[Tuple[int, int, str]]:
    """Where the strings of code stand, as (start, end, token), in order and apart from each other: a string with no
    field from its prefix to its closing quotes (WHOLE); of a string with a field, its opening quotes with their
    prefix, its closing quotes and the syntax of its fields. Where the string spans lines, each piece of its text and
    its opening quotes are TEXT, compared by their content, so that its prefix counts as that of a string with no field
    does; on one line its text is no piece. The code of the fields lies between the pieces. Code that cannot be
    lexed has none: it is read unmasked, the text of its strings as code (ROADS). Whether a string with a field spans
    lines is asked of its whole text, the strings in its fields included, so a text is searched again for each such
    string around it: at most as many as the row "python string nesting" allows. Lexed.steps counts none of this"""
    lexed = lex(code)
    if lexed.failure is not None:
        return []
    pieces = [(start, close + (3 if triple else 1), WHOLE)
              for start, _, close, triple, has_field in lexed.strings if not has_field]
    if len(pieces) == len(lexed.strings):
        return pieces  # in order: only a field holds a string within a string
    pieces += lexed.fields
    spanning = set()
    for index, (start, body, close, triple, has_field) in enumerate(lexed.strings):
        if not has_field:
            continue
        end = close + (3 if triple else 1)
        spans = code.find("\n", body, close) >= 0 or code.find("\r", body, close) >= 0
        pieces += ((start, body, TEXT if spans else _QUOTES), (close, end, _QUOTES))
        if spans:
            spanning.add(index)
    if spanning:
        pieces += [(start, end, TEXT) for start, end, owner in lexed.blank if owner in spanning]
    pieces.sort()
    return pieces


def unlexed_cut(failure: Failure, file: str, road: str) -> Cut:
    """The record of the cut of code the lexer read no further than failure, for the reader of road (ROADS) of file
    (project-relative, "" where the reader has none): past the row of budgets.TABLE, the row's own cut; else a cut of
    cause not_as_language whose rule is the pinned grammar; the checks of both are the row's for that road"""
    consequence = ROADS[road]
    if failure.kind == NESTING_FAILURE:
        return over_budget_cut(file, "python string nesting", consequence, kind=road, at=failure.line, own=True)
    return Cut(cause="not_as_language", rule=GRAMMAR, words=f"its code is not read as Python {PINNED}'s grammar reads "
                                                            f"it from line {failure.line} on: {failure.why}",
               consequence=consequence, checks=checks_of(NESTING_ROW, road), file=file, at=failure.line)


def say_unlexed(failure: Failure, file: str, road: str) -> None:
    """Say the cut of code the lexer could not lex, read by road for file: the log, and the collector of the check in
    hand, which names it in the result (budgets.say_cut)"""
    say_cut(unlexed_cut(failure, file, road))
