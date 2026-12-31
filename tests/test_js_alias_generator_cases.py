"""What the JS/TS framework generators the aliases design names (its section 7, "Not verified": create-next-app,
create-vue, Nuxt, SvelteKit, Angular and Nx) write today, and what Headrace's resolver makes of each generator's own
aliases, against the compiler's answer.

Each generator was run once with its defaults (non-interactive flags, TypeScript where offered) in a container
(podman, node:22, Node 22.23.5, 2026-11-27): create-next-app 16.4.6 (`--yes --ts --use-npm`; Next 16.4.6, TypeScript
5.9.3), create-vue 3.24.0 (`--ts`; Vue 3.5.46, TypeScript 6.0.3), create-nuxt 4.1.0 (`--template minimal --no-modules`;
Nuxt 4.7.0, no TypeScript installed: 6.0.3 and 7.0.2 were used), sv 1.7.1 (`create --template minimal --types ts
--no-add-ons`; SvelteKit 3.4.1, TypeScript 6.0.3), @angular/cli 22.3.0 (`new --defaults --ssr=false`, then
`ng generate library my-lib`; TypeScript 6.0.3), create-nx-workspace 24.1.0 (`--preset=ts`, with and without
`--workspaces=false`, then `nx g @nx/js:lib` twice; TypeScript 6.0.3). The configuration files Headrace reads (the
files on the way up from the importer and the target, and every file their extends and references name) are kept
verbatim under tests/fixtures/js_generators/<generator>/; each test copies them, writes the importer and the target
source files, and asks Headrace's resolver. No test runs Node.

The compiler: `tsc -p <configuration> --noEmit --traceResolution` with the project's own TypeScript (5.9.3 or 6.0.3)
and with 6.0.3 and 7.0.2 (all agree on every import here), from the configuration that governs the importer (for
Nuxt's server file the referenced .nuxt/tsconfig.server.json, whose include holds server/, as an editor chooses it).
Where Headrace agrees, the test pins the agreed answer; where it differs, the test states the compiler's answer and is a
strict expected failure. The scripts, the generated configuration files and every trace are kept by the lead outside
the repository (the stream js-aliases-node of 2026-11-27, its generators).
"""
import shutil
from pathlib import Path

import pytest

from headrace.language_suffixes import JS_TS_SUFFIXES
from headrace.resolution import ImportResolver, ResolutionContext

from _js_workspace_projects import write_files

FIXTURES = Path(__file__).parent / "fixtures" / "js_generators"
SOURCE = "export const x = 1;\n"


def _resolve(tmp_path, generator, sources, imports):
    """{(importer, import): the file Headrace's resolver gives, or None where it keeps the import's string}, for the
    generator's configuration files with the source files written beside them (every JS/TS file listed, those in
    hidden directories too)"""
    root = tmp_path / generator
    shutil.copytree(FIXTURES / generator, root)
    write_files(root, {**sources, **{importer: "export {};\n" for importer, _ in imports}})
    paths = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.name.endswith(JS_TS_SUFFIXES))
    context = ResolutionContext.from_project_map({"files": [{"path": path} for path in paths]}, root)
    resolver = ImportResolver(paths, context=context)
    found = {}
    for importer, spec in imports:
        answer = resolver.resolve(importer, spec)
        found[(importer, spec)] = None if answer == spec else answer
    return found


def _one(tmp_path, generator, sources, importer, spec):
    return _resolve(tmp_path, generator, sources, [(importer, spec)])[(importer, spec)]


# ---------- create-next-app: "@/*" in tsconfig.json (agreed) ----------

def test_create_next_app_at_alias(tmp_path):
    """create-next-app 16.4.6 writes `"paths": {"@/*": ["./*"]}` in tsconfig.json (no baseUrl). tsc 5.9.3 (and 6.0.3,
    7.0.2), app/probe.ts: "Module name '@/lib/util' was successfully resolved to 'lib/util.ts'" """
    assert _one(tmp_path, "next", {"lib/util.ts": SOURCE}, "app/probe.ts", "@/lib/util") == "lib/util.ts"


# ---------- create-vue: "@/*" in tsconfig.app.json, reached by the solution form (agreed) ----------

def test_create_vue_at_alias_through_the_references(tmp_path):
    """create-vue 3.24.0 writes tsconfig.json with `"files": []` and references to tsconfig.node.json and
    tsconfig.app.json; tsconfig.app.json extends the package @vue/tsconfig and writes `"@/*": ["./src/*"]`. tsc 6.0.3
    (and 7.0.2) -p tsconfig.app.json, src/probe.ts: "Module name '@/lib/util' was successfully resolved to
    'src/lib/util.ts'" """
    assert _one(tmp_path, "vue", {"src/lib/util.ts": SOURCE}, "src/probe.ts", "@/lib/util") == "src/lib/util.ts"


# ---------- Nuxt: the aliases of the four .nuxt configurations the root references ----------

NUXT_SOURCES = {"app/utils/util.ts": SOURCE, "shared/s.ts": SOURCE,
                ".nuxt/imports.d.ts": "export {};\n", ".nuxt/types/nitro-imports.d.ts": "export {};\n"}


@pytest.mark.parametrize("importer, spec, expected", [
    ("app/probe.ts", "~/utils/util", "app/utils/util.ts"), ("app/probe.ts", "@/utils/util", "app/utils/util.ts"),
    ("app/probe.ts", "~~/shared/s", "shared/s.ts"), ("app/probe.ts", "#shared/s", "shared/s.ts"),
    ("server/api/probe.ts", "#shared/s", "shared/s.ts")])
def test_nuxt_app_aliases(tmp_path, importer, spec, expected):
    """create-nuxt 4.1.0 (Nuxt 4.7.0) writes tsconfig.json with `"files": []` and references to
    .nuxt/tsconfig.app.json, .server, .shared and .node (written by `nuxt prepare` on install), whose paths hold
    "~/*" and "@/*" (["../app/*"]), "~~/*" (["../*"]) and "#shared/*" (["../shared/*"]), no baseUrl. tsc 6.0.3 (and
    7.0.2) -p .nuxt/tsconfig.app.json, app/probe.ts: "Module name '~/utils/util' was successfully resolved to
    'app/utils/util.ts'", the same for '@/utils/util'; "Module name '~~/shared/s' ... 'shared/s.ts'", the same for
    '#shared/s'; -p .nuxt/tsconfig.server.json, server/api/probe.ts: "Module name '#shared/s' ... 'shared/s.ts'" """
    assert _one(tmp_path, "nuxt", NUXT_SOURCES, importer, spec) == expected


@pytest.mark.xfail(strict=True, reason="tsc resolves '#imports' to the declaration file .nuxt/imports.d.ts; Headrace "
                   "reads the target .nuxt/imports as a relative import, which never takes a declaration file")
def test_nuxt_imports_alias_names_a_declaration_file(tmp_path):
    """.nuxt/tsconfig.app.json writes `"#imports": ["./imports"]`; the file is .nuxt/imports.d.ts. tsc 6.0.3 (and
    7.0.2) -p .nuxt/tsconfig.app.json, app/probe.ts: "Module name '#imports' was successfully resolved to
    '.nuxt/imports.d.ts'" (Headrace: not resolved; the scan does not walk .nuxt either)"""
    assert _one(tmp_path, "nuxt", NUXT_SOURCES, "app/probe.ts", "#imports") == ".nuxt/imports.d.ts"


@pytest.mark.xfail(strict=True, reason="tsc, from .nuxt/tsconfig.server.json (the reference whose include holds "
                   "server/), resolves '#imports' to .nuxt/types/nitro-imports.d.ts; Headrace takes the references "
                   "together, the first written (tsconfig.app.json, './imports') wins, and takes no declaration file")
def test_nuxt_server_imports_alias_comes_from_the_server_configuration(tmp_path):
    """.nuxt/tsconfig.server.json writes `"#imports": ["./types/nitro-imports"]` (the app configuration
    `["./imports"]`). tsc 6.0.3 (and 7.0.2) -p .nuxt/tsconfig.server.json, server/api/probe.ts: "Module name
    '#imports' was successfully resolved to '.nuxt/types/nitro-imports.d.ts'" """
    assert _one(tmp_path, "nuxt", NUXT_SOURCES, "server/api/probe.ts", "#imports") == ".nuxt/types/nitro-imports.d.ts"


# ---------- SvelteKit: "#lib" in package.json imports; "$lib" no longer declared ----------

SVELTE_SOURCES = {"src/lib/index.ts": SOURCE, "src/lib/util.ts": SOURCE}


@pytest.mark.parametrize("spec, expected", [
    ("#lib", "src/lib/index.ts"), ("#lib/util.js", "src/lib/util.ts"), ("$lib/util", None)])
def test_sveltekit_lib_aliases(tmp_path, spec, expected):
    """sv 1.7.1 (SvelteKit 3.4.1) writes package.json `"imports": {"#lib": "./src/lib/index.js", "#lib/*":
    "./src/lib/*"}` and tsconfig.json `"extends": "$app/tsconfig"` (a package SvelteKit writes in node_modules, with
    `"paths": {}`); "$lib" is no longer a path. tsc 6.0.3 (and 7.0.2), src/routes/probe.ts: "Module name '#lib' was
    successfully resolved to 'src/lib/index.ts'", "Module name '#lib/util.js' was successfully resolved to
    'src/lib/util.ts'", "Module name '$lib/util' was not resolved" """
    assert _one(tmp_path, "sveltekit", SVELTE_SOURCES, "src/routes/probe.ts", spec) == expected


@pytest.mark.xfail(strict=True, reason="tsc does not resolve '#lib/util' (the imports target './src/lib/util' names "
                   "no file; no extension is added to an imports target); Headrace reads the target as a relative "
                   "import and gives src/lib/util.ts")
def test_sveltekit_lib_subpath_without_an_extension(tmp_path):
    """tsc 6.0.3 (and 7.0.2): "Using 'imports' subpath '#lib/*' with target './src/lib/util'." "Import specifier
    '#lib/util' does not exist in package.json scope", "Module name '#lib/util' was not resolved" """
    assert _one(tmp_path, "sveltekit", SVELTE_SOURCES, "src/routes/probe.ts", "#lib/util") is None


# ---------- Angular: a library's path to its build output (agreed) ----------

def test_angular_library_path_to_dist_is_not_resolved_before_a_build(tmp_path):
    """@angular/cli 22.3.0 writes no alias for an application; `ng generate library my-lib` adds to tsconfig.json
    `"paths": {"my-lib": ["./dist/my-lib"]}` (the build output). tsc 6.0.3 (and 7.0.2) -p tsconfig.app.json,
    src/app/probe.ts: "Module name 'my-lib', matched pattern 'my-lib'." "Trying substitution './dist/my-lib'" ...
    "Module name 'my-lib' was not resolved" """
    sources = {"projects/my-lib/src/public-api.ts": SOURCE}
    assert _one(tmp_path, "angular", sources, "src/app/probe.ts", "my-lib") is None


# ---------- Nx: workspace packages (preset ts) and tsconfig.base.json paths (--workspaces=false) (agreed) ----------

def test_nx_workspace_package_with_its_source_condition(tmp_path):
    """create-nx-workspace 24.1.0 `--preset=ts` writes package.json workspaces ["packages/*"], tsconfig.base.json with
    `"customConditions": ["@nx-ws/source"]` and no paths, and a library whose exports "." gives the condition
    "@nx-ws/source" "./src/index.ts" before "import" "./dist/index.js". tsc 6.0.3 (and 7.0.2) -p
    packages/other-lib/tsconfig.lib.json: "Module name '@nx-ws/my-lib' was successfully resolved to
    'packages/my-lib/src/index.ts'", after "Matched 'exports' condition '@nx-ws/source'." and "Using 'exports' subpath
    '.' with target './src/index.ts'.": the source condition is matched before "import", so dist is not consulted.
    Headrace takes no custom condition; dist is no scanned file, so the import falls through to the source entry
    src/index"""
    sources = {"packages/my-lib/src/index.ts": SOURCE}
    assert _one(tmp_path, "nx", sources, "packages/other-lib/src/probe.ts", "@nx-ws/my-lib") == \
        "packages/my-lib/src/index.ts"


def test_nx_without_workspaces_base_paths(tmp_path):
    """create-nx-workspace 24.1.0 `--preset=ts --workspaces=false` writes tsconfig.base.json (no tsconfig.json at the
    root) with `"paths": {"@nx-paths/my-lib": ["./libs/my-lib/src/index.ts"]}`; each library's tsconfig.json extends
    it. tsc 6.0.3 (and 7.0.2) -p libs/other-lib/tsconfig.lib.json: "Module name '@nx-paths/my-lib' was successfully
    resolved to 'libs/my-lib/src/index.ts'" """
    sources = {"libs/my-lib/src/index.ts": SOURCE}
    assert _one(tmp_path, "nx_without_workspaces", sources, "libs/other-lib/src/probe.ts", "@nx-paths/my-lib") == \
        "libs/my-lib/src/index.ts"
