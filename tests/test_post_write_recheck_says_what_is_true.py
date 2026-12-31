"""AZL-28 (review finding 9 of stage S0): the post-write recheck never blocks, and what it says is true.

- When the check of the written file does not pass (its check result carries a block reason) and no post-write rule's
  threshold is reached, the recheck answers action_taken "warned" and the message
  "post-write recheck warning: the check does not pass: <block reason> (risk N/100)", and emits on_warn with the keys
  of the threshold case (file, risk_score, rule, phase), rule being the empty string.
- The threshold case keeps its message and action; when the threshold is reached and the check does not pass, the
  threshold message stays and on_warn is emitted once.
- A file whose check passes keeps "post-write recheck passed: risk N/100", a file no check ran for
  "post-write recheck: <summary>" with the status not_checked (Part B 9); a layer without post-write rules rechecks
  the written file all the same (the designer's answer 3 A, step 2 of the result design) and says what is true.
- safe_write's post_check carries the recheck's message in every entry point that shows it (the API's safe_write with
  the enforcement layer off or force=True, safe_write_file, the MCP tool safe_write with the enforcement layer off);
  passed stays True and the answer's other fields do not change.
"""
import json

import pytest

from headrace import EnforcementLayer, Headrace, safe_write_file
from headrace.mcp_server import _handle_tool_call
from headrace.tools import get_all_tools

TOOLS = {tool.get_name(): tool for tool in get_all_tools()}
RULES_YAML = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
ALLOW_C = {"allow_extensions": [".c"]}
PRE_WRITE_ONLY = [{"name": "pre_write_check", "check_type": "pre-write", "threshold": 60, "blocking": True}]

# rel -> content: an error-level violation at risk 35; seven naming warnings at risk 75 (not below the pass
# threshold 60); three error-level violations at risk 95 (the threshold 80 of post_write_verify is reached); a file
# that passes; a file of a type Headrace has no checks for
CONTENT = {
    "src/error.py": "def case_value(text):\n    return eval(text)\n",
    "src/risky.py": "".join(f"def Bad{i}():\n    return {i}\n\n\n" for i in range(7)),
    "src/worst.py": "def case_value(text):\n    return eval(text) + eval(text) + eval(text)\n",
    "src/fine.py": "def fine_value():\n    return 1\n",
    "native/fast.c": "int main(void) { return 0; }\n",
}
DOES_NOT_PASS = {
    "src/error.py": "post-write recheck warning: the check does not pass: error-level violations exist (risk 35/100)",
    "src/risky.py": ("post-write recheck warning: the check does not pass: risk score reached threshold 60: "
                     "naming 70 + test_presence 5 = 75 (risk 75/100)"),
}
THRESHOLD = {"src/worst.py": "post-write recheck warning: risk 95/100 reaches the threshold 80 of rule post_write_verify"}
PASSES = {"src/fine.py": "post-write recheck passed: risk 5/100",
          "native/fast.c": "post-write recheck: ⏭️ not checked, Headrace has no checks for .c files: native/fast.c"}
STATUS = {"src/fine.py": "passed", "native/fast.c": "not_checked"}
EXPECTED = {**DOES_NOT_PASS, **THRESHOLD, **PASSES}
WARNED = {**DOES_NOT_PASS, **THRESHOLD}
WRITERS = ("api.safe_write", "api.safe_write.force", "api.safe_write_file", "mcp.safe_write")


def _project(base, name, enforcement):
    root = base / name
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES_YAML, encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement, "safe_write": ALLOW_C}),
                                                        encoding="utf-8")
    return root


@pytest.fixture
def off(tmp_path):
    """The enforcement layer off (the default rules), so safe_write writes a file that does not pass"""
    return _project(tmp_path, "off", {"enabled": False})


@pytest.fixture
def on(tmp_path):
    """The enforcement layer on (the default rules): safe_write writes a file that does not pass only with force"""
    return _project(tmp_path, "on", {})


@pytest.fixture
def no_post_rules(tmp_path):
    return _project(tmp_path, "none", {"enabled": False, "rules": PRE_WRITE_ONLY})


def _mcp_safe_write(capsys, root, rel, content):
    capsys.readouterr()
    _handle_tool_call(1, {"name": "safe_write", "arguments": {"file_path": rel, "content": content}},
                      Headrace(str(root)), TOOLS)
    result = json.loads(capsys.readouterr().out.strip())["result"]
    assert result.get("isError") is not True, result
    return json.loads(result["content"][0]["text"])


def _write(entry, capsys, roots, rel):
    """The answer of the entry point that writes rel; roots: (enforcement off, enforcement on)"""
    off, on = roots
    content = CONTENT[rel]
    if entry == "api.safe_write":
        return EnforcementLayer(str(off)).safe_write(rel, content)
    if entry == "api.safe_write.force":
        return EnforcementLayer(str(on)).safe_write(rel, content, force=True)
    if entry == "api.safe_write_file":
        return safe_write_file(rel, content, project_path=str(off))
    return _mcp_safe_write(capsys, off, rel, content)


def _on_disk(root, rel):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(CONTENT[rel], encoding="utf-8")
    return root


def _recheck(root, rel):
    """(the recheck's result, the on_warn payloads it emitted) for rel as written in root"""
    layer = EnforcementLayer(str(_on_disk(root, rel)))
    events = []
    layer.register_callback("on_warn", events.append)
    return layer.check_after_write(rel), events


# ---------- check_after_write: the four cases ----------

@pytest.mark.parametrize("rel", sorted(DOES_NOT_PASS))
def test_a_file_that_does_not_pass_below_every_threshold_is_a_warning(off, rel):
    result, _ = _recheck(off, rel)
    check = Headrace(str(off)).check_file(rel)
    assert check.go_ahead is False and check.block_reason
    assert (result.passed, result.action_taken) == (True, "warned")
    assert result.message == DOES_NOT_PASS[rel]
    assert result.message == (f"post-write recheck warning: the check does not pass: {check.block_reason} "
                              f"(risk {check.risk_score}/100)")
    assert result.block_reason == check.block_reason and result.risk_score == check.risk_score


@pytest.mark.parametrize("enforcement", [{"enabled": False}, {}], ids=["off", "on"])
def test_the_recheck_answers_the_same_whether_the_enforcement_layer_is_on_or_off(tmp_path, enforcement):
    for number, (rel, message) in enumerate(EXPECTED.items()):  # a project of its own for each file
        result, _ = _recheck(_project(tmp_path, f"p{number}", enforcement), rel)
        assert result.passed is True and result.message == message, rel


def test_the_threshold_case_keeps_its_message_when_the_check_does_not_pass_either(off):
    result, _ = _recheck(off, "src/worst.py")
    assert Headrace(str(off)).check_file("src/worst.py").block_reason == "error-level violations exist"
    assert (result.passed, result.action_taken, result.message) == (True, "warned", THRESHOLD["src/worst.py"])


@pytest.mark.parametrize("rel", sorted(PASSES))
def test_a_file_that_passes_or_that_no_check_ran_for_keeps_its_words(off, rel):
    result, events = _recheck(off, rel)
    assert (result.passed, result.action_taken, result.message) == (True, STATUS[rel], PASSES[rel])
    assert result.block_reason is None and events == []


@pytest.mark.parametrize("rel", sorted(CONTENT))
def test_without_post_write_rules_the_recheck_says_what_is_true(no_post_rules, rel):
    """No threshold of a post-write rule is reached: the recheck warns of a file that does not pass and passes the
    others, as with the default rules below their threshold (the designer's answer 3 A)"""
    result, events = _recheck(no_post_rules, rel)
    expected = THRESHOLD.get(rel) and ("post-write recheck warning: the check does not pass: error-level violations "
                                       "exist (risk 95/100)")
    assert result.passed is True and result.message == (expected or EXPECTED[rel])
    assert result.action_taken == ("warned" if rel in WARNED else STATUS[rel])
    assert len(events) == (1 if rel in WARNED else 0)


# ---------- the on_warn event ----------

@pytest.mark.parametrize("rel", sorted(DOES_NOT_PASS))
def test_the_warning_emits_on_warn_once_with_the_keys_of_the_threshold_case(off, rel):
    result, events = _recheck(off, rel)
    assert events == [{"file": rel, "risk_score": result.risk_score, "rule": "", "phase": "post-write"}]


def test_the_threshold_case_emits_on_warn_once(off):
    result, events = _recheck(off, "src/worst.py")
    assert events == [{"file": "src/worst.py", "risk_score": 95, "rule": "post_write_verify", "phase": "post-write"}]
    assert list(events[0]) == ["file", "risk_score", "rule", "phase"]


def test_safe_write_emits_one_post_write_warning_and_carries_it_in_after_write(on):
    layer = EnforcementLayer(str(on))
    events = []
    layer.register_callback("on_warn", lambda data: events.append(("on_warn", data)))
    layer.register_callback("after_write", lambda data: events.append(("after_write", data)))
    written = layer.safe_write("src/error.py", CONTENT["src/error.py"], force=True)
    assert [name for name, _ in events] == ["on_warn", "after_write"]
    assert events[0][1] == {"file": "src/error.py", "risk_score": 35, "rule": "", "phase": "post-write"}
    post = events[1][1]["post_check"]
    assert (post["passed"], post["action_taken"], post["message"]) == (True, "warned", written["post_check"])


# ---------- safe_write's post_check in every entry point ----------

@pytest.mark.parametrize("entry", WRITERS)
@pytest.mark.parametrize("rel", sorted(EXPECTED))
def test_post_check_carries_the_recheck_s_message(capsys, off, on, entry, rel):
    written = _write(entry, capsys, (off, on), rel)
    assert written["success"] is True and written["action"] == "written", written
    assert written["post_check"] == EXPECTED[rel]


@pytest.mark.parametrize("entry", WRITERS)
@pytest.mark.parametrize("rel", sorted(WARNED))
def test_the_other_fields_of_the_written_answer_are_the_check_s(capsys, off, on, entry, rel):
    written = _write(entry, capsys, (off, on), rel)
    check = Headrace(str(on if entry == "api.safe_write.force" else off)).check_file(rel)
    assert written["message"] == f"file written: {rel}"
    assert (written["risk_score"], written["score_points"]) == (check.risk_score, check.score_points)
    assert written["block_reason"] == check.block_reason
    keys = ["success", "message", "risk_score", "action", "score_points", "block_reason", "post_check"]
    keys += ["pre_check"] if entry != "api.safe_write.force" else []
    keys += ["check", "skipped_checks"]  # step 3 of the result design: the recheck's enforcement result, its notes
    keys += ["skipped_checks_count"] if entry.startswith("mcp.") else []  # their number (design K6, C2c)
    keys += ["skips"] + (["skips_count"] if entry.startswith("mcp.") else [])  # its records of cuts (design K3)
    assert list(written) == keys


@pytest.mark.parametrize("entry", WRITERS)
def test_post_check_without_post_write_rules(capsys, no_post_rules, entry):
    written = _write(entry, capsys, (no_post_rules, no_post_rules), "src/error.py")
    assert written["action"] == "written" and written["post_check"] == DOES_NOT_PASS["src/error.py"]
    assert (written["risk_score"], written["block_reason"]) == (35, "error-level violations exist")


def test_the_pre_write_check_still_blocks_with_the_enforcement_layer_on(on):
    blocked = EnforcementLayer(str(on)).safe_write("src/error.py", CONTENT["src/error.py"])
    assert blocked["action"] == "blocked" and "post_check" not in blocked
    assert not (on / "src" / "error.py").exists()


# ---------- the documents ----------

def test_api_md_states_each_form_of_post_check_as_the_program_writes_it(off):
    from pathlib import Path
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    row = next(line for line in api.splitlines() if line.startswith("| `post_check` |"))
    template = "post-write recheck warning: the check does not pass: <block_reason> (risk <score>/100)"
    assert f"`{template}`" in row and "which never blocks" in row
    assert "`post-write recheck passed: risk <score>/100`" in row and "no post-write recheck rules" not in row
    result, _ = _recheck(off, "src/error.py")
    check = Headrace(str(off)).check_file("src/error.py")
    assert result.message == template.replace("<block_reason>", check.block_reason).replace(
        "<score>", str(check.risk_score))
    assert "or the empty string when the written file does not pass below every threshold" in api
    assert "from the pre-write check, which gives no `phase`" in api


@pytest.mark.parametrize("enforcement, content, rule", [
    ({"enabled": False}, CONTENT["src/risky.py"], "pre_write_check"),
    ({"rules": [{"name": "soft", "check_type": "pre-write", "threshold": 5, "blocking": False}] + PRE_WRITE_ONLY},
     CONTENT["src/fine.py"], "soft"),
], ids=["layer-off", "non-blocking-rule"])
def test_a_pre_write_warning_carries_no_phase(tmp_path, enforcement, content, rule):
    """The pre-write on_warn, as API.md states it beside the post-write one: file, risk_score and rule, no phase"""
    layer = EnforcementLayer(str(_project(tmp_path, "pre", enforcement)))
    events = []
    layer.register_callback("on_warn", events.append)
    result = layer.check_before_write("src/new.py", content)
    assert result.action_taken == "warned"
    assert events == [{"file": "src/new.py", "risk_score": result.risk_score, "rule": rule}]
