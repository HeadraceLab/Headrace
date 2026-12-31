"""Part B 8 of the designer's answers (S0 fact A-16): the status of the post-write recheck is "warned", distinct from
"passed", in the API's status field, not only in the text.

- check_after_write (the recheck's own entry point): its status field action_taken is "passed" for a file that passes
  (a warning-level finding below every threshold included) and "warned" when a post-write rule's threshold is reached
  or the written file does not pass; passed is True in every case, since the recheck never blocks. Pinned here.
- safe_write (EnforcementLayer.safe_write with the layer off and with force=True, safe_write_file, the MCP tool
  safe_write through tools/call): the recheck's status field is check.action_taken (step 3 of the result design, the
  designer's note on smaller choice 16): "warned" when the recheck warns and "passed" when it passes, while action, the
  write's own status, stays "written" and post_check keeps its words.
"""
import json

import pytest

from headrace import EnforcementLayer, Headrace, safe_write_file
from headrace.mcp_server import _handle_tool_call
from headrace.tools import get_all_tools

TOOLS = {tool.get_name(): tool for tool in get_all_tools()}
RULES_YAML = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
# case -> (path, content, the recheck's status): a file that passes; one naming warning (risk 15, below every
# threshold, the check passes); three error-level violations (risk 95, the threshold 80 of post_write_verify is
# reached); one error-level violation (risk 35, the check does not pass below every threshold)
CASES = {
    "passes": ("src/fine.py", "def fine_value():\n    return 1\n", "passed"),
    "warning-below-thresholds": ("src/warn.py", "def Bad():\n    return 1\n", "passed"),
    "threshold-reached": ("src/worst.py", "def case_value(text):\n    return eval(text) + eval(text) + eval(text)\n",
                          "warned"),
    "does-not-pass": ("src/error.py", "def case_value(text):\n    return eval(text)\n", "warned"),
}
WARNED = sorted(case for case, (_, _, status) in CASES.items() if status == "warned")
PASSED = sorted(case for case, (_, _, status) in CASES.items() if status == "passed")
WRITERS = ("api.safe_write", "api.safe_write.force", "api.safe_write_file", "mcp.safe_write")


def _project(base, name, enforcement):
    root = base / name
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES_YAML, encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement}), encoding="utf-8")
    return root


def _write(entry, capsys, tmp_path, rel, content):
    """The answer of the entry point that writes rel: the layer off (so a file that does not pass is written), or on
    with force=True"""
    if entry == "api.safe_write.force":
        return EnforcementLayer(str(_project(tmp_path, "on", {}))).safe_write(rel, content, force=True)
    root = _project(tmp_path, "off", {"enabled": False})
    if entry == "api.safe_write":
        return EnforcementLayer(str(root)).safe_write(rel, content)
    if entry == "api.safe_write_file":
        return safe_write_file(rel, content, project_path=str(root))
    capsys.readouterr()
    _handle_tool_call(1, {"name": "safe_write", "arguments": {"file_path": rel, "content": content}},
                      Headrace(str(root)), TOOLS)
    result = json.loads(capsys.readouterr().out.strip())["result"]
    assert result.get("isError") is not True, result
    return json.loads(result["content"][0]["text"])


@pytest.mark.parametrize("case", sorted(CASES))
def test_check_after_write_says_the_status_in_action_taken(tmp_path, case):
    rel, content, status = CASES[case]
    root = _project(tmp_path, "p", {"enabled": False})
    (root / rel).parent.mkdir(parents=True)
    (root / rel).write_text(content, encoding="utf-8")
    result = EnforcementLayer(str(root)).check_after_write(rel)
    assert (result.passed, result.action_taken) == (True, status)
    assert result.message.startswith("post-write recheck warning: " if status == "warned"
                                     else "post-write recheck passed: ")


@pytest.mark.parametrize("entry", WRITERS)
@pytest.mark.parametrize("case", PASSED)
def test_safe_write_of_a_file_that_passes_says_warned_nowhere(capsys, tmp_path, entry, case):
    rel, content, _ = CASES[case]
    written = _write(entry, capsys, tmp_path, rel, content)
    assert (written["success"], written["action"]) == (True, "written")
    assert written["post_check"].startswith("post-write recheck passed: ")
    assert "warned" not in written.values()
    assert written["check"]["action_taken"] == "passed"


@pytest.mark.parametrize("entry", WRITERS)
@pytest.mark.parametrize("case", WARNED)
def test_safe_write_says_the_recheck_s_warning_in_its_text(capsys, tmp_path, entry, case):
    """The present answer: action "written", the warning in post_check's text only"""
    rel, content, _ = CASES[case]
    written = _write(entry, capsys, tmp_path, rel, content)
    assert (written["success"], written["action"]) == (True, "written")
    assert written["post_check"].startswith("post-write recheck warning: ")


@pytest.mark.parametrize("entry", WRITERS)
@pytest.mark.parametrize("case", WARNED)
def test_safe_write_says_warned_in_a_status_field(capsys, tmp_path, entry, case):
    """Part B 8: the recheck's status in a field, check.action_taken, not only in post_check's text"""
    rel, content, _ = CASES[case]
    written = _write(entry, capsys, tmp_path, rel, content)
    assert (written["action"], written["check"]["action_taken"]) == ("written", "warned")
    assert written["check"]["message"] == written["post_check"]
