"""CONFIG.md's list of the JS/TS alias reader's departures from the compiler, complete and held to the program (the
designer's answers of 2026-11-28, items 5 and 6: keep the reader as built, document all ten departures of the compiler
report and the generators' three differences and two facts, each with the way it errs for the dependency graph).

Each departure is the recorded case of a strict expected failure (tests/test_js_alias_compiler_cases.py,
tests/test_js_alias_generator_cases.py), whose docstring quotes the compiler's or Node's answer. Here the same small
project is written again with an importer that holds the one import, the scan is run, and the file edges of the
importer (the edges the cycle check and the dependency graph read) must be the ones the document names; the strict
expected failure must still exist, so the day Headrace follows the compiler in a case, both this list and that test
change.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import test_js_alias_compiler_cases as compiler_cases
import test_js_alias_generator_cases as generator_cases
from headrace import Headrace

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "js_generators"
OPTIONS = {"module": "esnext", "moduleResolution": "bundler", "noEmit": True, "allowJs": True, "types": []}
SOURCE = "export const x = 1;\n"
NODE_IMPORTS = {"#x": {"require": "./r.js", "import": "./i.js"}, "#d": {"node": "./missing.js", "default": "./d.js"},
                "#n": {"node": {"import": "./ni.js", "require": "./nr.js"}, "default": "./nd.js"}}
NODE = {"package.json": {"name": "p", "imports": NODE_IMPORTS},
        **{name: SOURCE for name in ("r.js", "i.js", "d.js", "ni.js", "nr.js", "nd.js")}}
JS_NAME = {"tsconfig.json": {"compilerOptions": {**OPTIONS, "paths": {"@t/*": ["./one/*"]}}},
           "one/x.js.ts": SOURCE, "one/x.ts": SOURCE}
REFERENCES = {
    "tsconfig.json": {"files": [], "references": [{"path": "./tsconfig.node.json"}, {"path": "./tsconfig.app.json"}]},
    "tsconfig.node.json": {"compilerOptions": {**OPTIONS, "composite": True, "paths": {"@/*": ["./node/*"]}},
                           "include": ["vite.config.ts", "node/**/*"]},
    "tsconfig.app.json": {"compilerOptions": {**OPTIONS, "composite": True, "paths": {"@/*": ["./src/*"]}},
                          "include": ["src/**/*"]},
    "vite.config.ts": SOURCE, "node/a.ts": SOURCE, "src/a.ts": SOURCE}


def _config(**options):
    return {"compilerOptions": {**OPTIONS, **options}}


# (the start of the bullet, its project (a generator's fixture or None, files), importer, import, the edge targets of
# the importer, the phrases the bullet must hold, the strict expected failure that records the compiler's answer)
DEPARTURES = [
    ("A `paths` key that matched without a file lets `baseUrl` and the workspace names try",
     (None, {"tsconfig.json": _config(baseUrl="src", paths={"@m/*": ["missing/*"]}), "src/@m/a.ts": SOURCE}),
     "src/main.ts", "@m/a", ["src/@m/a.ts"], ["`@m/a` gives `src/@m/a.ts`", "an edge the compiler would not make"],
     (compiler_cases, "test_a_matched_key_without_a_file_does_not_try_base_url")),
    ("A configuration governs every JS/TS file below it whatever its `include` lists",
     (None, {"tsconfig.json": {**_config(paths={"@/*": ["./src/*"]}), "include": ["src"]}, "src/a.ts": SOURCE}),
     "scripts/x.ts", "@/a", ["src/a.ts"], ["`@/a` gives `src/a.ts`", "an edge the compiler would not make"],
     (compiler_cases, "test_a_file_outside_the_include_of_the_nearest_configuration_is_not_governed_by_it")),
    ("Referenced configurations count together, the first written winning",
     (None, REFERENCES), "src/main.ts", "@/a", ["node/a.ts"],
     ["`src/main.ts` gets `node/a.ts`", "gives `src/a.ts`", "the edge goes to another target"],
     (compiler_cases, "test_a_referenced_configuration_is_chosen_by_its_include")),
    ("A `#` import tries the `imports` of `package.json` before `baseUrl`",
     (None, {"tsconfig.json": _config(baseUrl="."),
             "package.json": {"name": "p", "type": "module", "imports": {"#cfg": "./cfg.js"}},
             "#cfg.ts": SOURCE, "cfg.ts": SOURCE}),
     "src/main.ts", "#cfg", ["cfg.ts"],
     ["`#cfg` gives `cfg.ts`, as TypeScript 7 does", "TypeScript 5 and 6 give `#cfg.ts`", "another target"],
     (compiler_cases, "test_a_hash_import_tries_base_url_before_package_json_imports")),
    ("The conditions of an `imports` target are taken in written order for every importer",
     (None, NODE), "main.mjs", "#x", ["r.js"], ["import of `#x` gives `r.js`, where Node gives `i.js`",
                                               "the edge goes to another target"],
     (compiler_cases, "test_node_takes_import_or_require_by_the_way_the_file_loads")),
    ("In the same way, for `\"#n\"",
     (None, NODE), "main.cjs", "#n", ["ni.js"], ["`require(\"#n\")` gives `ni.js`, where Node gives `nr.js`",
                                                "the edge goes to another target"],
     (compiler_cases, "test_node_takes_import_or_require_by_the_way_the_file_loads")),
    ("A condition whose file is missing passes the import on to the next condition",
     (None, NODE), "main.mjs", "#d", ["d.js"], ["gives `d.js`, where Node stops with an error",
                                               "an edge Node would not make"],
     (compiler_cases, "test_node_does_not_fall_back_past_a_matched_condition_whose_file_is_missing")),
    ("A `.js` name is read as a relative import is read",
     (None, JS_NAME), "src/main.ts", "@t/x.js", ["one/x.js.ts"],
     ["gives `one/x.js.ts`, where the compiler drops the `.js` and gives `one/x.ts`", "another target"],
     (compiler_cases, "test_a_js_name_is_read_as_its_typescript_source_before_any_added_extension")),
    ("The same holds for the relative import `./x.js`",
     (None, JS_NAME), "one/m.ts", "./x.js", ["one/x.js.ts"],
     ["it gives `one/x.js.ts`, where the compiler gives `one/x.ts`", "another target"],
     (compiler_cases, "test_a_js_name_is_read_as_its_typescript_source_before_any_added_extension")),
    ("`baseUrl` is read whatever the version of TypeScript",
     (None, {"tsconfig.json": _config(baseUrl="src"), "src/components/Button.ts": SOURCE}),
     "src/main.ts", "components/Button", ["src/components/Button.ts"],
     ["gives `src/components/Button.ts`, where TypeScript 7 resolves nothing",
      "for a project on TypeScript 7 Headrace makes an edge the compiler would not make"],
     (compiler_cases, "test_typescript_7_no_longer_reads_base_url")),
    ("Nuxt's `#imports`",
     ("nuxt", generator_cases.NUXT_SOURCES), "app/probe.ts", "#imports", [],
     ["names the declaration file `.nuxt/imports.d.ts`, which the compiler takes", "Headrace makes no edge",
      "the compiler's edge is one Headrace does not make", "judges the import by the path `.nuxt/imports`"],
     (generator_cases, "test_nuxt_imports_alias_names_a_declaration_file")),
    ("In a Nuxt server file, `#imports`",
     ("nuxt", generator_cases.NUXT_SOURCES), "server/api/probe.ts", "#imports", [],
     ["gives the editor `.nuxt/types/nitro-imports.d.ts`", "so it makes no edge either",
      "the app configuration's path `.nuxt/imports`, another target than the compiler's"],
     (generator_cases, "test_nuxt_server_imports_alias_comes_from_the_server_configuration")),
    ("SvelteKit's `#lib/*`",
     ("sveltekit", {"src/lib/index.ts": SOURCE, "src/lib/util.ts": SOURCE}), "src/routes/probe.ts", "#lib/util",
     ["src/lib/util.ts"], ["`#lib/util`, written without an extension, gives `src/lib/util.ts`",
                           "an edge the compiler would not make"],
     (generator_cases, "test_sveltekit_lib_subpath_without_an_extension")),
]


def _step() -> str:
    """The alias item of CONFIG.md's section 2, step 1"""
    return next(line for line in (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("   - JS/TS imports through the aliases the project declares resolve"))


def _bullets():
    """The sub-items of the alias item, its departures and facts"""
    lines = (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
    start = lines.index(_step()) + 1
    bullets = []
    for line in lines[start:]:
        if not line.startswith("     - "):
            break
        bullets.append(line[len("     - "):])
    return bullets


def _write(root: Path, files):
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content, indent=2), encoding="utf-8")


def _project(tmp_path, project, importer, spec) -> Path:
    generator, files = project
    root = tmp_path / "p"
    if generator:
        shutil.copytree(FIXTURES / generator, root)
    line = (f"const m = require('{spec}');\nmodule.exports = m;\n" if importer.endswith(".cjs")
            else f"import {{ x }} from '{spec}';\nexport const y = x;\n")
    _write(root, {**files, importer: line})
    return root


def _edges(root: Path, importer: str):
    guard = Headrace(str(root))
    return sorted(target for source, target in guard._checker.file_import_edges(guard.project_map)
                  if source == importer)


def test_config_md_lists_thirteen_departures_and_two_facts():
    bullets = _bullets()
    assert len(bullets) == len(DEPARTURES) + 2
    assert [next(b for b in bullets if b.startswith(lead)) for lead, *_ in DEPARTURES]


@pytest.mark.parametrize("lead, project, importer, spec, edges, phrases, recorded", DEPARTURES,
                         ids=[case[-1][1] + ("_" + case[2].replace("/", "_")) for case in DEPARTURES])
def test_each_departure_is_stated_with_its_direction_and_holds(tmp_path, lead, project, importer, spec, edges,
                                                               phrases, recorded):
    bullet = next((b for b in _bullets() if b.startswith(lead)), "")
    assert [phrase for phrase in phrases if phrase not in bullet] == []
    assert _edges(_project(tmp_path, project, importer, spec), importer) == edges
    module, name = recorded
    marks = [mark for mark in getattr(getattr(module, name), "pytestmark", []) if mark.name == "xfail"]
    assert marks and marks[0].kwargs.get("strict") is True


def test_the_step_says_how_base_url_declaration_files_and_nuxt_are_read():
    step = _step()
    assert "Headrace reads `baseUrl` whatever the project's version of TypeScript; TypeScript 5 and 6 read it too, and " \
           "TypeScript 7 ignores it." in step
    assert "A declaration file (`.d.ts`) is a scanned file, and an import or a target that names it in full reaches " \
           "it; one written without the suffix, such as Nuxt's `./imports`, is read with the common extensions, which " \
           "do not add `.d.ts`, so it gives no file; and the scan does not walk `.nuxt/`" in step
    assert "each with the way it differs in the dependency graph that the layer and cycle checks read: an edge " \
           "Headrace makes that the compiler would not make, an edge the compiler would make that Headrace does not, or " \
           "another target" in step
    assert "This is the rule Headrace follows, and no compiler is run" in step


@pytest.mark.parametrize("target, spec, edges", [
    ("./gen/imports", "#gen", []), ("./gen/imports.d.ts", "#gen", ["gen/imports.d.ts"]),
    ("./x", "../gen/imports", []), ("./x", "../gen/imports.d.ts", ["gen/imports.d.ts"])])
def test_a_declaration_file_is_reached_by_its_full_name_only(tmp_path, target, spec, edges):
    root = tmp_path / "p"
    _write(root, {"tsconfig.json": {"compilerOptions": {"paths": {"#gen": [target]}}},
                  "gen/imports.d.ts": "export declare const x: number;\n",
                  "src/main.ts": f"import {{ x }} from '{spec}';\nexport const y = x;\n"})
    guard = Headrace(str(root))
    assert "gen/imports.d.ts" in [entry["path"] for entry in guard.project_map["files"]]
    assert _edges(root, "src/main.ts") == edges


def test_the_nuxt_import_is_judged_by_its_layer_path(tmp_path):
    """The layer check of the two Nuxt departures: the app and the server file are both judged at .nuxt/imports"""
    rules = ("layers:\n  - {name: app, pattern: 'app/**', forbidden_dependencies: [nitro, gen]}\n"
             "  - {name: server, pattern: 'server/**', forbidden_dependencies: [nitro, gen]}\n"
             "  - {name: nitro, pattern: '.nuxt/types/**'}\n  - {name: gen, pattern: '.nuxt/*'}\n")
    root = _project(tmp_path, ("nuxt", generator_cases.NUXT_SOURCES), "app/probe.ts", "#imports")
    _write(root, {"server/api/probe.ts": "import { x } from '#imports';\nexport const y = x;\n",
                  ".headrace/rules.yaml": rules})
    result = subprocess.run([sys.executable, "-m", "headrace.cli", "--plain", "check", ".", "--no-baseline"],
                            cwd=root, capture_output=True, text=True, env=_env())
    assert "dependency from the 'app' layer on the 'gen' layer is forbidden (#imports)" in result.stdout
    assert "dependency from the 'server' layer on the 'gen' layer is forbidden (#imports)" in result.stdout
    assert "'nitro' layer is forbidden" not in result.stdout


def _env():
    return {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def test_the_sveltekit_fact(tmp_path):
    bullet = next((b for b in _bullets() if b.startswith("SvelteKit 3 writes its `#lib` alias")), "")
    assert "in the `imports` of `package.json` and no longer declares `$lib`" in bullet
    assert "`$lib/util` names no file" in bullet
    root = _project(tmp_path, ("sveltekit", {"src/lib/util.ts": SOURCE}), "src/routes/probe.ts", "$lib/util")
    assert _edges(root, "src/routes/probe.ts") == []
    assert "$lib" not in json.loads((root / "package.json").read_text(encoding="utf-8"))["imports"]


@pytest.mark.parametrize("dist, ignore, target", [
    (False, False, "packages/my-lib/src/index.ts"), (True, True, "packages/my-lib/src/index.ts"),
    (True, False, "packages/my-lib/dist/index.js")])
def test_the_nx_fact(tmp_path, dist, ignore, target):
    bullet = next((b for b in _bullets() if b.startswith("An Nx workspace package")), "")
    assert "gives the compiler's `src/index.ts` because `dist/` is no scanned file, before a build or with `dist` " \
           "in `.gitignore`, and `dist/index.js` when `dist/` is scanned" in bullet
    files = {"packages/my-lib/src/index.ts": SOURCE,
             **({"packages/my-lib/dist/index.js": SOURCE} if dist else {}), **({".gitignore": "dist\n"} if ignore else {})}
    root = _project(tmp_path, ("nx", files), "packages/other-lib/src/probe.ts", "@nx-ws/my-lib")
    assert _edges(root, "packages/other-lib/src/probe.ts") == [target]
