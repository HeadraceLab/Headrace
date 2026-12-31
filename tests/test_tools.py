"""
Tools Tests - MCP tool tests (comprehensive)
"""

import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from headrace.tools import (
    ScanProjectTool,
    CheckNewCodeTool,
    CheckFileTool,
    PreFlightCheckTool,
    CheckNamingTool,
    CheckDependencyTool,
    SuggestRefactoringTool,
    GenerateRulesTool,
    ExplainViolationTool,
    AnalyzeArchitectureTool,
    DependencyVisualizationTool,
    CycleVisualizationTool,
    DependencyReportTool,
    BenchmarkTool,
    SyncExportTool,
    SyncStatusTool,
    SyncAutoTool,
    EnforcementCheckTool,
    EnforcementStatusTool,
    EnforcementConfigTool,
)
from headrace.tools.argument_rows import TOOL_BY_NAME
from headrace.tools.base import MCPTool
from headrace import Headrace
from unittest.mock import MagicMock


def test_scan_project_tool(sample_project):
    """Tests the scan_project tool"""
    tool = ScanProjectTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "scan_project"
    result = tool.execute_tool(guard, {"detail": "full"})
    assert "files" in result
    assert "functions" in result
    print("ScanProjectTool: OK")


def test_check_new_code_tool(sample_project):
    """Tests the check_new_code tool (it used to lack the test_ prefix and was never collected)"""
    tool = CheckNewCodeTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "check_new_code"
    code = "def getUserData(userId): return userId"
    result = tool.execute_tool(guard, {"file_path": "test.py", "code": code})
    expected = guard.check_new_code("test.py", code)
    assert result["risk_score"] == expected.risk_score > 0
    assert result["go_ahead"] is True and result["risk_level"] == "low"
    assert result["summary"] == expected.summary and result["summary"].startswith("✅")
    naming = [v for v in result["violations"] if v["type"] == "naming"]
    assert [(v["severity"], v["line"], v["file"]) for v in naming] == [("warning", 1, "test.py")]
    assert "getUserData" in naming[0]["message"]
    print("CheckNewCodeTool: OK")


def test_pre_flight_check_tool(sample_project):
    """Tests the pre_flight_check tool"""
    tool = PreFlightCheckTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "pre_flight_check"
    code = "def getUserData(userId): return userId"
    result = tool.execute_tool(guard, {"file_path": "test.py", "code": code})
    expected = guard.check_new_code("test.py", code)
    assert result["go_ahead"] is True and result["risk_level"] == "low"
    assert result["risk_score"] == expected.risk_score > 0
    assert result["violations_count"] == len(result["violations"]) == len(expected.violations)
    assert "naming" in {v["type"] for v in result["violations"]}
    assert result["recommendations"] == []
    blocked = tool.execute_tool(guard, {"file_path": "test.py", "code": "def broken(:"})
    assert blocked["go_ahead"] is False and blocked["risk_level"] == "high"
    assert blocked["recommendations"][0] == "the code cannot be parsed; fix the syntax errors first"
    print("PreFlightCheckTool: OK")


def test_check_naming_tool(sample_project):
    """Tests the check_naming tool"""
    tool = CheckNamingTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "check_naming"
    result = tool.execute_tool(guard, {
        "code": "def getUserData(userId): return userId"
    })
    assert "violations_count" in result
    assert "violations" in result
    print("CheckNamingTool: OK")


def test_explain_violation_tool(sample_project):
    """Tests the explain_violation tool"""
    tool = ExplainViolationTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "explain_violation"
    result = tool.execute_tool(guard, {
        "violation_type": "naming",
        "message": "function name does not follow the convention"
    })
    assert "type" in result
    assert "explanation" in result
    assert "fixes" in result
    print("ExplainViolationTool: OK")


def test_analyze_architecture_tool(sample_project):
    """Tests the analyze_architecture tool"""
    tool = AnalyzeArchitectureTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "analyze_architecture"
    result = tool.execute_tool(guard, {})
    assert "file_count" in result
    assert "quality" in result
    print("AnalyzeArchitectureTool: OK")


def test_suggest_refactoring_tool(sample_project):
    """Tests the suggest_refactoring tool"""
    tool = SuggestRefactoringTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "suggest_refactoring"
    result = tool.execute_tool(guard, {})
    assert isinstance(result["suggestions"], list)
    print("SuggestRefactoringTool: OK")


def test_generate_rules_tool(sample_project):
    """Tests the generate_rules tool"""
    tool = GenerateRulesTool()
    guard = Headrace(str(sample_project))
    
    assert tool.get_tool_name() == "generate_rules"
    result = tool.execute_tool(guard, {})
    assert "naming" in result
    print("GenerateRulesTool: OK")


class TestMCPToolBase:
    def test_base_raises_not_implemented(self):
        tool = MCPTool()
        with pytest.raises(NotImplementedError):
            tool.get_tool_name()
        with pytest.raises(NotImplementedError):
            tool.get_tool_schema()
        with pytest.raises(NotImplementedError):
            tool.execute_tool(MagicMock(), {})

    def test_compat_methods(self):
        tool = ScanProjectTool()
        assert tool.get_name() == tool.get_tool_name()
        assert tool.get_schema() == {**tool.get_tool_schema(), "annotations": TOOL_BY_NAME["scan_project"].annotations()}


class TestCheckFileTool:
    def test_execute(self, sample_project):
        tool = CheckFileTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "check_file"
        result = tool.execute_tool(guard, {"file_path": "src/headrace/__init__.py"})
        assert "risk_score" in result
        assert "violations" in result
        assert "go_ahead" in result


class TestCheckDependencyTool:
    def test_execute(self, sample_project):
        tool = CheckDependencyTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "check_dependency"
        result = tool.execute_tool(guard, {
            "source": "src/views/user.py",
            "target": "src/services/user.py",
        })
        assert "source_layer" in result
        assert "target_layer" in result
        assert "is_forbidden" in result
        assert "recommendation" in result


class TestDependencyVisualizationTool:
    def test_execute(self, sample_project):
        tool = DependencyVisualizationTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "visualize_dependencies"
        result = tool.execute_tool(guard, {"title": "Test"})
        assert "mermaid" in result
        assert "total_files" in result
        assert "graph TD" in result["mermaid"]


class TestCycleVisualizationTool:
    def test_execute(self, sample_project):
        tool = CycleVisualizationTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "visualize_cycles"
        result = tool.execute_tool(guard, {})
        assert "mermaid" in result


class TestDependencyReportTool:
    def test_execute(self, sample_project):
        tool = DependencyReportTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "dependency_report"
        result = tool.execute_tool(guard, {})
        assert "summary" in result
        assert "total_files" in result["summary"]
        assert "total_cycles" in result["summary"]


class TestBenchmarkTool:
    def test_execute(self, sample_project):
        tool = BenchmarkTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "benchmark"
        result = tool.execute_tool(guard, {"iterations": 2})
        assert "suite_name" in result
        assert "results" in result
        assert len(result["results"]) > 0
        assert "avg_time_ms" in result["results"][0]


class TestSyncTools:
    def test_sync_status(self, tmp_path):
        tool = SyncStatusTool()
        guard = Headrace(str(tmp_path))
        assert tool.get_tool_name() == "sync_status"
        result = tool.execute_tool(guard, {})
        assert "graph_json_exists" in result
        assert "needs_sync" in result

    def test_sync_auto(self, tmp_path):
        tool = SyncAutoTool()
        guard = Headrace(str(tmp_path))
        assert tool.get_tool_name() == "sync_auto"
        result = tool.execute_tool(guard, {"force": True})
        assert "success" in result
        assert "nodes_synced" in result

    def test_sync_export(self, tmp_path):
        tool = SyncExportTool()
        guard = Headrace(str(tmp_path))
        assert tool.get_tool_name() == "sync_export"
        result = tool.execute_tool(guard, {})
        assert "success" in result


class TestEnforcementTools:
    def test_enforcement_status(self, sample_project):
        tool = EnforcementStatusTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "enforcement_status"
        result = tool.execute_tool(guard, {})
        assert "enabled" in result

    def test_enforcement_config_get(self, sample_project):
        tool = EnforcementConfigTool()
        guard = Headrace(str(sample_project))
        assert tool.get_tool_name() == "enforcement_config"
        result = tool.execute_tool(guard, {"action": "get"})
        assert "enabled" in result

    def test_enforcement_check(self, tmp_path):
        tool = EnforcementCheckTool()
        guard = Headrace(str(tmp_path))
        assert tool.get_tool_name() == "enforcement_check"
        result = tool.execute_tool(guard, {
            "file_path": "test.py",
            "content": "def my_func(): pass",
        })
        assert "passed" in result
        assert "risk_score" in result


if __name__ == "__main__":
    test_scan_project_tool()
    test_check_new_code_tool()
    test_pre_flight_check_tool()
    test_check_naming_tool()
    test_explain_violation_tool()
    test_analyze_architecture_tool()
    test_suggest_refactoring_tool()
    test_generate_rules_tool()
    print("\nAll tools tests passed!")
