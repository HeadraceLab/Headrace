"""js_workspaces: the readers of the workspace manifests, the model and the index (design of the JS/TS workspaces,
section 2). The rule as Headrace follows it: the root forms and their globs, what a workspace package is, which
imports name one, and the paths inside the package an import may name, in order.
"""
import json
import logging
import os

import pytest

from headrace import js_workspaces
from headrace.js_workspaces import (JsWorkspaceIndex, WORKSPACE_MANIFESTS, _export_targets, _exports, _names,
                                  empty_js_workspace_model, js_index_of_project, js_index_of_scan,
                                  js_manifest_signature, js_workspace_model)

from _js_workspace_projects import write_files


def _model(tmp_path, files, sources=None):
    root = write_files(tmp_path, files)
    paths = sources if sources is not None else [rel for rel in files if rel.endswith((".js", ".ts"))]
    return js_workspace_model(root, paths)


# ---------- the globs ----------

@pytest.mark.parametrize("globs, path, named", [
    (["packages/*"], "packages/a", True), (["packages/*"], "packages/a/b", False), (["packages/*"], "packages", False),
    (["packages/**"], "packages/a/b", True), (["packages/**"], "packages/a", True),
    (["a/**/b"], "a/b", True), (["a/**/b"], "a/x/y/b", True), (["a/**/b"], "a/x/c", False),
    (["kits/kit?"], "kits/kit1", True), (["kits/kit?"], "kits/kit10", False), (["kits/kit?"], "kits/kit/", False),
    (["./tools/cli/"], "tools/cli", True), (["tools/cli"], "tools/cli/sub", False),
    (["packages/*", "!packages/old"], "packages/old", False), (["packages/*", "!packages/old"], "packages/new", True),
    (["packages/**", "!packages/legacy/**"], "packages/legacy/x", False),
    (["packages/**", "!packages/legacy/**"], "packages/legacy", True),
    (["!packages/a"], "packages/a", False), (["pkg.s/*"], "pkgxs/a", False), ([], "packages/a", False)])
def test_a_glob_names_a_directory_by_the_rule_headrace_follows(globs, path, named):
    assert _names(globs)(path) is named


# ---------- the root forms ----------

A = {"packages/a/package.json": {"name": "a"}, "packages/a/index.js": "export {};\n"}


@pytest.mark.parametrize("declaring, manifest", [
    ({"package.json": {"workspaces": ["packages/*"]}}, "package.json"),
    ({"package.json": {"workspaces": {"packages": ["packages/*"], "nohoist": ["x"]}}}, "package.json"),
    ({"pnpm-workspace.yaml": "packages:\n  - 'packages/*'\n"}, "pnpm-workspace.yaml"),
    ({"lerna.json": {"packages": ["packages/*"]}}, "lerna.json"),
    ({"package.json": {"name": "x"}, "lerna.json": {"packages": ["packages/*"]}}, "lerna.json")])
def test_each_form_of_a_root_declares_its_packages(tmp_path, declaring, manifest):
    model = _model(tmp_path, dict(A, **declaring))
    assert model["roots"] == {"": {"manifest": manifest, "globs": ["packages/*"]}}
    assert model["packages"] == {"packages/a": {"name": "a", "root": "", "exports": {}, "entries": []}}


def test_the_globs_of_the_files_of_one_directory_count_together(tmp_path):
    model = _model(tmp_path, dict(A, **{"package.json": {"workspaces": ["one/*"]},
                                        "pnpm-workspace.yaml": "packages: [two/*]\n",
                                        "lerna.json": {"packages": ["packages/*"]}}))
    assert model["roots"][""] == {"manifest": "package.json", "globs": ["one/*", "two/*", "packages/*"]}
    assert list(model["packages"]) == ["packages/a"]


@pytest.mark.parametrize("declaring", [
    {"package.json": {"workspaces": "packages/*"}}, {"package.json": {"workspaces": {"nohoist": ["x"]}}},
    {"package.json": {"name": "x"}}, {"pnpm-workspace.yaml": "catalog:\n  a: 1\n"}, {"lerna.json": {"version": "1"}},
    {}])
def test_a_directory_that_declares_no_list_of_packages_is_no_root(tmp_path, declaring):
    assert _model(tmp_path, dict(A, **declaring)) == empty_js_workspace_model()


def test_the_items_of_a_list_that_are_no_strings_are_left_out(tmp_path):
    model = _model(tmp_path, dict(A, **{"package.json": {"workspaces": ["packages/*", 3, None, {"a": 1}]}}))
    assert model["roots"][""]["globs"] == ["packages/*"]


def test_the_model_is_empty_without_a_root_directory_or_without_js_files(tmp_path):
    files = dict(A, **{"package.json": {"workspaces": ["packages/*"]}})
    write_files(tmp_path, files)
    assert js_workspace_model(None, ["packages/a/index.js"]) == empty_js_workspace_model()
    assert js_workspace_model(tmp_path, ["packages/a/main.py", "packages/a/go.go"]) == empty_js_workspace_model()
    assert js_workspace_model(tmp_path, [{"path": "packages\\a\\index.js"}])["packages"]


# ---------- the packages ----------

def test_a_package_has_a_name_a_scanned_file_and_a_glob_of_its_nearest_root(tmp_path):
    model = _model(tmp_path, {
        "package.json": {"workspaces": ["packages/*", "deep/**"]},
        "packages/named/package.json": {"name": "named"}, "packages/named/index.js": "",
        "packages/empty-name/package.json": {"name": ""}, "packages/empty-name/index.js": "",
        "packages/number/package.json": {"name": 3}, "packages/number/index.js": "",
        "packages/none/index.js": "",
        "packages/unscanned/package.json": {"name": "unscanned"}, "packages/unscanned/README.md": "",
        "other/outside/package.json": {"name": "outside"}, "other/outside/index.js": "",
        "deep/a/b/package.json": {"name": "deep-b"}, "deep/a/b/src/x.ts": ""})
    assert {directory: record["name"] for directory, record in model["packages"].items()} == {
        "packages/named": "named", "deep/a/b": "deep-b"}


def test_a_package_that_is_a_root_brings_its_packages_into_the_same_workspace(tmp_path):
    model = _model(tmp_path, {
        "package.json": {"workspaces": ["packages/*"]},
        "packages/app/package.json": {"name": "app", "workspaces": ["plugins/*"]}, "packages/app/index.js": "",
        "packages/app/plugins/a/package.json": {"name": "plugin-a"}, "packages/app/plugins/a/index.js": "",
        "packages/utils/package.json": {"name": "utils"}, "packages/utils/index.js": "",
        "island/package.json": {"name": "island", "workspaces": ["packages/*"]},
        "island/packages/utils/package.json": {"name": "utils"}, "island/packages/utils/index.js": ""})
    index = JsWorkspaceIndex(model)
    assert model["packages"]["packages/app/plugins/a"]["root"] == "packages/app"
    assert index.workspace_of("packages/app/plugins/a/src") == "" == index.workspace_of("scripts")
    assert index.workspace_of("island/tools") == "island" == index.workspace_of("island/packages/utils")
    assert index.package_of("utils", "packages/app/plugins/a/index.js") == ("packages/utils", "")
    assert index.package_of("plugin-a", "packages/utils/index.js") == ("packages/app/plugins/a", "")
    assert index.package_of("utils", "island/tools/x.ts") == ("island/packages/utils", "")
    # the root's own name is no package, and a name of another workspace is none
    assert index.package_of("island", "island/tools/x.ts") is None
    assert index.package_of("app", "island/tools/x.ts") is None


def test_a_name_declared_twice_goes_to_the_first_in_path_order_with_a_logged_warning(tmp_path, caplog):
    files = {"package.json": {"workspaces": ["packages/*"]}}
    for directory in ("packages/b-second", "packages/a-first", "packages/c-third"):
        files[f"{directory}/package.json"] = {"name": "twice"}
        files[f"{directory}/index.js"] = ""
    with caplog.at_level(logging.WARNING, logger="headrace"):
        index = JsWorkspaceIndex(_model(tmp_path, files))
    assert index.package_of("twice", "packages/c-third/index.js") == ("packages/a-first", "")
    assert [record.getMessage() for record in caplog.records] == [
        "the workspace package name 'twice' is declared in packages/a-first and in packages/b-second; an import of "
        "it names packages/a-first",
        "the workspace package name 'twice' is declared in packages/a-first and in packages/c-third; an import of "
        "it names packages/a-first"]


# ---------- manifests that cannot be used ----------

def test_a_manifest_that_cannot_be_parsed_is_logged_and_not_used(tmp_path, caplog):
    files = dict(A, **{"package.json": {"workspaces": ["packages/*", "broken/*", "listed/*"]},
                       "broken/b/package.json": "{not json", "broken/b/index.js": "",
                       "listed/l/package.json": "[1, 2]", "listed/l/index.js": "",
                       "pnpm-workspace.yaml": "packages: [unclosed\n", "lerna.json": "{"})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        model = _model(tmp_path, files)
    assert list(model["packages"]) == ["packages/a"] and model["roots"][""]["manifest"] == "package.json"
    tail = "; its workspace packages are not used to resolve JS/TS imports"
    assert sorted(record.getMessage() for record in caplog.records) == [
        f"cannot parse broken/b/package.json{tail}", f"cannot parse lerna.json{tail}",
        f"cannot parse listed/l/package.json{tail}", f"cannot parse pnpm-workspace.yaml{tail}"]


def test_a_manifest_larger_than_the_cap_is_logged_and_not_used(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(js_workspaces, "_MAX_MANIFEST_BYTES", 64)
    files = dict(A, **{"package.json": {"workspaces": ["packages/*"], "description": "x" * 80}})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _model(tmp_path, files) == empty_js_workspace_model()
    assert [record.getMessage() for record in caplog.records] == [
        "package.json is larger than 64 bytes; its workspace packages are not used to resolve JS/TS imports"]


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="a file mode that refuses reading needs POSIX permissions and a user other than root")
def test_a_manifest_that_cannot_be_read_is_logged_and_not_used(tmp_path, caplog):
    root = write_files(tmp_path, dict(A, **{"package.json": {"workspaces": ["packages/*"]}}))
    (root / "package.json").chmod(0)
    try:
        with caplog.at_level(logging.WARNING, logger="headrace"):
            assert js_workspace_model(root, ["packages/a/index.js"]) == empty_js_workspace_model()
    finally:
        (root / "package.json").chmod(0o644)
    assert [record.getMessage() for record in caplog.records] == [
        "cannot read package.json: Permission denied; its workspace packages are not used to resolve JS/TS imports"]


# ---------- which imports ----------

def _index(packages):
    return JsWorkspaceIndex({"roots": {"": {"manifest": "package.json", "globs": ["packages/*"]}},
                             "packages": {directory: dict({"root": "", "entries": [], "exports": {}}, **record)
                                          for directory, record in packages.items()}})


@pytest.mark.parametrize("imp, importer, found", [
    ("ui", "apps/a.ts", ("packages/ui", "")), ("ui/sub/x", "apps/a.ts", ("packages/ui", "sub/x")),
    ("@s/ui", "apps/a.ts", ("packages/scoped", "")), ("@s/ui/sub", "apps/a.ts", ("packages/scoped", "sub")),
    ("ui", "packages/ui/src/a.mjs", ("packages/ui", "")),
    ("@s", "apps/a.ts", None), ("lodash", "apps/a.ts", None), ("./ui", "apps/a.ts", None), ("../ui", "apps/a.ts", None),
    (".", "apps/a.ts", None), ("..", "apps/a.ts", None), ("/ui", "apps/a.ts", None), ("#ui", "apps/a.ts", None),
    ("node:ui", "apps/a.ts", None), ("https://x/ui", "apps/a.ts", None), ("", "apps/a.ts", None),
    ("ui", "apps/a.py", None), ("ui", "apps/a.go", None), ("ui", "", None)])
def test_which_imports_name_a_workspace_package(imp, importer, found):
    index = _index({"packages/ui": {"name": "ui"}, "packages/scoped": {"name": "@s/ui"}})
    assert index.package_of(imp, importer) == found
    assert (index.bases(imp, importer) is None) == (found is None)


@pytest.mark.parametrize("name", ["#ui", "node:ui", "ui:x"])
def test_an_import_that_starts_with_a_hash_or_holds_a_colon_names_no_package_whatever_a_manifest_says(name):
    """Such an import is a name of package.json imports or carries a scheme (node:, https:), never a workspace import,
    even where a manifest declares that very name"""
    index = _index({"packages/odd": {"name": name}})
    assert index.package_of(name, "apps/a.ts") is None and index.bases(name + "/x", "apps/a.ts") is None


# ---------- which paths ----------

def test_the_bare_name_tries_the_declared_entry_then_the_source_entry_then_the_index():
    """The designer's ruling of 2026-11-25: the declared entry first (exports for ., module, main), each tried as a
    relative import is, so a declared dist/... that is no scanned file falls through to src/index"""
    index = _index({"packages/ui": {"name": "ui", "entries": ["esm/m.js", "./cjs/c.js"],
                                    "exports": {".": ["./dist/a.js", "./lib/b.js"], "./x": ["./x.js"]}}})
    assert index.bases("ui", "apps/a.ts") == [
        "packages/ui/dist/a.js", "packages/ui/lib/b.js", "packages/ui/esm/m.js", "packages/ui/cjs/c.js",
        "packages/ui/src/index", "packages/ui/index"]


def test_a_subpath_tries_the_exports_target_then_the_path_then_the_path_below_src():
    index = _index({"packages/ui": {"name": "ui", "entries": ["main.js"],
                                    "exports": {"./server": ["./src/entry-server.ts"], "./feat/*": ["./f/*.ts"]}}})
    assert index.bases("ui/server", "apps/a.ts") == [
        "packages/ui/src/entry-server.ts", "packages/ui/server", "packages/ui/src/server"]
    assert index.bases("ui/feat/a/b", "apps/a.ts") == [
        "packages/ui/f/a/b.ts", "packages/ui/feat/a/b", "packages/ui/src/feat/a/b"]
    assert index.bases("ui/other", "apps/a.ts") == ["packages/ui/other", "packages/ui/src/other"]


def test_a_path_that_leaves_the_package_is_not_tried():
    index = _index({"packages/ui": {"name": "ui", "entries": ["../other/main.js", "/abs.js", "."],
                                    "exports": {".": ["./../../x.js"]}}})
    # "." names the package directory itself, read as its index (review F1, ruled 2026-11-25)
    assert index.bases("ui", "apps/a.ts") == ["packages/ui/", "packages/ui/src/index", "packages/ui/index"]
    assert index.bases("ui/../../x", "apps/a.ts") == []


@pytest.mark.parametrize("value, expected", [
    ("./main.js", {".": ["./main.js"]}),
    ({"import": "./a.mjs", "require": {"node": "./b.cjs", "default": "./c.js"}, "types": None},
     {".": ["./a.mjs", "./b.cjs", "./c.js"]}),
    ({".": {"import": "./a.js"}, "./sub": "./s.js", "./none": None, "./p/*": {"default": "./q/*.js"}},
     {".": ["./a.js"], "./sub": ["./s.js"], "./none": [], "./p/*": ["./q/*.js"]}),
    (None, {}), ({}, {}), (3, {}), (["./a.js"], {".": ["./a.js"]})])  # an array: its first entry (review F5)
def test_exports_is_read_for_its_string_targets_in_written_order(value, expected):
    assert _exports(value) == expected


# The conditions Node matches for a plain import or require without flags, and others (ruling of 2026-11-25)
@pytest.mark.parametrize("condition, taken", [
    ("node-addons", True), ("node", True), ("import", True), ("require", True), ("module-sync", True),
    ("default", True), ("types", False), ("react-server", False), ("browser", False), ("worker", False),
    ("development", False), ("production", False), ("deno", False), ("bun", False), ("edge-light", False)])
def test_only_the_conditions_node_matches_without_flags_give_a_target(condition, taken):
    assert _exports({condition: "./x.js", "never": "./n.js"}) == ({".": ["./x.js"]} if taken else {})
    nested = {".": {"default": {condition: "./x.js"}, "browser": {"default": "./b.js"}}}
    assert _exports(nested) == {".": ["./x.js"] if taken else []}


@pytest.mark.parametrize("target", ["./index.d.ts", "./dist/a.d.mts", "./lib/b.d.cts"])
def test_a_declaration_file_is_never_a_target(target):
    assert _exports(target) == {}
    assert _exports({"./sub": target, "./other": {"default": target}}) == {"./sub": [], "./other": []}
    assert _exports({"types": target, "default": "./index.js"}) == {".": ["./index.js"]}


def test_react_s_and_vue_s_shapes_give_their_default_entries():
    react = {".": {"react-server": "./react.react-server.js", "default": "./index.js"},
             "./jsx-runtime": {"react-server": "./jsx-runtime.react-server.js", "default": "./jsx-runtime.js"},
             "./server": {"react-server": "./server.react-server.js", "workerd": "./server.edge.js",
                          "bun": "./server.bun.js", "deno": "./server.node.js", "worker": "./server.browser.js",
                          "node": "./server.node.js", "edge-light": "./server.edge.js",
                          "browser": "./server.browser.js", "default": "./server.node.js"}}
    assert _exports(react) == {".": ["./index.js"], "./jsx-runtime": ["./jsx-runtime.js"],
                               "./server": ["./server.node.js", "./server.node.js"]}
    vue = {".": {"import": {"types": "./dist/vue.d.mts", "node": "./index.mjs",
                            "default": "./dist/vue.runtime.esm-bundler.js"},
                 "require": {"types": "./dist/vue.d.ts", "node": {"production": "./dist/vue.cjs.prod.js",
                                                                 "development": "./dist/vue.cjs.js",
                                                                 "default": "./index.js"},
                             "default": "./index.js"}},
           "./server-renderer": {"import": {"types": "./server-renderer/index.d.mts",
                                            "default": "./server-renderer/index.mjs"},
                                 "require": {"types": "./server-renderer/index.d.ts",
                                             "default": "./server-renderer/index.js"}},
           "./jsx": "./jsx.d.ts"}
    assert _exports(vue) == {
        ".": ["./index.mjs", "./dist/vue.runtime.esm-bundler.js", "./index.js", "./index.js"],
        "./server-renderer": ["./server-renderer/index.mjs", "./server-renderer/index.js"], "./jsx": []}


def test_an_exact_key_comes_before_a_key_with_a_star_the_longest_prefix_first():
    exports = {"./a/*": ["./one/*.js"], "./a/b/*": ["./two/*.js"], "./a/b/c": ["./three.js"], "./*.css": ["./s/*.css"],
               "./two/*/stars/*": ["./never"]}
    assert _export_targets(exports, "./a/b/c") == ["./three.js", "./two/c.js", "./one/b/c.js"]
    assert _export_targets(exports, "./a/x") == ["./one/x.js"]
    assert _export_targets(exports, "./theme.css") == ["./s/theme.css"]
    assert _export_targets(exports, "./missing") == []


def test_conditions_nested_past_the_cap_give_no_target():
    value = "./deep.js"
    for _ in range(40):
        value = {"default": value}
    assert _exports(value) == {}


# ---------- the signature and the index of scan results ----------

def test_the_signature_lists_the_three_manifests_on_the_ways_up(tmp_path):
    write_files(tmp_path, {"package.json": {}, "pnpm-workspace.yaml": "", "lerna.json": {}, "a/package.json": {},
                           "a/b/x.ts": "", "c/package.json": {}})
    assert WORKSPACE_MANIFESTS == ("package.json", "pnpm-workspace.yaml", "lerna.json")
    assert [item[0] for item in js_manifest_signature(tmp_path, ["a/b/x.ts"])] == [
        "a/package.json", "lerna.json", "package.json", "pnpm-workspace.yaml"]


def test_the_index_of_scan_results_is_their_model_and_empty_for_a_scan_without_one(tmp_path):
    root = write_files(tmp_path, dict(A, **{"package.json": {"workspaces": ["packages/*"]}}))
    model = json.loads(json.dumps(js_workspace_model(root, ["packages/a/index.js"])))
    files = [{"path": "packages/a/index.js"}]
    scanned = {"files": files, "subprojects": {}, "project_languages": ["javascript"]}
    given = JsWorkspaceIndex(model)
    assert js_index_of_project({"files": files, "js_workspaces": model}, None).packages == model["packages"]
    # the results of a scan that found no workspace: nothing is read again
    assert js_index_of_project(scanned, root).packages == {}
    assert js_index_of_scan(scanned, files, lambda: given).packages == {}
    # a mapping no scan built: the manifests on disk, or the index given to the checker
    assert js_index_of_project({"files": files}, root).packages == model["packages"]
    assert js_index_of_project({"files": files}, None).packages == {}
    assert js_index_of_scan({"files": files}, files, lambda: given) is given
    assert js_index_of_scan({"files": files}, files, None).packages == {}
