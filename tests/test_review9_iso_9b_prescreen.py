"""Review round 9 follow-up (9b, parse isolation): how the import-name pre-screen splits and counts names.

- Names are split only at , ( and ). The alias after as and the names after import in a from statement have
  no dots, so there is no need to split at as / import. Splitting at word boundaries (\\b) can be bypassed with
  Unicode: when a character that belongs to identifiers but is not \\w (combining marks such as U+0301,
  U+00B7, U+203F and so on) sits right before as / import, the word boundary falls in the middle of the name,
  and one very long name is cut into several pieces, none of which reaches the threshold.
- Streaming count: no list of substrings is built (re.split would create millions of small strings in the MCP
  server process, using about 19 times the source size in memory). For a 10 MB-scale input of "many short
  names + one long name", the pre-screen's peak memory stays far below the source size, and its time stays
  linear.
- A SEC-2 case that name splitting had hidden: with \\r-only line endings an import statement ends at \\r, so
  dots on the following lines do not count toward the import name (the previous round's cases contained
  commas or parentheses, which split the name even when only \\n was recognised, so removing \\r recognition
  went undetected).
"""
import ast
import random
import re
import tracemalloc

import pytest

from _timing import in_turn
from headrace import parse_isolation as iso
from headrace import prescreen
from headrace import utils


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def no_child(monkeypatch):
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))


def _rejected_as_definite(source):
    with pytest.raises(MemoryError, match="import statement") as info:
        utils.parse_python_ast(source, "z.py")
    assert info.value.transient is False


def _single_name_dots(source):
    """Uses ast to confirm that source is one import statement with a single name; returns its number of dots"""
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.ImportFrom):
        return statement.module.count(".") + statement.level
    assert len(statement.names) == 1
    return statement.names[0].name.count(".")


# Characters that belong to identifiers (XID_Continue) but are not regex \w (2450 on 3.12)
_WORD = re.compile(r"\w")
IDENTIFIER_NON_WORD = [c for c in map(chr, range(0x80, 0x110000)) if ("a" + c).isidentifier() and not _WORD.match(c)]
_SEGMENT = ".b" * 200


# ---------- Names split only at , ( ): a Unicode word boundary must not cut a name apart ----------

@pytest.mark.parametrize("piece", ["x́as", "x·as", "x‿import", "áimport"],
                         ids=["combining-acute-as", "middle-dot-as", "undertie-import", "combining-acute-import"])
def test_unicode_word_boundary_inside_a_name_is_not_a_separator(no_child, piece):
    """The reviewer's form: one segment of the name ends with such a character plus as / import, and ast still
    treats it as a single name"""
    source = "import a" + (_SEGMENT + "." + piece) * 2 + _SEGMENT + "\n"
    assert _single_name_dots(source) >= iso.DOTTED_SEGMENTS
    assert iso.looks_expensive(source) is True
    _rejected_as_definite(source)


@pytest.mark.parametrize("piece", ["x·import", "x́as", "x⁀as"],
                         ids=["middle-dot-import", "acute-as", "character-tie-as"])
def test_unicode_word_boundary_inside_a_from_module_is_not_a_separator(no_child, piece):
    source = "from a" + (_SEGMENT + "." + piece) * 2 + _SEGMENT + " import c\n"
    assert _single_name_dots(source) >= iso.DOTTED_SEGMENTS
    assert iso.looks_expensive(source) is True
    _rejected_as_definite(source)


@pytest.mark.parametrize("keyword", ["as", "import"])
def test_no_identifier_character_lets_a_keyword_split_a_name(keyword):
    """Exhaustive: with any such character inside a name and followed directly by as / import, the name must not
    be split (301 dots; once split, neither piece reaches the threshold)"""
    assert len(IDENTIFIER_NON_WORD) > 2000
    missed = [f"U+{ord(c):04X}" for c in IDENTIFIER_NON_WORD
              if not iso._has_long_import("import a" + _SEGMENT + ".x" + c + keyword + ".b" * 100 + "\n")]
    assert missed == []


@pytest.mark.parametrize("source", [
    "import a.b as c, d.e as f\n" * 300,
    "import " + ", ".join(["a.b as c, d.e as f"] * 200) + "\n",              # 400 dots in one statement
    "import " + "a.b as c, \\\n    " * 200 + "d.e as f\n",                    # line continuation
    "from a.b import (c, d)\n" * 300,
    "from a.b import (c as d, e as f)\n" + "x = o" + ".a" * 300 + "\n",
    "from a.b import c as d, e; x = o" + ".a" * 300 + "\n",
    "import a.b as á́s, c.d as x·import\n" * 300,            # non-ASCII aliases
], ids=["as-lines", "as-one-statement", "as-backslash", "from-parens", "from-parens-then-attributes",
        "from-as-semicolon", "non-ascii-aliases"])
def test_ordinary_imports_are_not_rejected(no_child, source):
    assert iso.looks_expensive(source) is False
    assert utils.parse_python_ast(source, "m.py").body


# ---------- Streaming count: no list of substrings ----------

_MB = 1024 * 1024


def _many_short_then_long(size=10 * _MB):
    return "import " + "ab," * (size // 3) + "a" + ".b" * 300 + "\n"


def _many_short_dotted(size=10 * _MB):
    return "import " + "a.b," * (size // 4) + "c\n"


def _many_dotted_segments_without_separators_between_statements():
    return ("import " + "a.b, " * 20000 + "c\n") * 100


def _peak_increase(func):
    """Peak increase (bytes) in memory allocated by Python while func runs"""
    started = not tracemalloc.is_tracing()
    if started:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        result = func()
        return result, tracemalloc.get_traced_memory()[1] - before
    finally:
        if started:
            tracemalloc.stop()


@pytest.mark.parametrize("build, expected", [
    (_many_short_then_long, True),
    (_many_short_dotted, False),
    (_many_dotted_segments_without_separators_between_statements, False),
], ids=["many-short-then-long", "many-short-dotted", "many-statements"])
def test_prescreen_memory_stays_far_below_source_size(build, expected):
    source = build()
    assert len(source) > 9 * _MB
    found, peak = _peak_increase(lambda: iso._has_long_import(source))
    assert found is expected
    assert peak < len(source) // 4, f"peak {peak / _MB:.1f} MB, source {len(source) / _MB:.1f} MB"


def test_guard_rejects_a_huge_import_without_copying_it(monkeypatch):
    """Through guard (the real path at the default level): the rejection is a definitive result, and memory
    again stays far below the source size"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))
    source = _many_short_then_long()

    def guard():
        with pytest.raises(MemoryError, match="import statement") as info:
            iso.guard(source)
        return info.value
    error, peak = _peak_increase(guard)
    assert error.transient is False
    assert peak < len(source) // 4, f"peak {peak / _MB:.1f} MB, source {len(source) / _MB:.1f} MB"


@pytest.mark.parametrize("build, expected", [
    (_many_short_then_long, True),
    (_many_short_dotted, False),
    (lambda size=10 * _MB: "import " + "a.," * (size // 3) + "x\n", False),           # a dot in every name
    (lambda size=10 * _MB: "import " + ("a." * 255 + "c,") * (size // 512) + "\n", False),   # every name one dot short
    (lambda size=10 * _MB: "import " + "á·," * (size // 2) + "a" + ".b" * 300 + "\n", True),  # non-ASCII
], ids=["many-short-then-long", "many-short-dotted", "dot-in-every-name", "just-below-everywhere", "non-ascii"])
def test_prescreen_time_stays_linear(build, expected):
    """A single 10 MB import: measured at 0.2-0.3 seconds, mostly spent finding the end of the statement; a
    quadratic implementation would take hours. It takes at most 8 times the same shape at a quarter of the size (the
    fastest of five runs through tests/_timing.py, taken in turn, the baseline counted as at least 100 ms)
    (AZL-41: in place of an absolute bound, which a matrix lane's load comes within a factor of three of)"""
    source = build()
    assert iso._has_long_import(source) is expected
    quarter = build(10 * _MB // 4)
    took_quarter, took_whole = in_turn(lambda: iso._has_long_import(quarter), lambda: iso._has_long_import(source))
    assert took_whole < 8 * max(took_quarter, 0.1), (took_quarter, took_whole)


def _reference_has_long_name(text, threshold):
    """Reference: split at , ( ) and count the dots in each piece"""
    return max(piece.count(".") for piece in re.split(r"[,()]", text)) >= threshold


@pytest.mark.parametrize("chunk", [1, 2, 3, 5, 8, 64, 64 * 1024])
def test_streaming_count_matches_splitting(monkeypatch, chunk):
    """Chunked streaming count agrees case by case with "split, then count" (with tiny chunks a run of dots
    spans many chunks; the threshold is lowered so that random input often reaches it)"""
    rng = random.Random(chunk)
    alphabet = ["."] * 6 + [",", "(", ")", "a", "b", " ", "\\", "\n", "·", "́", "é", "\U0001f600",
                            "\ud800", "#", ";"]
    monkeypatch.setattr(prescreen, "_SCAN_CHUNK", chunk)
    for _ in range(3000):
        threshold = rng.randint(1, 7)
        monkeypatch.setattr(prescreen, "DOTTED_SEGMENTS", threshold)
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 48)))
        start = rng.randint(0, len(text))
        end = rng.randint(start, len(text))
        expected = _reference_has_long_name(text[start:end], threshold)
        assert (iso._scan_names(text, start, end) == iso._NAME_LONG) is expected, (ascii(text), start, end, threshold)


# ---------- SEC-2: with \r-only line endings, an import statement ends at \r (no commas or parentheses on later lines) ----------

@pytest.mark.parametrize("source", [
    "import os\r" + "v = 0.5\r" * 300,
    "import os\rx = a" + ".b" * 300 + "\r",
    "from a import b\rx = c" + ".d" * 300 + "\r",
    "import os\r\n" + "v = 0.5\r\n" * 300,
], ids=["cr-then-floats", "cr-then-attribute-chain", "from-cr-then-attribute-chain", "crlf-then-floats"])
def test_cr_ends_the_import_statement(no_child, source):
    """If only \\n were recognised, the dots on every following line would count toward the single name os (or
    the from statement's module)"""
    assert iso.looks_expensive(source) is False
    assert utils.parse_python_ast(source, "m.py").body
