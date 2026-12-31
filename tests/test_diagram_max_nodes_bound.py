"""The three diagram tools share one bound for max_nodes, 1 to 1,000, refused when exceeded (question 13 of
2026-11-27, the lead's ruling with the designer's Q6 (e) of 2026-11-24): visualize_dependencies and dependency_report
answer 1,001 and 5,000 as graph_json_visualize does, through the same path (the table of tool arguments, the derived
schema, the resolver), never by bringing the number within the bound.

Mutants (each killed, then restored byte for byte): the maximum removed from the diagram rows of
visualize_dependencies (in _diagram_rows, for that tool only); the same for dependency_report. The documents'
statements of the bound (finding L1 of the review): GUIDE's "ranges from 1 to 2000" and its sentence removed,
API.md's "from 1 to 2000", and the refusal sentence changed in API.md and in the CHANGELOG line."""
import json
from pathlib import Path

import pytest

from conformance.tool_calls import TOOLS, call
from headrace import Headrace
from headrace.tools.argument_kinds import ABOVE, ARGUMENT_SENTENCES, INVALID_ARGUMENTS
from headrace.tools.argument_rows import BY_TOOL, MAX_NODES_BOUND

DIAGRAM_TOOLS = ("graph_json_visualize", "visualize_dependencies", "dependency_report")
REFUSED = {"error": f"invalid arguments: argument max_nodes must not be greater than {MAX_NODES_BOUND}"}
ROOT = Path(__file__).resolve().parents[1]
# The refusal sentence as the table builds it (argument_kinds.server_answers)
REFUSAL = INVALID_ARGUMENTS.format(problems=ARGUMENT_SENTENCES[ABOVE].format(name="max_nodes", maximum=MAX_NODES_BOUND))


@pytest.fixture(scope="module")
def guard(tmp_path_factory):
    root = tmp_path_factory.mktemp("bound")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text("import b\n", encoding="utf-8")
    (root / "b.py").write_text("x = 1\n", encoding="utf-8")
    return Headrace(str(root))


def test_the_bound_is_one_thousand():
    assert MAX_NODES_BOUND == 1000


@pytest.mark.parametrize("tool", DIAGRAM_TOOLS)
def test_the_row_and_the_schema_carry_the_bound(tool):
    row = next(row for row in BY_TOOL[tool] if row.name == "max_nodes")
    assert (row.minimum, row.maximum) == (1, MAX_NODES_BOUND)
    schema = TOOLS[tool].get_schema()["inputSchema"]["properties"]["max_nodes"]
    assert (schema["minimum"], schema["maximum"]) == (1, MAX_NODES_BOUND)
    assert f"(1 to {MAX_NODES_BOUND})" in schema["description"]


@pytest.mark.parametrize("tool", DIAGRAM_TOOLS)
def test_tools_list_carries_the_bound(tool):
    from conformance.tools_list import answer
    listed = {entry["name"]: entry for entry in json.loads(answer())["result"]["tools"]}
    assert listed[tool]["inputSchema"]["properties"]["max_nodes"]["maximum"] == MAX_NODES_BOUND


@pytest.mark.parametrize("tool", DIAGRAM_TOOLS)
@pytest.mark.parametrize("value", (MAX_NODES_BOUND + 1, 5000))
def test_a_number_above_the_bound_is_refused_as_graph_json_visualize_refuses_it(guard, tool, value):
    assert TOOLS[tool].execute(guard, {"max_nodes": value}) == REFUSED
    served, _ = call(guard, tool, {"max_nodes": value})
    assert served["result"]["isError"] is True
    assert json.loads(served["result"]["content"][0]["text"]) == REFUSED


@pytest.mark.parametrize("tool", ("visualize_dependencies", "dependency_report"))
def test_the_bound_itself_is_accepted(guard, tool):
    answer = TOOLS[tool].execute(guard, {"max_nodes": MAX_NODES_BOUND})
    assert "error" not in answer and "mermaid" in json.dumps(answer)
    served, escaped = call(guard, tool, {"max_nodes": MAX_NODES_BOUND})
    assert served["result"]["isError"] is False and escaped is None


def _line(document: str, start: str) -> str:
    """The one line of the document that starts with start"""
    found = [line for line in (ROOT / document).read_text(encoding="utf-8").splitlines() if line.startswith(start)]
    assert len(found) == 1, (document, start, len(found))
    return found[0]


def test_the_refusal_sentence_is_the_one_the_tools_answer():
    assert {"error": REFUSAL} == REFUSED


@pytest.mark.parametrize("tool", ("visualize_dependencies", "graph_json_visualize"))
def test_readme_states_the_bound_in_the_tool_row(tool):
    assert f"`max_nodes` ranges from 1 to {MAX_NODES_BOUND}." in _line("docs/GUIDE.md", f"| `{tool}` |")


def test_api_states_the_bound_and_the_refusal_sentence():
    line = _line("docs/API.md", "- `visualize_dependencies` and `dependency_report` take `path` and `max_nodes`")
    assert f"from 1 to {MAX_NODES_BOUND}," in line and f"`{REFUSAL}`" in line


def test_the_changelog_line_states_the_refusal_sentence():
    line = _line("docs/CHANGELOG.md", "- The `max_nodes` of `visualize_dependencies` and `dependency_report` ranges")
    assert f"ranges from 1 to {MAX_NODES_BOUND}," in line and f"`{REFUSAL}`" in line
