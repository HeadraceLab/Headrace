"""
Core result written - the answer of a write that took place when the pre-write check found findings of the kinds no
check of the file on disk alone makes, as a rule (core_findings.WRITE_TIME, dependency_cycle: core_cycles says
why): no recheck of the file on disk can then make them again, so the answer carries them beside the
recheck's, and states its score, its verdict and the reason by the rule of every check result over those findings
together (core_score: risk_score_of, decide, block_reason), with the pass threshold and the duplicate cap the write
was checked by (the context "verdict" enforcement hands in). The slots of the serialiser (core_result_json) read these
functions.
"""
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from .core_findings import WRITE_TIME
from .core_score import block_reason, decide, score_points
from .visible import noun_for

# The recheck's sentence of a file that passes, as check_after_write words it, and the words that speak of the file
# on disk alone beside write-time findings
RECHECK_PASSED = "post-write recheck passed: "
ON_DISK = "post-write recheck of the file on disk: "


def write_time(context: Dict) -> List[Dict]:
    """The pre-write check's findings (context "pre"; none for a forced write) of the kinds only it makes"""
    before = context.get("pre")
    return [item for item in (getattr(before, "violations", None) or ()) if item.get("type") in WRITE_TIME]


def verdict(source: Any, context: Dict) -> Optional[Tuple[Dict[str, int], int, bool, Optional[str]]]:
    """(score_points, risk score, go_ahead, block_reason or None) of the recheck's findings and the write-time ones
    together, by the rule of every check result; None without write-time findings"""
    found = write_time(context)
    if not found:
        return None
    threshold, *caps = context.get("verdict") or (60, 20, 100)  # the duplication and size caps
    # (the lists carry every finding with its mark; a known one adds no points and does not block, core_score)
    together = [SimpleNamespace(**item) for item in list(getattr(source, "violations", None) or ()) + found]
    score, go_ahead, _ = decide(together, threshold, *caps)
    return (score_points(together, *caps), score, go_ahead,
            None if go_ahead else block_reason(together, threshold, *caps))


def written_check(sentence: str, source: Any, context: Dict) -> str:
    """The recheck's sentence with the clause of the write-time findings: its "passed" speaks of the file on disk alone,
    and the clause gives the answer's risk "in all" (a recheck is made after every write, the designer's answer 3 A).
    The verdict of the whole is said when it does not pass, with its reason, unless the recheck's sentence already says
    the check does not pass"""
    found = write_time(context)
    _, score, go_ahead, reason = verdict(source, context)
    named = ", ".join(f"{item.get('type')} ({item.get('severity')})" for item in found)
    noun = noun_for(len(found), "finding")
    if sentence.startswith(RECHECK_PASSED):
        sentence = ON_DISK + sentence[len(RECHECK_PASSED):]
    clause = f"; beside it, the pre-write check's {noun} {named}, which no recheck can make: risk {score}/100 in all"
    if not go_ahead and "does not pass" not in sentence:
        clause += f", the check does not pass: {reason}"
    return sentence + clause
