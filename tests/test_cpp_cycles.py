"""C++ dependencies between files (design 2.5, D14, R20, P10): the includes of each C++ file resolve through the
project index (test_cpp_resolution.py) to the scanned files they name. File-level cycles, dependency_report,
visualize --type cycles, the dependency graph and the graph.json imports links follow those edges: two headers
including each other are a cycle, a -inl.h or .ipp part including its own header back is a cycle, and #include
"a.cpp" is an ordinary edge; an edge pair whose two includes carry exclusive gates (cpp_symbols.cpp_gates_exclusive:
spdlog's #ifdef SPDLOG_HEADER_ONLY forward include against the #ifndef SPDLOG_HEADER_ONLY back-include) forms no
cycle. graph.json links every include that resolves to its file (a vendored one too) and keeps the string of every
include that resolves to nothing, with its prefix. An edit of a CMakeLists.txt or of the compilation database alone
rebuilds the scan results (the manifest signature)."""
import json
import os
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.sync import SyncManager

HEADER, PART, SOURCE = "include/app/logger.h", "include/app/logger-inl.h", "src/logger.cpp"

# spdlog's shape: the header includes its part only in header-only mode, the part includes the header back only
# when it is compiled on its own
GATED = {
    "CMakeLists.txt": "project(app CXX)\n",
    HEADER: ("#pragma once\nnamespace app {\nclass logger {\npublic:\n    void log();\n};\n}\n"
             '#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n#endif\n'),
    PART: ("#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n"
           "namespace app {\ninline void logger::log() {}\n}\n"),
    SOURCE: '#include <app/logger.h>\n#include <vector>\n#include "config.h"\n#include "third_party/fmt/core.h"\n',
    "third_party/fmt/core.h": "#pragma once\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="cpp")


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- file edges and cycles ----------

def test_includes_are_file_edges(tmp_path):
    guard = _guard(tmp_path, GATED)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == sorted([
        (HEADER, PART), (PART, HEADER), (SOURCE, HEADER), (SOURCE, "third_party/fmt/core.h")])


def test_an_exclusively_gated_part_and_its_header_form_no_cycle(tmp_path):
    """R20, spdlog's 22 gated back-includes (mutant: the gates not read, the pair is a cycle)"""
    guard = _guard(tmp_path, GATED)
    assert guard.get_dependency_report()["file_cycles"] == []
    assert build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None).to_json()["cycles"] == []


@pytest.mark.parametrize("forward, back", [("#ifdef APP_HEADER_ONLY", "#ifndef APP_HEADER_ONLY"),
                                           ("#ifdef _WIN32", "#if defined(__linux__)")])
def test_a_guarded_header_and_its_gated_part_form_no_cycle(tmp_path, forward, back):
    """Addendum 6 item 7, spdlog's spdlog.h: the forward include sits inside the header's include guard, the
    back-include inside the part's own guard or none; a guard is no gate, so the gates compare at the same depth
    (platform atoms, rule (c), are compared there only). Mutant: the guard kept as a frame makes the platform pair a
    cycle"""
    header = ("#ifndef APP_LOGGER_H\n#define APP_LOGGER_H\nnamespace app {\nclass logger {\npublic:\n"
              f"    void log();\n}};\n}}\n{forward}\n#include \"logger-inl.h\"\n#endif\n#endif\n")
    part = (f"{back}\n#include <app/logger.h>\n#endif\nnamespace app {{\ninline void logger::log() {{}}\n}}\n")
    guard = _guard(tmp_path, {**GATED, HEADER: header, PART: part})
    assert {(HEADER, PART), (PART, HEADER)} <= set(guard._checker.file_import_edges(guard.project_map))
    assert guard.get_dependency_report()["file_cycles"] == []
    assert build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None).to_json()["cycles"] == []


def test_an_outer_if_around_one_gate_keeps_the_pair_exclusive(tmp_path):
    """Any frame of one stack against any frame of the other (rule (b)), whatever the other frames"""
    header = GATED[HEADER].replace("#ifdef APP_HEADER_ONLY\n", "#if APP_FEATURE\n#ifdef APP_HEADER_ONLY\n") + "#endif\n"
    guard = _guard(tmp_path, {**GATED, HEADER: header})
    assert guard.get_dependency_report()["file_cycles"] == []


def test_a_part_including_its_header_back_without_exclusive_gates_is_a_cycle(tmp_path):
    """The one ungated spdlog shape (mutant: every part back-include dropped)"""
    files = {**GATED, PART: "#pragma once\n#include <app/logger.h>\nnamespace app {}\n"}
    guard = _guard(tmp_path, files)
    assert guard.get_dependency_report()["file_cycles"] == [[PART, HEADER]]
    files = {**GATED, PART: "#pragma once\n#ifdef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n"}
    assert _guard(tmp_path / "same", files).get_dependency_report()["file_cycles"] == [[PART, HEADER]]


def test_two_headers_including_each_other_are_a_cycle_and_a_cpp_include_is_an_edge(tmp_path):
    files = {"CMakeLists.txt": "", "src/a.h": '#include "b.h"\n', "src/b.h": '#include "a.h"\n',
             "src/main.cpp": '#include "impl.cpp"\n', "src/impl.cpp": '#include "main.cpp"\n'}
    guard = _guard(tmp_path, files)
    assert guard.get_dependency_report()["file_cycles"] == [["src/a.h", "src/b.h"], ["src/impl.cpp", "src/main.cpp"]]
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)


def test_the_dependency_graph_agrees_with_the_file_edges(tmp_path):
    guard = _guard(tmp_path, GATED)
    graph = build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None)
    assert sorted((edge.source, edge.target) for edge in graph.edges) == sorted(
        guard._checker.file_import_edges(guard.project_map))


# ---------- a cycle holding no exclusive pair stays (Addendum 9, R2) ----------

# behaviour-B round 1, finding 1: a.h includes b.h under X and c.h always; b.h includes a.h under !X; c.h includes b.h.
# Under !X, a.h -> c.h -> b.h -> a.h is a real cycle: only the a.h <-> b.h pair forms none
THROUGH_A_PAIR = {
    "CMakeLists.txt": "project(app CXX)\n",
    "src/a.h": '#pragma once\n#ifdef X\n#include "b.h"\n#endif\n#include "c.h"\n',
    "src/b.h": '#pragma once\n#ifndef X\n#include "a.h"\n#endif\n',
    "src/c.h": '#pragma once\n#include "b.h"\n',
}


def test_a_longer_cycle_through_one_edge_of_an_exclusive_pair_is_reported(tmp_path):
    """Cycles are detected on the full graph (no edge removed first); mutant: the pair's edges removed before
    detection, the a -> c -> b cycle disappears"""
    guard = _guard(tmp_path, THROUGH_A_PAIR)
    expected = [["src/a.h", "src/c.h", "src/b.h"]]
    assert guard.get_dependency_report()["file_cycles"] == expected
    assert build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None).to_json()["cycles"] == expected


def test_a_gated_and_an_ungated_include_in_one_direction_keep_the_cycle(tmp_path):
    """R20 compares every include of a that reaches b against every include of b that reaches a (all, not any):
    a.h includes b.h under X and again with no gate, b.h includes a.h under !X (tdd round 1, finding 1; mutant
    all -> any drops the cycle)"""
    files = {"CMakeLists.txt": "project(app CXX)\n",
             "src/a.h": '#pragma once\n#ifdef X\n#include "b.h"\n#endif\n#include "b.h"\n',
             "src/b.h": '#pragma once\n#ifndef X\n#include "a.h"\n#endif\n'}
    guard = _guard(tmp_path, files)
    assert guard.get_dependency_report()["file_cycles"] == [["src/a.h", "src/b.h"]]
    assert build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None).to_json()["cycles"] == [
        ["src/a.h", "src/b.h"]]


def _pairs(*names):
    return {edge for a, b in names for edge in ((a, b), (b, a))}


@pytest.mark.parametrize("edges, pairs, expected", [
    # the reproduction above
    ([("a", "b"), ("b", "a"), ("a", "c"), ("c", "b")], _pairs(("a", "b")), [["a", "c", "b"]]),
    # the pair alone forms no cycle
    ([("a", "b"), ("b", "a")], _pairs(("a", "b")), []),
    # a chain of mutual includes: the pair that is not exclusive is the cycle
    ([("a", "b"), ("b", "a"), ("b", "c"), ("c", "b")], _pairs(("a", "b")), [["b", "c"]]),
    # a chain of exclusive pairs only: no cycle
    ([("a", "b"), ("b", "a"), ("b", "c"), ("c", "b")], _pairs(("a", "b"), ("b", "c")), []),
    # three exclusive pairs closing a triangle: the triangle holds no pair
    ([("a", "b"), ("b", "a"), ("b", "c"), ("c", "b"), ("a", "c"), ("c", "a")],
     _pairs(("a", "b"), ("b", "c"), ("a", "c")), [["a", "b", "c"]]),
    # two components: the pair's goes, the other stays
    ([("a", "b"), ("b", "a"), ("x", "y"), ("y", "x")], _pairs(("a", "b")), [["x", "y"]]),
    # no pairs: find_cycles unchanged
    ([("a", "b"), ("b", "c"), ("c", "a"), ("x", "x")], set(), [["a", "b", "c"], ["x"]]),
])
def test_cycles_without_exclusive_pairs(edges, pairs, expected):
    from headrace.cpp_projects import cycles_without_exclusive_pairs
    assert cycles_without_exclusive_pairs(edges, pairs) == expected


# ---------- graph.json ----------

def test_graph_json_links_resolved_files_and_keeps_every_unresolved_include(tmp_path):
    """P10: <vector> and the missing "config.h" keep their strings with the prefix; the vendored fmt header is a file
    link (mutant: an unresolved quoted include dropped)"""
    graph = _export(_guard(tmp_path, GATED))
    assert _import_links(graph) == sorted([
        (HEADER, PART), (PART, HEADER), (SOURCE, HEADER), (SOURCE, "system:vector"), (SOURCE, "local:config.h"),
        (SOURCE, "third_party/fmt/core.h")])


# ---------- the manifest signature ----------

def _from_source(guard: Headrace, project_map: dict) -> list:
    return [edge for edge in guard._checker.file_import_edges(project_map) if edge[0] == SOURCE]


def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_a_new_cmakelists_alone_rebuilds_the_scan_results(tmp_path):
    """R18: no C++ file changes; tools/ becomes a CMake-directory root (mutant: no signature hook for C++)"""
    files = {**GATED, "tools/gen.h": "#pragma once\n", "other/gen.h": "#pragma once\n",
             SOURCE: '#include "gen.h"\n'}
    guard = _guard(tmp_path, files)
    assert _from_source(guard, guard.scan_project()) == []
    cmake = tmp_path / "tools" / "CMakeLists.txt"
    cmake.write_text("add_library(gen INTERFACE)\n", encoding="utf-8")
    project_map = guard.scan_project()
    assert project_map["cpp_projects"]["cmake_roots"] == ["tools"]
    assert _from_source(guard, project_map) == [(SOURCE, "tools/gen.h")]


def test_a_database_edit_alone_rebuilds_the_scan_results(tmp_path):
    files = {**GATED, "gen/x.h": "#pragma once\n", "other/x.h": "#pragma once\n", SOURCE: "#include <x.h>\n"}
    guard = _guard(tmp_path, files)
    assert _from_source(guard, guard.scan_project()) == []
    database = tmp_path / "build" / "compile_commands.json"
    database.parent.mkdir()
    database.write_text(json.dumps([{"directory": str(tmp_path), "file": SOURCE,
                                     "arguments": ["c++", "-Igen", "-c", SOURCE]}]), encoding="utf-8")
    project_map = guard.scan_project()
    assert list(project_map["cpp_projects"]["databases"]) == ["build/compile_commands.json"]
    assert _from_source(guard, project_map) == [(SOURCE, "gen/x.h")]
    database.write_text(json.dumps([{"directory": str(tmp_path), "file": SOURCE,
                                     "arguments": ["c++", "-Iother", "-c", SOURCE]}]), encoding="utf-8")
    _touch(database)
    assert _from_source(guard, guard.scan_project()) == [(SOURCE, "other/x.h")]
