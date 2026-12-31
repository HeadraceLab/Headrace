"""Go dependencies between files: an import names a package directory (through go.mod), so the file-level graph links
the importer to every non-test .go file of that directory. Cycles are found at file level even when the edge back
comes from another file of the package; the scan results carry go_modules; graph.json exports one imports link per
target file; the vendor directory at the project root is not scanned.

The layer dependencies of Go imports, their skipped_checks notes and the document statements are in
tests/test_go_dependency_layers.py."""
import json
from pathlib import Path

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager

GO_MOD = "module example.com/m\n\ngo 1.22\n"

TWO_PACKAGE_CYCLE = {
    "go.mod": GO_MOD,
    "a/a.go": "package a\n\nimport \"example.com/m/b\"\n\ntype Alpha struct{}\n\nfunc RunA() int { return b.RunB() }\n",
    "b/b.go": "package b\n\nimport \"example.com/m/a\"\n\ntype Beta struct{ a.Alpha }\n\nfunc RunB() int { return 1 }\n",
}

# The edge back to a comes from b/c.go, not from b/b.go (the file a link to one representative file would pick)
CYCLE_THROUGH_ANOTHER_FILE = {
    "go.mod": GO_MOD,
    "a/a.go": "package a\n\nimport \"example.com/m/b\"\n\nfunc RunA() int { return b.RunB() }\n",
    "b/b.go": "package b\n\nfunc RunB() int { return 1 }\n",
    "b/c.go": "package b\n\nimport \"example.com/m/a\"\n\nfunc RunC() int { return a.RunA() }\n",
    "b/b_test.go": "package b\n\nimport \"testing\"\n\nfunc TestRunB(t *testing.T) {}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files, **kwargs) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="go", **kwargs)


# ---------- Scan results ----------

def test_scan_results_carry_the_go_modules(tmp_path):
    files = {**TWO_PACKAGE_CYCLE, "tools/go.mod": "module example.com/m/tools\n", "tools/gen.go": "package tools\n"}
    guard = _guard(tmp_path, files)
    expected = {"": "example.com/m", "tools": "example.com/m/tools"}
    assert guard.scan_project()["go_modules"] == expected
    assert guard.project_map["go_modules"] == expected
    assert guard._scanner.scan_parallel()["go_modules"] == expected
    assert guard.scan_incremental(force=True)["go_modules"] == expected


def test_scan_results_of_projects_without_go_files_have_empty_go_modules(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "go.mod": GO_MOD, "a.py": "x = 1\n"})
    assert Headrace(str(root), language="python").scan_project()["go_modules"] == {}


# ---------- File-level cycles ----------

def test_two_package_cycle_is_reported(tmp_path):
    guard = _guard(tmp_path, TWO_PACKAGE_CYCLE)
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [["a/a.go", "b/b.go"]]


def test_cycle_whose_edge_back_comes_from_another_file_of_the_package(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_ANOTHER_FILE)
    project_map = guard.project_map
    edges = guard._checker.file_import_edges(project_map)
    assert sorted(edges) == [("a/a.go", "b/b.go"), ("a/a.go", "b/c.go"), ("b/c.go", "a/a.go")]
    assert guard.get_dependency_report()["file_cycles"] == [["a/a.go", "b/c.go"]]


def test_dep_graph_edges_agree_with_the_file_import_edges(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_ANOTHER_FILE)
    project_map = guard.project_map
    graph = build_dep_graph(str(guard.project_path), project_map=project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == sorted(guard._checker.file_import_edges(project_map))
    assert graph.detect_cycles() == [["a/a.go", "b/c.go"]]


def test_dep_graph_weight_counts_the_imports(tmp_path):
    files = {
        "go.mod": GO_MOD,
        "a/a.go": "package a\n\nimport (\n\t\"example.com/m/b\"\n\tb2 \"example.com/m/b\"\n)\n",
        "b/b.go": "package b\n",
    }
    guard = _guard(tmp_path, files)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert [(e.source, e.target, e.weight) for e in graph.edges] == [("a/a.go", "b/b.go", 2)]


def test_project_map_without_go_modules_still_resolves_through_go_mod(tmp_path):
    """A project_map built elsewhere without the go_modules key: the go.mod files on disk are read"""
    guard = _guard(tmp_path, CYCLE_THROUGH_ANOTHER_FILE)
    project_map = {k: v for k, v in guard.project_map.items() if k != "go_modules"}
    assert guard._checker.detect_file_cycles(project_map) == [["a/a.go", "b/c.go"]]
    graph = build_dep_graph(str(guard.project_path), project_map=project_map, gitignore=None)
    assert ("b/c.go", "a/a.go") in {(e.source, e.target) for e in graph.edges}


def test_nested_module_imports_cross_modules(tmp_path):
    # The nested module reaches the module around it through its local replace (multi-language design, section 6)
    files = {
        "go.mod": GO_MOD,
        "lib/lib.go": "package lib\n",
        "examples/go.mod": "module example.com/m/examples\n\nreplace example.com/m => ../\n",
        "examples/rest/main.go": "package main\n\nimport (\n\t\"example.com/m/lib\"\n\t\"example.com/m/examples/util\"\n)\n",
        "examples/util/util.go": "package util\n",
    }
    guard = _guard(tmp_path, files)
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert edges == [("examples/rest/main.go", "examples/util/util.go"), ("examples/rest/main.go", "lib/lib.go")]


def test_nested_module_without_a_declared_link_reaches_only_its_own_module(tmp_path):
    files = {
        "go.mod": GO_MOD,
        "lib/lib.go": "package lib\n",
        "examples/go.mod": "module example.com/m/examples\n",
        "examples/rest/main.go": "package main\n\nimport (\n\t\"example.com/m/lib\"\n\t\"example.com/m/examples/util\"\n)\n",
        "examples/util/util.go": "package util\n",
    }
    guard = _guard(tmp_path, files)
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert edges == [("examples/rest/main.go", "examples/util/util.go")]


# ---------- graph.json export ----------

def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def test_graph_json_has_one_imports_link_per_target_file(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_ANOTHER_FILE)
    graph = _export(guard)
    imports = sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")
    assert imports == [("a/a.go", "b/b.go"), ("a/a.go", "b/c.go"), ("b/b_test.go", "testing"),
                       ("b/c.go", "a/a.go")]
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {"a/a.go", "b/b.go", "b/c.go"} <= file_ids


def test_graph_json_cycles_see_the_go_cycle(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_ANOTHER_FILE)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [["a/a.go", "b/c.go"]]


# ---------- vendor ----------

def test_root_vendor_directory_is_not_scanned(tmp_path):
    files = {
        "go.mod": GO_MOD,
        "main.go": "package main\n",
        "vendor/github.com/x/y/y.go": "package y\n",
        "vendor/modules.txt": "# github.com/x/y v1.0.0\n",
        "pkg/vendor/v.go": "package vendor\n",
    }
    guard = _guard(tmp_path, files)
    paths = sorted(entry["path"] for entry in guard.scan_project()["files"])
    assert paths == ["main.go", "pkg/vendor/v.go"]


def test_vendor_directory_of_a_nested_module_is_not_scanned(tmp_path):
    """go mod vendor writes vendor/ next to the go.mod of its module, so a nested module's vendor directory holds
    dependencies too; a vendor directory with no go.mod beside it is source"""
    files = {
        "go.mod": GO_MOD,
        "main.go": "package main\n",
        "tools/go.mod": "module example.com/m/tools\n",
        "tools/t.go": "package tools\n",
        "tools/vendor/github.com/x/y/y.go": "package y\n",
        "tools/vendor/modules.txt": "# github.com/x/y v1.0.0\n",
        "pkg/vendor/v.go": "package vendor\n",
    }
    guard = _guard(tmp_path, files)
    paths = sorted(entry["path"] for entry in guard.scan_project()["files"])
    assert paths == ["main.go", "pkg/vendor/v.go", "tools/t.go"]


def test_should_skip_dir_skips_vendor_next_to_a_go_mod(tmp_path):
    from headrace.source_walk import should_skip_dir, walk_source_files
    _write(tmp_path, {"tools/go.mod": "module example.com/tools\n", "tools/vendor/x/x.go": "package x\n",
                      "tools/vendor.go": "package tools\n", "pkg/vendor/v.go": "package vendor\n",
                      "pkg/go.mod/README": "a directory named go.mod is not a module file\n"})
    assert should_skip_dir(str(tmp_path / "tools"), "vendor", root=str(tmp_path), gitignore=None) is True
    assert should_skip_dir(str(tmp_path / "pkg"), "vendor", root=str(tmp_path), gitignore=None) is False
    assert should_skip_dir(str(tmp_path / "tools"), "vendors", root=str(tmp_path), gitignore=None) is False
    assert walk_source_files(tmp_path, (".go",), gitignore=None) == ["pkg/vendor/v.go", "tools/vendor.go"]
