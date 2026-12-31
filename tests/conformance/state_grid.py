"""The cells of guard 1's grid "state x entry point" (out/systemic-guards-plan-20261130.md, section 2): each function
returns the list of what is wrong in one cell (empty when it holds), each item naming its assertion, so that the test
modules (tests/test_state_grid.py: the states alone; tests/test_state_grid_pairs.py: the pairs) assert them against
the exact expected failures of conformance.state_expected.

Assertions here: 1 one verdict, 3 the state is said, 4 no pass in a closed state (2 in conformance.state_counts, 5
and 6 in conformance.state_effect). The entry points come from the program's table
(headrace.core_result_fields.ENTRY_POINTS), never from a list typed here."""
import json
import re
from typing import Dict, List

from conformance.state_opinions import STATE_NAMES as OUTCOMES, outcome_of
from conformance.state_readers import verdict, written
from conformance.states import PROJECTS, called, said


def entry_points(scope: str, kind: str = "verdict") -> List[str]:
    from headrace.core_result_fields import ENTRY_POINTS
    return [entry.name for entry in ENTRY_POINTS if entry.scope == scope and entry.kind == kind]


# pre-commit is called once per copy with the files staged before it staged too, so its answer is of several files:
# its closing line is read with the directory's outputs (assertion 2), not as a verdict of one file; safe_write with
# force=True writes without the pre-write check (the gate's own escape, design 4.4) and gives no verdict
WRITERS = ("api.safe_write", "api.safe_write_file", "mcp.safe_write")
CHECKING = tuple(name for name in entry_points("file")
                 if not name.startswith("cli.pre-commit") and name != "api.safe_write.force" and name not in WRITERS)
CELLS = CHECKING + WRITERS  # each entry point once
# The enforcement answers and writes, whose message is what a person or an agent reads of a refusal
ENFORCING = ("api.check_before_write", "api.check_after_write", "mcp.enforcement_check") + WRITERS
# Where a refusal at threshold 0 of a file no check ran for is a sentence for a person, which must say that the file
# was not checked (the designer's note on reading 2 of 2026-11-29); a check result elsewhere says it by its risk level
REFUSING = ENFORCING + ("cli.check.text", "cli.check.markdown")


def _check(run: Dict, rel: str) -> Dict:
    return run["file"][("api.check_file", rel)]


def _not_checked(run: Dict, rel: str) -> bool:
    return _check(run, rel).get("risk_level") == "not_checked"


def outside(run: Dict, rel: str) -> bool:
    """A file outside the scope of the rules file (its note, from the program)"""
    from headrace.core_scope import OUTSIDE_SCOPE_NOTE
    return any(str(note).startswith(OUTSIDE_SCOPE_NOTE) for note in _check(run, rel).get("skipped_checks") or [])


def expected_verdict(run: Dict, rel: str, state: str = ""):
    """The verdict every entry point must give: check_file's, and pass for a file outside the scope (the designer's
    Q6 B of 2026-11-30: it passes alone as it does in its directory, also under a rule at threshold 0), except while
    the enforcement file cannot be loaded, which holds back every file (the lead's ruling 1 of 2026-12-01)"""
    if outside(run, rel) and "enforcement-unloadable" not in state.split("+"):
        return True
    return _check(run, rel).get("go_ahead")


def one_verdict(run: Dict, entry: str, state: str) -> List[str]:
    """Assertion 1: every file's verdict at entry is the expected one; a write is made exactly when the file passes
    (with enforcement.enabled false every write is made, CONFIG.md section 8: "warns and writes")"""
    wrong = []
    for rel in called(state):
        output = run["file"].get((entry, rel))
        if output is None:
            continue
        expected = expected_verdict(run, rel, state)
        if entry in WRITERS:
            made = written(output)
            want = True if "enforcement-off" in state else expected
            if made is not None and made != want:
                wrong.append(f"assertion 1 (one verdict): {rel} written {made}, expected {want}")
            continue
        found = verdict(entry, output, run["side"]["file"][(entry, rel)])
        if found is None and entry != "cli.report.markdown" and entry != "cli.report.html":
            wrong.append(f"assertion 1 (one verdict): {rel}: no verdict read")
        elif found is not None and found != expected:
            wrong.append(f"assertion 1 (one verdict): {rel}: {found}, expected {expected}")
    return wrong


def directory_verdict(run: Dict, state: str) -> List[str]:
    """Assertion 1, a directory: each file's entry in check <dir> has the expected verdict, and the directory passes
    when every listed file passes"""
    answer = run["directory"]["cli.check.json"]
    listed = {item["file"]: item.get("go_ahead") for item in answer.get("files", [])}
    if not listed:
        return ["assertion 1 (one verdict): check <dir> lists no file"]
    wrong = [f"assertion 1 (one verdict): {rel}: {listed[rel]} in the directory, expected {expected_verdict(run, rel, state)}"
             for rel in called(state) if rel in listed and listed[rel] != expected_verdict(run, rel, state)]
    if answer.get("go_ahead") != all(listed.values()):
        wrong.append(f"assertion 1 (one verdict): the directory's go_ahead {answer.get('go_ahead')} against its files'")
    return wrong


def no_pass(run: Dict, entry: str, state: str) -> List[str]:
    """Assertion 4: in a state that closes the gate no file passes and no write is made, the stated exceptions aside:
    with enforcement off every write is made (assertion 1 states it); a file outside the scope passes (the designer's
    Q6 B, also under a rule at threshold 0); a required opinion is not asked of a file no check runs for (answer 40),
    while a rule at threshold 0 and a rules file that cannot be loaded refuse such a file too"""
    wrong = []
    for rel in called(state):
        output = run["file"].get((entry, rel))
        reaches_unchecked = "unloadable" in state or "threshold-0" in state
        if output is None or (not reaches_unchecked and _not_checked(run, rel)) or \
                ("unloadable" not in state and outside(run, rel)):
            continue
        if verdict(entry, output, run["side"]["file"][(entry, rel)]) or \
                (written(output) and "enforcement-off" not in state):
            wrong.append(f"assertion 4 (no pass in a closed state): {rel} passes")
    return wrong


# The parts of a state the rules file makes: none of them is in effect while the rules file cannot be loaded
_BY_RULES = ("scope-some", "scope-none", "exempt", "exempt-checks", "opinion", "generated") + OUTCOMES


def _not_given(answer: Dict) -> bool:
    """Whether a check result says its file's second opinion was not given"""
    return (answer.get("second_opinion") or {}).get("state") == "not_checked"


def files_of(run: Dict, part: str, state: str) -> List[str]:
    """The files a part's word is said of in this project: a part the rules file makes has none while it cannot be
    loaded; the opinion is asked of the checked files, a generated file is checked, an outcome of the opinion is said
    of the checked files it gave no answer for (check_file's field second_opinion); every other kind is a kind of
    file no check ran for (threshold 0: of all of them)"""
    words, files = said().get(part, ((), ()))
    if part in OUTCOMES and words and "unloadable" not in state.split("+"):
        return [rel for rel in files if _not_given(_check(run, rel))]
    if not words or (part in _BY_RULES or part == "threshold-0") and "unloadable" in state.split("+"):
        return []  # threshold 0 under unloadable rules: refused by the rules file's 100 points, whose word is said
    files = called(state) if part == "threshold-0" else files
    if part in ("unloadable", "enforcement-off", "generated"):
        return list(files)
    # a file both exempt and outside the scope counts as outside (the designer's reading 1): it owes the scope's word
    return [rel for rel in files if _not_checked(run, rel) == (part != "opinion") and
            not (part == "exempt" and outside(run, rel))]


def person_reads(entry: str, output) -> str:
    """What a person or an agent reads of an answer: the text of a text output; the message of an enforcement answer
    or a write; of a check result its summary, skipped checks, findings' messages and risk level"""
    if isinstance(output, str):
        return output
    findings = [str(item.get("message", "")) for item in output.get("violations") or [] if isinstance(item, dict)]
    if entry in ENFORCING:  # the answer's sentences (its message, a write's checks before and after) and findings
        return " ".join([str(output.get(key, "")) for key in ("message", "pre_check", "post_check")] + findings)
    return " ".join([str(output.get("summary", "")), *map(str, output.get("skipped_checks") or []), *findings,
                     str(output.get("risk_level", ""))])


def _owes_word(run: Dict, entry: str, rel: str, part: str, output) -> bool:
    """Whether the output about rel owes the part's word: a refusal (a verdict False, a write not made) owes it; with
    enforcement off a write made of a file that does not pass; a file of a not-checked kind, every answer about it"""
    if entry in WRITERS:
        made = written(output)
        if part == "enforcement-off":
            return made is True and not expected_verdict(run, rel)
        return made is False and part in REASONS
    if part == "enforcement-off":
        return False
    refused = verdict(entry, output, run["side"]["file"][(entry, rel)]) is False
    if entry in ENFORCING:  # an enforcement message gives the reason of its refusal; the kind is in the check result
        return refused and part in REASONS
    return refused if part in REASONS else True


# The parts whose word is the reason of a refusal (a kind of file not checked is said in the check result instead): a
# required opinion's outcomes among them; an outcome of an opinion that is not required is said in every answer about
# its file (its note), which nothing refuses for it
REASONS = ("threshold-0", "unloadable", "opinion") + tuple(name for name in OUTCOMES if outcome_of(name)[1])


def state_said(run: Dict, entry: str, state: str) -> List[str]:
    """Assertion 3: every answer of entry that refuses or concerns a file of a part of the state carries one of the
    part's words in what a person reads of it"""
    wrong = []
    for part in PROJECTS[state].parts:
        words = said().get(part, ((), ()))[0]
        for rel in files_of(run, part, state):
            output = run["file"].get((entry, rel))
            if output is None or not _owes_word(run, entry, rel, part, output):
                continue
            allowed = words + (("not_checked",) if part == "threshold-0" and entry not in REFUSING else ())
            if not any(word in person_reads(entry, output) for word in allowed):
                wrong.append(f"assertion 3 (the state is said): {part}: {rel} without {words[0]!r}")
    return wrong


def directory_said(run: Dict, state: str, others: Dict) -> List[str]:
    """Assertion 3, a directory: every directory output (and pre-commit over the same files) that names a file of a
    part carries the part's word; a refused file no check ran for is named with " (not checked)" where a file is
    listed for a person (the text outputs)"""
    from headrace.core_not_checked import NOT_CHECKED_LISTED
    outputs = {**run["directory"], **others}
    refused = [item["file"] for item in run["directory"]["cli.check.json"].get("files", [])
               if item.get("go_ahead") is False and item.get("risk_level") == "not_checked"]
    wrong = []
    for entry, output in outputs.items():
        text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
        for part in PROJECTS[state].parts:
            words = said().get(part, ((), ()))[0]
            names = [rel for rel in files_of(run, part, state) if rel in text]
            if part not in ("enforcement-off", "threshold-0") and entry != "trend" and names and \
                    not any(word in text for word in words):
                wrong.append(f"assertion 3 (the state is said): {part}: {entry} names {names[0]} without {words[0]!r}")
        for rel in refused if isinstance(output, str) and "html" not in entry else ():
            if rel in text and not re.search(re.escape(rel) + re.escape(NOT_CHECKED_LISTED), text):
                wrong.append(f"assertion 3 (the state is said): {entry} lists {rel} without {NOT_CHECKED_LISTED!r}")
    return wrong
