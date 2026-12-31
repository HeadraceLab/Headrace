"""Swift function length with tree-sitter-swift: the function length check, the functions the grammar cannot
read, the suggestions and the trend, and the wording of the notes (sections 5 to 8 of the Swift sizes suite,
split out of tests/test_swift_sizes.py, whose docstring describes the rules)."""
import os
import sys

import pytest

from headrace import Headrace, trend, tree_sitter_parser, ts_worker
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning
from headrace.skip_notes import KINDS_NOT_NAMED
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _swift_sizes import (INSTALL_NOTE, TOO_LARGE_NOTE, LOAD_FAILED_NOTE, UNREADABLE_NOTES, SWIFT_FILE, SOURCE,
                          TWO_ERROR_LINES, UNCLOSED_BRACE, ONE_LINE_ERROR, HAS_ATTRIBUTE, MODERN, _GrammarOnlyHere,
                          _GrammarRefused, _project, _entry, _func, _type, _sizes, _checks, _guard,
                          _records, _regex)
from _swift_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def swift_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_swift")
    if "swift" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Swift cannot be loaded")


# ---------- 5. The function length check ----------

def test_a_long_swift_function_is_reported_at_the_line_of_its_name(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    code = ("struct T {\n    /// Run.\n    @MainActor\n    @discardableResult\n    public static\n    func run() {\n"
            + "        x += 1\n" * 58 + "    }\n}\n")
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == [(6, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for swift)" not in result.skipped_checks


def test_the_attributes_and_the_doc_comment_before_a_function_are_not_part_of_it(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    code = _type("    /// Run.\n    ///\n    /// Long.\n" + "    @inlinable\n" * 5 + _func("run", 50))
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == []


@pytest.mark.parametrize("code, line, name", [
    (_type(_func("serve", 55)), 2, "serve"),
    (_type(_func("serve", 55), kind="class"), 2, "serve"),
    (_type(_func("serve", 55), kind="enum"), 2, "serve"),
    (_type(_func("serve", 55), kind="actor"), 2, "serve"),
    (_type(_func("serve", 55), kind="extension"), 2, "serve"),
    ("protocol P {}\nextension P {\n" + _func("serve", 55) + "}\n", 3, "serve"),
    ("func serve() {\n" + "    x += 1\n" * 53 + "}\n", 1, "serve"),
    (_type("    init() {\n" + "        x += 1\n" * 53 + "    }\n"), 2, "init"),
    (_type("    deinit {\n" + "        x += 1\n" * 53 + "    }\n", kind="class"), 2, "deinit"),
    (_type("    subscript(i: Int) -> Int {\n" + "        x += 1\n" * 53 + "    }\n"), 2, "subscript"),
])
def test_long_functions_of_every_kind_are_reported(tmp_path, swift_grammar, code, line, name):
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == [(line, f"function '{name}' exceeds 50 lines (55 lines)", "warning")]


def test_a_closure_counts_toward_the_function_that_holds_it(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    code = _type("    func run() {\n        let a = {\n" + "            x += 1\n" * 30 + "        }\n"
                 + "        x += 1\n" * 26 + "    }\n")
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert not any(v.message.startswith("container function") for v in result.violations)


def test_a_long_computed_property_is_not_a_function(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    code = _type("    var body: some View {\n" + "        Text(\"a\")\n" * 60 + "    }\n")
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == []


def test_a_local_function_is_measured_on_its_own_and_counts_toward_its_holder(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    code = _type("    func outer() {\n        func inner() {\n" + "            x += 1\n" * 55 + "        }\n    }\n")
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == [(2, "function 'outer' exceeds 50 lines (59 lines)", "warning"),
                                  (3, "function 'inner' exceeds 50 lines (57 lines)", "warning")]


def test_a_long_function_behind_has_attribute_is_reported(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, HAS_ATTRIBUTE):
        assert _sizes(result) == [(5, "function 'run' exceeds 50 lines (55 lines)", "warning")]
        # no note of unread functions (the note that a tree with an error names no kind is another: KN-1 round 3)
        assert not any("could not read" in note and KINDS_NOT_NAMED not in note for note in result.skipped_checks)


def test_warn_function_lines_applies_to_swift(tmp_path, swift_grammar):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    for result in _checks(guard, SWIFT_FILE, _type(_func("run", 60))):
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines); the limit is 100", "info")]


def test_short_swift_functions_pass(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, SOURCE):
        # a function length note other than that of the shapes the check does not measure (ruling Q10 (b))
        assert _sizes(result) == [] and not any(n.startswith("function length") and not n.endswith("not measured)")
                                                for n in result.skipped_checks)


def test_modern_swift_forms_are_read(tmp_path, swift_grammar):
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("a.swift", MODERN).has_error
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, MODERN):
        assert _sizes(result) == [(3, "function 'make' exceeds 50 lines (54 lines)", "warning")]
        assert not any(n.startswith("function length") for n in result.skipped_checks)


def test_without_tree_sitter_the_swift_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    guard = _guard(tmp_path)
    code = _type(_func("run", 60))
    for result in _checks(guard, SWIFT_FILE, code):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for swift)" not in result.skipped_checks
    assert guard.skipped_checks(SWIFT_FILE, code) == guard.check_new_code(SWIFT_FILE, code).skipped_checks


def test_a_worker_without_the_swift_grammar_lists_the_grammar_note(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarOnlyHere())
    guard = _guard(tmp_path)
    note = "function length for Swift (the tree-sitter worker process has no usable grammar for this file)"
    for result in _checks(guard, SWIFT_FILE, _type(_func("run", 60))):
        assert note in result.skipped_checks


def test_a_grammar_refused_for_its_version_lists_the_load_failure_note(tmp_path, monkeypatch):
    """The decision-1 sentence through the one template (Addendum, O-17)"""
    from headrace.core import function_length_skip
    assert function_length_skip("Swift", tree_sitter_parser.GRAMMAR_LOAD_FAILED, 0,
                                tree_sitter_parser.GRAMMAR_VERSION_REASON) == LOAD_FAILED_NOTE
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarRefused())
    guard = _guard(tmp_path)
    code = _type(_func("run", 60))
    for result in _checks(guard, SWIFT_FILE, code):
        assert LOAD_FAILED_NOTE in result.skipped_checks and INSTALL_NOTE not in result.skipped_checks
    assert guard.skipped_checks(SWIFT_FILE, code) == guard.check_new_code(SWIFT_FILE, code).skipped_checks


def test_the_real_parser_measures_swift_or_lists_a_note(tmp_path, monkeypatch):
    """Whatever this environment has installed: with the Swift grammar the function is measured, without it the
    install note (or, with a tree-sitter older than 0.25, the load-failure note) is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    guard = _guard(tmp_path)
    result = _checks(guard, SWIFT_FILE, _type(_func("run", 60)))[0]
    if "swift" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert _sizes(result) == [(2, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
    else:
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks or LOAD_FAILED_NOTE in result.skipped_checks


def test_a_swift_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, swift_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    code = _type(_func("run", 60)) + "// padding\n" * 120
    result = guard.check_new_code(SWIFT_FILE, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks(SWIFT_FILE, code) == result.skipped_checks


def test_the_default_limit_measures_a_file_just_under_256_kb_and_skips_one_just_over(tmp_path, swift_grammar):
    """The 255/257 KB edges of the default HEADRACE_TREE_SITTER_MAX_KB (256)"""
    guard = _guard(tmp_path)
    head = _type(_func("run", 60))
    under = head + "// p\n" * ((255 * 1024 - len(head)) // 5)
    over = head + "// p\n" * ((257 * 1024 - len(head)) // 5)
    assert 254 * 1024 < len(under.encode()) < 256 * 1024 < len(over.encode()) <= 257 * 1024
    measured = guard.check_new_code(SWIFT_FILE, under)
    assert _sizes(measured) == [(2, "function 'run' exceeds 50 lines (60 lines)", "warning")]
    skipped = guard.check_new_code(SWIFT_FILE, over)
    assert _sizes(skipped) == [] and TOO_LARGE_NOTE in skipped.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "swift_grammar"])
@pytest.mark.parametrize("code", [
    "public enum Level { case low, high }\n",
    # Only requirements without a body and an operator: nothing to measure
    "public protocol Repo {\n    func find(id: Int) -> Int\n    subscript(i: Int) -> Int { get }\n}\n"
    "struct V {\n    static func + (a: V, b: V) -> V { a }\n}\n",
])
def test_a_swift_file_without_functions_to_measure_lists_no_function_length_note(tmp_path, request, fixture, code):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for notes in (_checks(guard, "Sources/App/Repo.swift", code)[0].skipped_checks,
                  guard.skipped_checks("Sources/App/Repo.swift", code)):
        # the operator function's note is the shapes note of ruling Q10 (b), which the second sample earns
        assert [note for note in notes if note.startswith("function length")] == (
            ["function length for Swift (operator functions are not measured)"] if "static func +" in code else [])


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "swift_grammar"])
def test_guard_skipped_checks_match_the_check_for_swift(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for code in (_type(_func("run", 60)), TWO_ERROR_LINES, UNCLOSED_BRACE, SOURCE):
        assert guard.skipped_checks(SWIFT_FILE, code) == guard.check_new_code(SWIFT_FILE, code).skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "swift_grammar"])
def test_a_generated_swift_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "// DO NOT EDIT\n" + _type(_func("run", 60))
    for result in _checks(guard, "Sources/App/Gen.swift", code):
        assert _sizes(result) == []
        assert [n for n in result.skipped_checks if n.startswith("function length")] == [
            "function length (generated file)"]


def test_methods_per_class_runs_once_written(tmp_path, swift_grammar):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    code = _type(*(_func(n, 4) for n in ("a", "b", "c")))
    found = [v.message for v in _checks(guard, SWIFT_FILE, code)[0].violations if "method" in v.message]
    # the check of methods per class runs once written (class-methods-check; it stayed a Python check before)
    assert len(found) == 1 and found[0].endswith("exceeds 1 method (3 methods)"), found


def test_pre_flight_check_reports_a_long_swift_function(tmp_path, swift_grammar):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": SWIFT_FILE, "code": _type(_func("run", 60))})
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
    parser._parsers = {"swift": object()}  # a stand-in: no grammar is loaded here
    parser._load_failures = {}
    parser._worker = worker
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def test_a_timed_out_swift_file_lists_the_note_and_the_scan_records_a_warning(tmp_path, slow_worker):
    guard = _guard(tmp_path)
    result = guard.check_new_code(SWIFT_FILE, _type(_func("run", 60)))
    assert _sizes(result) == []
    assert "function length for Swift (tree-sitter timed out on this file)" in result.skipped_checks
    root = _project(tmp_path / "scan", {SWIFT_FILE: _type(_func("run", 60))})
    scanner = ProjectScanner(root, "swift", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_worker, True
    project_map = scanner.scan()
    entry = _entry(project_map, SWIFT_FILE)
    assert entry["function_lines"] == {"run": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]
    assert project_map["warnings"] == [f"{SWIFT_FILE}: {entry['warning']}"]


# ---------- 6. Functions the grammar cannot read ----------

def test_an_error_on_two_lines_drops_the_record_of_its_function(swift_grammar):
    """Mutant: without swift in the unread languages bad keeps a record whose length the error recovery decides"""
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.swift", TWO_ERROR_LINES).has_error
    assert _records(TWO_ERROR_LINES) == [("good", 2, 3), ("after", 9, 3)]


def test_a_one_line_error_inside_a_swift_function_keeps_its_length(tmp_path, swift_grammar):
    """The empty tuple argument (()) leaves a MISSING node on one line. Mutant: no function_body for swift drops the
    record"""
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.swift", ONE_LINE_ERROR).has_error
    assert _records(ONE_LINE_ERROR) == [("big", 2, 59)]
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, ONE_LINE_ERROR):
        assert _sizes(result) == [(2, "function 'big' exceeds 50 lines (59 lines)", "warning")]
        # no note of unread functions (the note that a tree with an error names no kind is another: KN-1 round 3)
        assert not any("could not read" in note and KINDS_NOT_NAMED not in note for note in result.skipped_checks)


def test_a_one_line_error_after_a_brace_in_a_string_keeps_the_length(swift_grammar):
    """The brace pairs are read on the Swift masking: a { inside a string or around an interpolation is no brace"""
    code = ("struct C {\n    func big() {\n        let s = \"{\"\n        let t = \"\\(s)}}\"\n"
            + "        x += 1\n" * 3 + "        promise.succeed(())\n    }\n}\n")
    assert _records(code) == [("big", 2, 8)]


def test_a_one_line_error_in_a_subscript_keeps_its_length(swift_grammar):
    """A subscript's body is its computed_property child. Mutant: function_body alone drops the record"""
    code = ("struct C {\n    subscript(i: Int) -> Int {\n        promise.succeed(())\n        return i\n    }\n}\n")
    assert _records(code) == [("subscript", 2, 4)]


def test_unreadable_swift_functions_are_named_in_skipped_checks(tmp_path, swift_grammar):
    details, reason = tree_sitter_parser.declared_function_details(
        "a.swift", TWO_ERROR_LINES, [("good", 2), ("bad", 5), ("after", 9)])
    assert reason == tree_sitter_parser.UNREADABLE and ("after", 9) in details
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, TWO_ERROR_LINES):
        # a tree with an error: the note of the unread functions says its kinds are not named (KN-1 round 3)
        assert UNREADABLE_NOTES[1][:-1] + ": " + KINDS_NOT_NAMED + ")" in result.skipped_checks
    assert guard.skipped_checks(SWIFT_FILE, TWO_ERROR_LINES) == \
        guard.check_new_code(SWIFT_FILE, TWO_ERROR_LINES).skipped_checks


def test_an_unclosed_brace_keeps_the_two_sides_in_step(swift_grammar):
    """The open brace makes after a local function of bad on both sides, so every declaration has its record"""
    assert _regex(UNCLOSED_BRACE) == [("good", 2), ("bad", 5), ("after", 9)]
    assert _records(UNCLOSED_BRACE) == [("good", 2, 3), ("bad", 5, 8), ("after", 9, 3)]


def test_the_readable_functions_of_such_a_file_are_still_checked(tmp_path, swift_grammar):
    rules = "size:\n  max_function_lines: 2\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    assert _sizes(guard.check_new_code(SWIFT_FILE, TWO_ERROR_LINES)) == [
        (2, "function 'good' exceeds 2 lines (3 lines)", "warning"),
        (9, "function 'after' exceeds 2 lines (3 lines)", "warning")]


def test_the_scan_entry_of_such_a_file_carries_a_warning(tmp_path, swift_grammar):
    root = _project(tmp_path, {SWIFT_FILE: TWO_ERROR_LINES})
    warning = tree_sitter_parser.unreadable_warning(1)
    for _ in range(2):  # the warning is kept in the caches: the content decides it
        for project_map in (ProjectScanning(root, "swift", gitignore=None).project_map,
                            ProjectScanning(root, "swift", gitignore=None).scan_parallel()):
            entry = _entry(project_map, SWIFT_FILE)
            assert entry["function_lines"] == {"good": 3, "bad": 0, "after": 3}
            assert entry["warning"] == warning
            assert f"{SWIFT_FILE}: {warning}" in project_map["warnings"]


def test_swift_files_the_grammar_reads_carry_no_such_note(tmp_path, swift_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, SWIFT_FILE, SOURCE):
        # no note of unread functions (the note that a tree with an error names no kind is another: KN-1 round 3)
        assert not any("could not read" in note and KINDS_NOT_NAMED not in note for note in result.skipped_checks)


# ---------- 7. Suggestions and the trend ----------

def test_suggest_refactoring_lists_long_swift_functions_as_leaves(tmp_path, swift_grammar):
    code = _type("    func outer() {\n        func inner() { }\n" + "        x += 1\n" * 57 + "    }\n")
    root = _project(tmp_path, {SWIFT_FILE: code})
    large = [s for s in Headrace(str(root)).suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("outer", SWIFT_FILE, 60, "leaf", 0, 60)]


def test_function_sizes_cover_swift_entries():
    project_map = build_project_map([FileInfo(path="Sources/main.swift", language="swift", lines=100,
                                              functions=["run"], function_lines={"run": 80})])
    assert function_sizes_by_file(project_map) == [("Sources/main.swift", "run", 80, 0, 80)]


def test_old_format_results_take_the_swift_language_from_the_extension():
    project_map = {"files": [{"path": "Sources/main.swift", "lines": 100}],
                   "functions": {"run": {"file": "Sources/main.swift", "lines": 80}}, "imports": {}}
    assert function_sizes_by_file(project_map) == [("Sources/main.swift", "run", 80, 0, 80)]


def test_trend_counts_long_swift_functions():
    project_map = {"files": [
        {"path": "Sources/main.swift", "language": "swift", "lines": 120, "functions": ["run", "stop"],
         "function_lines": {"run": 80, "stop": 5}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


def test_every_long_function_of_one_name_counts_in_the_trend(tmp_path, swift_grammar):
    code = _type(_func("run", 60), name="A") + _type(_func("run", 70), name="B")
    root = _project(tmp_path, {"Sources/App/A.swift": code})
    project_map = ProjectScanner(root, "swift", gitignore=None).scan()
    entry = _entry(project_map, "Sources/App/A.swift")
    assert entry["function_definition_lines"] == {"run": [60, 70]}
    assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2


# ---------- 8. The wording of the notes ----------

def test_swift_notes_read_as_the_csharp_notes_with_the_language_changed():
    """The nine sentences: the eight of C# with the label Swift, and the load-failure note of the one template"""
    from headrace.core import FUNCTION_LENGTH_SKIPS, function_length_skip
    swift, csharp = FUNCTION_LENGTH_SKIPS["Swift"], FUNCTION_LENGTH_SKIPS["C#"]
    assert set(swift) == set(csharp)
    for reason, note in csharp.items():
        assert swift[reason] == note.replace("function length for C# (", "function length for Swift (", 1)
    assert swift[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert swift[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE
    assert swift[tree_sitter_parser.TIMED_OUT] == "function length for Swift (tree-sitter timed out on this file)"
    assert swift[tree_sitter_parser.OVER_MEMORY] == (
        "function length for Swift (tree-sitter exceeded its memory limit on this file)")
    assert swift[tree_sitter_parser.WORKER_FAILED] == (
        "function length for Swift (the tree-sitter worker process failed on this file)")
    assert swift[tree_sitter_parser.GRAMMAR_MISSING] == (
        "function length for Swift (the tree-sitter worker process has no usable grammar for this file)")
    assert swift[tree_sitter_parser.WORKER_DISABLED] == (
        "function length for Swift (tree-sitter worker disabled after repeated failures)")
    for count, note in UNREADABLE_NOTES.items():
        assert function_length_skip("Swift", tree_sitter_parser.UNREADABLE, count) == note
    assert function_length_skip("Swift", tree_sitter_parser.GRAMMAR_LOAD_FAILED, 0,
                                "tree-sitter 0.25 or newer is required") == LOAD_FAILED_NOTE
    from headrace.core import SWIFT_FUNCTION_LENGTH_SKIPS
    assert SWIFT_FUNCTION_LENGTH_SKIPS is swift
