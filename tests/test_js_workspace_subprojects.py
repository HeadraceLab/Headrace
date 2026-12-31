"""Workspace packages listed as sub-projects (design of the JS/TS workspaces, section 3, row by row; ruling 4 of
section 8: the listing is built and the several-languages gate stays as it is for every family). A JS/TS sub-project
exists only where a workspace is declared: a lone nested package.json is none.
"""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace.subprojects import subproject_of, subproject_roots, subprojects_summary

from _js_workspace_cases import WORKSPACES
from _js_workspace_projects import tool, write_files, write_project

_HELPER = "export function sharedHelper() {\n  return 1;\n}\n"
ONE_LANGUAGE = {
    "package.json": {"name": "repo", "workspaces": ["packages/*"]},
    "packages/shared/package.json": {"name": "shared"},
    "packages/shared/index.js": _HELPER,
    "packages/react/package.json": {"name": "@r/react"},
    "packages/react/src/index.js": 'import { sharedHelper } from "shared";\n' + _HELPER,
    "scripts/build.js": 'const shared = require("shared");\n',
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
}
SEVERAL = dict(ONE_LANGUAGE, **{"services/api/go.mod": "module example.com/api\n\ngo 1.21\n",
                                 "services/api/main.go": "package main\n\nfunc main() {\n}\n"})
JS_ROOTS = [{"root": ".", "manifest": "package.json", "kind": "workspace"},
            {"root": "packages/react", "manifest": "packages/react/package.json", "kind": "package"},
            {"root": "packages/shared", "manifest": "packages/shared/package.json", "kind": "package"}]


def _run(monkeypatch, capsys, root, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


# ---------- the scan result (always, with one language too) ----------

def test_the_scan_result_lists_the_root_and_the_packages_with_one_language_too(tmp_path):
    scan = Headrace(str(write_files(tmp_path, ONE_LANGUAGE))).scan_project()
    assert scan["subprojects"] == {"roots": {"js": JS_ROOTS}, "loose": {"js": 1}}
    assert tool(Headrace(str(tmp_path)), "scan_project")["subprojects"] == scan["subprojects"]


def test_the_declaring_file_is_the_manifest_of_a_root_and_a_package_that_is_a_root_is_listed_as_both(tmp_path):
    roots = Headrace(str(write_project(WORKSPACES, tmp_path))).scan_project()["subprojects"]["roots"]["js"]
    assert {"root": "compiler", "manifest": "compiler/package.json", "kind": "workspace"} in roots
    assert [entry["kind"] for entry in roots if entry["root"] == "packages/app"] == ["package", "workspace"]
    pnpm = write_files(tmp_path / "pnpm", {"pnpm-workspace.yaml": "packages:\n  - libs/*\n",
                                           "libs/a/package.json": {"name": "a"}, "libs/a/index.js": "export {};\n"})
    assert Headrace(str(pnpm)).scan_project()["subprojects"]["roots"]["js"][0] == {
        "root": ".", "manifest": "pnpm-workspace.yaml", "kind": "workspace"}


def test_a_lone_nested_package_json_is_no_sub_project_and_no_file_is_loose_without_a_root(tmp_path):
    root = write_files(tmp_path, {"package.json": {"name": "app"}, "src/a.js": "export {};\n",
                                  "tools/gen/package.json": {"name": "gen"}, "tools/gen/index.js": "export {};\n"})
    scan = Headrace(str(root)).scan_project()
    assert scan["subprojects"] == {"roots": {}, "loose": {}}
    assert "js_workspaces" not in scan


def test_scan_project_lists_the_first_twenty_then_total_and_more(tmp_path):
    files = {"package.json": {"workspaces": ["packages/*"]}}
    for number in range(25):
        files[f"packages/p{number:02d}/package.json"] = {"name": f"p{number:02d}"}
        files[f"packages/p{number:02d}/index.js"] = "export {};\n"
    guard = Headrace(str(write_files(tmp_path, files)))
    summary = tool(guard, "scan_project")["subprojects"]
    assert len(summary["roots"]["js"]) == 20 and summary["total"] == {"js": 26}
    assert summary["more"].startswith("the first 20 sub-projects of each language are listed, 26 in all (js 26)")
    assert len(tool(guard, "scan_project", detail="full")["subprojects"]["roots"]["js"]) == 26


# ---------- check, report, dependency_report: the several-languages gate ----------

def test_one_language_keeps_the_outputs_without_a_languages_line(tmp_path, monkeypatch, capsys):
    root = write_files(tmp_path, ONE_LANGUAGE)
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert "Languages:" not in out and "sub-projects" not in out
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    assert "subprojects" not in json.loads(out) and "languages" not in json.loads(out)
    assert "subprojects" not in tool(Headrace(str(root)), "dependency_report", detail="summary")
    _, out = _run(monkeypatch, capsys, root, "report", ".")
    assert "## Sub-projects" not in out


def test_several_languages_name_the_packages_in_the_line_the_keys_the_table_and_the_count(tmp_path, monkeypatch, capsys):
    root = write_files(tmp_path, SEVERAL)
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    line = next(line for line in out.splitlines() if line.startswith("Languages:"))
    assert line == ("Languages: javascript (primary), go; sub-projects: js ., js packages/react, js packages/shared, "
                    "go services/api")
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    assert json.loads(out)["subprojects"] == {"js": 3, "go": 1}
    _, out = _run(monkeypatch, capsys, root, "report", ".")
    assert "| js | packages/shared | packages/shared/package.json |" in out
    assert "| js | . | package.json |" in out and "| go | services/api | services/api/go.mod |" in out
    assert tool(Headrace(str(root)), "dependency_report", detail="summary")["subprojects"] == {"js": 3, "go": 1}


# ---------- duplicate messages ----------

def _duplicates(root, rel):
    return [str(v.message) for v in Headrace(str(root)).check_file(rel).violations if v.type == "duplication"]


def test_a_duplicate_in_another_package_is_written_with_its_sub_project_with_several_languages(tmp_path):
    several = write_files(tmp_path / "several", SEVERAL)
    assert _duplicates(several, "packages/shared/index.js") == [
        "function name 'sharedHelper' is already defined in other files: packages/react/src/index.js "
        "(sub-project packages/react)"]
    one = write_files(tmp_path / "one", ONE_LANGUAGE)
    assert _duplicates(one, "packages/shared/index.js") == [
        "function name 'sharedHelper' is already defined in other files: packages/react/src/index.js"]


# ---------- subproject_of ----------

@pytest.mark.parametrize("path, expected", [
    ("packages/app/index.js", "packages/app"), ("packages/app/plugins/a/index.js", "packages/app/plugins/a"),
    ("compiler/packages/core/src/index.ts", "compiler/packages/core"), ("compiler/scripts/run.js", None),
    ("scripts/build.js", None)])
def test_a_file_belongs_to_the_nearest_workspace_package(tmp_path, path, expected):
    scan = Headrace(str(write_project(WORKSPACES, tmp_path))).scan_project()
    assert subproject_of(path, "js", scan) == expected


def test_the_roots_and_the_loose_count_are_read_from_the_model_alone():
    model = {"roots": {"": {"manifest": "lerna.json", "globs": ["modules/*"]}},
             "packages": {"modules/one": {"name": "one", "root": "", "entries": [], "exports": {}}}}
    project_map = {"files": [{"path": "modules/one/index.js"}, {"path": "tools/x.ts"}, {"path": "a.py"}],
                   "js_workspaces": model}
    assert subproject_roots(project_map) == {"js": [
        {"root": ".", "manifest": "lerna.json", "kind": "workspace"},
        {"root": "modules/one", "manifest": "modules/one/package.json", "kind": "package"}]}
    assert subprojects_summary(project_map)["loose"] == {"js": 1}


# ---------- init and rules check ----------

def test_init_writes_nothing_new_and_rules_check_says_nothing_of_sub_projects(tmp_path, monkeypatch, capsys):
    root = write_files(tmp_path, {key: value for key, value in SEVERAL.items() if not key.startswith(".headrace")})
    _run(monkeypatch, capsys, root, "init")
    rules = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "packages/shared" not in rules and "workspace" not in rules
    _, out = _run(monkeypatch, capsys, root, "rules", "check")
    assert "workspace" not in out and "packages/shared" not in out
