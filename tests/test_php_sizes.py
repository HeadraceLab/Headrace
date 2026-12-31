"""PHP function length with tree-sitter, and the PHP lengths of the scan results.

- Tree-sitter records of PHP functions (function_definition: free functions and named functions inside another
  function; method_declaration: methods of classes, traits, enums, interfaces and anonymous classes) are keyed on the
  line of their name, the line php_symbols records, and run from there to the closing brace: the attributes, the
  docblock and the modifiers before a function, and a function keyword on the line before its name, are not part of
  it. Abstract and interface methods have no body: tree-sitter gives them no record and the regex rules leave them
  out of the declared functions, so they are neither measured nor counted as unread, and the scan leaves them out
  of function_lines. Closures and arrow functions are no functions and count towards the function that holds them;
  a named function inside another one is measured on its own and counts towards the one that holds it. Every PHP
  function is a leaf (nested_functions and own_function_lines stay empty).
- The scan takes the PHP symbols from php_symbols with or without tree-sitter, and tree-sitter only measures
  function_lines (not for a generated file).
- check_file / check_new_code apply max_function_lines and warn_function_lines to PHP with tree-sitter; without it,
  for a file larger than HEADRACE_TREE_SITTER_MAX_KB, or when the worker cannot parse it, the check is listed in
  skipped_checks with the Go note's wording and the label PHP.
- A PHP function the grammar cannot read (an error node inside it that is not confined to one line, or a function
  inside an error node) is not measured, and the file lists "function length for PHP (tree-sitter could not read N
  functions of this file)", as for Kotlin and Rust; an error confined to one line keeps the function's length.
- suggest_refactoring and the scan trend cover PHP files.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.core import CoreChecker
from headrace.scanner import FUNCTION_LENGTH_FAMILIES, ProjectScanner
from headrace.scanning import ProjectScanning

from _php_sizes import (PHP_FILE, SOURCE, RECORDS, SYMBOLS, MEASURED, UNMEASURED, ONE_LINE_ERROR, PHP_84,
                        _project, _entry, _symbols, _php_fn, _file, _with_closure, _guard, _records)
from _php_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def php_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_php")
    if "php" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for PHP cannot be loaded")


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 43
    assert len(_php_fn("run", 60).splitlines()) == 60
    assert len(_with_closure("run", 60, 30).splitlines()) == 60
    assert len(ONE_LINE_ERROR.splitlines()) == 1 + 59
    assert len(PHP_84.splitlines()) == 68


def test_the_project_is_a_php_project(tmp_path):
    assert _guard(tmp_path).language == "php"


# ---------- 1. Records ----------

def test_php_joins_the_function_length_families():
    assert "php" in FUNCTION_LENGTH_FAMILIES


def test_php_records_are_keyed_on_the_line_of_the_name(php_grammar):
    assert _records(SOURCE) == RECORDS


def test_php_records_carry_no_nesting(php_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.php", SOURCE)
    assert all("nested_functions" not in f and "own_lines" not in f for f in result.functions)


def test_a_php_name_on_the_line_after_function_is_the_key(php_grammar):
    assert _records("<?php\nfunction\nsplit_name() {\n    return 1;\n}\n") == [("split_name", 3, 3)]


def test_abstract_and_interface_methods_have_no_record(php_grammar):
    code = ("<?php\ninterface I {\n    public function a(): void;\n}\n"
            "abstract class B {\n    abstract protected function c();\n    public function d() {}\n}\n"
            "trait T {\n    abstract public function e(): int;\n}\n")
    assert _records(code) == [("d", 7, 1)]


def test_closures_and_arrow_functions_are_no_records(php_grammar):
    assert _records("<?php\n$f = function () {\n    return 1;\n};\n$g = fn ($x) => $x;\n") == []


def test_every_php_record_matches_a_function_of_the_regex_rules(php_grammar):
    from headrace.php_symbols import php_symbols
    assert [(f.name, f.line) for f in php_symbols(SOURCE).functions if f.has_body] == [
        (name, line) for name, line, _ in RECORDS]


def test_only_methods_with_a_body_have_one():
    from headrace.php_symbols import php_symbols
    assert {f.name: f.has_body for f in php_symbols(SOURCE).functions} == {
        "label": False, "serve": True, "shape": False, "name": True, "helper": True, "inner": True, "handle": True}


def test_declared_php_functions_come_from_php_symbols():
    """No JS rule reads a PHP file, and the methods without a body are not declared functions to measure"""
    code = ("<?php\n// function js() {}\nconst arrow = () => {\n};\nfunction real() {}\n"
            "class A {\n    public function m() {}\n    abstract function n();\n}\n")
    assert CoreChecker._declared_functions(code, "php") == [("real", 5), ("m", 7)]


def test_a_language_without_function_lengths_declares_no_functions():
    """The JS rules serve JavaScript and TypeScript only: any other language declares nothing"""
    code = "function js() {\n}\nconst arrow = () => {\n};\n"
    assert CoreChecker._declared_functions(code, "javascript") == [("js", 1), ("arrow", 3)]
    assert CoreChecker._declared_functions(code, "typescript") == [("js", 1), ("arrow", 3)]
    for language in ("zig", "ruby"):
        assert CoreChecker._declared_functions(code, language) == [], language


# ---------- 2. Scan entries ----------

def test_scan_without_tree_sitter_gives_the_php_symbols_and_no_lengths(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    root = _project(tmp_path, {PHP_FILE: SOURCE})
    entry = _entry(ProjectScanner(root, "php", gitignore=None).scan(), PHP_FILE)
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == UNMEASURED


def test_scan_with_tree_sitter_gives_the_same_symbols_and_measures_the_functions(tmp_path, php_grammar):
    root = _project(tmp_path, {PHP_FILE: SOURCE})
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    entry = _entry(project_map, PHP_FILE)
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == MEASURED
    assert "warning" not in entry
    assert project_map["functions"]["serve"]["function_kind"] == "leaf"


def test_a_function_inside_another_counts_towards_it(tmp_path, php_grammar):
    code = _file("function outer() {\n" + "    $x += 1;\n" * 20 + "    function inner() {\n" + "        $x;\n" * 30
                 + "    }\n}\n")
    root = _project(tmp_path, {PHP_FILE: code})
    entry = _entry(ProjectScanner(root, "php", gitignore=None).scan(), PHP_FILE)
    assert entry["function_lines"] == {"outer": 54, "inner": 32}
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}


def test_a_name_declared_twice_is_judged_by_its_longest_function(tmp_path, php_grammar):
    code = _file("class A {\n" + _php_fn("close", 4, "    public function") + "}\nclass B {\n"
                 + _php_fn("close", 9, "    public function") + "}\n")
    root = _project(tmp_path, {PHP_FILE: code})
    entry = _entry(ProjectScanner(root, "php", gitignore=None).scan(), PHP_FILE)
    assert entry["functions"] == ["close", "close"] and entry["top_level_functions"] == []
    assert entry["function_lines"] == {"close": 9}


def test_the_functions_of_a_generated_php_file_are_not_measured(tmp_path, php_grammar):
    code = "<?php\n// @generated by protoc-gen-php.\n" + _php_fn("encode", 60)
    root = _project(tmp_path, {"src/Proto.php": code})
    entry = _entry(ProjectScanner(root, "php", gitignore=None).scan(), "src/Proto.php")
    assert entry["generated"] is True and entry["function_lines"] == {"encode": 0}


def test_scan_caches_keep_the_php_lengths(tmp_path, php_grammar):
    root = _project(tmp_path, {PHP_FILE: SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
            entry = _entry(project_map, PHP_FILE)
            assert _symbols(entry) == SYMBOLS and entry["function_lines"] == MEASURED
