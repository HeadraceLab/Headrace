"""Rust function length with tree-sitter-rust: the function length check, the functions the grammar cannot read,
the suggestions and the trend, and the wording of the notes (sections 3 to 6 of the Rust sizes suite, split out
of tests/test_rust_sizes.py, whose docstring describes the rules)."""
import os
import sys

import pytest

from headrace import Headrace, trend, tree_sitter_parser, ts_worker
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _rust_sizes import (INSTALL_NOTE, TOO_LARGE_NOTE, UNREADABLE_NOTES, RUST_FILE, SOURCE, TWO_ERROR_LINES,
                         UNCLOSED_BRACE, ONE_LINE_ERROR, IN_MACROS, _GrammarOnlyHere, _project, _entry,
                         _rust_fn, _with_closure, _sizes, _checks, _guard, _records)
from _rust_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def rust_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_rust")
    if "rust" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Rust cannot be loaded")


# ---------- 3. The function length check ----------

def test_a_long_rust_function_is_reported_at_the_line_of_fn(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    code = "#[inline]\n#[must_use]\npub\n" + _rust_fn("run", 60)
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == [(4, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for rust)" not in result.skipped_checks


def test_the_attributes_before_a_function_are_not_part_of_it(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    code = "#[inline]\n" * 5 + _rust_fn("run", 50)
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == []


@pytest.mark.parametrize("code, line", [
    ("struct T;\nimpl T {\n" + _rust_fn("serve", 55, "    pub fn") + "}\n", 3),
    ("trait T {\n" + _rust_fn("serve", 55, "    fn") + "}\n", 2),
    ("mod inner {\n" + _rust_fn("serve", 55, "    pub(crate) async fn") + "}\n", 2),
])
def test_long_methods_default_methods_and_functions_in_modules_are_reported(tmp_path, rust_grammar, code, line):
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == [(line, "function 'serve' exceeds 50 lines (55 lines)", "warning")]


def test_a_closure_counts_towards_the_function_that_holds_it(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, _with_closure("run", 60, 30)):
        assert _sizes(result) == [(1, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert not any(v.message.startswith("container function") for v in result.violations)


def test_a_long_closure_is_not_a_function(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    code = "static HANDLER: fn() = || {\n" + "    x;\n" * 60 + "};\n"
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == []


def test_warn_function_lines_applies_to_rust(tmp_path, rust_grammar):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    for result in _checks(guard, RUST_FILE, _rust_fn("run", 60)):
        assert _sizes(result) == [(1, "function 'run' exceeds 50 lines (60 lines); the limit is 100", "info")]


def test_short_rust_functions_pass(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, SOURCE):
        assert _sizes(result) == [] and not any(n.startswith("function length") for n in result.skipped_checks)


def test_without_tree_sitter_the_rust_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    guard = _guard(tmp_path)
    code = _rust_fn("run", 60)
    for result in _checks(guard, RUST_FILE, code):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for rust)" not in result.skipped_checks
    assert guard.skipped_checks(RUST_FILE, code) == guard.check_new_code(RUST_FILE, code).skipped_checks


def test_a_worker_without_the_rust_grammar_lists_the_grammar_note(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarOnlyHere())
    guard = _guard(tmp_path)
    note = "function length for Rust (the tree-sitter worker process has no usable grammar for this file)"
    for result in _checks(guard, RUST_FILE, _rust_fn("run", 60)):
        assert note in result.skipped_checks


def test_the_real_parser_measures_rust_or_lists_the_install_note(tmp_path, monkeypatch):
    """Whatever this environment has installed: with the Rust grammar the function is measured, without it the
    install note is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    guard = _guard(tmp_path)
    result = _checks(guard, RUST_FILE, _rust_fn("run", 60))[0]
    if "rust" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert _sizes(result) == [(1, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
    else:
        assert _sizes(result) == [] and INSTALL_NOTE in result.skipped_checks


def test_a_rust_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, rust_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    code = _rust_fn("run", 60) + "// padding\n" * 120
    result = guard.check_new_code(RUST_FILE, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks(RUST_FILE, code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "rust_grammar"])
def test_a_rust_file_without_functions_lists_no_function_length_note(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "pub struct User {\n    pub name: String,\n}\n"
    for notes in (_checks(guard, "src/model.rs", code)[0].skipped_checks, guard.skipped_checks("src/model.rs", code)):
        assert not any(note.startswith("function length") for note in notes)


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "rust_grammar"])
def test_guard_skipped_checks_match_the_check_for_rust(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for code in (_rust_fn("run", 60), TWO_ERROR_LINES, IN_MACROS):
        assert guard.skipped_checks(RUST_FILE, code) == guard.check_new_code(RUST_FILE, code).skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "rust_grammar"])
def test_a_generated_rust_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "// @generated\n" + _rust_fn("run", 60)
    for result in _checks(guard, "src/gen.rs", code):
        assert _sizes(result) == []
        assert [n for n in result.skipped_checks if n.startswith("function length")] == [
            "function length (generated file)"]


def test_methods_per_class_stay_a_python_check(tmp_path, rust_grammar):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    code = "struct T;\nimpl T {\n" + "".join(_rust_fn(n, 3, "    fn") for n in ("a", "b", "c")) + "}\n"
    assert [v for v in _checks(guard, RUST_FILE, code)[0].violations if "method" in v.message] == []


def test_pre_flight_check_reports_a_long_rust_function(tmp_path, rust_grammar):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": RUST_FILE, "code": _rust_fn("run", 60)})
    assert [(v["line"], v["message"]) for v in decision["violations"] if v["type"] == "size"] == [
        (1, "function 'run' exceeds 50 lines (60 lines)")]
    assert not any(note.startswith("function length") for note in decision["skipped_checks"])


# A worker process whose every parse outlasts the time limit
SLOW = ("import sys, time\n"
        f"sys.path.insert(0, {str(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))!r})\n"
        "from headrace.ts_worker import run_worker\n"
        "def parse(path, content):\n    time.sleep(30)\n    return None\n"
        "run_worker(parse=parse)\n")


@pytest.fixture
def slow_worker(monkeypatch):
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "0.3")
    worker = TreeSitterWorker(command=[sys.executable, "-c", SLOW])
    parser = TreeSitterParser()
    parser._parsers = {"rust": object()}  # a stand-in: no grammar is loaded here
    parser._worker = worker
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def test_a_timed_out_rust_file_lists_the_note_and_the_scan_records_a_warning(tmp_path, slow_worker):
    guard = _guard(tmp_path)
    result = guard.check_new_code(RUST_FILE, _rust_fn("run", 60))
    assert _sizes(result) == []
    assert "function length for Rust (tree-sitter timed out on this file)" in result.skipped_checks
    root = _project(tmp_path / "scan", {RUST_FILE: _rust_fn("run", 60)})
    scanner = ProjectScanner(root, "rust", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_worker, True
    project_map = scanner.scan()
    entry = _entry(project_map, RUST_FILE)
    assert entry["function_lines"] == {"run": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]
    assert project_map["warnings"] == [f"{RUST_FILE}: {entry['warning']}"]


# ---------- 4. Functions the grammar cannot read ----------

def test_an_error_on_two_lines_drops_the_record_of_its_function(rust_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("lib.rs", TWO_ERROR_LINES)
    assert result.has_error
    assert _records(TWO_ERROR_LINES) == [("good", 1, 3), ("after", 8, 3)]


def test_a_function_inside_an_error_node_has_no_record(rust_grammar):
    assert _records(UNCLOSED_BRACE) == [("good", 1, 3), ("after", 8, 3)]


def test_a_one_line_error_inside_a_rust_function_keeps_its_length(tmp_path, rust_grammar):
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("lib.rs", ONE_LINE_ERROR).has_error
    assert _records(ONE_LINE_ERROR) == [("big", 1, 60)]
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, ONE_LINE_ERROR):
        assert _sizes(result) == [(1, "function 'big' exceeds 50 lines (60 lines)", "warning")]
        assert not any("could not read" in note for note in result.skipped_checks)


@pytest.mark.parametrize("code", [TWO_ERROR_LINES, UNCLOSED_BRACE])
def test_unreadable_rust_functions_are_named_in_skipped_checks(tmp_path, rust_grammar, code):
    details, reason = tree_sitter_parser.declared_function_details(
        "lib.rs", code, [("good", 1), ("bad", 4), ("after", 8)])
    assert reason == tree_sitter_parser.UNREADABLE and set(details) == {("good", 1), ("after", 8)}
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, code):
        assert UNREADABLE_NOTES[1] in result.skipped_checks
    assert guard.skipped_checks(RUST_FILE, code) == guard.check_new_code(RUST_FILE, code).skipped_checks


def test_the_readable_functions_of_such_a_file_are_still_checked(tmp_path, rust_grammar):
    rules = "size:\n  max_function_lines: 2\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    assert _sizes(guard.check_new_code(RUST_FILE, TWO_ERROR_LINES)) == [
        (1, "function 'good' exceeds 2 lines (3 lines)", "warning"),
        (8, "function 'after' exceeds 2 lines (3 lines)", "warning")]


def test_the_scan_entry_of_such_a_file_carries_a_warning(tmp_path, rust_grammar):
    root = _project(tmp_path, {RUST_FILE: TWO_ERROR_LINES})
    warning = tree_sitter_parser.unreadable_warning(1)
    for _ in range(2):  # the warning is kept in the caches: the content decides it
        for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
            entry = _entry(project_map, RUST_FILE)
            assert entry["function_lines"] == {"good": 3, "bad": 0, "after": 3}
            assert entry["warning"] == warning
            assert f"{RUST_FILE}: {warning}" in project_map["warnings"]


def test_functions_inside_macro_invocations_are_not_measured_and_not_unread(tmp_path, rust_grammar):
    from headrace.rust_symbols import rust_symbols
    declared = [(f.name, f.line) for f in rust_symbols(IN_MACROS).functions]
    assert declared == [("platform", 3), ("spawn", 10), ("plain", 13)]
    details, reason = tree_sitter_parser.declared_function_details("lib.rs", IN_MACROS, declared)
    assert (details, reason) == ({("plain", 13): (4, 0, 4)}, None)
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, IN_MACROS):
        # no note of unread functions; since queue row KN-1 the kind's note names the functions in macro invocations
        assert [note for note in result.skipped_checks if note.startswith("function length")] == [
            "function length for Rust (functions in macro invocations are not measured)"]
    root = _project(tmp_path / "scan", {RUST_FILE: IN_MACROS})
    entry = _entry(ProjectScanner(root, "rust", gitignore=None).scan(), RUST_FILE)
    assert entry["function_lines"] == {"platform": 0, "spawn": 0, "plain": 4} and "warning" not in entry


def test_a_macro_held_function_beside_an_unread_one_counts_only_the_unread(tmp_path, rust_grammar):
    code = IN_MACROS + "\n" + TWO_ERROR_LINES
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, code):
        assert UNREADABLE_NOTES[1] in result.skipped_checks


def test_rust_files_the_grammar_reads_carry_no_such_note(tmp_path, rust_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, RUST_FILE, SOURCE):
        assert not any("could not read" in note for note in result.skipped_checks)


# ---------- 5. Suggestions and the trend ----------

def test_suggest_refactoring_lists_long_rust_functions_as_leaves(tmp_path, rust_grammar):
    root = _project(tmp_path, {RUST_FILE: _with_closure("run", 60, 30)})
    large = [s for s in Headrace(str(root)).suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("run", RUST_FILE, 60, "leaf", 0, 60)]
    assert large[0]["suggestion"] == "function 'run' exceeds 50 lines (60 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"


def test_function_sizes_cover_rust_entries():
    project_map = build_project_map([FileInfo(path="src/main.rs", language="rust", lines=100, functions=["run"],
                                              top_level_functions=["run"], function_lines={"run": 80})])
    assert function_sizes_by_file(project_map) == [("src/main.rs", "run", 80, 0, 80)]


def test_old_format_results_take_the_rust_language_from_the_extension():
    project_map = {"files": [{"path": "src/main.rs", "lines": 100}],
                   "functions": {"run": {"file": "src/main.rs", "lines": 80}}, "imports": {}}
    assert function_sizes_by_file(project_map) == [("src/main.rs", "run", 80, 0, 80)]


def test_trend_counts_long_rust_functions():
    project_map = {"files": [
        {"path": "src/main.rs", "language": "rust", "lines": 120, "functions": ["run", "stop"],
         "function_lines": {"run": 80, "stop": 5}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


# ---------- 6. The wording of the notes ----------

def test_rust_notes_read_as_the_go_notes_with_the_language_changed():
    from headrace.core import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, function_length_skip
    assert FUNCTION_LENGTH_LABELS["rust"] == "Rust"
    rust, go = FUNCTION_LENGTH_SKIPS["Rust"], FUNCTION_LENGTH_SKIPS["Go"]
    assert set(rust) == set(go)  # Go counts unread functions too (the designer's rule 3)
    for reason, note in go.items():
        assert rust[reason] == note.replace("function length for Go (", "function length for Rust (", 1)
        if reason != tree_sitter_parser.UNREADABLE:  # formatted with a count
            assert function_length_skip("Rust", reason) == rust[reason]
    assert rust[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert rust[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE
    assert rust[tree_sitter_parser.TIMED_OUT] == "function length for Rust (tree-sitter timed out on this file)"
    assert rust[tree_sitter_parser.OVER_MEMORY] == (
        "function length for Rust (tree-sitter exceeded its memory limit on this file)")
    assert rust[tree_sitter_parser.WORKER_FAILED] == (
        "function length for Rust (the tree-sitter worker process failed on this file)")
    assert rust[tree_sitter_parser.GRAMMAR_MISSING] == (
        "function length for Rust (the tree-sitter worker process has no usable grammar for this file)")
    assert rust[tree_sitter_parser.WORKER_DISABLED] == (
        "function length for Rust (tree-sitter worker disabled after repeated failures)")
    for count, note in UNREADABLE_NOTES.items():
        assert function_length_skip("Rust", tree_sitter_parser.UNREADABLE, count) == note


def test_rust_reads_unreadable_functions_as_kotlin_does():
    from headrace.language_table import GRAMMAR_ROW
    assert all(GRAMMAR_ROW[grammar].error_functions_unread for grammar in ("kotlin", "rust"))
