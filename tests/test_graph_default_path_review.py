"""The review of graph-default-path (2026-11-30) and the lead's rulings on it: path_note on the MCP refusals of a reading
without a path (F2), the sync that reads the old file while only it exists (F5), a dangling link at the new default
(F5: it is the new default, as a dangling link at the old default was on the base), and the export refusal comparing
both sides after links are resolved (note N1).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
from pathlib import Path

import pytest

from headrace import DataSync, Headrace
from headrace.tools.sync_tools import SyncAutoTool, SyncExportTool, SyncImportTool
from headrace.tools.visualization_tools import GraphJsonCycleTool, GraphJsonEdgeTypeTool, GraphJsonVisualizationTool

# the reader's own words of the refusal, which are the road's whole error (the lead's ruling (a) of 2026-12-18 on
# line rc2: one fact, one wording; "path is outside the project directory" no longer said of the repository's graph)
GRAPH_LINK_OUTSIDE = "cannot read {}: a symbolic link that leads outside the project; it is not used by the graph tools"

NEW, OLD = ".headrace/external-graph.json", "graphify-out/graph.json"
MOVE = f"{OLD} is read until the next tag; move the file to {NEW}"
NOT_READ = f"{OLD} is not read: {NEW} is used"
OLD_GRAPH = {"directed": True, "multigraph": False, "graph": {}, "nodes": [{"id": "a.py"}, {"id": "b.py"}],
             "links": [{"source": "a.py", "target": "b.py", "relation": "imports"},
                       {"source": "b.py", "target": "a.py", "relation": "imports"}]}
READERS = (SyncImportTool, GraphJsonCycleTool, GraphJsonVisualizationTool, GraphJsonEdgeTypeTool)


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    return root


def _old(root: Path) -> None:
    (root / "graphify-out").mkdir(exist_ok=True)
    (root / OLD).write_text(json.dumps(OLD_GRAPH), encoding="utf-8")


def _link(link: Path, target) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("no symbolic links here")


def test_the_refusal_of_an_old_file_outside_the_project_carries_the_note(tmp_path):
    """Only the old file, a link outside the project: sync_import and the three graph tools refuse it and carry the
    note, as sync_status, sync_auto and the command line do. Mutant: graph_json_target letting the refusal go without
    the note"""
    root = _project(tmp_path)
    (tmp_path / "outside.json").write_text(json.dumps(OLD_GRAPH), encoding="utf-8")
    (root / "graphify-out").mkdir()
    _link(root / OLD, tmp_path / "outside.json")
    guard = Headrace(str(root))
    for tool in READERS:
        answer = tool().execute_tool(guard, {})
        assert answer["error"] == GRAPH_LINK_OUTSIDE.format(OLD), tool.__name__
        assert answer["path_note"] == MOVE, tool.__name__


def test_the_refusal_of_a_new_default_outside_the_project_names_the_old_one(tmp_path):
    """Both, the new one a link outside the project: the refusal carries the line naming the old one as not read"""
    root = _project(tmp_path)
    _old(root)
    (tmp_path / "outside.json").write_text(json.dumps(OLD_GRAPH), encoding="utf-8")
    _link(root / NEW, tmp_path / "outside.json")
    guard = Headrace(str(root))
    for tool in READERS:
        assert tool().execute_tool(guard, {})["path_note"] == NOT_READ, tool.__name__


def test_the_sync_reads_the_old_file_while_only_it_exists(tmp_path):
    """sync_auto, DataSync.auto and the background sync read the old file and report its size. Mutant: auto statting
    and reading the new default only"""
    root = _project(tmp_path)
    _old(root)
    guard = Headrace(str(root))
    answer = SyncAutoTool().execute_tool(guard, {"force": True})
    assert answer["external"]["edges"] == 2 and answer["path_note"] == MOVE
    assert f"read {OLD}" in DataSync(str(root)).auto(force=True).message
    (root / ".headrace" / ".sync_marker").unlink()
    assert f"read {OLD}" in Headrace(str(root)).post_call_sensing_and_sync()["sync_result"]["message"]


def test_a_dangling_link_at_the_new_default_is_not_there_so_the_old_one_is_read(tmp_path):
    """A dangling link at the new default leads nowhere: nothing can be behind it, so the new default is not there and
    the old file is read, with the line that says where to move it (moved by IT-3's round 2, the lead's ruling 5 of
    2026-12-05: until then it was the new default, named missing by the place it points to, the old file named as not
    read)"""
    root = _project(tmp_path)
    _old(root)
    _link(root / NEW, "nowhere.json")
    _, result = DataSync(str(root)).import_graph_json()
    assert result.success is True and result.details["path_note"] == f"{OLD} is read until the next tag; move the " \
                                                                      f"file to {NEW}", result


def test_the_export_refuses_the_target_of_a_link_at_the_external_default(tmp_path):
    """A link planted at the external default: an export to its target would be read back as the external graph, so
    it is refused; nothing is written. Mutant: the refusal comparing the output path alone"""
    root = _project(tmp_path)
    _link(root / NEW, "theirs.json")
    answer = SyncExportTool().execute_tool(Headrace(str(root)), {"output_path": ".headrace/theirs.json"})
    assert answer["success"] is False
    assert answer["error"] == ("cannot export to the place the external graph.json is read from: .headrace/theirs.json "
                               "(Headrace's own export goes to .headrace/graph.json)")
    assert not (root / ".headrace" / "theirs.json").exists()
    assert SyncExportTool().execute_tool(Headrace(str(root)), {"output_path": ".headrace/other.json"})["success"] is True
