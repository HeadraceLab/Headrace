"""Dependency graph dep_graph (review round 2, W4-10): built from scan results, ImportResolver and find_cycles.

Edges point to project files (no longer bare module names), both absolute and relative imports count, and real
cycles are detected; the JSON output lists nodes, edges and cycles.
"""
import json

import pytest
from headrace.visualization import mermaid_id

from headrace.dep_graph import DepGraph, build_dep_graph, visualize_project_deps


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def cyclic(tmp_path):
    write(tmp_path / "pkg" / "__init__.py", "import pkg.a\n")
    write(tmp_path / "pkg" / "a.py", "from .b import g\n\ndef f():\n    return g()\n")
    write(tmp_path / "pkg" / "b.py", "from .a import f\n\ndef g():\n    return 1\n")
    return tmp_path


def _edges(graph):
    return {(e.source, e.target) for e in graph.edges}


def test_edges_point_to_project_files_and_cycles_are_found(cyclic):
    graph = build_dep_graph(str(cyclic), gitignore=None)
    assert set(graph.nodes) == {"pkg/__init__.py", "pkg/a.py", "pkg/b.py"}
    assert _edges(graph) == {("pkg/__init__.py", "pkg/a.py"), ("pkg/a.py", "pkg/b.py"), ("pkg/b.py", "pkg/a.py")}
    assert graph.detect_cycles() == [["pkg/a.py", "pkg/b.py"]]


def test_json_output_lists_nodes_edges_and_cycles(cyclic):
    data = json.loads(visualize_project_deps(str(cyclic), output_format="json", gitignore=None))
    assert sorted(n["id"] for n in data["nodes"]) == ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
    assert {(e["source"], e["target"]) for e in data["edges"]} == {
        ("pkg/__init__.py", "pkg/a.py"), ("pkg/a.py", "pkg/b.py"), ("pkg/b.py", "pkg/a.py")}
    assert data["cycles"] == [["pkg/a.py", "pkg/b.py"]]
    assert data["stats"] == {"total_nodes": 3, "total_edges": 3, "cycles": 1}


def test_mermaid_output_has_file_edges(cyclic):
    text = visualize_project_deps(str(cyclic), gitignore=None)
    a, b, init = (mermaid_id(p) for p in ("pkg/a.py", "pkg/b.py", "pkg/__init__.py"))
    assert f"{a} --> {b}" in text
    assert f"{b} --> {a}" in text
    assert f"{init} --> {a}" in text


def test_absolute_imports_count_and_external_modules_are_not_nodes(tmp_path):
    write(tmp_path / "app" / "__init__.py", "")
    write(tmp_path / "app" / "main.py", "import os\nimport app.service\nfrom app.models import User\nimport requests\n")
    write(tmp_path / "app" / "service.py", "from app import models\nfrom app.models import User, Group\n")
    write(tmp_path / "app" / "models.py", "class User:\n    pass\n\nclass Group:\n    pass\n")
    graph = build_dep_graph(str(tmp_path), gitignore=None)
    # from app import models is an import of the module app/models.py, not of app/__init__.py
    assert _edges(graph) == {("app/main.py", "app/service.py"), ("app/main.py", "app/models.py"),
                             ("app/service.py", "app/models.py")}
    assert set(graph.nodes) == {"app/__init__.py", "app/main.py", "app/service.py", "app/models.py"}
    assert graph.detect_cycles() == []


def test_excluded_directories_are_not_scanned(tmp_path):
    write(tmp_path / "pkg" / "a.py", "from . import b\n")
    write(tmp_path / "pkg" / "b.py", "x = 1\n")
    write(tmp_path / ".venv" / "lib" / "bad.py", "from . import bad\n")
    write(tmp_path / ".tox" / "py" / "x.py", "import y\n")
    write(tmp_path / "myenv" / "pyvenv.cfg", "home = /usr/bin\n")
    write(tmp_path / "myenv" / "lib" / "site.py", "import os\n")
    assert set(build_dep_graph(str(tmp_path), gitignore=None).nodes) == {"pkg/a.py", "pkg/b.py"}


def test_javascript_project(tmp_path):
    write(tmp_path / "package.json", "{}")
    write(tmp_path / "src" / "app.js", "import { util } from './lib/util';\nconst x = require('./lib');\nimport React from 'react';\n")
    write(tmp_path / "src" / "lib" / "util.js", "export function util() {}\n")
    write(tmp_path / "src" / "lib" / "index.js", "export * from './util';\n")
    graph = build_dep_graph(str(tmp_path), gitignore=None)
    assert _edges(graph) == {("src/app.js", "src/lib/util.js"), ("src/app.js", "src/lib/index.js"),
                             ("src/lib/index.js", "src/lib/util.js")}


def test_uses_given_project_map_without_rescanning(tmp_path):
    project_map = {
        "files": [{"path": "x/a.py"}, {"path": "x/b.py"}],
        "imports": {"x/a.py": ["x.b", "x.b"], "x/b.py": [".a"]},
    }
    graph = build_dep_graph(str(tmp_path), project_map=project_map, gitignore=None)
    assert _edges(graph) == {("x/a.py", "x/b.py"), ("x/b.py", "x/a.py")}
    assert [e.weight for e in graph.edges if e.source == "x/a.py"] == [2]  # the same target imported twice
    assert graph.detect_cycles() == [["x/a.py", "x/b.py"]]
    data = json.loads(visualize_project_deps(str(tmp_path), output_format="json", project_map=project_map, gitignore=None))
    assert data["cycles"] == [["x/a.py", "x/b.py"]]


def test_long_cycle_does_not_hit_recursion_limit():
    graph = DepGraph()
    n = 5000
    for i in range(n):
        graph.add_node(f"m{i:05}.py", "module", f"m{i:05}.py")
    for i in range(n):
        graph.add_edge(f"m{i:05}.py", f"m{(i + 1) % n:05}.py")
    cycles = graph.detect_cycles()
    assert len(cycles) == 1 and len(cycles[0]) == n and cycles[0][0] == "m00000.py"


def test_mermaid_ids_do_not_collide():
    graph = DepGraph()
    for name in ("src/a_b.py", "src/a/b.py", "src/a-b.py"):
        graph.add_node(name, "module", name)
    graph.add_edge("src/a_b.py", "src/a/b.py")
    graph.add_edge("src/a/b.py", "src/a-b.py")
    text = graph.to_mermaid()
    node_lines = [line.strip() for line in text.splitlines() if line.strip().endswith('.py"]')]
    ids = [line.split("[", 1)[0] for line in node_lines]
    assert len(ids) == 3 and len(set(ids)) == 3, node_lines
    edge_lines = [line.strip() for line in text.splitlines() if "-->" in line]
    assert edge_lines == [f"{ids[0]} --> {ids[1]}", f"{ids[1]} --> {ids[2]}"]
