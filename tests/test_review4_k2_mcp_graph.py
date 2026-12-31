"""Round 4, K2: edge-case input when reading graph.json (FA-5 non-finite numbers, FA-7 UTF-8 BOM)."""
import json

import pytest

from headrace import mcp_server
from headrace.graph_json import GraphJsonReader, create_visualization_from_graph_json
from headrace.guard import Headrace
from headrace.sync import DataSync
from headrace.tools.sync_tools import SyncImportTool
from headrace.tools.visualization_tools import (
    GraphJsonCycleTool,
    GraphJsonEdgeTypeTool,
    GraphJsonVisualizationTool,
)

GRAPH_TOOLS = (GraphJsonVisualizationTool, GraphJsonCycleTool, GraphJsonEdgeTypeTool)


def _project(tmp_path):
    project = tmp_path / "proj"
    (project / ".headrace").mkdir(parents=True, exist_ok=True)
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return project


def _graph_text(number: str) -> str:
    """Node community, edge weight and confidence_score are all the given numeric literal"""
    return ('{"nodes": [{"id": "a.py", "label": "a.py", "community": %s},'
            ' {"id": "b.py", "label": "b.py", "community": 1}],'
            ' "links": [{"source": "a.py", "target": "b.py", "relation": "imports",'
            ' "weight": %s, "confidence_score": %s},'
            ' {"source": "b.py", "target": "a.py", "relation": "imports"}]}') % (number, number, number)


def _call(tool, guard, args):
    """Run the tool through the server's real call path and return (result, isError); the result must serialize strictly."""
    import io
    import sys
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": tool.get_name(), "arguments": args}, guard,
                                     {tool.get_name(): tool})
    finally:
        sys.stdout = saved
    response = json.loads(buffer.getvalue())
    text = response["result"]["content"][0]["text"]
    return json.loads(text), response["result"]["isError"]


# -- FA-5: Infinity / NaN / 1e400 must not make reading raise --------------------------------

NON_FINITE = ["Infinity", "-Infinity", "NaN", "1e400", "-1e400"]


@pytest.mark.parametrize("number", NON_FINITE)
def test_reader_loads_non_finite_numbers_with_defaults(tmp_path, number):
    project = _project(tmp_path)
    (project / ".headrace" / "external-graph.json").write_text(_graph_text(number), encoding="utf-8")
    reader = GraphJsonReader(str(project))
    assert reader.load() is True, reader.last_error
    assert reader.nodes["a.py"].community == 0
    assert reader.nodes["b.py"].community == 1
    edge = reader.edges[0]
    assert edge.weight == 1.0 and edge.confidence_score == 0.0, "non-finite numbers fall back to the defaults"


@pytest.mark.parametrize("number", NON_FINITE)
@pytest.mark.parametrize("tool_class", GRAPH_TOOLS)
def test_graph_json_tools_survive_non_finite_numbers(tmp_path, number, tool_class):
    project = _project(tmp_path)
    (project / ".headrace" / "external-graph.json").write_text(_graph_text(number), encoding="utf-8")
    result, is_error = _call(tool_class(), Headrace(str(project)), {})
    assert is_error is False, result
    assert "OverflowError" not in json.dumps(result, ensure_ascii=False)


@pytest.mark.parametrize("number", NON_FINITE)
def test_cycle_tool_still_finds_the_cycle(tmp_path, number):
    project = _project(tmp_path)
    (project / ".headrace" / "external-graph.json").write_text(_graph_text(number), encoding="utf-8")
    result, is_error = _call(GraphJsonCycleTool(), Headrace(str(project)), {})
    assert is_error is False
    assert result["cycles"] == [["a.py", "b.py"]]


@pytest.mark.parametrize("number", NON_FINITE)
def test_visualization_factory_used_by_cli_does_not_raise(tmp_path, number):
    project = _project(tmp_path)
    (project / ".headrace" / "external-graph.json").write_text(_graph_text(number), encoding="utf-8")
    visualizer = create_visualization_from_graph_json(str(project))
    assert visualizer is not None
    assert "graph TD" in visualizer.generate_mermaid()


def test_overflow_inside_parse_is_reported_as_invalid(tmp_path, monkeypatch):
    """An OverflowError while parsing nodes is likewise treated as unparseable: nothing is raised and existing data is unchanged"""
    project = _project(tmp_path)
    path = project / ".headrace" / "external-graph.json"
    path.write_text(_graph_text("1"), encoding="utf-8")
    reader = GraphJsonReader(str(project))
    assert reader.load() is True
    before = dict(reader.nodes)

    def overflow(_data):
        raise OverflowError("int too large")

    monkeypatch.setattr(GraphJsonReader, "_parse", staticmethod(overflow))
    assert reader.load() is False
    assert reader.last_error_kind == "invalid"
    assert reader.nodes == before


# -- FA-7: graph.json with a UTF-8 BOM ---------------------------------------------

def _write_with_bom(path, text):
    path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def test_reader_loads_graph_json_with_bom(tmp_path):
    project = _project(tmp_path)
    _write_with_bom(project / ".headrace" / "external-graph.json", _graph_text("2"))
    reader = GraphJsonReader(str(project))
    assert reader.load() is True, reader.last_error
    assert set(reader.nodes) == {"a.py", "b.py"}
    assert reader.nodes["a.py"].community == 2


@pytest.mark.parametrize("tool_class", GRAPH_TOOLS)
def test_graph_json_tools_read_bom_files(tmp_path, tool_class):
    project = _project(tmp_path)
    _write_with_bom(project / ".headrace" / "external-graph.json", _graph_text("2"))
    result, is_error = _call(tool_class(), Headrace(str(project)), {})
    assert is_error is False, result


def test_sync_import_reads_bom_files(tmp_path):
    project = _project(tmp_path)
    _write_with_bom(project / ".headrace" / "external-graph.json", _graph_text("2"))
    result = SyncImportTool().execute(Headrace(str(project)), {})
    assert result["success"] is True, result
    assert result["nodes_synced"] == 2 and result["edges_synced"] == 2


def test_bom_does_not_make_broken_json_valid(tmp_path):
    project = _project(tmp_path)
    _write_with_bom(project / ".headrace" / "external-graph.json", "{not json")
    reader = GraphJsonReader(str(project))
    assert reader.load() is False
    assert reader.last_error_kind == "invalid"
    _, result = DataSync(str(project)).import_graph_json()
    assert result.success is False
