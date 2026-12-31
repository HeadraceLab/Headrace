"""
Core score - the points of a check result and its verdict: the weights, the risk score, the verdict, its reason and
the counts per severity

Split out of core.py, which re-exports every name.
"""

import math
from typing import Dict, List, Optional, Tuple

from .baseline import counted
from .checkers.base import Violation
from .visible import count_noun, noun_for
from .core_findings import CAPPED_TYPES, FULL_TYPES, SCORE_CAP, ZERO_AT_INFO_TYPES, cap_applies, capped


SEVERITY_SCORES = {"error": 30, "warning": 10, "info": 5}


# The violation types that carry no points at info (design H1; the table's points rule ZERO_AT_INFO,
# core_findings): a duplicate_content finding is advisory at its default level, so the body check can be on by default
# without changing any file's verdict; at warning or error it scores normally
ZERO_POINT_INFO_TYPES = ZERO_AT_INFO_TYPES

# The violation types that say the file, or a path its check needs, cannot be used (queue row AZL-13, ruling U1; the
# table's points rule FULL): each such finding counts 100 points, so a file that could not be checked scores 100 at
# every entry point
FULL_POINT_TYPES = FULL_TYPES


def violation_points(violation: Violation) -> int:
    """The points one violation adds to the risk score: 100 for a type of FULL_POINT_TYPES, otherwise SEVERITY_SCORES
    by its severity (an unknown severity 0); 0 for a type of ZERO_POINT_INFO_TYPES at info or a finding the baseline
    knows (baseline.counted)"""
    if (violation.severity == "info" and violation.type in ZERO_POINT_INFO_TYPES) or not counted(violation):
        return 0
    return 100 if violation.type in FULL_POINT_TYPES else SEVERITY_SCORES.get(violation.severity, 0)


# The most points the duplicate-name findings (type duplication) of one file add to its risk score: the default of
# the duplication.max_score rules key, an integer from 0 to 100 (follow-up ruling X2 of 2026-11-13: one copied file
# no longer saturates the score; 100 gives the score of before); and the most points the size findings of one file
# add together, the default of size.max_score (design of the identities, section 4: 100, the score of before). The
# kinds they cap are the table's CAPPED ones (core_findings.capped), each by its cap key (CAP_DEFAULTS)
DUPLICATION_MAX_SCORE = 20
SIZE_MAX_SCORE = 100
CAP_DEFAULTS = {"duplication.max_score": DUPLICATION_MAX_SCORE, "size.max_score": SIZE_MAX_SCORE}


def _raw_points(violations: List[Violation]) -> Dict[str, int]:
    """The points of each violation type before the caps (violation_points summed per type)"""
    points: Dict[str, int] = {}
    for violation in violations:
        points[violation.type] = points.get(violation.type, 0) + violation_points(violation)
    return points


def _caps(duplication_max_score: int, size_max_score: int) -> Dict[str, int]:
    """cap key -> the cap of each capped kind, as the score functions take them"""
    return {"duplication.max_score": duplication_max_score, "size.max_score": size_max_score}


def score_points(violations: List[Violation], duplication_max_score: int = DUPLICATION_MAX_SCORE,
                 size_max_score: int = SIZE_MAX_SCORE) -> Dict[str, int]:
    """The points each violation type adds to the risk score (ruling A1 of 2026-11-20): violation_points summed per
    type, the duplicate-name findings (type duplication) together at most duplication_max_score and the size
    findings together at most size_max_score when it is below 100 (100, the default, counts them in full); the types
    with no points left out, the others highest first, then by name. Its sum, capped at 100, is the risk score."""
    points, caps = _raw_points(violations), _caps(duplication_max_score, size_max_score)
    for kind, key in capped():
        if kind in points and cap_applies(kind, caps[key]):  # size: 100 is no cap; duplication caps at any value
            points[kind] = min(points[kind], caps[key])
    return dict(sorted(((kind, n) for kind, n in points.items() if n > 0), key=lambda item: (-item[1], item[0])))


def risk_score_of(violations: List[Violation], duplication_max_score: int = DUPLICATION_MAX_SCORE,
                  size_max_score: int = SIZE_MAX_SCORE) -> int:
    """Risk score: error 30, warning 10, info 5 (0 for a duplicate_content finding at info, 100 for a file or path
    violation; violation_points), the duplicate-name findings adding at most duplication_max_score points together
    and the size findings at most size_max_score when it is below 100 (100, the default, counts them in full), summed
    and capped at SCORE_CAP: the sum of score_points. Every gate reaches the score through this
    function."""
    return min(sum(score_points(violations, duplication_max_score, size_max_score).values()), SCORE_CAP)


def passing_count(points: int, threshold: float) -> Optional[int]:
    """The most findings of points points each that a file with no other finding passes with (decide: it passes
    while its score, capped at SCORE_CAP, is below threshold): None when the score never reaches threshold (a threshold
    above SCORE_CAP), 0 when one finding alone reaches it. The sentences that say what a level means for the verdict
    (mcp_sections, docs/GUIDE.md, CONFIG) take their number from here (design K1, line C; the designer's answer 4 of
    2026-12-19)"""
    if threshold > SCORE_CAP:
        return None
    if points <= 0:
        return None if threshold > 0 else 0
    return max(math.ceil(threshold / points) - 1, 0)


# Names of the severity levels used in the summary
SEVERITY_NAMES = (("error", "error"), ("warning", "warning"), ("info", "info"))
# The plural of each severity's name, from visible's rule ("info" has none); core re-exports it (a stream holds core.py)
_SEVERITY_PLURALS = {severity: noun_for(2, name) for severity, name in SEVERITY_NAMES if noun_for(2, name) != name}


def severity_counts_text(violations: List[Violation]) -> str:
    """Number of violations per severity level, e.g. "1 error, 0 warnings, 2 info" (a known finding not counted)"""
    counts = [(sum(1 for v in violations if v.severity == severity and counted(v)), severity, name)
              for severity, name in SEVERITY_NAMES]
    return ", ".join(count_noun(n, name) for n, _, name in counts)  # "info" has no plural (visible's rule)


def threshold_text(threshold: float) -> str:
    """A pass threshold as the MCP instructions write it: a whole float as an integer (45.0 as 45)"""
    return str(int(threshold) if isinstance(threshold, float) and threshold.is_integer() else threshold)


def points_sum_text(points: Dict[str, int], violations: List[Violation]) -> str:
    """The sum of score_points (points, of violations) as the reason gives it (ruling A5 of 2026-11-20), for example
    "size 60 + test_presence 5 = 65": one type alone without the sum ("size 60", "size 230, counted as 100"), a
    duplication total the cap lowered marked "(capped)", a sum above 100 ending ", counted as 100"; "" when nothing
    adds points"""
    if not points:
        return ""
    raw = _raw_points(violations)
    terms = [f"{kind} {n}" + (" (capped)" if kind in CAPPED_TYPES and raw.get(kind, 0) > n else "")
             for kind, n in points.items()]
    total = sum(points.values())
    capped = ", counted as 100" if total > 100 else ""
    if len(terms) == 1:
        return terms[0] + capped
    return " + ".join(terms) + f" = {total}" + capped


def block_reason(violations: List[Violation], threshold: float, duplication_max_score: int = DUPLICATION_MAX_SCORE,
                 size_max_score: int = SIZE_MAX_SCORE) -> str:
    """Why the go-ahead is withheld (contract C4): an error-level violation, otherwise a risk score that reached the
    threshold, with the sum of its points (points_sum_text). Used only when go_ahead is False."""
    if any(v.severity == "error" and counted(v) for v in violations):
        return "error-level violations exist"
    reason = f"risk score reached threshold {threshold_text(threshold)}"
    points = points_sum_text(score_points(violations, duplication_max_score, size_max_score), violations)
    return f"{reason}: {points}" if points else reason


def risk_level_of(go_ahead: bool, risk_score: int, threshold: float) -> str:
    """Risk level under contract C4: high without the go-ahead; with the go-ahead, medium at half the threshold or
    more, otherwise low."""
    if not go_ahead:
        return "high"
    return "medium" if risk_score >= threshold / 2 else "low"


def decide(violations: List[Violation], threshold: float = 60, duplication_max_score: int = DUPLICATION_MAX_SCORE,
           size_max_score: int = SIZE_MAX_SCORE) -> Tuple[int, bool, str]:
    """Contract C4: the verdict shared by every gate (check_new_code, check_file, pre_flight_check, CLI, pre-commit, the
    enforcement layer).

    go_ahead = no error-level violation and risk score < threshold; returns (risk_score, go_ahead, risk_level).
    duplication_max_score and size_max_score: see risk_score_of (the project's duplication.max_score and
    size.max_score).
    """
    score = risk_score_of(violations, duplication_max_score, size_max_score)
    go_ahead = not any(v.severity == "error" and counted(v) for v in violations) and score < threshold
    return score, go_ahead, risk_level_of(go_ahead, score, threshold)
