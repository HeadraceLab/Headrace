"""No module of the package imports, at import time, a module that imports it back: the top-level import graph of
src/headrace is acyclic. Top level means every import that runs when the module is loaded (module-level try, if and
with blocks and class bodies included); imports inside functions run later and may close a loop on purpose, so they
are not edges. The detector is proven on a synthetic three-module cycle written to a temporary package."""
from pathlib import Path

from _split import import_graph

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"


def find_cycle(graph: dict) -> list:
    """One cycle of the graph as [m1, m2, ..., m1], or [] when the graph is acyclic (iterative depth-first search)"""
    done, on_path = set(), {}
    for start in sorted(graph):
        if start in done:
            continue
        stack = [(start, iter(sorted(graph.get(start, ()))))]
        on_path[start] = 0
        while stack:
            node, edges = stack[-1]
            target = next(edges, None)
            if target is None:
                stack.pop()
                del on_path[node]
                done.add(node)
            elif target in on_path:
                return [entry[0] for entry in stack[on_path[target]:]] + [target]
            elif target not in done:
                on_path[target] = len(stack)
                stack.append((target, iter(sorted(graph.get(target, ())))))
    return []


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_top_level_import_graph_of_headrace_is_acyclic():
    cycle = find_cycle(import_graph(PACKAGE))
    assert cycle == [], "import cycle at import time: " + " -> ".join(cycle)


def test_the_graph_holds_the_known_edges():
    graph = import_graph(PACKAGE)
    assert "source_walk" in graph["utils"] and "globs" in graph["gitignore"] and "base" not in graph
    assert "utils" in graph["checkers/base"] and graph["globs"] == set()


def test_the_detector_finds_a_three_module_cycle(tmp_path):
    package = _write(tmp_path / "pkg", {
        "__init__.py": "",
        "a.py": "from . import b\n",
        "b.py": "from pkg.c import VALUE\n",
        "c.py": "try:\n    from .a import NAME\nexcept ImportError:\n    NAME = None\nVALUE = 1\n",
    })
    graph = import_graph(package)
    assert graph["a"] == {"b"} and graph["b"] == {"c"} and graph["c"] == {"a"}
    assert find_cycle(graph) == ["a", "b", "c", "a"]


def test_imports_inside_functions_are_not_edges(tmp_path):
    package = _write(tmp_path / "pkg", {
        "__init__.py": "",
        "a.py": "from . import b\n",
        "b.py": "def late():\n    from . import a\n    return a\n",
    })
    graph = import_graph(package)
    assert graph["b"] == set() and find_cycle(graph) == []


def test_imports_in_class_bodies_and_subpackages_are_edges(tmp_path):
    package = _write(tmp_path / "pkg", {
        "__init__.py": "",
        "top.py": "import pkg.sub.leaf\n",
        "sub/__init__.py": "",
        "sub/leaf.py": "class Holder:\n    from .. import top\n",
    })
    graph = import_graph(package)
    assert graph["top"] == {"sub/leaf"} and graph["sub/leaf"] == {"top"}
    assert find_cycle(graph) == ["sub/leaf", "top", "sub/leaf"]
