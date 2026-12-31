"""GUIDE's tool table, held to the table of tool arguments (stage S3, review finding 7): a row per tool, and each
argument of a tool named in its row, unless GUIDE leaves it out today (NOT_IN_README, each one held as left out, so
that a new argument fails here until GUIDE or this list says where it stands)."""
import re
from pathlib import Path

from headrace.tools.argument_rows import ROWS, TOOLS

README = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
_ROW = re.compile(r"\| `([a-z_]+)` \| (.*) \|\s*$")

# The arguments GUIDE's tool table does not name today (for the designer: GUIDE describes these tools by what they
# answer, not by their arguments)
NOT_IN_README = {
    "check_file.file_path", "pre_flight_check.file_path", "pre_flight_check.code", "check_naming.code",
    "graph_json_visualize.title", "graph_json_visualize.show_edge_types", "graph_json_cycles.graph_json_path",
    "graph_json_edge_types.graph_json_path", "sync_import.graph_json_path", "enforcement_check.file_path",
    "enforcement_check.content", "safe_write.file_path", "safe_write.content"}


def _cells():
    section = README.split("### Tool list (", 1)[1].split("\n\n", 2)[1]
    return {match[1]: match[2] for match in map(_ROW.match, section.splitlines()) if match}


def _named(cell: str, name: str) -> bool:
    return re.search(rf"`{re.escape(name)}[`:= ]", cell) is not None


def test_the_tool_table_has_a_row_per_tool_and_no_other():
    assert sorted(_cells()) == sorted(tool.name for tool in TOOLS) and len(_cells()) == len(TOOLS)


def test_each_argument_is_named_in_its_tool_s_row_or_stated_as_left_out():
    cells = _cells()
    assert sorted(row.key for row in ROWS if not _named(cells[row.tool], row.name)) == sorted(NOT_IN_README)
