"""C# function length with tree-sitter-c-sharp: the function length check, the functions the grammar cannot
read, the suggestions and the trend, and the wording of the notes (sections 5 to 8 of the C# sizes suite,
split out of tests/test_csharp_sizes.py, whose docstring describes the rules)."""
import os
import sys

import pytest

from headrace import Headrace, trend, tree_sitter_parser, ts_worker
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning
from headrace.skip_notes import KINDS_NOT_NAMED
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _csharp_sizes import (INSTALL_NOTE, TOO_LARGE_NOTE, UNREADABLE_NOTES, CS_FILE, SOURCE, TWO_ERROR_LINES,
                           UNCLOSED_BRACE, ONE_LINE_ERROR, MODERN, _GrammarOnlyHere, _project, _entry,
                           _method, _class, _sizes, _checks, _guard, _records)
from _csharp_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def csharp_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_c_sharp")
    if "c_sharp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C# cannot be loaded")


# ---------- 5. The function length check ----------

def test_a_long_csharp_method_is_reported_at_the_line_of_its_name(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = ("public class T\n{\n    /// <summary>Run.</summary>\n    [Obsolete]\n    [Description(\"r\")]\n"
            "    public static\n    void\n    Run()\n    {\n" + "        x++;\n" * 57 + "    }\n}\n")
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == [(8, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for csharp)" not in result.skipped_checks


def test_the_attributes_and_the_doc_comment_before_a_method_are_not_part_of_it(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = _class("    /// <summary>\n    /// Run.\n    /// </summary>\n" + "    [Pure]\n" * 5 + _method("Run", 50))
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == []


@pytest.mark.parametrize("code, line, name", [
    (_class(_method("Serve", 55)), 3, "Serve"),
    ("public struct S\n{\n" + _method("Serve", 55) + "}\n", 3, "Serve"),
    ("public record R\n{\n" + _method("Serve", 55) + "}\n", 3, "Serve"),
    ("public record struct Q\n{\n" + _method("Serve", 55) + "}\n", 3, "Serve"),
    ("public interface I\n{\n" + _method("Serve", 55, "    void") + "}\n", 3, "Serve"),
    ("namespace App;\n" + _class(_method("Serve", 55)), 4, "Serve"),
    (_class(_method("T", 55, "    public")), 3, "T"),
    (_class(_method("~T", 55, "   ")), 3, "~T"),
])
def test_long_functions_of_every_kind_are_reported(tmp_path, csharp_grammar, code, line, name):
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == [(line, f"function '{name}' exceeds 50 lines (55 lines)", "warning")]


def test_the_tuple_return_shapes_match_on_both_sides(csharp_grammar):
    """The regex rules and tree-sitter record the same functions at the same lines for every tuple return shape
    (nullable, array, generic, explicit interface, global::-qualified interface, ref readonly, local, static local),
    constructor initializers, a catch filter and a parenthesised pointer ((*pp)->Run); mutant: the first ( of the
    head read as the parameter list leaves the tuple methods unmeasured"""
    from headrace.csharp_symbols import csharp_symbols
    from test_csharp_symbols_functions import TUPLES
    declared = [(f.name, f.line) for f in csharp_symbols(TUPLES).functions if f.has_body and f.kind != "operator"]
    assert declared == [(name, line) for name, line, _ in _records(TUPLES)]
    assert len(declared) == 14


@pytest.mark.parametrize("head", ["    private static (Type Service, Type Implementation)", "    public (int, int)?",
                                  "    public ref readonly (int, int)"])
def test_a_long_method_with_a_tuple_return_type_is_reported(tmp_path, csharp_grammar, head):
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, _class(_method("Pairs", 55, head))):
        assert _sizes(result) == [(3, "function 'Pairs' exceeds 50 lines (55 lines)", "warning")]


def test_a_long_expression_bodied_method_runs_to_the_end_of_its_expression(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = _class("    public int Sum() =>\n" + "        1 +\n" * 58 + "        1;\n")
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == [(3, "function 'Sum' exceeds 50 lines (60 lines)", "warning")]


def test_a_lambda_counts_toward_the_method_that_holds_it(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = _class("    public void Run()\n    {\n        System.Action a = () =>\n        {\n" + "            x++;\n" * 30
                  + "        };\n" + "        x++;\n" * 24 + "    }\n")
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == [(3, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
        assert not any(v.message.startswith("container function") for v in result.violations)


def test_a_long_lambda_in_a_field_is_not_a_function(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = _class("    System.Action a = () =>\n    {\n" + "        x++;\n" * 60 + "    };\n")
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == []


def test_a_local_function_is_measured_on_its_own_and_counts_toward_its_holder(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = _class("    void Outer()\n    {\n        void Inner()\n        {\n" + "            x++;\n" * 55
                  + "        }\n    }\n")
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == [(3, "function 'Outer' exceeds 50 lines (61 lines)", "warning"),
                                  (5, "function 'Inner' exceeds 50 lines (58 lines)", "warning")]


def test_a_long_local_function_of_top_level_statements_is_reported(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    code = "using System;\nvoid Run()\n{\n" + "    x++;\n" * 57 + "}\nRun();\n"
    for result in _checks(guard, "Program.cs", code):
        assert _sizes(result) == [(2, "function 'Run' exceeds 50 lines (60 lines)", "warning")]


def test_warn_function_lines_applies_to_csharp(tmp_path, csharp_grammar):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    for result in _checks(guard, CS_FILE, _class(_method("Run", 60))):
        assert _sizes(result) == [(3, "function 'Run' exceeds 50 lines (60 lines); the limit is 100", "info")]


def test_short_csharp_functions_pass(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, SOURCE):
        # the one function length note: the property accessors and the operator the sample holds are not measured
        # (second look N5; queue row SR-1)
        assert _sizes(result) == [] and [n for n in result.skipped_checks if n.startswith("function length")] == \
            ["function length for C# (property accessors and operators are not measured)"]


def test_modern_csharp_forms_are_read(tmp_path, csharp_grammar):
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("a.cs", MODERN).has_error
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, MODERN):
        assert _sizes(result) == [(5, "function 'Make' exceeds 50 lines (57 lines)", "warning")]
        assert not any(n.startswith("function length") for n in result.skipped_checks)


def test_without_tree_sitter_the_csharp_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    guard = _guard(tmp_path)
    code = _class(_method("Run", 60))
    for result in _checks(guard, CS_FILE, code):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for csharp)" not in result.skipped_checks
    assert guard.skipped_checks(CS_FILE, code) == guard.check_new_code(CS_FILE, code).skipped_checks


def test_a_worker_without_the_csharp_grammar_lists_the_grammar_note(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarOnlyHere())
    guard = _guard(tmp_path)
    note = "function length for C# (the tree-sitter worker process has no usable grammar for this file)"
    for result in _checks(guard, CS_FILE, _class(_method("Run", 60))):
        assert note in result.skipped_checks


def test_the_real_parser_measures_csharp_or_lists_the_install_note(tmp_path, monkeypatch):
    """Whatever this environment has installed: with the C# grammar the method is measured, without it the install
    note is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    guard = _guard(tmp_path)
    result = _checks(guard, CS_FILE, _class(_method("Run", 60)))[0]
    if "c_sharp" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert _sizes(result) == [(3, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
    else:
        assert _sizes(result) == [] and INSTALL_NOTE in result.skipped_checks


def test_a_csharp_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, csharp_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    code = _class(_method("Run", 60)) + "// padding\n" * 120
    result = guard.check_new_code(CS_FILE, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks(CS_FILE, code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "csharp_grammar"])
@pytest.mark.parametrize("code", [
    "namespace App;\npublic enum Level { Low, High }\n",
    # Only methods without a body: nothing to measure (an operator with a body is a shape the note names: SR-1)
    "public interface IRepo\n{\n    int Find(int id);\n}\n"
    "public abstract class Base\n{\n    protected abstract void Make();\n}\n",
])
def test_a_csharp_file_without_functions_to_measure_lists_no_function_length_note(tmp_path, request, fixture, code):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for notes in (_checks(guard, "src/App/Repo.cs", code)[0].skipped_checks,
                  guard.skipped_checks("src/App/Repo.cs", code)):
        assert not any(note.startswith("function length") for note in notes)


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "csharp_grammar"])
def test_guard_skipped_checks_match_the_check_for_csharp(tmp_path, request, fixture):
    """Mutant: skipped_checks testing the Headrace name against the tree-sitter set misses the unreadable note"""
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for code in (_class(_method("Run", 60)), TWO_ERROR_LINES, UNCLOSED_BRACE, SOURCE):
        assert guard.skipped_checks(CS_FILE, code) == guard.check_new_code(CS_FILE, code).skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "csharp_grammar"])
def test_a_generated_csharp_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "// <auto-generated/>\n" + _class(_method("Run", 60))
    for result in _checks(guard, "src/App/Gen.cs", code):
        assert _sizes(result) == []
        assert [n for n in result.skipped_checks if n.startswith("function length")] == [
            "function length (generated file)"]


def test_methods_per_class_runs_once_written(tmp_path, csharp_grammar):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    code = _class(*(_method(n, 4) for n in ("A", "B", "C")))
    found = [v.message for v in _checks(guard, CS_FILE, code)[0].violations if "method" in v.message]
    # the check of methods per class runs once written (class-methods-check; it stayed a Python check before)
    assert len(found) == 1 and found[0].endswith("exceeds 1 method (3 methods)"), found


def test_pre_flight_check_reports_a_long_csharp_method(tmp_path, csharp_grammar):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": CS_FILE, "code": _class(_method("Run", 60))})
    assert [(v["line"], v["message"]) for v in decision["violations"] if v["type"] == "size"] == [
        (3, "function 'Run' exceeds 50 lines (60 lines)")]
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
    parser._parsers = {"c_sharp": object()}  # a stand-in: no grammar is loaded here
    parser._worker = worker
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def test_a_timed_out_csharp_file_lists_the_note_and_the_scan_records_a_warning(tmp_path, slow_worker):
    guard = _guard(tmp_path)
    result = guard.check_new_code(CS_FILE, _class(_method("Run", 60)))
    assert _sizes(result) == []
    assert "function length for C# (tree-sitter timed out on this file)" in result.skipped_checks
    root = _project(tmp_path / "scan", {CS_FILE: _class(_method("Run", 60))})
    scanner = ProjectScanner(root, "csharp", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_worker, True
    project_map = scanner.scan()
    entry = _entry(project_map, CS_FILE)
    assert entry["function_lines"] == {"Run": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]
    assert project_map["warnings"] == [f"{CS_FILE}: {entry['warning']}"]


# ---------- 6. Functions the grammar cannot read ----------

def test_an_error_on_two_lines_drops_the_record_of_its_method(csharp_grammar):
    """Mutant: without c_sharp in the unread languages Bad keeps a record whose length the error recovery decides"""
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.cs", TWO_ERROR_LINES).has_error
    assert _records(TWO_ERROR_LINES) == [("Good", 2, 3), ("After", 9, 3)]


def test_methods_inside_an_error_node_have_no_record(csharp_grammar):
    """The brace left open in Bad turns After into a local function of Bad, read at its name line; Good and Bad lie
    in the error node"""
    assert _records(UNCLOSED_BRACE) == [("After", 9, 3)]


def test_a_one_line_error_inside_a_csharp_method_keeps_its_length(tmp_path, csharp_grammar):
    """Mutant: _brace_pairs masking with the tree-sitter name (c_sharp) instead of the Headrace one, or no block body
    for c_sharp, drops the record"""
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.cs", ONE_LINE_ERROR).has_error
    assert _records(ONE_LINE_ERROR) == [("Big", 2, 59)]
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, ONE_LINE_ERROR):
        assert _sizes(result) == [(2, "function 'Big' exceeds 50 lines (59 lines)", "warning")]
        # no note of unread functions (the note that a tree with an error names no kind is another: KN-1 round 3)
        assert not any("could not read" in note and KINDS_NOT_NAMED not in note for note in result.skipped_checks)


def test_a_one_line_error_after_a_brace_in_a_string_keeps_the_length(csharp_grammar):
    """The brace pairs are read on the C# masking: a { inside a string or an interpolation is no brace"""
    code = ("class C {\n    void Big() {\n        var s = \"{\";\n        var t = $\"{s}}}\";\n"
            + "        x++;\n" * 3 + "        int y = 1 +* 2;\n    }\n}\n")
    assert _records(code) == [("Big", 2, 8)]


@pytest.mark.parametrize("code, unread", [(TWO_ERROR_LINES, 1), (UNCLOSED_BRACE, 2)])
def test_unreadable_csharp_functions_are_named_in_skipped_checks(tmp_path, csharp_grammar, code, unread):
    details, reason = tree_sitter_parser.declared_function_details(
        "a.cs", code, [("Good", 2), ("Bad", 5), ("After", 9)])
    assert reason == tree_sitter_parser.UNREADABLE and ("After", 9) in details
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, code):
        # a tree with an error: the note of the unread functions says its kinds are not named (KN-1 round 3)
        assert UNREADABLE_NOTES[unread][:-1] + ": " + KINDS_NOT_NAMED + ")" in result.skipped_checks
    assert guard.skipped_checks(CS_FILE, code) == guard.check_new_code(CS_FILE, code).skipped_checks


def test_the_readable_functions_of_such_a_file_are_still_checked(tmp_path, csharp_grammar):
    rules = "size:\n  max_function_lines: 2\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    assert _sizes(guard.check_new_code(CS_FILE, TWO_ERROR_LINES)) == [
        (2, "function 'Good' exceeds 2 lines (3 lines)", "warning"),
        (9, "function 'After' exceeds 2 lines (3 lines)", "warning")]


def test_the_scan_entry_of_such_a_file_carries_a_warning(tmp_path, csharp_grammar):
    root = _project(tmp_path, {CS_FILE: TWO_ERROR_LINES})
    warning = tree_sitter_parser.unreadable_warning(1)
    for _ in range(2):  # the warning is kept in the caches: the content decides it
        for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map,
                            ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
            entry = _entry(project_map, CS_FILE)
            assert entry["function_lines"] == {"Good": 3, "Bad": 0, "After": 3}
            assert entry["warning"] == warning
            assert f"{CS_FILE}: {warning}" in project_map["warnings"]


def test_csharp_files_the_grammar_reads_carry_no_such_note(tmp_path, csharp_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, CS_FILE, SOURCE):
        # no note of unread functions (the note that a tree with an error names no kind is another: KN-1 round 3)
        assert not any("could not read" in note and KINDS_NOT_NAMED not in note for note in result.skipped_checks)


# ---------- 7. Suggestions and the trend ----------

def test_suggest_refactoring_lists_long_csharp_methods_as_leaves(tmp_path, csharp_grammar):
    code = _class("    void Outer()\n    {\n        void Inner() { }\n" + "        x++;\n" * 56 + "    }\n")
    root = _project(tmp_path, {CS_FILE: code})
    large = [s for s in Headrace(str(root)).suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("Outer", CS_FILE, 60, "leaf", 0, 60)]


def test_function_sizes_cover_csharp_entries():
    project_map = build_project_map([FileInfo(path="src/Main.cs", language="csharp", lines=100, functions=["Run"],
                                              function_lines={"Run": 80})])
    assert function_sizes_by_file(project_map) == [("src/Main.cs", "Run", 80, 0, 80)]


def test_old_format_results_take_the_csharp_language_from_the_extension():
    project_map = {"files": [{"path": "src/Main.cs", "lines": 100}],
                   "functions": {"Run": {"file": "src/Main.cs", "lines": 80}}, "imports": {}}
    assert function_sizes_by_file(project_map) == [("src/Main.cs", "Run", 80, 0, 80)]


def test_trend_counts_long_csharp_functions():
    project_map = {"files": [
        {"path": "src/Main.cs", "language": "csharp", "lines": 120, "functions": ["Run", "Stop"],
         "function_lines": {"Run": 80, "Stop": 5}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


# ---------- 8. The wording of the notes ----------

def test_csharp_notes_read_as_the_go_notes_with_the_language_changed():
    from headrace.core import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, function_length_skip
    assert FUNCTION_LENGTH_LABELS["csharp"] == "C#"
    csharp, go = FUNCTION_LENGTH_SKIPS["C#"], FUNCTION_LENGTH_SKIPS["Go"]
    assert set(csharp) == set(go)  # Go counts unread functions too (the designer's rule 3)
    for reason, note in go.items():
        assert csharp[reason] == note.replace("function length for Go (", "function length for C# (", 1)
        if reason != tree_sitter_parser.UNREADABLE:  # formatted with a count
            assert function_length_skip("C#", reason) == csharp[reason]
    assert csharp[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert csharp[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE
    assert csharp[tree_sitter_parser.TIMED_OUT] == "function length for C# (tree-sitter timed out on this file)"
    assert csharp[tree_sitter_parser.OVER_MEMORY] == (
        "function length for C# (tree-sitter exceeded its memory limit on this file)")
    assert csharp[tree_sitter_parser.WORKER_FAILED] == (
        "function length for C# (the tree-sitter worker process failed on this file)")
    assert csharp[tree_sitter_parser.GRAMMAR_MISSING] == (
        "function length for C# (the tree-sitter worker process has no usable grammar for this file)")
    assert csharp[tree_sitter_parser.WORKER_DISABLED] == (
        "function length for C# (tree-sitter worker disabled after repeated failures)")
    for count, note in UNREADABLE_NOTES.items():
        assert function_length_skip("C#", tree_sitter_parser.UNREADABLE, count) == note


def test_every_long_method_of_one_name_counts_in_the_trend(tmp_path, csharp_grammar):
    code = _class(_method("Run", 60), name="A") + _class(_method("Run", 70), name="B")
    root = _project(tmp_path, {"src/App/A.cs": code})
    project_map = ProjectScanner(root, "csharp", gitignore=None).scan()
    entry = _entry(project_map, "src/App/A.cs")
    assert entry["function_definition_lines"] == {"Run": [60, 70]}
    assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2
