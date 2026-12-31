"""A rule whose threshold is 0 acts on every write, a file nothing looked at included (the reading the designer let
stand on 2026-11-29, with one note): the block or warning message of such a file also says that the file was not
checked, so that "risk 0/100" is not read as a verdict. One sentence, in every place the message is made: the
pre-write block (enforcement_check, safe_write, the API's check_before_write), the pre-write warning, the recheck's
two warnings, and the same messages behind "enforcement layer disabled". A file that was checked keeps its message
as it was, at risk 0 too.
"""
import json

import pytest

from conformance.entry_calls import tool
from headrace import EnforcementLayer

SAID = "; the file was not checked"
BLOCK = "code quality below standard: risk 0/100 reaches the threshold 0 of rule zero"
WARN = "code quality warning: risk 0/100 reaches the warning threshold 0 of rule zero"
RECHECK = "post-write recheck warning: risk 0/100 reaches the threshold 0 of rule zero"
NOT_PASSING = "post-write recheck warning: the check does not pass: risk score reached threshold 0 (risk 0/100)"
DISABLED = "enforcement layer disabled (enforcement.enabled is false), not blocking: "
RULES = ("scope: ['src/**', 'gen/**']\ntest_presence:\n  enabled: false\n"
         "exemptions:\n  - pattern: src/legacy.py\n    reason: kept as it is\n")
CODE = "def some_value():\n    return 1\n"
# The files nothing looks at, by the reason, and one the checks read and find nothing in (risk 0, a verdict)
NOT_CHECKED = {"exempt": "src/legacy.py", "outside the scope": "tools/build.py", "ignored": "gen/out.py"}
CLEAN = "src/clean.py"
PRE_BLOCK = {"check_type": "pre-write", "blocking": True}
PRE_WARN = {"check_type": "pre-write", "blocking": False}
POST = {"check_type": "post-write", "blocking": False}
KIND = pytest.mark.parametrize("rel", list(NOT_CHECKED.values()), ids=list(NOT_CHECKED))
# The rules act on every file nothing looks at but one outside the scope, which is outside the rules alone as in its
# directory (the designer's answer Q6 B of 2026-11-30: test_scope_outside_alone.py)
ACTED_ON = {kind: rel for kind, rel in NOT_CHECKED.items() if kind != "outside the scope"}
ACTED = pytest.mark.parametrize("rel", list(ACTED_ON.values()), ids=list(ACTED_ON))


def _project(base, rule, enabled=True):
    for rel, text in {"pyproject.toml": "", ".gitignore": "gen/\n", ".headrace/rules.yaml": RULES, CLEAN: CODE,
                      ".headrace/enforcement.json": json.dumps({"enforcement": {
                          "enabled": enabled, "rules": [{"name": "zero", "threshold": 0, **rule}]}}),
                      **dict.fromkeys(NOT_CHECKED.values(), CODE)}.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    return base


@KIND
def test_the_file_is_one_nothing_looks_at(tmp_path, rel):
    result = EnforcementLayer(str(_project(tmp_path, POST))).check_before_write(rel, CODE)
    assert result.action_taken == "not_checked" and result.risk_level == "not_checked" and result.risk_score == 0


@ACTED
def test_a_blocking_rule_says_the_file_was_not_checked(tmp_path, rel):
    layer = EnforcementLayer(str(_project(tmp_path, PRE_BLOCK)))
    result = layer.check_before_write(rel, CODE)
    assert (result.passed, result.action_taken, result.message) == (False, "blocked", BLOCK + SAID)
    assert result.risk_level == "not_checked"
    assert layer.check_after_write(rel).message == NOT_PASSING + SAID


@pytest.mark.parametrize("rule", [PRE_BLOCK, PRE_WARN, POST], ids=["block", "warn", "post"])
@pytest.mark.parametrize("enabled", [True, False], ids=["enabled", "disabled"])
def test_no_rule_acts_on_a_file_outside_the_scope(tmp_path, rule, enabled):
    rel = NOT_CHECKED["outside the scope"]
    layer = EnforcementLayer(str(_project(tmp_path, rule, enabled=enabled)))
    before, after = layer.check_before_write(rel, CODE), layer.check_after_write(rel)
    summary = f"⏭️ not checked, outside the scope of the rules file: {rel}"
    assert (before.passed, before.action_taken, before.message) == (True, "not_checked", summary)
    assert (after.passed, after.action_taken, after.message) == (True, "not_checked", "post-write recheck: " + summary)


def test_the_sentence_comes_after_the_rule_s_description(tmp_path):
    root = _project(tmp_path, {**PRE_BLOCK, "description": "act at every risk"})
    result = EnforcementLayer(str(root)).check_before_write(NOT_CHECKED["exempt"], CODE)
    assert result.message == BLOCK + " (act at every risk)" + SAID


@ACTED
def test_a_warning_rule_says_it(tmp_path, rel):
    result = EnforcementLayer(str(_project(tmp_path, PRE_WARN))).check_before_write(rel, CODE)
    assert (result.passed, result.action_taken, result.message) == (True, "warned", WARN + SAID)


@ACTED
def test_the_recheck_says_it(tmp_path, rel):
    result = EnforcementLayer(str(_project(tmp_path, POST))).check_after_write(rel)
    assert (result.passed, result.action_taken, result.message) == (True, "warned", RECHECK + SAID)


@ACTED
def test_a_disabled_layer_keeps_the_sentence_in_its_warning(tmp_path, rel):
    result = EnforcementLayer(str(_project(tmp_path, PRE_BLOCK, enabled=False))).check_before_write(rel, CODE)
    assert (result.passed, result.action_taken, result.message) == (True, "warned", DISABLED + BLOCK + SAID)


def test_the_mcp_tools_and_safe_write_carry_the_same_messages(tmp_path):
    rel = NOT_CHECKED["exempt"]
    blocking = _project(tmp_path / "block", PRE_BLOCK)
    assert tool(blocking, "enforcement_check", {"file_path": rel, "content": CODE})["message"] == BLOCK + SAID
    assert tool(blocking, "safe_write", {"file_path": rel, "content": CODE})["message"] == BLOCK + SAID
    assert EnforcementLayer(str(blocking)).safe_write(rel, CODE)["message"] == BLOCK + SAID
    warning = _project(tmp_path / "warn", PRE_WARN)
    assert tool(warning, "enforcement_check", {"file_path": rel, "content": CODE})["message"] == WARN + SAID
    assert tool(warning, "safe_write", {"file_path": rel, "content": CODE})["pre_check"] == WARN + SAID
    rechecking = _project(tmp_path / "post", POST)
    assert tool(rechecking, "safe_write", {"file_path": rel, "content": CODE})["post_check"] == RECHECK + SAID
    written = EnforcementLayer(str(_project(tmp_path / "off", PRE_BLOCK, enabled=False))).safe_write(rel, CODE)
    assert written["success"] is True and written["post_check"] == NOT_PASSING + SAID


@pytest.mark.parametrize("rule, expected", [(PRE_BLOCK, BLOCK), (PRE_WARN, WARN)], ids=["block", "warn"])
def test_a_checked_file_at_risk_zero_keeps_its_message(tmp_path, rule, expected):
    """The checks read the file and found nothing: 0/100 is its verdict, and the message says nothing more"""
    layer = EnforcementLayer(str(_project(tmp_path, rule)))
    result = layer.check_before_write(CLEAN, CODE)
    assert result.message == expected and result.risk_level != "not_checked"


def test_a_checked_file_keeps_the_recheck_s_messages(tmp_path):
    assert EnforcementLayer(str(_project(tmp_path / "post", POST))).check_after_write(CLEAN).message == RECHECK
    assert EnforcementLayer(str(_project(tmp_path / "pre", PRE_BLOCK))).check_after_write(CLEAN).message == NOT_PASSING


def test_a_checked_file_with_findings_keeps_its_message(tmp_path):
    root = _project(tmp_path, PRE_BLOCK)
    result = EnforcementLayer(str(root)).check_before_write("src/bad.py", "def BadName():\n    return 1\n")
    assert result.message == ("code quality below standard: risk 10/100 reaches the threshold 0 of rule zero: "
                              "naming 10")
