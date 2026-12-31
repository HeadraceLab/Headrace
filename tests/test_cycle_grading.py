"""The grading of cycles (feature wish W18, reduced; rulings R5-R7 of 2026-11-20): each cycle suggestion of
suggest_refactoring carries length (the files or layers of the cycle shown) and group_size (those of the strongly
connected group it was taken from, after the exceptions of a family); its sentence names a group larger than the
cycle; the MCP tool lists the cycles worst first, by group_size, then length (both descending; ruling RW12),
then as found, and analyze_architecture's issues follow that order. The search (find_cycles) keeps its results and its order; dependency_report and visualize_cycles
keep theirs.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from _size_limits import over
from headrace import Headrace
from headrace.cycle_search import find_cycles, find_cycles_with_sizes, group_sizes
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import AnalyzeArchitectureTool
from headrace.tools.visualization_tools import CycleVisualizationTool, DependencyReportTool

# Groups of files that import each other (no layer: none of the default layer directories):
#   aa/r <-> aa/s            cycle 2, group 2
#   ring/x -> y -> z -> x    cycle 3, group 3
#   bw/e <-> f, f <-> bw/g   cycle 2 (e, f), group 3
#   pkg/a <-> b, b -> c -> d -> b   cycle 2 (a, b), group 4
#   two/p <-> two/q          cycle 2, group 2
FILES = {
    "pyproject.toml": "",
    "aa/r.py": "from aa.s import fs\n\n\ndef fr():\n    return fs\n",
    "aa/s.py": "from aa.r import fr\n\n\ndef fs():\n    return fr\n",
    "ring/x.py": "from ring.y import fy\n\n\ndef fx():\n    return fy\n",
    "ring/y.py": "from ring.z import fz\n\n\ndef fy():\n    return fz\n",
    "ring/z.py": "from ring.x import fx\n\n\ndef fz():\n    return fx\n",
    "bw/e.py": "from bw.f import ff\n\n\ndef fe():\n    return ff\n",
    "bw/f.py": "from bw.e import fe\nfrom bw.g import fg\n\n\ndef ff():\n    return fe, fg\n",
    "bw/g.py": "from bw.f import ff\n\n\ndef fg():\n    return ff\n",
    "pkg/a.py": "from pkg.b import fb\n\n\ndef fa():\n    return fb\n",
    "pkg/b.py": "from pkg.a import fa\nfrom pkg.c import fc\n\n\ndef fb():\n    return fa, fc\n",
    "pkg/c.py": "from pkg.d import fd\n\n\ndef fc():\n    return fd\n",
    "pkg/d.py": "from pkg.b import fb\n\n\ndef fd():\n    return fb\n",
    "two/p.py": "from two.q import fq\n\n\ndef fp():\n    return fq\n",
    "two/q.py": "from two.p import fp\n\n\ndef fq():\n    return fp\n",
}

# Three default layers in one group (views <-> services <-> repositories): the layer cycle through repositories is
# two layers long, its group three
LAYERS = {
    "pyproject.toml": "",
    "src/views/v.py": "from src.services.s import fs\n\n\ndef fv():\n    return fs\n",
    "src/services/s.py": ("from src.views.v import fv\nfrom src.repositories.r import fr\n\n\n"
                          "def fs():\n    return fv, fr\n"),
    "src/repositories/r.py": "from src.services.s import fs\n\n\ndef fr():\n    return fs\n",
}

FOUND = [["aa/r.py", "aa/s.py"], ["bw/e.py", "bw/f.py"], ["pkg/a.py", "pkg/b.py"],
         ["ring/x.py", "ring/y.py", "ring/z.py"], ["two/p.py", "two/q.py"]]
# Worst first (ruling RW12): group_size descending, then length descending, then as found
GRADED = [["pkg/a.py", "pkg/b.py"], ["ring/x.py", "ring/y.py", "ring/z.py"], ["bw/e.py", "bw/f.py"],
          ["aa/r.py", "aa/s.py"], ["two/p.py", "two/q.py"]]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _cycles(suggestions):
    return [item for item in suggestions if item.get("type") == "circular_dependency"]


# The search and its sibling


EDGES = [("b", "a"), ("a", "b"), ("b", "c"), ("c", "d"), ("d", "b"), ("x", "y"), ("y", "x"), ("s", "s"),
         ("k", "l"), ("l", "m"), ("m", "k")]


def test_the_sibling_gives_the_cycles_of_find_cycles_in_their_order_with_the_group_sizes():
    """Mutant: the size of the cycle given in place of the size of its group"""
    assert find_cycles_with_sizes(EDGES) == [(["a", "b"], 4), (["k", "l", "m"], 3), (["s"], 1), (["x", "y"], 2)]
    assert [cycle for cycle, _ in find_cycles_with_sizes(EDGES)] == find_cycles(EDGES)


def test_find_cycles_keeps_its_results_and_order():
    """Mutant: find_cycles sorted by length first"""
    assert find_cycles(EDGES) == [["a", "b"], ["k", "l", "m"], ["s"], ["x", "y"]]


def test_group_sizes_gives_each_node_of_a_cycle_group_its_size():
    """Mutant: the nodes of a self-loop left out"""
    assert group_sizes(EDGES) == {"a": 4, "b": 4, "c": 4, "d": 4, "k": 3, "l": 3, "m": 3, "s": 1, "x": 2, "y": 2}
    assert group_sizes([("a", "b")]) == {}


# The suggestions (Python API)


@pytest.fixture
def guard(tmp_path) -> Headrace:
    return Headrace(str(_write(tmp_path / "proj", FILES)))


def test_each_cycle_suggestion_carries_length_and_group_size(guard):
    """Mutant: group_size set to the length"""
    cycles = _cycles(guard.suggest_refactoring())
    assert [(item["cycle"], item["length"], item["group_size"]) for item in cycles] == [
        (FOUND[0], 2, 2), (FOUND[1], 2, 3), (FOUND[2], 2, 4), (FOUND[3], 3, 3), (FOUND[4], 2, 2)]
    assert list(cycles[0]) == ["type", "kind", "cycle", "length", "group_size", "suggestion"]


def test_the_python_api_keeps_the_order_found(guard):
    """Mutant: the cycles of the Python API graded (the report's order would change)"""
    assert [item["cycle"] for item in _cycles(guard.suggest_refactoring())] == FOUND


def test_the_sentence_names_a_group_larger_than_the_cycle(guard):
    """Mutant: the clause added to every sentence, or with the length in place of the group size"""
    by_cycle = {tuple(item["cycle"]): item["suggestion"] for item in _cycles(guard.suggest_refactoring())}
    assert by_cycle[tuple(FOUND[2])] == ("file-level circular dependency detected: pkg/a.py -> pkg/b.py -> pkg/a.py "
                                         "(one cycle of a group of 4 files that depend on each other)")
    assert by_cycle[tuple(FOUND[1])].endswith("(one cycle of a group of 3 files that depend on each other)")
    assert by_cycle[tuple(FOUND[3])] == ("file-level circular dependency detected: ring/x.py -> ring/y.py -> ring/z.py "
                                         "-> ring/x.py")
    assert by_cycle[tuple(FOUND[0])] == "file-level circular dependency detected: aa/r.py -> aa/s.py -> aa/r.py"


def test_a_layer_cycle_names_its_group_of_layers(tmp_path):
    """Mutant: the layer clause says files"""
    guard = Headrace(str(_write(tmp_path / "proj", LAYERS)))
    layer = [item for item in _cycles(guard.suggest_refactoring()) if item["kind"] == "layer"]
    assert [(item["cycle"], item["length"], item["group_size"]) for item in layer] == [
        (["repositories", "services"], 2, 3)]
    assert layer[0]["suggestion"] == ("layer-level circular dependency detected: repositories -> services -> "
                                      "repositories (one cycle of a group of 3 layers that depend on each other)")


# The order of the MCP tools


def test_the_tool_lists_the_cycles_by_group_size_then_length_then_as_found(guard):
    """Mutants: the tool's cycles in the order found; graded smallest group first (the order before RW12)"""
    result = SuggestRefactoringTool().execute(guard, {"limit": 0})
    assert [item["cycle"] for item in _cycles(result["suggestions"])] == GRADED
    assert all(item["type"] == "circular_dependency" for item in result["suggestions"][:len(GRADED)])


def test_the_length_orders_cycles_of_groups_of_one_size(guard):
    """Mutant: the key without length (bw/e's cycle of two, found first, would stay before ring/x's cycle of three,
    both of groups of three)"""
    shown = [item["cycle"] for item in _cycles(SuggestRefactoringTool().execute(guard, {})["suggestions"])]
    assert shown.index(["ring/x.py", "ring/y.py", "ring/z.py"]) < shown.index(["bw/e.py", "bw/f.py"])


def test_the_cycles_still_come_before_the_size_suggestions(tmp_path):
    """Mutant: the cycles sorted after the size suggestions"""
    files = dict(FILES)
    files["big.py"] = "".join(f"x{n} = {n}\n" for n in range(over("python")))  # design A
    guard = Headrace(str(_write(tmp_path / "proj", files)))
    types = [item["type"] for item in SuggestRefactoringTool().execute(guard, {"limit": 0})["suggestions"]]
    assert types == ["circular_dependency"] * len(GRADED) + ["large_file"]


def test_analyze_architecture_issues_follow_the_order_of_suggest_refactoring(tmp_path):
    """Mutant: the issues taken from the Python API's order (the size suggestion first, the cycles as found)"""
    files = dict(FILES)
    files["big.py"] = "".join(f"x{n} = {n}\n" for n in range(over("python")))  # design A
    guard = Headrace(str(_write(tmp_path / "proj", files)))
    tool = [item["suggestion"] for item in SuggestRefactoringTool().execute(guard, {"limit": 0})["suggestions"]]
    issues = AnalyzeArchitectureTool().execute(guard, {})["issues"]
    assert issues == tool[:5]
    assert AnalyzeArchitectureTool().execute(guard, {})["issues_count"] == len(tool)


def test_dependency_report_and_visualize_cycles_keep_their_order_and_shape(guard):
    """Mutant: the cycles of dependency_report graded or carrying the new fields"""
    assert DependencyReportTool().execute(guard, {"detail": "summary"})["cycles"] == FOUND
    assert CycleVisualizationTool().execute(guard, {})["cycles"] == FOUND
    assert guard.get_dependency_report(diagrams=())["file_cycles"] == FOUND


# The exceptions of a family


def test_the_group_is_taken_after_the_rust_exceptions(guard, monkeypatch):
    """An edge the Rust rules leave out leaves the group as well (here pkg/c -> pkg/d is made such an edge: the group
    of pkg/a's cycle is a, b, and nothing else closes c -> d -> b). Mutant: the group sizes taken over every edge"""
    import headrace.rust_cycles as rust_cycles
    monkeypatch.setattr(rust_cycles, "ancestor_edges", lambda edges, *rest: {("pkg/c.py", "pkg/d.py")} & set(edges))
    cycles = {tuple(item["cycle"]): item for item in _cycles(guard.suggest_refactoring())}
    assert cycles[("pkg/a.py", "pkg/b.py")]["group_size"] == 2


def test_a_cycle_found_in_place_of_an_exclusive_pair_has_the_size_of_its_group(tmp_path, monkeypatch):
    """When the shortest cycle of a group is an exclusive C++ pair, the cycle found in its place belongs to the same
    group (pkg/a <-> pkg/b made a pair: the cycle reported is pkg/b -> pkg/c -> pkg/d, of the group of four).
    Mutant: the replacement cycle given its own length as its group size"""
    import headrace.cpp_projects as cpp_projects
    monkeypatch.setattr(cpp_projects, "exclusive_include_pairs",
                        lambda *args: {("pkg/a.py", "pkg/b.py"), ("pkg/b.py", "pkg/a.py")})
    guard = Headrace(str(_write(tmp_path / "proj", FILES)))
    cycles = {tuple(item["cycle"]): item for item in _cycles(guard.suggest_refactoring())}
    assert ("pkg/a.py", "pkg/b.py") not in cycles
    assert cycles[("pkg/b.py", "pkg/c.py", "pkg/d.py")]["group_size"] == 4
    assert cycles[("pkg/b.py", "pkg/c.py", "pkg/d.py")]["length"] == 3
