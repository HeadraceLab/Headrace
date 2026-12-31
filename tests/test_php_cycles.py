"""PHP dependencies between files: a use import is resolved through the autoload index of the project's Composer
packages (see test_php_packages_resolution.py) to the file a PSR-4 or PSR-0 prefix or the classmap gives a class, or to
the files that declare a function or constant, and an include to the file relative to the importer. File-level cycles,
dependency_report, visualize_dependencies, visualize --type cycles, the dependency graph and the graph.json imports
links follow from those edges, as for Go, the JVM and Rust: external imports (vendor/ packages, global classes,
global functions) reach no file and graph.json keeps their import string as the link target; an internal import that
names nothing found gives no link (design section 2.3)."""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager

COMPOSER = json.dumps({"name": "acme/app", "autoload": {"psr-4": {"App\\": "src/"}}})
A, B, C = "src/A.php", "src/B.php", "src/Lib/c.php"

SINGLE = {
    "composer.json": COMPOSER,
    A: "<?php\nnamespace App;\n\nuse App\\B;\nuse Monolog\\Logger;\nuse App\\Missing;\n\nclass A {}\n",
    B: ("<?php\nnamespace App;\n\nuse App\\{A, Lib\\Gone};\nuse function App\\Lib\\helper;\nuse Exception;\n\n"
        "class B {}\n"),
    C: "<?php\nnamespace App\\Lib;\n\nrequire_once __DIR__ . '/../B.php';\nrequire './missing.php';\n\nfunction helper() {}\n",
}

# Two nested packages of a monorepo whose classes import each other
CORE, WEB = "packages/core/src/User.php", "packages/web/src/Handler.php"
MONOREPO = {
    # the root declares its packages as path repositories, so each package sees the other (multi-language design,
    # section 6: an unrelated sibling package would be external)
    "composer.json": json.dumps({"name": "acme/mono", "repositories": [{"type": "path", "url": "packages/*"}]}),
    "packages/core/composer.json": json.dumps({"name": "acme/core", "autoload": {"psr-4": {"Core\\": "src/"}}}),
    CORE: "<?php\nnamespace Core;\n\nuse Web\\Handler;\n\nclass User {}\n",
    "packages/web/composer.json": json.dumps({"name": "acme/web", "autoload": {"psr-4": {"Web\\": "src/"}}}),
    WEB: "<?php\nnamespace Web;\n\nuse Core\\User;\n\nclass Handler {}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="php")


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- File-level edges and cycles ----------

def test_use_imports_and_includes_are_file_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    assert guard.project_map["imports"][B] == ["App\\A", "App\\Lib\\Gone", "function:App\\Lib\\helper", "Exception"]
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(A, B), (B, A), (B, C), (C, B)]


def test_a_cycle_between_two_classes_is_reported(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["file_cycles"] == [[A, B]] or report["file_cycles"] == [[B, C]]
    assert len(report["file_cycles"]) == 1 and report["total_cycles"] == 1


def test_dependency_report_counts_the_files_and_the_imports(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["total_files"] == 3
    # a: three use imports; b: four (the group expanded); c: two includes
    assert report["total_imports"] == 9


def test_nested_packages_importing_each_other_form_a_cycle(tmp_path):
    guard = _guard(tmp_path, MONOREPO)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(CORE, WEB), (WEB, CORE)]
    assert guard.get_dependency_report()["file_cycles"] == [[CORE, WEB]]


# ---------- The dependency graph and the visualizations ----------

def test_dep_graph_edges_agree_with_the_file_import_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == sorted(
        guard._checker.file_import_edges(guard.project_map))


def test_dep_graph_of_a_project_path_scans_it(tmp_path):
    graph = build_dep_graph(str(_write(tmp_path, MONOREPO)), gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(CORE, WEB), (WEB, CORE)]


def test_visualize_dependencies_and_cycles_draw_the_php_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    assert guard._checker.visualize_dependencies(guard.project_map).count("-->") == 4
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)


def test_the_cli_visualizes_the_php_cycle(tmp_path, capsys):
    from unittest.mock import patch
    from headrace.cli import main
    root = _write(tmp_path, SINGLE)
    with patch("sys.argv", ["headrace", "visualize", str(root), "--type", "cycles"]):
        code = main()
    out = capsys.readouterr().out
    assert code == 0 and "File cycle 1" in out and "src/B.php" in out


# ---------- graph.json export ----------

def test_graph_json_links_internal_imports_to_file_nodes_and_keeps_external_names(tmp_path):
    graph = _export(_guard(tmp_path, SINGLE))
    # App\Missing, App\Lib\Gone and ./missing.php name nothing inside the project: no link; Monolog\Logger and
    # Exception are external: their names are kept
    assert _import_links(graph) == sorted([(A, B), (A, "Monolog\\Logger"), (B, A), (B, "Exception"), (B, C), (C, B)])
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {A, B, C} <= file_ids


def test_graph_json_cycles_see_the_php_cycle(tmp_path):
    guard = _guard(tmp_path, MONOREPO)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [[CORE, WEB]]


# ---------- The README's cases (for the guards of test_readme_cycle_languages.py and test_readme_graph_json_claims.py) ----------

# A views <-> services cycle under the default layers (src/views/**, src/services/**), through use App\... and PSR-4
README_CYCLE = {
    "composer.json": COMPOSER,
    "src/views/Page.php": "<?php\nnamespace App\\views;\n\nuse App\\services\\Mailer;\n\nclass Page {}\n",
    "src/services/Mailer.php": "<?php\nnamespace App\\services;\n\nuse App\\views\\Page;\n\nclass Mailer {}\n",
}

README_GRAPH = {
    "composer.json": COMPOSER,
    "src/Alpha.php": "<?php\nnamespace App;\n\nuse function App\\Beta\\run_b;\n\nfunction run_a() { return run_b(); }\n",
    "src/Beta.php": "<?php\nnamespace App\\Beta;\n\nuse function App\\run_a;\n\nfunction run_b() { return 1; }\n",
}


def test_file_and_layer_cycles_under_the_default_layers(tmp_path):
    report = Headrace(str(_write(tmp_path, README_CYCLE)), language="php").get_dependency_report()
    assert report["file_cycles"] == [["src/services/Mailer.php", "src/views/Page.php"]]
    assert report["layer_cycles"] == [["services", "views"]]


@pytest.mark.parametrize("files", [README_CYCLE, README_GRAPH], ids=["cycle", "graph"])
def test_graph_json_import_edges_point_to_file_nodes(tmp_path, files):
    graph = _export(Headrace(str(_write(tmp_path, files)), language="php"))
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    imports = [link for link in graph["links"] if link["relation"] == "imports"]
    assert len(imports) == 2
    assert [link["target"] for link in imports if link["target"] not in file_ids] == []


# ---------- Includes resolve to the exact relative path ----------

INCLUDES = {
    "composer.json": COMPOSER,
    "src/php/M.php": "<?php\nnamespace App\\php;\n\nrequire __DIR__ . '/../js/thing';\nrequire '../js/other';\n",
    "src/js/thing.js": "import m from '../php/M.php';\nexport default m;\n",
    "src/js/other.ts": "import m from '../php/M.php';\nexport const x = m;\n",
}


def test_an_extensionless_include_gives_no_edge_and_no_cycle(tmp_path):
    guard = _guard(tmp_path, INCLUDES)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [
        ("src/js/other.ts", "src/php/M.php"), ("src/js/thing.js", "src/php/M.php")]
    assert guard.get_dependency_report()["file_cycles"] == []
    from headrace.sync import ImportResolver, ResolutionContext
    context = ResolutionContext.from_project_map(guard.project_map, guard.project_path)
    resolver = ImportResolver([entry["path"] for entry in guard.project_map["files"]], context=context)
    assert resolver.resolve_targets("src/php/M.php", "../js/thing") == []
    assert resolver.resolve("src/php/M.php", "../js/thing") == "../js/thing"
    assert resolver.resolve("src/php/M.php", "../js/thing.js") == "src/js/thing.js"


def test_an_extensionless_include_gives_no_graph_json_link(tmp_path):
    graph = _export(_guard(tmp_path, INCLUDES))
    assert _import_links(graph) == [("src/js/other.ts", "src/php/M.php"), ("src/js/thing.js", "src/php/M.php")]


CLASSMAP_ONLY = {
    "composer.json": json.dumps({"autoload": {"classmap": ["src/"], "files": ["lib/Helpers.php"]}}),
    "src/Event/Telemetry/Info.php": "<?php\nnamespace Acme\\Event\\Telemetry;\n\nfinal class Info {}\n",
    "src/Event/Finished.php": ("<?php\nnamespace Acme\\Event;\n\nuse Acme\\Event\\Telemetry;\nuse Acme\\Util\\Helper;\n"
                               "use Exception;\n\nfinal class Finished {}\n"),
    "lib/Helpers.php": "<?php\nnamespace Acme\\Util;\n\nfinal class Helper {}\n",
}


def test_graph_json_of_a_classmap_only_project_links_the_files_class_and_no_own_namespace(tmp_path):
    graph = _export(_guard(tmp_path, CLASSMAP_ONLY))
    assert _import_links(graph) == [("src/Event/Finished.php", "Exception"),
                                    ("src/Event/Finished.php", "lib/Helpers.php")]
