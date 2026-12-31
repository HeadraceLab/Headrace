"""The behaviours of the JS/TS import aliases that the build could not check against the compiler (the aliases report,
open point 9; the design's section 7, "Not verified"), each run once with Node in a container and pinned here with
the answer recorded. No test runs Node: each small project is written again and Headrace's resolver is asked.

The compiler: TypeScript 5.9.3, `tsc -p . --traceResolution` with `"module": "esnext"`, `"moduleResolution":
"bundler"`, `"allowJs": true` (and TypeScript 6.0.3 and 7.0.2 on the same projects, named where they differ); which
configuration governs a file: TypeScript 5.9.3's language service (`ts.server.ProjectService`, as an editor opens the
file; 6.0.3 the same); `package.json` `imports`: Node 22.23.5 (and 20.20.2, the same) importing each key from an ES
module and requiring it from a CommonJS one. Where the compiler and Headrace agree, the test pins the agreed answer;
where they differ, the test states the compiler's answer and is a strict expected failure (the report lists it for
the lead and the designer). The scripts and outputs are kept by the lead outside the repository (the stream
js-aliases-node of 2026-11-27).
"""
import pytest

from headrace.language_suffixes import JS_TS_SUFFIXES
from headrace.resolution import ImportResolver, ResolutionContext

from _js_workspace_projects import write_files

OPTIONS = {"module": "esnext", "moduleResolution": "bundler", "noEmit": True, "allowJs": True, "types": []}
SOURCE = "export const x = 1;\n"


def _config(**options):
    return {"compilerOptions": {**OPTIONS, **options}}


def _resolve(root, files, imports):
    """{(importer, import): the file Headrace's resolver gives, or None where it keeps the import's string}"""
    write_files(root, {**files, **{importer: "export {};\n" for importer, _ in imports}})
    paths = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.name.endswith(JS_TS_SUFFIXES))
    context = ResolutionContext.from_project_map({"files": [{"path": path} for path in paths]}, root)
    resolver = ImportResolver(paths, context=context)
    found = {}
    for importer, spec in imports:
        answer = resolver.resolve(importer, spec)
        found[(importer, spec)] = None if answer == spec else answer
    return found


def _one(root, files, spec, importer="src/main.ts"):
    return _resolve(root, files, [(importer, spec)])[(importer, spec)]


# ---------- paths: the matching of a key (agreed) ----------

def test_the_longest_prefix_wins(tmp_path):
    """tsc: "Module name '@a/deep/x', matched pattern '@a/deep/*'." ... "was successfully resolved to 'deep/x.ts'"
    (5.9.3, 6.0.3, 7.0.2)"""
    files = {"tsconfig.json": _config(paths={"@a/*": ["./a/*"], "@a/deep/*": ["./deep/*"]}),
             "a/deep/x.ts": SOURCE, "deep/x.ts": SOURCE}
    assert _one(tmp_path, files, "@a/deep/x") == "deep/x.ts"


def test_an_exact_key_comes_before_a_star_key_written_first(tmp_path):
    """tsc: "Module name '@a/exact' was successfully resolved to 'exact.ts'" (5.9.3, 6.0.3, 7.0.2)"""
    files = {"tsconfig.json": _config(paths={"@a/*": ["./a/*"], "@a/exact": ["./exact"]}),
             "a/exact.ts": SOURCE, "exact.ts": SOURCE}
    assert _one(tmp_path, files, "@a/exact") == "exact.ts"


@pytest.mark.parametrize("paths, expected", [
    ({"@t/*": ["./one/*"], "@t/*.js": ["./two/*.js"]}, "one/x.ts"),
    ({"@t/*.js": ["./two/*.js"], "@t/*": ["./one/*"]}, "two/x.ts")])
def test_of_two_keys_with_one_prefix_the_first_written_wins(tmp_path, paths, expected):
    """tsc, the keys '@t/*' and '@t/*.js' (one prefix, '@t/') for '@t/x.js': "matched pattern '@t/*'" ... "resolved
    to 'one/x.ts'" when '@t/*' is written first, and "resolved to 'two/x.ts'" when '@t/*.js' is (5.9.3, 6.0.3,
    7.0.2)"""
    files = {"tsconfig.json": _config(paths=paths), "one/x.ts": SOURCE, "two/x.ts": SOURCE}
    assert _one(tmp_path, files, "@t/x.js") == expected


def test_the_targets_are_tried_in_written_order(tmp_path):
    """tsc: "Module name '@m/a' was successfully resolved to 'second/a.ts'", "Module name '@m/b' was successfully
    resolved to 'first/b.ts'" (5.9.3, 6.0.3, 7.0.2)"""
    files = {"tsconfig.json": _config(paths={"@m/*": ["./first/*", "./second/*"]}),
             "second/a.ts": SOURCE, "first/b.ts": SOURCE, "second/b.ts": SOURCE}
    found = _resolve(tmp_path, files, [("src/main.ts", "@m/a"), ("src/main.ts", "@m/b")])
    assert list(found.values()) == ["second/a.ts", "first/b.ts"]


# ---------- baseUrl (agreed with 5.9.3 and 6.0.3) ----------

def test_base_url_alone_and_an_import_no_key_matches_are_read_below_the_base_url(tmp_path):
    """tsc 5.9.3: "'baseUrl' option is set to '.../src', using this value to resolve non-relative module name
    'components/Button'." ... "resolved to 'src/components/Button.ts'", with and without a `paths` key that does not
    match the import; 6.0.3 the same, with error TS5101 "Option 'baseUrl' is deprecated and will stop functioning in
    TypeScript 7.0" (7.0.2: see test_typescript_7_no_longer_reads_base_url)"""
    alone = {"tsconfig.json": _config(baseUrl="src"), "src/components/Button.ts": SOURCE}
    assert _one(tmp_path / "alone", alone, "components/Button") == "src/components/Button.ts"
    beside = {"tsconfig.json": _config(baseUrl="src", paths={"@m/*": ["missing/*"]}),
              "src/components/Button.ts": SOURCE}
    assert _one(tmp_path / "beside", beside, "components/Button") == "src/components/Button.ts"


def test_base_url_is_relative_to_the_file_that_writes_it(tmp_path):
    """tsc 5.9.3, configs/base.json writes `"baseUrl": "../src"` and `"@b/*": ["./b/*"]`, tsconfig.json extends it:
    `--showConfig` gives `"baseUrl": "./src"`, and "Module name '@b/a' was successfully resolved to 'src/b/a.ts'"
    (6.0.3 the same, with TS5101; 7.0.2: not resolved, see test_typescript_7_no_longer_reads_base_url)"""
    files = {"configs/base.json": _config(baseUrl="../src", paths={"@b/*": ["./b/*"]}),
             "tsconfig.json": {"extends": "./configs/base.json"}, "src/b/a.ts": SOURCE}
    assert _one(tmp_path, files, "@b/a") == "src/b/a.ts"


def test_paths_without_base_url_are_relative_to_the_file_that_writes_them(tmp_path):
    """tsc: configs/base.json writes `"@b/*": ["../shared/*"]` without a baseUrl: "Module name '@b/a' was successfully
    resolved to 'shared/a.ts'" (5.9.3, 6.0.3, 7.0.2)"""
    files = {"configs/base.json": _config(paths={"@b/*": ["../shared/*"]}),
             "tsconfig.json": {"extends": "./configs/base.json", "include": ["src", "shared"]}, "shared/a.ts": SOURCE}
    assert _one(tmp_path, files, "@b/a") == "shared/a.ts"


# ---------- extends (agreed) ----------

def test_a_list_of_extends_takes_the_later_over_the_earlier_and_paths_whole(tmp_path):
    """tsc 5.9.3, `"extends": ["./one.json", "./two"]`, one.json with `"baseUrl": "one"` and `"@1/*"`, two.json with
    `"@2/*": ["./y/*"]`: `--showConfig` gives `"baseUrl": "./one"` and `paths` with `"@2/*"` only; "Module name '@1/a'
    was not resolved", "Module name '@2/a' was successfully resolved to 'one/y/a.ts'" (6.0.3 the same; 7.0.2 reads
    no baseUrl and gives 'y/a.ts')"""
    files = {"one.json": _config(baseUrl="one", paths={"@1/*": ["./x/*"]}),
             "two.json": {"compilerOptions": {"paths": {"@2/*": ["./y/*"]}}},
             "tsconfig.json": {"extends": ["./one.json", "./two"], "include": ["src", "one"]},
             "one/x/a.ts": SOURCE, "one/y/a.ts": SOURCE, "y/a.ts": SOURCE}
    found = _resolve(tmp_path, files, [("src/main.ts", "@1/a"), ("src/main.ts", "@2/a")])
    assert list(found.values()) == [None, "one/y/a.ts"]


def test_the_own_values_go_over_a_list_of_extends(tmp_path):
    """tsc 5.9.3: the file's own `"baseUrl": "."` over one.json's: `--showConfig` gives `"baseUrl": "./"`, and
    "Module name '@2/a' was successfully resolved to 'y/a.ts'" (6.0.3 and 7.0.2 the same answer)"""
    files = {"one.json": _config(baseUrl="one", paths={"@1/*": ["./x/*"]}),
             "two.json": {"compilerOptions": {"paths": {"@2/*": ["./y/*"]}}},
             "tsconfig.json": {"extends": ["./one.json", "./two.json"], "compilerOptions": {"baseUrl": "."},
                               "include": ["src", "one", "y"]},
             "one/y/a.ts": SOURCE, "y/a.ts": SOURCE}
    assert _one(tmp_path, files, "@2/a") == "y/a.ts"


def test_an_extends_that_names_a_directory_is_not_read_as_its_tsconfig(tmp_path):
    """tsc: `"extends": "./base"` beside base/tsconfig.json: "error TS6053: File './base' not found." and "Module name
    '@d/a' was not resolved" (5.9.3, 6.0.3, 7.0.2)"""
    files = {"base/tsconfig.json": _config(paths={"@d/*": ["../d/*"]}),
             "tsconfig.json": {"extends": "./base", "compilerOptions": OPTIONS}, "d/a.ts": SOURCE}
    assert _one(tmp_path, files, "@d/a") is None


def test_an_extends_that_names_a_missing_file_leaves_the_own_values(tmp_path):
    """tsc 5.9.3: "error TS5083: Cannot read file '.nuxt/tsconfig.json'." and still "Module name 'lib/a' was
    successfully resolved to 'lib/a.ts'" by the file's own baseUrl (6.0.3 the same; 7.0.2: not resolved, see
    test_typescript_7_no_longer_reads_base_url; Headrace logs a warning)"""
    files = {"tsconfig.json": {"extends": "./.nuxt/tsconfig.json", **_config(baseUrl=".")}, "lib/a.ts": SOURCE}
    assert _one(tmp_path, files, "lib/a") == "lib/a.ts"


def test_a_loop_of_extends_keeps_what_the_files_of_the_loop_declare(tmp_path):
    """tsc 5.9.3: "error TS18000: Circularity detected while resolving configuration: tsconfig.json -> loop.json ->
    tsconfig.json" and still "Module name '@d/a' was successfully resolved to 'd/a.ts'" by loop.json's paths and
    tsconfig.json's baseUrl (6.0.3 the same; 7.0.2 gives 'd/a.ts' too)"""
    files = {"tsconfig.json": {"extends": "./loop.json", **_config(baseUrl=".")},
             "loop.json": {"extends": "./tsconfig.json", "compilerOptions": {"paths": {"@d/*": ["./d/*"]}}},
             "d/a.ts": SOURCE}
    assert _one(tmp_path, files, "@d/a") == "d/a.ts"


# ---------- the configuration of a file: the language service (agreed) ----------

def test_tsconfig_json_comes_before_jsconfig_json_in_one_directory(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): src/main.ts is in the project "tsconfig.json" and '@/a' resolves to
    "t/a.ts" (jsconfig.json maps '@/*' to './j/*')"""
    files = {"tsconfig.json": _config(paths={"@/*": ["./t/*"]}), "jsconfig.json": _config(paths={"@/*": ["./j/*"]}),
             "t/a.ts": SOURCE, "j/a.ts": SOURCE}
    assert _one(tmp_path, files, "@/a") == "t/a.ts"


def test_a_jsconfig_json_alone_governs_a_javascript_file(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): src/main.js is in the project "jsconfig.json" and '@/a' resolves to
    "src/a.js" (tsc itself reads only tsconfig.json)"""
    files = {"jsconfig.json": _config(paths={"@/*": ["./src/*"]}), "src/a.js": SOURCE}
    assert _one(tmp_path, files, "@/a", importer="src/main.js") == "src/a.js"


def test_a_nearer_configuration_without_aliases_ends_the_search(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): sub/deep/m.ts is in the project "sub/tsconfig.json" and '@/a' is not
    resolved; subway/m.ts is in "tsconfig.json" and '@/a' resolves to "src/a.ts\""""
    files = {"tsconfig.json": _config(paths={"@/*": ["./src/*"]}), "sub/tsconfig.json": {"compilerOptions": OPTIONS},
             "src/a.ts": SOURCE}
    found = _resolve(tmp_path, files, [("sub/deep/m.ts", "@/a"), ("subway/m.ts", "@/a")])
    assert list(found.values()) == [None, "src/a.ts"]


def test_the_solution_form_of_create_vue_resolves_through_its_reference(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): tsconfig.json with `"files": []` and references to tsconfig.node.json
    (no paths) and tsconfig.app.json (`"@/*": ["./src/*"]`): src/main.ts is in the project "tsconfig.app.json" and
    '@/a' resolves to "src/a.ts\""""
    files = {"tsconfig.json": {"files": [], "references": [{"path": "./tsconfig.node.json"},
                                                          {"path": "./tsconfig.app.json"}]},
             "tsconfig.node.json": {**_config(composite=True), "include": ["vite.config.ts"]},
             "tsconfig.app.json": {**_config(composite=True, paths={"@/*": ["./src/*"]}), "include": ["src/**/*"]},
             "vite.config.ts": SOURCE, "src/a.ts": SOURCE}
    assert _one(tmp_path, files, "@/a") == "src/a.ts"


# ---------- # imports (agreed) ----------

def test_a_hash_import_tries_paths_before_package_json_imports(tmp_path):
    """tsc: `paths` `"#cfg": ["./cfg/paths"]` and `imports` `"#cfg": "./cfg/imports.js"`: "Module name '#cfg' was
    successfully resolved to 'cfg/paths.ts'" (5.9.3, 6.0.3, 7.0.2)"""
    files = {"tsconfig.json": _config(paths={"#cfg": ["./cfg/paths"]}),
             "package.json": {"name": "p", "type": "module", "imports": {"#cfg": "./cfg/imports.js"}},
             "cfg/paths.ts": SOURCE, "cfg/imports.ts": SOURCE}
    assert _one(tmp_path, files, "#cfg") == "cfg/paths.ts"


NODE_IMPORTS = {
    "#c": {"browser": "./b.js", "node": "./c.node.js", "default": "./c.js"},
    "#x": {"require": "./r.js", "import": "./i.js"},
    "#d": {"node": "./missing.js", "default": "./d.js"},
    "#t": {"types": "./t.d.ts", "default": "./t.js"},
    "#l": ["./l1-missing.js", "./l2.js"],
    "#n": {"node": {"import": "./ni.js", "require": "./nr.js"}, "default": "./nd.js"},
    "#w/*": "./w/*.js",
}
NODE_FILES = ("b.js", "c.node.js", "c.js", "r.js", "i.js", "d.js", "t.d.ts", "t.js", "l2.js", "ni.js", "nr.js", "nd.js",
              "w/a.js")


def _node(root, spec, importer):
    files = {"package.json": {"name": "p", "imports": NODE_IMPORTS}, **{name: SOURCE for name in NODE_FILES}}
    return _one(root, files, spec, importer=importer)


@pytest.mark.parametrize("spec, importer, node", [
    ("#c", "main.mjs", "c.node.js"), ("#c", "main.cjs", "c.node.js"),
    ("#t", "main.mjs", "t.js"), ("#t", "main.cjs", "t.js"),
    ("#n", "main.mjs", "ni.js"),
    ("#w/a", "main.mjs", "w/a.js"), ("#w/a", "main.cjs", "w/a.js"),
    ("#l", "main.mjs", None), ("#l", "main.cjs", None)])
def test_node_s_conditions_in_written_order(tmp_path, spec, importer, node):
    """Node 22.23.5 (20.20.2 the same), `import()` from main.mjs and `require()` from main.cjs: '#c' gives c.node.js
    (`node` before `default`, `browser` skipped), '#t' t.js (`types` and its t.d.ts skipped), '#n' from an ES module ni.js, '#w/a'
    w/a.js, and '#l' (`["./l1-missing.js", "./l2.js"]`) "error ERR_MODULE_NOT_FOUND" / "error MODULE_NOT_FOUND" (an
    array falls back only past an invalid target, not past a missing file; Headrace names no file either)"""
    assert _node(tmp_path, spec, importer) == node


# ---------- where the compiler and Headrace differ (strict expected failures) ----------

DIFFERS = "the compiler and Headrace differ (js-aliases-node-report.md); Headrace's rule is unchanged"


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": tsc: not resolved (no baseUrl after a matched key without a file); "
                                                 "Headrace tries baseUrl")
def test_a_matched_key_without_a_file_does_not_try_base_url(tmp_path):
    """tsc 5.9.3: "Module name '@m/a', matched pattern '@m/*'." "Trying substitution 'missing/*', candidate module
    location: 'missing/a'." then "Loading module '@m/a' from 'node_modules' folder" and "Module name '@m/a' was not
    resolved", although src/@m/a.ts exists below `"baseUrl": "src"` (6.0.3 the same). Headrace gives src/@m/a.ts
    (CONFIG.md states this as a departure on purpose)"""
    files = {"tsconfig.json": _config(baseUrl="src", paths={"@m/*": ["missing/*"]}), "src/@m/a.ts": SOURCE}
    assert _one(tmp_path, files, "@m/a") is None


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": language service: an inferred project, not resolved; in Headrace a "
                                                 "configuration governs every file below it")
def test_a_file_outside_the_include_of_the_nearest_configuration_is_not_governed_by_it(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): with `"include": ["src"]`, scripts/x.ts is in an "inferred project"
    and '@/a' is not resolved (src/main.ts, in "tsconfig.json", resolves it to "src/a.ts"). Headrace gives src/a.ts for
    both (CONFIG.md states this as a departure on purpose)"""
    files = {"tsconfig.json": {**_config(paths={"@/*": ["./src/*"]}), "include": ["src"]}, "src/a.ts": SOURCE}
    assert _one(tmp_path, files, "@/a", importer="scripts/x.ts") is None


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": language service: the reference whose include holds the file "
                                                 "(src/a.ts); Headrace takes the references together, the first "
                                                 "written winning (ruling 3)")
def test_a_referenced_configuration_is_chosen_by_its_include(tmp_path):
    """Language service 5.9.3 (6.0.3 the same): tsconfig.node.json (`"@/*": ["./node/*"]`, include vite.config.ts
    and node/) is referenced before tsconfig.app.json (`"@/*": ["./src/*"]`, include src/): src/main.ts is in the
    project "tsconfig.app.json" and '@/a' resolves to "src/a.ts". Headrace gives node/a.ts"""
    files = {"tsconfig.json": {"files": [], "references": [{"path": "./tsconfig.node.json"},
                                                          {"path": "./tsconfig.app.json"}]},
             "tsconfig.node.json": {**_config(composite=True, paths={"@/*": ["./node/*"]}),
                                    "include": ["vite.config.ts", "node/**/*"]},
             "tsconfig.app.json": {**_config(composite=True, paths={"@/*": ["./src/*"]}), "include": ["src/**/*"]},
             "vite.config.ts": SOURCE, "node/a.ts": SOURCE, "src/a.ts": SOURCE}
    assert _one(tmp_path, files, "@/a") == "src/a.ts"


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": tsc: baseUrl before package.json imports (#cfg.ts); Headrace tries "
                                                 "imports first")
def test_a_hash_import_tries_base_url_before_package_json_imports(tmp_path):
    """tsc 5.9.3: "Resolving module name '#cfg' relative to base url '...' - '.../#cfg'." "File '.../#cfg.ts' exists -
    use it as a name resolution result." (6.0.3 the same; 7.0.2 reads no baseUrl and gives 'cfg.ts'). Headrace gives
    cfg.ts (the `imports` target "./cfg.js")"""
    files = {"tsconfig.json": _config(baseUrl="."),
             "package.json": {"name": "p", "type": "module", "imports": {"#cfg": "./cfg.js"}},
             "#cfg.ts": SOURCE, "cfg.ts": SOURCE}
    assert _one(tmp_path, files, "#cfg") == "#cfg.ts"


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": Node: the import or require condition by the way the file loads; "
                                                 "Headrace does not tell an import from a require")
@pytest.mark.parametrize("spec, importer, node", [("#x", "main.mjs", "i.js"), ("#n", "main.cjs", "nr.js")])
def test_node_takes_import_or_require_by_the_way_the_file_loads(tmp_path, spec, importer, node):
    """Node 22.23.5 (20.20.2 the same): '#x' (`{"require": "./r.js", "import": "./i.js"}`) gives i.js to `import()`
    and r.js to `require()`; '#n' (`{"node": {"import": "./ni.js", "require": "./nr.js"}, ...}`) gives ni.js and nr.js.
    Headrace gives every importer the conditions' targets in written order: r.js for '#x', ni.js for '#n'"""
    assert _node(tmp_path, spec, importer) == node


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": Node: ERR_MODULE_NOT_FOUND, no fall back past a matched condition; "
                                                 "Headrace passes on to the next condition's target")
def test_node_does_not_fall_back_past_a_matched_condition_whose_file_is_missing(tmp_path):
    """Node 22.23.5 (20.20.2 the same): '#d' (`{"node": "./missing.js", "default": "./d.js"}`) gives "error
    ERR_MODULE_NOT_FOUND" to `import()` and "error MODULE_NOT_FOUND" to `require()`. Headrace gives d.js"""
    assert _node(tmp_path, "#d", "main.mjs") is None


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": tsc: the TypeScript source of a .js name first (one/x.ts); Headrace "
                                                 "tries the name as written with the extensions before it")
@pytest.mark.parametrize("spec, importer", [("@t/x.js", "src/main.ts"), ("./x.js", "one/m.ts")])
def test_a_js_name_is_read_as_its_typescript_source_before_any_added_extension(tmp_path, spec, importer):
    """tsc: "File name 'one/x.js' has a '.js' extension - stripping it." "File 'one/x.ts' exists - use it as a name
    resolution result." beside one/x.js.ts, for the alias '@t/x.js' and the relative './x.js' alike (5.9.3, 6.0.3,
    7.0.2). Headrace gives one/x.js.ts (the reading of a relative import, which the aliases share)"""
    files = {"tsconfig.json": _config(paths={"@t/*": ["./one/*"]}), "one/x.js.ts": SOURCE, "one/x.ts": SOURCE}
    assert _one(tmp_path, files, spec, importer=importer) == "one/x.ts"


@pytest.mark.xfail(strict=True, reason=DIFFERS + ": tsc 7.0.2: baseUrl removed, not resolved; Headrace reads it "
                                                 "(ruling 5)")
def test_typescript_7_no_longer_reads_base_url(tmp_path):
    """tsc 7.0.2: "error TS5102: Option 'baseUrl' has been removed. Please remove it from your configuration." and
    "Module name 'components/Button' was not resolved" (5.9.3 resolves it to 'src/components/Button.ts'; 6.0.3 too,
    with error TS5101). Headrace gives src/components/Button.ts"""
    files = {"tsconfig.json": _config(baseUrl="src"), "src/components/Button.ts": SOURCE}
    assert _one(tmp_path, files, "components/Button") is None
