"""Import resolution (review round 2, W4-7).

- Modules whose top-level name belongs to the standard library never resolve to project files (a local
  core/logging.py is not the target of import logging);
- Python absolute imports are looked up only under anchored roots: the project root, src/, the importer's directory,
  and the parent of the importer's top-level package; they resolve only on a unique match, with no more unanchored
  suffix matching;
- JS/TS ".", ".." and "./dir" resolve to the index file in the directory.
"""
import sys

import pytest

from headrace.sync import ImportResolver


def resolve(files, importer, imp):
    return ImportResolver(files).resolve(importer, imp)


# ---------- Standard library ----------

@pytest.mark.parametrize("imp,local", [
    ("logging", "core/logging.py"),
    ("logging", "logging.py"),
    ("logging.handlers", "logging/handlers.py"),
    ("json", "json/__init__.py"),
    ("os.path", "os/path.py"),
    ("typing", "src/typing.py"),
    ("asyncio", "shop/asyncio.py"),
])
def test_stdlib_modules_never_resolve_to_project_files(imp, local):
    files = [local, "shop/__init__.py", "shop/views.py", "core/__init__.py"]
    assert resolve(files, "shop/views.py", imp) == imp


def test_stdlib_names_are_known_on_every_python_version():
    names = ImportResolver.stdlib_modules()
    assert {"os", "sys", "logging", "json", "typing", "asyncio", "collections", "dataclasses",
            "unittest", "email", "xml", "importlib", "__future__", "concurrent"} <= names
    assert not {"pkg", "core", "shop", "requests", "yaml", "tests"} & names
    if hasattr(sys, "stdlib_module_names"):
        assert names == frozenset(sys.stdlib_module_names)


# ---------- Anchored roots ----------

def test_no_unanchored_suffix_matching():
    files = ["lib/vendor/utils.py", "lib/vendor/__init__.py", "app/main.py"]
    assert resolve(files, "app/main.py", "utils") == "utils"
    assert resolve(files, "app/main.py", "vendor.utils") == "vendor.utils"
    assert resolve(files, "app/main.py", "lib.vendor.utils") == "lib/vendor/utils.py"


@pytest.mark.parametrize("files,importer,imp,expected", [
    # project root
    (["pkg/__init__.py", "pkg/mod.py", "main.py"], "main.py", "pkg.mod", "pkg/mod.py"),
    # src/ layout
    (["src/pkg/__init__.py", "src/pkg/mod.py", "tests/test_mod.py"], "tests/test_mod.py", "pkg.mod", "src/pkg/mod.py"),
    # script-style import: the importer's directory
    (["scripts/run.py", "scripts/helpers.py"], "scripts/run.py", "helpers", "scripts/helpers.py"),
    # parent of the importer's top-level package (the __init__.py chain)
    (["libs/core/pkg/__init__.py", "libs/core/pkg/sub/__init__.py", "libs/core/pkg/sub/mod.py",
      "libs/core/pkg/other.py"], "libs/core/pkg/sub/mod.py", "pkg.other", "libs/core/pkg/other.py"),
    # a package itself resolves to __init__.py (import core.services, or from core.services import a name it defines)
    (["core/__init__.py", "core/services/__init__.py", "core/services/billing.py", "api.py"], "api.py",
     "core.services", "core/services/__init__.py"),
])
def test_anchored_roots(files, importer, imp, expected):
    assert resolve(files, importer, imp) == expected


def test_matches_under_two_anchors_stay_unresolved():
    files = ["utils.py", "scripts/utils.py", "scripts/run.py"]
    assert resolve(files, "scripts/run.py", "utils") == "utils"


def test_package_parent_anchor_requires_init_chain():
    # no __init__.py under libs/core: not a package, so libs/ cannot serve as an anchor
    files = ["libs/core/mod.py", "libs/other.py"]
    assert resolve(files, "libs/core/mod.py", "other") == "other"


def test_python_relative_import_beyond_project_root_is_unresolved():
    files = ["x.py", "a/b.py"]
    assert resolve(files, "a/b.py", "...x") == "...x"
    assert resolve(files, "a/b.py", "....") == "...."


def test_python_relative_imports_keep_working():
    files = ["shop/__init__.py", "shop/models.py", "shop/utils.py", "shop/views.py", "blog/models.py"]
    assert resolve(files, "shop/views.py", ".models") == "shop/models.py"
    assert resolve(files, "shop/views.py", ".utils") == "shop/utils.py"
    assert resolve(files, "shop/views.py", ".") == "shop/__init__.py"
    assert resolve(files, "shop/views.py", ".missing") == ".missing"


def test_non_python_importer_never_resolves_python_modules():
    files = ["utils.py", "web/app.js", "cmd/main.go"]
    assert resolve(files, "web/app.js", "utils") == "utils"
    assert resolve(files, "cmd/main.go", "utils") == "utils"


# ---------- JS/TS directory index ----------

JS_FILES = ["src/index.ts", "src/lib/index.ts", "src/lib/util.ts", "src/lib.ts",
            "src/components/Button/index.tsx", "src/app.ts", "src/esm/index.mjs", "src/cjs/index.cjs",
            "src/mts/index.mts", "src/cts/index.cts", "src/jsx/index.jsx"]


@pytest.mark.parametrize("importer,imp,expected", [
    ("src/lib/util.ts", ".", "src/lib/index.ts"),
    ("src/lib/util.ts", "./", "src/lib/index.ts"),
    ("src/lib/util.ts", "..", "src/index.ts"),
    ("src/lib/util.ts", "../", "src/index.ts"),
    ("src/app.ts", "./components/Button", "src/components/Button/index.tsx"),
    ("src/app.ts", "./lib/", "src/lib/index.ts"),
    ("src/app.ts", "./lib", "src/lib.ts"),  # a file takes precedence over a directory
    ("src/app.ts", "./lib/util.js", "src/lib/util.ts"),
    ("src/app.ts", "./esm", "src/esm/index.mjs"),
    ("src/app.ts", "./cjs", "src/cjs/index.cjs"),
    ("src/app.ts", "./mts", "src/mts/index.mts"),
    ("src/app.ts", "./cts", "src/cts/index.cts"),
    ("src/app.ts", "./jsx", "src/jsx/index.jsx"),
    ("src/app.ts", "@/lib/util", "@/lib/util"),
    ("src/app.ts", "react", "react"),
    ("src/index.ts", "..", ".."),  # no index file under the project root
    ("src/index.ts", "../../x", "../../x"),  # outside the project root
])
def test_js_relative_and_directory_imports(importer, imp, expected):
    assert resolve(JS_FILES, importer, imp) == expected
