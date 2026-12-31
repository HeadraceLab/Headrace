"""K6 line A, row C10-18 (design-k6-bounded-notes-20261222.v2, section 2.3; test 3): GraphJsonVisualizer.generate_mermaid
(the MCP graph_json_visualize) draws an edge between kept nodes once per source, target and shown label, and when it
dropped repeats one comment line says how many, so nothing is cut in silence; an edge type is shown through
visible.cut_shown at graph_json.LABEL_CHARS (30) characters. A graph.json with no repeats and short types gives today's
text byte for byte."""
from headrace import graph_json
from headrace.graph_json import GraphEdge, GraphJsonReader, GraphJsonVisualizer, GraphNode


def _visualizer(tmp_path, links):
    reader = GraphJsonReader(str(tmp_path))
    names = dict.fromkeys(name for source, target, _ in links for name in (source, target))
    reader.nodes = {name: GraphNode(id=name, label=f"src/{name}.py") for name in names}
    reader.edges = [GraphEdge(source=source, target=target, edge_type=kind) for source, target, kind in links]
    return GraphJsonVisualizer(reader)


def _edge_lines(text):
    return [line for line in text.splitlines() if "-->" in line]


def test_a_link_repeated_ten_thousand_times_is_one_edge_line_and_one_comment_with_the_count(tmp_path):
    text = _visualizer(tmp_path, [("a", "b", "imports")] * 10_000).generate_mermaid()
    assert _edge_lines(text) == ["    a -->|imports| b"]
    assert "    %% 9999 repeated links drawn once" in text.splitlines()


def test_one_repeat_is_counted_in_the_singular(tmp_path):
    text = _visualizer(tmp_path, [("a", "b", "imports")] * 2).generate_mermaid()
    assert "    %% 1 repeated link drawn once" in text.splitlines()


def test_an_edge_type_of_ten_thousand_characters_gives_a_label_of_at_most_thirty(tmp_path):
    text = _visualizer(tmp_path, [("a", "b", "x" * 10_000)]).generate_mermaid()
    (line,) = _edge_lines(text)
    label = line.split("|")[1]
    assert getattr(graph_json, "LABEL_CHARS", None) == 30
    assert label == "x" * 27 + "..."
    assert len(text) < 1000


def test_two_long_types_that_differ_after_the_cut_are_drawn_once_and_counted(tmp_path):
    links = [("a", "b", "y" * 40 + "1"), ("a", "b", "y" * 40 + "2")]
    text = _visualizer(tmp_path, links).generate_mermaid()
    assert len(_edge_lines(text)) == 1
    assert "    %% 1 repeated link drawn once" in text.splitlines()


def test_two_types_between_one_pair_are_two_lines_and_no_comment(tmp_path):
    text = _visualizer(tmp_path, [("a", "b", "imports"), ("a", "b", "uses")]).generate_mermaid()
    assert _edge_lines(text) == ["    a -->|imports| b", "    a -->|uses| b"]
    assert "repeated" not in text


def test_a_graph_with_no_repeats_and_short_types_gives_today_s_text_byte_for_byte(tmp_path):
    links = [("a", "b", "imports"), ("b", "c", "uses"), ("c", "a", "")]
    text = _visualizer(tmp_path, links).generate_mermaid(title="Deps")
    assert text == "\n".join([
        "```mermaid", "graph TD", "    %% Deps", "",
        "    %% Nodes",
        '    a["src/a.py"]', '    b["src/b.py"]', '    c["src/c.py"]',
        "", "    %% Dependencies",
        "    a -->|imports| b", "    b -->|uses| c", "    c --> a",
        "```"])
