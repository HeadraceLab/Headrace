"""Rust file cycles leave out a file's edge to the file of one of its own ancestor modules (wishlist U1, ruling O1)
when everything the file takes from that file is certainly that file's own (the amended ruling after the review):
every use path of the importer that reaches the target names the module itself or a name certainly the target's
own, or is test code (rule E1 of U1b: tests/test_rust_ancestor_names.py pins it name by name). A path settled on the
target by the resolver's fallback, a name something else can bring into the target, or a module of the target whose
uses leave the importer's subtree keeps the edge in the cycle search.

The ancestor's file is its name.rs or name/mod.rs, the crate root (lib.rs, main.rs, a custom target's root), or the
file in which an inline ancestor module is written; same crate only; a file with several places in the module tree
(#[path], a file declared by two crate roots) loses the edge when the target holds an ancestor module of it in at least
one of its places. The edge itself stays in every dependency view (file_import_edges, the dependency report's diagram,
the dependency graph, graph.json) and in the layer check; only the two detection paths, detect_file_cycles (behind
dependency_cycles, dependency_report, visualize_cycles, suggest_refactoring, analyze_architecture and the trend) and
DepGraph.detect_cycles, leave it out before the cycles are searched, so a group that holds a real cycle beside a
parent/child loop reports the real one. The graph.json export marks the edge, and cycles read from Headrace's own
export leave it out (ruling F22).
In Python and JavaScript the same shape is a real load-order cycle and stays one."""
import json
from pathlib import Path

import pytest

from headrace import Headrace, trend
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager
from headrace.tools.scan_tools import AnalyzeArchitectureTool

from _rust_ancestor_cases import (C1, COCHANGE, DRIFT, HIDDEN, HOLES, LIB, MANIFEST, MIXED, NO_CYCLE, RECHECK,
                                  SIBLING_BEHIND_A_GLOB, STILL_CYCLE)


@pytest.mark.parametrize("name", sorted(HOLES))
def test_a_name_a_hidden_module_or_a_raw_identifier_use_can_bring_keeps_the_edge(tmp_path, name):
    files, cycles = HOLES[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


@pytest.mark.parametrize("name", sorted(HOLES))
def test_the_rule_before_u1b_finds_no_certainty_in_the_holes(tmp_path, name):
    """The rule for a target whose entry records no top_names (rust_cycles._UseReading) closes the same holes"""
    from headrace.rust_cycles import _UseReading
    guard = _guard(tmp_path, HOLES[name][0])
    index = guard._checker._import_resolver(guard.project_map).context.rust_crates
    assert not _UseReading(index, guard.project_map).certain("src/sys/console.rs", "src/sys/mod.rs")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(root: Path, files: dict, language: str = "rust") -> Headrace:
    return Headrace(str(_write(root, files)), language=language)


def _both_paths(guard: Headrace):
    """(the file cycles of dependency_cycles, the cycles of the dependency graph)"""
    files = guard._checker.detect_file_cycles(guard.project_map)
    assert guard.dependency_cycles()[:len(files)] == files
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    return files, graph.detect_cycles()


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


# ---------- No cycle, both detection paths ----------

@pytest.mark.parametrize("name", sorted(NO_CYCLE))
def test_an_edge_to_an_ancestor_modules_file_counts_for_no_cycle(tmp_path, name):
    files, up, down = NO_CYCLE[name]
    guard = _guard(tmp_path, files)
    assert {up, down} <= set(guard._checker.file_import_edges(guard.project_map))
    assert _both_paths(guard) == ([], [])


# ---------- Still a cycle ----------

@pytest.mark.parametrize("name", sorted(STILL_CYCLE))
def test_a_cycle_without_an_edge_to_an_ancestor_stays(tmp_path, name):
    files, cycles = STILL_CYCLE[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


@pytest.mark.parametrize("name", sorted(HIDDEN))
def test_an_edge_that_carries_a_name_its_target_only_passes_on_counts_as_on_main(tmp_path, name):
    files, cycles = HIDDEN[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


@pytest.mark.parametrize("name", sorted(SIBLING_BEHIND_A_GLOB))
def test_a_sibling_cycle_behind_a_glob_facade_is_reported_as_the_sibling_cycle(tmp_path, name):
    files, cycles = SIBLING_BEHIND_A_GLOB[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


@pytest.mark.parametrize("name", sorted(RECHECK))
def test_a_name_that_something_else_can_bring_into_the_parent_counts_as_on_main(tmp_path, name):
    files, cycles = RECHECK[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


def test_without_the_use_paths_nothing_is_left_out(tmp_path):
    """R4: where the code cannot tell, the edge counts: no scan results, or an importer whose use paths are missing"""
    from headrace.rust_cycles import _UseReading, ancestor_edges
    guard = _guard(tmp_path, C1)
    pm = guard.project_map
    index = guard._checker._import_resolver(pm).context.rust_crates
    edges = guard._checker.file_import_edges(pm)
    assert ancestor_edges(edges, index, pm) == {(COCHANGE, DRIFT)}
    assert ancestor_edges(edges, index) == set() and ancestor_edges(edges, index, {}) == set()
    missing = dict(pm, imports={key: value for key, value in pm["imports"].items() if key != COCHANGE})
    assert ancestor_edges(edges, index, missing) == set()
    assert not _UseReading(index, missing).certain(COCHANGE, DRIFT)
    assert not _UseReading(index, pm).certain(COCHANGE, "src/lib.rs")  # no path of the importer reaches it


def test_the_dependency_graph_leaves_out_the_edge_in_its_own_direction(tmp_path):
    """review-u1.md F2: only a.rs -> lib.rs is an ancestor edge; the reverse direction is no edge at all, so a filter
    fed the reversed pairs would keep a.rs -> lib.rs and report lib.rs -> c.rs -> a.rs -> lib.rs"""
    files = {"Cargo.toml": MANIFEST, LIB: "mod a;\nmod c;\nuse c::h;\npub struct Cfg;\n",
             "src/c.rs": "use crate::a::g;\npub fn h() {}\n", "src/a.rs": "use crate::Cfg;\npub fn g() {}\n"}
    guard = _guard(tmp_path, files)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [
        ("src/a.rs", LIB), ("src/c.rs", "src/a.rs"), (LIB, "src/c.rs")]
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert graph.ancestor_edges == {("src/a.rs", LIB)}
    assert _both_paths(guard) == ([], [])


def test_the_predicate_looks_at_every_place_of_the_importer():
    """review-u1.md F3: a file with two places in the module tree; the target holds an ancestor in the second only"""
    from headrace.rust_crates import RustModuleIndex, build_crate_model, parse_manifest
    entries = [{"path": LIB, "modules": [["drift", "file", ""]]}, {"path": DRIFT, "modules": [["x", "file", ""]]},
               {"path": "src/drift/x.rs"}, {"path": "src/other.rs"}, {"path": "src/z.rs"}]
    model = build_crate_model(entries, {"": parse_manifest(MANIFEST)})

    class TwoPlaces(RustModuleIndex):
        def locations(self, importer):
            if importer == "src/shared.rs":
                return [(LIB, ("other", "shared")), (LIB, ("drift", "x", "shared"))]
            return super().locations(importer)

    index = TwoPlaces(model, entries)
    assert index.holds_ancestor("src/shared.rs", "src/drift/x.rs") and index.holds_ancestor("src/shared.rs", DRIFT)
    assert index.holds_ancestor("src/shared.rs", "src/other.rs") and index.holds_ancestor("src/shared.rs", LIB)
    assert not index.holds_ancestor("src/shared.rs", "src/z.rs")


def test_a_workspace_cycle_between_two_crate_roots_stays(tmp_path):
    files = {"Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
             "crates/core/Cargo.toml": '[package]\nname = "core-types"\n\n[dependencies]\nweb = { path = "../web" }\n',
             "crates/core/src/lib.rs": "use web::Handler;\npub struct User;\n",
             "crates/web/Cargo.toml": '[package]\nname = "web"\n\n[dependencies]\ncore-types = { path = "../core" }\n',
             "crates/web/src/lib.rs": "use core_types::User;\npub struct Handler;\n"}
    cycles = [["crates/core/src/lib.rs", "crates/web/src/lib.rs"]]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


def test_a_group_with_a_parent_child_loop_and_a_sibling_cycle_reports_the_sibling_cycle(tmp_path):
    cycles = [["src/drift/a.rs", "src/drift/b.rs"]]
    assert _both_paths(_guard(tmp_path, MIXED)) == (cycles, cycles)


# ---------- The edges stay ----------

@pytest.mark.parametrize("name", sorted(NO_CYCLE))
def test_the_edges_stay_in_every_dependency_view(tmp_path, name):
    files, up, down = NO_CYCLE[name]
    guard = _guard(tmp_path, files)
    edges = set(guard._checker.file_import_edges(guard.project_map))
    assert {up, down} <= edges
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert {(edge.source, edge.target) for edge in graph.edges} == edges
    assert {(edge["source"], edge["target"]) for edge in graph.to_json()["edges"]} == edges
    diagram = guard.get_dependency_report()["visualization"]
    assert diagram.count("-->") == len(edges)
    links = {(link["source"], link["target"]) for link in _export(guard)["links"] if link["relation"] == "imports"}
    assert {up, down} <= links


def test_a_layer_rule_still_reports_the_childs_edge_to_its_parent(tmp_path):
    rules = ('layers:\n  - name: parent\n    pattern: "src/drift.rs"\n  - name: child\n    pattern: "src/drift/**"\n'
             '    forbidden_dependencies: [parent]\n')
    guard = _guard(tmp_path, dict(C1, **{".headrace/rules.yaml": rules}))
    found = [(v.line, v.message) for v in guard.check_file(COCHANGE).violations if v.type == "dependency"]
    assert found == [(1, "dependency from the 'child' layer on the 'parent' layer is forbidden (super::slope)")]
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [] and report["layer_cycles"] == [["child", "parent"]]


# ---------- The outputs follow (c1) ----------

def test_every_cycle_output_of_c1_shows_no_cycle(tmp_path):
    guard = _guard(tmp_path, C1)
    assert "File cycle" not in guard.visualize("cycles")
    assert guard.get_dependency_report()["total_cycles"] == 0
    assert [s for s in guard.suggest_refactoring() if s["type"] == "circular_dependency"] == []
    assert AnalyzeArchitectureTool().execute_tool(guard, {})["issues_count"] == 0
    guard.scan_project()
    assert trend.read_history(guard.project_path)[-1]["cycles"] == 0


def test_graph_json_cycles_honour_the_ancestor_mark_of_headrace_export(tmp_path):
    """Ruling F22: the export marks the edge to the ancestor's file, and the reader leaves it out of the cycles"""
    guard = _guard(tmp_path, C1)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == []


# ---------- The other languages ----------

OTHER_LANGUAGES = {
    "python": ({"pyproject.toml": '[project]\nname = "demo"\n',
                "pkg/__init__.py": "from .member import f\n\n\ndef g():\n    return 1\n",
                "pkg/member.py": "from pkg import g\n\n\ndef f():\n    return g()\n"},
               [["pkg/__init__.py", "pkg/member.py"]]),
    "javascript": ({"package.json": '{"name": "demo"}\n',
                    "lib/index.js": "export { f } from './sibling.js';\nexport function g() { return 1; }\n",
                    "lib/sibling.js": "import { g } from './index.js';\nexport function f() { return g(); }\n"},
                   [["lib/index.js", "lib/sibling.js"]]),
}


@pytest.mark.parametrize("language", sorted(OTHER_LANGUAGES))
def test_the_same_shape_in_python_and_javascript_stays_a_cycle(tmp_path, language):
    files, cycles = OTHER_LANGUAGES[language]
    assert _both_paths(_guard(tmp_path, files, language)) == (cycles, cycles)


def test_a_raw_identifier_in_a_use_path_reads_as_the_plain_name(tmp_path):
    """pub use unix::r#hide_console; names unix.rs's hide_console and binds hide_console: the parent's edge to unix.rs
    is in the graph, and (the parent declaring no hide_console of its own) the child's super::hide_console follows the
    re-export to unix.rs"""
    files = dict(HOLES["M2-raw-identifier-use"][0])
    files["src/sys/mod.rs"] = files["src/sys/mod.rs"].replace("pub use unix::page_size;\n", "").replace(
        "#[cfg(not(unix))]\npub fn hide_console() {}\n", "")
    guard = _guard(tmp_path, files)
    edges = set(guard._checker.file_import_edges(guard.project_map))
    assert ("src/sys/mod.rs", "src/sys/unix.rs") in edges and ("src/sys/console.rs", "src/sys/unix.rs") in edges


def test_a_raw_identifier_re_export_is_seen_through_a_glob(tmp_path):
    """a.rs binds Thing with pub use crate::b::r#Thing;, and the root globs a: crate::Thing reaches b.rs"""
    files = {"Cargo.toml": MANIFEST, LIB: "mod a;\nmod b;\nmod c;\npub use a::*;\n",
             "src/a.rs": "pub use crate::b::r#Thing;\n", "src/b.rs": "pub struct Thing;\n",
             "src/c.rs": "use crate::Thing;\npub fn f(_: Thing) {}\n"}
    guard = _guard(tmp_path, files)
    assert ("src/c.rs", "src/b.rs") in set(guard._checker.file_import_edges(guard.project_map))
