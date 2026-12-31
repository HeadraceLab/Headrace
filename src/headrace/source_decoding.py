"""
Source decoding - the one place where the bytes of a source file become text (line R-F, part D, finding C05a-1)

For every language but Python, a source file is read by its byte-order mark (UTF-32, UTF-16 or UTF-8; the UTF-32 LE
mark is looked for before the UTF-16 LE mark it begins with), and as UTF-8 without one. A byte that does not decode
is harmless where the language's own masker blanks it (a comment, the text of a literal), and so is a NUL there; an
undecodable byte or a NUL left in code means the file cannot be decoded as its language reads it, which the checks
turn into a parse_error (the designer's answer of 2026-12-12: "a bad byte in code is "cannot be decoded", not
"cannot be read""). A file read by a UTF-16 or UTF-32 mark whose text holds characters but no printed ASCII one (no ASCII letter, digit or punctuation) is the same:
every one of these languages writes its keywords and punctuation in ASCII, so such bytes are text of another encoding
behind the mark, which would otherwise decode to text no reader can read (a masker may take it all for comment,
string or inline output) and pass in silence. This module also holds masked_code, the one choice of a masker by
language, and whole_conflict, the one rule for a text that holds the marks of an unfinished merge.

A Python file is read by the encoding it declares (PEP 263: decode_as_declared), by its check and by the scan alike.
Where that encoding does not exist, cannot be used for source or does not decode the bytes, or decodes them to a text
that cannot be parsed (a file saved in another encoding than it declares), the two part: the check refuses the file
(checkers.base.decode_python_source, in check_bytes, or its parse: a parse_error), and the scan takes the lenient text
(UTF-8, the mark dropped, U+FFFD for a byte that does not decode), so that the file's imports are not lost to the
checks of other files: read_source gives it, with no problem, as the text or, where only a parse can tell, as
Source.otherwise. Nothing here prints or decides a verdict; read_source answers the text, and the problem with its line
when there is one. The bytes come from the one reader of repository files (repository_files.read_repository_file),
through read_source_file or from the caller.
"""
import codecs
import re
from bisect import bisect_right
from typing import Callable, FrozenSet, Iterator, List, NamedTuple, Optional, Tuple

from .language_table import ROW, read_by_ast
from .python_syntax import (MASKED_CODE, lex as _python_lexed, masked as _python_masked, say_unlexed,
                            string_pieces as _python_pieces)
from .source_masking import _LEXICONS, _LINE_BREAK, mask_source

# The marks, the longer first; each with its codec and the name the reason gives
_MARKS = ((codecs.BOM_UTF32_LE, "utf-32-le", "UTF-32"), (codecs.BOM_UTF32_BE, "utf-32-be", "UTF-32"),
          (codecs.BOM_UTF8, "utf-8", "UTF-8"), (codecs.BOM_UTF16_LE, "utf-16-le", "UTF-16"),
          (codecs.BOM_UTF16_BE, "utf-16-be", "UTF-16"))
_WIDE = ("UTF-16", "UTF-32")
# Each byte that does not decode becomes a lone surrogate (U+DC00 + the byte): no codec here decodes to one, so a
# surrogate in the text is a byte that did not decode, told apart from a U+FFFD the file itself holds. The text the
# callers get has U+FFFD in its place, as the lenient decode gave before
_ERRORS = "headrace-undecoded-byte"
codecs.register_error(_ERRORS, lambda error: ("".join(chr(0xDC00 + byte) for byte in
                                                      error.object[error.start:error.end]), error.end))
_UNDECODED = re.compile("[\ud800-\udfff]")
_NOT_TEXT = re.compile("[\x00\ud800-\udfff]")
_PRINTED_ASCII = re.compile("[\x21-\x7e]")


class Source(NamedTuple):
    """The text of a source file; problem: why it cannot be decoded as its language reads it (None: it can), at line.
    otherwise: for a Python file read by the encoding it declares, its text read as UTF-8 where that is another one: the
    scan takes it where text cannot be parsed (scanner.parse_data). lenient: for a Python file, that its bytes do not
    decode whole by the encoding it declares, else by UTF-8 (decode_as_declared: an encoding that is unknown, cannot be used or
    contradicts the mark, or a byte that does not decode, anywhere: interpreters before 3.15 can pass over one in a comment), so
    that text is the lenient one and the names in it are not known to be the file's"""
    text: str
    problem: Optional[str] = None
    line: int = 0
    otherwise: Optional[str] = None
    lenient: bool = False


class UndecodableSource(ValueError):
    """A source file that cannot be decoded as its language reads it (read_source_file); a ValueError, so a reader
    that passes over a file it cannot read passes over this one too. Its text is the problem; line is the problem's
    line (as Source.line)"""

    def __init__(self, problem: str, line: int = 0):
        super().__init__(problem)
        self.line = line


def source_encoding_problem(encoding: str) -> Optional[str]:
    """Whether the declared encoding can be used for Python source (the same verdict as compile()).

    The interpreter finds the coding declaration in the ASCII bytes and then decodes the whole file with the declared
    encoding, so the encoding must be a text encoding (base64, rot13, zlib, etc. are not) and must decode the
    ASCII-written declaration line back unchanged (the utf-16/utf-32 family, EBCDIC, punycode, etc. cannot). Returns the
    reason when it cannot be used, and None when it can.
    """
    try:
        info = codecs.lookup(encoding)
    except LookupError as e:
        return str(e) or f"unknown encoding: {encoding}"
    if not getattr(info, "_is_text_encoding", True):
        return f"{encoding} is not a text encoding"
    probe = ("# coding: %s\n" % encoding).encode("ascii", "replace")
    try:
        same = probe.decode(encoding) == probe.decode("ascii")
    except Exception:  # codecs raise different exception types on failure (UnicodeError, ValueError, etc.)
        same = False
    if not same:
        return f"{encoding} is not ASCII-compatible and cannot be used as the encoding of a Python source file"
    return None


# PEP 263: a comment in the first line, or in the second when the first is blank or a comment, declares the encoding
_CODING_DECLARATION = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)", re.ASCII)
_BLANK_OR_COMMENT = re.compile(rb"^[ \t\f]*(?:[#\r\n]|$)")
_UTF8_BOM = b"\xef\xbb\xbf"
_LATIN_1_NAMES = ("latin-1", "iso-8859-1", "iso-latin-1")


def _normal_encoding_name(name: str) -> str:
    """The spellings of utf-8 and latin-1 that count as one name (decided on the first 12 characters, as the
    interpreter does); every other name is kept as written"""
    short = name[:12].lower().replace("_", "-")
    if short == "utf-8" or short.startswith("utf-8-"):
        return "utf-8"
    if short in _LATIN_1_NAMES or short.startswith(tuple(known + "-" for known in _LATIN_1_NAMES)):
        return "iso-8859-1"
    return name


def _declaration_in(line: bytes, bom: bool, utf8_line: bool = False) -> Optional[str]:
    """The encoding one of the first two lines declares; None when the line declares none. A line that is not UTF-8
    is read for its declaration byte by byte, as the interpreter reads it (ruling E1 of 2026-11-22), unless utf8_line.
    Raises SyntaxError when such a line declares nothing, the declared encoding is unknown to the interpreter, or it
    conflicts with a UTF-8 BOM."""
    try:
        text, utf8 = line.decode("utf-8"), True
    except UnicodeDecodeError:
        text, utf8 = line.decode("latin-1"), False
    match = _CODING_DECLARATION.match(text) if utf8 or not utf8_line else None
    if match is None:
        if not utf8:
            raise SyntaxError("invalid or missing encoding declaration")
        return None
    encoding = _normal_encoding_name(match.group(1))
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise SyntaxError("unknown encoding: " + encoding) from None
    if not bom:
        return encoding
    if encoding != "utf-8":
        raise SyntaxError("encoding problem: utf-8")
    return "utf-8-sig"


def declared_encoding(data: bytes, utf8_lines: bool = False) -> str:
    """The encoding a Python source declares (PEP 263): utf-8-sig after a UTF-8 BOM, the name in the coding declaration
    of the first two lines, utf-8 without one. Raises SyntaxError when the declaration cannot be read (_declaration_in).
    A byte that is not UTF-8 on the declaration line itself is read with it; on a line read only to look for one (line
    1 when it declares nothing) it is an error. With utf8_lines every line read must be UTF-8 (new code, which is text).

    Headrace reads the declaration itself, so that one source gets one answer on every interpreter version: the
    interpreter's own tokenize.detect_encoding reads it differently from Python 3.14 on (it decodes the declaration
    line with the declared codec and passes that codec's errors on). Whether the declared encoding can be used for
    source, and whether the content decodes with it, is decided by decode_as_declared.
    """
    bom = data.startswith(_UTF8_BOM)
    default = "utf-8-sig" if bom else "utf-8"
    first, newline, rest = (data[len(_UTF8_BOM):] if bom else data).partition(b"\n")
    first += newline
    if not first:
        return default
    encoding = _declaration_in(first, bom, utf8_lines)
    if encoding is not None or not _BLANK_OR_COMMENT.match(first):
        return encoding or default
    second, newline, _ = rest.partition(b"\n")
    return _declaration_in(second + newline, bom, utf8_lines) or default


def decode_as_declared(data: bytes) -> str:
    """The text of a Python source file as the interpreter reads it (PEP 263): decoded with the encoding it declares, a
    UTF-8 mark dropped. Raises one of NOT_AS_DECLARED when the interpreter could not: SyntaxError for a declaration that
    cannot be read or names an encoding that cannot be used for source, else what the codec raises"""
    encoding = declared_encoding(data)
    problem = source_encoding_problem(encoding)
    if problem is not None:
        raise SyntaxError(problem)
    return data.decode(encoding)


# What decode_as_declared raises. A codec's own failure is mostly a UnicodeDecodeError, a ValueError; on an empty label
# idna raises UnicodeError itself; and where warnings are errors (PYTHONWARNINGS=error), a codec's warning is one too
# (unicode_escape, of a backslash before a letter it does not know)
NOT_AS_DECLARED = (SyntaxError, ValueError, LookupError, TypeError, Warning)


def read_source(data: bytes, language: Optional[str], path=None) -> Source:
    """The text of the bytes of a source file of language (at path, for R's document form), and its problem"""
    data = bytes(data)
    if read_by_ast(language):
        as_utf_8 = data.decode("utf-8-sig", errors="replace")
        try:
            text = decode_as_declared(data)
        except NOT_AS_DECLARED:  # the file's own check says so; its imports stay known to the checks of other files
            return Source(as_utf_8, lenient=True)
        return Source(text, otherwise=None if text == as_utf_8 else as_utf_8)
    codec, start, name = next(((codec, len(mark), name) for mark, codec, name in _MARKS if data.startswith(mark)),
                              ("utf-8", 0, "UTF-8"))
    text = data[start:].decode(codec, _ERRORS)
    if _NOT_TEXT.search(text) is None and (name not in _WIDE or not text.strip()):
        return Source(text)
    problem, line = code_problem(text, language, path, name)
    return Source(_UNDECODED.sub("\ufffd", text), problem, line)


def code_problem(text: str, language: Optional[str], path=None, encoding: str = "UTF-8") -> Tuple[Optional[str], int]:
    """(why text cannot be read as language reads it, its line) or (None, 0): for text read by a UTF-16 or UTF-32
    mark, text that holds characters but no printed ASCII one (asked of the decoded text, not of what a masker leaves: a
    masker may read such text as all comment, string or inline output); then a NUL or an undecodable byte (a lone
    surrogate) left in code by the language's own masker (masked_code). check_new_code gives its text here (what
    safe_write would write as UTF-8). A name of no language reads nothing as code"""
    if language not in ROW:
        return None, 0
    if encoding in _WIDE and text.strip() and _PRINTED_ASCII.search(text) is None:
        return (f"it holds no printed ASCII character (no ASCII letter, digit or punctuation), so the bytes after its "
                f"{encoding} byte-order mark are not {encoding} text"), 1
    lines = _LINE_BREAK.split(masked_code(text, language, path))  # as count_lines splits: the file's own lines
    for number, line in enumerate(lines, 1):
        found = _NOT_TEXT.search(line)
        if found is not None:
            what = "a NUL character" if found.group() == "\x00" else f"bytes that are not {encoding}"
            return f"{what} in its code", number
    return None, 0


def read_source_file(root, rel, language: Optional[str], kind=None) -> str:
    """The text of the source file rel (in the project at root), read by the one reader of repository files and
    decoded by read_source; raises OSError or ValueError for a file the reader refuses, and UndecodableSource for one
    that cannot be decoded as its language reads it"""
    from .repository_files import FILE_KINDS, read_repository_file
    data = read_repository_file(root, rel, kind or FILE_KINDS["source"]).raise_for_refusal()
    source = read_source(data, language, rel)
    if source.problem is not None:
        raise UndecodableSource(source.problem, source.line)
    return source.text


def _masked_by_js(code: str, path=None) -> str:
    """JavaScript's and TypeScript's own masker (js_masking.mask_js_code, which checkers.js_source.mask_js is)"""
    from .js_masking import mask_js_code
    return mask_js_code(code)


def _masked_by_r(code: str, path=None) -> str:
    """R's own masker (masking_r.mask_r_path: a document in its R chunks)"""
    from .masking_r import mask_r_path
    return mask_r_path(code, path)


def _masked_by_python(code: str, path=None) -> str:
    """Python's own masker (python_syntax: its comments and the text of its strings blanked, the code of every field
    of an f-string or t-string kept, by the grammar of Python 3.14 on every interpreter); code it cannot lex is given
    unmasked, and the cut is said for the checks that read masked code of the file path (python_syntax.say_unlexed)"""
    found = _python_masked(code)
    if found.failure is not None:
        say_unlexed(found.failure, str(path) if path else "", MASKED_CODE)
    return found.text


def masked_code(code: str, language: str, path=None) -> str:
    """code with what the language's own masker blanks (comments, the text of literals) replaced by spaces, offsets
    and line breaks kept: the one choice of a masker by language for the checks that read masked code, asked of the
    table of languages (a language whose row names a masker of its own (LanguageRow.masker) by the function
    _masked_by_<masker> of this module, Python's among them, a value without one being an error; every other language,
    and a name outside the table, by mask_source). content_hash reads its lines through it"""
    row = ROW.get(language)
    if row is None or not row.masker:
        return mask_source(code, language)
    masker = globals().get(f"_masked_by_{row.masker}")
    if masker is None:
        raise LookupError(f"the table of languages names the masker {row.masker!r} for {language}, and "
                          f"source_decoding has no _masked_by_{row.masker}")
    return masker(code, path)


# The marks that git writes into a file in conflict, of its default length, seven (another length, conflict-marker-size, is a
# stated limit; the designer's P4 of 2026-12-28); built here, so that no line of this module is one
_MARK_LENGTH = 7
_OPENS, _PARTS, _CLOSES = "<" * _MARK_LENGTH + " ", "=" * _MARK_LENGTH, ">" * _MARK_LENGTH + " "


def whole_conflict(text: str, language: Optional[str], path=None,
                   js_imports: Optional[Callable[[str], List[tuple]]] = None) -> Optional[Tuple[int, int]]:
    """The first of whole_conflicts, or None"""
    return next(_whole_conflicts(text, language, path, js_imports), None)


def whole_conflicts(text: str, language: Optional[str], path=None,
                    js_imports: Optional[Callable[[str], List[tuple]]] = None, prose: bool = False) -> List[Tuple[int, int]]:
    """Every whole conflict of text, as whole_conflict gives the first (_whole_conflicts); with prose, which the refusal
    of a change alone gives (at a commit and by check --base), those anywhere in an R Markdown or Quarto document but in a string of an
    evaluated R chunk (_marks_outside_r_chunks)"""
    return list(_whole_conflicts(text, language, path, js_imports, prose))


def _whole_conflicts(text: str, language: Optional[str], path,
                     js_imports: Optional[Callable[[str], List[tuple]]], prose: bool = False) -> Iterator[Tuple[int, int]]:
    """The first and the last line of each whole conflict of an unfinished merge in text, a source of language (at path, for
    R's document form), in order: the one rule for what a file in conflict is (ledger row N-459). A whole conflict is, in
    this order, a line that begins with seven < and a space, a line of seven = alone, and a line that begins with seven > and a
    space, where one of the three stands in code, or in the HTML of a PHP file, which it puts out as it is
    (_marks_in_html), or, asked with prose, outside the evaluated R chunks of an R document (_marks_outside_r_chunks), or code stands between the first and the last, as the language's own masker says: a literal or a comment that shows a conflict is none, and so is a literal with holes or fields between the marks
    where all three stand in its own text (_one_text_judge), unless the scan reads an import between them. Lines are counted as
    count_lines counts them. It hands the check in hand nothing, also for a Python text that cannot be lexed; a name of no
    language has no conflict. js_imports: the scan's reader of the imports of a JavaScript or TypeScript text
    (js_scan.extract_js_imports), handed in by the caller, since this module lies below the scan; without it no such
    literal with holes is told from a conflict"""
    if _OPENS not in text or language not in ROW:
        return
    lines = _LINE_BREAK.split(text)
    code = _LINE_BREAK.split(_python_masked(text).text if read_by_ast(language) else masked_code(text, language, path))
    in_one_text = _one_text_judge(text, language, js_imports)
    shown = _marks_in_html(lines, code, language) | (_marks_outside_r_chunks(lines, path) if prose else frozenset())
    start = 0
    while True:
        first = _line_from(lines, start, lambda line: line.startswith(_OPENS))
        middle = _line_from(lines, first + 1, lambda line: line == _PARTS) if first is not None else None
        last = _line_from(lines, middle + 1, lambda line: line.startswith(_CLOSES)) if middle is not None else None
        if last is None:
            return
        if (any(code[at][:_MARK_LENGTH] == lines[at][:_MARK_LENGTH] or at in shown for at in (first, middle, last))
                or any(code[at].strip() for at in range(first + 1, last) if at != middle)
                and not in_one_text((first, middle, last))):
            yield first + 1, last + 1
        start = last + 1


def python_stops_at_a_mark(text: str, conflicts: List[Tuple[int, int]]) -> bool:
    """Whether a mark of these whole conflicts of a Python text (whole_conflicts) stands in its code: only there can Python's
    parser stop at one. Where every mark stands in a string or a comment, a syntax error of the text is another one. Where a
    string or a field is not closed, what the lexer had read before it says so of the marks above it, and the parser stops there
    before any mark below it"""
    lexed = _python_lexed(text)
    read_to = lexed.failure.at if lexed.failure is not None else len(text)
    lines, starts = _LINE_BREAK.split(text), [0] + [found.end() for found in _LINE_BREAK.finditer(text)]
    marks = [starts[at] for first, last in conflicts for at in range(first - 1, last)
             if lines[at] == _PARTS or lines[at].startswith((_OPENS, _CLOSES))]
    begins = [piece[0] for piece in lexed.blank]  # the pieces stand apart, in order

    def in_code(mark: int) -> bool:
        index = bisect_right(begins, mark) - 1
        return mark < read_to and (index < 0 or mark >= lexed.blank[index][1])
    return any(map(in_code, marks))


# A line of PHP that stands in the place of a mark that the masker blanked: its word is code where the line stood in HTML, and is
# blanked with the rest where it stood in a string, a comment or the data after __halt_compiler
_PROBE_WORD = "mark"
_PROBE = f"<?php {_PROBE_WORD} ?>"


def _marks_in_html(lines: List[str], code: List[str], language: str) -> FrozenSet[int]:
    """The lines (counted from 0) that begin with a mark in the HTML of a PHP file, outside every <?php ... ?>: PHP puts them out
    as they are, so a conflict there is one of the file (the lead's word of 2026-12-29 on the designer's P1). The masker
    blanks that HTML as it blanks a string, so it is asked once more, with _PROBE in the place of each mark that it blanked.
    Empty for every other language. An R Markdown or Quarto document has a rule of its own (_marks_outside_r_chunks)"""
    if not (_LEXICONS.get(language) or {}).get("php"):
        return frozenset()
    hidden = {at for at, line in enumerate(lines)
              if line.startswith((_OPENS, _PARTS, _CLOSES)) and code[at][:_MARK_LENGTH] != line[:_MARK_LENGTH]}
    if not hidden:
        return frozenset()
    asked = mask_source("\n".join(_PROBE if at in hidden else line for at, line in enumerate(lines)), language).split("\n")
    return frozenset(at for at in hidden if asked[at].strip() == _PROBE_WORD)


def _marks_outside_r_chunks(lines: List[str], path) -> FrozenSet[int]:
    """The lines (counted from 0) of an R Markdown or Quarto document outside its evaluated R chunks: the YAML header, the prose, the
    listings, and the chunks of another engine or that are not evaluated. A mark there counts as one in code (ledger row N-511),
    since no reader of R says what is a string there; within an evaluated R chunk the masker says it. Empty for every other path. No
    import that the scan reads stands there, so the scan, which asks what the file imported, does not ask about it (whole_conflict)"""
    from .masking_r import is_r_document, lines_outside_r_chunks
    return lines_outside_r_chunks("\n".join(lines)) if path is not None and is_r_document(path) else frozenset()


def _texts_by_python(text: str, js_imports) -> Tuple[List[tuple], List[int]]:
    """(the pieces of the text of Python's strings, as (start, end, the string), no line of an import: an import is a statement,
    and a field holds none), for _one_text_judge"""
    return [piece for piece in _python_lexed(text).blank if piece[2] != -1], []  # -1: a comment


def _texts_by_js(text: str, js_imports: Optional[Callable[[str], List[tuple]]]) -> Tuple[List[tuple], List[int]]:
    """(the pieces of the text of the template literals of JavaScript or TypeScript, as (start, end, the template), the lines of
    the imports that the scan reads, in order), for _one_text_judge; no piece without the reader of imports"""
    from .js_masking import template_texts
    if js_imports is None:
        return [], []
    return template_texts(text), [line for _, line in js_imports(text)]


def _one_text_judge(text: str, language: str,
                    js_imports: Optional[Callable[[str], List[tuple]]]) -> Callable[[Tuple[int, int, int]], bool]:
    """The question whether the marks on three lines of text (counted from 0) all stand in the text of one and the same literal,
    the nearest one round each: a sound file can build the text of a conflict so, with holes or fields between the marks
    (ledger row N-459, finding M1). Asked of Python's strings and of the template literals of JavaScript and TypeScript, whose
    lexers say to which literal a piece of text belongs; False for every other language, where such a string is taken for a
    conflict. False too where the scan reads an import between the marks (import('...') or require('...') in a hole): it reads
    the imports of both sides then. The text is read once, at the first question, however many are asked"""
    held: List[tuple] = []

    def read() -> tuple:
        """(the start of each line, the pieces of the literals' text, their starts, the lines of the imports)"""
        texts = globals().get(f"_texts_by_{ROW[language].masker}")  # by the table of languages, as masked_code chooses a masker
        pieces, imports = texts(text, js_imports) if texts is not None else ([], [])
        return [0] + [found.end() for found in _LINE_BREAK.finditer(text)], pieces, [piece[0] for piece in pieces], imports

    def judge(marks: Tuple[int, int, int]) -> bool:
        if not held:
            held.append(read())
        lines, pieces, starts, imports = held[0]
        owners = set()
        for mark in marks:
            at = lines[mark]
            index = bisect_right(starts, at) - 1  # the pieces stand apart, in order
            owners.add(pieces[index][2] if index >= 0 and at < pieces[index][1] else None)
        # imports counts lines from 1, in order
        return (len(owners) == 1 and None not in owners
                and bisect_right(imports, marks[0]) == bisect_right(imports, marks[2] + 1))
    return judge


def _line_from(lines: List[str], start: int, wanted: Callable[[str], bool]) -> Optional[int]:
    """The index of the first of lines from start on that is wanted, or None"""
    return next((at for at in range(start, len(lines)) if wanted(lines[at])), None)


def _pieces_by_python(code: str) -> List[Tuple[int, int, str]]:
    """Where Python's one lexer reads the strings of code (python_syntax.string_pieces)"""
    return _python_pieces(code)


def places_of_strings(code: str, language: str) -> Optional[List[Tuple[int, int, str]]]:
    """Where the strings of code stand in its masked text (masked_code), as (start, end, token) in order, for a
    language whose own masker says it: the function _pieces_by_<masker> of this module, for the masker the table of
    languages names. None for every other language, whose strings a reader of the masked text finds by the quotes the
    masker leaves"""
    row = ROW.get(language)
    finder = globals().get(f"_pieces_by_{row.masker}") if row is not None and row.masker else None
    return None if finder is None else finder(code)
