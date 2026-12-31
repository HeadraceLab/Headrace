"""Review round 9 follow-up (9b, parse isolation): classifying the verdicts of the trial parse subprocess.

- The subprocess reports separately: lag:4 out of memory (depends on the memory limit, transient=True); lag:5
  nesting too deep (RecursionError, and from 3.12 on the MemoryError "Parser stack overflowed" raised by the
  parser's own nesting limit; both are fixed interpreter limits, independent of the memory and time limits).
  For nesting too deep the parent raises TooComplex with transient=False, and the reason reads "nesting too deep".
  On 3.10 and 3.11 the parser raises a MemoryError with no message when nesting is too deep, which can only be
  handled as out of memory (version-boundary cases are in test_review9_iso_9c_trial.py).
"""
import subprocess
import sys

import pytest

from headrace import parse_isolation as iso
from headrace import utils


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def mode(monkeypatch):
    def set_mode(value):
        monkeypatch.setenv(iso.MODE_ENV, value)
    return set_mode


def _too_complex(source):
    with pytest.raises(MemoryError, match="^code too complex") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value


# ---------- Subprocess verdicts: out of memory and nesting too deep are reported separately ----------

def _child_verdict(tmp_path, raise_expression):
    """Runs the real subprocess script with only ast.parse replaced by one that raises the given exception
    (with an empty raise_expression it parses as usual)"""
    prefix = ""
    if raise_expression:
        prefix = f"import ast\ndef _fail(*args, **kwargs):\n    raise {raise_expression}\nast.parse = _fail\n"
    done = subprocess.run([sys.executable, "-I", "-c", prefix + iso.CHILD_SCRIPT,
                           str(iso.isolation_memory_limit_bytes()), "5"],
                          input=b"x = 1\n", capture_output=True, cwd=str(tmp_path), timeout=60)
    return done.stdout.strip()


@pytest.mark.parametrize("raise_expression, verdict", [
    ("", b"lag:0"),
    ("SyntaxError('invalid syntax')", b"lag:3"),
    ("ValueError('source code string cannot contain null bytes')", b"lag:3"),
    ("MemoryError()", b"lag:4"),
    ("RecursionError('maximum recursion depth exceeded during ast construction')", b"lag:5"),
    ("MemoryError('Parser stack overflowed - Python source too complex to parse')", b"lag:5"),
], ids=["ok", "syntax-error", "value-error", "out-of-memory", "recursion", "parser-stack"])
def test_child_reports_memory_and_nesting_separately(tmp_path, raise_expression, verdict):
    assert _child_verdict(tmp_path, raise_expression) == verdict


def test_nesting_verdict_is_definite(mode, monkeypatch):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import sys; sys.stdout.write('lag:5'); sys.exit(5)")
    error = _too_complex("x = 1\n")
    assert "nesting too deep" in str(error)
    assert error.transient is False


def test_memory_verdict_stays_transient(mode, monkeypatch):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import sys; sys.stdout.write('lag:4'); sys.exit(4)")
    error = _too_complex("x = 1\n")
    assert "out of memory" in str(error) and "nesting too deep" not in str(error)
    assert error.transient is True
    # On 3.10 and 3.11 the parser also raises a MemoryError with no message when nesting is too deep: the reason
    # adds a note about it
    assert ("before 3.12" in str(error)) is (sys.version_info < (3, 12))


@pytest.mark.skipif(sys.version_info < (3, 11), reason="recursion depth is checked while building the syntax tree from 3.11 on; "
                                                       "3.10 parses a chain of 200,000 additions in the large-stack thread")
def test_real_recursion_error_is_definite(mode):
    """A real subprocess: a very long chain of additions exceeds the recursion depth while building the tree"""
    mode("all")
    error = _too_complex("x = 1" + " + 1" * 200000 + "\n")
    assert "nesting too deep" in str(error)
    assert error.transient is False


_needs_parser_stack_message = pytest.mark.skipif(
    sys.version_info < (3, 12),
    reason="on 3.10 and 3.11 the parser raises a MemoryError with no message when nesting is too deep, "
           "handled as out of memory")


@_needs_parser_stack_message
def test_real_parser_stack_overflow_is_definite(mode):
    """A real subprocess: deeply nested unary operators hit the parser's fixed nesting limit"""
    mode("all")
    error = _too_complex("x = " + "-" * 50000 + "1\n")
    assert "nesting too deep" in str(error)
    assert error.transient is False


@_needs_parser_stack_message
def test_suspicious_mode_reports_deep_nesting_in_a_large_file(mode):
    """At the default level, source over 1 MB is trial-parsed first: nesting too deep is a definitive result
    there too"""
    mode("suspicious")
    source = "x = 1\n" * (iso.ISOLATE_ABOVE_CHARS // 6) + "y = " + "-" * 50000 + "1\n"
    error = _too_complex(source)
    assert "nesting too deep" in str(error)
    assert error.transient is False
