"""Parse isolation pre-screen (EDGE-1): lines inside a multi-line triple-quoted string are text, not import
statements.

The pre-screen used to count every line that starts with import or from, so a docstring that lists import
lines (for example 2000 lines of "import a.b.c..." as documentation) added to the whole-file total and the file
was rejected outright as "code too complex", although the parser only ever sees one string there.

Now the pre-screen recognises multi-line triple-quoted strings by Python's one lexer (python_syntax, the grammar of
Python 3.14 on every interpreter; design K13, line L1), which follows comments, strings, escapes, all three line
endings and the fields of f-strings and t-strings, and leaves out the import lines that lie inside such a string. The
lexer runs only when the plain count would reject the file. It skips a line only when it is sure: an unterminated
string or field stops the lexer, and every later line counts again. The real import lines still count, and a quote
inside a comment or inside another string never opens a skipped region.
"""
import io
import os
import sysconfig
import time
import tokenize
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
from headrace import utils

SRC_PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))


def _import_lines(tag, count=2000, indent=""):
    """count import lines whose names have 127 dots each (about 792 KB estimated per name, below the single-name
    budget); 2000 of them add up to far more than the 16 MB file budget, in about 780 KB of source"""
    return "".join(f"{indent}import {tag}{j:04d}." + ".".join(["ab"] * 126) + ".c\n" for j in range(count))


def _rejected(source):
    with pytest.raises(MemoryError, match="^code too complex: ") as info:
        iso.guard(source)
    return info.value


def _accepted(source):
    assert len(source) < iso.ISOLATE_ABOVE_CHARS
    iso.guard(source)
    assert iso.looks_expensive(source) is False


# ---------- Import lines inside a docstring are not counted ----------

def test_module_docstring_with_2000_import_lines_is_accepted():
    source = '"""Examples:\n' + _import_lines("d") + '"""\nx = 1\n'
    verdict, heaviest, total = iso._measure_file(source)
    assert verdict == iso._NAME_OK and total < iso.HEAVY_FILE_BUDGET
    _accepted(source)
    assert len(utils.parse_python_ast(source, "m.py").body) == 2


def test_function_docstring_with_single_quotes_is_accepted():
    source = "def f():\n    '''Examples:\n" + _import_lines("e", indent="    ") + "    '''\n    return 1\n"
    _accepted(source)


def test_string_assigned_to_a_name_is_accepted():
    source = 'EXAMPLE = r"""\n' + _import_lines("s") + '"""\n'
    _accepted(source)


def test_long_name_inside_a_docstring_is_accepted():
    """A name with 300 dots is rejected outright as code; inside a docstring it is text"""
    long_line = "import " + ".".join(["a"] * 301) + "\n"
    assert iso._measure_file(long_line)[0] == iso._NAME_LONG
    _accepted('"""\n' + long_line + '"""\n')


def test_escaped_quotes_inside_the_docstring_keep_it_open():
    source = '"""A \\""" inside.\n' + _import_lines("q") + '"""\n'
    _accepted(source)


def test_crlf_and_cr_line_endings():
    for newline in ("\r\n", "\r"):
        source = ('"""Examples:\n' + _import_lines("n") + '"""\nx = 1\n').replace("\n", newline)
        _accepted(source)


def test_carriage_return_ends_a_comment():
    """\r ends a comment, as it does for the tokenizer, so the docstring on the next line is recognised"""
    _accepted('# note\r"""\n' + _import_lines("m") + '"""\n')


def test_backslash_line_continuation_in_a_string_before_the_docstring():
    """A backslash before \\r\\n or \\r continues a single-quoted string onto the next line, as for the tokenizer"""
    for newline in ("\r\n", "\r", "\n"):
        _accepted('a = "x\\' + newline + 'y"\n"""\n' + _import_lines("w") + '"""\n')


def test_plain_f_string_before_the_docstring_keeps_it_recognised():
    """An f-string without a replacement field is a plain string to the lexer"""
    source = 'a = f"text"\n"""\n' + _import_lines("p") + '"""\n'
    _accepted(source)


# ---------- Real import lines still count ----------

def test_the_same_lines_outside_a_string_are_rejected():
    error = _rejected(_import_lines("r"))
    assert "of memory in total" in str(error) and error.transient is False


def test_real_imports_after_a_docstring_still_count():
    source = '"""Module.\n\nimport os\n"""\n' + _import_lines("a")
    assert "of memory in total" in str(_rejected(source))


def test_real_imports_between_two_docstrings_still_count():
    source = '"""One."""\n' + _import_lines("b") + 'def f():\n    """Two.\n    import x\n    """\n'
    _rejected(source)


def test_long_name_outside_the_docstring_still_rejected():
    source = '"""Doc.\n' + _import_lines("l", 10) + '"""\nimport ' + ".".join(["a"] * 301) + "\n"
    assert "segments" in str(_rejected(source))


# ---------- Quotes the lexer must not mistake for a string opening ----------

TRAPS = {
    "comment": ('# """\n', '# """\n'),
    "single-quoted-string": ("x = '\"\"\"'\n", "y = '\"\"\"'\n"),
    "other-quote-kind": ('x = "\'\'\'"\n', 'y = "\'\'\'"\n'),
    "escaped-backslash": ('x = "\\\\"""\n', 'y = "\\\\"""\n'),
    "same-line-triple": ('x = """a"""\n', 'y = """b"""\n'),
    "backslash-crlf-continuation": ('a = "x\\\r\ny"""\n', 'b = "x\\\r\ny"""\n'),
    "backslash-cr-continuation": ('a = "x\\\ry"""\n', 'b = "x\\\ry"""\n'),
    # From Python 3.12 on, a replacement field may hold a string with the same or the other quote: here the
    # field holds "'''", which a lexer that ends the f-string at the second double quote would take for an opening
    "f-string-field-with-triple-quote": ('a = f"{"\'\'\'"}"\n', 'b = f"{"\'\'\'"}"\n'),
    "f-string-field-then-docstring": ('a = f"{x}"\n', ''),
    "t-string-field": ('a = t"{"\'\'\'"}"\n', 'b = t"{"\'\'\'"}"\n'),
    "rf-string-field": ('a = rf"{"\'\'\'"}"\n', 'b = Rf"{"\'\'\'"}"\n'),
    "fr-string-field": ('a = fr"{"\'\'\'"}"\n', 'b = Fr"{"\'\'\'"}"\n'),
    "tr-string-field": ('a = tr"{"\'\'\'"}"\n', 'b = TR"{"\'\'\'"}"\n'),
}


@pytest.mark.parametrize("before, after", list(TRAPS.values()), ids=list(TRAPS))
def test_real_imports_around_quote_traps_are_rejected(before, after):
    _rejected(before + _import_lines("t") + after)


@pytest.mark.parametrize("before, after", list(TRAPS.values()), ids=list(TRAPS))
def test_real_imports_around_quote_traps_are_rejected_after_a_docstring(before, after):
    """A recognised docstring earlier in the file does not change the verdict on what follows"""
    _rejected('"""Doc.\nimport x\n"""\n' + before + _import_lines("u") + after)


def test_an_f_string_field_no_longer_turns_skipping_off_for_the_rest_of_the_file():
    """After an f-string with a replacement field, a later docstring is text as before it (design K13, line L1, ruling
    5 (a): the pre-screen stopped giving up at the first field when it came to ask Python's one lexer), and so is the
    text of a triple-quoted f-string around its fields"""
    _accepted('a = f"{x}"\n"""\n' + _import_lines("f") + '"""\n')
    _accepted('a = f"""{x}\n' + _import_lines("g") + '{y}"""\n')


def test_unterminated_single_quoted_string_stops_the_lexer():
    source = 'x = "open\n"""\n' + _import_lines("o") + '"""\n'
    _rejected(source)


def test_unterminated_single_quoted_string_is_not_continued_on_the_next_line():
    """A quote at the start of the next line must not close the unterminated string and let \"\"\" open a region"""
    _rejected('x = "open\n""""\n' + _import_lines("v") + '"""\n')


def test_triple_quoted_string_on_one_line_is_left_as_it_is():
    """Only lines inside a multi-line triple-quoted string are left out; a triple-quoted string that opens and closes
    on the same line is counted as before"""
    name = "x." + ".".join(["ab"] * 126) + ".c"
    _rejected("".join(f'x = """; import {name}{j}"""\n' for j in range(100)))


def test_unterminated_docstring_counts():
    _rejected('"""never closed\n' + _import_lines("c"))


# ---------- The skipped regions agree with the tokenizer on real code ----------

def _real_sources():
    for root in (Path(sysconfig.get_paths()["stdlib"]), SRC_PACKAGE):
        for dirpath, _, filenames in os.walk(root):
            for name in filenames:
                if name.endswith(".py"):
                    try:
                        yield Path(dirpath, name).read_text(encoding="utf-8")
                    except (OSError, UnicodeDecodeError):
                        continue


def _string_extents(source):
    """(start, end) offsets of every string token; on 3.12 and later an f-string or t-string runs from its START to
    its END token"""
    lines = io.StringIO(source).readlines()
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    def offset(row, col):
        return starts[row - 1] + col
    extents, opened = [], []
    begin_types = {getattr(tokenize, n) for n in ("FSTRING_START", "TSTRING_START") if hasattr(tokenize, n)}
    end_types = {getattr(tokenize, n) for n in ("FSTRING_END", "TSTRING_END") if hasattr(tokenize, n)}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.STRING:
            extents.append((offset(*token.start), offset(*token.end)))
        elif token.type in begin_types:
            opened.append(offset(*token.start))
        elif token.type in end_types:
            extents.append((opened.pop(), offset(*token.end)))
    return extents


def test_skipped_regions_lie_inside_string_tokens_of_real_code():
    """Every region the lexer would skip lies inside one string token (standard library and this package)"""
    checked = regions = 0
    for source in _real_sources():
        if '"""' not in source and "'''" not in source:
            continue
        if "\r" in source:
            continue                     # the offsets below follow \n line endings only
        try:
            extents = _string_extents(source)
        except (tokenize.TokenError, SyntaxError, IndentationError):
            continue
        spans = iso._string_spans(source)
        regions += len(spans)
        for start, end in spans:
            assert any(s <= start and end <= e for s, e in extents), (start, end, source[start:start + 80])
        checked += 1
    assert checked > 500 and regions > 2000, (checked, regions)


# ---------- Cost ----------

def test_lexer_stays_fast_on_many_quotes():
    """The lexer runs only when the plain count would reject the file; even then it is linear"""
    source = '"""\n' + _import_lines("k", 1000) + '"""\n' + 'x = "a" # c\n' * 40000
    assert len(source) < iso.ISOLATE_ABOVE_CHARS
    begin = time.perf_counter()
    iso.guard(source)
    assert time.perf_counter() - begin < 2.0
