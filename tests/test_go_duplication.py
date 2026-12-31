"""Go duplicate detection.

Only exported package-level functions take part: a method is not a package-level function (String(), Error() and
Close() on many types are ordinary Go), and an unexported function (lower-case first letter) is private to its
package, as a Python name with a leading underscore is private to its module. main, init and New, which nearly every
package defines, are skipped while skip_common_names is on; duplication.ignore applies as for the other languages.
The checked file's functions and the scan index use the same recognizer (go_symbols), and Go files are compared with
Go files only.
"""
import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker

import _changelog

RULES = "test_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _duplicates(guard, rel):
    return [(v.line, v.message) for v in guard.check_file(rel).violations if v.type == "duplication"]


def _defined_in(name, *files):
    return f"function name '{name}' is already defined in other files: {', '.join(files)}"


def test_exported_package_level_functions_of_the_same_name_are_reported_both_ways(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n",
                                "b/y.go": "package b\n\n// Parse parses.\nfunc Parse() int { return 2 }\n"})
    assert guard.language == "go"
    assert _duplicates(guard, "a/x.go") == [(3, _defined_in("Parse", "b/y.go"))]
    assert _duplicates(guard, "b/y.go") == [(4, _defined_in("Parse", "a/x.go"))]


def test_check_new_code_reports_a_go_duplicate(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n"})
    result = guard.check_new_code("b/y.go", "package b\n\nfunc Parse() int { return 2 }\n")
    assert [(v.line, v.message) for v in result.violations if v.type == "duplication"] == [
        (3, _defined_in("Parse", "a/x.go"))]


def test_generic_functions_take_part(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Map[T any](xs []T) []T { return xs }\n",
                                "b/y.go": "package b\n\nfunc Map[K comparable, V any](m map[K]V) []V { return nil }\n"})
    assert _duplicates(guard, "a/x.go") == [(3, _defined_in("Map", "b/y.go"))]


def test_methods_of_the_same_name_are_not_duplicates(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\ntype A struct{}\n\nfunc (A) String() string { return \"a\" }\n",
                                "b/y.go": "package b\n\ntype B struct{}\n\nfunc (b *B) String() string { return \"b\" }\n"})
    assert _duplicates(guard, "a/x.go") == []
    assert _duplicates(guard, "b/y.go") == []


def test_a_method_is_not_a_source_of_duplicates_for_a_package_level_function(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc String() string { return \"a\" }\n",
                                "b/y.go": "package b\n\ntype B struct{}\n\nfunc (b *B) String() string { return \"b\" }\n"})
    assert _duplicates(guard, "a/x.go") == []
    assert _duplicates(guard, "b/y.go") == []


def test_unexported_functions_take_no_part(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc parse() int { return 1 }\n",
                                "b/y.go": "package b\n\nfunc parse() int { return 2 }\n"})
    assert _duplicates(guard, "a/x.go") == []


@pytest.mark.parametrize("name", ["New", "init", "main"])
def test_common_go_names_are_skipped(tmp_path, name):
    guard = _project(tmp_path, {"a/x.go": f"package a\n\nfunc {name}() {{}}\n",
                                "b/y.go": f"package b\n\nfunc {name}() {{}}\n"})
    assert _duplicates(guard, "a/x.go") == []


def test_new_is_reported_when_skip_common_names_is_off(tmp_path):
    rules = RULES + "duplication:\n  skip_common_names: false\n"
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc New() *T { return nil }\n",
                                "b/y.go": "package b\n\nfunc New() *T { return nil }\n"}, rules=rules)
    assert _duplicates(guard, "a/x.go") == [(3, _defined_in("New", "b/y.go"))]


def test_duplication_ignore_applies_to_go(tmp_path):
    rules = RULES + "duplication:\n  ignore: [\"Parse\"]\n"
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n",
                                "b/y.go": "package b\n\nfunc Parse() int { return 2 }\n"}, rules=rules)
    assert _duplicates(guard, "a/x.go") == []


def test_go_functions_are_not_compared_with_python_or_js_functions(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n",
                                "tools/gen.py": "def Parse():\n    return 1\n",
                                "web/app.js": "function Parse() { return 1; }\nmodule.exports = {Parse};\n"})
    assert _duplicates(guard, "a/x.go") == []
    assert _duplicates(guard, "tools/gen.py") == []
    assert _duplicates(guard, "web/app.js") == []


def test_functions_in_comments_and_strings_are_not_duplicates(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n",
                                "b/y.go": "package b\n\n// func Parse() int\nvar s = `\nfunc Parse() int { return 2 }\n`\n"})
    assert _duplicates(guard, "a/x.go") == []


def test_the_duplicate_check_is_not_listed_as_skipped_for_go(tmp_path):
    guard = _project(tmp_path, {"a/x.go": "package a\n\nfunc Parse() int { return 1 }\n"})
    code = "package a\n\nfunc Parse() int { return 1 }\n"
    for notes in (guard.check_file("a/x.go").skipped_checks, guard.skipped_checks("a/x.go", code)):
        assert "duplicate detection (not checked for go)" not in notes


@pytest.mark.parametrize("language, supported", [
    ("python", True), ("javascript", True), ("typescript", True), ("go", True), ("swift", True), ("java", True),
    ("kotlin", True), ("cpp", True), (None, False),
])
def test_supports_names_the_languages_of_the_duplicate_check(language, supported):
    assert DuplicationChecker.supports(language) is supported


def test_index_of_go_files_takes_their_top_level_functions():
    project_map = {"files": [
        {"path": "a/x.go", "language": "go", "functions": ["String", "Parse"], "top_level_functions": ["Parse"]},
        {"path": "b/y.go", "language": "go", "functions": ["Parse"], "top_level_functions": ["Parse"]},
        {"path": "tools/gen.py", "language": "python", "top_level_functions": ["Parse"]},
    ]}
    index = DuplicationChecker("go")._index(project_map)
    assert index == {"Parse": {"a/x.go", "b/y.go"}}


# ---------- Files of one directory are one package ----------

LINUX = "//go:build linux\n\npackage pkg\n\nfunc Open() error { return nil }\n"
DARWIN = "//go:build darwin\n\npackage pkg\n\nfunc Open() error { return nil }\n"
OTHER = "package other\n\nfunc Open() error { return nil }\n"


def test_the_same_name_in_two_files_of_one_directory_is_not_a_duplicate(tmp_path):
    """open_linux.go and open_darwin.go are build-constraint variants of one package: Go compiles one of them at a
    time, so the function is declared once in every build"""
    guard = _project(tmp_path, {"pkg/open_linux.go": LINUX, "pkg/open_darwin.go": DARWIN})
    assert _duplicates(guard, "pkg/open_linux.go") == []
    assert _duplicates(guard, "pkg/open_darwin.go") == []


def test_files_at_the_project_root_are_one_package_too(tmp_path):
    guard = _project(tmp_path, {"a.go": "package main\n\nfunc Run() {}\n", "b.go": "package main\n\nfunc Run() {}\n"})
    assert _duplicates(guard, "a.go") == []
    assert _duplicates(guard, "b.go") == []


def test_the_same_name_in_another_directory_is_still_reported(tmp_path):
    guard = _project(tmp_path, {"pkg/open_linux.go": LINUX, "pkg/open_darwin.go": DARWIN, "other/y.go": OTHER})
    assert _duplicates(guard, "pkg/open_linux.go") == [(5, _defined_in("Open", "other/y.go"))]
    assert _duplicates(guard, "pkg/open_darwin.go") == [(5, _defined_in("Open", "other/y.go"))]
    assert _duplicates(guard, "other/y.go") == [(3, _defined_in("Open", "pkg/open_darwin.go", "pkg/open_linux.go"))]


def test_check_new_code_leaves_out_the_new_file_s_own_directory(tmp_path):
    guard = _project(tmp_path, {"pkg/open_linux.go": LINUX, "other/y.go": OTHER})
    windows = "//go:build windows\n\npackage pkg\n\nfunc Open() error { return nil }\n"
    result = guard.check_new_code("pkg/open_windows.go", windows)
    assert [(v.line, v.message) for v in result.violations if v.type == "duplication"] == [
        (5, _defined_in("Open", "other/y.go"))]


def test_a_directory_whose_name_is_a_prefix_of_another_is_another_package(tmp_path):
    guard = _project(tmp_path, {"pkg/x.go": "package pkg\n\nfunc Open() {}\n",
                                "pkgs/y.go": "package pkgs\n\nfunc Open() {}\n"})
    assert _duplicates(guard, "pkg/x.go") == [(3, _defined_in("Open", "pkgs/y.go"))]


def test_the_directory_rule_is_applied_by_the_check_and_not_by_the_index():
    """The index keeps every Go file that declares a name (it serves every checked file), and check() drops the
    checked file's own directory"""
    project_map = {"files": [
        {"path": "pkg/open_linux.go", "language": "go", "top_level_functions": ["Open"]},
        {"path": "pkg/open_darwin.go", "language": "go", "top_level_functions": ["Open"]},
        {"path": "other/y.go", "language": "go", "top_level_functions": ["Open"]},
    ]}
    checker = DuplicationChecker("go")
    assert checker._index(project_map) == {"Open": {"pkg/open_linux.go", "pkg/open_darwin.go", "other/y.go"}}
    found = checker.check(LINUX, project_map, "pkg/open_linux.go")
    assert [(v.line, v.message) for v in found] == [(5, _defined_in("Open", "other/y.go"))]


def test_python_files_of_one_directory_are_still_compared(tmp_path):
    """Two Python modules of one package are two modules: the directory rule is Go's"""
    guard = _project(tmp_path, {"tools/a.py": "def parse():\n    return 1\n", "tools/b.py": "def parse():\n    return 2\n"})
    assert _duplicates(guard, "tools/a.py") == [(1, _defined_in("parse", "tools/b.py"))]


# ---------- main and init are unexported ----------

def test_go_common_names_hold_only_exported_names():
    """main and init start with a lower-case letter, so they never reach the common-name rule: listing them there
    would be dead entries"""
    assert DuplicationChecker.GO_COMMON_FUNCTION_NAMES == {"New", "Default"}


@pytest.mark.parametrize("name", ["init", "main"])
def test_main_and_init_take_no_part_whatever_skip_common_names_says(tmp_path, name):
    rules = RULES + "duplication:\n  skip_common_names: false\n"
    guard = _project(tmp_path, {"a/x.go": f"package a\n\nfunc {name}() {{}}\n",
                                "b/y.go": f"package b\n\nfunc {name}() {{}}\n"}, rules=rules)
    assert _duplicates(guard, "a/x.go") == []


# ---------- The documents ----------

def _doc(name):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")


def test_config_section_5_gives_the_go_rules():
    config = _doc("CONFIG.md")
    block = config[config.index("## 5. Duplicate detection"):config.index("## 6. ")]
    assert "- Go: the check is limited to exported package-level functions" in block
    assert "Methods (functions with a receiver" in block and "unexported functions, which are private to their package" in block
    assert "(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift)" in block
    assert "for Go: `New`" in block and "`main`, `init`, and `New`" not in block
    assert "`main` and `init` are unexported" in block
    assert "Only files in different directories are compared" in block
    assert "build-constraint variants" in block and "`//go:build`" in block


def test_readme_duplicate_row_applies_to_go():
    row = next(line for line in _doc("docs/GUIDE.md").splitlines() if line.startswith("| Duplicate detection |"))
    assert "In Go, the check compares exported package-level functions" in row
    assert "in different directories" in row and "`main`, `init`, and `New`" not in row
    assert row.rstrip().endswith("| Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R |")


def test_changelog_records_the_go_directory_rule():
    unreleased = _changelog.since("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- Go duplicate detection"))
    assert "in different package directories" in entry and "`//go:build`" in entry
    assert "`main`, `init`, and `New` follow" not in entry
