"""C# dependencies between files: the usings and the referenced type names of each .cs file resolve through the
project index (test_csharp_resolution.py) to the files declaring the types it references. File-level cycles,
dependency_report, visualize_dependencies, visualize --type cycles, the dependency graph and the graph.json imports
links follow from those edges, as for Go, the JVM, Rust and PHP, and also from the links no using of the file names
(the enclosing namespaces, the global namespace, the project's global usings), so C# file cycles include references
within one namespace, which Java and Kotlin do not record (review finding 18). External usings reach no file and
graph.json keeps their string as the link target; an internal using that names nothing found gives no link (design
section 2.3)."""
import json
from pathlib import Path

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager

SDK = '<Project Sdk="Microsoft.NET.Sdk">{body}</Project>\n'
A, B, C = "src/App/Order.cs", "src/App/OrderItem.cs", "src/App/Services/Pricing.cs"

SINGLE = {
    "src/App/App.csproj": SDK.format(body=""),
    # Order and OrderItem share the namespace App: they link without a using
    A: "using System.Linq;\nusing App.Missing;\n\nnamespace App;\n\npublic class Order { OrderItem item; }\n",
    B: "using App.Services;\nusing Newtonsoft.Json;\n\nnamespace App;\n\npublic class OrderItem { Order owner; Pricing p; }\n",
    C: "namespace App.Services;\n\npublic class Pricing { OrderItem item; }\n",
}

# Two projects that reference each other (a reference cycle the SDK would refuse, read as written)
CORE, WEB = "src/Core/User.cs", "src/Web/Handler.cs"
TWO = {
    "src/Core/Core.csproj": SDK.format(body='<ItemGroup><ProjectReference Include="..\\Web\\Web.csproj" /></ItemGroup>'),
    CORE: "using Web;\nnamespace Core;\npublic class User { Handler h; }\n",
    "src/Web/Web.csproj": SDK.format(body='<ItemGroup><ProjectReference Include="..\\Core\\Core.csproj" /></ItemGroup>'),
    WEB: "using Core;\nnamespace Web;\npublic class Handler { User u; }\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="csharp")


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- File-level edges and cycles ----------

def test_usings_and_enclosing_namespace_references_are_file_edges(tmp_path):
    """Mutant: leave the implicit targets out of the file edges (A -> B and the within-namespace cycle vanish)"""
    guard = _guard(tmp_path, SINGLE)
    assert guard.project_map["imports"][B] == ["App.Services", "Newtonsoft.Json"]
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(A, B), (B, A), (B, C), (C, B)]


def test_a_cycle_within_one_namespace_is_reported(tmp_path):
    report = _guard(tmp_path, SINGLE).get_dependency_report()
    assert report["file_cycles"] in ([[A, B]], [[B, C]]) and report["total_cycles"] == 1


def test_projects_referencing_each_other_form_a_cycle(tmp_path):
    guard = _guard(tmp_path, TWO)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(CORE, WEB), (WEB, CORE)]
    assert guard.get_dependency_report()["file_cycles"] == [[CORE, WEB]]


def test_a_project_a_file_does_not_see_gives_no_edge(tmp_path):
    files = {**TWO, "src/Core/Core.csproj": SDK.format(body="")}
    guard = _guard(tmp_path, files)
    assert guard._checker.file_import_edges(guard.project_map) == [(WEB, CORE)]


# ---------- The dependency graph and the visualizations ----------

def test_dep_graph_edges_agree_with_the_file_import_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == sorted(
        guard._checker.file_import_edges(guard.project_map))


def test_dep_graph_of_a_project_path_scans_it(tmp_path):
    graph = build_dep_graph(str(_write(tmp_path, TWO)), gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(CORE, WEB), (WEB, CORE)]


def test_visualize_dependencies_and_cycles_draw_the_csharp_edges(tmp_path):
    guard = _guard(tmp_path, SINGLE)
    assert guard._checker.visualize_dependencies(guard.project_map).count("-->") == 4
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)


def test_the_cli_visualizes_the_csharp_cycle(tmp_path, capsys):
    from unittest.mock import patch
    from headrace.cli import main
    root = _write(tmp_path, {**SINGLE, "App.csproj": SDK.format(body="")})
    with patch("sys.argv", ["headrace", "visualize", str(root), "--type", "cycles"]):
        code = main()
    out = capsys.readouterr().out
    assert code == 0 and "File cycle 1" in out and "src/App/OrderItem.cs" in out


# ---------- graph.json export ----------

def test_graph_json_links_internal_usings_to_file_nodes_and_keeps_external_names(tmp_path):
    """App.Missing names nothing inside the project (App is declared, App.Missing is not: external by the own rule,
    so its string is kept); System.Linq and Newtonsoft.Json are external; the within-namespace links point at the
    files; mutant: keep every unresolved using"""
    graph = _export(_guard(tmp_path, SINGLE))
    assert _import_links(graph) == sorted([(A, B), (A, "System.Linq"), (A, "App.Missing"), (B, A), (B, C),
                                           (B, "Newtonsoft.Json"), (C, B)])
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {A, B, C} <= file_ids


def test_graph_json_gives_an_internal_using_without_a_referenced_type_no_link(tmp_path):
    files = {**SINGLE, A: "using App.Services;\nnamespace App;\npublic class Order { }\n"}
    assert (A, "App.Services") not in _import_links(_export(_guard(tmp_path, files)))


def test_graph_json_cycles_see_the_csharp_cycle(tmp_path):
    guard = _guard(tmp_path, TWO)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [[CORE, WEB]]
