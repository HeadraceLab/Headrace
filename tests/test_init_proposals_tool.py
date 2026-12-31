"""init's path proposals, test 13 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; the wiring list, section 3, "Tool arguments"): the argument row generate_rules.proposals (a flag, default
true), the tool's schema in the committed list of tools, the answers of the committed list to its wrong type and to an
unknown argument, GUIDE's tool row and docs/API.md, and the tool's answer with proposals false. Each test names the
mutant it kills."""
import json
from pathlib import Path

from headrace.tools.argument_kinds import FLAG
from headrace.tools.argument_rows import ROWS
from test_init_proposals_trial import make_t_go

ROOT = Path(__file__).resolve().parents[1]
CONFORMANCE = Path(__file__).parent / "conformance"


def _row():
    return next(row for row in ROWS if row.tool == "generate_rules" and row.name == "proposals")


def test_the_table_has_the_argument_proposals_as_a_flag_true_by_default():
    """Mutant: no row, or a row of another kind or default"""
    row = _row()
    assert row.kind == FLAG and row.default is True and not row.required


def test_the_committed_tools_list_holds_the_argument():
    tools = json.loads((CONFORMANCE / "tools_list.json").read_text(encoding="utf-8"))["result"]["tools"]
    schema = next(tool for tool in tools if tool["name"] == "generate_rules")["inputSchema"]["properties"]
    assert schema["proposals"]["type"] == "boolean" and schema["proposals"]["default"] is True


def test_the_committed_answers_name_the_argument():
    answers = json.loads((CONFORMANCE / "tool_answers.json").read_text(encoding="utf-8"))
    assert "(generate_rules takes: template, layers_from, proposals)" in answers["generate_rules | unknown argument"]
    assert "argument proposals should be" in answers["generate_rules.proposals | wrong type"]


def test_the_tool_without_proposals_answers_without_them(tmp_path):
    """Mutant: the tool does not pass the argument on"""
    from headrace import Headrace
    from headrace.tools.refactor_tools import GenerateRulesTool
    guard = Headrace(str(make_t_go(tmp_path / "t_go")))
    tool = GenerateRulesTool()
    without = tool.execute_tool(guard, {"proposals": False})
    assert "proposals" not in without and "exemptions" not in without
    with_them = tool.execute_tool(guard, {})
    assert [item["proposal"] for item in with_them["proposals"]] == ["test_files_size", "vendored_code"]


def test_readme_and_api_name_the_argument():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    row = next(line for line in readme.splitlines() if line.startswith("| `generate_rules` |"))
    assert "`proposals`" in row
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    line = next(line for line in api.splitlines() if line.startswith("- `generate_rules` takes an optional"))
    assert "`proposals`" in line
