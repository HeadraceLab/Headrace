"""enforcement_check (MCP) also returns go_ahead, summary and risk_level, with the values check_file gives for the
same content and path; its existing keys stay (ruling V2 of the follow-up round of 2026-11-13)."""
import json

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer
from headrace.tools.check_tools import CheckFileTool
from headrace.tools.enforcement_tools import EnforcementCheckTool

LONG = "def BadFunctionName():\n" + "".join(f"    x{i} = {i}\n" for i in range(60)) + "    return 0\n"
EXISTING = ["passed", "message", "risk_score", "violations", "action_taken", "skipped_checks"]

CONTENTS = {
    "src/app/fine.py": "def run():\n    return 2\n",
    "src/app/long.py": LONG,
    "src/app/broken.py": "def f(:\n",
    "native/big.c": LONG,
    "gen/x.py": LONG,
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".gitignore").write_text("gen/\n", encoding="utf-8")
    for rel, code in CONTENTS.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(code, encoding="utf-8")
    return root


@pytest.mark.parametrize("rel", sorted(CONTENTS))
def test_the_verdict_keys_are_those_of_check_file(project, rel):
    guard = Headrace(str(project))
    checked = CheckFileTool().execute_tool(guard, {"file_path": rel})
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": rel, "content": CONTENTS[rel]})
    assert list(result)[:len(EXISTING)] == EXISTING
    assert {key: result[key] for key in ("go_ahead", "summary", "risk_level")} == \
        {key: checked[key] for key in ("go_ahead", "summary", "risk_level")}
    assert result["risk_score"] == checked["risk_score"]


def test_a_failing_file_is_no_go_also_when_the_layer_only_warns(project):
    (project / ".headrace").mkdir()
    (project / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"enabled": False}}),
                                                          encoding="utf-8")
    guard = Headrace(str(project))
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": "src/app/broken.py", "content": "def f(:\n"})
    assert result["passed"] is True and result["action_taken"] == "warned"
    assert result["go_ahead"] is False and result["risk_level"] in ("medium", "high", "critical")
    assert result["summary"] == CheckFileTool().execute_tool(guard, {"file_path": "src/app/broken.py"})["summary"]


def test_check_before_write_carries_the_check_verdict(project):
    guard = Headrace(str(project))
    layer = EnforcementLayer(str(project), guard=guard)
    outcome = layer.check_before_write("native/new.c", LONG)
    check = guard.check_new_code("native/new.c", LONG)
    assert (outcome.go_ahead, outcome.summary, outcome.risk_level) == (check.go_ahead, check.summary,
                                                                        check.risk_level)
