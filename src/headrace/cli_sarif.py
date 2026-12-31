"""
CLI SARIF - `headrace check --format sarif`: the result of a check as one SARIF 2.1.0 log, the format code hosts read

A rendering of the answer check --format json gives (the serialiser's values, core_result_json) and nothing computed
here: one rule per kind of finding of the table of kinds (core_findings, in its order, with the words
explain_violation gives, core_findings_texts), one result per violation of the answer in its order, a notification per
skipped_checks note (the record of a cut whose line it is as the notification's properties: design K3), per file no
check ran for and per symbolic link the scan did not enter, and the answer's other fields as the invocation's
properties; a file
outside the scope has neither a notification nor an entry of the properties' files, and files_not_checked counts it. No
web address is written: the project's addresses are not decided.
"""

from typing import AbstractSet, Dict, Iterable, List, Tuple
from urllib.parse import quote

from headrace._version import __version__
from headrace.baseline import KNOWN
from headrace.core_findings import KINDS, NAMES
from headrace.core_second_opinion import KIND as OPINION
from headrace.core_findings_texts import EXPLANATIONS
from headrace.core_result_fields import VIOLATION_KEYS, VIOLATION_MARKS

SARIF_VERSION = "2.1.0"
SOURCE_ROOT = "%SRCROOT%"  # the uriBaseId of every path: the project root, which the paths are relative to
# The SARIF level of each severity of a finding
LEVELS = {"error": "error", "warning": "warning", "info": "note"}
# Where a result carries each key of a violation (core_result_fields): the keys without a place go into its
# properties. The suggestion follows the message in its text, as the text output words it (suggestion_line)
VIOLATION_PLACES = {"type": "ruleId", "severity": "level", "message": "message.text", "suggestion": "message.text",
                    "line": "region.startLine", "file": "artifactLocation.uri", "baseline": "baselineState"}
# Where the log carries each top-level field of the answer that is not an invocation property
ANSWER_PLACES = {"violations": "runs[0].results", "skipped_checks": "invocations[0].toolExecutionNotifications",
                 "skips": "invocations[0].toolExecutionNotifications[].properties"}
BASELINE_STATES = {KNOWN: "unchanged"}  # every other mark of a baseline in use: "new"


def suggestion_line(suggestion: str) -> str:
    """The suggestion of a violation as the text output of check words it"""
    return f"Suggestion: {suggestion}"


def _rule(kind) -> Dict:
    words = EXPLANATIONS[kind.name]
    fixes = "".join(f"\n- {fix}" for fix in words["common_fixes"])
    return {"id": kind.name, "shortDescription": {"text": words["description"]},
            "fullDescription": {"text": words["description"] + (f"\n\nCommon fixes:{fixes}" if fixes else "")},
            "defaultConfiguration": {"level": LEVELS[kind.severity]}}


def _location(path: str, line=None) -> Dict:
    physical: Dict = {"artifactLocation": {"uri": quote(path, safe="/"), "uriBaseId": SOURCE_ROOT}}
    if line:
        physical["region"] = {"startLine": line}
    return {"physicalLocation": physical}


def _result(violation: Dict, baseline_in_use: bool, names=NAMES) -> Dict:
    text = violation["message"] + (f"\n{suggestion_line(violation['suggestion'])}" if violation["suggestion"] else "")
    result: Dict = {"ruleId": violation["type"]}
    if violation["type"] in names:
        result["ruleIndex"] = names.index(violation["type"])
    result.update({"level": LEVELS.get(violation["severity"], "warning"), "message": {"text": text}})
    if violation["file"]:
        result["locations"] = [_location(violation["file"], violation["line"])]
    if baseline_in_use:
        result["baselineState"] = BASELINE_STATES.get(violation.get("baseline"), "new")
    properties = {key: violation[key] for key in VIOLATION_KEYS + VIOLATION_MARKS
                  if key in violation and key not in VIOLATION_PLACES}
    if properties:
        result["properties"] = properties
    return result


def _notifications(notes: Iterable[str], not_checked: Iterable[Tuple[str, str]],
                   skips: Iterable[Dict] = ()) -> List[Dict]:
    """A notification per note, the record of a cut whose line it is (skips: its note) as its properties, its other
    keys; then one per file not checked and per link not entered, with its location"""
    records = {record["note"]: {key: value for key, value in record.items() if key != "note"} for record in skips}
    found = [{"level": "note", "message": {"text": note}, **({"properties": records[note]} if note in records else {})}
             for note in notes]
    return found + [{"level": "note", "message": {"text": summary}, "locations": [_location(path)]}
                    for path, summary in not_checked]


def _links(answer: Dict) -> List[Tuple[str, str]]:
    """(path, the line that names it) of each symbolic link the answer says the scan did not enter (AZ14-2)"""
    from headrace.source_links import from_json, links_line
    return [(link.path, links_line([link])) for link in from_json(answer.get("links_not_entered") or ())]


def _directories(answer: Dict) -> List[Tuple[str, str]]:
    """(path, its line) of each directory a file switched off that the answer names (design K5, line L1)"""
    return [(item["path"], item["note"]) for item in answer.get("directories_not_entered") or ()]


def sarif_log(answer: Dict, not_checked: Iterable[Tuple[str, str]], exit_code: int,
              left_out: AbstractSet[str] = frozenset()) -> Dict:
    """The log of a check: answer is check --format json's, not_checked the (path, summary) of each file no check ran
    for that the log names, exit_code the command's; left_out the files whose entries of the answer's files the log
    leaves out (outside the scope: files_not_checked keeps their count)"""
    baseline_in_use = "baseline" in answer
    properties = {key: value for key, value in answer.items() if key not in ANSWER_PLACES}
    if left_out and isinstance(properties.get("files"), list):
        properties["files"] = [entry for entry in properties["files"] if entry.get("file") not in left_out]
    invocation = {"executionSuccessful": True, "exitCode": exit_code,
                  "toolExecutionNotifications": _notifications(answer.get("skipped_checks", ()),
                                                               list(not_checked) + _links(answer)
                                                               + _directories(answer),
                                                               answer.get("skips", ())),
                  "properties": properties}
    # the kind of a second opinion is a rule only where the rules name one, so that every other log, its rule
    # indexes included, stays as it was (the designer's answer 40: such a project sees nothing of it)
    kinds = [kind for kind in KINDS if kind.name != OPINION or OPINION in answer]
    names = [kind.name for kind in kinds]
    driver = {"name": "Headrace", "version": __version__, "rules": [_rule(kind) for kind in kinds]}
    return {"version": SARIF_VERSION, "runs": [{
        "tool": {"driver": driver}, "invocations": [invocation],
        "results": [_result(violation, baseline_in_use, names) for violation in answer.get("violations", ())]}]}
