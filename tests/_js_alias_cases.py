"""The descriptions the alias oracle runs on (design of the JS/TS import aliases, sections 2, 3 and 6), written with the
generator of the workspace oracle (tests/_js_workspace_projects.py): each states, import by import, the file the rule
of section 2 names, written by hand from the rule. Between them they hold every row of section 3's table (Next.js,
create-vue, Vite with JavaScript, a bundler-only alias, Nuxt, Angular, Nx, baseUrl alone, package.json imports), the
order trial with a workspace, and the forms of section 6: an exact key beside a * key, two * keys, several targets, a
target with an extension, a directory target, a .js target whose source is .ts; extends as a string, a list, without
.json, to a package and in a loop; baseUrl with and without paths; references; a nearer configuration without
aliases; tsconfig.json beside jsconfig.json; comments, trailing commas, a byte order mark and a comment mark inside a
string; imports exact, with *, with conditions, to a package name, and an importer in a nested package.
"""
from _js_workspace_projects import Description, Import, Layer

# Section 1 of the design: the Next.js layout, the configuration written with comments and trailing commas
_NEXT_TSCONFIG = ('{ // comments and trailing commas, as the framework writes them\n'
                  '  "compilerOptions": { "paths": { "@/*": ["./src/*"], }, }, }\n')
NEXT = Description(
    "next",
    {"tsconfig.json": _NEXT_TSCONFIG, "package.json": {"name": "next-app", "private": True}},
    (Import("src/app/page.tsx", "@/components/Button", "src/components/Button.tsx"),
     Import("src/app/page.tsx", "@/lib/db", "src/lib/db.ts"),
     Import("src/app/page.tsx", "@/lib/types", "src/lib/types.ts", "type"),
     Import("src/components/Button.tsx", "@/lib/db", "src/lib/db.ts"),
     Import("src/components/Button.tsx", "react", None),
     Import("src/lib/db.ts", "@/components/Button", "src/components/Button.tsx"),
     Import("src/lib/db.ts", "@/lib", "src/lib/index.ts")),
    layers=(Layer("app", "src/app/**"), Layer("components", "src/components/**", ("app",)),
            Layer("lib", "src/lib/**", ("components", "app"))))

# create-vue: a solution tsconfig.json (no files, references); the alias in tsconfig.app.json, which extends a package;
# the alias again in vite.config.ts, which is not read
VUE = Description(
    "vue",
    {"tsconfig.json": {"files": [], "references": [{"path": "./tsconfig.node.json"}, {"path": "./tsconfig.app.json"}]},
     "tsconfig.node.json": {"extends": "@tsconfig/node22/tsconfig.json", "include": ["vite.config.*"],
                            "compilerOptions": {"types": ["node"]}},
     "tsconfig.app.json": {"extends": "@vue/tsconfig/tsconfig.dom.json", "include": ["src/**/*", "src/**/*.vue"],
                           "compilerOptions": {"paths": {"@/*": ["./src/*"]}}},
     "package.json": {"name": "vue-app", "private": True, "type": "module"}},
    (Import("src/main.ts", "@/router", "src/router/index.ts"),
     Import("src/main.ts", "vue", None),
     Import("src/router/index.ts", "@/stores/counter", "src/stores/counter.ts"),
     Import("src/stores/counter.ts", "@/router/index", "src/router/index.ts"),
     Import("src/stores/counter.ts", "pinia", None),
     Import("vite.config.ts", "node:url", None),
     Import("vite.config.ts", "vite", None)),
    layers=(Layer("router", "src/router/**"), Layer("stores", "src/stores/**", ("router",))))

# Vite with JavaScript: @ and ~ in jsconfig.json beside baseUrl; a target named with its extension
VITEJS = Description(
    "vitejs",
    {"jsconfig.json": {"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"], "~/*": ["src/*"]}}},
     "vite.config.js": "export default { resolve: { alias: { '@': '/src' } } };\n"},
    (Import("src/main.js", "@/api/client", "src/api/client.js"),
     Import("src/api/client.js", "~/components/Button.jsx", "src/components/Button.jsx"),
     Import("src/components/Button.jsx", "@/api/client", "src/api/client.js"),
     Import("src/components/Button.jsx", "react", None)),
    layers=(Layer("api", "src/api/**", ("components",)), Layer("components", "src/components/**")))

# An alias only the bundler declares (choice 4): nothing is read, nothing changes
VITEONLY = Description(
    "viteonly",
    {"vite.config.js": "export default { resolve: { alias: { '@': '/src' } } };\n"},
    (Import("src/main.js", "@/api/client", None),
     Import("src/main.js", "./api/client", "src/api/client.js")),
    layers=(Layer("main", "src/main.js", ("api",)), Layer("api", "src/api/**")))

# Nuxt: tsconfig.json extends the generated .nuxt/tsconfig.json (ruling 2: read when it is there), in a directory
# .gitignore ignores; its targets are relative to its own directory; #imports names a generated file the scan does not
# read
_NUXT_PATHS = {"~": [".."], "~/*": ["../*"], "@": [".."], "@/*": ["../*"], "~~": [".."], "~~/*": ["../*"],
               "@@": [".."], "@@/*": ["../*"], "#imports": ["./imports"]}
NUXT = Description(
    "nuxt",
    {"tsconfig.json": {"extends": "./.nuxt/tsconfig.json"}, ".nuxt/tsconfig.json": {"compilerOptions": {
        "paths": _NUXT_PATHS}}, ".gitignore": ".nuxt\nnode_modules\n", "package.json": {"name": "shop", "private": True}},
    (Import("composables/useCart.ts", "~/utils/price", "utils/price.ts"),
     Import("composables/useCart.ts", "#imports", None),
     Import("utils/price.ts", "@/composables/useCart", "composables/useCart.ts"),
     Import("components/Cart.ts", "~~/utils/price", "utils/price.ts")),
    layers=(Layer("utils", "utils/**", ("composables",)), Layer("composables", "composables/**"),
            Layer("components", "components/**")))

# Angular: baseUrl and paths in the root tsconfig.json; a library mapped to build output names no file
ANGULAR = Description(
    "angular",
    {"tsconfig.json": {"compileOnSave": False, "compilerOptions": {"baseUrl": "./", "paths": {
        "@app/*": ["src/app/*"], "@env/*": ["src/environments/*"], "my-lib": ["dist/my-lib"]}}}},
    (Import("src/main.ts", "@app/core/api.service", "src/app/core/api.service.ts"),
     Import("src/main.ts", "@env/environment", "src/environments/environment.ts"),
     Import("src/main.ts", "@angular/core", None),
     Import("src/app/core/api.service.ts", "@app/feature/page", "src/app/feature/page.ts"),
     Import("src/app/core/api.service.ts", "my-lib", None),
     Import("src/app/feature/page.ts", "src/app/core/api.service", "src/app/core/api.service.ts")),
    layers=(Layer("core", "src/app/core/**", ("feature",)), Layer("feature", "src/app/feature/**")))

# Nx: the aliases in tsconfig.base.json, which each project's tsconfig.json extends
_NX_BASE = {"compilerOptions": {"baseUrl": ".", "paths": {"@org/data": ["libs/data/src/index.ts"],
                                                           "@org/ui": ["libs/ui/src/index.ts"]}}}
NX = Description(
    "nx",
    {"package.json": {"name": "org", "private": True}, "tsconfig.base.json": _NX_BASE, "libs/data/tsconfig.json": {"extends": "../../tsconfig.base.json"},
     "libs/ui/tsconfig.json": {"extends": "../../tsconfig.base.json", "compilerOptions": {"jsx": "react-jsx"}},
     "apps/shop/tsconfig.json": {"extends": "../../tsconfig.base.json"}},
    (Import("apps/shop/src/main.ts", "@org/ui", "libs/ui/src/index.ts"),
     Import("libs/ui/src/index.ts", "@org/data", "libs/data/src/index.ts"),
     Import("libs/data/src/index.ts", "@org/ui", "libs/ui/src/index.ts"),
     Import("libs/data/src/index.ts", "rxjs", None)),
    layers=(Layer("data", "libs/data/**", ("ui",)), Layer("ui", "libs/ui/**"), Layer("apps", "apps/**")))

# baseUrl alone (choice 5): the import below it
BASEURL = Description(
    "baseurl",
    {"jsconfig.json": {"compilerOptions": {"baseUrl": "src"}}},
    (Import("src/pages/home.js", "components/Button", "src/components/Button.js"),
     Import("src/components/Button.js", "lib/db", "src/lib/db.js"),
     Import("src/lib/db.js", "components/Button", "src/components/Button.js"),
     Import("src/lib/db.js", "react", None)),
    layers=(Layer("lib", "src/lib/**", ("components",)), Layer("components", "src/components/**"),
            Layer("pages", "src/pages/**")))

# package.json imports: exact, with *, with conditions (only those Node matches, the workspaces design's reading), to a
# package name, to build output, a name no key has; an importer in a nested package (its package.json ends the
# search, with or without imports)
IMPORTS = Description(
    "imports",
    {"package.json": {"name": "app", "type": "module", "imports": {
        "#db": "./src/lib/db.js", "#internal/*": "./src/internal/*.js",
        "#cfg": {"types": "./src/cfg.d.ts", "node": "./src/cfg.node.js", "default": "./src/cfg.js"},
        "#dep": "lodash", "#built": "./dist/built.js"}},
     "nested/package.json": {"name": "nested"},
     "own/package.json": {"name": "own", "imports": {"#db": "./db.js"}}},
    (Import("src/app.js", "#db", "src/lib/db.js"),
     Import("src/app.js", "#internal/y", "src/internal/y.js"),
     Import("src/app.js", "#cfg", "src/cfg.node.js"),
     Import("src/app.js", "#dep", None),
     Import("src/app.js", "#built", None),
     Import("src/app.js", "#nothing", None),
     Import("src/lib/db.js", "#internal/y", "src/internal/y.js"),
     Import("src/internal/y.js", "#db", "src/lib/db.js"),
     Import("nested/main.js", "#db", None),
     Import("own/main.js", "#db", "own/db.js")),
    others=("src/cfg.js",),
    layers=(Layer("lib", "src/lib/**", ("internal",)), Layer("internal", "src/internal/**")))

# The order trial (ruling 1): paths shared/*, a workspace package named shared, a top-level directory shared/
ORDER = Description(
    "order",
    {"package.json": {"name": "order", "private": True, "workspaces": ["packages/*"]},
     "packages/shared/package.json": {"name": "shared"}, "packages/ghost/package.json": {"name": "ghost"},
     "tsconfig.json": {"compilerOptions": {"paths": {"shared/*": ["./aliased/*"], "shared": ["./aliased/index.ts"],
                                                     "ghost/*": ["./nowhere/*"]}}}},
    (Import("app/main.ts", "shared/x", "aliased/x.ts"),
     Import("app/main.ts", "shared", "aliased/index.ts"),
     Import("app/main.ts", "shared/only-ws", "packages/shared/only-ws.ts"),
     Import("app/main.ts", "shared/only-top", None),
     Import("app/main.ts", "ghost/g", "packages/ghost/g.ts")),
    others=("packages/shared/index.ts", "packages/shared/x.ts", "packages/ghost/index.ts", "shared/only-top.ts",
            "shared/x.ts"),
    layers=(Layer("app", "app/**", ("aliased",)), Layer("aliased", "aliased/**"), Layer("ws", "packages/**"),
            Layer("top", "shared/**")))

# The matching of paths: an exact key beside a * key, two * keys (the longest prefix), several targets (the first that
# is a file), a target with an extension, a directory target, a .js target whose source is .ts, a match that names no
# file
MATCHING = Description(
    "matching",
    {"tsconfig.json": {"compilerOptions": {"paths": {
        "@app/config": ["./config/special.ts"], "@app/*": ["./app/*"], "@app/deep/*": ["./deep/*"],
        "@multi/*": ["./first/*", "./second/*"], "@one": ["./lib/one.ts"], "@dir": ["./lib/dirmod"],
        "@js/*": ["./lib/js/*.js"]}}}},
    (Import("entry/main.ts", "@app/config", "config/special.ts"),
     Import("entry/main.ts", "@app/page", "app/page.ts"),
     Import("entry/main.ts", "@multi/a", "second/a.ts"),
     Import("entry/main.ts", "@multi/b", "first/b.ts"),
     Import("entry/main.ts", "@one", "lib/one.ts"),
     Import("entry/main.ts", "@dir", "lib/dirmod/index.ts"),
     Import("entry/main.ts", "@js/thing", "lib/js/thing.ts"),
     Import("entry/main.ts", "@app/missing", None),
     Import("app/page.ts", "@app/deep/x", "deep/x.ts"),
     Import("deep/x.ts", "@app/page", "app/page.ts")),
    others=("app/config.ts", "app/deep/x.ts", "second/b.ts"),
    layers=(Layer("entry", "entry/**", ("app",)), Layer("app", "app/**"), Layer("deep", "deep/**")))

# extends: a string, a list (the later over the earlier, paths replaced whole), a path without .json, a package name
# (not read), a loop; paths relative to the baseUrl in effect, or to the directory of the file that writes them
EXTENDS = Description(
    "extends",
    {"configs/base.json": {"compilerOptions": {"paths": {"@base/*": ["../shared/*"]}}},
     "a/tsconfig.json": {"extends": "../configs/base.json"},
     "b/tsconfig.json": {"extends": ["../configs/base", "./over.json"]},
     "b/over.json": {"compilerOptions": {"paths": {"@over/*": ["./o/*"]}}},
     "c/tsconfig.json": {"extends": "@sindresorhus/tsconfig", "compilerOptions": {"paths": {"@c/*": ["./*"]}}},
     "d/tsconfig.json": {"extends": "./loop.json", "compilerOptions": {"baseUrl": "."}},
     "d/loop.json": {"extends": "./tsconfig.json", "compilerOptions": {"paths": {"@d/*": ["./src/*"]}}},
     "e/tsconfig.json": {"extends": "./base", "compilerOptions": {"baseUrl": "./src"}},
     "e/base.json": {"compilerOptions": {"paths": {"@e/*": ["./*"]}}}},
    (Import("a/main.ts", "@base/util", "shared/util.ts"),
     Import("shared/util.ts", "../a/main", "a/main.ts"),
     Import("b/main.ts", "@base/util", None),
     Import("b/main.ts", "@over/x", "b/o/x.ts"),
     Import("c/main.ts", "@c/lib", "c/lib.ts"),
     Import("d/main.ts", "@d/x", "d/src/x.ts"),
     Import("e/main.ts", "@e/y", "e/src/y.ts")),
    layers=(Layer("a", "a/**", ("shared",)), Layer("shared", "shared/**")))

# The configuration of a file: the nearest one, a nearer one without aliases ends the search; tsconfig.json before
# jsconfig.json in one directory; a jsconfig.json alone
NEARER = Description(
    "nearer",
    {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}},
     "sub/tsconfig.json": {"compilerOptions": {"strict": True}},
     "both/tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./t/*"]}}},
     "both/jsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./j/*"]}}},
     "jsonly/jsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./j/*"]}}}},
    (Import("src/main.ts", "@/lib", "src/lib.ts"),
     Import("src/lib.ts", "@/main", "src/main.ts"),
     Import("sub/main.ts", "@/lib", None),
     Import("both/main.ts", "@/m", "both/t/m.ts"),
     Import("jsonly/main.js", "@/m", "jsonly/j/m.js")),
    others=("both/j/m.ts",),
    layers=(Layer("lib", "src/lib.ts", ("main",)), Layer("main", "src/main.ts")))

# The syntax of a configuration file: a byte order mark, line and block comments, trailing commas, and comment marks
# inside strings
_SYNTAX_TSCONFIG = ('\ufeff// a leading comment\n{\n  /* a block\n     comment */\n  "compilerOptions": {\n'
                    '    "baseUrl": ".", // a trailing comment\n    "declarationDir": "./types//*/x",\n'
                    '    "paths": {\n      "@s/*": ["./src/*",],\n    },\n  },\n}\n')
SYNTAX = Description(
    "syntax",
    {"tsconfig.json": _SYNTAX_TSCONFIG},
    (Import("src/main.ts", "@s/util", "src/util.ts"),
     Import("src/util.ts", "@s/main", "src/main.ts"),
     Import("src/util.ts", "react", None)),
    layers=(Layer("util", "src/util.ts", ("main",)), Layer("main", "src/main.ts")))

DESCRIPTIONS = (NEXT, VUE, VITEJS, VITEONLY, NUXT, ANGULAR, NX, BASEURL, IMPORTS, ORDER, MATCHING, EXTENDS, NEARER,
                SYNTAX)
# The configuration files of the descriptions: what undeclared() takes the aliases out of
CONFIGURATION_NAMES = ("tsconfig.json", "jsconfig.json")


def _plain_options(value):
    """A configuration's mapping without the keys that declare aliases (paths, baseUrl, references)"""
    if not isinstance(value, dict):
        return {"compilerOptions": {"strict": True}}
    options = {key: item for key, item in (value.get("compilerOptions") or {}).items() if key not in ("paths", "baseUrl")}
    return {**{key: item for key, item in value.items() if key not in ("references", "compilerOptions")},
            "compilerOptions": options}


def undeclared(description: Description) -> Description:
    """The description without its alias declarations: each configuration file without paths, baseUrl and references
    (a text one replaced by one that declares none), each package.json without imports; the imports as written"""
    manifests = {}
    for rel, value in description.manifests.items():
        name = rel.rsplit("/", 1)[-1]
        if name == "package.json" and isinstance(value, dict):
            manifests[rel] = {key: item for key, item in value.items() if key != "imports"}
        elif name in CONFIGURATION_NAMES or name.endswith(".json") and name != "package.json":
            manifests[rel] = _plain_options(value)
        else:
            manifests[rel] = value
    return description._replace(name=description.name + "_undeclared", manifests=manifests)
