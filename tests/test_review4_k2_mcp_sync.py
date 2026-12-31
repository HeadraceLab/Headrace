"""Round 4, K2: graph.json sync.

- FA-8: sync_import / sync_auto are likewise confined to the project directory when reading the default .headrace/external-graph.json;
- FA-9: when no output_path is given and the default location is written, a file that this tool did not export is likewise not overwritten (including background auto-sync);
- FC-1, FC-3, FC-23, FC-49: add tests for existing sync behavior that had no test coverage;
- Round-3 leftover: ImportResolver parses the imports of .pyw files as Python.
"""
import json
import os
import time

import pytest

from headrace.checkers import base as checkers_base
from headrace.graph_json import GraphJsonReader, create_visualization_from_graph_json
from headrace.guard import Headrace
from headrace.sync import DataSync, ImportResolver, SyncManager
from headrace.tools.sync_tools import SyncAutoTool, SyncExportTool, SyncImportTool
from headrace.tools.visualization_tools import GraphJsonEdgeTypeTool

# the reader's own words of the refusal, which are the road's whole error (the lead's ruling (a) of 2026-12-18 on
# line rc2: one fact, one wording; "path is outside the project directory" no longer said of the repository's graph)
GRAPH_LINK_OUTSIDE = "cannot read {}: a symbolic link that leads outside the project; it is not used by the graph tools"

OUTSIDE_GRAPH = {"nodes": [{"id": f"n{i}", "label": f"n{i}"} for i in range(7)], "links": []}
SCAN = {"files": [{"path": "app.py"}], "functions": {"run": {"file": "app.py", "lines": 2}}, "imports": {}}
FOREIGN_GRAPHS = [
    '{"nodes": [], "links": [], "graph": {"generator": "someone-else"}}',
    '{"nodes": [], "links": []}',
    '{"nodes": [], "links": [], "graph": "headrace"}',
    "not json at all",
]


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


@pytest.fixture
def layout(tmp_path):
    project = tmp_path / "proj"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return project, outside


def _headrace_entries(project):
    directory = project / ".headrace"
    return sorted(p.name for p in directory.iterdir()) if directory.is_dir() else []


# -- FA-8: refuse when the default import path points outside the project through a symbolic link ----------------------------------

@pytest.fixture
def external_dir_outside(layout):
    project, outside = layout
    (outside / "external-graph.json").write_text(json.dumps(OUTSIDE_GRAPH), encoding="utf-8")
    _symlink(project / ".headrace", outside, is_dir=True)
    return project


@pytest.fixture
def external_file_outside(layout):
    project, outside = layout
    (outside / "theirs.json").write_text(json.dumps(OUTSIDE_GRAPH), encoding="utf-8")
    (project / ".headrace").mkdir(exist_ok=True)
    _symlink(project / ".headrace" / "external-graph.json", outside / "theirs.json")
    return project


@pytest.mark.parametrize("fixture", ["external_dir_outside", "external_file_outside"])
def test_sync_import_default_path_is_confined_like_graph_json_tools(request, fixture):
    project = request.getfixturevalue(fixture)
    guard = Headrace(str(project))
    assert GRAPH_LINK_OUTSIDE.format(".headrace/external-graph.json") in GraphJsonEdgeTypeTool().execute(guard, {})["error"]
    result = SyncImportTool().execute(guard, {})
    assert result["success"] is False
    assert GRAPH_LINK_OUTSIDE.format(".headrace/external-graph.json") in result["error"]
    assert result["nodes_synced"] == 0 and "summary" not in result


@pytest.mark.parametrize("fixture", ["external_dir_outside", "external_file_outside"])
def test_data_sync_default_import_is_confined(request, fixture):
    project = request.getfixturevalue(fixture)
    scan, result = DataSync(str(project)).import_graph_json()
    assert scan is None
    assert result.success is False and GRAPH_LINK_OUTSIDE.format(".headrace/external-graph.json") in result.message
    assert result.nodes_synced == 0


@pytest.mark.parametrize("fixture", ["external_dir_outside", "external_file_outside"])
def test_sync_auto_does_not_report_a_graph_outside_the_project(request, fixture):
    project = request.getfixturevalue(fixture)
    result = SyncAutoTool().execute(Headrace(str(project)), {"force": True})
    assert "external" not in result, "a graph outside the project must not be read and have its size reported"
    assert GRAPH_LINK_OUTSIDE.format(".headrace/external-graph.json") in result["external_error"]
    assert "7 nodes" not in result["message"]


@pytest.mark.parametrize("fixture", ["external_dir_outside", "external_file_outside"])
def test_graph_json_reader_default_path_is_confined(request, fixture):
    """Without a path, the CLI's visualize --source graph-json and sync import use the reader's default path and are likewise confined"""
    project = request.getfixturevalue(fixture)
    reader = GraphJsonReader(str(project))
    assert reader.load() is False
    assert reader.last_error_kind == "invalid" and GRAPH_LINK_OUTSIDE.format(".headrace/external-graph.json") in reader.last_error
    assert reader.nodes == {}
    assert create_visualization_from_graph_json(str(project)) is None


def test_graph_json_reader_explicit_outside_path_is_the_callers_choice(layout):
    """An explicitly given path (specified by the developer in the CLI) is not subject to the default-path restriction"""
    project, outside = layout
    (outside / "graph.json").write_text(json.dumps(OUTSIDE_GRAPH), encoding="utf-8")
    reader = GraphJsonReader(str(project))
    assert reader.load(str(outside / "graph.json")) is True
    assert len(reader.nodes) == 7


def test_default_import_inside_project_still_works(layout):
    project, _ = layout
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "external-graph.json").write_text(json.dumps(OUTSIDE_GRAPH), encoding="utf-8")
    result = SyncImportTool().execute(Headrace(str(project)), {})
    assert result["success"] is True and result["nodes_synced"] == 7


def test_sync_auto_passes_external_error_through(layout):
    """When the external graph is corrupt, sync_auto reports it in the structured field external_error, not just mixed into message"""
    project, _ = layout
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "external-graph.json").write_text("{broken", encoding="utf-8")
    result = SyncAutoTool().execute(Headrace(str(project)), {"force": True})
    assert result["success"] is True, "the export itself succeeds"
    assert "import failed" in result["external_error"]
    assert "external" not in result


# -- FA-9: the default export location likewise does not overwrite foreign files -------------------------------------------

def _plant_foreign(project, text, name="graph.json"):
    (project / ".headrace").mkdir(exist_ok=True)
    target = project / ".headrace" / name
    target.write_text(text, encoding="utf-8")
    return target, target.read_bytes()


@pytest.mark.parametrize("text", FOREIGN_GRAPHS)
@pytest.mark.parametrize("args", [{}, {"output_path": ".headrace/graph.json"}])
def test_sync_export_default_and_explicit_both_refuse_foreign_file(layout, text, args):
    project, _ = layout
    target, before = _plant_foreign(project, text)
    result = SyncExportTool().execute(Headrace(str(project)), args)
    assert result["success"] is False
    assert "refusing to overwrite" in result["error"]
    assert target.read_bytes() == before


@pytest.mark.parametrize("text", FOREIGN_GRAPHS)
def test_data_sync_default_export_refuses_foreign_file(layout, text):
    project, _ = layout
    target, before = _plant_foreign(project, text)
    result = DataSync(str(project)).export_graph_json(SCAN)
    assert result.success is False and "refusing to overwrite" in result.message
    assert target.read_bytes() == before


def test_background_auto_sync_does_not_overwrite_foreign_file(layout, monkeypatch):
    """With HEADRACE_AUTO_SENSING on, background sync goes through auto: it likewise does not overwrite and does not write the sync marker"""
    project, _ = layout
    target, before = _plant_foreign(project, FOREIGN_GRAPHS[0])
    result = SyncManager(str(project)).auto_sync(Headrace(str(project)))
    assert result.success is False and "refusing to overwrite" in result.message
    assert target.read_bytes() == before
    assert not os.path.lexists(project / ".headrace" / ".sync_marker")
    tool_result = SyncAutoTool().execute(Headrace(str(project)), {})
    assert tool_result["success"] is False and target.read_bytes() == before


def test_default_export_refuses_symlink_and_does_not_follow_it(layout):
    project, outside = layout
    victim = outside / "victim.json"
    victim.write_text("precious", encoding="utf-8")
    (project / ".headrace").mkdir()
    _symlink(project / ".headrace" / "graph.json", victim)
    for result in (DataSync(str(project)).export_graph_json(SCAN),
                   SyncExportTool().execute(Headrace(str(project)), {})):
        success = result.success if hasattr(result, "success") else result["success"]
        assert success is False
    assert victim.read_text(encoding="utf-8") == "precious"
    assert (project / ".headrace" / "graph.json").is_symlink()


def test_default_export_replaces_its_own_previous_export(layout):
    project, _ = layout
    first = DataSync(str(project)).export_graph_json(SCAN)
    assert first.success
    scan = {"files": [{"path": "app.py"}, {"path": "b.py"}], "functions": {}, "imports": {}}
    result = SyncExportTool().execute(Headrace(str(project)), {})
    assert result["success"] is True, result
    second = DataSync(str(project)).export_graph_json(scan)
    assert second.success
    data = json.loads((project / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    assert {n["id"] for n in data["nodes"]} == {"app.py", "b.py"}


def test_default_export_still_creates_a_missing_file(layout):
    project, _ = layout
    result = SyncExportTool().execute(Headrace(str(project)), {})
    assert result["success"] is True
    data = json.loads((project / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    assert data["graph"]["generator"] == "headrace"


# -- FC-1: is_previous_export is the only criterion for "do not overwrite third-party output" -----------------------

def test_is_previous_export_true_only_for_own_regular_export(layout):
    project, _ = layout
    assert DataSync(str(project)).export_graph_json(SCAN).success
    own = project / ".headrace" / "graph.json"
    assert DataSync.is_previous_export(own) is True


@pytest.mark.parametrize("text", FOREIGN_GRAPHS + ['[1, 2]', '{"graph": {"generator": "HEADRACE"}}'])
def test_is_previous_export_false_for_foreign_content(layout, text):
    project, _ = layout
    target, _ = _plant_foreign(project, text, "other.json")
    assert DataSync.is_previous_export(target) is False


def test_is_previous_export_false_for_symlink_to_own_export(layout):
    project, _ = layout
    assert DataSync(str(project)).export_graph_json(SCAN).success
    link = project / ".headrace" / "alias.json"
    _symlink(link, project / ".headrace" / "graph.json")
    assert DataSync.is_previous_export(link) is False


def test_is_previous_export_false_for_directory_and_missing(layout):
    project, _ = layout
    (project / ".headrace" / "dir.json").mkdir(parents=True)
    assert DataSync.is_previous_export(project / ".headrace" / "dir.json") is False
    assert DataSync.is_previous_export(project / ".headrace" / "missing.json") is False


@pytest.mark.parametrize("text", FOREIGN_GRAPHS)
def test_sync_export_refuses_foreign_file_at_any_explicit_name(layout, text):
    project, _ = layout
    target, before = _plant_foreign(project, text, "theirs.json")
    result = SyncExportTool().execute(Headrace(str(project)), {"output_path": ".headrace/theirs.json"})
    assert result["success"] is False and "refusing to overwrite" in result["error"]
    assert target.read_bytes() == before


def test_sync_export_replaces_own_export_at_explicit_name(layout):
    project, _ = layout
    guard = Headrace(str(project))
    assert SyncExportTool().execute(guard, {"output_path": ".headrace/mine.json"})["success"] is True
    assert SyncExportTool().execute(guard, {"output_path": ".headrace/mine.json"})["success"] is True


# -- FC-3: the export location check is case-insensitive --------------------------------------------------

@pytest.mark.parametrize("output_path", [
    ".headrace/Enforcement.json",
    ".headrace/ENFORCEMENT.JSON",
    ".Headrace/Enforcement.json",
    ".headrace/CACHE/x.json",
    ".headrace/Cache/x.json",
])
def test_export_target_check_ignores_case(layout, output_path):
    project, _ = layout
    (project / ".headrace").mkdir()
    result = SyncExportTool().execute(Headrace(str(project)), {"output_path": output_path})
    assert result["success"] is False
    assert ("enforcement layer" in result["error"]) or ("cache directory" in result["error"])
    assert _headrace_entries(project) == [], "a rejected export must leave no files on disk"


def test_export_target_accepts_upper_case_json_suffix(layout):
    project, _ = layout
    result = SyncExportTool().execute(Headrace(str(project)), {"output_path": ".headrace/out.JSON"})
    assert result["success"] is True, result


# -- FC-23: when auto() fails, the sync marker is not updated and no success is reported -------------------------------------

def test_auto_export_failure_returns_failure_without_marker(layout):
    project, _ = layout
    _plant_foreign(project, FOREIGN_GRAPHS[0])
    result = DataSync(str(project)).auto(SCAN)
    assert result.success is False
    assert "refusing to overwrite" in result.message
    assert not os.path.lexists(project / ".headrace" / ".sync_marker")


@pytest.mark.skipif(os.name != "posix" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="POSIX read-only permissions")
def test_auto_export_failure_on_read_only_export_returns_failure_without_marker(layout):
    project, _ = layout
    sync = DataSync(str(project))
    assert sync.export_graph_json(SCAN).success
    export = project / ".headrace" / "graph.json"
    os.chmod(export, 0o444)
    try:
        result = sync.auto({"files": [{"path": "app.py"}, {"path": "b.py"}]})
    finally:
        os.chmod(export, 0o644)
    assert result.success is False and "read-only" in result.message
    assert not os.path.lexists(project / ".headrace" / ".sync_marker")


def test_auto_import_only_failure_returns_failure_without_marker(layout):
    project, _ = layout
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "external-graph.json").write_text("{broken", encoding="utf-8")
    result = DataSync(str(project)).auto(None)
    assert result.success is False
    assert "import failed" in result.message
    assert result.details["external_error"] == result.message
    assert not os.path.lexists(project / ".headrace" / ".sync_marker")


# -- FC-49: a package takes precedence over a module of the same name, a marker link is not followed, unknown kinds are skipped --------------------

def test_resolver_prefers_package_over_same_named_module():
    resolver = ImportResolver(["main.py", "pkg.py", "pkg/__init__.py", "pkg/sub.py"])
    assert resolver.resolve("main.py", "pkg") == "pkg/__init__.py"
    assert resolver.resolve("pkg/sub.py", ".") == "pkg/__init__.py"


def test_needs_sync_does_not_follow_marker_symlink(layout):
    if os.utime not in os.supports_follow_symlinks:
        pytest.skip("the platform cannot set the timestamp of a symbolic link itself")
    project, outside = layout
    now = time.time()
    (project / ".headrace").mkdir(exist_ok=True)
    external = project / ".headrace" / "external-graph.json"
    external.write_text(json.dumps(OUTSIDE_GRAPH), encoding="utf-8")
    target = outside / "fresh_marker"
    target.write_text("x", encoding="utf-8")
    (project / ".headrace").mkdir(exist_ok=True)
    marker = project / ".headrace" / ".sync_marker"
    _symlink(marker, target)
    os.utime(external, (now - 100, now - 100))
    os.utime(target, (now, now))
    os.utime(marker, (now - 1000, now - 1000), follow_symlinks=False)
    manager = SyncManager(str(project))
    assert manager._needs_sync() is True, "when the marker is a link, its own time is used, not that of the file it points to"
    assert manager.get_sync_status()["needs_sync"] is True


def test_unknown_node_kind_is_not_a_code_node(layout):
    project, _ = layout
    graph = {"nodes": [{"id": "w", "label": "Foo", "kind": "widget", "source_file": "a.py"},
                       {"id": "c", "label": "Bar", "kind": "class", "source_file": "b.py"}],
             "links": []}
    scan = DataSync(str(project))._from_graph_json(graph)
    assert scan["classes"] == {"Bar": {"file": "b.py"}}
    assert [f["path"] for f in scan["files"]] == ["b.py"]


# -- Round-3 leftover: imports in .pyw files are parsed as Python ---------------------------------------

def test_resolver_python_suffixes_match_the_code_file_rule():
    assert set(ImportResolver.PYTHON_SUFFIXES) == set(checkers_base.PYTHON_EXTENSIONS)


def test_resolver_resolves_imports_of_pyw_files():
    resolver = ImportResolver(["tools/gui.pyw", "tools/helpers.py", "app/core.py"])
    assert resolver.resolve("tools/gui.pyw", ".helpers") == "tools/helpers.py"
    assert resolver.resolve("tools/gui.pyw", "app.core") == "app/core.py"


def test_pyw_imports_become_file_edges_in_export(layout):
    project, _ = layout
    scan = {"files": [{"path": "tools/gui.pyw"}, {"path": "tools/helpers.py"}],
            "functions": {}, "imports": {"tools/gui.pyw": [".helpers"]}}
    assert DataSync(str(project)).export_graph_json(scan).success
    data = json.loads((project / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    edges = {(e["source"], e["target"]) for e in data["links"] if e["relation"] == "imports"}
    assert edges == {("tools/gui.pyw", "tools/helpers.py")}
