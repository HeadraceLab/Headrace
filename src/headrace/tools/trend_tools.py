"""
Trend Tools - the size trend snapshots that full scans record
"""

from typing import Any, Dict

from .argument_resolver import Arguments, input_schema, takes_arguments
from .base import MCPTool
from ..guard import Headrace
from ..trend import HISTORY_FILE, trend_report


class ScanTrendTool(MCPTool):
    """Shows the size trend of the project."""

    def get_tool_name(self) -> str:
        return "scan_trend"

    def get_tool_schema(self) -> Dict:
        return {
            "description": (f"Returns the size trend snapshots that each full scan records in {HISTORY_FILE}: "
                            "the files (per language), the largest file, the files and functions over the size "
                            "limits, the functions and the circular dependencies, with the change from the first to "
                            "the last snapshot returned and, with two or more, last_change, the change from the "
                            "snapshot before the last to the last; a scan whose snapshot equals the last one in every "
                            "field but the time records none. The over-limit counts leave out the files exempt from "
                            "checks (exemptions, ignore_patterns), as check does; a snapshot's left_out counts them per "
                            "kind"),
            "inputSchema": input_schema(self.get_tool_name()),
        }

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # An int by the row (the schema accepts a whole-number float such as 5.0 as an integer, as JSON Schema does)
        # The whole of a cut of the edges (edges_cut) is for a program, which reads headrace trend --format json or the history
        # file: an agent reads the one note of a snapshot, not_checked, and its context pays for every name
        return trend_report(guard.project_path, limit=arguments["limit"], leave_out=("edges_cut",))
