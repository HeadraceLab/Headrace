"""Review round 9 supplement (9b): advice for "code too complex" and for nesting too deep.

Parse isolation reports excessive recursion in the subprocess (a definitive result independent of the limits,
transient=False, with "nesting too deep" in the reason) separately from running out of memory (limit-dependent,
transient=True). The advice used to distinguish only two cases, limit-dependent and import name too long:
- nesting too deep got "shorten the name" or "raise the limits" (useless against recursion);
- a reason with no transient attribute and no recognizable category was always described as an import name that
  is too long;
- a RecursionError from direct parsing in this process (also nesting too deep) was described as "fix the syntax error";
- pre_flight_check said "fix the syntax errors first" for every parse_error, and the parse_error fixes from explain_violation did
  not mention the limits, exemption or shortening the name.
Here exception classes of our own simulate the parse isolation verdicts (contract C9-1), and real inputs are also
run through each path.
"""
import re
import sys

import pytest

from headrace import utils
from headrace.checkers.base import parse_python
from headrace.core import CoreChecker
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.explain_tools import ExplainViolationTool

# English messages use ASCII punctuation: no full-width or CJK punctuation
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
SYNTAX_RECOMMENDATION = "the code cannot be parsed; fix the syntax errors first"
LONG_IMPORT = "import " + ".".join(["seg"] * 400) + "\n"
DEEP = "x = 1" + " + 1" * 200000 + "\n"          # from 3.11 on, direct parsing raises RecursionError; 3.10 parses it in the big-stack thread
# From 3.12 on, the parser's own nesting limit raises MemoryError (Parser stack overflowed), which is also nesting
# too deep; before 3.12 it is a MemoryError with no message, indistinguishable from genuinely running out of memory
PARSER_STACK = "Parser stack overflowed - Python source too complex to parse"
DEEP_UNARY = "x = " + "-" * 10000 + "1\n"
BEFORE_311 = sys.version_info < (3, 11)
BEFORE_312 = sys.version_info < (3, 12)
DEEP_INPUTS = [
    pytest.param(DEEP, id="recursion-error", marks=pytest.mark.skipif(
        BEFORE_311, reason="3.10 can parse such an expression in the big-stack thread")),
    pytest.param(DEEP_UNARY, id="parser-stack", marks=pytest.mark.skipif(
        BEFORE_312, reason="before 3.12 the parser's nesting limit raises a MemoryError with no message, "
                           "so nesting too deep cannot be told apart")),
]
NESTING_DETAIL = "code too complex: nesting too deep (beyond the interpreter's recursion limit)"
LIMIT_DETAIL = "code too complex: trial parse exceeded 5 seconds"
LIMIT_SETTINGS = ("HEADRACE_PARSE_TIMEOUT", "HEADRACE_PARSE_MEMORY_MB")


class TransientComplexity(MemoryError):
    transient = True


class SettledComplexity(MemoryError):
    transient = False


def raising(monkeypatch, error):
    def fake(source, filename="<unknown>"):
        raise error
    monkeypatch.setattr(utils, "parse_python_ast", fake)


def suggestion_for(monkeypatch, error):
    raising(monkeypatch, error)
    tree, violation = parse_python("x = 1\n", "pkg/a.py")
    assert tree is None and violation.type == "parse_error"
    return violation.suggestion


def assert_nesting_advice(text):
    assert "nesting too deep" in text and "split up" in text
    assert not any(name in text for name in LIMIT_SETTINGS), text     # raising the limits does not help against recursion
    assert "shorten" not in text and "syntax" not in text


# ---------- checkers/base.py: the suggestion on the violation itself ----------


@pytest.mark.parametrize("error", [
    SettledComplexity(NESTING_DETAIL),
    SettledComplexity("code too complex: nesting too deep"),
    RecursionError("maximum recursion depth exceeded during ast construction"),
    MemoryError(PARSER_STACK),
], ids=["isolation", "short-wording", "direct-parse", "parser-stack"])
def test_deep_nesting_suggests_splitting_not_raising_limits(monkeypatch, error):
    assert_nesting_advice(suggestion_for(monkeypatch, error))


def test_other_memory_errors_are_not_called_nesting(monkeypatch):
    """A MemoryError that does not start with "code too complex" and is not a parser stack overflow (for example the 4 MB
    limit on 3.10) is not described as nesting too deep (see test_review9_misc_memory.py for their own advice)"""
    text = suggestion_for(monkeypatch, MemoryError("source exceeds 4 MB, Python 3.10 cannot safely parse it"))
    assert "nesting too deep" not in text and "split up" not in text and "syntax" not in text


def test_nesting_wording_wins_only_for_settled_conclusions(monkeypatch):
    """A transient=True verdict depends on the limits (even when the reason mentions nesting), so raising the
    limits is suggested as usual"""
    text = suggestion_for(monkeypatch, TransientComplexity("code too complex: deeply nested code used more than 1024 MB of memory in the trial parse"))
    assert all(name in text for name in LIMIT_SETTINGS)
    assert "split up" not in text


def test_unclassified_reason_without_flag_is_not_called_a_long_name(monkeypatch):
    """With no transient attribute and neither "import statement" nor "nesting too deep" in the reason, it cannot be concluded that the
    import name is too long: all remedies are listed"""
    text = suggestion_for(monkeypatch, MemoryError(LIMIT_DETAIL))
    assert all(name in text for name in LIMIT_SETTINGS)
    assert "ignore_patterns" in text and "split up" in text and "shorten" in text
    assert not text.startswith("a module name in the import statement has too many segments")


def test_long_import_still_suggests_shortening(monkeypatch):
    text = suggestion_for(monkeypatch, SettledComplexity("code too complex: a name in the import statement has more than 256 segments"))
    assert text.startswith("a module name in the import statement has too many segments") and "shorten" in text
    assert "split up" not in text and "HEADRACE_PARSE" not in text


@pytest.mark.parametrize("code", DEEP_INPUTS)
def test_real_direct_parse_recursion_error(monkeypatch, tmp_path, code):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "off")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/deep.py", code, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1
    assert_nesting_advice(errors[0].suggestion)


@pytest.mark.parametrize("code", DEEP_INPUTS)
def test_real_trial_recursion_is_reported_as_nesting(monkeypatch, tmp_path, code):
    """all level: parse isolation reports the nesting limit hit in the subprocess as "nesting too deep"
    (transient=False)"""
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "all")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/deep.py", code, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1
    assert "nesting too deep" in errors[0].message, errors[0].message
    assert_nesting_advice(errors[0].suggestion)


# ---------- pre_flight_check recommendations ----------


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def gate(project, code="x = 1\n"):
    return PreFlightCheckTool().execute(Headrace(str(project)), {"file_path": "src/pkg/x.py", "code": code})


def first_recommendation(result):
    assert result["go_ahead"] is False
    assert any(v["type"] == "parse_error" for v in result["violations"])
    text = result["recommendations"][0]
    assert text != SYNTAX_RECOMMENDATION and "syntax" not in text
    assert not FULL_WIDTH.search(text), text
    return text


def test_pre_flight_long_import_recommends_shortening(project, monkeypatch):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    text = first_recommendation(gate(project, LONG_IMPORT))
    assert "too complex" in text and "shorten" in text


def test_pre_flight_limit_failure_recommends_limits_or_ignoring(project, monkeypatch):
    raising(monkeypatch, TransientComplexity(LIMIT_DETAIL))
    text = first_recommendation(gate(project))
    assert all(name in text for name in LIMIT_SETTINGS) and "enforcement.ignore_patterns" in text


@pytest.mark.parametrize("error", [SettledComplexity(NESTING_DETAIL), RecursionError("maximum recursion depth")],
                         ids=["isolation", "direct-parse"])
def test_pre_flight_deep_nesting_recommends_splitting(project, monkeypatch, error):
    raising(monkeypatch, error)
    assert_nesting_advice(first_recommendation(gate(project)))


def test_pre_flight_syntax_error_keeps_its_recommendation(project):
    result = gate(project, "def broken(:\n")
    assert result["recommendations"][0] == SYNTAX_RECOMMENDATION
    assert sum("too complex" in text for text in result["recommendations"]) == 0


def test_pre_flight_bad_encoding_keeps_the_syntax_recommendation(project):
    result = gate(project, "# -*- coding: no-such-codec -*-\nx = 1\n")
    assert result["recommendations"][0] == SYNTAX_RECOMMENDATION


# ---------- explain_violation fixes for parse_error ----------


def parse_error_fixes(tmp_path):
    result = ExplainViolationTool().execute(Headrace(str(tmp_path)),
                                            {"violation_type": "parse_error", "message": NESTING_DETAIL})
    return result["fixes"]


def test_explain_parse_error_covers_every_too_complex_cause(tmp_path):
    fixes = parse_error_fixes(tmp_path)
    long_name = [f for f in fixes if "256 segments" in f]
    # The fix for a MemoryError with no message also mentions nesting too deep, so it is excluded; the old
    # catch-all fix (split overly long or deeply nested expressions) must be counted if it comes back
    nesting = [f for f in fixes if "nesting too deep" in f and "MemoryError" not in f]
    limits = [f for f in fixes if "HEADRACE_PARSE_TIMEOUT" in f]
    assert len(long_name) == 1 and "shorten the name" in long_name[0]
    assert len(nesting) == 1 and "split up" in nesting[0] and "does not help" in nesting[0]
    assert not any(name in nesting[0] for name in LIMIT_SETTINGS)
    assert len(limits) == 1 and "HEADRACE_PARSE_MEMORY_MB" in limits[0]
    assert any("enforcement.ignore_patterns" in f for f in fixes)


def test_explain_parse_error_keeps_the_syntax_and_encoding_fixes(tmp_path):
    fixes = parse_error_fixes(tmp_path)
    assert "fix the syntax error at the line number given in the message" in fixes
    assert any("encoding declaration" in f for f in fixes)
    for text in fixes:
        assert not FULL_WIDTH.search(text), text
