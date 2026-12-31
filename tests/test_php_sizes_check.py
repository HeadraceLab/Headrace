"""PHP function length with tree-sitter-php: the function length check, the functions the grammar cannot read,
the suggestions and the trend, and the wording of the notes and the rules (sections 3 to 6 of the PHP sizes
suite, split out of tests/test_php_sizes.py, whose docstring describes the rules)."""
import os
import sys

import pytest

from headrace import Headrace, trend, tree_sitter_parser, ts_worker
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _php_sizes import (INSTALL_NOTE, TOO_LARGE_NOTE, UNREADABLE_NOTES, PHP_FILE, SOURCE, TWO_ERROR_LINES,
                        UNCLOSED_BRACE, ONE_LINE_ERROR, PHP_84, _GrammarOnlyHere, _project, _entry,
                        _php_fn, _file, _with_closure, _sizes, _checks, _guard, _records)
from _php_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def php_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_php")
    if "php" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for PHP cannot be loaded")


# ---------- 3. The function length check ----------

def test_a_long_php_function_is_reported_at_the_line_of_its_name(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    code = ("<?php\nclass T\n{\n    /**\n     * Run.\n     */\n    #[Route('/run')]\n    #[Deprecated]\n"
            "    final public\n    static function\n    run() {\n" + "        $x += 1;\n" * 58 + "    }\n}\n")
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == [(11, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for php)" not in result.skipped_checks


def test_the_attributes_and_the_docblock_before_a_function_are_not_part_of_it(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    code = _file("/**\n * Run.\n */\n" + "#[Pure]\n" * 5 + _php_fn("run", 50))
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == []


@pytest.mark.parametrize("code, line", [
    (_file("class T {\n" + _php_fn("serve", 55, "    public function") + "}\n"), 3),
    (_file("trait T {\n" + _php_fn("serve", 55, "    protected static function") + "}\n"), 3),
    (_file("enum Suit {\n    case Hearts;\n" + _php_fn("serve", 55, "    public function") + "}\n"), 4),
    (_file("$a = new class {\n" + _php_fn("serve", 55, "    public function") + "};\n"), 3),
    (_file("namespace App;\n" + _php_fn("serve", 55)), 3),
])
def test_long_methods_of_every_kind_of_type_and_free_functions_are_reported(tmp_path, php_grammar, code, line):
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == [(line, "function 'serve' exceeds 50 lines (55 lines)", "warning")]


def test_a_closure_counts_towards_the_function_that_holds_it(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, _file(_with_closure("run", 60, 30))):
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert not any(v.message.startswith("container function") for v in result.violations)


def test_a_long_closure_is_not_a_function(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    code = "<?php\n$handler = function () {\n" + "    $x;\n" * 60 + "};\n$f = fn () =>\n" + "    1 +\n" * 60 + "    1;\n"
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == []


def test_a_nested_named_function_is_measured_on_its_own(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    code = _file("function outer() {\n    function inner() {\n" + "        $x;\n" * 55 + "    }\n}\n")
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == [(2, "function 'outer' exceeds 50 lines (59 lines)", "warning"),
                                  (3, "function 'inner' exceeds 50 lines (57 lines)", "warning")]


def test_warn_function_lines_applies_to_php(tmp_path, php_grammar):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    for result in _checks(guard, PHP_FILE, _file(_php_fn("run", 60))):
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines); the limit is 100", "info")]


def test_short_php_functions_pass(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, SOURCE):
        assert _sizes(result) == [] and not any(n.startswith("function length") for n in result.skipped_checks)


def test_php_84_forms_are_read(tmp_path, php_grammar):
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("a.php", PHP_84).has_error
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, PHP_84):
        assert _sizes(result) == [(9, "function 'make' exceeds 50 lines (59 lines)", "warning")]
        assert not any(n.startswith("function length") for n in result.skipped_checks)


def test_without_tree_sitter_the_php_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    guard = _guard(tmp_path)
    code = _file(_php_fn("run", 60))
    for result in _checks(guard, PHP_FILE, code):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for php)" not in result.skipped_checks
    assert guard.skipped_checks(PHP_FILE, code) == guard.check_new_code(PHP_FILE, code).skipped_checks


def test_a_worker_without_the_php_grammar_lists_the_grammar_note(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarOnlyHere())
    guard = _guard(tmp_path)
    note = "function length for PHP (the tree-sitter worker process has no usable grammar for this file)"
    for result in _checks(guard, PHP_FILE, _file(_php_fn("run", 60))):
        assert note in result.skipped_checks


def test_the_real_parser_measures_php_or_lists_the_install_note(tmp_path, monkeypatch):
    """Whatever this environment has installed: with the PHP grammar the function is measured, without it the
    install note is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    guard = _guard(tmp_path)
    result = _checks(guard, PHP_FILE, _file(_php_fn("run", 60)))[0]
    if "php" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
    else:
        assert _sizes(result) == [] and INSTALL_NOTE in result.skipped_checks


def test_a_php_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, php_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    code = _file(_php_fn("run", 60)) + "// padding\n" * 120
    result = guard.check_new_code(PHP_FILE, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks(PHP_FILE, code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "php_grammar"])
@pytest.mark.parametrize("code", [
    "<?php\nreturn ['debug' => true];\n",
    # Only methods without a body: nothing to measure
    "<?php\ninterface Repo\n{\n    public function find(int $id): ?array;\n}\n"
    "abstract class Base\n{\n    abstract protected function make();\n}\n",
])
def test_a_php_file_without_functions_to_measure_lists_no_function_length_note(tmp_path, request, fixture, code):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for notes in (_checks(guard, "src/Repo.php", code)[0].skipped_checks, guard.skipped_checks("src/Repo.php", code)):
        assert not any(note.startswith("function length") for note in notes)


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "php_grammar"])
def test_guard_skipped_checks_match_the_check_for_php(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for code in (_file(_php_fn("run", 60)), TWO_ERROR_LINES, UNCLOSED_BRACE, SOURCE):
        assert guard.skipped_checks(PHP_FILE, code) == guard.check_new_code(PHP_FILE, code).skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "php_grammar"])
def test_a_generated_php_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "<?php\n// @generated\n" + _php_fn("run", 60)
    for result in _checks(guard, "src/Gen.php", code):
        assert _sizes(result) == []
        assert [n for n in result.skipped_checks if n.startswith("function length")] == [
            "function length (generated file)"]


def test_methods_per_class_runs_once_written(tmp_path, php_grammar):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    code = _file("class T {\n" + "".join(_php_fn(n, 3, "    public function") for n in ("a", "b", "c")) + "}\n")
    found = [v.message for v in _checks(guard, PHP_FILE, code)[0].violations if "method" in v.message]
    # the check of methods per class runs once written (class-methods-check; it stayed a Python check before)
    assert len(found) == 1 and found[0].endswith("exceeds 1 method (3 methods)"), found


def test_pre_flight_check_reports_a_long_php_function(tmp_path, php_grammar):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": PHP_FILE, "code": _file(_php_fn("run", 60))})
    assert [(v["line"], v["message"]) for v in decision["violations"] if v["type"] == "size"] == [
        (2, "function 'run' exceeds 50 lines (60 lines)")]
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
    parser._parsers = {"php": object()}  # a stand-in: no grammar is loaded here
    parser._worker = worker
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def test_a_timed_out_php_file_lists_the_note_and_the_scan_records_a_warning(tmp_path, slow_worker):
    guard = _guard(tmp_path)
    result = guard.check_new_code(PHP_FILE, _file(_php_fn("run", 60)))
    assert _sizes(result) == []
    assert "function length for PHP (tree-sitter timed out on this file)" in result.skipped_checks
    root = _project(tmp_path / "scan", {PHP_FILE: _file(_php_fn("run", 60))})
    scanner = ProjectScanner(root, "php", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_worker, True
    project_map = scanner.scan()
    entry = _entry(project_map, PHP_FILE)
    assert entry["function_lines"] == {"run": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]
    assert project_map["warnings"] == [f"{PHP_FILE}: {entry['warning']}"]


# ---------- 4. Functions the grammar cannot read ----------

def test_an_error_on_two_lines_drops_the_record_of_its_function(php_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.php", TWO_ERROR_LINES)
    assert result.has_error
    assert _records(TWO_ERROR_LINES) == [("good", 2, 3), ("after", 9, 3)]


def test_a_function_inside_an_error_node_has_no_record(php_grammar):
    assert _records(UNCLOSED_BRACE) == [("good", 2, 3), ("after", 9, 3)]


def test_a_one_line_error_inside_a_php_function_keeps_its_length(tmp_path, php_grammar):
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.php", ONE_LINE_ERROR).has_error
    assert _records(ONE_LINE_ERROR) == [("big", 2, 59)]
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, ONE_LINE_ERROR):
        assert _sizes(result) == [(2, "function 'big' exceeds 50 lines (59 lines)", "warning")]
        assert not any("could not read" in note for note in result.skipped_checks)


@pytest.mark.parametrize("code", [TWO_ERROR_LINES, UNCLOSED_BRACE])
def test_unreadable_php_functions_are_named_in_skipped_checks(tmp_path, php_grammar, code):
    details, reason = tree_sitter_parser.declared_function_details(
        "a.php", code, [("good", 2), ("bad", 5), ("after", 9)])
    assert reason == tree_sitter_parser.UNREADABLE and set(details) == {("good", 2), ("after", 9)}
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, code):
        assert UNREADABLE_NOTES[1] in result.skipped_checks
    assert guard.skipped_checks(PHP_FILE, code) == guard.check_new_code(PHP_FILE, code).skipped_checks


def test_the_readable_functions_of_such_a_file_are_still_checked(tmp_path, php_grammar):
    rules = "size:\n  max_function_lines: 2\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    assert _sizes(guard.check_new_code(PHP_FILE, TWO_ERROR_LINES)) == [
        (2, "function 'good' exceeds 2 lines (3 lines)", "warning"),
        (9, "function 'after' exceeds 2 lines (3 lines)", "warning")]


def test_the_scan_entry_of_such_a_file_carries_a_warning(tmp_path, php_grammar):
    root = _project(tmp_path, {PHP_FILE: TWO_ERROR_LINES})
    warning = tree_sitter_parser.unreadable_warning(1)
    for _ in range(2):  # the warning is kept in the caches: the content decides it
        for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
            entry = _entry(project_map, PHP_FILE)
            assert entry["function_lines"] == {"good": 3, "bad": 0, "after": 3}
            assert entry["warning"] == warning
            assert f"{PHP_FILE}: {warning}" in project_map["warnings"]


def test_php_files_the_grammar_reads_carry_no_such_note(tmp_path, php_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, PHP_FILE, SOURCE):
        assert not any("could not read" in note for note in result.skipped_checks)


# ---------- 5. Suggestions and the trend ----------

def test_suggest_refactoring_lists_long_php_functions_as_leaves(tmp_path, php_grammar):
    root = _project(tmp_path, {PHP_FILE: _file(_with_closure("run", 60, 30))})
    large = [s for s in Headrace(str(root)).suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("run", PHP_FILE, 60, "leaf", 0, 60)]
    assert large[0]["suggestion"] == "function 'run' exceeds 50 lines (60 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"


def test_function_sizes_cover_php_entries():
    project_map = build_project_map([FileInfo(path="src/Main.php", language="php", lines=100, functions=["run"],
                                              top_level_functions=["run"], function_lines={"run": 80})])
    assert function_sizes_by_file(project_map) == [("src/Main.php", "run", 80, 0, 80)]


def test_old_format_results_take_the_php_language_from_the_extension():
    project_map = {"files": [{"path": "src/Main.php", "lines": 100}],
                   "functions": {"run": {"file": "src/Main.php", "lines": 80}}, "imports": {}}
    assert function_sizes_by_file(project_map) == [("src/Main.php", "run", 80, 0, 80)]


def test_trend_counts_long_php_functions():
    project_map = {"files": [
        {"path": "src/Main.php", "language": "php", "lines": 120, "functions": ["run", "stop"],
         "function_lines": {"run": 80, "stop": 5}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


# ---------- 6. The wording of the notes and the rules ----------

def test_php_notes_read_as_the_go_notes_with_the_language_changed():
    from headrace.core import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, function_length_skip
    assert FUNCTION_LENGTH_LABELS["php"] == "PHP"
    php, go = FUNCTION_LENGTH_SKIPS["PHP"], FUNCTION_LENGTH_SKIPS["Go"]
    assert set(php) == set(go)  # Go counts unread functions too (the designer's rule 3)
    for reason, note in go.items():
        assert php[reason] == note.replace("function length for Go (", "function length for PHP (", 1)
        if reason != tree_sitter_parser.UNREADABLE:  # formatted with a count
            assert function_length_skip("PHP", reason) == php[reason]
    assert php[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert php[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE
    assert php[tree_sitter_parser.TIMED_OUT] == "function length for PHP (tree-sitter timed out on this file)"
    assert php[tree_sitter_parser.OVER_MEMORY] == (
        "function length for PHP (tree-sitter exceeded its memory limit on this file)")
    assert php[tree_sitter_parser.WORKER_FAILED] == (
        "function length for PHP (the tree-sitter worker process failed on this file)")
    assert php[tree_sitter_parser.GRAMMAR_MISSING] == (
        "function length for PHP (the tree-sitter worker process has no usable grammar for this file)")
    assert php[tree_sitter_parser.WORKER_DISABLED] == (
        "function length for PHP (tree-sitter worker disabled after repeated failures)")
    for count, note in UNREADABLE_NOTES.items():
        assert function_length_skip("PHP", tree_sitter_parser.UNREADABLE, count) == note


def test_php_reads_names_and_unreadable_functions_as_rust_does():
    from headrace.language_table import GRAMMAR_ROW
    assert all(GRAMMAR_ROW[grammar].record_from_name_line for grammar in ("php", "rust"))
    assert all(GRAMMAR_ROW[grammar].error_functions_unread for grammar in ("php", "rust"))
    assert tree_sitter_parser._FUNCTION_BODIES["php"] == "compound_statement"


def test_every_long_method_of_one_name_counts_in_the_trend(tmp_path, php_grammar):
    """run in two classes of one file, both over the limit: the entry records both lengths and the trend counts both,
    as the function length check reports both"""
    def method(lines):
        return "    public function run()\n    {\n" + "        $x++;\n" * (lines - 3) + "    }\n"
    code = "<?php\n\nclass A\n{\n" + method(60) + "}\n\nclass B\n{\n" + method(70) + "}\n"
    root = _project(tmp_path, {"src/A.php": code})
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    entry = next(entry for entry in project_map["files"] if entry["path"] == "src/A.php")
    assert entry["function_definition_lines"] == {"run": [60, 70]}
    assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2
