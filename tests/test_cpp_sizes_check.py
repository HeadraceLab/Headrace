"""C++ function length with tree-sitter-cpp: the scan entries and the function length check (sections 3
and 4 of the C++ sizes suite, split out of tests/test_cpp_sizes.py, whose docstring describes the rules)."""
import pytest

from headrace import tree_sitter_parser
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

from _cpp_sizes import (INSTALL_NOTE, TOO_LARGE_NOTE, LOAD_FAILED_NOTE, UNREADABLE_NOTES, CPP_FILE, SOURCE, FUNCTIONS,
                        MEASURED, UNMEASURED, MACROS, TESTS, TEST_LENGTHS, TWO_ERROR_LINES, ONE_LINE_ERROR,
                        _NoTreeSitter, _GrammarRefused, _project, _entry, _func, _sizes, _checks,
                        _guard, _parse, _records, _scan)
from _cpp_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def cpp_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_cpp")
    if "cpp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C++ cannot be loaded")


# ---------- 3. Scan entries ----------

def test_scan_without_tree_sitter_gives_the_functions_and_no_lengths(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    entry = _entry(_scan(tmp_path, {CPP_FILE: SOURCE}), CPP_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == UNMEASURED


def test_scan_with_tree_sitter_measures_the_functions(tmp_path, cpp_grammar):
    """Mutant: _extract_cpp without the _measure call leaves every length 0. A name defined twice (Widget) is judged by
    its longest definition"""
    project_map = _scan(tmp_path, {CPP_FILE: SOURCE})
    entry = _entry(project_map, CPP_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == MEASURED
    assert "warning" not in entry
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}
    assert entry["function_definition_lines"] == {"Widget": [2, 3]}


def test_tests_are_measured_under_the_recognizer_name(tmp_path, cpp_grammar):
    """R38: TEST(Suite, Name) is measured as Suite.Name, matched by (macro, line). Mutant: matching tests by name
    leaves every test at 0 and counts them as unread"""
    entry = _entry(_scan(tmp_path, {"tests/widget_test.cc": TESTS}), "tests/widget_test.cc")
    assert entry["function_lines"] == TEST_LENGTHS
    assert "warning" not in entry


TAIL_MACROS = ("class C {\n int f() const ABSL_LOCKS_EXCLUDED(mu_) {\n  return 1;\n }\n"
               " T& g() & ABSL_ATTRIBUTE_LIFETIME_BOUND {\n  return t;\n }\n"
               " void h()\n     ABSL_EXCLUSIVE_LOCKS_REQUIRED(mu_) ABSL_NO_ANALYSIS {\n  x();\n }\n};\n")


def test_tail_macros_are_blanked_before_the_parse(cpp_grammar):
    """Item 21: the tail macros after a parameter list leave no error, so the three methods are measured. Mutant:
    without the tail rule the grammar reads none of them"""
    assert not _parse(TAIL_MACROS).has_error
    assert _records(TAIL_MACROS) == [("f", 2, 3), ("g", 5, 3), ("h", 8, 4)]


def test_a_large_x_macro_list_keeps_its_lengths_measured(tmp_path, cpp_grammar):
    """Review round 1 H2: a 150 KB source holding an X-macro list in an enum (the reviewer's src/ops.cc) is blanked
    in linear time, so tree-sitter measures its functions within the timeout (on 3e6c081 it timed out and every
    length was 0)"""
    code = ("enum class Op {\n" + "".join(f"  MY_OPCODE(op{i}, {i})\n" for i in range(6000)) + "};\n"
            "int run(int a) {\n  return a;\n}\n")
    assert len(code) > 150_000
    entry = _entry(_scan(tmp_path, {"src/ops.cc": code}), "src/ops.cc")
    assert entry["function_lines"] == {"run": 3}
    assert "warning" not in entry


def test_two_test_heads_on_one_line_are_measured_each(tmp_path, cpp_grammar):
    """Item 19: two test heads on one line are both recognised and each measured on its own (the second renamed by
    the pre-parse). Mutant: without the rename both get the length of the longer one"""
    code = "TEST(A, x) { a(); } TEST(A, y) {\n  b();\n}\n"
    entry = _entry(_scan(tmp_path, {"tests/two_test.cc": code}), "tests/two_test.cc")
    assert entry["function_lines"] == {"A.x": 1, "A.y": 3}
    assert "warning" not in entry


NESTED_SECTIONS = ('TEST_CASE("a") {\n  SECTION("b") {\n    SECTION("c") {\n      SECTION("d") {\n        int y;\n'
                   '      }\n    }\n  }\n}\n'
                   'SCENARIO("s") {\n  GIVEN("g") {\n    WHEN("w") {\n      THEN("t") {}\n    }\n  }\n}\n')


def test_tests_with_nested_sections_are_measured(tmp_path, cpp_grammar):
    """behaviour-C 1: sections nested at any depth (Catch2's BDD heads nest by construction) are rewritten, so the
    test reads as one function. Mutant: only the outer sections rewritten leaves both tests unread"""
    entry = _entry(_scan(tmp_path, {"tests/nested_test.cc": NESTED_SECTIONS}), "tests/nested_test.cc")
    assert entry["function_lines"] == {"a": 9, "s": 7}
    assert "warning" not in entry


def test_macro_words_are_measured_in_the_scan(tmp_path, cpp_grammar):
    entry = _entry(_scan(tmp_path, {"src/win.cpp": MACROS}), "src/win.cpp")
    assert entry["function_lines"] == {"constexpr_f": 3, "ThreadProc": 3, "Enum": 4}
    assert "warning" not in entry


def test_the_entry_is_the_same_with_and_without_tree_sitter_apart_from_the_lengths(tmp_path, cpp_grammar,
                                                                                    monkeypatch):
    root = _project(tmp_path, {CPP_FILE: SOURCE})
    measured = _entry(ProjectScanner(root, "cpp", gitignore=None).scan(), CPP_FILE)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())
    scanner = ProjectScanner(root, "cpp", gitignore=None)
    scanner._use_tree_sitter = False
    plain = _entry(scanner.scan(), CPP_FILE)
    # tree-sitter gives the lengths and, from their ranges, the body hashes
    ignored = ("function_lines", "function_definition_lines", "function_definition_starts", "content_hashes",
               "test_code")
    assert {k: v for k, v in measured.items() if k not in ignored} == \
        {k: v for k, v in plain.items() if k not in ignored}


def test_the_functions_of_a_generated_cpp_file_are_not_measured(tmp_path, cpp_grammar):
    """Mutant: measuring generated files gives encode its 60 lines"""
    code = "// DO NOT EDIT\n" + _func("encode", 60)
    entry = _entry(_scan(tmp_path, {"src/proto.cc": code}), "src/proto.cc")
    assert entry["generated"] is True and entry["function_lines"] == {"encode": 0}


def test_scan_caches_keep_the_cpp_lengths(tmp_path, cpp_grammar):
    root = _project(tmp_path, {CPP_FILE: SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "cpp", gitignore=None).project_map, ProjectScanning(root, "cpp", gitignore=None).scan_parallel()):
            entry = _entry(project_map, CPP_FILE)
            assert entry["functions"] == FUNCTIONS and entry["function_lines"] == MEASURED


def test_an_unread_function_is_recorded_on_the_entry(tmp_path, cpp_grammar):
    entry = _entry(_scan(tmp_path, {"src/bad.cc": TWO_ERROR_LINES}), "src/bad.cc")
    assert entry["function_lines"] == {"good": 3, "bad": 0, "after": 3}
    assert entry["warning"] == tree_sitter_parser.unreadable_warning(1)


# ---------- 4. The function length check ----------

def test_a_long_cpp_function_is_reported_at_the_line_of_its_name(tmp_path, cpp_grammar):
    guard = _guard(tmp_path)
    code = "/// Run.\ntemplate <typename T>\n[[nodiscard]]\nstatic\nT run() {\n" + "  x += 1;\n" * 58 + "}\n"
    for result in _checks(guard, CPP_FILE, code):
        assert _sizes(result) == [(5, "function 'run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for cpp)" not in result.skipped_checks


@pytest.mark.parametrize("code, line, name", [
    ("struct A {\n  A() {\n" + "    x += 1;\n" * 58 + "  }\n};\n", 2, "A"),
    ("A::~A() {\n" + "  x += 1;\n" * 58 + "}\n", 1, "~A"),
    ("bool operator<(A a, A b) {\n" + "  x += 1;\n" * 58 + "}\n", 1, "operator<"),
    ("A::operator int() const {\n" + "  x += 1;\n" * 58 + "}\n", 1, "operator int"),
    ("TEST(Suite, Long) {\n" + "  x += 1;\n" * 58 + "}\n", 1, "Suite.Long"),
    ("TEST_CASE(\"a long case\") {\n  SECTION(\"s\") {\n" + "  x += 1;\n" * 56 + "  }\n}\n", 1, "a long case"),
    ("FMT_CONSTEXPR auto f() -> int {\n" + "  x += 1;\n" * 58 + "}\n", 1, "f"),
    ("void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int x) {\n" + "  x += 1;\n" * 58 + "}\n", 1,
     "ABSL_INTERNAL_C_SYMBOL(AbslFoo)"),
])
def test_long_functions_of_every_kind_are_reported(tmp_path, cpp_grammar, code, line, name):
    guard = _guard(tmp_path)
    for result in _checks(guard, CPP_FILE, code):
        assert _sizes(result) == [(line, f"function '{name}' exceeds 50 lines (60 lines)", "warning")]


def test_a_lambda_counts_toward_the_function_that_holds_it(tmp_path, cpp_grammar):
    guard = _guard(tmp_path)
    code = "void outer() {\n  auto f = [] {\n" + "    x += 1;\n" * 56 + "  };\n}\n"
    for result in _checks(guard, CPP_FILE, code):
        assert _sizes(result) == [(1, "function 'outer' exceeds 50 lines (60 lines)", "warning")]


def test_short_cpp_functions_pass(tmp_path, cpp_grammar):
    guard = _guard(tmp_path)
    for code in (SOURCE, MACROS, TESTS):
        for result in _checks(guard, CPP_FILE, code):
            assert _sizes(result) == [] and not any(n.startswith("function length") for n in result.skipped_checks)


def test_a_one_line_error_inside_a_long_function_is_still_reported(tmp_path, cpp_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, CPP_FILE, ONE_LINE_ERROR):
        assert _sizes(result) == [(1, "function 'big' exceeds 50 lines (59 lines)", "warning")]
        assert not any("could not read" in note for note in result.skipped_checks)


def test_unreadable_cpp_functions_are_named_in_skipped_checks(tmp_path, cpp_grammar):
    guard = _guard(tmp_path)
    for result in _checks(guard, CPP_FILE, TWO_ERROR_LINES):
        assert UNREADABLE_NOTES[1] in result.skipped_checks
    assert guard.skipped_checks(CPP_FILE, TWO_ERROR_LINES) == \
        guard.check_new_code(CPP_FILE, TWO_ERROR_LINES).skipped_checks


def test_an_unread_function_under_a_macro_made_name_is_named_in_skipped_checks(tmp_path, cpp_grammar):
    """N2 (round 2): a macro-made name is measured like any function, so one tree-sitter cannot read is counted.
    Mutant: the head records nothing and the file lists no note"""
    guard = _guard(tmp_path)
    code = "void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int x) {\n  int a = ) ;\n  int b = ) ;\n}\n"
    for result in _checks(guard, CPP_FILE, code):
        assert UNREADABLE_NOTES[1] in result.skipped_checks
    assert UNREADABLE_NOTES[1] in guard.skipped_checks(CPP_FILE, code)


def test_without_tree_sitter_the_cpp_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    guard = _guard(tmp_path)
    code = _func("run", 60)
    for result in _checks(guard, CPP_FILE, code):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for cpp)" not in result.skipped_checks
    assert guard.skipped_checks(CPP_FILE, code) == guard.check_new_code(CPP_FILE, code).skipped_checks


def test_a_grammar_refused_for_its_version_lists_the_load_failure_note(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _GrammarRefused())
    guard = _guard(tmp_path)
    for result in _checks(guard, CPP_FILE, _func("run", 60)):
        assert LOAD_FAILED_NOTE in result.skipped_checks and INSTALL_NOTE not in result.skipped_checks


def test_a_cpp_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, cpp_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    guard = _guard(tmp_path)
    code = _func("run", 60) + "// padding\n" * 120
    result = guard.check_new_code(CPP_FILE, code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks(CPP_FILE, code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "cpp_grammar"])
def test_a_cpp_file_without_functions_to_measure_lists_no_function_length_note(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "#pragma once\nstruct A {\n  void m();\n  A() = default;\n};\nint f();\n"
    for notes in (_checks(guard, "src/a.h", code)[0].skipped_checks, guard.skipped_checks("src/a.h", code)):
        assert not any(note.startswith("function length") for note in notes)


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "cpp_grammar"])
def test_a_generated_cpp_file_lists_only_the_generated_note_for_function_length(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    guard = _guard(tmp_path)
    code = "// DO NOT EDIT\n" + _func("run", 60)
    for result in _checks(guard, "src/gen.cc", code):
        assert _sizes(result) == []
        assert [n for n in result.skipped_checks if n.startswith("function length")] == [
            "function length (generated file)"]


def test_cpp_notes_read_as_the_swift_notes_with_the_language_changed():
    from headrace.core import FUNCTION_LENGTH_SKIPS, function_length_skip
    cpp, swift = FUNCTION_LENGTH_SKIPS["C++"], FUNCTION_LENGTH_SKIPS["Swift"]
    assert set(cpp) == set(swift)
    for reason, note in swift.items():
        assert cpp[reason] == note.replace("function length for Swift (", "function length for C++ (", 1)
    assert cpp[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert cpp[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE
    for count, note in UNREADABLE_NOTES.items():
        assert function_length_skip("C++", tree_sitter_parser.UNREADABLE, count) == note
    assert function_length_skip("C++", tree_sitter_parser.GRAMMAR_LOAD_FAILED, 0,
                                "tree-sitter 0.25 or newer is required") == LOAD_FAILED_NOTE


def test_pre_flight_check_reports_a_long_cpp_function(tmp_path, cpp_grammar):
    from headrace.tools.check_tools import PreFlightCheckTool
    guard = _guard(tmp_path)
    decision = PreFlightCheckTool().execute_tool(guard, {"file_path": CPP_FILE, "code": _func("run", 60)})
    assert [(v["line"], v["message"]) for v in decision["violations"] if v["type"] == "size"] == [
        (1, "function 'run' exceeds 50 lines (60 lines)")]
