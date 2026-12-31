"""Step 3 of the result design: safe_write's answer gains check, the enforcement result of the check the write made
(smaller choices 3, 4, 8, 9, 15 and 16):

- written: the recheck's enforcement result; blocked: the pre-write check's; failed after a pre-write check: that
  check's; no check for a refused write, a content that cannot be encoded as UTF-8, or a write failing under force;
- inside check: passed, message, action_taken, then the result's fields in check_file's order, built from the result's
  layout; the MCP tool lists the counted findings, the API every finding with its mark;
- the API's answer gains skipped_checks as the tool gives it; force=True gains the written file's baseline counts;
- check.action_taken carries the recheck's status while action keeps meaning the write.
"""
import json
import os
import sys

import pytest

from conformance.entry_calls import cli, tool
from headrace import EnforcementLayer, Headrace, safe_write_file
import headrace.core_result_json as serialiser
import headrace.core_result_layouts as layouts

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

RULES_YAML = ("forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
              "exemptions:\n  - pattern: src/legacy.py\n    reason: kept as it is\n")
CONTENT = {
    "src/error.py": "def case_value(text):\n    return eval(text)\n",
    "src/fine.py": "def fine_value():\n    return 1\n",
    "src/warn.py": "def Bad():\n    return 1\n",
    "src/legacy.py": "def OldName(text):\n    return eval(text)\n",
}
VERDICT_KEYS = ("passed", "message", "action_taken")
RESULT_ORDER = ["file", "risk_score", "go_ahead", "risk_level", "summary", "violations", "skipped_checks",
                "skipped_checks_count", "skips", "skips_count", "thresholds", "score_points", "block_reason", "baseline", "analysis_mode"]


def _project(base, name, enforcement=None):
    root = base / name
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES_YAML, encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement or {}}),
                                                        encoding="utf-8")
    return root


def _less_verdict(check):
    return {key: value for key, value in check.items() if key not in VERDICT_KEYS}


# ---------- written, blocked, failed after a check ----------

@pytest.mark.parametrize("rel", ["src/fine.py", "src/warn.py", "src/error.py", "src/legacy.py"])
def test_a_written_file_s_check_is_the_recheck_s_enforcement_result(tmp_path, rel):
    root = _project(tmp_path, "p", {"enabled": False})
    written = EnforcementLayer(str(root)).safe_write(rel, CONTENT[rel])
    after = EnforcementLayer(str(root)).check_after_write(rel)
    assert written["action"] == "written"
    check = written["check"]
    assert [check[key] for key in VERDICT_KEYS] == [after.passed, after.message, after.action_taken]
    assert check["message"] == written["post_check"]
    assert list(check)[:3] == list(VERDICT_KEYS)
    assert [key for key in list(check)[3:]] == [key for key in RESULT_ORDER if key in check]
    assert _less_verdict(check) == tool(root, "check_file", {"file_path": rel})


def test_check_comes_after_the_write_s_keys_and_before_skipped_checks(tmp_path):
    root = _project(tmp_path, "p", {"enabled": False})
    written = EnforcementLayer(str(root)).safe_write("src/warn.py", CONTENT["src/warn.py"])
    assert list(written)[-3:] == ["check", "skipped_checks", "skips"]  # (skips: design K3)
    assert written["skipped_checks"] == written["check"]["skipped_checks"]


def test_a_blocked_write_s_check_is_enforcement_check_s_answer_for_the_content(tmp_path):
    root = _project(tmp_path, "p")
    blocked = EnforcementLayer(str(root)).safe_write("src/error.py", CONTENT["src/error.py"])
    answer = tool(root, "enforcement_check", {"file_path": "src/error.py", "content": CONTENT["src/error.py"]})
    assert blocked["action"] == "blocked" and blocked["check"]["action_taken"] == "blocked"
    assert blocked["check"]["passed"] is False and blocked["check"]["message"] == blocked["message"]
    assert blocked["check"] == answer  # key order aside
    assert list(blocked)[-3:] == ["check", "skipped_checks", "skips"]


@POSIX_MODES
def test_a_write_that_fails_after_a_pre_write_check_carries_that_check(tmp_path):
    root = _project(tmp_path, "p")
    (root / "ro").mkdir()
    (root / "ro" / "x.py").write_text("def ro_value():\n    return 1\n", encoding="utf-8")
    os.chmod(root / "ro", 0o555)
    try:
        failed = EnforcementLayer(str(root)).safe_write("ro/x.py", CONTENT["src/fine.py"])
    finally:
        os.chmod(root / "ro", 0o755)
    answer = tool(root, "enforcement_check", {"file_path": "ro/x.py", "content": CONTENT["src/fine.py"]})
    assert failed["action"] == "failed" and failed["check"] == answer
    assert failed["skipped_checks"] == []  # as the MCP tool gives it for a write that is not made


@pytest.mark.parametrize("case", ["refused", "unencodable", "unencodable-force",
                                  pytest.param("failed-force", marks=POSIX_MODES)])
def test_no_check_where_the_write_made_none(tmp_path, case):
    root = _project(tmp_path, "p")
    layer = EnforcementLayer(str(root))
    if case == "refused":
        answer = layer.safe_write("src/notes.cfg", "a = 1\n")
    elif case.startswith("unencodable"):
        answer = layer.safe_write("src/odd.py", "x = '\ud800'\n", force=case.endswith("force"))
    else:
        (root / "ro").mkdir()
        os.chmod(root / "ro", 0o555)
        try:
            answer = layer.safe_write("ro/x.py", CONTENT["src/fine.py"], force=True)
        finally:
            os.chmod(root / "ro", 0o755)
    assert answer["action"] in ("rejected", "failed") and "check" not in answer
    assert answer["skipped_checks"] == [] and list(answer)[-2:] == ["skipped_checks", "skips"]


# ---------- the counted findings in the MCP tool; every finding with its mark in the API ----------

GROWN = "".join(f"VALUE_{i} = {i}\n" for i in range(60))


def test_the_mcp_check_lists_the_counted_findings_and_the_api_s_every_finding_with_its_mark(tmp_path):
    root = _project(tmp_path, "b", {"enabled": False})
    with open(root / ".headrace" / "rules.yaml", "a", encoding="utf-8") as rules:
        rules.write("size:\n  max_file_lines: 40\n")  # the grown file is too long: a new finding beside a known one
    (root / "src").mkdir()
    (root / "src" / "grow.py").write_text("".join(f"VALUE_{i} = {i}\n" for i in range(10)), encoding="utf-8")
    cli(root, "baseline")
    answer = tool(root, "safe_write", {"file_path": "src/grow.py", "content": GROWN})
    api = EnforcementLayer(str(root)).safe_write("src/grow.py", GROWN)
    marks = [item.get("baseline") for item in api["check"]["violations"]]
    assert "known" in marks and "new" in marks
    assert answer["check"]["violations"] == [item for item in api["check"]["violations"]
                                             if item.get("baseline") != "known"]
    assert answer["check"]["baseline"] == api["check"]["baseline"]


# ---------- force=True, skipped_checks ----------

def test_a_forced_write_carries_the_written_file_s_baseline_counts(tmp_path):
    root = _project(tmp_path, "b")
    (root / "src").mkdir()
    (root / "src" / "grow.py").write_text("x = 1\n", encoding="utf-8")
    cli(root, "baseline")
    forced = EnforcementLayer(str(root)).safe_write("src/error.py", CONTENT["src/error.py"], force=True)
    counts = Headrace(str(root)).check_file("src/error.py").__dict__["baseline"]
    assert forced["baseline"] == forced["check"]["baseline"] == counts


@pytest.mark.parametrize("rel", ["src/warn.py", "src/error.py", "src/legacy.py"])
def test_the_api_s_skipped_checks_are_the_mcp_tool_s(tmp_path, rel):
    root = _project(tmp_path, "p")
    api = EnforcementLayer(str(_project(tmp_path, "q"))).safe_write(rel, CONTENT[rel])
    answer = tool(root, "safe_write", {"file_path": rel, "content": CONTENT[rel]})
    assert api["skipped_checks"] == answer["skipped_checks"]


# ---------- check.action_taken: the recheck's status; action: the write's (Part B 8) ----------

@pytest.mark.parametrize("rel, status", [("src/fine.py", "passed"), ("src/error.py", "warned"),
                                         ("src/legacy.py", "not_checked")])
def test_check_action_taken_is_the_recheck_s_status_while_action_stays_written(tmp_path, rel, status):
    root = _project(tmp_path, "p", {"enabled": False})
    for written in (EnforcementLayer(str(root)).safe_write(rel, CONTENT[rel]),
                    safe_write_file(rel, CONTENT[rel], project_path=str(root)),
                    tool(root, "safe_write", {"file_path": rel, "content": CONTENT[rel]})):
        assert (written["action"], written["check"]["action_taken"]) == ("written", status)
        assert written["check"]["passed"] is True


# ---------- check follows the result's layout ----------

def _probe(slot):
    return getattr(slot.source, "probe", None) or f"seen in {type(slot.source).__name__}"


def test_a_slot_added_to_the_result_s_layout_appears_in_check(tmp_path, monkeypatch):
    monkeypatch.setitem(layouts.LAYOUTS, layouts.RESULT, layouts.LAYOUTS[layouts.RESULT] + ("probe@probe",))
    monkeypatch.setitem(serialiser._VARIANTS, "probe@probe", _probe)
    root = _project(tmp_path, "p", {"enabled": False})
    written = EnforcementLayer(str(root)).safe_write("src/fine.py", CONTENT["src/fine.py"])
    blocked = EnforcementLayer(str(_project(tmp_path, "q"))).safe_write("src/error.py", CONTENT["src/error.py"])
    for answer in (written, blocked):
        assert list(answer["check"])[-1] == "probe" and answer["check"]["probe"] == "seen in CheckResult"


# ---------- the documents ----------

def _doc(name):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")


def test_api_md_says_that_rejected_and_failed_are_the_gate_s_words():
    api = _doc("docs/API.md")
    assert ("For `rejected` and `failed`, `risk_score` and `violations` are the gate's words, not the result of a "
            "check") in api
    assert "| `check` |" in api and "| `skipped_checks` |" in api
