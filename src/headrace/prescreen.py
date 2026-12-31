"""The pre-screen of Python parsing: the linear measures that tell, before any parse, whether a source holds a long
dotted import name, a heavy import statement or a heavy import file, so that parse_isolation can reject it as too
complex or hand it to a trial parse."""
import math
import re
from bisect import bisect_left, bisect_right
from typing import List, Sequence, Tuple

# The numbers of the rule live in budgets, the one place of the weight of a name, which every language's recognizers
# read too (repair line R-E, ruling 5); their reasons are given here, where the rule was measured
from .budgets import BYTES_PER_CHAR as _BYTES_PER_CHAR, DOTTED_SEGMENTS, HEAVY_FILE_BUDGET, HEAVY_NAME_BUDGET  # noqa: F401
# Where Python's strings and their text begin and end is read by Python's one lexer (design K13, line L1, ruling 5)
from .python_syntax import lex


# A name below the dot threshold can still be heavy: parsing a dotted name creates a new string for every prefix level,
# freed only when parsing ends, for a total of at most dots × name characters (in practice about half of that). Estimate
# the memory this name takes in the worst case and reject it outright when the estimate is at least the budget (a
# definitive result: it depends only on this constant, not on machine state or limit settings). A trial parse does not
# help: after the subprocess "succeeds", this process still has to parse the source again to get a syntax tree.
# Each character counts as _BYTES_PER_CHAR bytes (when a name contains a supplementary-plane character the whole string
# is stored at 4 bytes per character, plus a UTF-8 cache of up to 4 bytes; measured at most 8 bytes per character, 16
# taken to be conservative), and a non-ASCII character counts as _NFKC_EXPANSION characters, its worst-case NFKC
# expansion (a character allowed in identifiers expands to at most 4, e.g. U+FDF7).
# Why the budget is 1 MB: from 3.13 on, the parser permanently interns the identifiers it parses (including every prefix
# level of a dotted name) in the process, and freeing the syntax tree does not reclaim them (0 after freeing on
# 3.10–3.12); names within the budget are parsed in this process, with interning linear in the estimate, measured at
# about 1/30 (ASCII) to 1/7.4 (non-ASCII: stored at 4 bytes plus the UTF-8 cache) of it, so a single name parsed in this
# process leaves at most about budget / 7.4 ≈ 140 KB behind, and a long-running server that repeatedly checks files with
# different such names accumulates a bounded amount; names at or above the budget are never parsed in this process.
# Import names in real code are only a few dozen characters: the largest estimate across the standard library and
# site-packages (2561 files on 3.12, 1747 on 3.13) is 5.6 KB, and even a budget lowered to 256 KB never triggers
_NFKC_EXPANSION = 4
# The combined estimate of all dotted import names in the whole file is budgeted too: the per-name budget covers one
# name only, and a file under 1 MB stuffed with a few thousand distinct names, each estimated just under 1 MB, would
# have every one parsed in this process, leaving over a hundred MB permanently behind for a single file on 3.13. A
# combined estimate of at least HEAVY_FILE_BUDGET rejects the whole file outright (a definitive result); the worst-case
# interning measured on 3.13 when parsing one file in this process is about 3.1 MB (non-ASCII) / 0.9 MB (ASCII),
# already below what the interpreter interns for an ordinary 0.5–1 MB file itself (an object header of about 50 bytes
# per identifier, about 10 times the file size).
# The total is accumulated as a stream without storing names: when a statement's dot count and length are both small it
# counts as dots × statement length × bytes per character (an upper bound); in a chunked scan, sampled names count at
# their actual estimate and unsampled short names (shorter than one stride) count as stride × expansion factor × their
# dots (an upper bound), so splitting into many short names does not get around it.
# The total for a file of real code is small: the largest exact total across the standard library + site-packages
# (2561 files on 3.12, 1747 on 3.13) is 66 KB, and the largest pre-screening upper bound from per-statement scanning of
# real files is about 485 KB (largest exact total about 70 KB, pandas/core/frame.py), a margin of ≥ 34 times against
# the 16 MB budget
# Verdicts of the import-name scan: too long and too heavy are both definitive rejections; too long takes precedence
# (the reasons differ)
_NAME_OK, _NAME_HEAVY, _NAME_LONG = 0, 1, 2
# Quadratic memory arises only from dotted names in import statements (including backslash line continuation). Deep
# chains in expressions (attributes, subscripts, calls, binary operations) are bounded by the recursion depth when
# parsed in this process: they quickly raise RecursionError with bounded memory (a peak of about 100 MB for inputs
# within 1 MB), so only import statements are examined: import / from at the start of a line (after indentation) or
# after a semicolon or colon, counting the dots of each single name in that statement.
# Keywords are located with str.find (substring search implemented in C); a regex scanning position by position takes
# several hundred milliseconds on source of a few dozen MB
_IMPORT_KEYWORDS = ("import", "from")
_AFTER_KEYWORD = frozenset(" \t\f\\.")
_STATEMENT_BOUNDARY = frozenset("\n\r;:")
_INLINE_SPACE = frozenset(" \t\f")
# An import statement ends at ; or # (import statements contain no strings, so # is always a comment), otherwise at
# the end of the logical line.
# Line endings match the CPython tokenizer: \n, \r\n, \r (form feeds and the like are inline whitespace, so lines must
# not be split at str.splitlines boundaries); a line ending right after a backslash is a continuation (when the
# backslash is followed by \r\n, the \n in it is part of the continuation too)
_IMPORT_END = re.compile(r"[;#]|(?<!\\)\r|(?<![\\\r])\n")
# Names in an import statement are separated only by commas and parentheses (all ASCII, never part of a name). There is
# no split at as or import: the alias after as and the names after import in a from statement carry no dots, so the
# count is the same either way; splitting at word boundaries (\b) could even be bypassed with Unicode, because when a
# character that belongs to identifiers but does not count as \w (combining marks, U+00B7, U+203F, etc.) sits right
# before as / import, the word boundary falls in the middle of the name.
# The leading dots of a relative import stay with the name after from.
# The scan is streaming: each chunk is turned into one byte per character (parentheses become commas, non-ASCII
# characters become ?), a name is the stretch between two commas, and its bytes, dots and ? marks are counted; names
# are looked up only at evenly spaced sample points, without building a list of substrings
_SCAN_CHUNK = 64 * 1024
_SEPARATORS_AS_COMMA = bytes.maketrans(b"()", b",,")


# A multi-line triple-quoted string (a docstring and the like) is text: an import line inside it is not an import
# statement and is left out of the count. _string_spans asks Python's one lexer (python_syntax, the grammar of Python
# 3.14 on every interpreter) where the strings and their text are, the text of an f-string or t-string around its
# fields included, and it runs only when the plain count would reject the file. It reports only regions it is sure
# of: up to the first construct the lexer cannot lex (a string or a field left open, or another of the failures its
# docstring lists), everything after which counts as usual (a verdict only stricter, so no cut is said)
_LEX_LINE_END = re.compile(r"[\r\n]")
# The pieces of the small lexer the pre-screen had of its own before line L1 of design K13, read by nothing since:
# kept where parse_isolation re-exports them (tests/test_split_d.py), so that no name disappears from its place
_LEX_CODE = re.compile(r"[#'\"]")
_LEX_STRING_END = {
    ("'", False): re.compile(r"[\\'\r\n]"),
    ('"', False): re.compile(r'[\\"\r\n]'),
    ("'", True): re.compile(r"\\|'''"),
    ('"', True): re.compile(r'\\|"""'),
}
_TEMPLATE_PREFIX = frozenset("fFtT")


def _starts_statement(source: str, pos: int) -> bool:
    """What precedes the keyword at pos (skipping inline whitespace) is the start of the file, a newline, a semicolon or a colon"""
    i = pos - 1
    while i >= 0 and source[i] in _INLINE_SPACE:
        i -= 1
    return i < 0 or source[i] in _STATEMENT_BOUNDARY


def _expansion(source: str) -> int:
    """How many characters one character can expand to at most: pure ASCII source does not expand (isascii is constant-time in CPython)"""
    return 1 if source.isascii() else _NFKC_EXPANSION


def _measure_file(source: str) -> Tuple[int, int, int]:
    """Names in all import statements (see _measure_names): the verdict, the estimated bytes of the heaviest name, and
    the combined estimate of all names (an upper bound).
    The verdict is _NAME_LONG if any name is too long (takes precedence: a definitive rejection, no trial parse needed);
    _NAME_HEAVY if any name is at least HEAVY_NAME_BUDGET or the total is at least HEAVY_FILE_BUDGET; otherwise
    _NAME_OK. Return early when the whole file's dots are below the threshold and no name can possibly be too heavy
    (small files: the dots × length upper bound covers the total as well). Linear: each import statement is scanned
    once, and an import/from appearing later in the same statement is not scanned again. When this count rejects the
    file, it is counted once more without the import lines inside multi-line triple-quoted strings (see _string_spans)"""
    dots = source.count(".")
    if dots == 0:
        return _NAME_OK, 0, 0
    bound = dots * len(source) * _expansion(source) * _BYTES_PER_CHAR
    if dots < DOTTED_SEGMENTS and bound < HEAVY_NAME_BUDGET:
        return _NAME_OK, 0, bound
    measured = _measure_statements(source, ())
    if measured[0] == _NAME_OK or ('"""' not in source and "'''" not in source):
        return measured
    # The plain count rejects the file: leave out the import lines inside multi-line triple-quoted strings
    spans = _string_spans(source)
    return _measure_statements(source, spans) if spans else measured


def _measure_statements(source: str, spans: Sequence[Tuple[int, int]]) -> Tuple[int, int, int]:
    """The import statements of the whole file outside spans (sorted, non-overlapping (start, end) regions of string
    content, see _string_spans): the verdict, the heaviest name and the total, as for _measure_file"""
    starts = [start for start, _ in spans]
    verdict, heaviest, total = _NAME_OK, 0, 0
    size = len(source)
    for keyword in _IMPORT_KEYWORDS:
        scanned_until = -1
        pos = source.find(keyword)
        while pos >= 0:
            index = bisect_right(starts, pos) - 1
            if index >= 0 and pos < spans[index][1]:      # inside a string: text, not a statement
                pos = source.find(keyword, spans[index][1])
                continue
            after = pos + len(keyword)
            if (pos >= scanned_until and after < size and source[after] in _AFTER_KEYWORD
                    and _starts_statement(source, pos)):
                found = _IMPORT_END.search(source, after)
                scanned_until = size if found is None else found.start()
                names, estimate, part = _measure_names(source, after, scanned_until)
                if names == _NAME_LONG:
                    return _NAME_LONG, heaviest, total
                verdict, heaviest, total = max(verdict, names), max(heaviest, estimate), total + part
            pos = source.find(keyword, after)
    if total >= HEAVY_FILE_BUDGET:
        verdict = max(verdict, _NAME_HEAVY)
    return verdict, heaviest, total


def _string_spans(source: str) -> List[Tuple[int, int]]:
    """The text of each multi-line triple-quoted string, as (start, end) offsets in order: each piece of its text
    outside its fields (an f-string's or t-string's text around them too), as Python's one lexer reads it
    (python_syntax.lex), up to the first construct it cannot lex. A string is multi-line when a line ending stands
    between its opening and its closing quotes. Linear: one reading of the lexer, one search of the line endings, and
    one binary search for each piece"""
    lexed = lex(source)
    endings = [found.start() for found in _LEX_LINE_END.finditer(source)]
    spans: List[Tuple[int, int]] = []
    for start, end, owner in lexed.blank:
        if owner < 0:
            continue                             # a comment
        _, body, close, triple, _ = lexed.strings[owner]
        if triple and close is not None and bisect_left(endings, body) < bisect_left(endings, close):
            spans.append((start, end))
    return spans


def _measure_imports(source: str) -> Tuple[int, int]:
    """The verdict and the estimated bytes of the heaviest name (see _measure_file)"""
    return _measure_file(source)[:2]


def _scan_imports(source: str) -> int:
    """The verdict for the names in all import statements (_NAME_OK, _NAME_HEAVY or _NAME_LONG)"""
    return _measure_imports(source)[0]


def _has_long_import(source: str) -> bool:
    """Whether any single name in an import statement (including backslash line continuation; the leading dots of a relative import count toward the name) has at least DOTTED_SEGMENTS dots"""
    return _scan_imports(source) == _NAME_LONG


def _scan_names(source: str, start: int, end: int) -> int:
    """The verdict for the names in one import statement (see _measure_names)"""
    return _measure_names(source, start, end)[0]


def _measure_names(source: str, start: int, end: int) -> Tuple[int, int, int]:
    """Names in source[start:end] (the part of one import statement after its keyword): return the verdict, the
    estimated bytes of the heaviest name, and the combined estimate of all names in this statement (an upper bound).
    The verdict is _NAME_LONG if a name has at least DOTTED_SEGMENTS dots; otherwise _NAME_HEAVY if a name's worst-case
    estimate (dots × characters × bytes per character, with non-ASCII characters counted at the expansion factor) is at
    least HEAVY_NAME_BUDGET; otherwise _NAME_OK (whether the total exceeds the file budget is decided by _measure_file).
    Return early when the whole statement has too few dots and too little length (true of the vast majority of import
    statements), counting the total at the dots × statement length upper bound; otherwise the names are measured one
    by one as a stream (_measure_stream)"""
    expansion = _expansion(source)
    statement_dots = source.count(".", start, end)
    if statement_dots == 0:
        return _NAME_OK, 0, 0
    bound = statement_dots * (end - start) * expansion * _BYTES_PER_CHAR
    if statement_dots < DOTTED_SEGMENTS and bound < HEAVY_NAME_BUDGET:
        return _NAME_OK, 0, bound
    return _measure_stream(source, start, end, statement_dots, expansion)


def _chunk_marks(source: str, begin: int, end: int) -> bytes:
    """source[begin:end] as one byte per character, through encode and translate (implemented in C): parentheses become
    commas and non-ASCII characters ?; any ? in the source is replaced first, though import statements never contain
    one"""
    return source[begin:end].replace("?", "a").encode("ascii", "replace").translate(_SEPARATORS_AS_COMMA)


def _measure_stream(source: str, start: int, end: int, statement_dots: int, expansion: int) -> Tuple[int, int, int]:
    """_measure_names for a statement of many dots or great length: the streaming scan described above _SCAN_CHUNK, each
    chunk made one byte per character by _chunk_marks. Names are looked up only at evenly spaced sample points: a long
    enough name always covers one, and a name shorter than one stride cannot exceed the limits (the stride is derived
    from the threshold and the budget); a name spanning chunks keeps accumulating. Sampled names count toward the total
    at their actual estimate, unsampled ones at the stride × expansion factor × their dots upper bound. Extra memory
    depends only on the chunk size; time is linear"""
    threshold, budget, bytes_per_char = DOTTED_SEGMENTS, HEAVY_NAME_BUDGET, _BYTES_PER_CHAR
    stride = max(1, min(threshold, math.isqrt(budget // (expansion * bytes_per_char))))
    verdict, heaviest = _NAME_OK, 0
    total = counted = 0              # sum of the estimates of names already counted in the total, and the sum of their dots
    chars = dots = wide = 0          # name left unfinished at the end of the previous chunk: characters, dots, non-ASCII characters
    for begin in range(start, end, _SCAN_CHUNK):
        marks = _chunk_marks(source, begin, min(begin + _SCAN_CHUNK, end))
        size = len(marks)
        pos = 0
        while pos < size:
            name_start = marks.rfind(b",", 0, pos) + 1
            name_end = marks.find(b",", pos)
            if name_end < 0:
                name_end = size
            name_chars = name_end - name_start
            name_dots = marks.count(b".", name_start, name_end)
            name_wide = marks.count(b"?", name_start, name_end)
            if name_start == 0:          # continues the name from the end of the previous chunk
                name_chars += chars
                name_dots += dots
                name_wide += wide
            if name_dots >= threshold:
                return _NAME_LONG, heaviest, total
            estimate = name_dots * (name_chars + name_wide * (expansion - 1)) * bytes_per_char
            if estimate >= budget:
                verdict, heaviest = _NAME_HEAVY, max(heaviest, estimate)
            if name_end == size:         # the name continues into the next chunk
                chars, dots, wide = name_chars, name_dots, name_wide
                break
            total, counted = total + estimate, counted + name_dots
            pos = (name_end // stride + 1) * stride
        else:
            # Sample points used up: the part after the last comma, shorter than one stride, carries over to the next chunk
            name_start = marks.rfind(b",") + 1
            chars, dots, wide = size - name_start, marks.count(b".", name_start), marks.count(b"?", name_start)
    # The name at the end of the statement (accumulated in chars, dots, wide) counts at its actual estimate; for
    # unsampled short names only the dot count is known, so they count at the upper bound
    total += dots * (chars + wide * (expansion - 1)) * bytes_per_char
    total += (statement_dots - counted - dots) * stride * expansion * bytes_per_char
    return verdict, heaviest, total
