"""Baseline, design ruling 6 and decisions "Batch 3, A10" point 4: the MCP check results (check_new_code, check_file,
pre_flight_check, enforcement_check, safe_write) list only the new and worsened findings in violations and carry the
baseline counts; check_file with known: true also lists the known ones; without a baseline nothing changes. The
baseline file cannot be written through any MCP tool."""
import pytest

from _size_limits import FUNCTION, over
from headrace.baseline import finding_entry, render
from headrace.guard import Headrace
from headrace.tools.base import validate_arguments
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool
from headrace.tools.sync_tools import SyncExportTool

# one line past the range of Python's function limit (design A: asked of the product), a warning
LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(over("python", FUNCTION) - 1)) + "\n"
BAD_NAME = "\n\ndef badName():\n    return 1\n"
LONGER = LONG.replace("    x0 = 0\n", "    x0 = 0\n" + "    y = 1\n" * 8)
COUNTS = {"file": ".headrace/baseline.json", "known": 2, "new": 0, "worsened": 1, "fixed": 0}


def _snapshot(root, *names):
    guard = Headrace(str(root), baseline=False)
    entries = [finding_entry(v, name) for name in names for v in guard.check_file(name).violations]
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-13T00:00:00Z"), encoding="utf-8")


@pytest.fixture
def guard(tmp_path):
    (tmp_path / "a.py").write_text(LONG + BAD_NAME, encoding="utf-8")
    _snapshot(tmp_path, "a.py")
    return Headrace(str(tmp_path))


def _listed(result):
    return sorted((v["type"], v.get("baseline"), v.get("was")) for v in result["violations"])


def test_check_new_code_lists_only_new_and_worsened(guard):
    result = CheckNewCodeTool().execute(guard, {"file_path": "a.py", "code": LONGER + BAD_NAME})
    assert _listed(result) == [("size", "worsened", over("python", FUNCTION))]
    assert result["baseline"] == COUNTS and result["risk_score"] == 10 and result["go_ahead"]


def test_check_file_lists_the_known_findings_only_when_asked(guard, tmp_path):
    (tmp_path / "a.py").write_text(LONGER + BAD_NAME, encoding="utf-8")
    plain = CheckFileTool().execute(guard, {"file_path": "a.py"})
    assert _listed(plain) == [("size", "worsened", over("python", FUNCTION))] and "known_violations" not in plain
    asked = CheckFileTool().execute(guard, {"file_path": "a.py", "known": True})
    assert _listed(asked) == _listed(plain) and asked["baseline"] == COUNTS
    assert sorted(v["type"] for v in asked["known_violations"]) == ["naming", "test_presence"]
    assert {v["baseline"] for v in asked["known_violations"]} == {"known"}
    schema = CheckFileTool().get_tool_schema()["inputSchema"]
    assert validate_arguments(schema, {"file_path": "a.py", "known": True}) is None
    assert validate_arguments(schema, {"file_path": "a.py", "known": "yes"}) is not None


def test_pre_flight_counts_and_recommends_only_new_and_worsened(guard):
    result = PreFlightCheckTool().execute(guard, {"file_path": "a.py", "code": LONGER + BAD_NAME})
    assert result["violations_count"] == 1 and _listed(result) == [("size", "worsened", over("python", FUNCTION))]
    assert result["baseline"] == COUNTS
    assert "consider adding tests" not in result["recommendations"]


def test_enforcement_check_lists_only_new_and_worsened_and_a_known_error_does_not_block(tmp_path):
    view = "from src.repositories.r import get\n"
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "repositories").mkdir(parents=True)
    (tmp_path / "src" / "repositories" / "r.py").write_text("def get():\n    return 1\n", encoding="utf-8")
    (tmp_path / "src" / "views" / "v.py").write_text(view, encoding="utf-8")
    _snapshot(tmp_path, "src/views/v.py")
    guard = Headrace(str(tmp_path))
    result = EnforcementCheckTool().execute(guard, {"file_path": "src/views/v.py", "content": view})
    assert result["passed"] and result["action_taken"] == "passed" and result["violations"] == []
    assert result["baseline"]["known"] == 2
    blocked = EnforcementCheckTool().execute(guard, {"file_path": "src/views/w.py", "content": view})
    assert not blocked["passed"] and blocked["violations"] and "baseline" in blocked


def test_safe_write_lists_only_new_and_worsened(guard, tmp_path):
    result = SafeWriteTool().execute(guard, {"file_path": "a.py", "content": LONGER + BAD_NAME})
    assert result["action"] == "written" and result["risk_score"] == 10 and result["baseline"] == COUNTS
    blocked = SafeWriteTool().execute(guard, {"file_path": "c.py", "content": "def broken(:\n"})
    assert blocked["action"] == "blocked" and blocked["baseline"]["new"] == 2
    assert all(v["baseline"] == "new" for v in blocked["violations"])


def test_without_a_baseline_the_mcp_results_have_no_baseline_key(tmp_path):
    (tmp_path / "a.py").write_text(LONG + BAD_NAME, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    for result in (CheckNewCodeTool().execute(guard, {"file_path": "a.py", "code": LONG}),
                   CheckFileTool().execute(guard, {"file_path": "a.py", "known": True}),
                   PreFlightCheckTool().execute(guard, {"file_path": "a.py", "code": LONG}),
                   EnforcementCheckTool().execute(guard, {"file_path": "a.py", "content": LONG}),
                   SafeWriteTool().execute(guard, {"file_path": "b.py", "content": LONG})):
        assert "baseline" not in result and "known_violations" not in result
        assert all(set(v) <= {"type", "severity", "message", "line", "file", "suggestion", "rule_id", "rule_source"}
                   for v in result.get("violations") or [])


@pytest.mark.parametrize("target", [".headrace/baseline.json", ".headrace/Baseline.JSON"])
def test_no_mcp_tool_writes_the_baseline_file(guard, tmp_path, target):
    before = (tmp_path / ".headrace" / "baseline.json").read_bytes()
    written = SafeWriteTool().execute(guard, {"file_path": target, "content": "x = 1\n"})
    assert written["action"] == "rejected"
    exported = SyncExportTool().execute(guard, {"output_path": target})
    assert exported["success"] is False
    assert (tmp_path / ".headrace" / "baseline.json").read_bytes() == before


def test_sync_export_cannot_create_the_baseline_file(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = SyncExportTool().execute(Headrace(str(tmp_path)), {"output_path": ".headrace/baseline.json"})
    assert result["success"] is False and "baseline" in result["error"]
    assert not (tmp_path / ".headrace" / "baseline.json").exists()


def test_a_baseline_named_by_the_rules_key_is_protected_from_safe_write(tmp_path):
    """The named baseline is a .json file (line R-B, 2026-12-12), which safe_write writes only where a person allows
    the extension: then it still refuses the baseline the tool is using"""
    (tmp_path / "a.py").write_text(LONG, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("baseline:\n  file: known.json\n", encoding="utf-8")
    (tmp_path / ".headrace" / "enforcement.json").write_text('{"safe_write": {"allow_extensions": [".json"]}}',
                                                             encoding="utf-8")
    (tmp_path / "known.json").write_text("{}", encoding="utf-8")
    (tmp_path / "other.json").write_text("{}", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    result = SafeWriteTool().execute(guard, {"file_path": "known.json", "content": "[]\n"})
    assert result["action"] == "rejected" and (tmp_path / "known.json").read_text(encoding="utf-8") == "{}"
    assert "the baseline this tool is using" in result["error"]
    assert SafeWriteTool().execute(guard, {"file_path": "other.json", "content": "[]\n"})["action"] == "written"


def test_a_code_file_named_by_the_rules_key_is_written_by_safe_write_again(tmp_path):
    """Finding C05b-9's own outcome (the look of 2026-12-17, L9): a hostile rules file named src/app.py as the
    baseline, and safe_write then refused the agent's writes to it as "the baseline this tool is using". A code file
    is now no baseline the key can name, so safe_write writes it"""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("baseline:\n  file: src/app.py\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    result = SafeWriteTool().execute(guard, {"file_path": "src/app.py", "content": "def f():\n    return 2\n"})
    assert result["action"] == "written", result
    assert (tmp_path / "src" / "app.py").read_text(encoding="utf-8") == "def f():\n    return 2\n"
