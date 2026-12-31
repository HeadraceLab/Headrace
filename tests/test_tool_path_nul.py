"""No MCP tool lets an exception out for a path the file system cannot use (queue row AZL-15, rework RU3).

The sweep goes over every path argument of every tool: since stage S3 the rows of the program's table of tool
arguments whose kind is a project path, a project file or a name or path (headrace.tools.argument_rows; before, a
heuristic over the input schemas, whose own test, test_the_sweep_covers_the_path_parameters_of_today, is retired: each
of its seventeen parameters is a path row, and tests/test_conformance_tool_arguments.py generates the NUL case of each,
test_an_unusable_value_is_refused_in_the_tool_s_own_form[<row>-NUL]). Each is called with a path that holds a NUL
character, the required other arguments valid, in a trial project; the answer must come back as a result, not as an
exception, and no file with a NUL character in its name is made. The interpreter's words of the reason are not pinned
(they differ between Python versions); the tools that answered with an exception before answer `invalid path:
<reason>` in their own error form, and write nothing."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools import get_all_tools
from headrace.tools.argument_kinds import PATH_KINDS
from headrace.tools.argument_rows import ROWS

NUL_PATH = "pkg/a\x00b.py"
# Valid values for the required arguments that are not the path under test
VALID = {"code": "x = 1\n", "content": "x = 1\n", "file_path": "pkg/ok.py", "source": "pkg/ok.py",
         "target": "pkg/ok.py", "violation_type": "naming", "message": "m", "action": "get"}
_TOOLS = {tool.get_tool_name(): tool for tool in get_all_tools()}
PARAMETERS = [(_TOOLS[row.tool], row.name, [r.name for r in ROWS if r.tool == row.tool and r.required])
              for row in ROWS if row.kind in PATH_KINDS]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "ok.py").write_text("x = 2\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("tool, name, required", PARAMETERS,
                         ids=[f"{tool.get_tool_name()}.{name}" for tool, name, _ in PARAMETERS])
def test_a_nul_path_gets_an_answer(project, tool, name, required):
    args = {key: VALID[key] for key in required if key != name}
    args[name] = NUL_PATH
    answer = tool.execute(Headrace(str(project)), args)
    assert isinstance(answer, (dict, str)), answer
    assert not any("\x00" in str(path) for path in Path(project).rglob("*"))


RAISED = [("sync_export", "output_path"), ("sync_import", "graph_json_path"),
          ("graph_json_visualize", "graph_json_path"), ("graph_json_cycles", "graph_json_path"),
          ("graph_json_edge_types", "graph_json_path")]


@pytest.mark.parametrize("name, key", RAISED)
def test_the_tools_that_raised_name_the_invalid_path(project, name, key):
    tool = next(t for t in get_all_tools() if t.get_tool_name() == name)
    answer = tool.execute(Headrace(str(project)), {key: NUL_PATH})
    assert answer["error"].startswith("invalid path: "), answer
    assert str(project) not in answer["error"]
    assert not (project / ".headrace").exists() or not any((project / ".headrace").rglob("*.json"))


# Retired in stage S3: test_a_path_outside_the_project_reads_as_before, each of its five cases replaced by the generated
# case test_every_path_argument_is_confined_in_the_same_way[<tool>.<argument>-outside, relative] of
# tests/test_conformance_tool_arguments.py, which demands the same exact sentence for the same argument
