"""Review round 9 supplement (9d): for a parse_error whose advice has no recognizable category, pre_flight_check no
longer always says "fix the syntax errors first".

parse_error_recommendation determines the category from the start of the advice text (_advice_kind).
Unrecognized advice used to be treated as a syntax problem across the board, yet when parsing succeeds and the
check itself fails because the syntax tree is too deep (too_complex_violation in core, advising
"split up overly long or deeply nested expressions"), the code has no syntax error, while pre_flight_check said
"the code cannot be parsed; fix the syntax errors first". Now unrecognized non-empty advice is passed through as is
(minus the closing note common to all categories), and only empty advice is still treated as a syntax problem.
"""
import pytest

from headrace.checkers import base
from headrace.checkers.base import Violation, parse_error_recommendation, too_complex_violation
from headrace.checkers.duplication import DuplicationChecker
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool

SYNTAX_RECOMMENDATION = "the code cannot be parsed; fix the syntax errors first"
CHECK_FAILED_ADVICE = "split up overly long or deeply nested expressions"


@pytest.mark.parametrize("error", [RecursionError("maximum recursion depth exceeded"), MemoryError()],
                         ids=["recursion", "memory"])
def test_check_failure_gets_its_own_advice(error):
    violation = too_complex_violation("pkg/a.py", error)
    assert violation.type == "parse_error"
    assert parse_error_recommendation(violation) == CHECK_FAILED_ADVICE


def test_unrecognized_advice_is_returned_without_the_common_tail():
    violation = Violation(type="parse_error", severity="error", message="x",
                          suggestion="try another approach; " + base._SKIPPED_CHECKS)
    assert parse_error_recommendation(violation) == "try another approach"


@pytest.mark.parametrize("suggestion", ["", None])
def test_empty_advice_still_means_fix_the_syntax(suggestion):
    violation = Violation(type="parse_error", severity="error", message="x", suggestion=suggestion)
    assert parse_error_recommendation(violation) == SYNTAX_RECOMMENDATION


def test_syntax_advice_keeps_its_recommendation():
    violation = base.python_parse_error("pkg/a.py", 1, "invalid syntax")
    assert parse_error_recommendation(violation) == SYNTAX_RECOMMENDATION


def test_pre_flight_when_the_check_itself_fails(tmp_path, monkeypatch):
    """The real path: parsing succeeds, the syntax tree is too deep for duplicate detection (made to raise
    RecursionError here), and core records a too_complex_violation"""
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")

    def deep(self, *args, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")
    monkeypatch.setattr(DuplicationChecker, "check", deep)
    result = PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": "src/pkg/x.py", "code": "x = 1\n"})
    assert result["go_ahead"] is False
    errors = [v for v in result["violations"] if v["type"] == "parse_error"]
    assert len(errors) == 1 and "to complete the check" in errors[0]["message"]
    assert result["recommendations"][0] == CHECK_FAILED_ADVICE
    assert SYNTAX_RECOMMENDATION not in result["recommendations"]
