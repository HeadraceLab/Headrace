"""Java and Kotlin function length with tree-sitter: the function length check of check_file, check_new_code,
the guard's skipped_checks, pre_flight_check and safe_write (section 4 of the JVM sizes suite, split out of
tests/test_jvm_sizes.py, whose docstring describes the rules)."""
import sys

import pytest

from headrace import tree_sitter_parser, ts_worker
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _jvm_sizes import (SRC, HIDE_KOTLIN, JAVA, KOTLIN, _project, _entry, INSTALL_NOTES,
                        TOO_LARGE_NOTES, JAVA_FILE, KOTLIN_FILE, _java, _java_method, _kotlin, _kotlin_container,
                        _sizes, _checks, _guard)
from _jvm_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def kotlin_installed():
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_kotlin")


@pytest.fixture
def kotlin_grammar(kotlin_installed, monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    if "kotlin" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Kotlin cannot be loaded")


@pytest.fixture
def worker_without_kotlin(kotlin_installed):
    pytest.importorskip("tree_sitter_java")
    worker = TreeSitterWorker(command=[sys.executable, "-I", "-c", HIDE_KOTLIN + ts_worker.WORKER_SCRIPT, SRC,
                                       str(ts_worker.memory_limit_bytes())])
    parser = TreeSitterParser()
    parser._worker = worker
    yield parser
    worker.shutdown()


@pytest.fixture
def java_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_java")
    if "java" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Java cannot be loaded")


@pytest.fixture
def jvm_grammars(java_grammar, kotlin_grammar):
    return None


def _kotlin_fun(name, lines, annotations=()):
    head = "".join(f"@{annotation}\n" for annotation in annotations)
    return head + f"fun {name}() {{\n" + "    x++\n" * (lines - 2) + "}\n"


def test_helpers_build_what_they_claim():
    assert len(_java_method("run", 60, ("Override", "Deprecated")).splitlines()) == 62
    assert len(_kotlin_container("build", 70, 20).splitlines()) == 70


def test_a_long_java_method_is_reported_at_the_line_of_its_name(tmp_path, jvm_grammars):
    guard = _guard(tmp_path)
    code = _java(_java_method("run", 60, ("Override", "Deprecated")))
    for result in _checks(guard, JAVA_FILE, code):
        assert _sizes(result) == [(6, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTES["java"] not in result.skipped_checks
        assert "function length (not checked for java)" not in result.skipped_checks


def test_the_annotations_before_a_method_are_not_part_of_it(tmp_path, jvm_grammars):
    """50 lines from the name to the closing brace are within the limit, however many annotations come before"""
    guard = _guard(tmp_path)
    code = _java(_java_method("run", 50, ("Override", "Deprecated", "SuppressWarnings(\"x\")")))
    for result in _checks(guard, JAVA_FILE, code):
        assert _sizes(result) == []


def test_a_long_java_constructor_is_reported(tmp_path, jvm_grammars):
    guard = _guard(tmp_path)
    code = "package a;\n\npublic class A {\n    A() {\n" + "        x++;\n" * 53 + "    }\n}\n"
    assert _sizes(guard.check_new_code(JAVA_FILE, code)) == [(4, "function 'A' exceeds 50 lines (55 lines)", "warning")]


def test_lambdas_and_anonymous_classes_count_towards_the_java_method(tmp_path, jvm_grammars):
    """A Java method is a leaf: a 25-line lambda and an anonymous class with a 27-line method make it 59 lines long,
    with no container note"""
    body = ("    void run() {\n"
            "        Runnable r = () -> {\n" + "            x++;\n" * 25 + "        };\n"
            "        Object o = new Object() {\n"
            "            public String toString() {\n" + "                x++;\n" * 25 + "                return \"\";\n"
            "            }\n"
            "        };\n"
            "    }\n")
    assert len(body.splitlines()) == 59
    guard = _guard(tmp_path)
    result = guard.check_new_code(JAVA_FILE, _java(body))
    assert _sizes(result) == [(4, "function 'run' exceeds 50 lines (59 lines)", "warning")]


def test_a_long_kotlin_function_is_reported_at_the_line_of_its_name(tmp_path, jvm_grammars):
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    code = _kotlin(_kotlin_fun("run", 60, ("JvmStatic",)))
    for result in _checks(guard, KOTLIN_FILE, code):
        assert _sizes(result) == [(4, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTES["kotlin"] not in result.skipped_checks
        assert "function length (not checked for kotlin)" not in result.skipped_checks


def test_a_kotlin_container_is_judged_by_its_own_lines(tmp_path, jvm_grammars):
    """70 lines in all, of which a local fun covers 20: 50 own lines are within the limit, and the container gets
    the note at container_severity (info by default)"""
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    for result in _checks(guard, KOTLIN_FILE, _kotlin(_kotlin_container("build", 70, 20))):
        assert _sizes(result) == [(3, "container function 'build' spans 70 lines and defines 1 nested function", "info")]


def test_a_kotlin_container_with_too_many_own_lines_is_reported(tmp_path, jvm_grammars):
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    result = guard.check_new_code(KOTLIN_FILE, _kotlin(_kotlin_container("build", 80, 20)))
    assert _sizes(result) == [
        (3, "function 'build' has 60 lines of its own (80 lines in all, 1 nested function) and exceeds 50 lines",
         "warning"),
        (3, "container function 'build' spans 80 lines and defines 1 nested function", "info")]


def test_a_java_file_in_a_kotlin_project_and_a_kotlin_file_in_a_java_project_are_measured(tmp_path, jvm_grammars):
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    assert guard.language == "kotlin"
    assert _sizes(guard.check_new_code(JAVA_FILE, _java(_java_method("run", 60)))) == [
        (4, "function 'run' exceeds 50 lines (60 lines)", "warning")]
    guard = _guard(tmp_path / "java")
    assert guard.language == "java"
    assert _sizes(guard.check_new_code(KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60)))) == [
        (3, "function 'run' exceeds 50 lines (60 lines)", "warning")]


def test_warn_function_lines_applies_to_java_and_kotlin(tmp_path, jvm_grammars):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    expected = "function 'run' exceeds 50 lines (60 lines); the limit is 100"
    assert _sizes(guard.check_new_code(JAVA_FILE, _java(_java_method("run", 60)))) == [(4, expected, "info")]
    assert _sizes(guard.check_new_code(KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60)))) == [(3, expected, "info")]


def test_short_jvm_functions_pass(tmp_path, jvm_grammars):
    guard = _guard(tmp_path)
    for rel, code in ((JAVA_FILE, JAVA), (KOTLIN_FILE, KOTLIN)):
        result = guard.check_new_code(rel, code)
        assert _sizes(result) == [] and not any(n.startswith("function length") for n in result.skipped_checks)


@pytest.mark.parametrize("language, rel, code", [
    ("java", JAVA_FILE, _java(_java_method("run", 60))),
    ("kotlin", KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60))),
])
def test_without_tree_sitter_the_jvm_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter, language,  # noqa: F811  (the fixture)
                                                                               rel, code):
    guard = _guard(tmp_path)
    for result in _checks(guard, rel, code):
        assert _sizes(result) == []
        assert INSTALL_NOTES[language] in result.skipped_checks
        assert f"function length (not checked for {language})" not in result.skipped_checks
    assert guard.skipped_checks(rel, code) == guard.check_new_code(rel, code).skipped_checks


@pytest.mark.parametrize("language, rel, code", [
    ("java", JAVA_FILE, _java(_java_method("run", 60))),
    ("kotlin", KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60))),
])
def test_the_real_parser_measures_jvm_functions_or_lists_the_install_note(tmp_path, monkeypatch, language, rel,
                                                                         code):
    """Whatever this environment has installed: with the grammar the function is measured, without it the install
    note is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    guard = _guard(tmp_path)
    result = guard.check_new_code(rel, code)
    if language in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert len(_sizes(result)) == 1 and INSTALL_NOTES[language] not in result.skipped_checks
    else:
        assert _sizes(result) == [] and INSTALL_NOTES[language] in result.skipped_checks


@pytest.mark.parametrize("language, rel, code", [
    ("java", JAVA_FILE, _java(_java_method("run", 60)) + "// padding\n" * 120),
    ("kotlin", KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60)) + "// padding\n" * 120),
])
def test_a_jvm_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, jvm_grammars, monkeypatch,
                                                                         language, rel, code):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    result = guard.check_new_code(rel, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTES[language] in result.skipped_checks
    assert guard.skipped_checks(rel, code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "jvm_grammars"])
@pytest.mark.parametrize("rel, code", [
    (JAVA_FILE, "package a;\n\npublic class A {\n    private int x;\n}\n"),
    (KOTLIN_FILE, "package a\n\ndata class B(val x: Int)\n"),
])
def test_a_jvm_file_without_functions_lists_no_function_length_note(tmp_path, request, fixture, rel, code):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    for result in _checks(guard, rel, code):
        assert not any(note.startswith("function length") for note in result.skipped_checks)
    assert not any(note.startswith("function length") for note in guard.skipped_checks(rel, code))


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "jvm_grammars"])
@pytest.mark.parametrize("rel, code", [(JAVA_FILE, JAVA), (KOTLIN_FILE, KOTLIN)])
def test_guard_skipped_checks_match_the_check_for_jvm_files(tmp_path, request, fixture, rel, code):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    assert guard.skipped_checks(rel, code) == guard.check_new_code(rel, code).skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "jvm_grammars"])
def test_a_generated_jvm_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "// Generated by the protocol buffer compiler.  DO NOT EDIT!\n" + _java(_java_method("run", 60))
    for result in _checks(guard, "gen/A.java", code):
        notes = [note for note in result.skipped_checks if note.startswith("function length")]
        assert notes == ["function length (generated file)"] and _sizes(result) == []


def test_methods_per_class_runs_once_written(tmp_path, jvm_grammars):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules)
    code = _java(*(_java_method(name, 3) for name in ("a", "b", "c")))
    found = [v.message for v in guard.check_new_code(JAVA_FILE, code).violations if "method" in v.message]
    # the check of methods per class runs once written (class-methods-check; it stayed a Python check before)
    assert len(found) == 1 and found[0].endswith("exceeds 1 method (3 methods)"), found


def test_a_worker_without_the_kotlin_grammar_lists_the_kotlin_grammar_note(tmp_path, worker_without_kotlin,
                                                                          monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", worker_without_kotlin)
    guard = _guard(tmp_path)
    note = "function length for Kotlin (the tree-sitter worker process has no usable grammar for this file)"
    code = _kotlin(_kotlin_fun("run", 60))
    for result in _checks(guard, KOTLIN_FILE, code):
        assert note in result.skipped_checks and _sizes(result) == []
    assert note in guard.skipped_checks(KOTLIN_FILE, code)
    # The Java grammar is there on both sides: Java files are measured
    assert _sizes(guard.check_new_code(JAVA_FILE, _java(_java_method("run", 60)))) == [
        (4, "function 'run' exceeds 50 lines (60 lines)", "warning")]


def test_pre_flight_check_reports_a_long_java_method(tmp_path, jvm_grammars):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": JAVA_FILE,
                                                         "code": _java(_java_method("run", 60))})
    assert [(v["line"], v["message"]) for v in decision["violations"] if v["type"] == "size"] == [
        (4, "function 'run' exceeds 50 lines (60 lines)")]
    assert not any(note.startswith("function length") for note in decision["skipped_checks"])


def test_safe_write_lists_the_kotlin_note_without_tree_sitter(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    from headrace.tools.enforcement_tools import SafeWriteTool
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    result = SafeWriteTool().execute_tool(guard, {"file_path": KOTLIN_FILE, "content": _kotlin(_kotlin_fun("run", 60))})
    assert result["action"] == "written", result
    assert INSTALL_NOTES["kotlin"] in result["skipped_checks"]


# A worker process whose every parse outlasts the time limit
SLOW = ("import sys, time\n"
        f"sys.path.insert(0, {SRC!r})\n"
        "from headrace.ts_worker import run_worker\n"
        "def parse(path, content):\n    time.sleep(30)\n    return None\n"
        "run_worker(parse=parse)\n")


@pytest.fixture
def slow_worker(monkeypatch):
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "0.3")
    worker = TreeSitterWorker(command=[sys.executable, "-c", SLOW])
    parser = TreeSitterParser()
    parser._parsers = {"java": object(), "kotlin": object()}  # stand-ins: no grammar is loaded here
    parser._worker = worker
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def test_a_timed_out_jvm_file_lists_the_note_and_the_scan_records_a_warning(tmp_path, slow_worker):
    guard = _guard(tmp_path)
    result = guard.check_new_code(KOTLIN_FILE, _kotlin(_kotlin_fun("run", 60)))
    assert _sizes(result) == []
    assert "function length for Kotlin (tree-sitter timed out on this file)" in result.skipped_checks
    root = _project(tmp_path / "scan", {JAVA_FILE: _java(_java_method("run", 60))})
    scanner = ProjectScanner(root, "java", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_worker, True
    project_map = scanner.scan()
    entry = _entry(project_map, JAVA_FILE)
    assert entry["function_lines"] == {"run": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]
    assert project_map["warnings"] == [f"{JAVA_FILE}: {entry['warning']}"]
