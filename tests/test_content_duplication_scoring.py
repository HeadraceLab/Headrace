"""Design test B-6 (unit part): a duplicate_content finding carries 0 points at info through core.violation_points

The gate-by-gate part (check_new_code, check_file, CLI check, pre_flight_check, the enforcement layer) is in
tests/test_content_duplication_gates.py.
"""
import pytest

from headrace.checkers.base import Violation
from headrace.core import (SEVERITY_SCORES, ZERO_POINT_INFO_TYPES, decide, risk_score_of, violation_points)


def _finding(severity="info", type_="duplicate_content"):
    return Violation(type=type_, severity=severity, message="function 'f' has the same body", line=1, file="a.py")


def test_the_zero_point_types_are_the_duplicate_body_finding():
    assert ZERO_POINT_INFO_TYPES == ("duplicate_content",)


def test_a_duplicate_body_finding_at_info_carries_no_points():
    assert violation_points(_finding()) == 0


@pytest.mark.parametrize("severity, points", [("warning", 10), ("error", 30)])
def test_a_raised_duplicate_body_finding_scores_normally(severity, points):
    assert violation_points(_finding(severity)) == points == SEVERITY_SCORES[severity]


@pytest.mark.parametrize("type_", ["size", "naming", "duplication", "pattern"])
def test_other_info_findings_still_carry_five_points(type_):
    assert violation_points(_finding("info", type_)) == 5


def test_an_unknown_severity_carries_no_points():
    assert violation_points(_finding("note")) == 0


def test_twenty_info_findings_leave_the_score_and_the_verdict_unchanged():
    findings = [_finding() for _ in range(20)]
    assert risk_score_of(findings) == 0
    assert decide(findings) == decide([]) == (0, True, "low")
    other = [_finding("warning", "naming")]
    assert risk_score_of(findings + other) == risk_score_of(other) == 10
    assert decide(findings + other) == decide(other)


def test_the_score_sums_violation_points_and_caps_at_100():
    findings = [_finding("warning")] * 5 + [_finding("info", "size")] * 3 + [_finding()] * 4
    assert risk_score_of(findings) == 65
    assert risk_score_of([_finding("error")] * 4) == 100
