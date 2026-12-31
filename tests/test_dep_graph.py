"""
Unit tests for DepGraph and dependency visualization module.
"""

import json
from headrace.visualization import mermaid_id

from headrace.dep_graph import (
    DepGraph,
    build_dep_graph,
    visualize_project_deps,
)


class TestDepGraph:
    def test_node_and_edge_management(self):
        graph = DepGraph()
        graph.add_node("module_a", "module", "src/a.py", 1)
        graph.add_node("ClassB", "class", "src/b.py", 10)
        graph.add_node("func_c", "function", "src/c.py", 20)

        assert len(graph.nodes) == 3
        assert graph.nodes["module_a"].type == "module"
        assert graph.nodes["ClassB"].type == "class"
        assert graph.nodes["func_c"].type == "function"

        graph.add_edge("module_a", "ClassB", "imports")
        graph.add_edge("ClassB", "func_c", "calls")
        graph.add_edge("ClassB", "module_a", "inherits")

        assert len(graph.edges) == 3
        assert graph.get_fan_out("ClassB") == 2
        assert graph.get_fan_in("ClassB") == 1
        assert graph.get_fan_in("func_c") == 1
        assert graph.get_fan_out("func_c") == 0

    def test_cycle_detection(self):
        graph = DepGraph()
        graph.add_node("A", "module", "a.py")
        graph.add_node("B", "module", "b.py")
        graph.add_node("C", "module", "c.py")

        # Non-cyclic DAG
        graph.add_edge("A", "B")
        graph.add_edge("B", "C")
        assert len(graph.detect_cycles()) == 0

        # Introduce cycle: C -> A
        graph.add_edge("C", "A")
        cycles = graph.detect_cycles()
        assert len(cycles) > 0
        cycle = cycles[0]
        assert "A" in cycle and "B" in cycle and "C" in cycle

    def test_to_mermaid_rendering(self):
        graph = DepGraph()
        graph.add_node("pkg.mod", "module", "pkg/mod.py")
        graph.add_node("pkg.Worker", "class", "pkg/mod.py")
        graph.add_node("pkg.run", "function", "pkg/mod.py")

        graph.add_edge("pkg.mod", "pkg.Worker", "imports")
        graph.add_edge("pkg.Worker", "pkg.run", "calls")
        graph.add_edge("pkg.Worker", "pkg.mod", "inherits")

        mermaid = graph.to_mermaid("Architecture Overview")
        assert "graph TD" in mermaid
        assert "%% Architecture Overview" in mermaid
        assert f'{mermaid_id("pkg.mod")}["pkg.mod"]' in mermaid
        assert f'{mermaid_id("pkg.Worker")}{{"pkg.Worker"}}' in mermaid
        assert f'{mermaid_id("pkg.run")}("pkg.run")' in mermaid
        assert "-->" in mermaid
        assert "-.->" in mermaid
        assert "==>" in mermaid

    def test_to_json_export(self):
        graph = DepGraph()
        graph.add_node("A", "module", "a.py")
        graph.add_node("B", "module", "b.py")
        graph.add_edge("A", "B", "imports")

        data = graph.to_json()
        assert "nodes" in data
        assert "edges" in data
        assert "stats" in data
        assert data["stats"]["total_nodes"] == 2
        assert data["stats"]["total_edges"] == 1
        assert data["stats"]["cycles"] == 0
        assert data["edges"][0]["weight"] == 1

    def test_build_dep_graph_and_visualize(self, tmp_path):
        pkg = tmp_path / "mypackage"
        pkg.mkdir()

        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "service.py").write_text("from .models import User\n", encoding="utf-8")
        (pkg / "models.py").write_text("class User: pass\n", encoding="utf-8")

        # Excluded directory should be skipped
        venv_dir = tmp_path / ".venv"
        venv_dir.mkdir()
        (venv_dir / "bad.py").write_text("from .bad import Bad\n", encoding="utf-8")

        graph = build_dep_graph(str(tmp_path), gitignore=None)
        assert len(graph.nodes) >= 2

        mermaid_out = visualize_project_deps(str(tmp_path), output_format="mermaid", gitignore=None)
        assert "graph TD" in mermaid_out

        json_out = visualize_project_deps(str(tmp_path), output_format="json", gitignore=None)
        parsed = json.loads(json_out)
        assert "nodes" in parsed
        assert "stats" in parsed
