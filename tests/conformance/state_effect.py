"""Assertions 5 and 6 of guard 1's grid. 5, what is in effect: every output that shows a limit shows what the check
uses (check's text, `rules check --families`, enforcement_status, the instructions, the RuleUI page), and the
limits of a check hold in the check. 6, claims: a phrase of the program that states a behaviour is run where an output
says it. A pattern that finds nothing in an output that must show the value is a failure, never a skip."""
import json
import re
from pathlib import Path
from typing import Dict, List

from conformance.entry_calls import cli, instructions, tool
from conformance.state_grid import CHECKING, WRITERS
from conformance.state_readers import closed_by_rules, verdict, written
from conformance.states import PROJECTS, build_state, called

GROWN = "src/grow.py"  # 45 lines (60 with a baseline): over a limit of 40, within 60 and 500
KEYS = ("max_file_lines", "max_function_lines", "max_class_methods")
# the primary family named where the families read have different limits (design A, M1 after the independent look)
_SIZE_LINE = re.compile(r"Size limits(?: \([a-z]+\))?: (\d+) lines per file, (\d+) lines per function, (\d+) methods per class")
_FAMILY = re.compile(r"python: size\.(max_file_lines|max_function_lines|max_class_methods) = (\d+) ")
_TEXT = re.compile(r"Thresholds: file (\d+) lines(?: \(warn at \d+\))?, function (\d+) lines(?: \(warn at \d+\))?, "
                   r"class (\d+) methods")
_PAGE = re.compile(r'<td id="size_(max_\w+)">(\d+)</td>')


def shown(base: Path, state: str) -> Dict:
    """The outputs that show the rules in effect without a check result, on a copy of their own"""
    from headrace.rule_ui import RuleUI
    root = build_state(base, state)
    from headrace.rule_ui import RuleConfigError

    def page(**family):
        try:
            return RuleUI(str(root), **family).generate_html()
        except RuleConfigError:
            return None
    return {"instructions": instructions(root), "enforcement_status": tool(root, "enforcement_status", {}),
            "rules check --families": cli(root, "rules", "check", "--families")[1],
            "page": page(), "family page": page(family="python") if PROJECTS[state].families else ""}


def _compare(place: str, found: Dict, limits: Dict) -> List[str]:
    if not found:
        return [f"assertion 5 (what is in effect): {place} shows no limit"]
    return [f"assertion 5 (what is in effect): {place} shows {key} {value}, the check uses {limits.get(key)}"
            for key, value in found.items() if value != limits.get(key)]


def _deviations(status: Dict, family: bool) -> Dict:
    """The size limits enforcement_status names as changed, of the shared rules or (family) of Python's"""
    return {item["key"].split(".", 1)[1]: item["value"] for item in status.get("deviations") or []
            if str(item.get("key", "")).split(".", 1)[-1] in KEYS and item["key"].startswith("size.")
            and (item.get("family") == "python") == family}


def in_effect(run: Dict, state: str, seen: Dict) -> List[str]:
    answer = run["file"][("api.check_file", GROWN)]
    limits, shared = answer.get("thresholds") or {}, run["directory"]["cli.check.json"].get("thresholds") or {}
    if not limits or not shared:
        return ["assertion 5 (what is in effect): no thresholds in check_file or check <dir>"]
    over = any(item.get("rule_id") == "size.max_file_lines" for item in answer.get("violations", []))
    grown = 60 if PROJECTS[state].baseline else 45
    wrong = [] if answer.get("risk_level") == "not_checked" or over == (grown > limits["max_file_lines"]) else [
        f"assertion 5 (what is in effect): {GROWN} has a file-length finding {over} under {limits['max_file_lines']}"]
    text = _TEXT.search(run["file"][("cli.check.text", GROWN)])
    wrong += _compare("check's text", dict(zip(KEYS, map(int, text.groups()))) if text else {}, limits)
    if run["directory"]["cli.check.json"].get("files_checked"):  # with no file checked no family is read
        wrong += _compare("rules check --families", {key: int(value) for key, value in
                                                     _FAMILY.findall(seen["rules check --families"])}, limits)
    size = _SIZE_LINE.search(seen["instructions"])  # the primary family's limits (the lead's ruling 1 of 2026-12-13)
    primary = (shared.get("by_family") or {}).get("python") or shared
    wrong += _compare("the instructions", dict(zip(KEYS, map(int, size.groups()))) if size else {}, primary)
    if seen["page"] is not None:  # None: RuleUI refuses a rules file that cannot be loaded (its RuleConfigError)
        wrong += _compare("the RuleUI page", {key: int(value) for key, value in _PAGE.findall(seen["page"])}, shared)
    elif "unloadable" not in state:
        wrong.append("assertion 5 (what is in effect): the RuleUI page could not be made")
    if seen["family page"]:
        wrong += _compare("the RuleUI page of python", {key: int(value) for key, value in
                                                        _PAGE.findall(seen["family page"])}, limits)
    for family, uses in ((False, shared), (True, limits)):
        wrong += [f"assertion 5 (what is in effect): enforcement_status shows {key} {value}, the check uses "
                  f"{uses.get(key)}" for key, value in _deviations(seen["enforcement_status"], family).items()
                  if value != uses.get(key)]
    return wrong


# The words by which a sentence of the program limits its claim to the files the opinion is asked for (G-3 of queue
# GS-1, the lead's ruling of 2026-12-02; M4 of the review of mcp-13: an exemption of the check second_opinion leaves
# the checks running and the opinion unasked)
ASKED_ONLY = "the opinion is asked for"


def _claims() -> Dict[str, str]:
    """phrase of the program -> what must hold of the writes where an output says it"""
    from headrace.core_rules_file import MESSAGE
    from headrace.core_second_opinion import GATE_OFF, REQUIRED_BLOCKS
    nothing = MESSAGE.split(": ", 1)[1].split(" (")[0].format(files="file")  # "no file passes until a person repairs it"
    blocks = REQUIRED_BLOCKS.split(": ", 1)[1]
    return {blocks: "no asked write" if ASKED_ONLY in blocks else "no write", GATE_OFF.split(": ", 1)[1]: "writes",
            nothing: "no pass", "not blocking": "writes"}


def claims(run: Dict, state: str, seen: Dict) -> List[str]:
    """Assertion 6: where an output says a phrase of _claims, its behaviour is run and agrees"""
    text = " ".join([seen["instructions"], json.dumps(seen["enforcement_status"]), seen["rules check --families"]] +
                    [output if isinstance(output, str) else json.dumps(output) for output in run["file"].values()])
    made = [written(run["file"].get((entry, rel))) for entry in WRITERS for rel in called(state)]
    asked = [written(run["file"].get((entry, rel))) for entry in WRITERS for rel in called(state)
             if (run["file"].get(("api.check_file", rel)) or {}).get("risk_level") != "not_checked"
             and ((run["file"].get(("api.check_file", rel)) or {}).get("second_opinion") or {}).get("state")
             != "not_asked"]
    passes = [verdict(entry, run["file"][(entry, rel)], run["side"]["file"][(entry, rel)])
              for entry in CHECKING for rel in called(state) if (entry, rel) in run["file"]]
    # the ruling on k1a1-2: while the rules file cannot be loaded every write is closed, the gate's switches
    # notwithstanding; a phrase that says the gate does not block (enforcement off, the opinion off) then says nothing
    # of the writes, which the closing alone decides (closed_by_rules)
    outputs = [run["file"].get((entry, rel)) for entry in WRITERS for rel in called(state)]
    closed = bool(outputs) and all(closed_by_rules(output) for output in outputs)
    behaves = {"no write": True not in made, "writes": True in made or closed, "no pass": True not in passes,
               "no asked write": True not in asked}
    return [f"assertion 6 (claims): says {phrase!r} and not {behaviour}" for phrase, behaviour in _claims().items()
            if phrase in text and not behaves[behaviour]]
