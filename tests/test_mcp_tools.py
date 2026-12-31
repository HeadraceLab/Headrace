"""MCP tools: call them with a real Headrace instance and temporary projects, and assert exact values in the results (no more MagicMock standing in for the Headrace instance)."""
import pytest
from headrace import Headrace
from headrace.tools import get_all_tools, MCPTool
from headrace.tools.scan_tools import ScanProjectTool
from headrace.tools.check_tools import (
    CheckNewCodeTool, CheckFileTool, PreFlightCheckTool
)
from headrace.tools.refactor_tools import SuggestRefactoringTool, GenerateRulesTool
from headrace.tools.explain_tools import ExplainViolationTool
from headrace.tools.visualization_tools import (
    DependencyVisualizationTool, CycleVisualizationTool, DependencyReportTool, BenchmarkTool
)
from headrace.tools.enforcement_tools import (
    EnforcementCheckTool, SafeWriteTool, EnforcementStatusTool
)
from headrace.tools.sync_tools import SyncStatusTool

BAD_NAME_CODE = "def getUserData(userId):\n    return userId\n"
LONG_FUNCTION = "def long_one():\n" + "".join(f"    x{i} = {i}\n" for i in range(80)) + "    return 0\n"


@pytest.fixture
def project(tmp_path):
    """Two files that import each other (one file-level circular dependency) and one overly long function"""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text("from b import helper\n\n\ndef run():\n    return helper()\n\n\n"
                               "class Widget:\n    pass\n", encoding="utf-8")
    (root / "b.py").write_text("import a\n\n\ndef helper():\n    return 1\n", encoding="utf-8")
    (root / "long.py").write_text(LONG_FUNCTION, encoding="utf-8")
    return root


@pytest.fixture
def guard(project):
    return Headrace(str(project))


def _same_check_result(tool_result, expected):
    """Tool output matches the Headrace instance's check results field by field"""
    assert tool_result["file"] == expected.file
    assert tool_result["risk_score"] == expected.risk_score
    assert tool_result["go_ahead"] is expected.go_ahead
    assert tool_result["risk_level"] == expected.risk_level
    assert tool_result["summary"] == expected.summary
    assert [(v["type"], v["severity"], v["line"], v["file"], v["message"]) for v in tool_result["violations"]] == \
        [(v.type, v.severity, v.line, v.file, v.message) for v in expected.violations]


class TestGetAllTools:
    def test_get_all_tools(self):
        tools = get_all_tools()
        assert len(tools) > 0
        assert all(isinstance(t, MCPTool) for t in tools)

    def test_tool_names_unique(self):
        tools = get_all_tools()
        names = [t.get_name() for t in tools]
        assert len(names) == len(set(names))


class TestScanProjectTool:
    def test_get_name(self):
        tool = ScanProjectTool()
        assert tool.get_name() == "scan_project"

    def test_get_schema(self):
        tool = ScanProjectTool()
        schema = tool.get_schema()
        assert "description" in schema
        assert "inputSchema" in schema

    def test_execute(self, guard):
        result = ScanProjectTool().execute(guard, {"detail": "full"})
        assert [f["path"] for f in result["files"]] == ["a.py", "b.py", "long.py"]
        assert result["functions"]["run"] == {"file": "a.py", "lines": 2, "function_kind": "leaf"}
        assert result["functions"]["helper"]["file"] == "b.py"
        assert result["classes"] == {"Widget": {"file": "a.py"}}
        assert result["imports"]["a.py"] == ["b"] and result["imports"]["b.py"] == ["a"]


class TestCheckNewCodeTool:
    def test_get_name(self):
        tool = CheckNewCodeTool()
        assert tool.get_name() == "check_new_code"

    def test_execute(self, guard):
        result = CheckNewCodeTool().execute(guard, {"file_path": "c.py", "code": BAD_NAME_CODE})
        _same_check_result(result, guard.check_new_code("c.py", BAD_NAME_CODE))
        naming = [v for v in result["violations"] if v["type"] == "naming"]
        assert len(naming) == 1 and naming[0]["severity"] == "warning"
        assert naming[0]["line"] == 1 and naming[0]["file"] == "c.py" and "getUserData" in naming[0]["message"]
        assert result["go_ahead"] is True and result["risk_level"] == "low"
        assert 0 < result["risk_score"] < 30
        assert result["summary"].startswith("✅")

    def test_execute_blocks_syntax_error(self, guard):
        result = CheckNewCodeTool().execute(guard, {"file_path": "c.py", "code": "def broken(:\n"})
        assert result["go_ahead"] is False and result["risk_level"] == "high"
        assert result["violations"][0]["type"] == "parse_error"
        assert result["violations"][0]["severity"] == "error"
        assert result["summary"].startswith("❌")


class TestCheckFileTool:
    def test_get_name(self):
        tool = CheckFileTool()
        assert tool.get_name() == "check_file"

    def test_execute(self, guard, project):
        (project / "bad.py").write_text(BAD_NAME_CODE, encoding="utf-8")
        result = CheckFileTool().execute(guard, {"file_path": "bad.py"})
        _same_check_result(result, guard.check_file("bad.py"))
        assert result["file"] == "bad.py"
        assert [v["type"] for v in result["violations"] if v["severity"] == "warning"] == ["naming"]
        assert result["go_ahead"] is True and result["summary"].startswith("✅")

    def test_execute_missing_file_is_blocked(self, guard):
        result = CheckFileTool().execute(guard, {"file_path": "missing.py"})
        assert result["go_ahead"] is False and result["risk_score"] == 100
        assert result["violations"][0]["type"] == "file" and result["summary"].startswith("❌")


class TestPreFlightCheckTool:
    def test_get_name(self):
        tool = PreFlightCheckTool()
        assert tool.get_name() == "pre_flight_check"


class TestSuggestRefactoringTool:
    def test_get_name(self):
        tool = SuggestRefactoringTool()
        assert tool.get_name() == "suggest_refactoring"

    def test_execute(self, guard):
        suggestions = SuggestRefactoringTool().execute(guard, {})["suggestions"]
        by_type = {}
        for item in suggestions:
            by_type.setdefault(item["type"], []).append(item)
        assert [s["cycle"] for s in by_type["circular_dependency"]] == [["a.py", "b.py"]]
        assert by_type["circular_dependency"][0]["kind"] == "file"
        large = by_type["large_function"]
        assert [(s["function"], s["file"]) for s in large] == [("long_one", "long.py")]
        assert large[0]["lines"] > 50
        assert "large_file" not in by_type


class TestGenerateRulesTool:
    def test_get_name(self):
        tool = GenerateRulesTool()
        assert tool.get_name() == "generate_rules"

    def test_execute(self, guard):
        result = GenerateRulesTool().execute(guard, {})
        assert result["naming"]["functions"] == "snake_case"
        assert result["naming"]["classes"] == "PascalCase"
        # the shared size holds the range alone; each family's limits are under languages (design D)
        assert result["size"] == {"range_percent": 10} and "max_file_lines" in result["languages"]["python"]["size"]
        assert result["layers"] == []


class TestExplainViolationTool:
    def test_get_name(self):
        tool = ExplainViolationTool()
        assert tool.get_name() == "explain_violation"


class TestDependencyVisualizationTool:
    def test_get_name(self):
        tool = DependencyVisualizationTool()
        assert tool.get_name() == "visualize_dependencies"

    def test_execute(self, guard):
        result = DependencyVisualizationTool().execute_tool(guard, {"title": "My graph\nsecond line"})
        assert result["title"] == "My graph second line", "the title takes a single line"
        assert result["total_files"] == 3 and result["total_imports"] == 2
        mermaid = result["mermaid"]
        assert mermaid.startswith("```mermaid\ngraph TD") and "%% My graph second line" in mermaid
        assert '"a.py"' in mermaid and '"b.py"' in mermaid
        assert sum(1 for line in mermaid.splitlines() if "-->" in line) == 2


class TestCycleVisualizationTool:
    def test_get_name(self):
        tool = CycleVisualizationTool()
        assert tool.get_name() == "visualize_cycles"

    def test_execute(self, guard):
        mermaid = CycleVisualizationTool().execute_tool(guard, {})["mermaid"]
        assert mermaid.count("subgraph cycle_") == 1
        arrows = [line.strip() for line in mermaid.splitlines() if "==>" in line]
        assert len(arrows) == 2
        assert '"a.py"]:::cyclic' in mermaid and '"b.py"]:::cyclic' in mermaid
        assert "long.py" not in mermaid

    def test_execute_without_cycles(self, tmp_path):
        (tmp_path / "solo.py").write_text("def solo():\n    return 1\n", encoding="utf-8")
        mermaid = CycleVisualizationTool().execute_tool(Headrace(str(tmp_path)), {})["mermaid"]
        assert "subgraph cycle_" not in mermaid and "==>" not in mermaid


class TestDependencyReportTool:
    def test_get_name(self):
        tool = DependencyReportTool()
        assert tool.get_name() == "dependency_report"

    def test_execute(self, guard):
        result = DependencyReportTool().execute_tool(guard, {})
        assert result["summary"] == {"total_files": 3, "total_imports": 2, "total_cycles": 1}
        assert result["cycles"] == [["a.py", "b.py"]]
        assert result["visualization"].startswith("```mermaid") and '"a.py"' in result["visualization"]
        assert "subgraph cycle_1" in result["cycle_visualization"]


class TestBenchmarkTool:
    def test_get_name(self):
        tool = BenchmarkTool()
        assert tool.get_name() == "benchmark"

    def test_execute(self, guard):
        result = BenchmarkTool().execute_tool(guard, {"iterations": 2})
        assert result["suite_name"] == "Headrace"
        names = [r["name"] for r in result["results"]]
        assert {"scan_project", "check_new_code", "suggest_refactoring"} <= set(names)
        for item in result["results"]:
            assert item["iterations"] == 2
            assert 0 <= item["min_time_ms"] <= item["avg_time_ms"] <= item["max_time_ms"]
            assert item["ops_per_second"] > 0 and item["memory_peak_mb"] >= 0
        assert result["summary"]

    def test_iterations_beyond_the_maximum_are_refused(self, guard):
        # A-6e of 2026-11-24: a number outside its bounds is refused, in a direct call too
        assert BenchmarkTool().execute_tool(guard, {"iterations": 10 ** 6}) == {
            "error": "invalid arguments: argument iterations must not be greater than 100"}


class TestEnforcementCheckTool:
    def test_get_name(self):
        tool = EnforcementCheckTool()
        assert tool.get_name() == "enforcement_check"


class TestSafeWriteTool:
    def test_get_name(self):
        tool = SafeWriteTool()
        assert tool.get_name() == "safe_write"


class TestEnforcementStatusTool:
    def test_get_name(self):
        tool = EnforcementStatusTool()
        assert tool.get_name() == "enforcement_status"


class TestSyncStatusTool:
    def test_get_name(self):
        tool = SyncStatusTool()
        assert tool.get_name() == "sync_status"
