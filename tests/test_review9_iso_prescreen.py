"""Review round 9 (parse isolation): how the import-name length pre-screen counts.

- SEC-2: a logical line must end at \\n, \\r\\n and \\r alike (Python accepts all three); a valid file that uses
  \\r line endings alone must not be treated as one single line; backslash continuation works with all three
  line endings; a form feed is in-line whitespace, not a line break (so str.splitlines boundaries cannot be used).
- R3: only the import statement itself is examined (it ends at ; or #), and dots are counted within a single name
  (names are separated by , ( ) alone, see test_review9_iso_9b_prescreen.py; the leading dots of a relative import
  count toward the name after from); a single name is suspicious only with DOTTED_SEGMENTS or more dots.
  The counting must stay linear.
"""
import argparse
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
from headrace import utils
from _timing import fastest as _fastest


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)


def _cr(text: str) -> str:
    """Switch to \\r-only line endings (the classic Mac style)"""
    return text.replace("\r\n", "\n").replace("\n", "\r")


# A small module with an import at the top followed by attribute chains with 260 dots in total
ATTRIBUTE_MODULE = "import os\n\n" + "".join(f"def f{i}(o):\n    return o.a.b.c.d\n" for i in range(65))


# ---------- SEC-2: \r-only line endings ----------

@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_legal_module_is_not_suspicious_with_any_newline(newline):
    source = ATTRIBUTE_MODULE.replace("\n", newline)
    assert iso.looks_expensive(source) is False


def test_cr_only_stdlib_module_is_not_rejected(monkeypatch):
    """A stdlib module with many attribute chains, switched to \\r line endings, still parses at the default
    level (the same conclusion as the off level)"""
    source = _cr(Path(argparse.__file__).read_text(encoding="utf-8"))
    assert iso.looks_expensive(source) is False
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    assert utils.parse_python_ast(source, "argparse.py").body


@pytest.mark.parametrize("source", [
    "import a" + ".b" * 300 + "\r",
    "x = 1\rimport a" + ".b" * 300 + "\rx = 2\r",
    "import a" + ".\\\rb" * 300 + "\r",                       # backslash continuation with \r line endings
    "import a" + ".\\\r\nb" * 300 + "\r\n",                   # backslash continuation with \r\n line endings
    "import a" + ".\\\nb" * 300 + "\n",                       # backslash continuation with \n line endings
    "import " + ".\x0c".join(["a"] * 300) + "\r",             # a form feed is in-line whitespace: still one name
    "from a" + ".b" * 300 + " import c\r",
], ids=["cr", "cr-middle", "cr-backslash", "crlf-backslash", "lf-backslash", "formfeed", "from-cr"])
def test_long_import_is_still_rejected_with_any_newline(monkeypatch, source):
    assert iso.looks_expensive(source) is True
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))
    with pytest.raises(MemoryError, match="import statement"):
        utils.parse_python_ast(source, "z.py")


def test_cr_only_prescreen_stays_linear():
    """With \\r line endings each import is counted only up to its own line end: 1500 imports, each one segment
    short, are not rejected by the dot rule and do not take quadratic time (each one's 2 MB estimate exceeds
    the 1 MB budget, so the rejection is by budget rather than by segment count; hence this checks
    _has_long_import). Four times the imports in at most eight times the time (fastest of five, the baseline at
    least 100 ms), and 1500 imports under half a second"""
    make = lambda count: ("import a" + ".b" * 255 + "\r") * count + "x = 1\r"  # noqa: E731
    text = make(1500)
    assert iso._has_long_import(text) is False
    small, large = _fastest(lambda: iso.looks_expensive(make(375))), _fastest(lambda: iso.looks_expensive(text))
    assert large < 0.5, large
    assert large < 8 * max(small, 0.1), (small, large)


# ---------- R3: count only the dots within a single name ----------

@pytest.mark.parametrize("source", [
    "import numpy as np; DATA = [" + "0.5, " * 400 + "]\n",                 # data after a semicolon
    "import os  # " + "a." * 300 + "\n",                                     # comment at the end of the import line
    "import " + ", ".join(["a.b"] * 300) + "\n",                             # many short names
    "import " + ", ".join(f"a.b.c as x{i}" for i in range(200)) + "\n",       # many names with as
    "import " + ", \\\n    ".join(["a.b.c"] * 200) + "\n",                  # many names with backslash continuation
    "from . import x; DATA = [" + "1.5, " * 300 + "]\n",
    "from a.b import (c, d)  # " + "." * 300 + "\n",
    "import os; import sys; x = " + " + ".join(["o.a.b"] * 200) + "\n",
], ids=["semicolon-data", "trailing-comment", "many-names", "many-as", "many-names-backslash",
        "from-dot-semicolon", "from-parens-comment", "semicolon-attributes"])
def test_dots_outside_a_single_name_are_not_counted(monkeypatch, source):
    assert iso.looks_expensive(source) is False
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))
    assert utils.parse_python_ast(source, "m.py").body


def test_name_just_below_the_dot_threshold_is_rejected_by_the_budget(monkeypatch):
    """One dot short (255) is not rejected by the dot rule. Its estimate (255 × 512 characters × 16 = 2 MB) is not
    below the 1 MB budget, so it is rejected outright by budget (since int-iso; under iso-313 it was trial-parsed
    first), with no subprocess, and the reason names the budget rather than the segment count"""
    source = "import a" + ".b" * 255 + "\n"
    assert iso._has_long_import(source) is False
    assert iso._scan_imports(source) == iso._NAME_HEAVY
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB") as info:
        utils.parse_python_ast(source, "m.py")
    assert "segments" not in str(info.value) and info.value.transient is False


@pytest.mark.parametrize("source", [
    "import a" + ".b" * 256 + "\n",                                          # exactly at the threshold
    "import x, y as z, a" + ".b" * 300 + "\n",                               # other names before it
    "import " + "x, " * 1000 + "a" + ".b" * 300 + "\n",
    "import a" + ".b" * 300 + " as c\n",
    "from " + "." * 100 + "a" + ".b" * 200 + " import c\n",                  # leading dots of a relative import count toward the name
    "from" + "." * 300 + "import c\n",
    "from . a" + " . b" * 300 + " import c\n",
    "import a" + ".\\\nb" * 300 + "\n",                                     # backslash continuation
    "import a" + ".\\\rb" * 300 + "\r",                                     # continuation with \r line endings
    "if x: import a" + ".b" * 300 + "; y = 1  # comment\n",
], ids=["exactly", "after-names", "after-many-names", "with-as", "relative-dots", "only-dots", "spaces",
        "backslash", "cr-backslash", "colon-semicolon"])
def test_long_single_name_is_rejected(monkeypatch, source):
    assert iso.looks_expensive(source) is True
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))
    with pytest.raises(MemoryError, match="import statement"):
        utils.parse_python_ast(source, "z.py")


# (head, unit, count, tail, expected): the source is head + unit * count + tail
@pytest.mark.parametrize("head, unit, count, tail, expected", [
    ("", "import " + "a.b, " * 300 + "c\n", 300, "", False),                 # every statement must be split into names
    ("import ", "a.b, ", 200000, "c\n", False),                              # a single 1 MB import
    ("import ", "a.b, \\\n", 100000, "c\n", False),                         # many continuations
    ("import ", "a.b as c, ", 100000, "d\n", False),
    ("from ", "a.b import c, ", 100000, "d\n", False),
    ("", "import os; x = [" + "0.5, " * 300 + "]\n", 300, "", False),
    # Whitespace alone between two words is not a name boundary (conservative): such an import is a syntax error anyway
    ("import ", "a.b c.d ", 100000, "\n", True),
], ids=["many-statements", "one-huge", "continuations", "as", "imports-in-from", "semicolon-data", "words"])
def test_name_counting_stays_linear(head, unit, count, tail, expected):
    """The import-name rule alone (some inputs exceed 1 MB, which looks_expensive would flag as suspicious by size).
    Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms), and the
    full input under half a second"""
    source = head + unit * count + tail
    assert iso._has_long_import(source) is expected
    quarter = head + unit * (count // 4) + tail
    small, large = _fastest(lambda: iso._has_long_import(quarter)), _fastest(lambda: iso._has_long_import(source))
    assert large < 0.5, large
    assert large < 8 * max(small, 0.1), (small, large)
