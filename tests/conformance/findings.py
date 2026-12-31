"""The kinds of findings for the conformance tests (stage S0 of the structure plan, list 1): since stage S2 the rows
are the program's table, headrace.core_findings (one row per `type` a violation carries, with the check, the languages,
the severity and its keys, the points rule, the exemption, the baseline's rule, the words of the documents), and the
stated gaps are its facts, headrace.core_findings_facts. This module keeps only test support: the lookups the tests
read, and the points a kind's findings should add by the row's rule.

The tests read the program's behaviour (the runs of conformance.finding_runs), not these lookups alone: a row that the
program does not follow fails them.
"""
from typing import Optional, Tuple

from headrace.core_findings import (BY_NAME, BY_SEVERITY, CAPPED, FULL, KINDS, NAMES, ZERO_AT_INFO, Kind,  # noqa: F401
                                  languages, settings)

__all__ = ["BY_NAME", "BY_SEVERITY", "CAPPED", "FULL", "KINDS", "Kind", "NAMES", "ZERO_AT_INFO", "baseline_known_possible",
           "exemption_name", "expected_points", "explanation", "languages", "settings", "skip_notes"]


def exemption_name(name: str) -> Optional[str]:
    """The name an exemption's checks uses for the kind (the row's exemptible column; the name is the kind's), or
    None: it cannot be exempted"""
    return name if BY_NAME[name].exemptible else None


def baseline_known_possible(name: str) -> bool:
    """Whether the baseline's code lets a finding of the kind be known (baseline.NEVER_KNOWN)"""
    from headrace.baseline import NEVER_KNOWN
    return name not in NEVER_KNOWN


def explanation(name: str) -> Optional[str]:
    """The description explain_violation gives (None: it does not know the kind)"""
    from headrace.tools.explain_tools import ExplainViolationTool
    entry = ExplainViolationTool.VIOLATION_EXPLANATIONS.get(name)
    return None if entry is None else entry["description"]


def skip_notes(name: str) -> Optional[Tuple[str, ...]]:
    """The beginnings of the skipped_checks notes of the kind's check (config_exemptions.CHECK_NOTE_PREFIXES; an empty
    tuple: the check gives none of its own; None: the kind is no check's)"""
    from headrace.config_exemptions import CHECK_NOTE_PREFIXES
    return CHECK_NOTE_PREFIXES.get(name)


def expected_points(name: str, severities, cap: int) -> int:
    """The points the kind's findings of one result add by the row's rule (severities: the levels of the findings)"""
    from headrace.core_score import SEVERITY_SCORES
    rule = BY_NAME[name].points
    if rule == FULL:
        return 100 * len(severities)
    total = sum(0 if rule == ZERO_AT_INFO and level == "info" else SEVERITY_SCORES[level] for level in severities)
    return min(total, cap) if rule == CAPPED else total
