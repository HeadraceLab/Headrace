"""The facts of the result table (core_result_fields): what each entry point leaves out of the result, or gives with
another value, today. These are the gaps stage S0 of the structure plan listed for the designer (group 2 of its list):
each is a decision about a documented output that S1 does not make. The next stage closes a gap by deleting its entry
here; the conformance suite derives its named exceptions from these entries, so an entry that is no longer true
fails there.

LEAVES_OUT: (scope, entry point) -> {field path: the fact}, a field the entry point does not return.
DIFFERS: (scope, entry point) -> {field path: the fact}, a field it returns with another value than the reference.
DEPRECATED_CELLS: (scope, entry point) -> {field path: the words of its deprecation entry}, the cells a deprecation
entry of the table (core_result_fields.DEPRECATED) holds until the release that removes the key.
"""
from typing import Dict, Iterable, Tuple

from headrace.core_result_fields import DEPRECATED, DIRECTORY, FIELDS, FILE, VERDICT, deprecation_text, entry_points

LEAVES_OUT: Dict[Tuple[str, str], Dict[str, str]] = {}
DIFFERS: Dict[Tuple[str, str], Dict[str, str]] = {}
DEPRECATED_CELLS: Dict[Tuple[str, str], Dict[str, str]] = {}


def _absent(entry: str, paths: Iterable[str], fact: str, scope: str = FILE) -> None:
    for path in paths:
        LEAVES_OUT.setdefault((scope, entry), {})[path] = fact


def _differs(entry: str, paths: Iterable[str], fact: str, scope: str = FILE) -> None:
    for path in paths:
        DIFFERS.setdefault((scope, entry), {})[path] = fact


_TIMESTAMP = next(row for row in DEPRECATED if row.path == "timestamp")
# CheckResult.timestamp, deprecated (step 1 of the result design): every structured entry point of one file whose
# answer is no CheckResult leaves it out until the next release removes it
for _entry in entry_points(FILE, True, VERDICT):
    if _entry not in _TIMESTAMP.entries:
        DEPRECATED_CELLS.setdefault((FILE, _entry), {})["timestamp"] = deprecation_text(_TIMESTAMP)
# The texts for a person: what each shows of the result is the sixth table's (core_person_outputs, step 7 of the
# result design), so no fact of theirs is stated here
# The result of a directory
# check --base is an option of check alone: no other entry point gives its stated fact
NO_BASE = "only check --base gives base"
for _scope, _entry in (("file", "cli.report.json"), ("directory", "cli.report.json"),
                       ("directory", "mcp.check_project"), ("directory", "mcp.check_project.summary"),
                       *(("file", _name) for _name in ("mcp.check_file", "mcp.check_new_code", "mcp.pre_flight_check",
                                                       "mcp.enforcement_check", "mcp.safe_write",
                                                       "api.check_before_write", "api.check_after_write",
                                                       "api.safe_write", "api.safe_write_file",
                                                       "api.safe_write.force"))):
    _absent(_entry, ("base",), NO_BASE, _scope)

# check_project's summary leaves out the findings (the design of the directory tool, section 2: omitted says so)
_absent("mcp.check_project.summary", [field.path for field in FIELDS if field.path.startswith("violations")],
        "check_project's summary leaves out violations, which omitted names and detail full gives", DIRECTORY)
# and the moves of the baseline counts, whose entries grow with the project (the lead's ruling P2 (3) of 2026-11-29)
_absent("mcp.check_project.summary", ["baseline.moved_from"], "check_project's summary leaves out baseline.moved_from, "
        "which omitted names with its number of entries and detail full gives", DIRECTORY)

# Fields an entry point returns with another value than the reference
# report --format json's summary object, deprecated (step 4 of the result design): its value is the object of totals
# until the next release makes it the result's sentence
_SUMMARY = next(row for row in DEPRECATED if row.path == "summary")
for _scope in _SUMMARY.scopes:
    DEPRECATED_CELLS.setdefault((_scope, "cli.report.json"), {})["summary"] = deprecation_text(_SUMMARY)

# The answers of safe_write for a write it does not make, which the layouts api.safe_write:rejected and :failed build,
# by kind: "rejected" (the write policy refuses the path before any check), "failed" (the file system refuses the
# file) and "unencodable" (the content cannot be encoded as UTF-8, found before any check, AZL-54; answered as
# "failed"): kind -> {field: fact} they leave out, and (kind, entry point or "*") -> {field: fact} they give with
# another value than the reference (Headrace.check_file of the same file and content). WRITE_NOT_MADE: kind -> the
# action its answer gives
WRITE_NOT_MADE = {"rejected": "rejected", "failed": "failed", "unencodable": "failed"}
REFUSED_OR_FAILED = ("the answer of a write the policy refuses, the file system fails or whose content cannot be "
                     "encoded as UTF-8 has no score_points, block_reason or baseline")
ACTION_LEAVES_OUT: Dict[str, Dict[str, str]] = {
    action: {path: REFUSED_OR_FAILED for path in ("score_points", "block_reason", "baseline")}
    for action in WRITE_NOT_MADE}
REFUSED = "the answer of a write the policy refuses gives risk_score 100 and no violations, whatever the content"
FAILED = "the answer of a write the file system fails lists no violations"
FAILED_FORCE = "the answer of a write that fails under force=True gives risk_score 0 (there was no pre-write check)"
UNENCODABLE = ("the answer of a write whose content cannot be encoded as UTF-8 gives risk_score 0 and no violations, "
               "with or without force (the write fails before any check)")
NOT_LISTED = ("safe_write gives an empty skipped_checks for a write it refuses or that fails, the MCP tool and the "
              "API alike (it lists the notes of a blocked or written content only)")
ACTION_DIFFERS: Dict[Tuple[str, str], Dict[str, str]] = {
    ("rejected", "*"): {"risk_score": REFUSED, "violations": REFUSED, "skipped_checks": NOT_LISTED},
    ("failed", "*"): {"violations": FAILED, "skipped_checks": NOT_LISTED},
    ("failed", "api.safe_write.force"): {"risk_score": FAILED_FORCE},
    ("unencodable", "*"): {"risk_score": UNENCODABLE, "violations": UNENCODABLE, "skipped_checks": NOT_LISTED},
}


def action_differs(kind: str, entry: str) -> Dict[str, str]:
    """The fields the answer of entry for a write of kind (WRITE_NOT_MADE) gives with another value than the
    reference, with the fact of each"""
    return {**ACTION_DIFFERS.get((kind, "*"), {}), **ACTION_DIFFERS.get((kind, entry), {})}
