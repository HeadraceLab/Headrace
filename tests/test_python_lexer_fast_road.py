"""The fast road of Python's one lexer gives the answers of the slow one (design K13, line L1; the lead's ruling on its
cost of 2026-12-25: "an answer is never changed for speed"). A plain string is read in one step
(headrace.python_syntax, _Lexer.top_level), a run of text is blanked at once (masked), and the places of plain strings
are built at once (string_pieces). The judge is the road before them, kept in tests/_python_lexer_slow_road.py.

For every text of a fixed set the two give, piece for piece, the same reading (what is blanked, the strings, the
syntax of the fields, the failure with its place), the same masked copy and the same places of the strings, each text
as it stands, with \\r\\n and with a lone \\r; and the same tokens of the body fingerprint, each text as it stands, its line
ends not changed. The set (test_the_texts_hold_what_they_are_said_to_hold counts it): the tables of
tests/test_python_syntax.py, every prefix of the grammar and words that are none before every kind of quote, the tables
and a part of the others cut off at every character, escapes at a string's end, runs of quotes and backslashes, strings
nobody closes, texts put together at random and 20,000 short strings; and the package's own sources, whole, cut and
with \\r\\n, with the fingerprints of the functions of the whole ones."""
import ast
import itertools
import random
import re

import pytest

import _python_lexer_slow_road as slow
from _timing import THIS_PROCESS, assert_linear, work
from headrace import content_hash, python_syntax, source_decoding
from test_python_syntax import _PIECES, BEFORE_A_QUOTE, PIN, REFUSED_BEFORE_A_QUOTE, SHAPES, SRC

QUOTES = ('"', "'", '"""', "'''")
# Every prefix of the grammar in the cases a word can take, and words that are no prefix
WORDS = sorted({"".join(cased) for prefix in python_syntax._PREFIXES
                for cased in itertools.product(*((letter, letter.upper()) for letter in prefix))}
               | {"bf", "ur", "xf", "if", "1f", "1e+5f", "1e+5e5f", "0b12f", "\u00e4f", "x.f", ")f", "rrb"})
# What stands between the quotes: nothing, plain text, an escaped quote, an escape at the end, each line end after a
# backslash, a line end, a comment's sign, other quotes, fields and doubled braces, a named escape
BODIES = ["", "a", "\\\\", "a\\\"b", "a\\'b", "ends\\\\", "a\\\nb", "a\\\r\nb", "a\\\rb", "a\nb", "a\r\nb", "# x",
          "\"", "'",
          "\"\"", "''", "{c}", "{{c}}", "{c!r:>{w}}", "a{c}\nb", "{", "}", "\\N{BULLET}", "\\{c}", "\\", "\u00e4\u2028\x0c\x00"]


def _cut_off(text):
    return [text[:end] for end in range(1, len(text))]


def _short():
    """The texts of a line or a few: whole, then cut off at every character"""
    tables = [row[1] for row in PIN + BEFORE_A_QUOTE] + list(REFUSED_BEFORE_A_QUOTE)
    forms = [f"s = {word}{quote}{body}{quote} + g(d, \"k\")  # it's\n" for word in WORDS for quote in QUOTES
             for body in BODIES]
    runs = [f"x = {before}{mark * count}{after}\ny = 'z'\n" for mark in ("'", '"', "\\", "'\"", "\"\\", "\\\"")
            for count in range(1, 14) for before in ("", "f", "'", '"""') for after in ("", "'", '"', "a")]
    whole = tables + forms + runs
    return whole, [cut for text in tables + forms[::7] + runs[::5] for cut in _cut_off(text)]


def _random(count):
    shapes = random.Random(20261225)
    pieces = _PIECES + ['"', "'", '"""', "'''", "\\", "ab", "\\\r\n", '"a"', "'b'", '"""c\n"""']
    return ["".join(shapes.choice(pieces) for _ in range(shapes.randrange(1, 60))) for _ in range(count)]


def _long():
    return ["".join(f"x{n} = d['k{n}'] + \"v\"  # it's {n}\n" for n in range(10_000))] + [
        make(40) for make in SHAPES.values()]


WHOLE_TEXTS, CUT_TEXTS = _short()
RANDOM_TEXTS, LONG_TEXTS = _random(20_000), _long()
SETS = {"whole": WHOLE_TEXTS, "cut off": CUT_TEXTS, "at random": RANDOM_TEXTS, "long": LONG_TEXTS}
SOURCES = [path.read_text(encoding="utf-8") for path in sorted(SRC.rglob("*.py"))]
ENDS = {"\\n": lambda text: text, "\\r\\n": lambda text: re.sub("\r\n?|\n", "\r\n", text),
        "\\r": lambda text: re.sub("\r\n?|\n", "\r", text)}


def _reading(road, text):
    """What a road reads of text, but for the count of its steps"""
    lexed = road.lex(text)
    return (lexed.blank, lexed.strings, lexed.fields, lexed.failure, road.masked(text), road.string_pieces(text))


def _on_the_slow_road(monkeypatch, ask):
    """ask() with the body hash reading Python by the slow road"""
    with monkeypatch.context() as patched:
        patched.setattr(source_decoding, "_python_masked", slow.masked)
        patched.setattr(source_decoding, "_python_pieces", slow.string_pieces)
        return ask()


@pytest.mark.parametrize("ends", sorted(ENDS))
@pytest.mark.parametrize("name", sorted(SETS))
def test_the_fast_road_reads_every_text_as_the_slow_one(name, ends):
    for text in map(ENDS[ends], SETS[name]):
        assert _reading(python_syntax, text) == _reading(slow, text), text[:300]


@pytest.mark.parametrize("name", sorted(SETS))
def test_the_tokens_of_the_body_fingerprint_are_those_of_the_slow_road(monkeypatch, name):
    def tokens():
        return [content_hash.normalised_tokens(text, "python", "s") for text in SETS[name]]
    found = tokens()
    for text, mine, judge in zip(SETS[name], found, _on_the_slow_road(monkeypatch, tokens)):
        assert mine == judge, text[:300]


def test_the_package_s_own_sources_are_read_and_fingerprinted_alike(monkeypatch):
    def records():
        return [content_hash.function_hashes(source, "python", *content_hash.python_ranges(ast.parse(source)))
                for source in SOURCES]
    for source in SOURCES:
        for text in (source, source[:len(source) * 2 // 3], source[len(source) // 3:], ENDS["\\r\\n"](source)):
            assert _reading(python_syntax, text) == _reading(slow, text), source[:200]
    found = records()
    assert found == _on_the_slow_road(monkeypatch, records) and sum(len(one.records) for one in found) > 2000


def test_the_texts_hold_what_they_are_said_to_hold():
    """The set is no weaker than its description: how many texts, and how many of them each road cannot read to the end"""
    texts = [text for texts in SETS.values() for text in texts]
    broken = sum(slow.lex(text).failure is not None for text in texts)
    plain_open = sum(1 for text in texts if (failure := slow.lex(text).failure) is not None
                     and failure.why == "a string that is not closed" and not slow.lex(text).fields)
    assert len(texts) > 57_000 and broken > 31_000 and plain_open > 27_000, (len(texts), broken, plain_open)
    assert max(len(slow.lex(text).strings) for text in LONG_TEXTS) == 20_000


# ---------- the work: what a step is now, and hostile texts ----------

def test_a_plain_string_with_no_escape_and_a_comment_are_one_step_each():
    """What makes the road fast; one more step for each escape, and the last finds the end of the code"""
    assert python_syntax.lex('"a" + \'b\' + """c"""  # d\n' * 1000).steps == 4 * 1000 + 1
    assert python_syntax.lex('"' + "\\\\" * 1000 + '"\n').steps == 1000 + 2


HOSTILE = {
    "a run of single quotes": lambda size: "'" * (12 * size + 1),
    "a run of double quotes": lambda size: '"' * (12 * size + 2),
    "a run of backslashes outside a string": lambda size: "\\" * (12 * size),
    "a run of backslashes in a string nobody closes": lambda size: 'x = "' + "\\" * (12 * size),
    "escaped quotes in a string nobody closes": lambda size: 'x = """' + "\\\"" * (6 * size),
    "quotes in a triple nobody closes": lambda size: "x = '''" + "'' " * (4 * size),
    "strings that end at a backslash": lambda size: '"a\\\\" ' * (2 * size),
}


@pytest.mark.parametrize("shape", sorted(HOSTILE))
def test_a_hostile_text_costs_in_proportion_to_its_length(shape):
    """Each step starts where the step before it stopped, and a string nobody closes is read once: the characters the
    steps pass over are the text's, so their count stands for the work, but for the two texts that one step reads at
    any size (quotes in a triple nobody closes, a run of backslashes outside a string): there only the next test holds
    it"""
    if shape == "a run of backslashes outside a string":  # nothing there to stop at
        assert [python_syntax.lex(HOSTILE[shape](size)).steps for size in (100, 6400)] == [1, 1]
        return
    assert_linear(HOSTILE[shape], lambda code: python_syntax.lex(code).steps, [100, 400, 1600], work(),
                  where=THIS_PROCESS)


class _Counted:
    """A pattern that counts the characters its searches pass over"""
    passed = 0

    def __init__(self, pattern):
        self.pattern = pattern

    def search(self, code, start=0):
        found = self.pattern.search(code, start)
        _Counted.passed += max(0, (len(code) if found is None else found.end()) - start)
        return found


@pytest.mark.parametrize("shape", sorted(HOSTILE))
def test_the_searches_pass_over_a_hostile_text_once(monkeypatch, shape):
    """What the count of steps cannot see: a step that read ahead and threw the reading away. Counted are the searches for
    what opens a comment or a string and for what stops a text; no text here holds a comment, whose search for its end is
    not counted, nor a field"""
    monkeypatch.setattr(python_syntax, "_CODE", _Counted(python_syntax._CODE))
    monkeypatch.setattr(python_syntax, "_TEXT_STOPS",
                        {key: _Counted(stops) for key, stops in python_syntax._TEXT_STOPS.items()})
    code = HOSTILE[shape](1000)
    monkeypatch.setattr(_Counted, "passed", 0)
    python_syntax._Lexer(code).run()
    assert len(code) // 4 <= _Counted.passed <= len(code), (_Counted.passed, len(code))
