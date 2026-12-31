"""The default place of an external graph file has a neutral name, .headrace/external-graph.json, beside Headrace's own
.headrace/graph.json (the designer's answer 1.2 of 2026-11-29, B; the name ruled by the lead): without a path, every
reader of the external file reads it there, every message about a missing file names it, and no tool description,
hint or help text names the directory of another tool.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import re
import sys
from pathlib import Path

import pytest

from headrace import DataSync, GraphJsonReader, Headrace, cli
from headrace.sync import SyncManager
from headrace.tools.sync_tools import SyncAutoTool, SyncImportTool, SyncStatusTool
from headrace.tools.visualization_tools import GraphJsonCycleTool, GraphJsonEdgeTypeTool, GraphJsonVisualizationTool

NEW = ".headrace/external-graph.json"
OTHER_TOOL = re.compile("graphify", re.IGNORECASE)
GRAPH = {"directed": True, "multigraph": False, "graph": {},
         "nodes": [{"id": "a.py"}, {"id": "b.py"}],
         "links": [{"source": "a.py", "target": "b.py", "relation": "imports"},
                   {"source": "b.py", "target": "a.py", "relation": "imports"}]}
READERS = (GraphJsonCycleTool, GraphJsonVisualizationTool, GraphJsonEdgeTypeTool)


def _project(tmp_path: Path, with_new: bool = True) -> Path:
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    if with_new:
        (root / NEW).parent.mkdir(parents=True, exist_ok=True)
        (root / NEW).write_text(json.dumps(GRAPH), encoding="utf-8")
    return root


def _cli(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def test_no_tool_description_names_another_tool():
    """The server's answer to tools/list (descriptions of the tools and of their arguments) names no other tool's
    directory. Mutant: the default of the argument rows set back to the old directory"""
    from conformance.tools_list import answer
    assert not OTHER_TOOL.search(answer())
    assert f"default {NEW}" in answer()


def test_no_help_text_names_another_tool(monkeypatch):
    """No --help text of the command line or of any subcommand names another tool's directory, and the help of
    visualize --graph-json shows the default path whole at 80 columns, the width of a terminal that tells none (the
    width is set here: a help line is wrapped at the terminal's width, and a path is cut after a hyphen). Mutants:
    the help of visualize --graph-json set back to the old directory; its wording one word longer, which cuts the
    path at 80 columns"""
    monkeypatch.setenv("COLUMNS", "80")
    parser = cli.create_parser()
    subparsers = next(action for action in parser._actions if action.choices and "sync" in action.choices)
    texts = [parser.format_help()] + [command.format_help() for command in subparsers.choices.values()]
    assert not [text for text in texts if OTHER_TOOL.search(text)]
    assert NEW in subparsers.choices["visualize"].format_help()


@pytest.mark.parametrize("tool", READERS)
def test_the_hint_names_the_new_place_and_no_other_tool(tmp_path, tool):
    """The hint of a graph_json_* tool when the file does not exist names the new default. Mutant: the hint's path
    set back to the old directory"""
    root = _project(tmp_path, with_new=False)
    answer = tool().execute_tool(Headrace(str(root)), {})
    assert not OTHER_TOOL.search(json.dumps(answer))
    assert answer["path"] == NEW and NEW in answer["hint"] and NEW in answer["error"]


def test_the_python_api_reads_the_new_place(tmp_path):
    """GraphJsonReader.load() and DataSync.import_graph_json() without a path read .headrace/external-graph.json.
    Mutant: DEFAULT_GRAPH_JSON left at the old path"""
    root = _project(tmp_path)
    reader = GraphJsonReader(str(root))
    assert reader.load() is True
    _, result = DataSync(str(root)).import_graph_json()
    assert result.success and result.message.startswith(f"read {NEW}: 2 nodes, 2 edges")


def test_the_mcp_tools_read_the_new_place(tmp_path):
    """sync_import, sync_status, sync_auto and the graph_json_* tools without a path read the new place. Mutant: the
    status path taken from the old constant"""
    root = _project(tmp_path)
    guard = Headrace(str(root))
    assert SyncImportTool().execute_tool(guard, {})["summary"]["nodes"] == 2
    status = SyncStatusTool().execute_tool(guard, {})
    assert status["graph_json_path"] == NEW and status["graph_json_exists"] is True
    assert SyncAutoTool().execute_tool(guard, {"force": True})["external"]["nodes"] == 2
    for tool in READERS:
        assert "error" not in tool().execute_tool(guard, {}), tool.__name__
    assert GraphJsonCycleTool().execute_tool(guard, {})["total_cycles"] == 1


def test_the_status_and_needs_sync_follow_the_new_place(tmp_path):
    """needs_sync compares the new file's time with the sync marker. Mutant: _needs_sync reading the old path"""
    root = _project(tmp_path, with_new=False)
    manager = SyncManager(str(root))
    assert manager.get_sync_status()["needs_sync"] is False
    (root / NEW).parent.mkdir(parents=True, exist_ok=True)
    (root / NEW).write_text(json.dumps(GRAPH), encoding="utf-8")
    assert manager.get_sync_status()["needs_sync"] is True


def test_the_command_line_reads_the_new_place(tmp_path, monkeypatch, capsys):
    """headrace sync import and headrace visualize --source graph-json without --graph-json read the new place, and sync
    status names it. Mutant: the shown default of the command line left at the old path"""
    root = _project(tmp_path)
    code, captured = _cli(monkeypatch, capsys, "sync", "import", "--path", str(root))
    assert code in (None, 0) and f"read {NEW}" in captured.out
    code, captured = _cli(monkeypatch, capsys, "visualize", str(root), "--source", "graph-json", "--type", "cycles")
    assert code in (None, 0) and "does not exist" not in captured.out
    _, captured = _cli(monkeypatch, capsys, "sync", "status", "--path", str(root))
    assert f"External graph.json: {NEW} exists" in captured.out.splitlines()


def test_a_missing_file_is_named_at_the_new_place(tmp_path, monkeypatch, capsys):
    """Without the file, every message names the new place and no other tool. Mutant: the message of the command
    line's visualize left at the old path"""
    root = _project(tmp_path, with_new=False)
    _, result = DataSync(str(root)).import_graph_json()
    assert result.message == f"file does not exist: {NEW}"
    _, captured = _cli(monkeypatch, capsys, "visualize", str(root), "--source", "graph-json", "--type", "cycles")
    assert f"❌ graph.json does not exist: {NEW}" in captured.out.splitlines()
    _, captured = _cli(monkeypatch, capsys, "sync", "status", "--path", str(root))
    assert f"External graph.json: {NEW} does not exist" in captured.out.splitlines()
    assert not OTHER_TOOL.search(captured.out + captured.err)
