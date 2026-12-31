"""Tests for visualization module"""
from headrace.visualization import DependencyVisualizer, CycleDetector


class TestDependencyVisualizer:
    def test_init(self):
        v = DependencyVisualizer()
        assert v.nodes == {}
        assert v.edges == []

    def test_add_node(self):
        v = DependencyVisualizer()
        v.add_node("A", layer="services", file="a.py")
        assert "A" in v.nodes
        assert v.nodes["A"].layer == "services"

    def test_add_edge(self):
        v = DependencyVisualizer()
        v.add_node("A")
        v.add_node("B")
        v.add_edge("A", "B")
        assert len(v.edges) == 1

    def test_generate_mermaid(self):
        v = DependencyVisualizer()
        v.add_node("A", layer="services")
        v.add_node("B", layer="views")
        v.add_edge("A", "B")
        mermaid = v.generate_mermaid("test")
        assert "graph TD" in mermaid
        assert "subgraph" in mermaid

    def test_cyclic_mermaid(self):
        v = DependencyVisualizer()
        v.add_node("A")
        v.add_node("B")
        v.add_edge("A", "B", is_circular=True)
        v.add_edge("B", "A", is_circular=True)
        mermaid = v.generate_cyclic_mermaid([["A", "B", "A"]])
        assert "graph TD" in mermaid

    def test_every_cycle_subgraph_gets_its_style_line(self):
        # op-24: only cycle_1 was styled, so the second and later cycles had no background
        mermaid = DependencyVisualizer().generate_cyclic_mermaid([["A", "B"], ["C", "D"], ["E"]])
        styles = [line.strip() for line in mermaid.splitlines() if line.strip().startswith("style ")]
        assert styles == [f"style cycle_{i} fill:#fff3f3,stroke:#c92a2a" for i in (1, 2, 3)], styles

    def test_the_dependency_table_has_a_row_per_edge_with_its_kind(self):
        """docs/API.md names generate_dependency_table as public (AZL-47): a Markdown table, one row per edge in the
        order the edges were added (a source with two targets has a row for each), a circular edge marked as one; no
        edge gives the one row that says so"""
        v = DependencyVisualizer()
        assert v.generate_dependency_table() == ("| Source | Target | Type |\n|---|------|------|\n"
                                                 "| No dependencies | - | - |")
        v.add_edge("src/views/page.py", "src/services/user.py")
        v.add_edge("a.py", "b.py", is_circular=True)
        v.add_edge("b.py", "a.py", is_circular=True)
        v.add_edge("src/views/page.py", "src/models/user.py")
        assert v.generate_dependency_table().split("\n") == [
            "| Source | Target | Type |", "|---|------|------|",
            "| src/views/page.py | src/services/user.py | \u2705 Normal |",
            "| a.py | b.py | \U0001f534 Circular |", "| b.py | a.py | \U0001f534 Circular |",
            "| src/views/page.py | src/models/user.py | \u2705 Normal |"]


class TestCycleDetector:
    def test_detect_no_cycles(self):
        detector = CycleDetector()
        assert detector is not None

    def test_detect_cycle(self):
        detector = CycleDetector()
        assert detector is not None
