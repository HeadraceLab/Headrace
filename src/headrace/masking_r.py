"""
R masking - blanks the comments and the contents of the string literals of R code, keeping offsets and line breaks,
and reads the R chunks of R Markdown and Quarto documents

The script form (mask_r) reads the whole text as R: a # comment runs to the end of its line (roxygen #' included);
"..." and '...' span lines and take backslash escapes; raw strings r"(...)", R'[...]', r"--{...}--" (R >= 4.0) close
with their own bracket and dashes, and the r or R opens one only when no identifier character (letter, digit, ., _)
comes before it; a backtick name and a one-line %...% operator are tokens whose text is kept (their quotes and # are
no literal or comment), a % with no second % on its line is an operator of its own; a lone CR is a line break, read
as \\n one character for one. An unclosed construct runs to the end of its range.

The document form (mask_r_document, and mask_r_path for a .Rmd, .rmd or .qmd path) reads only the R chunks
(r_chunks: knitr's fence state machine); every chunk is masked on its own with fresh state, so an unclosed string
ends at its fence, and everything outside the chunks is blanked in place, so offsets and lines stay the file's own.

Linear overall; it imports nothing from Headrace but masking_lexicon and, for is_r_document, the leaf languages.
"""
import itertools
import re
from typing import FrozenSet, Iterator, List, Optional, Sequence, Tuple

from .languages import is_r_document
from .masking_lexicon import _blank, _quoted_end

_LONE_CR = re.compile(r"\r(?!\n)")
# The openings the script form acts on: a raw string (its quote, dashes and opening bracket), a comment, a quote, a
# backtick name, a %
_OPENING = re.compile(r"""(?<![\w.])[rR](["'])(-*)([(\[{])|[#"'`%]""")
_CLOSING_BRACKET = {"(": ")", "[": "]", "{": "}"}
_PERCENT_STOP = re.compile(r"[%\n]")

# knitr's fences: a line of [\t >]* then three or more backticks or tildes; the info string of an R chunk is
# knitr's opener {engine options} with engine r or R
_FENCE = re.compile(r"([\t >]*)(`{3,}|~{3,})(.*)")
# The opener's options start at a blank or a comma (` *[ ,].*` split a run of blanks between two repetitions,
# quadratic on a long fence line: finding 17-12)
_OPENER = re.compile(r"\s*\{([a-zA-Z0-9_]+)([ ,].*)?\}\s*$")
_EVAL_OFF_HEADER = re.compile(r"\beval\s*=\s*(?:FALSE|F)\b")
_ENGINE_HEADER = re.compile(r"""\bengine\s*=\s*["']?([A-Za-z0-9_.]+)""")
_CHUNK_OPTION = re.compile(r"[\t >]*#\|")
_EVAL_OFF_OPTION = re.compile(r"[\t >]*#\|\s*eval\s*:\s*false\b")
# A noweb reference on its own line (knitr reads one only so), blanked before lexing so it never reads as <<-
_NOWEB = re.compile(r"[\t >]*<<[^\n]*>>[ \t]*$")
_PREFIX_RUN = re.compile(r"[\t >]*")


def _segment(code: str, base: int, comments: Optional[List[Tuple[int, int]]],
             unclosed: Optional[List[int]] = None) -> str:
    """The script form of one range of text (base: its offset in the file, for the comment offsets); the offset of
    each string, backtick name or raw string that does not close is appended to unclosed when it is a list"""
    n = len(code)
    out: List[str] = []
    last = i = 0
    while i < n:
        match = _OPENING.search(code, i)
        if match is None:
            break
        k, token = match.start(), match.group()
        if token == "#":
            j = code.find("\n", k)
            j = n if j == -1 else j
            out.append(code[last:k])
            out.append(_blank(code[k:j]))
            if comments is not None:
                comments.append((base + k, base + j))
            last = i = j
        elif token in ('"', "'"):
            j = _quoted_end(code, k + 1, token, True)
            _note_unclosed(unclosed, base + k, j >= n)
            out.append(code[last:k + 1])
            out.append(_blank(code[k + 1:j]))
            last = j
            i = min(j + 1, n)
        elif token == "`":
            j = _quoted_end(code, k + 1, "`", True)
            _note_unclosed(unclosed, base + k, j >= n)
            i = min(j + 1, n)  # A name: its text is kept
        elif token == "%":
            stop = _PERCENT_STOP.search(code, k + 1)
            i = stop.end() if stop is not None and stop.group() == "%" else k + 1
        else:  # A raw string: it closes with the closing bracket, the same dashes and the same quote
            quote, dashes, bracket = match.group(1), match.group(2), match.group(3)
            body = match.end()
            closing = _CLOSING_BRACKET[bracket] + dashes + quote
            j = code.find(closing, body)
            _note_unclosed(unclosed, base + k, j == -1)
            j = n if j == -1 else j
            out.append(code[last:body])
            out.append(_blank(code[body:j]))
            last = j
            i = min(j + len(closing), n)
    out.append(code[last:])
    return "".join(out)


def _note_unclosed(unclosed: Optional[List[int]], offset: int, open_: bool) -> None:
    if open_ and unclosed is not None:
        unclosed.append(offset)


def mask_r(code: str, comments: Optional[List[Tuple[int, int]]] = None,
           ranges: Optional[Sequence[Tuple[int, int]]] = None, unclosed: Optional[List[int]] = None) -> str:
    """The script form of R code: comments and the contents of string literals replaced with whitespace, quotes,
    backtick names and %op% operators kept, offsets and line breaks unchanged (a lone CR becomes \\n). With ranges
    ((start, end) offsets, ascending, not overlapping), only the text inside them is read, each range on its own with
    fresh state, and everything outside them is blanked. When a list is given as comments, the (start, end) offsets
    of each comment are appended to it in source order, and when a list is given as unclosed, the offset of each
    string, backtick name or raw string that does not close (queue row AZL-31). A leading byte order mark is
    blanked."""
    if "\r" in code:
        code = _LONE_CR.sub("\n", code)
    if code.startswith("\ufeff"):
        code = " " + code[1:]
    if ranges is None:
        return _segment(code, 0, comments, unclosed)
    out: List[str] = []
    last = 0
    for start, end in ranges:
        start, end = max(start, last), max(min(end, len(code)), last)
        out.append(_blank(code[last:start]))
        out.append(_segment(code[start:end], start, comments, unclosed))
        last = end
    out.append(_blank(code[last:]))
    return "".join(out)


def _r_header(info: str) -> bool:
    """Whether a fence's info string opens an evaluated R chunk: knitr's opener with engine r or R, and no header
    option that turns evaluation off (eval = FALSE, eval=F) or names another engine"""
    opener = _OPENER.match(info)
    if opener is None or opener.group(1) not in ("r", "R"):
        return False
    options = opener.group(2) or ""
    if _EVAL_OFF_HEADER.search(options):
        return False
    engine = _ENGINE_HEADER.search(options)
    return engine is None or engine.group(1) in ("r", "R")


def _fences(code: str) -> Iterator[Tuple[int, int, str, str]]:
    """(body start, body end, the opener's [\\t >]* prefix, its info string) of every fence, by knitr's fence state machine over
    the lines: outside a fence, a fence line opens one of its character and length; inside a fence nothing opens, and a line of
    the same character, at least as long, with only whitespace after it closes it; an unclosed fence ends at the end of the text"""
    fence = None  # (body start, prefix, info string, character, length)
    offset = 0
    for line in code.split("\n"):
        start, offset = offset, offset + len(line) + 1
        match = _FENCE.match(line)
        if match is None:
            continue
        mark = match.group(2)
        if fence is None:
            fence = (min(offset, len(code)), match.group(1), match.group(3), mark[0], len(mark))
        elif mark[0] == fence[3] and len(mark) >= fence[4] and not match.group(3).strip():
            yield fence[0], start, fence[1], fence[2]
            fence = None
    if fence is not None:
        yield fence[0], len(code), fence[1], fence[2]


def _evaluation_off(body: str) -> bool:
    """Whether the leading #| lines of a chunk say eval: false"""
    options = itertools.takewhile(_CHUNK_OPTION.match, body.split("\n"))
    return any(_EVAL_OFF_OPTION.match(line) for line in options)


def _chunk_fences(code: str) -> List[Tuple[int, int, str]]:
    """(body start, body end, the opener's [\\t >]* prefix) of every evaluated R chunk (_fences). A chunk whose leading #| lines
    say eval: false is no chunk"""
    return [(start, end, prefix) for start, end, prefix, info in _fences(code)
            if _r_header(info) and not _evaluation_off(code[start:end])]


def lines_outside_r_chunks(code: str) -> FrozenSet[int]:
    """The lines (counted from 0) of an R Markdown or Quarto document that stand outside the body of every evaluated R chunk
    (_chunk_fences): its YAML header, its prose, its listings, and its chunks of another engine or that are not evaluated"""
    code = _LONE_CR.sub("\n", code)
    in_chunks = set()
    at = line = 0
    for start, end, _ in _chunk_fences(code):
        first = line + code.count("\n", at, start)
        at, line = end, first + code.count("\n", start, end)
        in_chunks.update(range(first, line + (end == len(code))))
    return frozenset(range(code.count("\n") + 1)) - in_chunks


def r_chunks(code: str) -> List[Tuple[int, int]]:
    """The (start, end) offsets of the body of every evaluated R chunk of an R Markdown or Quarto document (the lines
    between the opening and the closing fence), in source order; a lone CR counts as a line break"""
    if "\r" in code:
        code = _LONE_CR.sub("\n", code)
    return [(start, end) for start, end, _ in _chunk_fences(code)]


def r_chunk_text(code: str) -> str:
    """The R code of an R Markdown or Quarto document: the bodies of its evaluated R chunks, one after another (what
    the file size of a document counts)"""
    if "\r" in code:
        code = _LONE_CR.sub("\n", code)
    bodies = [code[start:end] for start, end in r_chunks(code)]
    return "".join(body if body.endswith("\n") else body + "\n" for body in bodies if body)


def _prepared(code: str, fences: Sequence[Tuple[int, int, str]]) -> str:
    """code with each chunk line's opener prefix (> of a blockquote) and each noweb reference line blanked"""
    pieces: List[str] = []
    last = 0
    for start, end, prefix in fences:
        pieces.append(code[last:start])
        lines = code[start:end].split("\n")
        for k, line in enumerate(lines):
            if _NOWEB.match(line):
                lines[k] = _blank(line)
            elif ">" in prefix:
                run = min(_PREFIX_RUN.match(line).end(), len(prefix))
                lines[k] = " " * run + line[run:]
        pieces.append("\n".join(lines))
        last = end
    pieces.append(code[last:])
    return "".join(pieces)


def mask_r_document(code: str, comments: Optional[List[Tuple[int, int]]] = None,
                    unclosed: Optional[List[int]] = None) -> str:
    """The document form: every evaluated R chunk masked on its own with fresh state (mask_r over the chunk
    ranges), the opener prefix of blockquoted chunk lines and noweb reference lines blanked, everything outside the
    chunks blanked; offsets and lines are the file's own"""
    if "\r" in code:
        code = _LONE_CR.sub("\n", code)
    fences = _chunk_fences(code)
    return mask_r(_prepared(code, fences), comments, [(start, end) for start, end, _ in fences], unclosed)


def mask_r_path(code: str, path, comments: Optional[List[Tuple[int, int]]] = None,
                unclosed: Optional[List[int]] = None) -> str:
    """The masking every R caller uses: the document form for an R Markdown or Quarto path (is_r_document), the
    script form otherwise"""
    if path is not None and is_r_document(path):
        return mask_r_document(code, comments, unclosed)
    return mask_r(code, comments, unclosed=unclosed)
