"""Round 4, K3:

- FB-16: guard.visualize('dep_graph') uses the Headrace instance's own language and its cached project_map (a project with an explicitly specified language is no longer treated as Python);
- FB-20: the two methods of the publicly exported CycleDetector are now iterative, so long chains of thousands of nodes no longer hit RecursionError, with results identical to the original recursive algorithm.
"""
import itertools
import random

import pytest

from headrace import CycleDetector, Headrace
from headrace.visualization import mermaid_id


# ---------- FB-16 ----------

def _js_project(root):
    (root / "src").mkdir()
    (root / "src" / "a.js").write_text("import { b } from './b';\n", encoding="utf-8")
    (root / "src" / "b.js").write_text("export const b = 1;\n", encoding="utf-8")
    return root


def test_dep_graph_uses_guard_language(tmp_path):
    guard = Headrace(str(_js_project(tmp_path)), language="javascript")
    assert {f["path"] for f in guard.project_map["files"]} == {"src/a.js", "src/b.js"}
    out = guard.visualize("dep_graph")
    edges = [line for line in out.splitlines() if "-->" in line]
    assert len(edges) == 1, out
    assert edges[0].strip().startswith(mermaid_id("src/a.js")) and edges[0].strip().endswith(mermaid_id("src/b.js"))


def test_dep_graph_uses_cached_project_map(tmp_path, monkeypatch):
    guard = Headrace(str(_js_project(tmp_path)), language="javascript")
    guard.project_map  # scan once first
    from headrace import scanner as scanner_module
    calls = []
    original = scanner_module.ProjectScanner.scan

    def counting(self, *args, **kwargs):
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(scanner_module.ProjectScanner, "scan", counting)
    out = guard.visualize("dep_graph")
    assert calls == [], "visualize('dep_graph') rescanned the project"
    assert mermaid_id("src/a.js") in out


# ---------- FB-20 ----------

def _reference_cycles(graph):
    """The original recursive algorithm (neighbors in sorted order), used as a reference"""
    cycles, visited, path = [], set(), []

    def dfs(node):
        if node in path:
            cycles.append(path[path.index(node):] + [node])
            return
        if node in visited:
            return
        visited.add(node)
        path.append(node)
        for neighbor in sorted(graph.get(node, set())):
            dfs(neighbor)
        path.pop()

    for node in graph:
        dfs(node)
    return cycles


def _reference_sccs(graph):
    """Strongly connected components (only those with more than one node), computed by brute force from reachability"""
    nodes = set(graph) | {t for targets in graph.values() for t in targets}
    reach = {}
    for node in nodes:
        seen, stack = set(), [node]
        while stack:
            for nxt in graph.get(stack.pop(), ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        reach[node] = seen
    sccs = set()
    for node in nodes:
        comp = frozenset([node] + [m for m in nodes if m in reach[node] and node in reach[m]])
        if len(comp) > 1:
            sccs.add(comp)
    return sccs


def _detector(edges):
    detector = CycleDetector()
    for source, target in edges:
        detector.add_edge(source, target)
    return detector


@pytest.mark.parametrize("n", [3000, 20000])
def test_long_ring_does_not_overflow(n):
    nodes = [f"n{i:05d}" for i in range(n)]
    detector = _detector(zip(nodes, nodes[1:] + nodes[:1]))
    cycles = detector.detect_cycles()
    assert len(cycles) == 1 and len(cycles[0]) == n + 1 and cycles[0][0] == cycles[0][-1]
    sccs = detector.get_strongly_connected_components()
    assert sccs == [set(nodes)]


def test_long_chain_without_cycle():
    nodes = [f"n{i:05d}" for i in range(20000)]
    detector = _detector(zip(nodes, nodes[1:]))
    assert detector.detect_cycles() == []
    assert detector.get_strongly_connected_components() == []


def test_cycle_format_is_unchanged():
    """Cycles keep the original format: the first node is repeated at the end"""
    cycles = _detector([("A", "B"), ("B", "C"), ("C", "A")]).detect_cycles()
    assert cycles == [["A", "B", "C", "A"]]


def test_self_loop():
    detector = _detector([("A", "A")])
    assert detector.detect_cycles() == [["A", "A"]]
    assert detector.get_strongly_connected_components() == []  # as before, only components with more than one node are returned


@pytest.mark.parametrize("seed", range(40))
def test_matches_recursive_algorithm_on_random_graphs(seed):
    rng = random.Random(seed)
    nodes = [f"v{i}" for i in range(rng.randint(1, 9))]
    edges = [(a, b) for a, b in itertools.product(nodes, nodes) if rng.random() < 0.25]
    detector = _detector(edges)
    graph = {k: set(v) for k, v in detector.graph.items()}
    assert detector.detect_cycles() == _reference_cycles(graph)
    assert {frozenset(c) for c in detector.get_strongly_connected_components()} == _reference_sccs(graph)
    for cycle in detector.detect_cycles():
        assert cycle[0] == cycle[-1]
        assert all(b in graph.get(a, ()) for a, b in zip(cycle, cycle[1:]))
