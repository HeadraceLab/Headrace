"""The descriptions the workspace oracle runs on (tests/_js_workspace_projects.py): each states, import by import,
the file the rule of the design's section 2 names, written by hand from the rule. Between them they hold the forms
of a workspace root (a list, a mapping, pnpm-workspace.yaml with an exclusion, lerna.json, two declarations in one
directory, the globs *, ? and **, a leading ./ and a trailing /), names that are scoped, unscoped and different from
the directory, every entry form and the cases that name no file, importers in the same package, in another
package, loose below a root, in another workspace and in no workspace, type-only imports, and the conditions of an
exports map with React's and Vue's shapes.
"""
from _js_workspace_projects import Description, Import, Layer

# Section 1 of the design: the list form, a cycle through two names, two layer findings
LIST_FORM = Description(
    "list_form",
    {"package.json": {"private": True, "workspaces": ["packages/*", "apps/*"]},
     "packages/shared/package.json": {"name": "shared"},
     "packages/react/package.json": {"name": "react"},
     "packages/ui/package.json": {"name": "@acme/ui", "main": "dist/index.js"},
     "packages/utils/package.json": {"name": "shared-utils", "main": "lib/main.js"},
     "apps/web/package.json": {"name": "web"}},
    (Import("packages/shared/index.js", "react", "packages/react/index.js"),
     Import("packages/react/index.js", "shared/ReactSymbols", "packages/shared/ReactSymbols.js"),
     Import("packages/react/index.js", "shared", "packages/shared/index.js"),
     Import("apps/web/src/main.ts", "@acme/ui", "packages/ui/src/index.ts"),
     Import("apps/web/src/main.ts", "shared-utils", "packages/utils/lib/main.js", "require"),
     Import("apps/web/src/main.ts", "lodash", None)),
    layers=(Layer("shared", "packages/shared/**", ("react",)), Layer("react", "packages/react/**"),
            Layer("ui", "packages/ui/**"), Layer("utils", "packages/utils/**"),
            Layer("apps", "apps/**", ("utils",))))

# The mapping form (Yarn classic), ** across segments, an exclusion, ./ and a trailing /, ? within a segment
MAPPING_FORM = Description(
    "mapping_form",
    {"package.json": {"name": "m", "workspaces": {"packages": ["packages/**", "!packages/legacy/**", "./tools/cli/",
                                                                 "kits/kit?"], "nohoist": ["**/x"]}},
     "packages/a/package.json": {"name": "a"}, "packages/b/package.json": {"name": "b"},
     "packages/group/c/package.json": {"name": "group-c"},
     "packages/legacy/old/package.json": {"name": "old"},
     "tools/cli/package.json": {"name": "cli"},
     "kits/kit1/package.json": {"name": "kit-one"}, "kits/kit10/package.json": {"name": "kit-ten"}},
    (Import("packages/a/index.js", "b", "packages/b/index.js"),
     Import("packages/a/index.js", "cli", "tools/cli/index.js", "export"),
     Import("packages/a/index.js", "old", None),
     Import("packages/a/index.js", "group-c", "packages/group/c/index.js", "dynamic"),
     Import("packages/a/index.js", "kit-one", "kits/kit1/index.js", "side"),
     Import("packages/a/index.js", "kit-ten", None),
     Import("packages/group/c/index.js", "a", "packages/a/index.js")),
    others=("packages/legacy/old/index.js", "kits/kit10/index.js"),
    layers=(Layer("a", "packages/a/**", ("cli",)), Layer("cli", "tools/**"), Layer("group", "packages/group/**")))

# pnpm-workspace.yaml with an exclusion; scoped names; a name that differs from its directory; the entry the manifest
# declares before the source entry when it is a scanned file (the designer's ruling of 2026-11-25)
PNPM_FORM = Description(
    "pnpm_form",
    {"package.json": {"name": "p", "private": True}, "tsconfig.json": {"compilerOptions": {}},
     "pnpm-workspace.yaml": "packages:\n  - 'packages/*'\n  - 'packages-private/*'\n  - '!packages/skipped'\n"
                            "catalog:\n  typescript: ^5\n",
     "packages/shared/package.json": {"name": "@v/shared", "main": "index.js"},
     "packages/runtime/package.json": {"name": "@v/runtime"},
     "packages/compat/package.json": {"name": "@v/compat-pkg"},
     "packages/skipped/package.json": {"name": "skipped"},
     "packages-private/dts/package.json": {"name": "@v/dts"}},
    (Import("packages/runtime/src/index.ts", "@v/shared", "packages/shared/index.js"),
     Import("packages/compat/src/index.ts", "@v/runtime", "packages/runtime/src/index.ts"),
     Import("packages/compat/src/index.ts", "@v/shared/src/index", "packages/shared/src/index.ts", "export"),
     Import("packages-private/dts/src/index.ts", "@v/compat-pkg", "packages/compat/src/index.ts"),
     Import("packages-private/dts/src/index.ts", "@v/compat", None),
     Import("packages-private/dts/src/index.ts", "skipped", None),
     Import("packages/shared/src/index.ts", "@v/dts", "packages-private/dts/src/index.ts", "dynamic")),
    others=("packages/shared/src/index.ts", "packages/skipped/index.js"),
    layers=(Layer("shared", "packages/shared/**", ("private",)), Layer("runtime", "packages/runtime/**"),
            Layer("compat", "packages/compat/**", ("shared",)), Layer("private", "packages-private/**")))

# lerna.json alone
LERNA_FORM = Description(
    "lerna_form",
    {"package.json": {"name": "l"}, "lerna.json": {"version": "independent", "packages": ["modules/*"]},
     "modules/one/package.json": {"name": "one"}, "modules/two/package.json": {"name": "two", "main": "lib/two.js"}},
    (Import("modules/one/index.js", "two", "modules/two/lib/two.js", "require"),
     Import("modules/two/lib/two.js", "one", "modules/one/index.js", "require")),
    layers=(Layer("one", "modules/one/**", ("two",)), Layer("two", "modules/two/**")))

# Two declarations in one directory: their globs together
BOTH_FORMS = Description(
    "both_forms",
    {"package.json": {"name": "both", "workspaces": ["packages/*"]},
     "pnpm-workspace.yaml": "packages:\n  - libs/*\n",
     "packages/a/package.json": {"name": "a"}, "libs/b/package.json": {"name": "lib-b"}},
    (Import("packages/a/index.js", "lib-b", "libs/b/index.js"), Import("libs/b/index.js", "a", "packages/a/index.js")),
    layers=(Layer("a", "packages/**"), Layer("b", "libs/**", ("a",))))

_MAP_EXPORTS = {
    ".": {"types": "./dist/index.d.ts", "import": "./dist/index.js", "default": "./lib/entry.js"},
    "./server": "./src/entry-server.ts",
    "./client": {"types": "./dist/client.d.ts", "import": {"default": "./src/client-entry.ts"}},
    "./feat/*": "./src/features/*.ts", "./internal/*": None, "./package.json": "./package.json"}
_USER = "packages/user/index.ts"

# Every entry form of section 2, and the cases that name no file
ENTRY_FORMS = Description(
    "entry_forms",
    {"package.json": {"name": "e", "workspaces": ["packages/*"]},
     "packages/str/package.json": {"name": "str", "exports": "./source/main.js"},
     "node_modules/str/package.json": {"name": "str", "version": "9.9.9"},
     "node_modules/str/index.js": "module.exports = 'the registry copy';\n",
     "packages/map/package.json": {"name": "@s/map", "exports": _MAP_EXPORTS},
     "packages/pat/package.json": {"name": "pat", "exports": {"./a/*": "./one/*.js", "./a/b/*": "./two/*.js",
                                                                "./a/b/c": "./three.js"}},
     "packages/mm/package.json": {"name": "mm", "module": "esm/index.js", "main": "cjs/index.js"},
     "packages/onlymain/package.json": {"name": "onlymain", "main": "./lib/main"},
     "packages/declfirst/package.json": {"name": "declfirst", "main": "index.js"},
     "packages/plain/package.json": {"name": "plain"},
     "packages/declared/package.json": {"name": "declared", "main": "lib/a.js"},
     "packages/tsjs/package.json": {"name": "tsjs", "main": "./out/main.js"},
     "packages/built/package.json": {"name": "built", "main": "./distribution/index.js"},
     "packages/escape/package.json": {"name": "escape", "main": "../str/source/main.js"},
     "packages/empty/package.json": {"name": "empty"}, "packages/empty/README.md": "no source\n",
     "packages/noname/package.json": {"private": True},
     "packages/user/package.json": {"name": "user"}},
    (Import(_USER, "str", "packages/str/source/main.js"),
     Import(_USER, "@s/map", "packages/map/lib/entry.js"),
     Import(_USER, "@s/map/server", "packages/map/src/entry-server.ts"),
     Import(_USER, "@s/map/client", "packages/map/src/client-entry.ts"),
     Import(_USER, "@s/map/feat/alpha", "packages/map/src/features/alpha.ts"),
     Import(_USER, "@s/map/internal/open", "packages/map/internal/open.ts"),
     Import(_USER, "@s/map/internal/secret", "packages/map/src/internal/secret.ts"),
     Import(_USER, "@s/map/hidden", "packages/map/src/hidden.ts"),
     Import(_USER, "@s/map/nothing", None),
     Import(_USER, "pat/a/x", "packages/pat/one/x.js"),
     Import(_USER, "pat/a/b/y", "packages/pat/two/y.js"),
     Import(_USER, "pat/a/b/c", "packages/pat/three.js"),
     Import(_USER, "mm", "packages/mm/esm/index.js"),
     Import(_USER, "onlymain", "packages/onlymain/lib/main.ts"),
     Import(_USER, "declfirst", "packages/declfirst/index.js"),
     Import(_USER, "plain", "packages/plain/index.mjs"),
     Import(_USER, "plain/sub", "packages/plain/sub/index.js"),
     Import(_USER, "declared", "packages/declared/lib/a.js"),
     Import(_USER, "tsjs", "packages/tsjs/out/main.ts"),
     Import(_USER, "built", None),
     Import(_USER, "escape", "packages/escape/index.js"),
     Import(_USER, "empty", None),
     Import(_USER, "noname", None),
     Import(_USER, "user/helper", "packages/user/helper.ts"),
     Import("packages/user/helper.ts", "user", _USER),
     Import("packages/str/source/main.js", "user", _USER)),
    others=("packages/pat/one/b/y.js", "packages/pat/two/c.js", "packages/mm/cjs/index.js",
            "packages/declfirst/src/index.ts", "packages/declared/index.js", "packages/built/source/index.ts",
            "packages/noname/index.js"),
    layers=(Layer("user", "packages/user/**", ("map", "built")), Layer("map", "packages/map/**"),
            Layer("built", "packages/built/**"), Layer("str", "packages/str/**", ("user",))))

# Two roots that hold one name, a nested root, a root that is not the project root, a name declared twice, loose
# files below a root, the root's own name
WORKSPACES = Description(
    "workspaces",
    {"package.json": {"name": "outer", "workspaces": ["packages/*"]},
     "packages/utils/package.json": {"name": "utils"},
     "packages/app/package.json": {"name": "app", "workspaces": ["plugins/*"]},
     "packages/app/plugins/a/package.json": {"name": "plugin-a"},
     "packages/twice1/package.json": {"name": "twice"}, "packages/twice2/package.json": {"name": "twice"},
     "compiler/package.json": {"name": "compiler-root", "workspaces": {"packages": ["packages/*"]}},
     "compiler/packages/utils/package.json": {"name": "utils"},
     "compiler/packages/core/package.json": {"name": "core"}},
    (Import("packages/app/index.js", "utils", "packages/utils/index.js"),
     Import("packages/app/index.js", "plugin-a", "packages/app/plugins/a/index.js"),
     Import("packages/app/index.js", "twice", "packages/twice1/index.js"),
     Import("packages/app/plugins/a/index.js", "utils", "packages/utils/index.js"),
     Import("packages/app/plugins/a/index.js", "app", "packages/app/index.js"),
     Import("compiler/packages/core/src/index.ts", "utils", "compiler/packages/utils/index.js"),
     Import("compiler/packages/core/src/index.ts", "app", None),
     Import("compiler/scripts/run.js", "core", "compiler/packages/core/src/index.ts", "require"),
     Import("compiler/scripts/run.js", "utils", "compiler/packages/utils/index.js", "require"),
     Import("compiler/scripts/run.js", "compiler-root", None, "require"),
     Import("scripts/build.js", "utils", "packages/utils/index.js", "require"),
     Import("scripts/build.js", "core", None, "require"),
     Import("scripts/build.js", "outer", None, "require")),
    others=("packages/twice2/index.js",),
    layers=(Layer("outer-utils", "packages/utils/**"), Layer("inner-utils", "compiler/packages/utils/**"),
            Layer("core", "compiler/packages/core/**", ("inner-utils",)),
            Layer("scripts", "scripts/**", ("outer-utils",)), Layer("app", "packages/app/**")))

# A workspace root that is not the project root, and importers in no workspace
NO_WORKSPACE = Description(
    "no_workspace",
    {"front/package.json": {"name": "front", "workspaces": ["pkgs/*"]},
     "front/pkgs/a/package.json": {"name": "a"}, "front/pkgs/b/package.json": {"name": "b"}},
    (Import("front/pkgs/a/index.js", "b", "front/pkgs/b/index.js"),
     Import("tools/gen.js", "a", None), Import("tools/gen.js", "b", None, "require")),
    layers=(Layer("a", "front/pkgs/a/**", ("b",)), Layer("b", "front/pkgs/b/**"), Layer("tools", "tools/**", ("a",))))

# A package name that is also a top-level directory: the workspace package, not the directory
TOP_LEVEL_NAME = Description(
    "top_level_name",
    {"package.json": {"name": "t", "workspaces": ["packages/*"]},
     "packages/shared/package.json": {"name": "shared"}, "packages/react/package.json": {"name": "react"}},
    (Import("packages/react/index.js", "shared", "packages/shared/index.js"),
     Import("packages/react/index.js", "shared/extra", "packages/shared/extra.js")),
    others=("shared/index.js", "shared/extra.js"),
    layers=(Layer("top", "shared/**"), Layer("package", "packages/shared/**"),
            Layer("react", "packages/react/**", ("package",))))

# Type-only imports and re-exports of a workspace name: each path keeps treating them as it treats a relative one
TYPE_ONLY = Description(
    "type_only",
    {"package.json": {"name": "t", "workspaces": ["packages/*"]},
     "packages/model/package.json": {"name": "@t/model"}, "packages/view/package.json": {"name": "@t/view"}},
    (Import("packages/view/src/index.ts", "@t/model", "packages/model/src/index.ts", "type"),
     Import("packages/view/src/index.ts", "@t/model/shapes", "packages/model/src/shapes.ts", "type_export"),
     Import("packages/view/src/index.ts", "@t/model/values", "packages/model/src/values.ts"),
     Import("packages/model/src/index.ts", "@t/view", "packages/view/src/index.ts")),
    layers=(Layer("view", "packages/view/**", ("model",)), Layer("model", "packages/model/**", ("view",))))

# exports conditions (ruling of 2026-11-25): only those Node matches for a plain import or require without flags
# give a target, nested ones under them included, and a declaration file never; each package holds cond.js and index.js
_TAKEN = ("node-addons", "node", "import", "require", "module-sync", "default")
_SKIPPED = ("types", "react-server", "browser", "worker", "development")
_CONDITIONS = {**{name: {".": {name: "./cond.js"}} for name in _TAKEN + _SKIPPED},
               "nested": {".": {"import": {"types": "./cond.d.ts", "node": "./cond.js"}}},
               "under-skipped": {".": {"browser": {"default": "./cond.js"}}},
               "declaration": {".": {"types": "./cond.js", "default": "./cond.d.ts"}},
               "declaration-string": "./cond.d.mts"}
_TAKES = set(_TAKEN) | {"nested"}
CONDITIONS = Description(
    "conditions",
    {"package.json": {"workspaces": ["packages/*", "conds/*"]}, "packages/user/package.json": {"name": "user"},
     **{f"conds/{name}/package.json": {"name": f"c-{name}", "exports": value} for name, value in _CONDITIONS.items()}},
    tuple(Import("packages/user/index.ts", f"c-{name}", f"conds/{name}/{'cond' if name in _TAKES else 'index'}.js")
          for name in _CONDITIONS),
    others=tuple(f"conds/{name}/{file}" for name in _CONDITIONS
                 for file in ("cond.js", "index.js", "cond.d.ts", "cond.d.mts")),
    layers=(Layer("user", "packages/user/**", ("conds",)), Layer("conds", "conds/**")))

# React's shape: react-server and the platform conditions before node and default
_REACT_EXPORTS = {".": {"react-server": "./react.react-server.js", "default": "./index.js"},
                  "./jsx-runtime": {"react-server": "./jsx-runtime.react-server.js", "default": "./jsx-runtime.js"},
                  "./src/*": "./src/*"}
_SERVER = {"react-server": "./server.react-server.js", "workerd": "./server.edge.js", "bun": "./server.bun.js",
           "worker": "./server.browser.js", "node": "./server.node.js", "browser": "./server.browser.js",
           "default": "./server.node.js"}
REACT_SHAPE = Description(
    "react_shape",
    {"package.json": {"workspaces": ["packages/*"]}, "packages/shared/package.json": {"name": "shared"},
     "packages/react/package.json": {"name": "react", "main": "index.js", "exports": _REACT_EXPORTS},
     "packages/react-dom/package.json": {"name": "react-dom", "main": "index.js", "exports": {"./server": _SERVER}}},
    (Import("packages/shared/ReactLazy.js", "react", "packages/react/index.js"),
     Import("packages/shared/ReactLazy.js", "react/jsx-runtime", "packages/react/jsx-runtime.js"),
     Import("packages/shared/ReactLazy.js", "react/src/ReactLazy", "packages/react/src/ReactLazy.js"),
     Import("packages/shared/ReactLazy.js", "react-dom/server", "packages/react-dom/server.node.js"),
     Import("packages/react/src/ReactLazy.js", "shared/ReactLazy", "packages/shared/ReactLazy.js")),
    others=("packages/react/react.react-server.js", "packages/react/jsx-runtime.react-server.js",
            "packages/react-dom/server.react-server.js", "packages/react-dom/server.edge.js",
            "packages/react-dom/server.bun.js", "packages/react-dom/server.browser.js"),
    layers=(Layer("shared", "packages/shared/**", ("react", "react-dom")), Layer("react", "packages/react/**"),
            Layer("react-dom", "packages/react-dom/**")))

# Vue's shape: types first under import and require, a node condition with build conditions below it, a subpath
# whose only target is a declaration file
_VUE_EXPORTS = {
    ".": {"import": {"types": "./dist/vue.d.mts", "node": "./index.mjs", "default": "./dist/vue.esm-bundler.js"},
          "require": {"types": "./dist/vue.d.ts", "node": {"production": "./dist/vue.cjs.prod.js",
                                                           "development": "./dist/vue.cjs.js", "default": "./index.js"},
                      "default": "./index.js"}},
    "./server-renderer": {
        "import": {"types": "./server-renderer/index.d.mts", "default": "./server-renderer/index.mjs"},
        "require": {"types": "./server-renderer/index.d.ts", "default": "./server-renderer/index.js"}},
    "./jsx": "./jsx.d.ts"}
VUE_SHAPE = Description(
    "vue_shape",
    {"pnpm-workspace.yaml": "packages:\n  - packages/*\n", "packages/app/package.json": {"name": "@v/app"},
     "packages/vue/package.json": {"name": "vue", "main": "index.js", "exports": _VUE_EXPORTS},
     "packages/stub/package.json": {"name": "@v/stub", "main": "index.js", "exports": {".": _VUE_EXPORTS["."]}}},
    (Import("packages/app/src/index.ts", "vue", "packages/vue/index.mjs"),
     Import("packages/app/src/index.ts", "vue/server-renderer", "packages/vue/server-renderer/index.mjs"),
     Import("packages/app/src/index.ts", "vue/jsx", None),
     Import("packages/app/src/index.ts", "@v/stub", "packages/stub/index.mjs"),
     Import("packages/vue/src/index.ts", "@v/app", "packages/app/src/index.ts")),
    others=("packages/vue/src/index.ts", "packages/vue/index.js", "packages/vue/jsx.d.ts",
            "packages/vue/dist/vue.d.mts", "packages/vue/server-renderer/index.js",
            "packages/vue/server-renderer/index.d.mts", "packages/vue/server-renderer/index.d.ts",
            "packages/stub/index.js", "packages/stub/dist/vue.d.mts"),
    layers=(Layer("app", "packages/app/**", ("vue", "stub")), Layer("vue", "packages/vue/**"),
            Layer("stub", "packages/stub/**")))

# The corners of the review of 2026-11-25 (F1, F5, F6, F8): a main of the package directory itself, an exports array,
# a package named like a Node built-in, a declared entry that is a declaration file
_C = "packages/use/index.ts"
CORNERS = Description(
    "corners",
    {"package.json": {"workspaces": ["packages/*"]}, "packages/use/package.json": {"name": "use"},
     "packages/dot/package.json": {"name": "dot", "main": "."},
     "packages/dotslash/package.json": {"name": "dotslash", "main": "./"},
     "packages/arr/package.json": {"name": "arr", "exports": {".": ["./lib/a.js", "./lib/b.js"]}},
     "packages/events/package.json": {"name": "events"},
     "packages/dts/package.json": {"name": "dts", "main": "index.d.ts"}},
    (Import(_C, "dot", "packages/dot/index.js"), Import(_C, "dotslash", "packages/dotslash/index.js"),
     Import(_C, "arr", "packages/arr/lib/a.js"), Import(_C, "events", None),
     Import(_C, "events/extra", "packages/events/extra.js"),
     Import(_C, "dts", "packages/dts/src/index.ts")),
    others=("packages/dot/src/index.ts", "packages/dotslash/src/index.ts", "packages/arr/lib/b.js",
            "packages/arr/src/index.ts", "packages/events/index.js", "packages/dts/index.d.ts"),
    layers=(Layer("use", "packages/use/**", ("dot", "events")), Layer("dot", "packages/dot*/**"),
            Layer("events", "packages/events/**")))

DESCRIPTIONS = (LIST_FORM, MAPPING_FORM, PNPM_FORM, LERNA_FORM, BOTH_FORMS, ENTRY_FORMS, WORKSPACES, NO_WORKSPACE,
                TOP_LEVEL_NAME, TYPE_ONLY, CONDITIONS, REACT_SHAPE, VUE_SHAPE, CORNERS)
