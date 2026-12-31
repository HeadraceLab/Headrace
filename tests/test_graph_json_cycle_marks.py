"""Cycles read from a graph.json file that Headrace exported agree with the cycles Headrace reports (ruling F22): the
export marks each link that counts for no cycle with a "cycles" key naming how it is left out and by which rule; a
Rust edge to the file of one of the importer's own ancestor modules and a Rust edge that only test code makes count
for no cycle by themselves ({"skip": "edge"}), the two links of a C++ pair of files that include each other only
under exclusive #if conditions count for none only together ({"skip": "with_reverse"}: a cycle that holds both is
not reported, any other cycle through one of them is). The reader honours the marks only in a file whose
graph.generator is "headrace"; a file without marks, another tool's file and a mark of a kind the reader does not know
give the cycles of all links, as before."""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.graph_json import find_cycles
from headrace.sync import SyncManager
from headrace.tools.sync_tools import SyncAutoTool, SyncExportTool
from headrace.tools.visualization_tools import CycleVisualizationTool, GraphJsonCycleTool

NO_TESTS = "test_presence:\n  enabled: false\n"
LOGGER, PART, SINK = "include/app/logger.h", "include/app/logger-inl.h", "include/app/sink.h"
CPP_PAIR = {"CMakeLists.txt": "project(app CXX)\n", ".headrace/rules.yaml": NO_TESTS,
            "src/main.cpp": "#include <app/logger.h>\n",
            LOGGER: '#pragma once\n#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n#endif\n',
            PART: "#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n"}
# The pair plus logger-inl.h -> sink.h -> logger.h: logger-inl.h -> logger.h is part of the pair and of a real cycle
CPP_TRIANGLE = {**CPP_PAIR, PART: CPP_PAIR[PART] + '#include "sink.h"\n', SINK: '#pragma once\n#include "logger.h"\n'}
DRIFT, COCHANGE = "src/drift.rs", "src/drift/cochange.rs"
RUST_ANCESTOR = {"Cargo.toml": '[package]\nname = "demo"\n', "src/lib.rs": "pub mod drift;\n",
                 DRIFT: "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n",
                 COCHANGE: "use super::slope;\npub fn finish() {}\n"}
RUST_TEST_ONLY = {"Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n',
                  "src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": "use crate::b::x;\npub fn y() { x() }\n",
                  "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n    use crate::a::y;\n}\n"}

CASES = {"cpp-pair": ("cpp", CPP_PAIR, []), "cpp-triangle": ("cpp", CPP_TRIANGLE, [[PART, SINK, LOGGER]]),
         "rust-ancestor": ("rust", RUST_ANCESTOR, []), "rust-test-only": ("rust", RUST_TEST_ONLY, [])}
ANCESTOR = {"skip": "edge", "rule": "rust_ancestor"}
TEST_ONLY = {"skip": "edge", "rule": "rust_test_only"}
EXCLUSIVE = {"skip": "with_reverse", "rule": "cpp_exclusive_if"}


def _project(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _exported(root: Path, language: str, files: dict):
    guard = Headrace(str(_project(root, files)), language=language)
    assert SyncManager(str(root)).export(guard).success
    return guard, json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _graph_json_cycles(guard: Headrace, path: str = ".headrace/graph.json", **args):
    return GraphJsonCycleTool().execute_tool(guard, {"graph_json_path": path, **args})


def _cli(monkeypatch, capsys, *argv) -> str:
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    assert cli.main() in (0, None)
    return capsys.readouterr().out


def _marks(data: dict) -> dict:
    return {(link["source"], link["target"]): link.get("cycles") for link in data["links"]
            if link["relation"] == "imports"}


def _rewrite(root: Path, data: dict, name: str = "edited.json") -> str:
    (root / ".headrace" / name).write_text(json.dumps(data), encoding="utf-8")
    return f".headrace/{name}"


def _all_links_cycles(data: dict):
    """Today's computation: every imports link counts"""
    return find_cycles((link["source"], link["target"]) for link in data["links"] if link["relation"] == "imports")


@pytest.mark.parametrize("case", sorted(CASES))
def test_cycles_from_the_exported_file_equal_those_of_visualize_cycles(tmp_path, monkeypatch, capsys, case):
    language, files, expected = CASES[case]
    guard, _ = _exported(tmp_path, language, files)
    assert CycleVisualizationTool().execute_tool(guard, {})["cycles"] == expected
    assert _graph_json_cycles(guard)["cycles"] == expected
    out = _cli(monkeypatch, capsys, "visualize", str(tmp_path), "--source", "graph-json",
               "--graph-json", str(tmp_path / ".headrace" / "graph.json"), "--type", "cycles")
    assert ("No circular dependencies" in out) == (not expected)
    assert ("subgraph cycle_1" in out) == bool(expected) and "subgraph cycle_2" not in out


def test_the_export_marks_each_link_that_counts_for_no_cycle_and_no_other(tmp_path):
    marks = _marks(_exported(tmp_path / "pair", *CASES["cpp-triangle"][:2])[1])
    assert marks == {(LOGGER, PART): EXCLUSIVE, (PART, LOGGER): EXCLUSIVE, (PART, SINK): None, (SINK, LOGGER): None,
                     ("src/main.cpp", LOGGER): None}
    assert _marks(_exported(tmp_path / "ancestor", *CASES["rust-ancestor"][:2])[1]) == {
        (COCHANGE, DRIFT): ANCESTOR, (DRIFT, COCHANGE): None}
    assert _marks(_exported(tmp_path / "tests", *CASES["rust-test-only"][:2])[1]) == {
        ("src/b.rs", "src/a.rs"): TEST_ONLY, ("src/a.rs", "src/b.rs"): None}


def test_every_writer_of_the_file_writes_the_marks(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, CPP_PAIR)
    guard = Headrace(str(root), language="cpp")
    written = []
    for write in (lambda: SyncManager(str(root)).export(guard).success,
                  lambda: SyncExportTool().execute_tool(guard, {})["success"],
                  lambda: SyncAutoTool().execute_tool(guard, {})["success"],
                  lambda: _cli(monkeypatch, capsys, "sync", "export", "--path", str(root)) is not None):
        (root / ".headrace" / "graph.json").unlink(missing_ok=True)
        assert write()
        written.append(_marks(json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))))
    assert written == [{(LOGGER, PART): EXCLUSIVE, (PART, LOGGER): EXCLUSIVE, ("src/main.cpp", LOGGER): None}] * 4


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_file_without_marks_gives_the_cycles_of_all_links(tmp_path, monkeypatch, capsys, case):
    """A Headrace export of an earlier version (no "cycles" key): the result of main, all links counted"""
    language, files, _ = CASES[case]
    guard, data = _exported(tmp_path, language, files)
    for link in data["links"]:
        link.pop("cycles", None)
    path = _rewrite(tmp_path, data)
    assert _graph_json_cycles(guard, path)["cycles"] == _all_links_cycles(data) != []
    out = _cli(monkeypatch, capsys, "visualize", str(tmp_path), "--source", "graph-json",
               "--graph-json", str(tmp_path / path), "--type", "cycles")
    assert "subgraph cycle_1" in out


@pytest.mark.parametrize("graph", [{"generator": "another-tool"}, {}, None, {"generator": "Headrace"}, "headrace", ["headrace"],
                                   {"generator": ["headrace"]}])
def test_another_tools_file_with_the_key_is_not_trusted(tmp_path, graph):
    """Only graph.generator "headrace" tells Headrace's own export apart; any other file's marks are ignored"""
    guard, data = _exported(tmp_path, *CASES["cpp-pair"][:2])
    if graph is None:
        data.pop("graph")
    else:
        data["graph"] = graph
    assert _graph_json_cycles(guard, _rewrite(tmp_path, data))["cycles"] == [[PART, LOGGER]]


def test_a_mark_of_an_unknown_kind_or_shape_is_ignored(tmp_path):
    guard, data = _exported(tmp_path, *CASES["rust-ancestor"][:2])
    for mark in ({"skip": "someday", "rule": "rust_ancestor"}, "edge", ["edge"], {"rule": "rust_ancestor"},
                 {"skip": ["edge"]}, {"skip": {"edge": 1}}, None):
        for link in data["links"]:
            if "cycles" in link:
                link["cycles"] = mark
        assert _graph_json_cycles(guard, _rewrite(tmp_path, data))["cycles"] == [[DRIFT, COCHANGE]], mark


def test_a_mark_with_a_rule_the_reader_does_not_know_is_honoured_by_its_kind(tmp_path):
    guard, data = _exported(tmp_path, *CASES["rust-ancestor"][:2])
    for link in data["links"]:
        if "cycles" in link:
            link["cycles"] = {"skip": "edge", "rule": "a_later_rule"}
    assert _graph_json_cycles(guard, _rewrite(tmp_path, data))["cycles"] == []


@pytest.mark.parametrize("unmarked", [(LOGGER, PART), (PART, LOGGER)])
def test_one_link_of_a_pair_marked_alone_counts(tmp_path, unmarked):
    """with_reverse needs both links: a hand edit that removes one mark brings the pair's cycle back"""
    guard, data = _exported(tmp_path, *CASES["cpp-pair"][:2])
    next(link for link in data["links"] if (link["source"], link["target"]) == unmarked).pop("cycles")
    assert _graph_json_cycles(guard, _rewrite(tmp_path, data))["cycles"] == [[PART, LOGGER]]


@pytest.mark.parametrize("kind", ["edge", "with_reverse"])
def test_an_edge_with_an_unmarked_link_beside_a_marked_one_counts(tmp_path, kind):
    """A mark is honoured for an edge only when every link of that edge carries it"""
    case = "rust-ancestor" if kind == "edge" else "cpp-pair"
    guard, data = _exported(tmp_path, *CASES[case][:2])
    marked = next(link for link in data["links"] if link.get("cycles"))
    data["links"].append({key: value for key, value in marked.items() if key != "cycles"})
    assert _graph_json_cycles(guard, _rewrite(tmp_path, data))["cycles"] == _all_links_cycles(data) != []


def test_the_relations_parameter_still_works_on_marked_files(tmp_path):
    guard, data = _exported(tmp_path, *CASES["cpp-pair"][:2])
    data["links"] += [{"source": "src/main.cpp", "target": SINK, "relation": "imports_from"},
                      {"source": SINK, "target": "src/main.cpp", "relation": "imports_from"}]
    data["nodes"].append({"id": SINK, "label": SINK, "source_file": SINK})
    path = _rewrite(tmp_path, data)
    assert _graph_json_cycles(guard, path, relations=["imports"])["cycles"] == []
    assert _graph_json_cycles(guard, path, relations=["imports_from"])["cycles"] == [[SINK, "src/main.cpp"]]
    assert _graph_json_cycles(guard, path)["cycles"] == [[SINK, "src/main.cpp"]]
    assert _graph_json_cycles(guard, path, relations=["contains"])["cycles"] == []


@pytest.mark.parametrize("relation", ["contains", "imports_from"])
def test_a_mark_on_a_link_that_is_no_imports_link_is_ignored(tmp_path, relation):
    """Headrace marks only imports links: a mark on any other link (a hand edit) leaves it counting"""
    guard, data = _exported(tmp_path, *CASES["cpp-pair"][:2])
    data["links"] += [{"source": "X", "target": "Y", "relation": relation, "cycles": {"skip": "edge"}},
                      {"source": "Y", "target": "X", "relation": relation, "cycles": {"skip": "edge"}}]
    assert _graph_json_cycles(guard, _rewrite(tmp_path, data), relations=[relation])["cycles"] == [["X", "Y"]]


# ---------- The dependency graph's JSON (dep_graph.visualize_project_deps(output_format="json"), review M2) ----------

def _dep_graph_json(root: Path, language: str, files: dict) -> dict:
    from headrace.dep_graph import visualize_project_deps
    _project(root, files)
    return json.loads(visualize_project_deps(str(root), output_format="json", language=language, gitignore=None))


def _module(path: str) -> dict:
    return {"id": path, "type": "module", "file": path, "line": 0}


def _edge(source: str, target: str) -> dict:
    return {"source": source, "target": target, "type": "imports", "weight": 1}


# The output of main 8075977d for the two projects, every key as main wrote it
MAIN_DEP_GRAPH_JSON = {
    "cpp-pair": {"nodes": [_module(PART), _module(LOGGER), _module("src/main.cpp")],
                 "edges": [_edge(PART, LOGGER), _edge(LOGGER, PART), _edge("src/main.cpp", LOGGER)],
                 "cycles": [], "stats": {"total_nodes": 3, "total_edges": 3, "cycles": 0}},
    "rust-ancestor": {"nodes": [_module(DRIFT), _module(COCHANGE), _module("src/lib.rs")],
                      "edges": [_edge(DRIFT, COCHANGE), _edge(COCHANGE, DRIFT)],
                      "cycles": [], "stats": {"total_nodes": 3, "total_edges": 2, "cycles": 0}}}


@pytest.mark.parametrize("case", sorted(CASES))
def test_cycles_read_from_the_dependency_graph_json_equal_its_own(tmp_path, case):
    language, files, expected = CASES[case]
    data = _dep_graph_json(tmp_path, language, files)
    (tmp_path / "deps.json").write_text(json.dumps(data), encoding="utf-8")
    guard = Headrace(str(tmp_path), language=language)
    assert data["cycles"] == expected
    assert _graph_json_cycles(guard, str(tmp_path / "deps.json"))["cycles"] == expected


def test_the_dependency_graph_json_marks_its_edges_and_names_headrace(tmp_path):
    data = _dep_graph_json(tmp_path / "pair", *CASES["cpp-triangle"][:2])
    assert data["graph"]["generator"] == "headrace"
    assert {(e["source"], e["target"]): e.get("cycles") for e in data["edges"]} == {
        (LOGGER, PART): EXCLUSIVE, (PART, LOGGER): EXCLUSIVE, (PART, SINK): None, (SINK, LOGGER): None,
        ("src/main.cpp", LOGGER): None}
    marks = {(e["source"], e["target"]): e.get("cycles")
             for e in _dep_graph_json(tmp_path / "tests", *CASES["rust-test-only"][:2])["edges"]}
    assert marks == {("src/b.rs", "src/a.rs"): TEST_ONLY, ("src/a.rs", "src/b.rs"): None}


@pytest.mark.parametrize("case", sorted(MAIN_DEP_GRAPH_JSON))
def test_the_dependency_graph_json_keeps_every_key_of_main(tmp_path, case):
    """Additive only: without the graph object and the edges' cycles marks the output is main's, keys in order"""
    data = _dep_graph_json(tmp_path, *CASES[case][:2])
    assert list(data) == ["nodes", "edges", "cycles", "stats", "graph"]
    data.pop("graph")
    for edge in data["edges"]:
        assert list(edge)[:4] == ["source", "target", "type", "weight"]
        edge.pop("cycles", None)
    assert data == MAIN_DEP_GRAPH_JSON[case]
