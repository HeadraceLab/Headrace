"""Cycle detection, error distinction and Mermaid output sanitization for graph.json (review round 2, W2-4 / W2-5 / W2-6)."""
import json
from unittest.mock import MagicMock

import pytest

from headrace import graph_json
from headrace.graph_json import GraphEdge, GraphJsonReader, GraphJsonVisualizer, read_node_link
from headrace.tools.visualization_tools import (
    GraphJsonCycleTool,
    GraphJsonEdgeTypeTool,
    GraphJsonVisualizationTool,
)

MIXED = {
    "directed": False,
    "nodes": [{"id": n} for n in "abcdefgh"],
    "links": [
        {"source": "a", "target": "b", "relation": "calls"},
        {"source": "b", "target": "a", "relation": "calls"},
        {"source": "c", "target": "d", "relation": "imports"},
        {"source": "d", "target": "c", "relation": "imports_from"},
        {"source": "e", "target": "f", "relation": "inherits"},
        {"source": "f", "target": "e", "relation": "uses"},
        {"source": "g", "target": "h", "relation": "contains"},
        {"source": "h", "target": "g", "relation": "method"},
    ],
}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def _visualizer(tmp_path, data=MIXED):
    reader = GraphJsonReader(str(tmp_path))
    assert reader.load(str(_write(tmp_path / "g.json", data)))
    return GraphJsonVisualizer(reader)


def _guard(tmp_path):
    guard = MagicMock()
    guard.project_path = tmp_path
    return guard


# -- W2-4: cycle detection looks at dependency edges only ------------------------------------------------------

def test_default_dependency_relations():
    assert set(graph_json.DEPENDENCY_RELATIONS) == {"imports", "imports_from"}


def test_cycles_consider_dependency_relations_only(tmp_path):
    assert _visualizer(tmp_path).detect_cycles() == [["c", "d"]]


def test_relations_can_be_overridden(tmp_path):
    vis = _visualizer(tmp_path)
    assert vis.detect_cycles(relations=["calls"]) == [["a", "b"]]
    assert vis.detect_cycles(relations=["calls", "inherits", "uses"]) == [["a", "b"], ["e", "f"]]


def test_circular_mermaid_uses_the_same_relations(tmp_path):
    vis = _visualizer(tmp_path)
    default = vis.generate_circular_mermaid()
    assert "c ==> d" in default and "a ==> b" not in default
    calls = vis.generate_circular_mermaid(relations=["calls"])
    assert "a ==> b" in calls and "c ==> d" not in calls


def test_long_import_chain_and_large_cycle_are_iterative(tmp_path):
    n = 5000
    links = [{"source": f"n{i}", "target": f"n{i + 1}", "relation": "imports"} for i in range(n - 1)]
    links.append({"source": f"n{n - 1}", "target": "n0", "relation": "imports"})
    vis = _visualizer(tmp_path, {"nodes": [{"id": f"n{i}"} for i in range(n)], "links": links})
    cycles = vis.detect_cycles()
    assert len(cycles) == 1 and len(cycles[0]) == n


def test_statistics_report_directed_flag(tmp_path):
    assert _visualizer(tmp_path).reader.get_statistics()["directed"] is False
    directed = dict(MIXED, directed=True)
    assert _visualizer(tmp_path, directed).reader.get_statistics()["directed"] is True
    undeclared = {k: v for k, v in MIXED.items() if k != "directed"}
    assert _visualizer(tmp_path, undeclared).reader.get_statistics()["directed"] is None


def test_cycle_tool_defaults_and_override(tmp_path):
    _write(tmp_path / ".headrace" / "external-graph.json", MIXED)
    tool = GraphJsonCycleTool()
    default = tool.execute(_guard(tmp_path), {})
    assert default["total_cycles"] == 1 and default["cycles"] == [["c", "d"]]
    assert default["relations"] == ["imports", "imports_from"]
    assert default["directed"] is False
    custom = tool.execute(_guard(tmp_path), {"relations": ["uses", "inherits"]})
    assert custom["cycles"] == [["e", "f"]] and custom["relations"] == ["inherits", "uses"]


def test_cycle_tool_schema_declares_relations():
    props = GraphJsonCycleTool().get_schema()["inputSchema"]["properties"]
    assert props["relations"]["type"] == "array"
    assert props["relations"]["items"] == {"type": "string"}


# -- W2-5: tell a malformed file from a missing one -----------------------------------------------

@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '{"nodes": 5}', "[" * 100000 + "]" * 100000],
                         ids=["syntax", "top-level-array", "nodes-not-array", "deep-nesting"])
def test_reader_keeps_the_parse_error(tmp_path, content):
    path = _write(tmp_path / "bad.json", content)
    reader = GraphJsonReader(str(tmp_path))
    assert reader.load(str(path)) is False
    assert reader.last_error and reader.last_error_kind == "invalid"


def test_reader_reports_missing_file(tmp_path):
    reader = GraphJsonReader(str(tmp_path))
    assert reader.load() is False
    assert reader.last_error_kind == "not_found"
    (tmp_path / "dir.json").mkdir()
    assert reader.load("dir.json") is False and reader.last_error_kind == "not_found"


def test_reader_clears_error_after_success(tmp_path):
    reader = GraphJsonReader(str(tmp_path))
    reader.load("missing.json")
    assert reader.load(str(_write(tmp_path / "g.json", MIXED))) is True
    assert reader.last_error is None and reader.last_error_kind is None


def test_deep_nesting_is_a_value_error_for_every_caller(tmp_path):
    path = _write(tmp_path / "deep.json", "[" * 100000 + "]" * 100000)
    with pytest.raises(ValueError):
        read_node_link(path)


@pytest.mark.parametrize("tool_cls", [GraphJsonVisualizationTool, GraphJsonCycleTool, GraphJsonEdgeTypeTool])
def test_tools_distinguish_malformed_from_missing(tmp_path, tool_cls):
    tool = tool_cls()
    missing = tool.execute(_guard(tmp_path), {})
    assert missing["error"].startswith("graph.json does not exist: ")
    assert missing["path"] == ".headrace/external-graph.json"
    _write(tmp_path / ".headrace" / "external-graph.json", "{not json")
    malformed = tool.execute(_guard(tmp_path), {})
    assert malformed["error"].startswith("graph.json cannot be parsed: ")
    assert malformed["path"] == ".headrace/external-graph.json"
    _write(tmp_path / "deep.json", "[" * 100000 + "]" * 100000)
    deep = tool.execute(_guard(tmp_path), {"graph_json_path": "deep.json"})
    assert deep["error"].startswith("graph.json cannot be parsed: ") and deep["path"] == "deep.json"
    assert str(tmp_path) not in json.dumps(malformed, ensure_ascii=False)


# -- W2-6: titles and edge types cannot inject Mermaid statements ----------------------------------------

INJECTIONS = ["t\n    Z-->Q", "t\r\n    Z-->Q", "t\r    Z-->Q", "t     Z-->Q", "t\x0b\x0c\x85     Z-->Q"]


@pytest.mark.parametrize("title", INJECTIONS)
def test_safe_title_is_one_line(title):
    cleaned = graph_json.safe_title(title)
    assert cleaned.splitlines() == [cleaned]
    assert "Z-->Q" in cleaned


def test_safe_title_caps_length_and_coerces_non_strings():
    assert len(graph_json.safe_title("x" * 10000)) <= 200
    assert graph_json.safe_title(7) == "7"
    assert graph_json.safe_title("  Title  ") == "Title"


def _only_comment_holds(mermaid, payload="Z-->Q"):
    for line in mermaid.splitlines():
        if payload in line:
            assert line.lstrip().startswith("%%"), line


@pytest.mark.parametrize("title", INJECTIONS)
def test_graph_mermaid_titles_cannot_inject(tmp_path, title):
    vis = _visualizer(tmp_path)
    _only_comment_holds(vis.generate_mermaid(title=title))
    _only_comment_holds(vis.generate_circular_mermaid(title=title))
    _only_comment_holds(vis.generate_circular_mermaid(title=title, relations=["none"]))
    _only_comment_holds(vis.generate_edge_type_mermaid(title=title))


def test_edge_types_and_labels_cannot_inject(tmp_path):
    data = {"nodes": [{"id": "a", "label": "x\n    Z-->Q"}, {"id": "b"}],
            "links": [{"source": "a", "target": "b", "relation": "calls|\n    Z-->Q"}]}
    vis = _visualizer(tmp_path, data)
    for mermaid in (vis.generate_mermaid(), vis.generate_edge_type_mermaid()):
        assert not any(line.strip().startswith("Z-->Q") for line in mermaid.splitlines()), mermaid
    edge_lines = [text for text in vis.generate_mermaid().splitlines() if "-->|" in text]
    assert edge_lines and all(edge.count("|") == 2 for edge in edge_lines), edge_lines


def test_plain_mermaid_output_is_unchanged(tmp_path):
    reader = GraphJsonReader(".")
    reader.edges = [GraphEdge("a", "b", "imports_from")]
    mermaid = GraphJsonVisualizer(reader).generate_mermaid(title="Dependencies")
    assert "    %% Dependencies" in mermaid.splitlines()
    assert "    a -->|imports_from| b" in mermaid.splitlines()


def test_large_max_nodes_is_fast(tmp_path):
    n = 20000
    reader = GraphJsonReader(".")
    reader.edges = [GraphEdge(f"n{i}", f"n{i + 1}", "imports") for i in range(n)]
    mermaid = GraphJsonVisualizer(reader).generate_mermaid(max_nodes=10 ** 12)
    assert mermaid.count("-->") == n
