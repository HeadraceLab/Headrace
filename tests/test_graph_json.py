"""Reading, visualizing and exporting generic graph.json (NetworkX node-link format).

Import reads the external .headrace/external-graph.json another program writes by default (read-only);
export writes to this tool's own .headrace/graph.json by default and never overwrites another program's output.
"""
import json
import os
import time

import pytest

from headrace.graph_json import (
    GraphEdge,
    GraphJsonReader,
    GraphJsonVisualizer,
    GraphNode,
    create_visualization_from_graph_json,
)
from headrace.sync import DataSync, SyncManager

NODE_LINK = {
    "directed": True,
    "nodes": [
        {"id": "src_a_py", "label": "src/a.py", "file_type": "code", "source_file": "src/a.py", "community": 2},
        {"id": "src_b_py", "label": "src/b.py", "file_type": "code", "source_file": "src/b.py"},
    ],
    "links": [
        {"source": "src_a_py", "target": "src_b_py", "relation": "imports", "weight": 2.0,
         "confidence": "EXTRACTED", "confidence_score": 0.9},
    ],
}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class TestReader:
    def test_default_path_is_the_external_graph(self, tmp_path):
        _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        reader = GraphJsonReader(str(tmp_path))
        assert reader.load() is True
        assert set(reader.nodes) == {"src_a_py", "src_b_py"}
        assert reader.nodes["src_a_py"].community == 2
        edge = reader.edges[0]
        assert (edge.source, edge.target, edge.edge_type, edge.weight) == ("src_a_py", "src_b_py", "imports", 2.0)
        assert edge.confidence_score == 0.9

    def test_accepts_edges_key(self, tmp_path):
        data = dict(NODE_LINK)
        data["edges"] = data.pop("links")
        path = _write(tmp_path / "g.json", data)
        reader = GraphJsonReader(str(tmp_path))
        assert reader.load(str(path)) is True
        assert len(reader.edges) == 1

    @pytest.mark.parametrize("content", ["{not json", "[1, 2, 3]", '{"nodes": 5}', '{"nodes": [], "links": {}}'])
    def test_malformed_input_returns_false(self, tmp_path, content):
        path = tmp_path / "bad.json"
        path.write_text(content, encoding="utf-8")
        reader = GraphJsonReader(str(tmp_path))
        assert reader.load(str(path)) is False
        assert reader.nodes == {} and reader.edges == []

    def test_missing_file_returns_false(self, tmp_path):
        assert GraphJsonReader(str(tmp_path)).load() is False

    def test_no_binary_cache_loader(self):
        assert not hasattr(GraphJsonReader, "load_from_cache_db")

    def test_statistics(self, tmp_path):
        reader = GraphJsonReader(str(tmp_path))
        reader.load(str(_write(tmp_path / "g.json", NODE_LINK)))
        stats = reader.get_statistics()
        assert stats["total_nodes"] == 2 and stats["total_edges"] == 1
        assert stats["edge_types"] == {"imports": 1}


class TestVisualizer:
    def _reader(self, edges, nodes=None):
        reader = GraphJsonReader(".")
        reader.nodes = nodes or {}
        reader.edges = edges
        return reader

    def test_mermaid(self):
        reader = self._reader(
            [GraphEdge(source="src/a.py", target="src/b.py", edge_type="calls")],
            {"src/a.py": GraphNode(id="src/a.py", label="Module A", node_type="file"),
             "src/b.py": GraphNode(id="src/b.py", label="Module B", node_type="file")},
        )
        mermaid = GraphJsonVisualizer(reader).generate_mermaid(title="Test Graph")
        assert "graph TD" in mermaid and "Module A" in mermaid and "calls" in mermaid

    def test_cycles(self):
        reader = self._reader([GraphEdge("a", "b", "imports"), GraphEdge("b", "a", "imports_from")])
        vis = GraphJsonVisualizer(reader)
        assert vis.detect_cycles()
        mermaid = vis.generate_circular_mermaid(title="Cycle Detection")
        assert "classDef cyclic" in mermaid and "cycle_1" in mermaid

    def test_no_cycles(self):
        vis = GraphJsonVisualizer(self._reader([GraphEdge("a", "b", "calls")]))
        assert vis.detect_cycles() == []

    def test_edge_type_distribution(self):
        reader = self._reader([GraphEdge("a", "b", "calls"), GraphEdge("b", "c", "calls"),
                               GraphEdge("c", "d", "imports_from")])
        mermaid = GraphJsonVisualizer(reader).generate_edge_type_mermaid()
        assert "calls: 2" in mermaid and "imports_from: 1" in mermaid

    def test_factory(self, tmp_path):
        assert create_visualization_from_graph_json(str(tmp_path)) is None
        _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        vis = create_visualization_from_graph_json(str(tmp_path))
        assert isinstance(vis, GraphJsonVisualizer)
        custom = _write(tmp_path / "other" / "graph.json", NODE_LINK)
        assert create_visualization_from_graph_json(str(tmp_path), str(custom)) is not None


SCAN_RESULT = {
    "files": [{"path": "src/a.py"}, {"path": "src/b.py"}],
    "functions": {"run": {"file": "src/a.py", "lines": 3}},
    "imports": {"src/a.py": ["src/b.py"]},
}


class TestExportImport:
    def test_export_default_path_is_own_directory(self, tmp_path):
        result = DataSync(str(tmp_path)).export_graph_json(SCAN_RESULT)
        assert result.success, result.message
        out = tmp_path / ".headrace" / "graph.json"
        assert out.is_file()
        data = json.loads(out.read_text(encoding="utf-8"))
        assert {"nodes", "links"} <= set(data)
        assert not (tmp_path / ".headrace" / "external-graph.json").exists(), "export must not write where the external graph.json is read from"

    def test_export_never_overwrites_third_party_graph(self, tmp_path):
        theirs = _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        before = theirs.read_bytes()
        DataSync(str(tmp_path)).export_graph_json(SCAN_RESULT)
        assert theirs.read_bytes() == before

    def test_round_trip(self, tmp_path):
        sync = DataSync(str(tmp_path))
        sync.export_graph_json(SCAN_RESULT)
        scan, result = sync.import_graph_json(str(tmp_path / ".headrace" / "graph.json"))
        assert result.success
        assert {f["path"] for f in scan["files"]} == {"src/a.py", "src/b.py"}
        assert "run" in scan["functions"]
        assert scan["imports"]["src/a.py"]

    def test_import_default_reads_the_external_graph(self, tmp_path):
        _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        scan, result = DataSync(str(tmp_path)).import_graph_json()
        assert result.success and result.nodes_synced == 2

    def test_status_keys_are_neutral(self, tmp_path):
        status = SyncManager(str(tmp_path)).get_sync_status()
        assert set(status) == {"graph_json_exists", "graph_json_time", "sync_marker_exists",
                               "sync_time", "needs_sync", "graph_json_path", "exported_graph_json_exists",
                               "exported_graph_json_time", "exported_graph_json_path", "sync_marker_path"}

    def test_external_update_triggers_import_not_write(self, tmp_path):
        theirs = _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        marker = tmp_path / ".headrace" / ".sync_marker"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("x", encoding="utf-8")
        future = time.time() + 10
        os.utime(theirs, (future, future))
        before = theirs.read_bytes()
        result = DataSync(str(tmp_path)).sync_bidirectional(SCAN_RESULT)
        assert result.success
        assert theirs.read_bytes() == before

    def test_import_updates_marker_so_it_does_not_repeat(self, tmp_path):
        theirs = _write(tmp_path / ".headrace" / "external-graph.json", NODE_LINK)
        future = time.time() + 10
        os.utime(theirs, (future, future))
        manager = SyncManager(str(tmp_path))
        assert manager.get_sync_status()["needs_sync"] is True
        assert manager.sync.sync_bidirectional(None).success
        # When the external file's timestamp is in the future (clock skew), the marker must still not be earlier than it
        assert manager.get_sync_status()["needs_sync"] is False
        assert manager.sync.sync_bidirectional(None).message == "no sync needed, data is up to date"


class TestImportResolution:
    def _links(self, scan):
        data = DataSync(".")._to_graph_json(scan)
        return {(link["source"], link["target"]) for link in data["links"] if link["relation"] == "imports"}

    def test_python_imports_resolve_to_file_nodes(self):
        scan = {
            "files": [{"path": p} for p in ("src/pkg/__init__.py", "src/pkg/a.py", "src/pkg/b.py")],
            "imports": {"src/pkg/a.py": ["pkg.b", "b", "pkg", "os"]},
        }
        assert self._links(scan) == {
            ("src/pkg/a.py", "src/pkg/b.py"),
            ("src/pkg/a.py", "src/pkg/__init__.py"),
            ("src/pkg/a.py", "os"),
        }

    def test_ambiguous_module_stays_unresolved(self):
        scan = {"files": [{"path": "x/util.py"}, {"path": "y/util.py"}, {"path": "main.py"}],
                "imports": {"main.py": ["util", "x.util"]}}
        assert self._links(scan) == {("main.py", "util"), ("main.py", "x/util.py")}

    def test_python_relative_import(self):
        scan = {"files": [{"path": "pkg/sub/a.py"}, {"path": "pkg/sub/b.py"}, {"path": "pkg/c.py"}],
                "imports": {"pkg/sub/a.py": [".b", "..c"]}}
        assert self._links(scan) == {("pkg/sub/a.py", "pkg/sub/b.py"), ("pkg/sub/a.py", "pkg/c.py")}

    def test_js_relative_imports(self):
        scan = {"files": [{"path": p} for p in ("web/app.js", "web/lib/util.ts", "web/lib/index.js")],
                "imports": {"web/app.js": ["./lib/util", "./lib", "react", "../outside"]}}
        assert self._links(scan) == {
            ("web/app.js", "web/lib/util.ts"),
            ("web/app.js", "web/lib/index.js"),
            ("web/app.js", "react"),
            ("web/app.js", "../outside"),
        }

    def test_cycle_between_files_is_visible_after_export(self, tmp_path):
        scan = {"files": [{"path": "src/a.py"}, {"path": "src/b.py"}],
                "imports": {"src/a.py": ["b"], "src/b.py": ["a"]}}
        DataSync(str(tmp_path)).export_graph_json(scan)
        vis = create_visualization_from_graph_json(str(tmp_path), ".headrace/graph.json")
        assert vis is not None
        assert any(set(c) == {"src/a.py", "src/b.py"} for c in vis.detect_cycles())
