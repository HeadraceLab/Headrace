"""Go modules: go.mod files map Go import paths to project directories, and ImportResolver resolves a Go import to
every non-test .go file of the package directory it names.

- find_go_modules reads the go.mod of the project root and of every directory on the way from a .go file up to the root
  ({directory prefix ("" for the root): module path}); a nested module (tools/go.mod) owns the files under it;
- go_package_dir takes the longest module path that matches on a "/" boundary and returns the package directory;
  imports under no module (the standard library, third-party modules, cgo's "C") return None and count as external;
- ImportResolver.resolve_targets returns, for a Go importer, the package's non-test .go files (sorted, the importer
  itself left out), and for Python and JS/TS the single file resolve() reaches (or nothing).
"""
import logging
import os
import sys
from pathlib import Path

import pytest

from headrace.go_modules import find_go_modules, go_package_dir, is_go_external, parse_module_path
from headrace.sync import ImportResolver


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- 1. find_go_modules ----------

def test_root_go_mod_gives_the_root_module(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n\ngo 1.22\n", "a/a.go": "package a\n"})
    assert find_go_modules(root, ["a/a.go"]) == {"": "example.com/m"}


def test_root_go_mod_is_read_without_any_file(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n"})
    assert find_go_modules(root, []) == {"": "example.com/m"}


def test_nested_module_owns_the_files_under_it(tmp_path):
    root = _write(tmp_path, {
        "go.mod": "module example.com/m\n",
        "a/a.go": "package a\n",
        "tools/go.mod": "module example.com/m/tools\n",
        "tools/gen/gen.go": "package gen\n",
    })
    modules = find_go_modules(root, ["a/a.go", "tools/gen/gen.go"])
    assert modules == {"": "example.com/m", "tools": "example.com/m/tools"}


def test_a_nested_module_is_found_only_through_a_go_file_under_it(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n", "tools/go.mod": "module example.com/m/tools\n"})
    assert find_go_modules(root, ["a/a.go"]) == {"": "example.com/m"}


def test_non_go_files_do_not_lead_to_go_mod_files(tmp_path):
    root = _write(tmp_path, {"web/go.mod": "module example.com/web\n", "web/app.js": "var a;\n"})
    assert find_go_modules(root, ["web/app.js"]) == {}


def test_no_go_mod_gives_no_modules(tmp_path):
    root = _write(tmp_path, {"a/a.go": "package a\n"})
    assert find_go_modules(root, ["a/a.go"]) == {}


@pytest.mark.parametrize("text", [
    'module "example.com/m"\n',
    "module `example.com/m`\n",
    "module example.com/m // the main module\n",
    '// header comment\n\nmodule   "example.com/m"   // trailing\n',
    "module (\n\texample.com/m\n)\n",
    "﻿module example.com/m\r\n",
])
def test_module_line_with_quotes_comments_or_a_block(tmp_path, text):
    (tmp_path / "go.mod").write_text(text, encoding="utf-8")
    assert find_go_modules(tmp_path, []) == {"": "example.com/m"}


def test_the_first_module_directive_wins(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/first\nmodule example.com/second\n", encoding="utf-8")
    assert find_go_modules(tmp_path, []) == {"": "example.com/first"}


def test_a_go_mod_without_a_module_directive_is_ignored(tmp_path):
    (tmp_path / "go.mod").write_text("go 1.22\n// module example.com/commented\n", encoding="utf-8")
    assert find_go_modules(tmp_path, []) == {}


def test_backslash_paths_are_accepted(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n", "tools/go.mod": "module example.com/tools\n"})
    assert find_go_modules(root, ["tools\\gen\\gen.go"]) == {"": "example.com/m", "tools": "example.com/tools"}


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs POSIX permissions and a non-root user")
def test_an_unreadable_go_mod_is_logged_and_skipped(tmp_path, caplog):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n", "a/go.mod": "module example.com/a\n"})
    secret = root / "a" / "go.mod"
    secret.chmod(0)
    try:
        with caplog.at_level(logging.WARNING, logger="headrace"):
            modules = find_go_modules(root, ["a/a.go"])
    finally:
        secret.chmod(0o644)
    assert modules == {"": "example.com/m"}
    messages = [record.getMessage() for record in caplog.records]
    assert any("a/go.mod" in message for message in messages), messages
    assert not any(str(tmp_path) in message for message in messages)


def test_a_directory_named_go_mod_is_not_a_module(tmp_path):
    (tmp_path / "go.mod").mkdir()
    assert find_go_modules(tmp_path, ["a.go"]) == {}


# ---------- 1b. The edges of go.mod parsing ----------

@pytest.mark.parametrize("text", [
    "go 1.22\n\nrequire example.com/x v1.0.0\n\nmodule example.com/m\n",   # not the first directive
    "module\texample.com/m\n",                                              # a tab after the keyword
    "module\n\nmodule example.com/m\n",                                     # a bare keyword is no directive
    "module (\n\n\t// the main module\n\t\"example.com/m\" // trailing\n)\n",
    "module(\n\texample.com/m\n)\n",
])
def test_module_directive_anywhere_with_tabs_comments_or_a_block(tmp_path, text):
    assert parse_module_path(text) == "example.com/m"


@pytest.mark.parametrize("text", [
    "Module example.com/m\n",                                 # the keyword is case-sensitive
    "modules example.com/m\n",
    "module (\n)\n",                                          # an empty block
    "// module example.com/m\n",
    "require (\n\tmodule.example.com/x v1.0.0\n)\n",          # a required module whose path starts with "module"
    "",
])
def test_texts_without_a_module_directive(text):
    assert parse_module_path(text) is None


def test_a_go_mod_larger_than_a_mebibyte_is_not_read(tmp_path):
    """go.mod is read up to 1 MiB: a larger one is refused whole with a warning (line R-C, ruling 3), wherever its
    module directive sits; it was read cut short at 1 MiB before"""
    padding = "// c\n" * (1 << 18)  # 1.25 MiB of comment lines
    (tmp_path / "go.mod").write_text(padding + "module example.com/m\n", encoding="utf-8")
    assert find_go_modules(tmp_path, []) == {}
    (tmp_path / "go.mod").write_text("module example.com/m\n" + padding, encoding="utf-8")
    assert find_go_modules(tmp_path, []) == {}


def test_invalid_utf8_in_go_mod_does_not_hide_the_module(tmp_path):
    (tmp_path / "go.mod").write_bytes(b"// \xff\xfe\nmodule example.com/m\n")
    assert find_go_modules(tmp_path, []) == {"": "example.com/m"}


def test_files_outside_the_project_lead_to_no_go_mod(tmp_path):
    root = _write(tmp_path, {"proj/go.mod": "module example.com/m\n", "other/go.mod": "module example.com/other\n"})
    assert find_go_modules(root / "proj", ["../other/a.go", "./a/a.go"]) == {"": "example.com/m"}


def test_a_nested_go_mod_without_a_module_directive_leaves_its_files_to_the_module_above(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n", "tools/go.mod": "go 1.22\n",
                             "tools/gen/gen.go": "package gen\n"})
    modules = find_go_modules(root, ["tools/gen/gen.go"])
    assert modules == {"": "example.com/m"}
    assert go_package_dir("example.com/m/tools/gen", modules) == "tools/gen"


@pytest.mark.parametrize("import_path", ["example.com/m/../x", "example.com/m/./x", "example.com/m/a/../b"])
def test_import_paths_with_dot_segments_have_no_directory(import_path):
    assert go_package_dir(import_path, MODULES) is None
    assert is_go_external(import_path, MODULES)


def test_project_go_modules_reads_the_disk_only_for_scan_results_with_go_files(tmp_path):
    from headrace.go_modules import project_go_modules
    root = _write(tmp_path, {"go.mod": "module example.com/m\n"})
    assert project_go_modules({"go_modules": {"": "example.com/given"}, "files": []}, root) == {"": "example.com/given"}
    assert project_go_modules({"go_modules": ["not a mapping"], "files": [{"path": "a.go"}]}, root) == {"": "example.com/m"}
    assert project_go_modules({"files": [{"path": "a.py"}]}, root) == {}
    assert project_go_modules({"files": [{"path": "a.go"}]}, None) == {}
    assert project_go_modules(None, root) == {}


# ---------- 2. go_package_dir ----------

MODULES = {"": "example.com/m", "tools": "example.com/m/tools"}


@pytest.mark.parametrize("import_path, expected", [
    ("example.com/m", ""),
    ("example.com/m/internal/foo", "internal/foo"),
    ("example.com/m/tools", "tools"),
    ("example.com/m/tools/gen", "tools/gen"),
    ("example.com/m/toolsx", "toolsx"),
])
def test_go_package_dir_takes_the_longest_module_on_a_slash_boundary(import_path, expected):
    assert go_package_dir(import_path, MODULES) == expected


@pytest.mark.parametrize("import_path", [
    "example.com/m2", "example.com/m2/x", "example.com", "fmt", "net/http", "C", "github.com/x/y", "",
])
def test_imports_under_no_module_have_no_directory(import_path):
    assert go_package_dir(import_path, MODULES) is None
    assert is_go_external(import_path, MODULES)


def test_without_modules_every_import_is_external():
    assert go_package_dir("example.com/m/a", {}) is None
    assert is_go_external("example.com/m/a", {})


def test_project_imports_are_not_external():
    assert not is_go_external("example.com/m/pkg", MODULES)
    assert not is_go_external("example.com/m/does/not/exist", MODULES)


def test_a_module_at_a_nested_prefix_maps_under_that_prefix():
    modules = {"": "example.com/m", "_examples": "example.com/m/_examples"}
    assert go_package_dir("example.com/m/_examples/rest", modules) == "_examples/rest"
    modules = {"services/api": "example.com/api"}
    assert go_package_dir("example.com/api/handlers", modules) == "services/api/handlers"
    assert go_package_dir("example.com/api", modules) == "services/api"


def test_the_longest_module_wins_where_directories_and_module_paths_differ():
    """A nested module whose directory is not the rest of its path below the root module: only the longest match gives
    the nested module's directory"""
    modules = {"": "example.com/m", "third_party/tools": "example.com/m/tools"}
    assert go_package_dir("example.com/m/tools/gen", modules) == "third_party/tools/gen"
    assert go_package_dir("example.com/m/tools", modules) == "third_party/tools"
    assert go_package_dir("example.com/m/toolbox", modules) == "toolbox"


# ---------- 3. ImportResolver.resolve_targets ----------

GO_FILES = ["a/a.go", "b/b.go", "b/b2.go", "b/b_test.go", "b/sub/s.go", "c/c_test.go", "main.go"]


def _resolver(files=GO_FILES, modules=None):
    return ImportResolver(files, go_modules={"": "example.com/m"} if modules is None else modules)


def test_go_import_resolves_to_every_non_test_file_of_the_package():
    assert _resolver().resolve_targets("a/a.go", "example.com/m/b") == ["b/b.go", "b/b2.go"]


def test_go_import_of_a_package_with_only_tests_or_no_files_resolves_to_nothing():
    resolver = _resolver()
    assert resolver.resolve_targets("a/a.go", "example.com/m/c") == []
    assert resolver.resolve_targets("a/a.go", "example.com/m/missing") == []


def test_go_import_of_the_root_package():
    assert _resolver().resolve_targets("a/a.go", "example.com/m") == ["main.go"]


def test_go_importer_itself_is_left_out():
    assert _resolver().resolve_targets("b/b.go", "example.com/m/b") == ["b/b2.go"]


def test_external_test_package_reaches_the_package_files():
    assert _resolver().resolve_targets("b/b_test.go", "example.com/m/b") == ["b/b.go", "b/b2.go"]


@pytest.mark.parametrize("imp", ["fmt", "net/http", "C", "github.com/x/y", "./b", "../b"])
def test_go_imports_outside_the_modules_resolve_to_nothing(imp):
    resolver = _resolver()
    assert resolver.resolve_targets("a/a.go", imp) == []
    assert resolver.resolve("a/a.go", imp) == imp


def test_resolve_returns_the_first_go_target_for_the_old_interface():
    resolver = _resolver()
    assert resolver.resolve("a/a.go", "example.com/m/b") == "b/b.go"
    assert resolver.resolve("a/a.go", "example.com/m/missing") == "example.com/m/missing"


def test_without_go_modules_go_imports_resolve_to_nothing():
    resolver = ImportResolver(GO_FILES)
    assert resolver.resolve_targets("a/a.go", "example.com/m/b") == []
    assert resolver.resolve("a/a.go", "example.com/m/b") == "example.com/m/b"


def test_nested_module_import_resolves_into_the_nested_module():
    files = ["a/a.go", "tools/gen/gen.go", "tools/gen/more.go"]
    resolver = ImportResolver(files, go_modules={"": "example.com/m", "tools": "example.com/m/tools"})
    assert resolver.resolve_targets("a/a.go", "example.com/m/tools/gen") == ["tools/gen/gen.go", "tools/gen/more.go"]


def test_backslash_paths_are_normalized_for_go():
    resolver = ImportResolver(["a\\a.go", "b\\b.go"], go_modules={"": "example.com/m"})
    assert resolver.resolve_targets("a\\a.go", "example.com/m/b") == ["b/b.go"]


@pytest.mark.parametrize("importer, imp", [
    ("app/main.py", "app.util"),
    ("app/main.py", "app.missing"),
    ("app/main.py", "os"),
    ("app/main.py", ".util"),
    ("web/a.js", "./b"),
    ("web/a.js", "./missing"),
    ("web/a.js", "react"),
])
def test_python_and_js_targets_agree_with_resolve(importer, imp):
    resolver = ImportResolver(["app/__init__.py", "app/main.py", "app/util.py", "web/a.js", "web/b.ts"],
                              go_modules={"": "example.com/m"})
    resolved = resolver.resolve(importer, imp)
    targets = resolver.resolve_targets(importer, imp)
    assert targets == ([resolved] if resolved in resolver.files else [])
    assert len(targets) <= 1
