"""
MCP tools: the set of MCP tools that Headrace exposes
"""

from .base import MCPTool
from .scan_tools import ScanProjectTool, AnalyzeArchitectureTool
from .check_tools import (
    CheckNewCodeTool,
    CheckFileTool,
    PreFlightCheckTool,
    CheckNamingTool,
    CheckDependencyTool,
)
from .project_tools import CheckProjectTool
from .refactor_tools import SuggestRefactoringTool, GenerateRulesTool
from .explain_tools import ExplainViolationTool
from .visualization_tools import (
    DependencyVisualizationTool,
    CycleVisualizationTool,
    DependencyReportTool,
    BenchmarkTool,
    GraphJsonVisualizationTool,
    GraphJsonCycleTool,
    GraphJsonEdgeTypeTool,
)
from .sync_tools import (
    SyncExportTool,
    SyncImportTool,
    SyncStatusTool,
    SyncAutoTool,
)
from .trend_tools import ScanTrendTool
from .enforcement_tools import (
    EnforcementCheckTool,
    SafeWriteTool,
    EnforcementStatusTool,
    EnforcementConfigTool,
)

__all__ = [
    "MCPTool",
    "ScanProjectTool",
    "AnalyzeArchitectureTool",
    "CheckNewCodeTool",
    "CheckFileTool",
    "CheckProjectTool",
    "PreFlightCheckTool",
    "CheckNamingTool",
    "CheckDependencyTool",
    "SuggestRefactoringTool",
    "GenerateRulesTool",
    "ExplainViolationTool",
    "DependencyVisualizationTool",
    "CycleVisualizationTool",
    "DependencyReportTool",
    "BenchmarkTool",
    "GraphJsonVisualizationTool",
    "GraphJsonCycleTool",
    "GraphJsonEdgeTypeTool",
    "SyncExportTool",
    "SyncImportTool",
    "SyncStatusTool",
    "SyncAutoTool",
    "EnforcementCheckTool",
    "SafeWriteTool",
    "EnforcementStatusTool",
    "EnforcementConfigTool",
    "ScanTrendTool",
]


def get_all_tools():
    """Return an instance of every tool."""
    return [
        ScanProjectTool(),
        CheckNewCodeTool(),
        CheckFileTool(),
        CheckProjectTool(),
        PreFlightCheckTool(),
        CheckNamingTool(),
        CheckDependencyTool(),
        SuggestRefactoringTool(),
        GenerateRulesTool(),
        ExplainViolationTool(),
        AnalyzeArchitectureTool(),
        DependencyVisualizationTool(),
        CycleVisualizationTool(),
        DependencyReportTool(),
        BenchmarkTool(),
        GraphJsonVisualizationTool(),
        GraphJsonCycleTool(),
        GraphJsonEdgeTypeTool(),
        SyncExportTool(),
        SyncImportTool(),
        SyncStatusTool(),
        SyncAutoTool(),
        EnforcementCheckTool(),
        SafeWriteTool(),
        EnforcementStatusTool(),
        EnforcementConfigTool(),
        ScanTrendTool(),
    ]
