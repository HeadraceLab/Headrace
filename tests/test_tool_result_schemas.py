"""The tools that check, by the property (step 4 of the design of the tools' result schemas, R7's first half): a tool
checks when the result table holds a structured entry point mcp.<tool> or mcp.<tool>.<form>; the MCP layer reads that
property and types no list of names. Two tests tie the tables, and the lists of the tools that check typed by hand
before (mcp_sections.NOTED_TOOLS, CHECKING_TOOLS of tests/test_conformance_results_presence.py) are derived."""
import ast
from pathlib import Path

from headrace.core_result_fields import ENTRY_POINTS
from headrace.core_result_schema import result_schema
from headrace.tools.argument_kinds import VERDICT
from headrace.mcp_answer import output_schema
from headrace.tools.argument_resolver import checking_tools
from headrace.tools.argument_rows import TOOL_BY_NAME, TOOLS

SECTIONS = Path(__file__).resolve().parent.parent / "src" / "headrace" / "mcp_sections.py"


def _tools_of_rows():
    return {entry.name[len("mcp."):].split(".")[0] for entry in ENTRY_POINTS if entry.name.startswith("mcp.")}


def test_every_mcp_row_of_the_result_table_names_a_tool_of_the_tool_table():
    """Mutant: a row mcp.<name> of a tool that does not exist"""
    assert sorted(_tools_of_rows() - set(TOOL_BY_NAME)) == []


def test_every_verdict_tool_has_a_row_of_the_result_table():
    """A new verdict tool without a result row fails here"""
    assert sorted(tool.name for tool in TOOLS if tool.kind == VERDICT and tool.name not in _tools_of_rows()) == []


def test_the_tools_that_check_are_those_with_a_result_row_in_the_tools_order():
    """Mutant: a tool left out (R7)"""
    assert checking_tools() == tuple(tool.name for tool in TOOLS if tool.name in _tools_of_rows())
    assert len(checking_tools()) == 8


def test_the_output_schema_of_a_tool_is_the_generator_s_and_none_for_a_tool_that_does_not_check():
    """(with the keys the session adds, optional, since step 6: tests/test_mcp_session_keys.py)"""
    from headrace.mcp_answer import SESSION_KEYS
    keys = {row.key for row in SESSION_KEYS}
    for name in checking_tools():
        schema = output_schema(name)
        schema["properties"] = {key: value for key, value in schema["properties"].items() if key not in keys}
        assert schema == result_schema(name)
    assert all(output_schema(tool.name) is None for tool in TOOLS if tool.name not in checking_tools())


def test_noted_tools_are_derived_and_mcp_sections_names_no_tool_that_checks():
    """The tools whose answers carry rules_file_note: the tools that check and the two that show the enforcement
    layer's settings; no name of a tool that checks is typed in mcp_sections. Mutant: the list typed again"""
    from headrace.mcp_answer import NOTED_TOOLS
    assert set(checking_tools()) <= NOTED_TOOLS
    assert NOTED_TOOLS - set(checking_tools()) == {"enforcement_status", "enforcement_config"}
    constants = {node.value for node in ast.walk(ast.parse(SECTIONS.read_text(encoding="utf-8")))
                 if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert sorted(constants & set(checking_tools())) == []


def test_the_conformance_suite_s_checking_tools_are_the_property_s():
    """CHECKING_TOOLS read the file-scope rows only, so it lacked check_project"""
    from test_conformance_results_presence import CHECKING_TOOLS
    assert tuple(CHECKING_TOOLS) == checking_tools()
