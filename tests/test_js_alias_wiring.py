"""What reaches an alias import (design of the JS/TS import aliases, sections 1, 2, 5 and 6): the user's view of
section 1; through the resolver with no code of its own, one test each (the cycle search, the write-time finding, the
diagrams, suggest_refactoring, the trend, the graph inference of generate_rules and init, the graph.json export); the
layer check (the no-file case, the guard of baseUrl and of a pattern that is * alone, check_dependency,
forbidden_packages as written); the three ways a checker gets its context (scan results, a scope that leaves the
target out, no scan results); the scan result's key; a configuration and an extended file edited alone, a generated
file that appears, in a running guard too; an unreadable configuration; the workspace switch off.
"""
import json
import os
import sys
import time

import yaml

from headrace import Headrace, cli
from headrace.scanning import ProjectScanning
from headrace.sync import DataSync

from _js_alias_cases import NEXT, NUXT, NX
from _js_workspace_projects import Description, Import, Layer, rules_text, tool, write_files, write_pair, write_project

LAYER_FINDING = "dependency from the '{0}' layer on the '{1}' layer is forbidden ({2})"
NEXT_CYCLE = ["src/components/Button.tsx", "src/lib/db.ts"]


def _dependency(result):
    return sorted(str(v.message) for v in result.violations if v.type == "dependency")


def _guards(tmp_path, description=NEXT):
    project, twin = write_pair(description, tmp_path)
    return Headrace(str(project)), Headrace(str(twin))


def _later(path) -> None:
    later = time.time() + 5
    os.utime(path, (later, later))


# ---------- section 1: what the user sees ----------

def test_the_next_js_project_of_section_1_fails_on_the_layer_finding(tmp_path, monkeypatch, capsys):
    root = write_project(NEXT, tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--no-baseline"])
    assert cli.main() == 1
    out = capsys.readouterr().out
    assert "Layer violations by pair: lib -> components 1" in out
    assert ("[dependency] (src/lib/db.ts:1) " + LAYER_FINDING.format("lib", "components", "@/components/Button")) in out


def test_check_dependency_answers_an_alias_by_its_layer(tmp_path):
    guard = Headrace(str(write_project(NEXT, tmp_path)))
    answer = tool(guard, "check_dependency", source="src/lib/db.ts", target="@/components/Button")
    assert (answer["target_layer"], answer["is_forbidden"], answer["target"]) == ("components", True,
                                                                                  "@/components/Button")
    # an alias that names no file yet is judged by its first candidate a layer matches
    assert tool(guard, "check_dependency", source="src/lib/db.ts", target="@/components/Later")["is_forbidden"]
    # a path of the project is still read as a path, and a package stays unknown
    assert tool(guard, "check_dependency", source="src/lib/db.ts", target="src/app/page.tsx")["target_layer"] == "app"
    assert tool(guard, "check_dependency", source="src/lib/db.ts", target="react")["target_layer"] == "unknown"


def test_the_cycle_search_follows_an_alias(tmp_path):
    project, twin = _guards(tmp_path)
    report = tool(project, "dependency_report", detail="summary")
    assert report["summary"]["total_cycles"] == 2
    assert report["cycles"] == [NEXT_CYCLE, ["components", "lib"]] == tool(
        twin, "dependency_report", detail="summary")["cycles"]


def test_a_write_that_closes_a_cycle_through_an_alias_gets_the_finding(tmp_path):
    root = write_project(NEXT, tmp_path)
    db = root / "src" / "lib" / "db.ts"
    code = db.read_text(encoding="utf-8")
    db.write_text("export const value = 0;\n", encoding="utf-8")
    result = Headrace(str(root)).check_new_code("src/lib/db.ts", code)
    found = [str(v.message) for v in result.violations if v.type == "dependency_cycle"]
    assert len(found) == 1 and "src/lib/db.ts -> src/components/Button.tsx -> src/lib/db.ts" in found[0]
    assert not result.go_ahead


def test_the_diagrams_draw_the_edges_of_aliases(tmp_path):
    project, twin = _guards(tmp_path)
    drawn = project.visualize_dependencies()
    assert drawn == twin.visualize_dependencies() and drawn.count("-->") == 5
    assert project.visualize_cycles() == twin.visualize_cycles() and "src/lib/db.ts" in project.visualize_cycles()


def test_suggest_refactoring_names_the_cycle(tmp_path):
    project, twin = _guards(tmp_path)
    found = tool(project, "suggest_refactoring")
    assert found == tool(twin, "suggest_refactoring")
    assert [item["cycle"] for item in found["suggestions"] if item["type"] == "circular_dependency"] == [
        NEXT_CYCLE, ["components", "lib"]]


def test_the_trend_counts_the_cycles(tmp_path):
    counts = []
    for guard in _guards(tmp_path):
        guard.scan_project()  # a scan writes the snapshot
        counts.append(tool(guard, "scan_trend")["snapshots"][-1]["cycles"])
    assert counts == [2, 2]


def alias_chain(libs: int, files: int) -> Description:
    """An Nx-like project: tsconfig.base.json maps @chain/lib<n> to its entry, each lib's files import the lib before
    theirs by its alias, and its entry exports its own files by relative paths"""
    paths = {f"@chain/lib{number}": [f"libs/lib{number}/src/index.ts"] for number in range(libs)}
    manifests = {"tsconfig.json": {"compilerOptions": {"baseUrl": ".", "paths": paths}}}
    imports = []
    for number in range(libs):
        for part in range(files):
            importer = f"libs/lib{number}/src/lib/part{part}.ts"
            imports.append(Import(f"libs/lib{number}/src/index.ts", f"./lib/part{part}", None, "export"))
            if number:
                imports.append(Import(importer, f"@chain/lib{number - 1}", f"libs/lib{number - 1}/src/index.ts"))
    return Description("alias_chain", manifests, tuple(imports),
                       others=tuple(f"libs/lib0/src/lib/part{part}.ts" for part in range(files)))


def test_the_graph_inference_proposes_a_layer_per_library(tmp_path):
    project, twin = _guards(tmp_path, alias_chain(6, 4))
    proposed = project.generate_rules(layers_from="graph")
    assert proposed["layers"] == twin.generate_rules(layers_from="graph")["layers"]
    assert len(proposed["layers"]) == 6 and any(layer.get("forbidden_dependencies") for layer in proposed["layers"])


def test_init_writes_the_layers_of_the_twin(tmp_path, monkeypatch):
    written = []
    for root in write_pair(alias_chain(6, 4), tmp_path):
        monkeypatch.chdir(root)
        monkeypatch.setattr(sys, "argv", ["headrace", "init"])
        assert cli.main() == 0
        written.append(yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["layers"])
    assert written[0] == written[1] and sorted(layer["pattern"] for layer in written[0]) == [
        f"libs/lib{number}/src/**" for number in range(6)]


def test_the_graph_json_export_links_file_to_file_and_keeps_a_package_s_string(tmp_path):
    links = []
    for guard in _guards(tmp_path):
        assert guard.sync("export")["success"]
        graph = json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
        links.append(sorted((link["source"], link["target"]) for link in graph["links"]
                            if link["relation"] == "imports"))
    assert links[0] == links[1]
    assert ("src/lib/db.ts", "src/components/Button.tsx") in links[0]
    assert ("src/components/Button.tsx", "react") in links[0]


# ---------- the layer check ----------

def test_an_alias_that_names_no_file_is_judged_by_the_first_candidate_a_layer_matches(tmp_path):
    root = write_project(NEXT, tmp_path)
    guard = Headrace(str(root))
    code = 'import { later } from "@/components/NotYet";\nexport const v = later;\n'
    result = guard.check_new_code("src/lib/new.ts", code)
    assert _dependency(result) == [LAYER_FINDING.format("lib", "components", "@/components/NotYet")]
    (root / "src" / "lib" / "new.ts").write_text(code, encoding="utf-8")
    scan = guard.scan_project()
    assert not [edge for edge in guard._checker.file_import_edges(scan) if edge[0] == "src/lib/new.ts"]
    links = {(link["source"], link["target"]) for link in DataSync(str(root))._import_links(scan)}
    assert ("src/lib/new.ts", "@/components/NotYet") in links


def _guarded(tmp_path, options):
    return Headrace(str(write_files(tmp_path, {
        "tsconfig.json": {"compilerOptions": options},
        "src/utils/format.ts": "export const f = 1;\n", "src/main.ts": "export const m = 1;\n",
        "app/page.ts": 'import React from "react";\nimport { g } from "utils/none";\nimport { m } from "main/x";\n',
        ".headrace/rules.yaml": rules_text((Layer("own", "src/**"), Layer("app", "app/**", ("own",))))})))


def test_a_candidate_of_base_url_counts_only_when_its_first_segment_names_a_directory_or_file_of_the_base(tmp_path):
    for name, options in (("base", {"baseUrl": "src"}), ("star", {"paths": {"*": ["./src/*"]}})):
        guard = _guarded(tmp_path / name, options)
        checker = guard.dep_checker
        assert checker.layer_of_import("app/page.ts", "react", guard.project_map) == "unknown", name
        assert checker.layer_of_import("app/page.ts", "utils/none", guard.project_map) == "own", name
        assert checker.layer_of_import("app/page.ts", "main/x", guard.project_map) == "own", name
        assert _dependency(guard.check_file("app/page.ts")) == sorted([
            LAYER_FINDING.format("app", "own", "utils/none"), LAYER_FINDING.format("app", "own", "main/x")]), name


def _with_packages(root, top=(), layer_packages=None):
    rules = root / ".headrace" / "rules.yaml"
    text = rules.read_text(encoding="utf-8")
    for name, packages in (layer_packages or {}).items():
        text = text.replace(f"  - name: {name}\n", f"  - name: {name}\n    forbidden_packages: [{', '.join(packages)}]\n")
    if top:
        text += "forbidden_packages: [" + ", ".join(f'"{name}"' for name in top) + "]\n"
    rules.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_forbidden_packages_judges_an_alias_as_written_beside_the_layer_finding(tmp_path):
    """The four package findings main gives (the design's three, and the type-only import this project adds), and the
    layer finding beside them"""
    guard = _with_packages(write_project(NEXT, tmp_path), top=("@/lib",))
    found = []
    for path in ("src/app/page.tsx", "src/components/Button.tsx", "src/lib/db.ts"):
        found += _dependency(guard.check_file(path))
    assert sorted(found) == sorted([
        "no file may import the package '@/lib' (imported as '@/lib/db')",
        "no file may import the package '@/lib' (imported as '@/lib/db')",
        "no file may import the package '@/lib' (imported as '@/lib/types')",
        "no file may import the package '@/lib' (imported as '@/lib')",
        LAYER_FINDING.format("lib", "components", "@/components/Button")])


def test_a_hash_import_is_never_judged_by_forbidden_packages(tmp_path):
    from _js_alias_cases import IMPORTS
    guard = _with_packages(write_project(IMPORTS, tmp_path), top=("#db", "#dep"))
    assert not [message for message in _dependency(guard.check_file("src/app.js")) if "package" in message]


def test_a_scope_that_leaves_the_target_out_still_resolves_the_alias(tmp_path):
    root = write_project(NEXT, tmp_path)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + 'scope: ["src/lib/**"]\n', encoding="utf-8")
    guard = Headrace(str(root))
    assert [entry["path"] for entry in guard.scan_project()["files"]] == ["src/lib/db.ts", "src/lib/index.ts",
                                                                          "src/lib/types.ts"]
    assert _dependency(guard.check_file("src/lib/db.ts")) == [
        LAYER_FINDING.format("lib", "components", "@/components/Button")]
    assert guard.dep_checker.layer_of_import("src/lib/db.ts", "@/components/Button", guard.project_map) == "components"


def test_a_checker_without_scan_results_reads_the_aliases_from_disk(tmp_path):
    root = write_project(NX, tmp_path)
    checker = Headrace(str(root)).dep_checker
    assert checker.layer_of_import("libs/data/src/index.ts", "@org/ui", None) == "ui"
    assert checker.layer_of_import("libs/data/src/index.ts", "rxjs", None) == "unknown"
    code = (root / "libs/data/src/index.ts").read_text(encoding="utf-8")
    assert [str(v.message) for v in checker.check("libs/data/src/index.ts", code, None)] == [
        LAYER_FINDING.format("data", "ui", "@org/ui")]


def test_the_workspace_switch_off_leaves_the_aliases_read(tmp_path):
    from _js_alias_cases import ORDER
    root = write_project(ORDER, tmp_path)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + "scan:\n  js_workspaces: false\n", encoding="utf-8")
    guard = Headrace(str(root))
    scan = guard.scan_project()
    assert "js_workspaces" not in scan and "js_aliases" in scan
    assert sorted(edge for edge in guard._checker.file_import_edges(scan)) == [
        ("app/main.ts", "aliased/index.ts"), ("app/main.ts", "aliased/x.ts")]


# ---------- the scan result and its signature ----------

def test_the_scan_result_carries_the_model_only_where_an_alias_is_declared(tmp_path):
    scan = Headrace(str(write_project(NEXT, tmp_path / "next"))).scan_project()
    assert scan["js_aliases"]["configurations"] == {"": {"file": "tsconfig.json", "paths": [["@/*", ["src/*"]]],
                                                         "base_url": None}}
    plain = write_files(tmp_path / "plain", {"tsconfig.json": {"compilerOptions": {"strict": True}},
                                             "src/main.ts": 'import x from "src/util";\n', "src/util.ts": "x;\n"})
    assert "js_aliases" not in Headrace(str(plain)).scan_project()


def test_a_configuration_edited_alone_rebuilds_the_scan_results(tmp_path):
    root = write_project(NX, tmp_path)
    scanning = ProjectScanning(root, "typescript", gitignore=None)
    first = scanning.project_map
    signed = {item[0] for item in scanning._manifest_signature}
    assert {"tsconfig.base.json", "libs/data/tsconfig.json", "libs/ui/tsconfig.json"} <= signed
    base = root / "tsconfig.base.json"
    base.write_text(json.dumps({"compilerOptions": {"baseUrl": ".", "paths": {"@org/ui": ["libs/ui/src/index.ts"]}}}),
                    encoding="utf-8")
    _later(base)
    assert scanning._manifests_changed()
    second = scanning.project_map
    assert second is not first and second["js_aliases"]["configurations"]["libs/ui"]["paths"] == [
        ["@org/ui", ["libs/ui/src/index.ts"]]]


def test_a_running_guard_follows_an_extended_file_edited_alone_and_a_generated_file_that_appears(tmp_path):
    """As a running MCP server holds one guard: the next call sees the edit"""
    root = write_project(NUXT, tmp_path)
    generated = root / ".nuxt" / "tsconfig.json"
    text = generated.read_text(encoding="utf-8")
    generated.unlink()
    guard = Headrace(str(root))
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 0
    generated.write_text(text, encoding="utf-8")
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 2
    generated.write_text(json.dumps({"compilerOptions": {"paths": {}}}), encoding="utf-8")
    _later(generated)
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 0


def test_an_unreadable_configuration_is_logged_and_its_imports_stay_as_they_were(tmp_path, caplog):
    root = write_project(NEXT, tmp_path)
    (root / "tsconfig.json").write_text("{ not json", encoding="utf-8")
    guard = Headrace(str(root))
    scan = guard.scan_project()
    assert guard._checker.file_import_edges(scan) == []
    assert "cannot parse tsconfig.json; its aliases are not used to resolve JS/TS imports" in [
        record.getMessage() for record in caplog.records]


def _views(tmp_path):
    layers = (Layer("views", "src/views/**", ("srclib",)), Layer("srclib", "src/lib/**"), Layer("rootlib", "lib/**"))
    return Headrace(str(write_files(tmp_path, {
        "jsconfig.json": {"compilerOptions": {"baseUrl": "src"}}, "package.json": {"name": "views"},
        "src/views/a.ts": 'import { n } from "lib/new";\nexport const v = n;\n', "src/lib/s.ts": "export const s = 1;\n",
        "lib/r.ts": "export const r = 1;\n", ".headrace/rules.yaml": rules_text(layers)})))


def test_the_alias_candidates_come_before_today_s_top_level_and_src_guess(tmp_path):
    """Review 2 X26: below a baseUrl of src, lib/new names no file; its alias path src/lib/new is judged before the
    top-level directory lib/ that today's guess takes first"""
    guard = _views(tmp_path)
    assert _dependency(guard.check_file("src/views/a.ts")) == [LAYER_FINDING.format("views", "srclib", "lib/new")]


def test_check_dependency_reads_a_path_a_guarded_alias_step_gives_no_file_as_a_path(tmp_path):
    """Review 2 X27: a target that only baseUrl reads, and that names no file below it, is a project path"""
    guard = _views(tmp_path)
    answer = tool(guard, "check_dependency", source="src/views/a.ts", target="lib/r.ts")
    assert (answer["target_layer"], answer["is_forbidden"]) == ("rootlib", False)
    # a path that names no file: read as a project path (open point 7 of the report, the review's L2: check judges
    # the same import by its alias path, src/lib/new.ts)
    answer = tool(guard, "check_dependency", source="src/views/a.ts", target="lib/new.ts")
    assert (answer["target_layer"], answer["is_forbidden"]) == ("rootlib", False)
