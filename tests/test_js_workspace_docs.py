"""The documents on JS/TS workspaces, each statement held to the program (design of the JS/TS workspaces, section 5
"Documents"; ruling 7 of section 8: what Headrace follows is stated as its own rule)."""
from pathlib import Path

import _changelog
from headrace import Headrace
from headrace.js_workspaces import WORKSPACE_MANIFESTS, JsWorkspaceIndex, js_workspace_model
from headrace.language_table import MANIFEST_INDEX_FAMILIES, SUBPROJECT_FAMILIES

from _js_workspace_cases import LIST_FORM
from _js_workspace_projects import tool, write_files, write_project

ROOT = Path(__file__).resolve().parent.parent


def _text(*parts) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def _step() -> str:
    """The bullet of CONFIG.md's section 2, step 1, that gives the workspace rule"""
    return next(line for line in _text("CONFIG.md").splitlines()
                if line.startswith("   - JS/TS imports of a workspace package's name resolve into the package."))


def test_config_md_names_the_three_declarations_and_the_rule_as_headrace_s_own():
    step = _step()
    assert all(f"`{name}`" in step for name in WORKSPACE_MANIFESTS)
    assert "The globs are read by Headrace's own rule, the same for every form" in step
    assert "`*` and `?` stay within one path segment, `**` crosses segments, a leading `./` and a trailing `/` are " \
           "dropped, and a glob that starts with `!` takes directories out" in step


def test_config_md_s_manifest_limits_are_the_reader_s(tmp_path, caplog):
    step = _step()
    assert "A manifest is read only when it is a regular file (a named pipe or a device is never opened for " \
           "reading); one that is no regular file, is larger than 1 MB, or cannot be read or parsed is not used, and a " \
           "warning that names it is logged." in step
    assert "a manifest larger than 1 MB, or one that cannot be read or parsed, is not used, and a warning is " \
           "logged" in _text("docs", "API.md")
    from headrace import js_workspaces
    assert js_workspaces._MAX_MANIFEST_BYTES == 1 << 20
    root = write_files(tmp_path, {"package.json": '{"workspaces": ["p/*"\n', "p/a/package.json": {"name": "a"},
                                  "p/a/index.js": "export {};\n"})
    assert js_workspace_model(root, ["p/a/index.js"]) == {"roots": {}, "packages": {}}
    assert [r.levelname for r in caplog.records if "package.json" in r.getMessage()] == ["WARNING"]


def test_config_md_s_conditions_are_the_reader_s():
    """Ruling of 2026-11-25: only the conditions Node matches for a plain import or require without flags"""
    from headrace.js_workspaces import DECLARATION_SUFFIXES, NODE_CONDITIONS, _exports
    step = _step()
    assert "gives the string targets of the conditions Node matches for a plain `import` or `require` without flags " \
           "(`node-addons`, `node`, `import`, `require`, `module-sync`, and `default`) in the order they are written, " \
           "nested ones included, so `types`, `react-server`, `browser`, `worker`, `development`, and every other " \
           "condition give none; an array gives the targets of its first entry that gives any (Node's fallbacks); a " \
           "declaration file (`.d.ts`, `.d.mts`, `.d.cts`) is never a target" in step
    assert NODE_CONDITIONS == {"node-addons", "node", "import", "require", "module-sync", "default"}
    assert DECLARATION_SUFFIXES == (".d.ts", ".d.mts", ".d.cts")
    assert _exports({"types": "./a.js", "react-server": "./b.js", "import": {"types": "./c.d.ts", "node": "./d.js"},
                     "default": "./e.d.mts"}) == {".": ["./d.js"]}
    assert "`js_workspaces.NODE_CONDITIONS`, and no declaration file" in _text("docs", "API.md")
    unreleased = _changelog.section("internal 0.1.3")
    assert "only those Node matches for a plain `import` or `require` without flags give a target" in unreleased
    assert "is not used, and a warning that names it is logged on every scan, in a repository that declares no " \
           "workspace too" in unreleased


def test_config_md_s_orders_are_the_orders_the_index_gives():
    step = _step()
    assert "for the bare name, the entry the `package.json` declares (`exports` for `.`, then `module`, then " \
           "`main`), then the source entry `src/index`, then `index` (a declared entry that is no scanned file, such " \
           "as build output under `dist/`, falls through to `src/index`); for a subpath `s`, the target `exports` " \
           "declares for `./s`, then `s`, then `src/s`" in step
    index = JsWorkspaceIndex({"roots": {"": {"manifest": "package.json", "globs": ["p/*"]}}, "packages": {
        "p/ui": {"name": "@acme/ui", "root": "", "entries": ["m.js", "c.js"],
                 "exports": {".": ["./e.js"], "./button": ["./b.js"]}}}})
    assert index.bases("@acme/ui", "a.ts") == ["p/ui/e.js", "p/ui/m.js", "p/ui/c.js", "p/ui/src/index", "p/ui/index"]
    # the example of the step: @acme/ui/button names @acme/ui, with the subpath button
    assert "(`@acme/ui/button` names `@acme/ui`, with the subpath `button`)" in step
    assert index.package_of("@acme/ui/button", "a.ts") == ("p/ui", "button")
    assert index.bases("@acme/ui/button", "a.ts") == ["p/ui/b.js", "p/ui/button", "p/ui/src/button"]


def test_config_md_says_both_rules_apply_to_a_workspace_package(tmp_path):
    line = next(line for line in _text("CONFIG.md").splitlines() if line.startswith("The check covers imports that"))
    assert "for a workspace package both rules apply: an entry of `forbidden_packages` that names it keeps holding, " \
           "and where `forbidden_dependencies` forbids its layer as well, the import gets both findings" in line
    root = write_project(LIST_FORM, tmp_path)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + "forbidden_packages: [react]\n", encoding="utf-8")
    found = [v for v in Headrace(str(root)).check_file("packages/shared/index.js").violations if v.type == "dependency"]
    assert len(found) == 2


def test_config_md_s_no_file_example_is_classified_by_its_layer(tmp_path):
    assert "so a layer `packages/built/**` still classifies an import of the package in `packages/built`" in _text(
        "CONFIG.md")
    root = write_files(tmp_path, {
        "package.json": {"workspaces": ["packages/*"]},
        "packages/built/package.json": {"name": "built", "main": "./distribution/index.js"},
        "packages/built/source/index.ts": "export {};\n", "packages/app/package.json": {"name": "app"},
        "packages/app/index.ts": 'import "built";\n',
        ".headrace/rules.yaml": "layers:\n  - name: built\n    pattern: packages/built/**\n"})
    guard = Headrace(str(root))
    assert guard.dep_checker.layer_of_import("packages/app/index.ts", "built", guard.project_map) == "built"


def test_the_sub_project_sentences_name_the_workspace_packages():
    assert "C++ sub-project, or JS/TS workspace package)" in _text("CONFIG.md")
    assert "a JS/TS file belongs to the nearest workspace package above it: the scan result lists each package " \
           "with the kind `package` and each workspace root with the kind `workspace`" in _text("CONFIG.md")
    assert "The packages of a JS/TS workspace are sub-projects of their family as well" in _text("docs/GUIDE.md")
    assert "js" in SUBPROJECT_FAMILIES and "js" in MANIFEST_INDEX_FAMILIES


def test_the_readme_names_the_workspace_names_among_what_resolves():
    readme = _text("docs/GUIDE.md")
    assert "relative paths starting with `./` or `../`, the names of JS/TS workspace packages, Go import paths," in readme
    assert 'such as `import { Button } from "@acme/ui"`, resolves to the file inside the repository that it names' in readme
    assert "│   ├── js_workspaces.py " in readme


def test_api_md_describes_the_key_as_the_scan_writes_it(tmp_path):
    api = _text("docs", "API.md")
    assert "a scan result holds the key only when the project declares a workspace" in api
    assert "kind `package`, and the workspace roots, kind `workspace`" in api
    root = write_project(LIST_FORM, tmp_path)
    guard = Headrace(str(root))
    model = guard.scan_project()["js_workspaces"]
    assert sorted(model) == ["packages", "roots"] and model == js_workspace_model(root, LIST_FORM.sources)
    assert model["roots"] == {"": {"manifest": "package.json", "globs": ["packages/*", "apps/*"]}}
    assert model["packages"]["packages/ui"] == {"name": "@acme/ui", "root": "", "exports": {},
                                                "entries": ["dist/index.js"]}
    assert "js_workspaces" in tool(guard, "scan_project")["omitted"]
    assert tool(guard, "scan_project", detail="full")["js_workspaces"] == model


def test_graph_json_md_and_the_changelog_name_the_workspace_imports():
    assert "a JS/TS import of a workspace package's name whose entry is build output outside the scan" in _text(
        "docs", "GRAPH_JSON.md")
    unreleased = _changelog.section("internal 0.1.3")
    assert "- JavaScript/TypeScript workspaces:" in unreleased and "`headrace.js_workspaces`" in unreleased
    assert "sub-projects (`SUBPROJECT_FAMILIES`), and a model read from manifests alone" in _text(
        "docs", "CONTRIBUTING.md")


def test_the_switch_the_count_and_the_risk_are_documented_as_built(tmp_path):
    """The designer's ruling of 2026-11-25: scan.js_workspaces, js_workspace_packages, the risk of both findings"""
    config = _text("CONFIG.md")
    section = config.split("## 13. Scan settings (`scan`)", 1)[1].split("\n## ", 1)[0]
    assert "| `js_workspaces` | Boolean | `true` | Whether the names of JS/TS workspace packages resolve" in section
    assert "scan.js_workspaces should be true or false, using the default value (true)" in section
    assert "`headrace init --force` writes a new rules file and reads no key of the one it replaces, so the switch does " \
           "not reach it, and the new file has the switch at its default (on)" in section
    for doc in (_text("docs/GUIDE.md"), _text("docs", "API.md")):
        assert "`js_workspace_packages` (only where a JS/TS workspace is declared: the number of workspace packages " \
               "that hold a scanned file, so under a `scope` those with a file in it)" in doc
    assert "the import gets both findings, each naming its rule, and the risk score counts both" in config
    assert "`scan: {js_workspaces: false}` turns the rule off (section 13)" in _step()
    unreleased = _changelog.section("internal 0.1.3")
    assert "- `scan.js_workspaces` (the shared rules file only, true by default) switches" in unreleased
    assert "and the risk score counts both, since they are two rules" in unreleased
    assert '"js_workspace_packages": 1,' in _text("docs", "API.md")
    assert "`scan: {js_workspaces: false}` in the rules file turns this off" in _text("docs/GUIDE.md")
    root = write_project(LIST_FORM, tmp_path)
    assert Headrace(str(root)).scan_project()["js_workspace_packages"] == 5


def test_the_corners_of_the_review_are_stated_as_built():
    """The rulings of 2026-11-25 on the review (F1, F4, F5, F6, F8, F9, F10), each sentence beside the reader"""
    from headrace.js_workspaces import NODE_BUILTIN_MODULES, _exports
    step = _step()
    assert "the globs of the files one directory holds count together, and an empty list declares no workspace" in step
    assert "a glob with a character class `[...]` or a brace list `{...}` is not read: a warning names it, and it " \
           "names no directory" in step
    assert "is no Node built-in module (`events`, `fs/promises`, and the others of Node 22's " \
           "`module.builtinModules`)" in step and {"events", "fs/promises"} <= NODE_BUILTIN_MODULES
    assert "a declared `.` or `./`, or a declared directory ending in `/`, is read as that directory's `index`" in step
    assert "an array gives the targets of its first entry that gives any (Node's fallbacks)" in step
    assert _exports({".": ["./a.d.ts", "./b.js", "./c.js"]}) == {".": ["./b.js"]}
    assert "is never a target, nor a declared `module` or `main`" in step
    assert "(under a `scope`, those with a file in the scope, while the checks resolve into every package)" in step
    unreleased = _changelog.section("internal 0.1.3")
    assert "a bare name of a Node built-in module (`events`, `fs/promises`, ...) is never a workspace import" in unreleased

