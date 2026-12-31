"""A path argument that names nothing in the project is an argument error in the four MCP tools that take one
(the designer's round, rework RS3, review finding L3-3): scan_project, suggest_refactoring, visualize_dependencies and
dependency_report answer "path does not exist in the project: <path>" with isError, as they answer a path outside the
project, instead of an empty part an agent would read as a fact.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import io
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

TOOLS = [ScanProjectTool, SuggestRefactoringTool, DependencyVisualizationTool, DependencyReportTool]
FILES = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "src/app/a.py": "from app import b\n\n\ndef run():\n    return b.value()\n",
    "src/app/b.py": "def value():\n    return 1\n",
    "docs/guide.md": "# Guide\n",
}


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _server_call(guard, tool, args):
    name = tool.get_tool_name()
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": name, "arguments": args}, guard, {name: tool})
    finally:
        sys.stdout = saved
    result = json.loads(buffer.getvalue())["result"]
    return result["content"][0]["text"], result["isError"]


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool().get_tool_name())
@pytest.mark.parametrize("path, shown", [("nope", "nope"), ("src/app/c.py", "src/app/c.py"),
                                         ("./src/ap/", "src/ap")])
def test_a_path_that_names_nothing_is_an_argument_error(guard, tool, path, shown):
    """Mutant: the existence check left out (an empty part comes back)"""
    text, is_error = _server_call(guard, tool(), {"path": path})
    assert is_error is True
    assert f"path does not exist in the project: {shown}" in text


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool().get_tool_name())
@pytest.mark.parametrize("path", ["src", "src/app/a.py", "."])
def test_a_path_that_exists_is_answered(guard, tool, path):
    """A directory without scanned files (docs) has the text of follow-up ruling S4 (tests/test_path_not_covered.py).
    Mutant: the check made on the scanned files instead of the project tree (src/app/c.py is no longer missing)"""
    text, is_error = _server_call(guard, tool(), {"path": path})
    assert is_error is False, text


def test_the_tools_called_directly_give_the_same_error(guard):
    """Mutant: the error raised as an "invalid path" OSError (the message changes)"""
    for tool in TOOLS:
        assert tool().execute_tool(guard, {"path": "nope"}) == {"error": "path does not exist in the project: nope"}


def test_the_api_document_says_so():
    """Mutant: the sentence left out of docs/API.md"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("A `path` that does not exist in the project is an argument error in `scan_project`, "
            "`suggest_refactoring`, `visualize_dependencies`, and `dependency_report` "
            "(`path does not exist in the project: <path>`)") in api
