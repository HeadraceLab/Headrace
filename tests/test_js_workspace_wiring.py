"""What reaches a workspace import through the resolver with no code of its own, one test each (design of the JS/TS
workspaces, section 5): the cycle search, the write-time finding, the diagrams, suggest_refactoring, the trend, the
graph inference of layers (generate_rules and init) and the graph.json export; and the named cases of section 6 that
concern the scan: a package .gitignore ignores, a name present in node_modules too, a manifest edited alone.
"""
import json
import os
import sys
import time

import yaml

from headrace import Headrace, cli
from headrace.scanning import ProjectScanning

from _js_workspace_cases import ENTRY_FORMS, LIST_FORM
from _js_workspace_projects import chain, tool, write_files, write_pair, write_project

CYCLE = ["packages/react/index.js", "packages/shared/index.js"]


def _guards(tmp_path, description=LIST_FORM):
    project, twin = write_pair(description, tmp_path)
    return Headrace(str(project)), Headrace(str(twin))


def test_the_cycle_search_follows_a_workspace_name(tmp_path):
    project, twin = _guards(tmp_path)
    report = tool(project, "dependency_report", detail="summary")
    assert report["summary"]["total_cycles"] == 2
    assert report["cycles"] == [CYCLE, ["react", "shared"]] == tool(twin, "dependency_report", detail="summary")["cycles"]


def test_a_write_that_closes_a_cycle_through_a_workspace_name_gets_the_finding(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    shared = root / "packages" / "shared" / "index.js"
    code = shared.read_text(encoding="utf-8")
    shared.write_text("export const value = 0;\n", encoding="utf-8")
    result = Headrace(str(root)).check_new_code("packages/shared/index.js", code)
    found = [str(v.message) for v in result.violations if v.type == "dependency_cycle"]
    assert len(found) == 1 and "packages/shared/index.js -> packages/react/index.js -> packages/shared/index.js" in found[0]
    assert not result.go_ahead


def test_the_diagrams_draw_the_edges_of_workspace_names(tmp_path):
    project, twin = _guards(tmp_path)
    drawn = project.visualize_dependencies()
    assert drawn == twin.visualize_dependencies() and drawn.count("-->") >= 5
    assert project.visualize_cycles() == twin.visualize_cycles() and "packages/react/index.js" in project.visualize_cycles()


def test_suggest_refactoring_names_the_cycle(tmp_path):
    project, twin = _guards(tmp_path)
    found = tool(project, "suggest_refactoring")
    assert found == tool(twin, "suggest_refactoring")
    assert [item["cycle"] for item in found["suggestions"] if item["type"] == "circular_dependency"] == [
        CYCLE, ["react", "shared"]]


def test_the_trend_counts_the_cycles(tmp_path):
    project, twin = _guards(tmp_path)
    counts = []
    for guard in (project, twin):
        guard.scan_project()  # a scan writes the snapshot
        counts.append(tool(guard, "scan_trend")["snapshots"][-1]["cycles"])
    assert counts == [2, 2]


def test_the_graph_inference_proposes_a_layer_per_package(tmp_path):
    project, twin = _guards(tmp_path, chain(6, 4))
    proposed = project.generate_rules(layers_from="graph")
    assert proposed["layers"] == twin.generate_rules(layers_from="graph")["layers"]
    assert len(proposed["layers"]) == 6 and any(layer.get("forbidden_dependencies") for layer in proposed["layers"])


def test_init_writes_the_layers_of_the_twin(tmp_path, monkeypatch, capsys):
    """headrace init (layers from auto: the directory names, and when they give none, the import graph)"""
    written = []
    for root in write_pair(chain(6, 4), tmp_path):
        monkeypatch.chdir(root)
        monkeypatch.setattr(sys, "argv", ["headrace", "init"])
        assert cli.main() == 0
        written.append(yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["layers"])
    assert written[0] == written[1] and sorted(layer["pattern"] for layer in written[0]) == [
        f"packages/pkg{number}/src/**" for number in range(6)]


def test_the_graph_json_export_links_file_to_file(tmp_path):
    project, twin = _guards(tmp_path)
    links = []
    for guard in (project, twin):
        assert guard.sync("export")["success"]
        graph = json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
        links.append(sorted((link["source"], link["target"]) for link in graph["links"]
                            if link["relation"] == "imports"))
    assert links[0] == links[1]
    assert ("apps/web/src/main.ts", "packages/ui/src/index.ts") in links[0]
    assert ("apps/web/src/main.ts", "lodash") in links[0]


# ---------- the scan: ignored packages, node_modules, a manifest edited alone ----------

def test_a_package_gitignore_ignores_is_none_and_its_imports_stay_as_they_were(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    (root / ".gitignore").write_text("packages/ui/\n", encoding="utf-8")
    guard = Headrace(str(root))
    scan = guard.scan_project()
    assert "packages/ui" not in scan["js_workspaces"]["packages"]
    assert guard._checker.file_import_edges(scan) == [edge for edge in LIST_FORM.edges if "packages/ui/" not in edge[1]]
    assert guard.dep_checker.layer_of_import("apps/web/src/main.ts", "@acme/ui", scan) == "unknown"


def test_a_name_present_in_node_modules_too_is_the_workspace_package(tmp_path):
    root = write_project(ENTRY_FORMS, tmp_path)
    assert (root / "node_modules" / "str" / "index.js").is_file()
    guard = Headrace(str(root))
    scan = guard.scan_project()
    assert not [directory for directory in scan["js_workspaces"]["packages"] if "node_modules" in directory]
    assert ("packages/user/index.ts", "packages/str/source/main.js") in guard._checker.file_import_edges(scan)


def _later(path) -> None:
    later = time.time() + 5
    os.utime(path, (later, later))


def test_a_manifest_edited_alone_rebuilds_the_scan_results(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    scanning = ProjectScanning(root, "javascript", gitignore=None)
    first = scanning.project_map
    signed = {item[0] for item in scanning._manifest_signature}
    assert {"package.json", "packages/ui/package.json", "apps/web/package.json"} <= signed
    manifest = root / "packages" / "ui" / "package.json"
    manifest.write_text(json.dumps({"name": "@acme/renamed"}), encoding="utf-8")
    _later(manifest)
    assert scanning._manifests_changed()
    second = scanning.project_map
    assert second is not first and second["js_workspaces"]["packages"]["packages/ui"]["name"] == "@acme/renamed"
    # a pnpm-workspace.yaml and a lerna.json that appear are seen too
    (root / "pnpm-workspace.yaml").write_text("packages:\n  - extra/*\n", encoding="utf-8")
    assert scanning._manifests_changed()
    assert scanning.project_map["js_workspaces"]["roots"][""]["globs"] == ["packages/*", "apps/*", "extra/*"]
    (root / "lerna.json").write_text(json.dumps({"packages": ["more/*"]}), encoding="utf-8")
    assert scanning._manifests_changed()


def test_a_running_guard_follows_a_manifest_edited_alone(tmp_path):
    """As a running MCP server holds one guard: the next call sees the edit"""
    root = write_project(LIST_FORM, tmp_path)
    guard = Headrace(str(root))
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 2
    assert tool(guard, "check_dependency", source="packages/shared/index.js", target="react")["is_forbidden"]
    manifest = root / "packages" / "react" / "package.json"
    manifest.write_text(json.dumps({"name": "react-renamed"}), encoding="utf-8")
    _later(manifest)
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 0
    assert not tool(guard, "check_dependency", source="packages/shared/index.js", target="react")["is_forbidden"]


def test_a_project_without_workspaces_carries_no_key_and_resolves_as_before(tmp_path):
    root = write_files(tmp_path, {"package.json": {"name": "app", "main": "src/main.js"},
                                  "src/main.js": 'import x from "app"; import y from "src/util";\n',
                                  "src/util.js": "export default 1;\n"})
    guard = Headrace(str(root))
    scan = guard.scan_project()
    assert "js_workspaces" not in scan and guard._checker.file_import_edges(scan) == []
