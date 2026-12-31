"""Review round 9, second follow-up (9c, parse isolation): version boundaries of the parser's nesting limit.

- The MemoryError with the message "Parser stack overflowed" exists only from 3.12 on; on 3.10 and 3.11
  the parser raises a MemoryError with no message when nesting is too deep, which cannot be told apart from
  genuine memory exhaustion and can only be handled as out of memory (transient=True), with a note "before 3.12"
  in the reason.
- The recursion depth check while building the syntax tree (RecursionError) exists from 3.11 on: a chain of
  200,000 additions already raises RecursionError on 3.11, while 3.10 can parse it in the large-stack
  thread.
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


def _too_complex(source):
    with pytest.raises(MemoryError, match="^code too complex") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value


DEEP_UNARY = "x = " + "-" * 50000 + "1\n"


def test_parser_stack_message_exists_only_since_312(tmp_path):
    """The real subprocess script parses deeply nested unary operators on the current interpreter: from 3.12 on it
    reports nesting too deep (lag:5), before that it can only report out of memory (lag:4)"""
    done = subprocess.run([sys.executable, "-I", "-c", iso.CHILD_SCRIPT, str(iso.isolation_memory_limit_bytes()), "5"],
                          input=DEEP_UNARY.encode(), capture_output=True, cwd=str(tmp_path), timeout=60)
    expected = b"lag:5" if sys.version_info >= (3, 12) else b"lag:4"
    assert done.stdout.strip() == expected


@pytest.mark.skipif(sys.version_info >= (3, 12), reason="from 3.12 on the parser raises a MemoryError with a message; covered by another case")
def test_real_deep_nesting_before_312_is_out_of_memory_with_a_note(monkeypatch):
    """3.10 and 3.11: nesting too deep cannot be told apart from out of memory and is handled as out of memory
    (transient=True); the reason notes that the interpreter predates 3.12"""
    monkeypatch.setenv(iso.MODE_ENV, "all")
    error = _too_complex(DEEP_UNARY)
    assert "out of memory" in str(error) and "before 3.12" in str(error)
    assert "nesting too deep" not in str(error)
    assert error.transient is True


@pytest.mark.skipif(sys.version_info < (3, 12), reason="before 3.12 the parser raises a MemoryError with no message; covered by another case")
def test_memory_note_is_absent_since_312(monkeypatch):
    """From 3.12 on, the out-of-memory reason no longer carries the version note"""
    monkeypatch.setenv(iso.MODE_ENV, "all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import sys; sys.stdout.write('lag:4'); sys.exit(4)")
    error = _too_complex("x = 1\n")
    assert str(error) == "code too complex: out of memory during the trial parse"


@pytest.mark.skipif(sys.version_info < (3, 11), reason="recursion depth is checked while building the syntax tree from 3.11 on; "
                                                       "3.10 parses it in the large-stack thread")
def test_recursion_error_is_definite_since_311(monkeypatch):
    """A chain of 200,000 additions: the subprocess raises RecursionError on both 3.11 and 3.12, a definitive result"""
    monkeypatch.setenv(iso.MODE_ENV, "all")
    error = _too_complex("x = 1" + " + 1" * 200000 + "\n")
    assert "nesting too deep" in str(error)
    assert error.transient is False
