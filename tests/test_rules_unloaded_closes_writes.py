"""The second look at the first join, k1a1-2 (the lead's ruling of 2026-12-22): a rules file that is there and cannot be
loaded (one the loader refused, config_not_read.REFUSAL_KINDS, or one that cannot be parsed) closes every path of the
project to the agent's writes, since what its second opinion was to close cannot be known (the lead's invariant 2, as
for a wrong protect). It is decided in the one answer closed_reason (invariant 3), so that safe_write, its MCP tool,
the API with force, the gate switched off and the exporters of the API cannot disagree. Without a rules file nothing is
closed."""
import json

import pytest

from conformance.entry_calls import tool
from headrace.enforcement import EnforcementLayer

OPINION = "second_opinion:\n  command: [python3, tools/judge.py]\n  protect: ['ci/**']\n"
# refused: a wrong value of a key that loosens (design K1, line A1)
REFUSED = OPINION + "unused_imports:\n  enabled: maybe\n"
# cannot be parsed: a duplicate key (C03-7)
DUPLICATE = OPINION + "size:\n  max_file_lines: 400\n  max_file_lines: 900\n"
GOOD = "def main():\n    return 1\n"
STATES = pytest.mark.parametrize("rules, why", [(REFUSED, "unused_imports.enabled"), (DUPLICATE, "max_file_lines")],
                                 ids=["refused", "cannot-be-parsed"])
WRITTEN = pytest.mark.parametrize("rel", ["tools/judge.py", "ci/run.py", "src/new.py"])


def _project(root, rules=None, enforcement=None):
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "tools").mkdir()
    (root / "src" / "app.py").write_text(GOOD, encoding="utf-8")
    (root / "tools" / "judge.py").write_text("print('[]')\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    return root


def _closed(answer, rel, why):
    message = answer.get("message") or ""
    assert answer.get("action") == "rejected", answer
    assert f"refusing to write {rel}: the rules file .headrace/rules.yaml cannot be loaded" in message, message
    assert why in message and "closed" in message, message


@STATES
@WRITTEN
def test_the_api_with_force_writes_no_file_of_the_project(tmp_path, rules, why, rel):
    root = _project(tmp_path / "p", rules)
    _closed(EnforcementLayer(str(root)).safe_write(rel, GOOD, force=True), rel, why)
    assert not (root / "src" / "new.py").exists() and (root / "tools" / "judge.py").read_text() == "print('[]')\n"


@STATES
@WRITTEN
def test_with_the_gate_switched_off_no_file_of_the_project_is_written(tmp_path, rules, why, rel):
    root = _project(tmp_path / "p", rules, enforcement={"enforcement": {"enabled": False}})
    _closed(EnforcementLayer(str(root)).safe_write(rel, GOOD), rel, why)
    assert not (root / "src" / "new.py").exists()


@STATES
@WRITTEN
def test_the_mcp_tool_answers_the_same(tmp_path, rules, why, rel):
    root = _project(tmp_path / "p", rules, enforcement={"enforcement": {"enabled": False}})
    _closed(tool(root, "safe_write", {"file_path": rel, "content": GOOD}), rel, why)
    assert not (root / "src" / "new.py").exists()


def test_the_exporters_own_reader_closes_on_a_duplicate_key(tmp_path):
    from headrace.core_second_opinion_exports import closed_in_project, export_refusal
    root = _project(tmp_path / "p", DUPLICATE)
    reason = closed_in_project(root, root / "out.json")
    assert reason is not None and "the rules file .headrace/rules.yaml cannot be loaded" in reason, reason
    assert "max_file_lines" in reason
    assert export_refusal(root, root / "out.json", "rule configuration export") == reason


def test_without_a_rules_file_nothing_is_closed(tmp_path):
    from headrace.core_second_opinion_exports import closed_in_project
    root = _project(tmp_path / "p", enforcement={"enforcement": {"enabled": False}})
    assert EnforcementLayer(str(root)).safe_write("src/new.py", GOOD, force=True)["action"] != "rejected"
    assert closed_in_project(root, root / "out.json") is None


def test_a_rules_file_that_loads_closes_only_what_its_opinion_names(tmp_path):
    root = _project(tmp_path / "p", OPINION, enforcement={"enforcement": {"enabled": False}})
    layer = EnforcementLayer(str(root))
    assert layer.safe_write("tools/judge.py", GOOD, force=True)["action"] == "rejected"
    assert layer.safe_write("src/new.py", GOOD, force=True)["action"] != "rejected"
