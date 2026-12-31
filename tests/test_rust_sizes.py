"""Rust function length with tree-sitter, and the Rust lengths of the scan results.

- Tree-sitter records of Rust functions (function_item: free functions, methods in impl blocks, default methods of
  traits, functions in inline mod blocks and inside other functions; function_signature_item: trait and extern
  declarations without a body) are keyed on the line of their name, the line of fn that rust_symbols records, and run
  from there to the closing brace: the attributes before a function, and a pub or async on the line before fn, are
  not part of it. Closures are not functions. Every Rust function is a leaf (nested_functions and
  own_function_lines stay empty); a function inside another one counts towards it.
- The scan takes the Rust symbols from rust_symbols with or without tree-sitter, and tree-sitter only measures
  function_lines (not for a generated file); entries an earlier program cached are parsed again.
  Tree-sitter takes no Rust imports.
- check_file / check_new_code apply max_function_lines and warn_function_lines to Rust with tree-sitter; without it,
  for a file larger than HEADRACE_TREE_SITTER_MAX_KB, or when the worker cannot parse it, the check is listed in
  skipped_checks with the Go note's wording and the label Rust.
- A Rust function the grammar cannot read (an error node inside it that is not confined to one line, or a function
  inside an error node) is not measured, and the file lists "function length for Rust (tree-sitter could not read N
  functions of this file)", as for Kotlin; a function inside a macro invocation (cfg_if! and the like), which the
  grammar keeps as a token tree, is not measured either, but is not counted as unread.
- suggest_refactoring and the scan trend cover Rust files.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.core import CoreChecker
from headrace.scanner import FUNCTION_LENGTH_FAMILIES, FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TreeSitterParser

from _rust_sizes import (RUST_FILE, SOURCE, RECORDS, SYMBOLS, MEASURED, UNMEASURED, ONE_LINE_ERROR, 
                         _project, _entry, _symbols, _rust_fn, _with_closure, _sizes, _checks, _guard, _records)
from _rust_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)
import _cache_tokens


@pytest.fixture
def rust_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_rust")
    if "rust" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Rust cannot be loaded")


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 37
    assert len(_rust_fn("run", 60).splitlines()) == 60
    assert len(_with_closure("run", 60, 30).splitlines()) == 60
    assert len(ONE_LINE_ERROR.splitlines()) == 60


# ---------- 1. Records ----------

def test_rust_joins_the_function_length_families():
    assert "rust" in FUNCTION_LENGTH_FAMILIES


def test_tree_sitter_takes_no_rust_imports():
    """Rust imports come from rust_symbols alone: the tree-sitter import extractors for Rust are gone"""
    assert tree_sitter_parser._TS_LANGUAGE_RULES["rust"]["imports"] == {}
    # The class and its mixins (the methods split out of tree_sitter_parser in the size-debt split)
    assert not any(name.startswith("_rust_") for cls in TreeSitterParser.__mro__ for name in vars(cls))


def test_rust_records_are_keyed_on_the_line_of_the_name(rust_grammar):
    assert _records(SOURCE) == RECORDS


def test_rust_records_carry_no_nesting(rust_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("lib.rs", SOURCE)
    assert all("nested_functions" not in f and "own_lines" not in f for f in result.functions)


def test_a_rust_name_on_the_line_after_fn_is_the_key(rust_grammar):
    assert _records("pub fn\nsplit() {\n    1\n}\n") == [("split", 2, 3)]


def test_a_function_whose_name_is_on_the_line_after_fn_is_measured(tmp_path, rust_grammar):
    code = "pub fn\nname_next() {\n" + "    x += 1;\n" * 58 + "}\n" + _rust_fn("same_line", 3)
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == [(2, "function 'name_next' exceeds 50 lines (60 lines)", "warning")]
        assert not any("could not read" in note for note in result.skipped_checks)
    entry = _entry(ProjectScanning(guard.project_path, "rust", gitignore=None).project_map, RUST_FILE)
    assert entry["function_lines"] == {"name_next": 60, "same_line": 3}
    assert "warning" not in entry


def test_a_raw_identifier_is_keyed_without_its_prefix(tmp_path, rust_grammar):
    """rust_symbols drops the r# of a raw identifier, and so does the record"""
    assert _records("fn r#match() {\n    1\n}\n") == [("match", 1, 3)]
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, _rust_fn("r#try", 60)):
        assert _sizes(result) == [(1, "function 'try' exceeds 50 lines (60 lines)", "warning")]


def test_closures_are_no_records(rust_grammar):
    assert _records("static F: fn() = || {\n    1;\n};\nconst G: u8 = { let h = |x: u8| x; h(1) };\n") == []


def test_every_rust_record_matches_a_function_of_the_regex_rules(rust_grammar):
    from headrace.rust_symbols import rust_symbols
    assert [(f.name, f.line) for f in rust_symbols(SOURCE).functions] == [(name, line) for name, line, _ in RECORDS]


def test_declared_rust_functions_come_from_rust_symbols():
    """No JS rule reads a Rust file: function, const arrow functions and methods are not Rust functions"""
    code = "function js() {\n}\nconst arrow = () => {\n};\nfn real() {}\nimpl A { fn m(&self) {} }\n"
    assert CoreChecker._declared_functions(code, "rust") == [("real", 5), ("m", 6)]


# ---------- 2. Scan entries ----------

def test_scan_without_tree_sitter_gives_the_rust_symbols_and_no_lengths(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    root = _project(tmp_path, {RUST_FILE: SOURCE})
    entry = _entry(ProjectScanner(root, "rust", gitignore=None).scan(), RUST_FILE)
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == UNMEASURED


def test_scan_with_tree_sitter_gives_the_same_symbols_and_measures_the_functions(tmp_path, rust_grammar):
    root = _project(tmp_path, {RUST_FILE: SOURCE})
    project_map = ProjectScanner(root, "rust", gitignore=None).scan()
    entry = _entry(project_map, RUST_FILE)
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == MEASURED
    assert "warning" not in entry
    assert project_map["functions"]["serve"]["function_kind"] == "leaf"


def test_a_function_inside_another_counts_towards_it(tmp_path, rust_grammar):
    code = "fn outer() {\n" + "    x += 1;\n" * 20 + "    fn inner() {\n" + "        x;\n" * 30 + "    }\n}\n"
    root = _project(tmp_path, {RUST_FILE: code})
    entry = _entry(ProjectScanner(root, "rust", gitignore=None).scan(), RUST_FILE)
    assert entry["function_lines"] == {"outer": 54, "inner": 32}
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}


def test_a_name_declared_twice_is_judged_by_its_longest_function(tmp_path, rust_grammar):
    code = ("struct A;\nstruct B;\nimpl A {\n" + _rust_fn("close", 4, "    fn") + "}\nimpl B {\n"
            + _rust_fn("close", 9, "    fn") + "}\n")
    root = _project(tmp_path, {RUST_FILE: code})
    entry = _entry(ProjectScanner(root, "rust", gitignore=None).scan(), RUST_FILE)
    assert entry["functions"] == ["close", "close"] and entry["top_level_functions"] == []
    assert entry["function_lines"] == {"close": 9}


def test_the_functions_of_a_generated_rust_file_are_not_measured(tmp_path, rust_grammar):
    code = "// @generated by prost-build.\n" + _rust_fn("encode", 60)
    root = _project(tmp_path, {"src/proto.rs": code})
    entry = _entry(ProjectScanner(root, "rust", gitignore=None).scan(), "src/proto.rs")
    assert entry["generated"] is True and entry["function_lines"] == {"encode": 0}


def test_entries_written_before_rust_functions_were_measured_are_parsed_again(tmp_path, rust_grammar):
    root = _project(tmp_path, {RUST_FILE: SOURCE})
    original = FileInfo.to_entry

    def earlier_extraction(self):
        entry = original(self)
        entry["function_lines"] = {name: 0 for name in entry["functions"]}
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier_extraction)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        assert _entry(project_map, RUST_FILE)["function_lines"] == MEASURED


def test_scan_caches_keep_the_rust_lengths(tmp_path, rust_grammar):
    root = _project(tmp_path, {RUST_FILE: SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
            entry = _entry(project_map, RUST_FILE)
            assert _symbols(entry) == SYMBOLS and entry["function_lines"] == MEASURED
