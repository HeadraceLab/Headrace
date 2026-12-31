"""
Content hash - the normalised body hash of each function with a measured range, for the duplicate body check

One normaliser serves all twelve languages: the file is masked once (comments and the contents of string literals
blanked, offsets and line breaks kept, by the one choice of a masker by language, source_decoding.masked_code:
checkers.base.mask_js, source_masking.mask_source, masking_r.mask_r_path, or for Python python_syntax, whose fields
of f-strings and t-strings stay code), each function's range is cut into tokens by one linear regex, and the tokens
are normalised so that two copies of a body that differ only in the names of their locals, parameters and types, in
one-line literals, in comments and in spacing give the same string:
- the function's own name, and everything before it on its range (modifiers, a receiver, a qualifier), is dropped,
  and an unqualified recursive call becomes $F;
- the keywords of the family stay as they are; member names (after ., ?., !!., -> and ::), call targets (name(,
  Rust name!( / [ / {, name<...>( and new Name<...>(), keyword arguments (name= inside parentheses) and object or
  composite-literal keys (name: inside braces) stay literal; every other identifier, type names included, becomes
  $1, $2, ... by first appearance in the function;
- a one-line string literal becomes S (C for a single-quoted literal in the C-family languages, Rust and Go), a
  number N; a one-line string literal of at most SHORT_STRING_CHARACTERS characters between its quotes keeps its
  text (S"<=", C"a"), since operators and keys carry the meaning; a string literal that spans lines is hashed by its content (S: and 16 hex digits), line breaks read as
  \\n;
- a string with holes whose code is read gives its quotes, that code, and the marks of its holes; its text takes no
  part, except in Python, where a string that spans lines is hashed by its content, its text and its opening quotes
  with their prefix, piece by piece.
Where a Python string begins and ends, and which marks are its fields' own, is what Python's one lexer says
(source_decoding.places_of_strings); in every other language a string is found by the quotes its masker leaves (_STRING).
The keyword tables of the families are in content_keywords, re-exported here. _normalise keeps the identifier,
operator and number rules in its loop and reads the family's rules, the tokens, the function's own name and each string
literal through helpers (_family_rules, _token_spans, _body_start, _string_token).
The tokens are joined with single spaces and hashed with blake2b (16 bytes, 32 hex digits). A record is
[name, line, lines, tokens, hash] (and "test" for a function the recognizer knows is a test), kept when the range has
at least CONTENT_MIN_LINES_FLOOR lines and CONTENT_MIN_TOKENS_FLOOR tokens.

Bounds (decision D17 of the design): a function enclosed by more than CONTENT_MAX_NESTING - 1 functions with a
measured length gets no record, so each line is normalised at most CONTENT_MAX_NESTING times (the "nesting" note
only when such a function meets min_lines); a file stops at
CONTENT_TOKEN_BUDGET normalised tokens and at MAX_CONTENT_HASHES records. The scan and the check call
function_hashes with the same ranges, so both apply the same bounds.

A change to the masking or the normalisation that changes hashes renews the golden hashes of
tests/test_content_hash.py in the same commit. Nothing else is to be stepped: a cached entry's key holds a token of this
code (derived.program_token), so the hashes an earlier normalisation made are not reused.
"""
import bisect
import fnmatch
import hashlib
import json
import re
from typing import Iterable, List, NamedTuple, Optional, Sequence, Tuple

from .content_keywords import _C_LIKE, KEYWORD_NOT_TYPE, KEYWORDS, PRIMITIVE_TYPES  # noqa: F401  (re-exported)
from .language_table import CHAR_LITERAL_FAMILIES, family_row_of_language_or_family
from .languages import language_family
from .masking_translation import readers_text
from .php_syntax import php_lower
from .python_syntax import TEXT, WHOLE
from .source_masking import _LINE_BREAK
from .r_records import (HASH_MEMBERS as _R_MEMBER_OPERATORS, HASH_TOKENS as _TOKENS_R,  # noqa: F401
                        KEYWORDS as _R_KEYWORDS, NAME as _R_NAME, RAW_HEAD as _R_RAW_HEAD)

# Deprecated, for one release (docs/COMPATIBILITY.md): it was the part of the caches' keys that stood for this
# normalisation. No key holds it any more and nothing reads it, so it is not stepped with a change
CONTENT_HASH_VERSION = 3
MAX_CONTENT_HASHES = 1000
CONTENT_MIN_LINES_FLOOR, CONTENT_MIN_TOKENS_FLOOR = 4, 20
# The default duplication.content.min_lines and min_tokens: the thresholds a scan hashes at unless it is given others
CONTENT_DEFAULT_MIN_LINES, CONTENT_DEFAULT_MIN_TOKENS = 8, 40
CONTENT_MAX_NESTING = 4            # depth 1 = not enclosed by another recorded function
CONTENT_TOKEN_BUDGET = 2_000_000   # normalised tokens per file
# The directories whose files take no part in the duplicate body check: samples, examples, benchmarks and fuzz targets
# are usually programs of their own, and documentation directories hold snippets and generated assets. Such a directory counts only at the top level of the project or as a direct child
# of a top-level directory (examples/, src/examples/; NO_PART_DEPTH), so a deeper package segment such as the Java
# package path org/springframework/samples is ordinary source; the names are compared case-sensitively, as
# cpp_symbols.is_cpp_untested_path compares the same names
NO_PART_DIRECTORIES = ("benchmark", "benchmarks", "bench", "doc", "docs", "example", "examples", "fuzz", "samples")
# How many leading directories of a project-relative path NO_PART_DIRECTORIES are looked for in
NO_PART_DEPTH = 2
# The file names (fnmatch patterns, case-sensitive) whose files take no part in any language and at any depth:
# benchmark programs named as such (absl's vlog_config_benchmark.cc), whose cases differ in their inputs alone
NO_PART_FILE_NAMES = ("*_benchmark.*", "*_bench.*", "bench_*", "*_perf.*")
# A one-line string literal of at most this many characters between its quotes (as written, escapes included) stays
# literal in the normalised body (S"<=", C"a"): operators and keys such as '<=' carry the meaning of a query; longer
# strings become the placeholder S (C), and every number N
SHORT_STRING_CHARACTERS = 3
# How far the look-ahead for name<...>( reads, in characters from the <
GENERIC_LOOKAHEAD = 256

# The families in which a single-quoted literal is a character (C), not a string (S): a subset the table names
_CHAR_FAMILIES = CHAR_LITERAL_FAMILIES
_MEMBER_OPERATORS = frozenset({".", "?.", "!!.", "->", "::"})
# The tokens the look-ahead of name<...>( reads through besides names and numbers
_GENERIC_TOKENS = frozenset({"<", ">", ",", ".", "::", "?", "[", "]", "*", "&"})
# The brackets the identifier rule tracks: True opens, False closes
_BRACKETS = {"(": True, "[": True, "{": True, ")": False, "]": False, "}": False}
# The tokens after an identifier for which _literal has more to decide than a member operator or a ( does
_CONTEXT_FOLLOWING = frozenset({"!", "<", "=", ":"})

_STRING = r"""(?:[A-Za-z@$#]{1,3})?(?:\"\"\"\s*\"\"\"|'''\s*'''|"\s*"|'\s*'|`\s*`)"""
_DIRECTIVE = r"\#[ \t]*[A-Za-z_]\w*"
_OPERATORS = r"!!\.|\.\.\.|->|::|\?\.|=>|\.\."


# The characters a string literal's prefix is made of (_STRING), and the head of a C++ raw string up to its (
_STRING_PREFIX_CHARACTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz@$#"
_CPP_RAW_HEAD = re.compile(r'(?:u8|[uUL])?R"([^\s()\\"]{0,16})\(')
# A C++ raw string, R"delimiter( ... )delimiter" with its contents blanked, and its u8, u, U and L forms
_CPP_RAW_STRING = r'(?:u8|[uUL])?R"(?P<delimiter>[^\s()\\"]{0,16})\(\s*\)(?P=delimiter)"'


def _token_pattern(number: str, identifier: str, string: str = _STRING) -> "re.Pattern":
    """One token after the blanks before it (a run of blanks is skipped in one step, not tried position by position;
    the text a pattern is run over ends in a token, so the blanks never end a match attempt): a string (s), a number
    (n), a directive (d), an identifier (i), or an operator or any other character (o)"""
    return re.compile(f"\\s*(?:(?P<s>{string})|(?P<n>{number})|(?P<d>{_DIRECTIVE})|(?P<i>{identifier})"
                      f"|(?P<o>{_OPERATORS}|\\S))")


_IDENTIFIER = r"[^\W\d]\w*"
_TOKENS = _token_pattern(r"\d\w*(?:\.\d\w*)*", _IDENTIFIER)
_TOKENS_DOLLAR = _token_pattern(r"\d\w*(?:\.\d\w*)*", r"(?:[^\W\d]|\$)[\w$]*")
_TOKENS_CPP = _token_pattern(r"\d[\w']*(?:\.\d[\w']*)*", _IDENTIFIER, f"{_CPP_RAW_STRING}|{_STRING}")
# The tokens between the strings that a language's own reader gives (_string_pieces): no string is recognized here
_TOKENS_BETWEEN_STRINGS = _token_pattern(r"\d\w*(?:\.\d\w*)*", _IDENTIFIER, "(?!)")
_PLAIN_NAME = re.compile(r"(?:[^\W\d]|\$)[\w$]*")


class HashResult(NamedTuple):
    """What function_hashes found: the records in source order, whether a bound cut them, and why functions took no
    part (None, "nesting", for a function of at least min_lines lines nested too deep, or "budget"; "budget" wins when
    both happened)"""
    records: List[list]
    truncated: bool
    skipped: Optional[str]


def _tokens_for(language: str) -> "re.Pattern":
    if language in ("javascript", "typescript", "php"):
        return _TOKENS_DOLLAR
    if language == "cpp":
        return _TOKENS_CPP
    return _TOKENS_R if language == "r" else _TOKENS


def short_name(name: str, language: Optional[str] = None) -> Optional[str]:
    """The name the function's own range spells: after the last :: or . (a destructor's ~ left out); None when that
    is no plain identifier (a C++ name a macro makes); an R name is spelled whole (print.default)"""
    if language == "r":
        return name if _R_NAME.fullmatch(name) else None
    short = name.rsplit("::", 1)[-1].rsplit(".", 1)[-1].lstrip("~")
    return short if _PLAIN_NAME.fullmatch(short) else None


def _generic_call(spans: Sequence[Tuple[str, str, int]], at: int) -> bool:
    """Whether the < at spans[at] opens a generic argument list whose matching > is directly followed by (; the
    look-ahead reads at most GENERIC_LOOKAHEAD characters and stops at any token a type argument list does not hold"""
    limit = spans[at][2] + GENERIC_LOOKAHEAD
    depth = 0
    for k in range(at, len(spans)):
        kind, text, start = spans[k]
        if start > limit:
            return False
        if text == "<":
            depth += 1
        elif text == ">":
            depth -= 1
            if depth == 0:
                return k + 1 < len(spans) and spans[k + 1][1] == "("
        elif kind not in ("i", "n") and text not in _GENERIC_TOKENS:
            return False
    return False


def _original_text(masked: str, original: Sequence[str], start: int, end: int, starts: List[int]) -> str:
    """The original text of masked[start:end]: original holds the function's original lines, whose columns match the
    masked lines' (a masked line may be longer by a blanked line break character at its end)"""
    first = bisect.bisect_right(starts, start) - 1
    last = bisect.bisect_right(starts, end) - 1
    if not (0 <= first <= last < len(original)):
        return masked[start:end]
    if first == last:
        return original[first][start - starts[first]:end - starts[first]]
    return "\n".join([original[first][start - starts[first]:]] + list(original[first + 1:last])
                     + [original[last][:end - starts[last]]])


def _string_bounds(text: str, language: str) -> Tuple[int, int]:
    """(length of the prefix and the opening quote, length of the closing quote) of a one-line string literal as the
    token pattern matched it: a C++ raw string R"x(...)x" counts its delimiter and parentheses as quotes"""
    raw = _CPP_RAW_HEAD.match(text) if language == "cpp" else _R_RAW_HEAD.match(text) if language == "r" else None
    if raw:
        return raw.end(), len(raw.group(raw.lastindex)) + 2
    prefix = len(text) - len(text.lstrip(_STRING_PREFIX_CHARACTERS))
    quote = 3 if text[prefix:prefix + 3] in ('"""', "'''") else 1
    return prefix + quote, quote


def _normalise(masked: str, original: Sequence[str], name: str, language: str,
               pieces: Optional[Sequence[Tuple[int, int, str]]] = None) -> List[str]:
    """The normalised tokens of one function's masked text (its masked lines joined with \n); original holds its
    original lines (multi-line literals are hashed from them), pieces the places of its strings where the language's
    own reader gives them (_string_pieces, at the offsets of masked)"""
    family, keywords, php, chars, members = _family_rules(language)
    spans = _token_spans(masked, language, pieces)
    short = short_name(name, language)
    out: List[str] = []
    append = out.append
    starts: List[int] = []
    numbers: dict = {}
    stack: List[str] = []
    previous = ""
    count = len(spans)
    for k in range(_body_start(spans, short), count):
        kind, text, start = spans[k]
        if kind == "o":
            append(text)
            opening = _BRACKETS.get(text)
            if opening is not None:
                if opening:
                    stack.append(text)
                elif stack:
                    stack.pop()
        elif kind == "i":
            word = php_lower(text) if php else text  # PHP's keywords in any case of their ASCII letters
            if word in keywords:
                append(word)
            elif text == short and previous not in members:
                append("$F")
            else:
                following = spans[k + 1][1] if k + 1 < count else ""
                if previous in members or following == "(" or (
                        following in _CONTEXT_FOLLOWING and _literal(spans, k, previous, following, stack, family)):
                    append(text)
                else:
                    number = numbers.get(text)
                    if number is None:
                        number = numbers[text] = f"${len(numbers) + 1}"
                    append(number)
        elif kind == "s":
            append(_string_token(text, start, masked, original, language, chars, starts))
        elif kind == "n":
            append("N")
        elif kind == "m":
            append(text)
        elif kind == "t":
            append(_content_token(text, start, masked, original, starts))
        else:
            append("#" + text[1:].strip())
        previous = text
    return out


def _family_rules(language: str) -> tuple:
    """What the normalisation reads from the family of a language: (the family, its keywords, whether its names fold
    case (PHP), whether a single-quoted literal is a character, its member operators)"""
    family = language_family(language)
    return (family, KEYWORDS.get(family, frozenset()), family == "php", family in _CHAR_FAMILIES,
            _R_MEMBER_OPERATORS if family == "r" else _MEMBER_OPERATORS)


def _token_spans(masked: str, language: str,
                 pieces: Optional[Sequence[Tuple[int, int, str]]] = None) -> List[Tuple[str, str, int]]:
    """The tokens of a function's masked text, each as (kind, text, offset): a string (s), a number (n), a directive
    (d), an identifier (i), or an operator or any other character (o), see _token_pattern. With pieces, the places of
    the strings its language's own reader gives, the strings are those, and beside them stand the text of a string
    with fields (t) and the marks of such a string (m, whose text is the piece's token)"""
    if pieces is None:
        return _spans_between(_tokens_for(language), masked, 0, len(masked))
    spans, at = [], 0
    for start, end, token in pieces:
        text = masked[start:end]
        if token == WHOLE and text.isspace():
            continue  # a docstring, blanked since
        spans += _spans_between(_TOKENS_BETWEEN_STRINGS, masked, at, start)
        spans.append(("s", text, start) if token == WHOLE else ("t", text, start) if token == TEXT
                     else ("m", token, start))
        at = end
    return spans + _spans_between(_TOKENS_BETWEEN_STRINGS, masked, at, len(masked))


def _spans_between(pattern: "re.Pattern", masked: str, start: int, end: int) -> List[Tuple[str, str, int]]:
    """The tokens pattern reads in masked[start:end], as _token_spans gives them; the blanks at its end are left out
    first, so that they never end a match attempt (_token_pattern)"""
    spans = []
    for match in pattern.finditer(masked, start, start + len(masked[start:end].rstrip())):
        kind = match.lastgroup
        if kind == "w":
            break
        text = match.group(kind)
        spans.append((kind, text, match.end() - len(text)))
    return spans


def _body_start(spans: Sequence[Tuple[str, str, int]], short: Optional[str]) -> int:
    """The index of the token after the function's own name, which is dropped with everything before it on its
    range; 0 when the range does not spell the name"""
    if short is not None:
        for k, (kind, text, _) in enumerate(spans):
            if text == short and kind == "i":
                return k + 1
    return 0


def _string_token(text: str, start: int, masked: str, original: Sequence[str], language: str, chars: bool,
                  starts: List[int]) -> str:
    """The normalised token of the string literal text at masked[start:]: a literal that spans lines is hashed by its
    original content (S: and 16 hex digits); a one-line literal becomes S, or C for a single-quoted literal where
    chars says that one is a character, followed by its original text when at most SHORT_STRING_CHARACTERS characters
    stand between its quotes. starts is the memo of the line starts of masked, filled here on first need"""
    if "\n" in text:
        return _content_token(text, start, masked, original, starts)
    head, tail = _string_bounds(text, language)
    kind = "C" if chars and text[head - 1:head] == "'" else "S"
    if len(text) - head - tail > SHORT_STRING_CHARACTERS:
        return kind
    if not starts:
        starts.extend([0] + [match.end() for match in re.finditer("\n", masked)])
    content = _original_text(masked, original, start + head, start + len(text) - tail, starts)
    return kind + json.dumps(content, ensure_ascii=False)


def _content_token(text: str, start: int, masked: str, original: Sequence[str], starts: List[int]) -> str:
    """The token of the text of a string that is compared by its content, text at masked[start:]: S: and 16 hex digits
    of its original; starts as in _string_token"""
    if not starts:
        starts.extend([0] + [match.end() for match in re.finditer("\n", masked)])
    # original holds lines split at \r\n, \r and \n, which _original_text joins with \n
    literal = _original_text(masked, original, start, start + len(text), starts)
    return "S:" + hashlib.blake2b(literal.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


def _literal(spans, k: int, previous: str, following: str, stack: List[str], family: Optional[str]) -> bool:
    """Whether the identifier at spans[k] stays literal (the identifier rule of the design), for a following token of
    _CONTEXT_FOLLOWING: its only caller, _normalise, has kept an identifier after a member operator of the family, or
    before a (, literal before it asks"""
    count = len(spans)
    if family == "rust" and following == "!" and k + 2 < count and spans[k + 2][1] in ("(", "[", "{"):
        return True
    if following == "<" and _generic_call(spans, k + 1):
        return True
    innermost = stack[-1] if stack else ""
    if following == "=" and previous in ("(", ",") and innermost == "(":
        return not (k + 2 < count and spans[k + 2][1] == "=" and spans[k + 2][2] == spans[k + 1][2] + 1)
    if following == ":" and previous in ("{", ",") and innermost == "{":
        # not Go's := (a short variable declaration)
        return not (k + 2 < count and spans[k + 2][1] == "=" and spans[k + 2][2] == spans[k + 1][2] + 1)
    return False


def normalised_tokens(code: str, language: str, name: str, path: Optional[str] = None) -> List[str]:
    """The normalised tokens of code taken as the whole range of the function name (for tests and diagnostics)"""
    return _normalise("\n".join(_masked_lines(code, language, path)), _original_lines(code, language), name, language,
                      _string_pieces(code, language))


def _original_lines(code: str, language: str) -> List[str]:
    """The lines the literals of the masked lines are read from, split as _masked_lines splits: the source as the
    readers of the language read it at the masked text's offsets (masking_translation.readers_text: for Java with its
    Unicode escapes translated, the look at repair/rf2, HIGH-2), the source itself for every other language"""
    return _LINE_BREAK.split(readers_text(code, language))


def _masked_lines(code: str, language: str, path: Optional[str] = None) -> List[str]:
    """The masked code split into lines at \\r\\n, \\r and \\n, without the line breaks (source_decoding.masked_code:
    Python's by python_syntax, the code of its fields kept; R's through mask_r_path, a document in its R chunks);
    path names the file to a cut its masker says"""
    from .source_decoding import masked_code  # the one choice of a masker by language
    return _LINE_BREAK.split(masked_code(code, language, path))


def _string_pieces(code: str, language: str) -> Optional[List[Tuple[int, int, str]]]:
    """Where the strings of code stand, for a language whose own reader says it (source_decoding.places_of_strings, Python's
    one lexer), at the offsets of its masked lines joined with \\n, where a \\r\\n is one character; None for every
    other language"""
    from .source_decoding import places_of_strings  # as masked_code, the one choice by language
    pieces = places_of_strings(code, language)
    if not pieces or "\r\n" not in code:
        return pieces
    pairs = [found.start() for found in re.finditer("\r\n", code)]
    return [(start - bisect.bisect_left(pairs, start), end - bisect.bisect_left(pairs, end), token)
            for start, end, token in pieces]


class _PiecesByLine:
    """The pieces of a file's strings (_string_pieces; None where the language gives none), asked for the lines of one
    function: masked are the file's masked lines"""

    def __init__(self, pieces: Optional[List[Tuple[int, int, str]]], masked: Sequence[str]):
        self.pieces = pieces
        self.opens = [piece[0] for piece in pieces or ()]
        self.lines = [0]
        for text in masked if pieces else ():
            self.lines.append(self.lines[-1] + len(text) + 1)

    def within(self, line: int, end: int) -> Optional[List[Tuple[int, int, str]]]:
        """The pieces that open in the lines line to end (1-based), at the offsets of those lines joined with \\n"""
        if not self.pieces:
            return self.pieces
        last = len(self.lines) - 1
        base = self.lines[min(line - 1, last)]
        first, after = (bisect.bisect_left(self.opens, at) for at in (base, self.lines[min(end, last)]))
        return [(start - base, stop - base, token) for start, stop, token in self.pieces[first:after]]


def _blank_docstrings(masked: List[str], original: List[str], spans: Iterable[Tuple[int, int, int, int]]) -> None:
    """Blank each docstring span (ast lines and UTF-8 byte columns, converted to characters through the original
    line) in the masked lines"""
    def column(line: int, offset: int) -> int:
        text = original[line - 1] if 0 < line <= len(original) else ""
        return len(text.encode("utf-8", "surrogatepass")[:offset].decode("utf-8", "ignore"))

    for start_line, start_col, end_line, end_col in spans:
        if not (0 < start_line <= end_line <= len(masked)):
            continue
        first, last = column(start_line, start_col), column(end_line, end_col)
        for line in range(start_line, end_line + 1):
            text = masked[line - 1]
            begin = first if line == start_line else 0
            end = last if line == end_line else len(text)
            masked[line - 1] = text[:begin] + " " * max(0, end - begin) + text[end:]


def python_ranges(tree) -> Tuple[List[Tuple[str, int, int]], List[Tuple[int, int, int, int]]]:
    """The range of every def and async def of a parsed module, (name, def line, lines), and the docstring span of
    every function with one, (line, column, end line, end column) as ast gives them (UTF-8 byte columns,
    function_hashes converts them), both sorted by (line, column); one walk of the tree"""
    import ast
    return python_function_ranges(node for node in ast.walk(tree)
                                  if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))


def python_function_ranges(nodes) -> Tuple[List[Tuple[str, int, int]], List[Tuple[int, int, int, int]]]:
    """python_ranges of the given def and async def nodes, for a caller that has walked the tree already
    (scanner.parse_python_source)"""
    import ast
    functions, docstrings = [], []
    for node in nodes:
        end = getattr(node, "end_lineno", None) or node.lineno
        functions.append((node.lineno, node.col_offset, node.name, end - node.lineno + 1))
        body = node.body[0] if node.body else None
        if (isinstance(body, ast.Expr) and isinstance(body.value, ast.Constant)
                and isinstance(body.value.value, str) and getattr(body, "end_lineno", None) is not None):
            docstrings.append((body.lineno, body.col_offset, body.end_lineno, body.end_col_offset))
    functions.sort(key=lambda item: (item[0], item[1]))
    docstrings.sort()
    return [(name, line, lines) for line, _, name, lines in functions], docstrings


def takes_no_part(path: str, generated: Optional[bool], vendored: Optional[bool]) -> bool:
    """Whether a file's functions take no part in the duplicate body check: generated files, vendored C++ files,
    declaration files (.d.ts, .pyi) and files below one of NO_PART_DIRECTORIES when it is a top-level directory of the
    project or a direct child of one (NO_PART_DEPTH), and files whose name matches one of NO_PART_FILE_NAMES"""
    if generated or vendored:
        return True
    from .checkers.base import is_declaration_file
    if is_declaration_file(path):
        return True
    parts = [part for part in str(path).replace("\\", "/").split("/") if part not in ("", ".")]
    if parts and any(fnmatch.fnmatchcase(parts[-1], pattern) for pattern in NO_PART_FILE_NAMES):
        return True
    return any(part in NO_PART_DIRECTORIES for part in parts[:-1][:NO_PART_DEPTH])


def is_test_code(path: str, language: Optional[str], imports: Iterable[str] = (), test_heads: int = 0) -> bool:
    """Whether a file is test code by what the file itself says, the rule the duplicate body check applies to the
    checked file and the scan records for every file as test_code: the path rule (checkers.base.is_test_path), and for
    a family whose row says test_code_by_content (C++) the family's own content rule, _test_code_by_content_<family>
    (C++'s: a test head, or an include of a test framework). The project-level predicates (Composer autoload-dev, C#
    test projects, Swift test modules) need the scan results and are not part of it"""
    from .checkers.base import is_test_path
    if is_test_path(path):
        return True
    row = family_row_of_language_or_family(language)
    if row is None or not row.test_code_by_content:
        return False
    return globals()[f"_test_code_by_content_{row.name}"](path, imports, test_heads)


def _test_code_by_content_cpp(path: str, imports: Iterable[str], test_heads: int) -> bool:
    """C++'s rule of test code by content (content_hash.is_test_code finds it by the family's name, for a family whose
    row says test_code_by_content): cpp_symbols.is_cpp_test_file over the test heads and the include paths as the
    scan records them, local:x or system:x, which also applies C++'s path rule"""
    from .cpp_symbols import is_cpp_test_file
    return is_cpp_test_file(path, {"test_macros": test_heads, "imports": list(imports or ())})


def function_hashes(code: str, language: str, ranges: Iterable[Tuple[str, int, int]],
                    docstring_spans: Iterable[Tuple[int, int, int, int]] = (), tests: frozenset = frozenset(),
                    masked: Optional[str] = None,
                    min_lines: int = CONTENT_MIN_LINES_FLOOR, min_tokens: int = CONTENT_MIN_TOKENS_FLOOR,
                    path: Optional[str] = None) -> HashResult:
    """The records of the functions of one file: ranges are (name, first line, lines) of every function with a
    measured length, docstring_spans the Python docstrings (python_ranges), tests the (name, line) pairs of the
    functions the recognizer knows are tests; masked, when given, is the text _masked_lines gives (the scan hands it
    over), path names the file (an R document is masked in its R chunks; the cut of Python code its masker cannot
    lex names it); a function shorter than min_lines is not normalised and one with fewer than min_tokens tokens gets
    no record (both raised to their floors, CONTENT_MIN_*_FLOOR)"""
    min_lines = max(CONTENT_MIN_LINES_FLOOR, int(min_lines))
    min_tokens = max(CONTENT_MIN_TOKENS_FLOOR, int(min_tokens))
    ordered = sorted(ranges, key=lambda item: (item[1], -item[2]))
    if not ordered:
        return HashResult([], False, None)
    masked = _LINE_BREAK.split(masked) if masked is not None else _masked_lines(code, language, path)
    original = _original_lines(code, language)
    pieces = _PiecesByLine(_string_pieces(code, language), masked)
    if docstring_spans:
        _blank_docstrings(masked, original, docstring_spans)
    records: List[list] = []
    truncated, skipped = False, None
    budget, spent = CONTENT_TOKEN_BUDGET, 0
    ends: List[int] = []
    for name, line, lines in ordered:
        end = line + lines - 1
        while ends and ends[-1] < end:
            ends.pop()
        ends.append(end)
        if len(ends) > CONTENT_MAX_NESTING:
            if lines >= min_lines and line >= 1:
                skipped = skipped or "nesting"
            continue
        if lines < min_lines or line < 1:
            continue
        tokens = _normalise("\n".join(masked[line - 1:end]), original[line - 1:end], name, language,
                            pieces.within(line, end))
        if spent + len(tokens) > budget:
            truncated, skipped = True, "budget"
            break
        spent += len(tokens)
        if len(tokens) < min_tokens:
            continue
        if len(records) >= MAX_CONTENT_HASHES:
            truncated = True
            break
        digest = hashlib.blake2b(" ".join(tokens).encode("utf-8", "surrogatepass"), digest_size=16).hexdigest()
        record = [name, line, lines, len(tokens), digest]
        if (name, line) in tests:
            record.append("test")
        records.append(record)
    return HashResult(records, truncated, skipped)
