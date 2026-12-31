"""Round 5, A-2: a symbolic link loop no longer makes path resolution raise an uncaught exception.

When .headrace/external-graph.json (or the .headrace directory) is a symbolic link loop, Path.resolve raises RuntimeError on Python 3.10–3.12.
utils.resolve_in_project turns a RuntimeError / OSError during resolution into PathOutsideProject (the message contains only the path the caller gave);
GraphJsonReader.load, DataSync.import_graph_json, the MCP sync_import and graph_json_* tools, and the CLI's sync import
and visualize --source graph-json all report a read failure, with no absolute path outside the project in the output.
From Python 3.13, a non-strict resolve no longer raises on a loop, so resolve_in_project checks separately, and all versions behave the same.
"""
import errno
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import cli, mcp_server
from headrace.graph_json import GraphJsonReader, create_visualization_from_graph_json
from headrace.guard import Headrace
from headrace.sync import DataSync, SyncManager
from headrace.tools import get_all_tools
from headrace.utils import PathOutsideProject, resolve_in_project, to_project_relpath


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture(params=["file", "directory"])
def looped(project, request):
    """external-graph.json points to itself (a file loop), or the .headrace directory points to itself (a directory loop)"""
    if request.param == "file":
        (project / ".headrace").mkdir(exist_ok=True)
        _symlink(project / ".headrace" / "external-graph.json", "external-graph.json")
    else:
        _symlink(project / ".headrace", ".headrace", is_dir=True)
    return project


def _no_absolute_path(text, project):
    """The output contains no absolute path of the temporary directory (including the resolved real path)"""
    for base in {str(project.parent), str(project.parent.resolve())}:
        assert base not in text, text


# ---------- utils.resolve_in_project ----------

@pytest.mark.parametrize("error", [
    RuntimeError("Symlink loop from '/somewhere/outside/graph.json'"),
    OSError(errno.ELOOP, "Too many levels of symbolic links", "/somewhere/outside/graph.json"),
    PermissionError(errno.EACCES, "Permission denied", "/somewhere/outside/graph.json"),
])
def test_resolve_errors_become_path_outside_project(project, monkeypatch, error):
    original = Path.resolve

    def failing(self, *args, **kwargs):
        if self.name == "external-graph.json":
            raise error
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", failing)
    for function in (resolve_in_project, to_project_relpath):
        with pytest.raises(PathOutsideProject) as caught:
            function(project, ".headrace/external-graph.json")
        message = str(caught.value)
        assert ".headrace/external-graph.json" in message
        assert "/somewhere" not in message, message
        _no_absolute_path(message, project)


def test_real_symlink_loop_is_path_outside_project_on_every_python(looped):
    for function in (resolve_in_project, to_project_relpath):
        with pytest.raises(PathOutsideProject) as caught:
            function(looped, ".headrace/external-graph.json")
        assert str(caught.value) == "path cannot be resolved: .headrace/external-graph.json (symlink loop)"


def test_loop_is_detected_even_when_resolve_does_not_raise(looped, monkeypatch):
    """From Python 3.13, a non-strict resolve returns a loop unchanged: simulate that behavior; the result is still PathOutsideProject"""
    original = Path.resolve

    def lenient(self, strict=False):
        try:
            return original(self, strict)
        except RuntimeError:
            return Path(os.path.abspath(self))

    monkeypatch.setattr(Path, "resolve", lenient)
    with pytest.raises(PathOutsideProject) as caught:
        resolve_in_project(looped, ".headrace/external-graph.json")
    assert str(caught.value) == "path cannot be resolved: .headrace/external-graph.json (symlink loop)"


def test_missing_paths_still_resolve(project):
    assert resolve_in_project(project, ".headrace/external-graph.json") == project.resolve() / ".headrace" / "external-graph.json"


# ---------- Every entry point that reads graph.json ----------

def _said(looped):
    """What a reading of the default answers: the file a loop of its own is a path looked for, so nothing is there
    (IT-3 round 2, ruling 5); .headrace itself a loop is Headrace's own directory that cannot be read, named as on main
    (the invariant of 2026-11-30, the lead's correction of round 3)"""
    if (looped / ".headrace").is_symlink():
        return "invalid", ("graph.json cannot be read: .headrace/external-graph.json (the directory .headrace is a symbolic "
                           f"link that leads nowhere ({os.strerror(errno.ELOOP)}))")
    return "not_found", "file does not exist"


def test_graph_json_reader_load_returns_false(looped):
    reader = GraphJsonReader(str(looped))
    assert reader.load() is False
    assert (reader.last_error_kind, reader.last_error) == _said(looped)
    assert create_visualization_from_graph_json(str(looped)) is None


def test_data_sync_import_returns_a_failure(looped):
    scan_result, result = DataSync(str(looped)).import_graph_json()
    kind, said = _said(looped)
    assert scan_result is None and result.success is False
    assert result.message == (said if kind == "invalid" else "file does not exist: .headrace/external-graph.json")


def test_sync_auto_does_not_raise(looped):
    result = SyncManager(str(looped)).auto_sync(Headrace(str(looped)))
    _no_absolute_path(result.message, looped)


def _call_tool(project, name, arguments, capsys):
    registry = {tool.get_tool_name(): tool for tool in get_all_tools()}
    capsys.readouterr()
    mcp_server._handle_tool_call(1, {"name": name, "arguments": arguments}, Headrace(str(project)), registry)
    response = json.loads(capsys.readouterr().out)
    return response["result"]


@pytest.mark.parametrize("name", ["sync_import", "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types"])
def test_mcp_tools_report_a_structured_failure(looped, name, capsys):
    result = _call_tool(looped, name, {}, capsys)
    assert result["isError"] is True
    text = result["content"][0]["text"]
    assert "RuntimeError" not in text and "Symlink loop" not in text, text
    assert ".headrace/external-graph.json" in text, text
    _no_absolute_path(text, looped)


@pytest.mark.parametrize("name", ["sync_import", "graph_json_visualize"])
def test_mcp_tools_with_an_explicit_looping_path(looped, name, capsys):
    result = _call_tool(looped, name, {"graph_json_path": ".headrace/external-graph.json"}, capsys)
    assert result["isError"] is True
    text = result["content"][0]["text"]
    assert "RuntimeError" not in text, text
    _no_absolute_path(text, looped)


@pytest.mark.parametrize("argv", [["sync", "import"], ["visualize", ".", "--source", "graph-json"]])
def test_cli_prints_a_failure_instead_of_a_traceback(looped, argv, monkeypatch, capsys):
    monkeypatch.chdir(looped)
    monkeypatch.setattr(sys, "argv", ["headrace"] + argv)
    code = cli.main()
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert code not in (0, None), output
    assert "❌" in output and "Traceback" not in output, output
    _no_absolute_path(output, looped)


# ---------- Other entry points through resolve_in_project: likewise handled as path errors ----------

def test_check_file_on_a_looping_path_reports_a_path_error(project):
    _symlink(project / "loop.py", "loop.py")
    result = Headrace(str(project)).check_file("loop.py")  # does not raise
    text = " ".join(v.message for v in result.violations)
    _no_absolute_path(text, project)
    # IT-2: the path itself a loop is one of the three ways whose contents cannot be told: the file finding that says
    # so, as for a directory on the way at mode 0 or leading nowhere
    assert any(v.type == "file" and "loop.py is a symbolic link that leads nowhere" in v.message
               for v in result.violations), text


def test_safe_write_to_a_looping_path_is_rejected_not_raised(project, capsys):
    _symlink(project / "loop.py", "loop.py")
    result = _call_tool(project, "safe_write", {"file_path": "loop.py", "content": "x = 1\n"}, capsys)
    text = result["content"][0]["text"]
    assert "RuntimeError" not in text and "Traceback" not in text, text
    _no_absolute_path(text, project)
    assert not (project / "loop.py").is_file()
