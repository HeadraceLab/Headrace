"""Step 2 of the result design (the enforcement layer's results; the designer's answers 3 A and 4 A, Part B 9):

- enforcement_check, check_before_write and check_after_write gain file and thresholds, appended; check_after_write
  fills every verdict field, built from the same layout as check_before_write;
- the API's lists carry every finding with its baseline mark, while the MCP tool lists the counted findings;
- the written file is checked after every write: without a post-write rule the recheck says its own sentence;
- action_taken is not_checked for a file nothing looked at (passed stays true, message the not-checked summary);
- the enforcement results follow the result's layout: a slot added to it appears in them without a second change.
"""
import dataclasses
import json

import pytest

from conformance.entry_calls import cli, tool
from headrace import EnforcementLayer, EnforcementResult, Headrace
import headrace.core_result_json as serialiser
import headrace.core_result_layouts as layouts
from headrace.core_result_layouts import LAYOUTS

RULES_YAML = ("forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
              "exemptions:\n  - pattern: src/legacy.py\n    reason: kept as it is\n")
PRE_WRITE_ONLY = [{"name": "pre_write_check", "check_type": "pre-write", "threshold": 60, "blocking": True}]
CONTENT = {
    "src/error.py": "def case_value(text):\n    return eval(text)\n",  # an error: 35/100, does not pass
    "src/fine.py": "def fine_value():\n    return 1\n",  # the missing test file: 5/100, passes
    "src/legacy.py": "def OldName(text):\n    return eval(text)\n",  # exempt: nothing looks at it
}
TODAY = ["passed", "message", "risk_score", "violations", "action_taken", "skipped_checks", "skipped_checks_count",
         "skips", "skips_count",
         "go_ahead", "summary", "risk_level", "score_points", "block_reason", "baseline"]  # (skips: design K3)
VERDICT_FIELDS = ("risk_score", "skipped_checks", "go_ahead", "summary", "risk_level", "score_points", "file",
                  "thresholds")


def _project(base, name, enforcement=None):
    root = base / name
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES_YAML, encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement or {}}),
                                                        encoding="utf-8")
    return root


def _on_disk(root, rel, content=None):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(CONTENT[rel] if content is None else content, encoding="utf-8")
    return root


# ---------- file and thresholds; check_after_write fills every field ----------

@pytest.mark.parametrize("rel", ["src/error.py", "src/fine.py"])
def test_enforcement_check_appends_file_and_thresholds_after_its_keys(tmp_path, rel):
    root = _project(tmp_path, "p")
    answer = tool(root, "enforcement_check", {"file_path": rel, "content": CONTENT[rel]})
    check = Headrace(str(root)).check_new_code(rel, CONTENT[rel])
    # then the analysis mode, the result's last slot (step 5b of the result design)
    assert list(answer) == [key for key in TODAY if key in answer] + ["file", "thresholds", "analysis_mode"]
    assert (answer["file"], answer["thresholds"]) == (rel, check.thresholds)


def test_enforcement_result_appends_file_and_thresholds_and_keeps_positional_construction():
    names = [field.name for field in dataclasses.fields(EnforcementResult)]
    assert names[:11] == ["passed", "message", "risk_score", "violations", "action_taken", "skipped_checks",
                          "go_ahead", "summary", "risk_level", "score_points", "block_reason"]
    assert names[11:13] == ["file", "thresholds"]
    built = EnforcementResult(True, "m", 0, [], "passed", [], True, "s", "low", {}, None)
    assert (built.file, built.thresholds) == ("", {})


@pytest.mark.parametrize("rel", ["src/error.py", "src/fine.py"])
def test_check_after_write_fills_every_verdict_field_as_check_before_write_does(tmp_path, rel):
    root = _on_disk(_project(tmp_path, "p", {"enabled": False}), rel)
    layer = EnforcementLayer(str(root))
    after, before = layer.check_after_write(rel), layer.check_before_write(rel, CONTENT[rel])
    check = Headrace(str(root)).check_file(rel)
    for name in VERDICT_FIELDS:
        assert getattr(after, name) == getattr(check, name) == getattr(before, name), name
    assert after.block_reason == before.block_reason == (None if check.go_ahead else check.block_reason)
    assert after.violations == before.violations


# ---------- every finding with its mark in the API; the counted ones in the MCP tool ----------

GROWN_ERROR = "".join(f"VALUE_{i} = {i}\n" for i in range(60)) + "\n\ndef grown(text):\n    return eval(text)\n"


@pytest.fixture
def baseline_root(tmp_path):
    """A project with a baseline that knows src/grow.py's missing test file (it lacks one when the baseline is
    taken), so that a check of the grown file has a known finding beside new ones"""
    root = _project(tmp_path, "b", {"enabled": False})
    _on_disk(root, "src/grow.py", "".join(f"VALUE_{i} = {i}\n" for i in range(10)))
    cli(root, "baseline")
    _on_disk(root, "src/grow.py", GROWN_ERROR)
    return root


def test_the_api_lists_every_finding_with_its_mark(baseline_root):
    layer = EnforcementLayer(str(baseline_root))
    for result in (layer.check_before_write("src/grow.py", GROWN_ERROR), layer.check_after_write("src/grow.py")):
        marks = [item.get("baseline") for item in result.violations]
        assert "known" in marks and "new" in marks, result.violations
        assert len(result.violations) == len(Headrace(str(baseline_root)).check_file("src/grow.py").violations)


def test_the_on_block_data_lists_every_finding_with_its_mark(tmp_path, baseline_root):
    (baseline_root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {}}), encoding="utf-8")
    layer, blocks = EnforcementLayer(str(baseline_root)), []
    layer.register_callback("on_block", blocks.append)
    assert layer.check_before_write("src/grow.py", GROWN_ERROR).action_taken == "blocked"
    assert "known" in [item.get("baseline") for item in blocks[0]["violations"]]


def test_the_mcp_tool_lists_the_counted_findings_of_the_api_s_marked_list(baseline_root):
    """The identity of the two filters: the API's list less its known findings is the MCP tool's list"""
    answer = tool(baseline_root, "enforcement_check", {"file_path": "src/grow.py", "content": GROWN_ERROR})
    api = EnforcementLayer(str(baseline_root)).check_before_write("src/grow.py", GROWN_ERROR)
    assert [item for item in api.violations if item.get("baseline") != "known"] == answer["violations"]
    assert "known" not in [item.get("baseline") for item in answer["violations"]]


def test_the_mcp_safe_write_lists_the_counted_findings_of_a_blocked_write(baseline_root):
    (baseline_root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {}}), encoding="utf-8")
    answer = tool(baseline_root, "safe_write", {"file_path": "src/grow.py", "content": GROWN_ERROR})
    api = EnforcementLayer(str(baseline_root)).safe_write("src/grow.py", GROWN_ERROR)
    assert answer["action"] == api["action"] == "blocked"
    assert "known" in [item.get("baseline") for item in api["violations"]]
    assert answer["violations"] == [item for item in api["violations"] if item.get("baseline") != "known"]


# ---------- the recheck after every write (the designer's answer 3 A) ----------

@pytest.mark.parametrize("rel, action, message", [
    ("src/error.py", "warned",
     "post-write recheck warning: the check does not pass: error-level violations exist (risk 35/100)"),
    ("src/fine.py", "passed", "post-write recheck passed: risk 5/100"),
])
def test_without_a_post_write_rule_the_written_file_is_checked(tmp_path, rel, action, message):
    root = _on_disk(_project(tmp_path, "p", {"enabled": False, "rules": PRE_WRITE_ONLY}), rel)
    result = EnforcementLayer(str(root)).check_after_write(rel)
    check = Headrace(str(root)).check_file(rel)
    assert (result.passed, result.action_taken, result.message) == (True, action, message)
    assert (result.risk_score, result.score_points, result.go_ahead) == (check.risk_score, check.score_points,
                                                                         check.go_ahead)


def test_without_a_post_write_rule_safe_write_states_the_written_file_s_true_score(tmp_path):
    root = _project(tmp_path, "p", {"enabled": False, "rules": PRE_WRITE_ONLY})
    written = EnforcementLayer(str(root)).safe_write("src/error.py", CONTENT["src/error.py"])
    check = Headrace(str(root)).check_file("src/error.py")
    assert (written["risk_score"], written["score_points"], written["block_reason"]) == (
        35, check.score_points, check.block_reason)
    assert written["post_check"] == ("post-write recheck warning: the check does not pass: error-level violations "
                                     "exist (risk 35/100)")


def test_a_post_write_rule_s_threshold_decides_only_whether_a_file_that_passes_also_warns(tmp_path):
    rules = PRE_WRITE_ONLY + [{"name": "strict_after", "check_type": "post-write", "threshold": 5, "blocking": False}]
    root = _on_disk(_project(tmp_path, "p", {"enabled": False, "rules": rules}), "src/fine.py")
    result = EnforcementLayer(str(root)).check_after_write("src/fine.py")
    assert (result.action_taken, result.message) == (
        "warned", "post-write recheck warning: risk 5/100 reaches the threshold 5 of rule strict_after")


# ---------- not_checked for a file nothing looked at (Part B 9) ----------

def test_a_file_nothing_looks_at_is_not_checked_in_the_three_enforcement_results(tmp_path):
    root = _on_disk(_project(tmp_path, "p"), "src/legacy.py")
    layer, rel, content = EnforcementLayer(str(root)), "src/legacy.py", CONTENT["src/legacy.py"]
    answer = tool(root, "enforcement_check", {"file_path": rel, "content": content})
    before, after = layer.check_before_write(rel, content), layer.check_after_write(rel)
    summary = Headrace(str(root)).check_file(rel).summary
    assert summary.startswith("⏭️")
    assert (answer["passed"], answer["action_taken"], answer["message"]) == (True, "not_checked", summary)
    assert (before.passed, before.action_taken, before.message) == (True, "not_checked", summary)
    assert (after.passed, after.action_taken, after.message) == (True, "not_checked",
                                                                f"post-write recheck: {summary}")
    assert answer["risk_level"] == before.risk_level == after.risk_level == "not_checked"


# ---------- the enforcement results follow the result's layout ----------

def _probe(slot):
    return getattr(slot.source, "probe", None) or f"seen in {type(slot.source).__name__}"


def test_a_slot_added_to_the_result_s_layout_appears_in_the_enforcement_results(tmp_path, monkeypatch):
    result = layouts.RESULT  # the layout of the result of one file the enforcement results are built from
    monkeypatch.setitem(LAYOUTS, result, LAYOUTS[result] + ("probe@probe",))
    monkeypatch.setitem(serialiser._VARIANTS, "probe@probe", _probe)
    root = _on_disk(_project(tmp_path, "p", {"enabled": False}), "src/fine.py")
    layer = EnforcementLayer(str(root))
    before, after = layer.check_before_write("src/fine.py", CONTENT["src/fine.py"]), layer.check_after_write("src/fine.py")
    assert before.probe == after.probe == "seen in CheckResult"
    answer = serialiser.answer("mcp.enforcement_check", before, own={"passed": True, "message": "m",
                                                                      "action_taken": "passed"})
    assert list(answer)[-1] == "probe" and answer["probe"] == "seen in CheckResult"


# ---------- the documents ----------

def _doc(name):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")


def test_api_md_states_the_mark_rule_and_how_a_script_knows_nothing_was_checked():
    api = _doc("docs/API.md")
    assert "a reader counts the findings whose mark is not `known`" in api
    assert "a script reads `action_taken` or `risk_level` (`not_checked`) to know that nothing was checked" in api


def test_the_four_values_of_action_taken_are_listed_everywhere():
    from headrace.tools.enforcement_tools import EnforcementCheckTool
    assert "(blocked, warned, passed, or not_checked for a file no check runs for)" in (
        EnforcementCheckTool().get_tool_schema()["description"])
    assert '"blocked", "warned", "passed", or "not_checked"' in _doc("docs/API.md")
    assert "`action_taken` is `blocked`, `warned`, `passed`, or `not_checked`" in _doc("docs/GUIDE.md")
    assert "The four values are `blocked`, `warned`, `passed`, and `not_checked`" in _doc("docs/CHANGELOG.md")


# ---------- a rule at threshold 0 acts on every write, a file nothing looked at included (a known case) ----------

def test_config_says_that_no_rule_acts_on_a_file_outside_the_scope():
    """CONFIG's scope item said that a rule at threshold 0 acts on a file outside the scope; since the designer's
    answer Q6 B of 2026-11-30 no rule acts on it, alone as in its directory (test_scope_outside_alone.py), and
    docs/API.md's sentence on action_taken says the exception"""
    assert ("No enforcement rule acts on a file outside the scope, a rule at threshold 0 included, whether it is "
            "checked alone or in the answer of a directory") in _doc("CONFIG.md")
    assert ("A rule whose `threshold` is 0 acts on every write, a file nothing looked at included, except a file "
            "outside `scope`, on which no rule acts") in _doc("docs/API.md")


def test_config_says_it_of_an_exempt_file_and_of_an_ignored_file_too():
    """The two other sentences of CONFIG.md that said "nothing blocks" of a file that is not checked (found by stream
    tail-3, brief of stream check-project): an exempt file and a file ignored by .gitignore, in the words above"""
    config = _doc("CONFIG.md")
    words = "nothing blocks unless an enforcement rule's `threshold` is 0, which acts on every write)"
    assert f"`risk_level` `not_checked`, {words}, and `skipped_checks` holds `file exempt: <reason>`" in config
    assert f"`risk_level` `not_checked`, {words}, and `skipped_checks` holds \"file ignored by .gitignore\"" in config
    assert "nothing blocks)" not in config


@pytest.mark.parametrize("rule, before, after", [
    ({"check_type": "pre-write", "blocking": False}, (True, "warned"), "not_checked"),
    ({"check_type": "pre-write", "blocking": True}, (False, "blocked"), "warned"),
    ({"check_type": "post-write", "blocking": False}, (True, "not_checked"), "warned"),
], ids=["warn-pre", "block-pre", "warn-post"])
def test_a_rule_at_threshold_zero_answers_its_action_for_a_file_nothing_looks_at(tmp_path, rule, before, after):
    """The lead's ruling of 2026-11-28: the rule does what its threshold says and a gate setting is never loosened, so
    such a file gets the rule's action, not not_checked (the same on main; a blocking rule at 0 also makes the file's
    check not pass, which the recheck warns of)"""
    root = _on_disk(_project(tmp_path, "p", {"rules": [{"name": "zero", "threshold": 0, **rule}]}), "src/legacy.py")
    layer = EnforcementLayer(str(root))
    result = layer.check_before_write("src/legacy.py", CONTENT["src/legacy.py"])
    assert (result.passed, result.action_taken) == before
    assert layer.check_after_write("src/legacy.py").action_taken == after
