"""Rust dependencies between files: a use path is resolved through the module index of the project's crates (see
test_rust_crates_resolution.py) to the file of the module it names; a mod name; declaration builds the module tree only
and is no edge (design section 5: a parent that declares a child and a child that uses crate::Item from the parent is
idiomatic, not a cycle). File-level cycles, dependency_report, visualize_dependencies, the dependency graph and the
graph.json imports links follow from the use-path edges, as for Go and the JVM (test_jvm_cycles.py): in a single package, a workspace
whose members import each other, a binary with a custom path and a module behind #[path]; external paths reach no
file, and graph.json keeps their path as the link target (an internal path that names nothing gives no link)."""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager

LIB, A, B = "src/lib.rs", "src/a.rs", "src/b.rs"

# The brief's single package: a and b import each other's items
SINGLE = {
    "Cargo.toml": '[package]\nname = "single"\n\n[dependencies]\ntokio = "1"\n',
    LIB: "mod a;\nmod b;\n",
    A: "use crate::b::X;\nuse tokio::net::TcpStream;\npub struct Y;\n",
    B: "use super::a::Y;\nuse super::super::Gone;\npub struct X;\n",
}

CORE, WEB = "crates/core/src/lib.rs", "crates/web/src/lib.rs"
WORKSPACE = {
    "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
    "crates/core/Cargo.toml": '[package]\nname = "core-types"\n\n[dependencies]\nweb = { path = "../web" }\n',
    CORE: "use web::Handler;\npub struct User;\n",
    "crates/web/Cargo.toml": '[package]\nname = "web"\n\n[dependencies]\ncore-types = { path = "../core" }\n',
    WEB: "use core_types::User;\npub struct Handler;\n",
}

TOOL, ARGS, UNIX = "cli/tool.rs", "cli/args.rs", "src/os/unix.rs"
TARGETS = {
    "Cargo.toml": '[package]\nname = "app"\n\n[[bin]]\nname = "tool"\npath = "cli/tool.rs"\n',
    LIB: '#[path = "os/unix.rs"]\nmod platform;\npub struct Config;\n',
    UNIX: "use crate::Config;\n",
    TOOL: "mod args;\nuse app::Config;\n",
    ARGS: "use std::env;\npub struct Run;\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="rust")


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- File-level edges and cycles ----------

def test_use_paths_are_file_edges_and_mod_declarations_are_not(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(A, B), (B, A)]
    assert guard.project_map["imports"][LIB] == []


# A parent module that declares a child, and a child that uses an item of the parent (ripgrep has five such pairs)
PARENT, CHILD = "src/printer/mod.rs", "src/printer/color.rs"
PARENT_AND_CHILD = {
    "Cargo.toml": '[package]\nname = "printer"\n',
    LIB: "pub mod printer;\n",
    PARENT: "mod color;\npub use self::color::Color;\npub struct Settings;\n",
    CHILD: "use crate::printer::Settings;\npub struct Color;\n",
}


def test_a_parent_and_a_child_that_uses_its_items_form_no_cycle(tmp_path):
    guard = _guard(tmp_path, PARENT_AND_CHILD)
    # The parent's re-export is a use path, so it is an edge; the mod declarations are none
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(CHILD, PARENT), (PARENT, CHILD)]
    # The child's edge points to the file of its parent module, so it counts for no file cycle (U1); both edges stay
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [] and report["total_cycles"] == 0
    assert _import_links(_export(guard)) == [(CHILD, PARENT), (PARENT, CHILD)]
    no_reexport = dict(PARENT_AND_CHILD, **{PARENT: "mod color;\npub struct Settings;\n"})
    guard = _guard(tmp_path / "plain", no_reexport)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(CHILD, PARENT)]
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [] and report["total_cycles"] == 0
    assert _import_links(_export(guard)) == [(CHILD, PARENT)]


# The clap shape: a parent that declares two children and re-exports an item of each (builder/mod.rs), and a child
# that names an item of its sibling through the parent
FACADE, ACTION, RANGE = "src/builder/mod.rs", "src/builder/action.rs", "src/builder/range.rs"
PARENT_FACADE = {
    "Cargo.toml": '[package]\nname = "facade"\n',
    LIB: "pub mod builder;\n",
    FACADE: "mod action;\nmod range;\npub use action::ArgAction;\npub use range::ValueRange;\n",
    ACTION: "use crate::builder::ValueRange;\npub enum ArgAction { Set }\n",
    RANGE: "pub struct ValueRange;\n",
}


def test_a_name_re_exported_by_a_parent_links_to_its_defining_file_and_forms_no_cycle(tmp_path):
    guard = _guard(tmp_path, PARENT_FACADE)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(ACTION, RANGE), (FACADE, ACTION),
                                                                           (FACADE, RANGE)]
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [] and report["total_cycles"] == 0
    assert (ACTION, RANGE) in _import_links(_export(guard))


def test_a_cycle_between_two_modules_is_reported(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["file_cycles"] == [[A, B]]
    assert report["total_cycles"] == 1 and report["cycles"] == [[A, B]]


def test_dependency_report_counts_the_files_and_the_use_paths(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["total_files"] == 3
    # lib.rs: two mod declarations, which are no imports; a.rs: two use paths; b.rs: two use paths
    assert report["total_imports"] == 4


def test_workspace_members_importing_each_other_form_a_cycle(tmp_path):
    guard = _guard(tmp_path, WORKSPACE)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(CORE, WEB), (WEB, CORE)]
    assert guard.get_dependency_report()["file_cycles"] == [[CORE, WEB]]


def test_a_custom_binary_path_and_a_path_attribute_give_their_edges(tmp_path):
    guard = _guard(tmp_path, TARGETS)
    # The binary's use of the library crate and the #[path] module's use of the crate root; the mod declarations of
    # args and platform build the module tree (so crate::Config from unix.rs resolves) and are no edges
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(TOOL, LIB), (UNIX, LIB)]
    assert guard.get_dependency_report()["file_cycles"] == []


# ---------- The dependency graph and the visualizations ----------

def test_dep_graph_edges_agree_with_the_file_import_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == sorted(
        guard._checker.file_import_edges(guard.project_map))
    assert graph.detect_cycles() == [[A, B]]


def test_dep_graph_of_a_project_path_scans_it(tmp_path):
    graph = build_dep_graph(str(_write(tmp_path, WORKSPACE)), gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(CORE, WEB), (WEB, CORE)]


def test_visualize_dependencies_draws_the_rust_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    assert guard._checker.visualize_dependencies(guard.project_map).count("-->") == 2
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)


# ---------- graph.json export ----------

def test_graph_json_links_internal_imports_to_file_nodes_and_keeps_external_paths(tmp_path):
    graph = _export(_guard(tmp_path, SINGLE))
    # super::super::Gone names nothing inside the project: no link; tokio is external: its path is kept
    assert _import_links(graph) == [(A, B), (A, "tokio::net::TcpStream"), (B, A)]
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {LIB, A, B} <= file_ids


def test_graph_json_cycles_see_the_rust_cycle(tmp_path):
    guard = _guard(tmp_path, WORKSPACE)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [[CORE, WEB]]


# ---------- The README's cases (the guards of test_readme_cycle_languages.py and test_readme_graph_json_claims.py) ----------

# A views <-> services cycle under the default layers (src/views/**, src/services/**)
README_CYCLE = {
    "Cargo.toml": '[package]\nname = "app"\n',
    LIB: "mod views;\nmod services;\n",
    "src/views/mod.rs": "use crate::services::S;\npub struct V;\n",
    "src/services/mod.rs": "use crate::views::V;\npub struct S;\n",
}

README_GRAPH = {
    "Cargo.toml": '[package]\nname = "app"\n',
    LIB: "pub mod alpha;\npub mod beta;\n",
    "src/alpha.rs": "use crate::beta::run_b;\n\npub fn run_a() -> i32 { run_b() }\n",
    "src/beta.rs": "use crate::alpha::run_a;\n\npub fn run_b() -> i32 { 1 }\n",
}


def test_file_and_layer_cycles_under_the_default_layers(tmp_path):
    report = Headrace(str(_write(tmp_path, README_CYCLE)), language="rust").get_dependency_report()
    assert report["file_cycles"] == [["src/services/mod.rs", "src/views/mod.rs"]]
    assert report["layer_cycles"] == [["services", "views"]]


@pytest.mark.parametrize("files", [README_CYCLE, README_GRAPH], ids=["cycle", "graph"])
def test_graph_json_import_edges_point_to_file_nodes(tmp_path, files):
    graph = _export(Headrace(str(_write(tmp_path, files)), language="rust"))
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    imports = [link for link in graph["links"] if link["relation"] == "imports"]
    # The two use paths; the mod declarations of lib.rs build the module tree and give no links
    assert len(imports) == 2
    assert [link["target"] for link in imports if link["target"] not in file_ids] == []
