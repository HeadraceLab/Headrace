"""Go noise found on real repositories:

- a slice, array, or other composite type of a struct (type rows []struct{...}) is no struct type, and neither is a
  type declared inside a function (only package-level declarations, written at the start of a line by gofmt, count);
- a file with a //go:build constraint whose stem ends in a custom suffix (command_win.go, binding_nomsgpack.go) is a
  variant of the stem without that suffix for the test-file check;
- the Go files of directories whose names start with _ (such as _examples) are ignored by the go tool, and are left out
  inside a Go module, while the other languages' files there (a Python _internal package, a JavaScript __tests__
  directory) are scanned as usual;
- Default joins New among the Go common function names of duplicate detection.
"""
import os
import time
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker
from headrace.go_symbols import go_types
from headrace.scanner import ProjectScanner, parse_go_source

import _cache_tokens


def classes(code):
    return parse_go_source(code)[1]


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------- (a) composite types of a struct ----------

@pytest.mark.parametrize("code", [
    "package p\n\ntype testRequests []struct {\n\turl string\n}\n",
    "package p\n\ntype grid [4]struct{ x int }\n",
    "package p\n\ntype handlers []interface {\n\tServe()\n}\n",
    "package p\n\ntype (\n\trows []struct{ a int }\n\tcells [2]interface{ M() }\n)\n",
])
def test_composite_types_of_a_struct_or_interface_are_not_struct_types(code):
    assert classes(code) == []
    assert [t.kind for t in go_types(code)] == ["other"] * len(go_types(code))
    assert go_types(code)


@pytest.mark.parametrize("code, names", [
    ("package p\n\ntype Pair[K comparable, V any] struct {\n\tk K\n\tv V\n}\n", ["Pair"]),
    ("package p\n\ntype List[T any] interface{ Len() int }\n", ["List"]),
    ("package p\n\ntype Set[T comparable] struct{}\n", ["Set"]),
    ("package p\n\ntype Tree[T interface{ Less(T) bool }] struct{}\n", ["Tree"]),
    ("package p\n\ntype (\n\tUser struct{}\n\tBox[T any] struct{ v T }\n)\n", ["User", "Box"]),
])
def test_generic_struct_and_interface_types_are_still_recognized(code, names):
    assert classes(code) == names


# ---------- (b) function-local types ----------

LOCAL = """package p

type Server struct{}

func handler() {
\ttype x struct{}
\ttype (
\t\ty struct{ a int }
\t\tz interface{ M() }
\t)
\t_ = x{}
}

type (
\tClient struct{}
\tCaller interface{ Call() }
)
"""


def test_function_local_types_are_not_package_level_struct_types():
    assert classes(LOCAL) == ["Server", "Client", "Caller"]
    assert {(t.name, t.kind) for t in go_types(LOCAL)} >= {("Server", "struct"), ("Client", "struct"),
                                                          ("Caller", "interface")}
    assert all(t.kind == "other" for t in go_types(LOCAL) if t.name in ("x", "y", "z"))


# ---------- (c) build-constraint variants with a custom suffix ----------

def _go_project(tmp_path, files):
    root = tmp_path / "proj"
    write(root / "go.mod", "module example.com/demo\n")
    for rel, text in files.items():
        write(root / rel, text)
    return Headrace(str(root))


def _coverage(guard, rel):
    return [v for v in guard.check_file(rel).violations if v.type == "test_presence"]


@pytest.mark.parametrize("variant, stem_test", [
    ("command_win.go", "command_test.go"),
    ("command_notwin.go", "command_test.go"),
    ("binding/binding_nomsgpack.go", "binding/binding_test.go"),
    ("store_extra_debug.go", "store_extra_test.go"),
])
def test_a_build_tagged_file_with_a_custom_suffix_is_tested_by_the_stem_test(tmp_path, variant, stem_test):
    guard = _go_project(tmp_path, {
        variant: "//go:build windows\n\npackage demo\n\nfunc run() {}\n",
        stem_test: "package demo\n",
    })
    assert _coverage(guard, variant) == []


def test_the_constraint_may_follow_a_license_comment(tmp_path):
    guard = _go_project(tmp_path, {
        "command_win.go": "// Copyright 2026 The Authors.\n\n//go:build windows\n// +build windows\n\npackage demo\n",
        "command_test.go": "package demo\n",
    })
    assert _coverage(guard, "command_win.go") == []


@pytest.mark.parametrize("text", [
    "package demo\n\nfunc run() {}\n",
    "package demo\n\n//go:build windows\n",
    "// a comment that names //go:build windows\npackage demo\n",
    "/*\n//go:build windows\n*/\npackage demo\n",
])
def test_without_a_build_constraint_the_custom_suffix_needs_its_own_test(tmp_path, text):
    guard = _go_project(tmp_path, {"command_win.go": text, "command_test.go": "package demo\n"})
    assert len(_coverage(guard, "command_win.go")) == 1


def test_a_build_tagged_file_without_an_underscore_needs_its_own_test(tmp_path):
    guard = _go_project(tmp_path, {"command.go": "//go:build windows\n\npackage demo\n", "x_test.go": "package demo\n"})
    assert len(_coverage(guard, "command.go")) == 1


def test_new_code_with_a_build_constraint_is_tested_by_the_stem_test(tmp_path):
    guard = _go_project(tmp_path, {"command_test.go": "package demo\n"})
    result = guard.check_new_code("command_win.go", "//go:build windows\n\npackage demo\n")
    assert [v for v in result.violations if v.type == "test_presence"] == []


# ---------- (d) directories whose names start with _ ----------

def test_underscore_directories_are_skipped_in_go_projects_at_any_depth(tmp_path):
    root = tmp_path / "proj"
    write(root / "go.mod", "module example.com/demo\n")
    write(root / "chi.go", "package chi\n")
    write(root / "_examples/rest/main.go", "package main\n")
    write(root / "_examples/rest/go.mod", "module example.com/rest\n")
    write(root / "middleware/_tools/gen.go", "package tools\n")
    write(root / "middleware/logger.go", "package middleware\n")
    paths = [entry["path"] for entry in ProjectScanner(root, "go", gitignore=None).scan()["files"]]
    assert paths == ["chi.go", "middleware/logger.go"]


def test_underscore_directories_below_a_nested_go_module_are_skipped(tmp_path):
    root = tmp_path / "proj"
    write(root / "go.work", "go 1.22\n")
    write(root / "svc/go.mod", "module example.com/svc\n")
    write(root / "svc/api.go", "package svc\n")
    write(root / "svc/internal/_scratch/try.go", "package scratch\n")
    paths = [entry["path"] for entry in ProjectScanner(root, "go", gitignore=None).scan()["files"]]
    assert paths == ["svc/api.go"]


def test_underscore_directories_are_scanned_outside_go_modules(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg/_internal/core.py", "def run():\n    return 1\n")
    write(root / "web/_lib/util.js", "export const x = 1;\n")
    paths = [entry["path"] for entry in ProjectScanner(root, "python", gitignore=None).scan()["files"]]
    assert paths == ["pkg/_internal/core.py", "web/_lib/util.js"]


def test_a_go_module_above_the_project_root_does_not_count(tmp_path):
    write(tmp_path / "go.mod", "module example.com/outer\n")
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg/_internal/core.py", "def run():\n    return 1\n")
    assert [entry["path"] for entry in ProjectScanner(root, "python", gitignore=None).scan()["files"]] == ["pkg/_internal/core.py"]


def test_directory_mode_of_check_skips_underscore_directories_in_go_projects(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from headrace.cli import main
    root = tmp_path / "proj"
    write(root / "go.mod", "module example.com/demo\n")
    write(root / "chi.go", "package chi\n")
    write(root / "_examples/rest/main.go", "package main\n")
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root), "--format", "json"])
    main()
    assert [entry["file"] for entry in json.loads(capsys.readouterr().out)["files"]] == ["chi.go"]


def _underscore_polyglot(root: Path) -> Path:
    write(root / "go.mod", "module example.com/demo\n")
    write(root / "chi.go", "package chi\n")
    write(root / "_examples/rest/main.go", "package main\n")
    write(root / "_examples/rest/go.mod", "module example.com/rest\n")
    write(root / "_examples/rest/helper.py", "def helper():\n    return 1\n")
    write(root / "tools/_internal/core.py", "def run():\n    return 1\n")
    write(root / "web/app.js", "export function app() { return 1; }\n")
    write(root / "web/__tests__/app.test.js", "test('app', () => {});\n")
    write(root / "pkg/store.go", "package pkg\n")
    write(root / "_examples/tests/store_test.go", "package pkg\n")
    return root


def test_other_languages_in_underscore_directories_are_scanned_below_a_go_mod(tmp_path):
    root = _underscore_polyglot(tmp_path / "proj")
    result = ProjectScanner(root, "go", gitignore=None).scan()
    paths = [entry["path"] for entry in result["files"]]
    assert paths == ["_examples/rest/helper.py", "chi.go", "pkg/store.go", "tools/_internal/core.py",
                     "web/__tests__/app.test.js", "web/app.js"]
    # The go.mod of an _ directory inside a Go module is not read: none of its Go files is scanned
    assert result["go_modules"] == {"": "example.com/demo"}


def test_a_javascript_tests_directory_below_a_go_mod_counts_for_the_test_file_check(tmp_path):
    from headrace.checkers.coverage import TestCoverageChecker
    root = _underscore_polyglot(tmp_path / "proj")
    assert TestCoverageChecker(root, "javascript", gitignore=None).check("web/app.js") == []


def test_go_test_files_in_underscore_directories_do_not_count_for_the_test_file_check(tmp_path):
    from headrace.checkers.coverage import TestCoverageChecker
    root = _underscore_polyglot(tmp_path / "proj")
    assert TestCoverageChecker(root, "go", gitignore=None).check("pkg/store.go") != []


def test_directory_mode_of_check_keeps_other_languages_in_underscore_directories(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from headrace.cli import main
    root = _underscore_polyglot(tmp_path / "proj")
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root), "--format", "json"])
    main()
    checked = [entry["file"] for entry in json.loads(capsys.readouterr().out)["files"]]
    assert "tools/_internal/core.py" in checked and "_examples/rest/helper.py" in checked
    assert not any(path.startswith("_examples/") and path.endswith(".go") for path in checked)


def test_directory_mode_of_check_on_an_underscore_directory_drops_its_go_files(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from headrace.cli import main
    root = _underscore_polyglot(tmp_path / "proj")
    write(root / ".headrace/rules.yaml", "language: go\n")  # the project root marker, so _examples is below it
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root / "_examples"), "--format", "json"])
    main()
    assert [entry["file"] for entry in json.loads(capsys.readouterr().out)["files"]] == ["_examples/rest/helper.py"]


def test_the_source_walk_drops_only_go_files_of_underscore_directories(tmp_path):
    from headrace.source_walk import walk_source_files
    root = _underscore_polyglot(tmp_path / "proj")
    walked = walk_source_files(root, gitignore=None)
    assert "_examples/rest/helper.py" in walked and "_examples/rest/go.mod" in walked
    assert "_examples/rest/main.go" not in walked and "_examples/tests/store_test.go" not in walked
    assert walk_source_files(root, (".go",), gitignore=None) == ["chi.go", "pkg/store.go"]


# ---------- (e) Default as a common name ----------

def test_default_is_a_go_common_function_name(tmp_path):
    assert "Default" in DuplicationChecker.GO_COMMON_FUNCTION_NAMES
    guard = _go_project(tmp_path, {"gin.go": "package gin\n\nfunc Default() int { return 1 }\n",
                                   "binding/binding.go": "package binding\n\nfunc Default() int { return 2 }\n"})
    assert [v for v in guard.check_file("gin.go").violations if v.type == "duplication"] == []


# ---------- the scan caches ----------

def test_cache_entries_of_the_earlier_go_types_are_parsed_again(tmp_path):
    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning
    root = tmp_path / "proj"
    write(root / "go.mod", "module example.com/demo\n")
    source = write(root / "rows.go", "package demo\n\ntype rows []struct{ a int }\n\ntype User struct{}\n")
    past = time.time() - 3600  # an older modification time, so the cache entries are reused
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier_types(self):
        # The earlier recognizer took the slice type for a struct type
        entry = original(self)
        entry["classes"] = ["rows", "User"]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier_types)
        ProjectScanning(root, "go", gitignore=None).project_map
        ProjectScanning(root, "go", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "go", gitignore=None).project_map, ProjectScanning(root, "go", gitignore=None).scan_parallel()):
        assert [entry["classes"] for entry in project_map["files"]] == [["User"]]


def test_cache_entries_the_parallel_wishlist_branch_wrote_are_parsed_again(tmp_path):
    """The JVM wildcard work wrote entries with the earlier Go types: an entry of such a program is parsed again"""
    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning
    root = tmp_path / "proj"
    write(root / "go.mod", "module example.com/demo\n")
    source = write(root / "rows.go", "package demo\n\ntype rows []struct{ a int }\n\ntype User struct{}\n")
    past = time.time() - 3600
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier_types(self):
        entry = original(self)
        entry["classes"] = ["rows", "User"]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier_types)
        ProjectScanning(root, "go", gitignore=None).project_map
        ProjectScanning(root, "go", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "go", gitignore=None).project_map, ProjectScanning(root, "go", gitignore=None).scan_parallel()):
        assert [entry["classes"] for entry in project_map["files"]] == [["User"]]
