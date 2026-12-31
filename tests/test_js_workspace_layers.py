"""The layer check and forbidden_packages over workspace imports (design of the JS/TS workspaces, section 2 "No
file" and "Two paths, one index", section 5 "Layer check", ruling 3 of section 8): the no-file case is judged by
the first candidate a layer pattern matches; check_dependency answers a workspace name by its layer;
forbidden_packages keeps judging a workspace package's name as written, and where the layer rule finds the import
too, both findings are given; the three ways a checker gets its context (scan results, a scope, no scan results).
"""
from headrace import Headrace

from _js_workspace_cases import ENTRY_FORMS, LIST_FORM, TOP_LEVEL_NAME
from _js_workspace_projects import rules_text, tool, write_files, write_project

LAYER_FINDING = "dependency from the '{0}' layer on the '{1}' layer is forbidden ({2})"


def _dependency(result):
    return sorted(str(v.message) for v in result.violations if v.type == "dependency")


def test_an_import_that_names_no_file_is_judged_by_the_first_candidate_a_layer_matches(tmp_path):
    """ky's shape: main names build output outside the scan, the source lies beside it"""
    root = write_project(ENTRY_FORMS, tmp_path)
    guard = Headrace(str(root))
    scan = guard.scan_project()
    user = "packages/user/index.ts"
    assert guard.dep_checker.layer_of_import(user, "built", scan) == "built"
    assert LAYER_FINDING.format("user", "built", "built") in _dependency(guard.check_file(user))
    # no file edge, and graph.json keeps the link to the string
    assert not [edge for edge in guard._checker.file_import_edges(scan) if edge[1].startswith("packages/built/")]
    from headrace.sync import DataSync
    links = {(link["source"], link["target"]) for link in DataSync(str(root))._import_links(scan)}
    assert (user, "built") in links
    # a subpath that names nothing is judged the same way
    assert guard.dep_checker.layer_of_import(user, "@s/map/nothing", scan) == "map"


def test_a_scoped_name_without_a_file_is_judged_by_its_directory(tmp_path):
    root = write_files(tmp_path, {
        "package.json": {"workspaces": ["packages/*"]},
        "packages/out/package.json": {"name": "@acme/out", "main": "dist/out.js"},
        "packages/out/source/out.ts": "export const out = 1;\n",
        "packages/app/package.json": {"name": "app"},
        "packages/app/index.ts": 'import { out } from "@acme/out";\n',
        ".headrace/rules.yaml": "layers:\n  - name: out\n    pattern: packages/out/**\n"
                              "  - name: app\n    pattern: packages/app/**\n    forbidden_dependencies: [out]\n"})
    guard = Headrace(str(root))
    assert _dependency(guard.check_file("packages/app/index.ts")) == [LAYER_FINDING.format("app", "out", "@acme/out")]


def test_check_dependency_answers_a_workspace_name_by_its_layer(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    guard = Headrace(str(root))
    scoped = tool(guard, "check_dependency", source="apps/web/src/main.ts", target="@acme/ui")
    assert (scoped["target_layer"], scoped["is_forbidden"], scoped["target"]) == ("ui", False, "@acme/ui")
    subpath = tool(guard, "check_dependency", source="packages/react/index.js", target="shared/ReactSymbols")
    assert (subpath["target_layer"], subpath["is_forbidden"]) == ("shared", False)
    bare = tool(guard, "check_dependency", source="packages/shared/index.js", target="react")
    assert (bare["target_layer"], bare["is_forbidden"]) == ("react", True)
    named = tool(guard, "check_dependency", source="apps/web/src/main.ts", target="shared-utils")
    assert (named["target_layer"], named["is_forbidden"]) == ("utils", True)
    # a path of the project is still read as a path, and a name no package has stays unknown
    path = tool(guard, "check_dependency", source="apps/web/src/main.ts", target="packages/ui/src/index.ts")
    assert path["target_layer"] == "ui"
    assert tool(guard, "check_dependency", source="apps/web/src/main.ts", target="lodash/fp")["target_layer"] == "unknown"


def _with_packages(tmp_path, description, top=(), layer_packages=None):
    root = write_project(description, tmp_path)
    text = rules_text(description.layers)
    for name, packages in (layer_packages or {}).items():
        text = text.replace(f"  - name: {name}\n", f"  - name: {name}\n    forbidden_packages: [{', '.join(packages)}]\n")
    if top:
        text += "forbidden_packages: [" + ", ".join(f'"{name}"' for name in top) + "]\n"
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_forbidden_packages_judges_a_workspace_name_as_written_and_both_findings_are_given(tmp_path):
    guard = _with_packages(tmp_path, LIST_FORM, top=("react", "@acme/ui"))
    assert _dependency(guard.check_file("packages/shared/index.js")) == sorted([
        LAYER_FINDING.format("shared", "react", "react"),
        "no file may import the package 'react' (imported as 'react')"])
    # the package rule alone where no layer rule forbids the import
    assert _dependency(guard.check_file("apps/web/src/main.ts")) == sorted([
        LAYER_FINDING.format("apps", "utils", "shared-utils"),
        "no file may import the package '@acme/ui' (imported as '@acme/ui')"])
    answer = tool(guard, "check_dependency", source="apps/web/src/main.ts", target="@acme/ui")
    assert answer["is_forbidden"] and answer["recommendation"].startswith("no file may import the package '@acme/ui'")


def test_a_layer_s_forbidden_packages_judges_a_workspace_name_too(tmp_path):
    guard = _with_packages(tmp_path, LIST_FORM, layer_packages={"react": ("shared",)})
    assert _dependency(guard.check_file("packages/react/index.js")) == sorted([
        "layer 'react' must not import the package 'shared' (imported as 'shared')",
        "layer 'react' must not import the package 'shared' (imported as 'shared/ReactSymbols')"])


def test_a_workspace_name_that_is_a_top_level_directory_is_the_project_s_own_as_before(tmp_path):
    """Judged as written means as on main: a name whose top-level directory holds project files was the project's
    own to forbidden_packages, and stays so; the layer rule finds the import"""
    guard = _with_packages(tmp_path, TOP_LEVEL_NAME, top=("shared",))
    assert _dependency(guard.check_file("packages/react/index.js")) == sorted([
        LAYER_FINDING.format("react", "package", "shared"), LAYER_FINDING.format("react", "package", "shared/extra")])


def test_a_scope_that_leaves_the_package_out_still_resolves_its_name(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + 'scope: ["apps/**"]\n', encoding="utf-8")
    guard = Headrace(str(root))
    assert [entry["path"] for entry in guard.scan_project()["files"]] == ["apps/web/src/main.ts"]
    assert _dependency(guard.check_file("apps/web/src/main.ts")) == [LAYER_FINDING.format("apps", "utils", "shared-utils")]
    assert guard.dep_checker.layer_of_import("apps/web/src/main.ts", "@acme/ui", guard.project_map) == "ui"


def test_a_checker_without_scan_results_reads_the_workspaces_from_disk(tmp_path):
    root = write_project(LIST_FORM, tmp_path)
    checker = Headrace(str(root)).dep_checker
    assert checker.layer_of_import("apps/web/src/main.ts", "@acme/ui", None) == "ui"
    assert checker.layer_of_import("packages/react/index.js", "shared/ReactSymbols", None) == "shared"
    assert checker.layer_of_import("apps/web/src/main.ts", "lodash", None) == "unknown"
    code = (root / "packages/shared/index.js").read_text(encoding="utf-8")
    found = checker.check("packages/shared/index.js", code, None)
    assert [str(v.message) for v in found] == [LAYER_FINDING.format("shared", "react", "react")]


def test_the_risk_adds_both_findings(tmp_path):
    """The designer's ruling of 2026-11-25 (item 16): two rules, two findings, and the risk score counts both"""
    both = _with_packages(tmp_path / "both", LIST_FORM, top=("react",)).check_file("packages/shared/index.js")
    layer_only = Headrace(str(write_project(LIST_FORM, tmp_path / "layer"))).check_file("packages/shared/index.js")
    assert len(_dependency(both)) == 2 and len(_dependency(layer_only)) == 1
    assert both.risk_score == layer_only.risk_score + 30
