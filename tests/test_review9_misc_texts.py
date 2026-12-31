"""Review round 9, R7: a "code too complex" parse_error gets actionable advice.

The advice for every Python parse failure used to be "fix the syntax error, then check again". When a normal large
data file timed out in a trial parse on a slow machine, that sentence gave the user nothing to act on. Now, when the reason starts
with "code too complex":
- limit-dependent cases (the exception has transient=True: trial-parse timeout, memory overrun, abnormal
  subprocess exit): suggest raising HEADRACE_PARSE_TIMEOUT / HEADRACE_PARSE_MEMORY_MB, and exempting genuinely
  generated files with ignore_patterns;
- definitive cases (an import name rejected outright as too long, transient=False): say directly to shorten the
  name (real code never contains such names).
The advice for syntax, encoding and other causes is unchanged (nesting too deep and a MemoryError that does not
start with "code too complex" later got advice of their own, see test_review9_misc_advice.py and
test_review9_misc_memory.py). Exception classes of our own simulate both kinds of result (contract C9-1), and a
real long import is also run through.
"""
import pytest

from headrace import utils
from headrace.checkers.base import parse_python
from headrace.core import CoreChecker

OLD_SUGGESTION = ("fix the syntax errors, then check again; when parsing fails, the naming, dependency, duplication, and "
                  "other checks cannot be performed")
LONG_IMPORT = "import " + ".".join(["seg"] * 400) + "\n"


class TransientComplexity(MemoryError):
    transient = True


class SettledComplexity(MemoryError):
    transient = False


def raising(monkeypatch, error):
    def fake(source, filename="<unknown>"):
        raise error
    monkeypatch.setattr(utils, "parse_python_ast", fake)


@pytest.mark.parametrize("detail", [
    "code too complex: trial parse exceeded 5 seconds",
    "code too complex: trial parse used more than 1024 MB of memory",
    "code too complex: the interpreter crashed during the trial parse (signal 9)",
])
def test_limit_failure_suggests_raising_limits_or_ignoring(monkeypatch, detail):
    raising(monkeypatch, TransientComplexity(detail))
    tree, violation = parse_python("x = 1\n", "pkg/table.py")
    assert tree is None and violation.type == "parse_error"
    assert detail in violation.message
    text = violation.suggestion
    assert "HEADRACE_PARSE_TIMEOUT" in text and "HEADRACE_PARSE_MEMORY_MB" in text
    assert "ignore_patterns" in text
    assert "syntax" not in text and "shorten" not in text


def test_long_import_suggests_shortening_the_name(monkeypatch):
    raising(monkeypatch, SettledComplexity("code too complex: a name in the import statement has more than 256 segments"))
    _, violation = parse_python("x = 1\n", "pkg/z.py")
    text = violation.suggestion
    assert "shorten" in text and "real code contains no such" in text
    assert "HEADRACE_PARSE" not in text and "syntax" not in text


def test_real_long_import_through_the_checker(monkeypatch, tmp_path):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", LONG_IMPORT, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "code too complex" in errors[0].message
    assert "shorten" in errors[0].suggestion


@pytest.mark.parametrize("error", [
    SyntaxError("invalid syntax"),
    ValueError("source code string cannot contain null bytes"),
    # RecursionError (nesting too deep) now gets advice to split, see test_review9_misc_advice.py;
    # a MemoryError that does not start with "code too complex" (4 MB limit, parse thread, no message) has advice of its
    # own, see test_review9_misc_memory.py
])
def test_other_causes_keep_the_old_suggestion(monkeypatch, error):
    raising(monkeypatch, error)
    _, violation = parse_python("x = 1\n", "pkg/a.py")
    assert violation.suggestion == OLD_SUGGESTION


def test_real_syntax_error_keeps_the_old_suggestion():
    _, violation = parse_python("def f(:\n", "pkg/a.py")
    assert violation.suggestion == OLD_SUGGESTION


def test_bad_encoding_keeps_the_old_suggestion(tmp_path):
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code(
        "pkg/a.py", "# -*- coding: no-such-codec -*-\nx = 1\n", {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert errors and all(v.suggestion == OLD_SUGGESTION for v in errors)


def test_real_trial_limit_failure_through_the_checker(monkeypatch, tmp_path):
    """A real trial parse over its limit (memory limit 1 MB, a normal data file of about 1.2 MB)"""
    from headrace import parse_isolation
    table = "DATA = [\n" + "".join(f"    {i},\n" for i in range(110000)) + "]\n"
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    monkeypatch.setenv("HEADRACE_PARSE_MEMORY_MB", "1")
    try:
        parse_isolation.guard(table)
    except MemoryError as e:
        assert getattr(e, "transient", None) is True, "a trial parse over the memory limit is an indefinite result (contract C9-1)"
    else:
        pytest.skip("cannot start the trial-parse subprocess on this machine; trial parse falls back to direct parsing")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/table.py", table, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "code too complex" in errors[0].message
    assert "HEADRACE_PARSE_MEMORY_MB" in errors[0].suggestion
