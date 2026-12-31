"""Swift dependencies between files: the imports and the referenced type names of each .swift file resolve through
the module index (test_swift_resolution*.py) to the files declaring the types it references. File-level cycles,
dependency_report, visualize --type cycles, the dependency graph and the graph.json imports links follow from those
edges, and also from the links within one module that no import names, so Swift file cycles include references
within one module (two types of one module referencing each other are one cycle, idiomatic Swift; finding 23).
External imports reach no file and graph.json keeps their string as the link target; an own import that names
nothing found, or a module the importer does not see, gives no link (design 2.3). An edit of Package.swift alone
rebuilds the scan results (the manifest signature)."""
import json
import os
from pathlib import Path

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.sync import SyncManager

MANIFEST = '''let package = Package(name: "Shop", targets: [
    .target(name: "Model"),
    .target(name: "Service", dependencies: ["Model", "CZlib"]),
    .target(name: "CZlib"),
    .target(name: "Admin"),
])
'''
A, B, C = "Sources/Model/Order.swift", "Sources/Model/OrderItem.swift", "Sources/Service/Pricing.swift"

SINGLE = {
    "Package.swift": MANIFEST,
    # Order and OrderItem share the module Model: they link without an import
    A: "import Foundation\n\npublic struct Order {\n    let items: [OrderItem]\n}\n",
    B: "public struct OrderItem {\n    let owner: Order?\n}\n",
    C: ("import Model\nimport CZlib\nimport Admin\nimport Logging\n\nstruct Pricing {\n"
        "    func price(_ order: Order) -> Int { 0 }\n}\n"),
    "Sources/CZlib/include/zlib.h": "int z;\n",
    "Sources/Admin/Panel.swift": "public struct Panel {}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="swift")


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- File-level edges and cycles ----------

def test_imports_and_same_module_references_are_file_edges(tmp_path):
    """Mutant: leave the implicit targets out of core.file_import_edges (the within-module cycle vanishes)"""
    guard = _guard(tmp_path, SINGLE)
    assert guard.project_map["imports"][C] == ["Model", "CZlib", "Admin", "Logging"]
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(A, B), (B, A), (C, A)]


def test_a_type_used_as_an_extension_argument_or_named_like_a_generic_parameter_is_linked(tmp_path):
    """R2B-1 = R2R-1 = R2R-2 (Addendum 7): TCA's GameCore.swift links Three.swift through `extension Three<...>` and
    `var board: Three<...>`; Alamofire's Session.swift links the typealias Parameters it also uses as a generic
    parameter name elsewhere, and its tests link the class Interceptor (mutant: generic names left out file-wide)"""
    manifest = 'let package = Package(name: "P", targets: [.target(name: "GameCore"), .testTarget(name: "GameCoreTests", dependencies: ["GameCore"])])\n'
    files = {
        "Package.swift": manifest,
        "Sources/GameCore/Three.swift": "public struct Three<Element> {\n  var first: Element\n}\n",
        "Sources/GameCore/GameCore.swift": ("public struct Game {\n  var board: Three<Three<Int?>> = .empty\n}\n"
                                            "extension Three<Three<Int?>> {\n  static let empty = Self()\n}\n"),
        "Sources/GameCore/Encoding.swift": "public typealias Parameters = [String: Any]\npublic class Interceptor {}\n",
        "Sources/GameCore/Session.swift": ("struct Session {\n  func request(_ p: Parameters?) {}\n"
                                           "  func encode<Parameters: Encodable>(_ p: Parameters) {}\n}\n"),
        "Tests/GameCoreTests/InterceptorTests.swift": (
            "@testable import GameCore\nlet i = Interceptor()\n"
            "final class Inspector<Interceptor: AnyObject> {\n  let wrapped: Interceptor? = nil\n}\n"),
    }
    guard = _guard(tmp_path, files)
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert ("Sources/GameCore/GameCore.swift", "Sources/GameCore/Three.swift") in edges
    assert ("Sources/GameCore/Session.swift", "Sources/GameCore/Encoding.swift") in edges
    assert ("Tests/GameCoreTests/InterceptorTests.swift", "Sources/GameCore/Encoding.swift") in edges


def test_a_cycle_within_one_module_is_reported(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["file_cycles"] == [[A, B]] and report["total_cycles"] == 1


def test_modules_depending_on_each_other_form_a_cycle(tmp_path):
    manifest = ('let package = Package(name: "p", targets: [.target(name: "Core", dependencies: ["Web"]), '
                '.target(name: "Web", dependencies: ["Core"])])')
    core, web = "Sources/Core/User.swift", "Sources/Web/Handler.swift"
    guard = _guard(tmp_path, {"Package.swift": manifest,
                              core: "import Web\npublic struct User { let h: Handler }\n",
                              web: "import Core\npublic struct Handler { let u: User }\n"})
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(core, web), (web, core)]
    assert guard.get_dependency_report()["file_cycles"] == [[core, web]]


def test_the_dependency_graph_agrees_with_the_file_edges(tmp_path):
    """Mutant: leave the implicit targets out of dep_graph.build_dep_graph"""
    guard = _guard(tmp_path, SINGLE)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(A, B), (B, A), (C, A)]


def test_visualize_cycles_draws_the_module_cycle(tmp_path, capsys):
    from unittest.mock import patch
    from headrace.cli import main
    guard = _guard(tmp_path, SINGLE)
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)
    with patch("sys.argv", ["headrace", "visualize", str(tmp_path), "--type", "cycles"]):
        code = main()
    out = capsys.readouterr().out
    assert code == 0 and "File cycle 1" in out and B in out


# ---------- graph.json ----------

def test_graph_json_links_resolved_files_and_external_strings_only(tmp_path):
    """External imports (Foundation, Logging, the C target CZlib) keep their string; Admin is own but not visible
    (no link); Model links to the file declaring the referenced type, and the implicit links are file links too
    (mutant: leave the implicit targets out of DataSync._to_graph_json)"""
    graph = _export(_guard(tmp_path, SINGLE))
    assert _import_links(graph) == sorted([(A, B), (A, "Foundation"), (B, A), (C, A), (C, "CZlib"), (C, "Logging")])


# ---------- the manifest signature ----------

def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_a_manifest_edit_alone_rebuilds_the_scan_results(tmp_path):
    """No .swift file changes: Service stops depending on Model, so Pricing's import of Model resolves to nothing
    (mutant: no signature hook for Swift, the old model stays)"""
    guard = _guard(tmp_path, SINGLE)
    assert (C, A) in guard._checker.file_import_edges(guard.scan_project())
    manifest = tmp_path / "Package.swift"
    manifest.write_text(MANIFEST.replace('dependencies: ["Model", "CZlib"]', 'dependencies: ["CZlib"]'),
                        encoding="utf-8")
    _touch(manifest)
    project_map = guard.scan_project()
    assert project_map["swift_packages"]["packages"]["."]["targets"]["Service"]["dependencies"] == ["CZlib"]
    assert (C, A) not in guard._checker.file_import_edges(project_map)


def test_a_same_size_manifest_edit_rebuilds_the_scan_results(tmp_path):
    """TDD-9: an edit in place that keeps the size (Model -> Admin) and moves the mtime rebuilds the results (mutant:
    the signature without the mtime)"""
    guard = _guard(tmp_path, SINGLE)
    assert (C, A) in guard._checker.file_import_edges(guard.scan_project())
    manifest = tmp_path / "Package.swift"
    size = manifest.stat().st_size
    manifest.write_text(MANIFEST.replace('dependencies: ["Model", "CZlib"]', 'dependencies: ["Admin", "CZlib"]'),
                        encoding="utf-8")
    assert manifest.stat().st_size == size
    _touch(manifest)
    project_map = guard.scan_project()
    assert project_map["swift_packages"]["packages"]["."]["targets"]["Service"]["dependencies"] == ["Admin", "CZlib"]
    assert (C, A) not in guard._checker.file_import_edges(project_map)


def test_a_new_variant_manifest_rebuilds_the_scan_results(tmp_path):
    """Package@swift-*.swift variants are watched (not read): adding one rebuilds the results"""
    guard = _guard(tmp_path, SINGLE)
    first = guard.scan_project()
    (tmp_path / "Package@swift-5.9.swift").write_text(MANIFEST, encoding="utf-8")
    assert guard.scan_project() is not first


def test_dependencies_bound_in_a_let_give_the_import_its_edge(tmp_path):
    """Leftover row 15: `let deps: [Target.Dependency] = ["Core"]` and `.target(name: "App", dependencies: deps)`:
    App sees Core, so its `import Core` links a.swift to c.swift as when the array is written in place (mutant: a
    bound dependencies: array left unread, no edge)"""
    files = {"Package.swift": 'let deps: [Target.Dependency] = ["Core"]\nlet package = Package(name: "P", targets: '
                              '[.target(name: "Core"), .target(name: "App", dependencies: deps)])\n',
             "Sources/Core/c.swift": "public struct Engine {}\n",
             "Sources/App/a.swift": "import Core\nlet e = Engine()\n"}
    guard = _guard(tmp_path, files)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [("Sources/App/a.swift", "Sources/Core/c.swift")]
