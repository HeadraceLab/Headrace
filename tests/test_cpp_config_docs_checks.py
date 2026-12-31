"""Sections 4 to 6 of CONFIG.md describe the C++ size, duplicate and test-file checks the way the code behaves (split
out of tests/test_cpp_config_docs.py, whose module docstring describes the whole guard)."""
import pytest

from headrace import Headrace
from headrace.checkers.coverage import CPP_TEST_NAMES
from headrace.cpp_symbols import (CPP_TEST_DIRS, CPP_TEST_INCLUDE_NAMES, CPP_TEST_INCLUDE_PREFIXES, CPP_UNTESTED_DIRS,
                                cpp_gates_exclusive, cpp_symbols, is_cpp_test_path)
from headrace.languages import CPP_HEADER_SUFFIXES, CPP_MODULE_SUFFIXES, CPP_PART_SUFFIXES, CPP_SOURCE_SUFFIXES
from _cpp_config_docs import (INSTALL_NOTE, NO_TESTS, UNREADABLE_NOTE, _config_section, _cpp_project, _messages,
                              _names, _write)
from test_cpp_config_docs import _line


# ---------- section 4: size ----------

def test_the_size_rows_name_cpp(tmp_path):
    block = _config_section(4)
    assert "| `max_file_lines` | the file's language family's (Built-in limits by language below) | Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R (the file's lines) |" in block
    assert ("| `max_function_lines` | the file's language family's (Built-in limits by language below) | Python (Python's `ast`) and R (Headrace's own reader); JS/TS, Go, Java, Kotlin, Rust, PHP, C#, "
            "Swift, and C++ with the `tree-sitter` extra |") in block
    root = _cpp_project(tmp_path, {"src/a.cpp": "int x;\n" * 12},
                        "size:\n  max_file_lines: 10\n" + NO_TESTS)
    assert [message for _, message in _messages(Headrace(str(root)), "src/a.cpp", "size")] == [
        "file exceeds 10 lines (12 lines)"]


def test_the_function_length_rules_are_stated():
    block = _config_section(4)
    for phrase in ("For C++, the functions the C++ rules recognize (see \"Known limitations\" in docs/GUIDE.md) are "
                   "measured with tree-sitter when they have a body: free functions, methods defined in their class "
                   "or outside it (`int Widget::get() const { ... }`), constructors, destructors, operators, and "
                   "conversion operators, from the line of their name to the closing brace of the body (attributes "
                   "and a `template <...>` line before the name excluded)",
                   "is measured as a function named as the scan records it, `Suite.Name` for a GoogleTest head with "
                   "two names, and otherwise its first string argument without the quotes.",
                   "Declarations and the bodiless `= default`, `= delete`, and `= 0` are not measured, and lambdas, "
                   "local classes, and the sections of a test (`SECTION`, `SUBCASE`, and the like) count toward the "
                   "function that holds them.",
                   f"`{INSTALL_NOTE}`, and the other notes read as the Go ones with `C++` in place of `Go`",
                   "a function that holds the unread part gets no length, the functions around it are measured, "
                   "wherever they stand, a function whose unread part stays on one line of its body keeps its length, "
                   f"and the file lists \"{UNREADABLE_NOTE}\".",
                   "Every C++ function is a leaf as well: a lambda or a local class counts toward the function that "
                   "holds it.",
                   "For C++ with tree-sitter installed, so do the functions the C++ rules recognize, every one of "
                   "them a leaf."):
        assert phrase in block, phrase
    from headrace.core import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS
    assert FUNCTION_LENGTH_LABELS["cpp"] == "C++"
    assert INSTALL_NOTE in FUNCTION_LENGTH_SKIPS["C++"].values()
    assert any(value.replace("{count}", "N") == UNREADABLE_NOTE for value in FUNCTION_LENGTH_SKIPS["C++"].values())


@pytest.fixture
def cpp_grammar(monkeypatch):
    from headrace import tree_sitter_parser
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_cpp")
    if "cpp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C++ cannot be loaded")


def _long(tmp_path, code):
    root = _cpp_project(tmp_path, {"src/a.cpp": code}, "size:\n  max_function_lines: 5\n" + NO_TESTS)
    result = Headrace(str(root)).check_file("src/a.cpp")
    return [(v.line, v.message.split(" exceeds")[0]) for v in result.violations if v.type == "size"], \
        result.skipped_checks


def test_the_measured_kinds_are_real(tmp_path, cpp_grammar):
    body = "".join(f"  x += {i};\n" for i in range(6))
    code = ("#include <gtest/gtest.h>\nTEST(Suite, Name) {\n" + body + "}\n"
            "TEST_CASE(\"parses input\") {\n  SECTION(\"a\") {\n" + body + "  }\n}\n"
            "template <typename T>\nT f(T x) {\n  auto l = [](int y) {\n" + body + "  };\n  return x;\n}\n"
            "struct S {\n  S() {\n" + body + "  }\n  ~S() {\n" + body + "  }\n"
            "  bool operator==(const S&) const {\n" + body + "  return true; }\n"
            "  operator bool() const {\n" + body + "  return true; }\n"
            "  int get() const;\n  S(const S&) = default;\n};\n"
            "int S::get() const {\n" + body + "  return 1;\n}\n")
    found, _ = _long(tmp_path, code)
    assert [name for _, name in found] == ["function 'Suite.Name'", "function 'parses input'", "function 'f'",
                                           "function 'S'", "function '~S'", "function 'operator=='",
                                           "function 'operator bool'", "function 'get'"]
    assert found[2][0] == 21  # the name line, not the template line


def test_the_functions_around_an_unread_part_are_measured(tmp_path, cpp_grammar):
    """Addendum 5 item 1 [F1]: a method without an error of a class the grammar cannot read is measured"""
    body = "".join(f"  x += {i};\n" for i in range(6))
    code = ("int first() {\n" + body + "  return 1;\n}\n#ifdef A\nvoid g() {\n#else\nvoid g(int) {\n#endif\n"
            "  x();\n}\nint second() {\n" + body + "  return 2;\n}\n")
    found, _ = _long(tmp_path, code)
    assert found == [(1, "function 'first'"), (17, "function 'second'")]


# ---------- section 5: duplicates ----------

def test_the_duplicates_section_covers_cpp():
    block = _config_section(5)
    assert ("(for Java, Kotlin, Rust, PHP, and C#, types as well; for Swift, types alone). For C++, types count as "
            "well. The name check compares names; the body check (`duplication.content`, below) compares normalised "
            "bodies.") in block
    bullet = _line(block, "- C++: the check compares types and functions")
    for phrase in ("by their namespace path and name (`app::Widget`), a class template with its number of template "
                   "parameters as well, so `Box<T>` and `Box<T, U>` are two names; two aliases of one name are "
                   "duplicates whatever they alias.",
                   "by their qualified name and their number of parameters (`app::parse/2`), so overloads with "
                   "different numbers of parameters are no duplicates, while two overloads with the same number are "
                   "reported (`duplication.ignore` leaves them out); an `extern \"C\"` function is compared by its "
                   "name alone, since C linkage ignores namespaces.",
                   "Functions with internal linkage (`static`, or in an anonymous namespace), `inline`, `constexpr`, "
                   "`consteval`, and template functions, declarations, and functions defined inside their class take "
                   "no part",
                   "an `&&` of negated conditions against the `||` of the same conditions (`!defined(A) && "
                   "!defined(B)` against `defined(A) || defined(B)`)",
                   "the negations and the `&&` and `||` pair count between any condition of one declaration and any "
                   "condition of the other, whatever conditions surround them, while the branches and the platforms "
                   "count where the outer conditions of the two are the same.",
                   "An include guard (`#ifndef X` followed by `#define X`) is no condition.",
                   "Entry points (`main`, `wmain`, `WinMain`, `wWinMain`, and `DllMain`), functions whose name a "
                   "function-like macro makes (section 3),",
                   "the files below a `benchmark`, `benchmarks`, `bench`, `examples`, `example`, `fuzz`, or `samples` "
                   "directory (each of them usually a program of its own)",
                   "`skip_common_names` skips no C++ name, and `duplication.ignore` matches a C++ name without its "
                   "namespace (`draw`, not `app::Widget::draw`), case-sensitively.",
                   "A group of k files declaring one name costs k tests of their `#if` conditions per checked file."):
        assert phrase in bullet, phrase
    assert set(CPP_UNTESTED_DIRS) == {"benchmark", "benchmarks", "bench", "examples", "example", "fuzz", "samples"}
    assert ("(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift), and between C++ files; the other files "
            "come from the scan results") in block
    assert ("and a Swift file with the other Swift files; the scan results hold the C++ files of a C++ project as "
            "well, and a C++ file is compared with the other C++ files.") in block
    assert ("for C++: none, since the namespace tells apart the names the other languages list here; for Swift: "
            "none, since functions are not compared |") in block
    assert "Works alongside `skip_common_names`; for C++, type names too, each matched without its namespace |" in block


MACRO_NAME = ("A function whose name a function-like macro makes (`void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int x) "
              "{ ... }`) is recorded under the macro text, `ABSL_INTERNAL_C_SYMBOL(AbslFoo)`: its name is not checked "
              "and it takes no part in duplicate detection (section 5), and its length is measured as any function's "
              "(section 4).")


def test_a_macro_made_name_is_stated_and_real(tmp_path, cpp_grammar):
    """N2 (round 2): the sentence of section 3, run against the naming check, the duplicates and the length check"""
    assert MACRO_NAME in _line(_config_section(3), "- C++ names are taken from the source")
    code = "void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int x) {\n" + "".join(f"  x += {i};\n" for i in range(6)) + "}\n"
    assert _names(code) == []
    found, _ = _long(tmp_path / "a", code)
    assert found == [(1, "function 'ABSL_INTERNAL_C_SYMBOL(AbslFoo)'")]
    assert _duplicates(tmp_path / "b", {"src/a.cpp": code, "src/b.cpp": code}) == {"src/a.cpp": [], "src/b.cpp": []}


def _duplicates(tmp_path, files, rules=NO_TESTS):
    root = _cpp_project(tmp_path, files, rules)
    guard = Headrace(str(root))
    return {path: sorted(v.message for v in guard.check_file(path).violations if v.type == "duplication")
            for path in files}


def test_the_duplicate_keys_are_real(tmp_path):
    found = _duplicates(tmp_path / "a", {
        "src/a.cpp": ("namespace app { struct Widget {}; using Flag = int; template <class T> struct Box {};\n"
                      "int parse(int a, int b) { return a; }\nint load(int a) { return a; }\n"
                      "static int hidden() { return 1; }\ninline int fast() { return 1; }\n"
                      "namespace { int anon() { return 1; } }\n"
                      "int main() { return 0; } }\nextern \"C\" int c_api() { return 0; }\n"),
        "src/b.cpp": ("namespace app { struct Widget {}; using Flag = long; template <class T, class U> struct Box {};\n"
                      "int parse(int a, int c) { return a; }\nint load(int a, int b) { return a; }\n"
                      "static int hidden() { return 1; }\ninline int fast() { return 1; }\n"
                      "namespace { int anon() { return 1; } }\n"
                      "int main() { return 0; } }\nnamespace other { extern \"C\" int c_api() { return 0; } }\n"),
        "src/c.cpp": "namespace lib { struct Widget {}; }\n",
        "samples/one/main.cpp": "int helper() { return 1; }\n", "samples/two/main.cpp": "int helper() { return 1; }\n"})
    assert found["src/a.cpp"] == [
        "class name 'Flag' is already defined in other files: src/b.cpp",
        "class name 'Widget' is already defined in other files: src/b.cpp",
        "function name 'c_api' is already defined in other files: src/b.cpp",
        "function name 'parse' is already defined in other files: src/b.cpp"]
    assert found["src/c.cpp"] == [] and found["samples/one/main.cpp"] == []
    found = _duplicates(tmp_path / "b", {"src/a.cpp": "namespace app { int parse(int a) { return a; } }\n",
                                         "src/b.cpp": "namespace app { int parse(int a) { return a; } }\n"},
                        "duplication:\n  ignore: [parse]\n" + NO_TESTS)
    assert found == {"src/a.cpp": [], "src/b.cpp": []}


def test_exclusive_conditions_are_no_duplicates(tmp_path):
    found = _duplicates(tmp_path / "gates", {
        "src/win.cpp": "#ifdef _WIN32\nstruct Socket {};\n#endif\n#if !defined(A) && !defined(B)\nstruct Fb {};\n#endif\n",
        "src/posix.cpp": "#if defined(__linux__) || defined(__APPLE__)\nstruct Socket {};\n#endif\n"
                         "#if defined(A) || defined(B)\nstruct Fb {};\n#endif\n",
        "src/w64.cpp": "#ifdef _WIN64\nstruct Socket {};\n#endif\n"})
    assert found["src/posix.cpp"] == []
    other = _duplicates(tmp_path / "else", {"src/a.cpp": "#ifdef X\nstruct A {};\n#endif\n",
                                            "src/b.cpp": "#ifdef X\n#else\nstruct A {};\n#endif\n"})
    assert other == {"src/a.cpp": [], "src/b.cpp": []}
    assert found["src/win.cpp"] == ["class name 'Socket' is already defined in other files: src/w64.cpp"]
    def stack(*conditions):
        return tuple((index + 1, 0, condition) for index, condition in enumerate(conditions))
    assert cpp_gates_exclusive(stack("defined(X)"), stack("!defined(X)"))
    assert not cpp_gates_exclusive(stack("defined(__ANDROID__)"), stack("defined(__linux__)"))
    assert not cpp_gates_exclusive(stack("A && B"), stack("A && C"))
    assert not cpp_gates_exclusive(stack("defined(_WIN32)"), stack("defined(_WIN64)"))


def test_the_negations_count_at_any_depth():
    """Addendum 6 item 7 [F1]: rule (b) between any frame of one stack and any frame of the other"""
    first = ((1, 0, "defined(A)"), (2, 0, "defined(X)"))
    second = ((5, 0, "defined(C)"), (6, 0, "!defined(X)"))
    assert cpp_gates_exclusive(first, second)


def test_an_include_guard_is_no_condition():
    """Addendum 6 item 7 [F1]: the guard leaves the gate stack"""
    symbols = cpp_symbols("#ifndef APP_H\n#define APP_H\n#ifdef _WIN32\nstruct S {};\n#endif\n#endif\n")
    assert [frame[2] for frame in symbols.types[0].gates] == ["defined(_WIN32)"]


@pytest.mark.parametrize("negated, plain", [("!A || B", "A || B"), ("!A > 1", "A > 1")])
def test_a_leading_negation_of_one_atom_is_no_negation_of_the_condition(negated, plain):
    """docs finding 4: CONFIG section 5 says `X` against `!X` excludes and other conditions are compared; C++
    precedence makes `!A || B` no negation of `A || B`, so the two are compared"""
    def gates(condition):
        return cpp_symbols(f"#if {condition}\nstruct S {{}};\n#endif\n").types[0].gates
    assert cpp_gates_exclusive(gates("!(A || B)"), gates("A || B"))
    assert not cpp_gates_exclusive(gates(negated), gates(plain))


# ---------- section 6: test files ----------

NO_TEST_NEEDED_PHRASES = (
    "a C++ part (`.ipp`, `.inl`, `.tpp`, `.tcc`, or a header whose stem ends in `-inl`), a C++ file "
    "whose stem is `main` or whose function bodies are all entry points (`main`, `wmain`, `WinMain`, "
    "`wWinMain`, and `DllMain`; a file that holds `main` and other function bodies needs a test)",
    "a C++ file that defines no function with a body (a header of declarations, such as `version.h` "
    "or `config.h`; `= default` is no body), except a header one of whose parts (`foo-inl.h` or "
    "`foo.ipp` beside `foo.h`) defines one, a C++ header with a source of its own (the source is "
    "checked in its place, see below), and the C++ files that are vendored (section 2) or lie below a "
    "`benchmark`, `benchmarks`, `bench`, `examples`, `example`, `fuzz`, or `samples` directory;")


TEST_CODE_PHRASES = (
    "A C++ file counts when it lies below a directory named `test`, `tests`, `testing`, `unittest`, "
    "`unittests`, or `gtest`, at any depth and without regard to case (Visual Studio's `Tests` and "
    "`UnitTests` included), or when its stem has the form of one of the C++ test names below "
    "(`foo_test`, `FooTest`, `foo_tests`, `FooTests`, `test_foo`, `foo_unittest`, `foo-test`, "
    "`unit-foo`, matched as written)",
    "or includes a test framework, a path starting with `gtest/`, `gmock/`, `catch2/`, `doctest/`, or "
    "`boost/test/`, or a header named `catch.hpp`, `catch_amalgamated.hpp`, `doctest.h`, or `gtest.h`.",
    "The files below a `benchmark`, `benchmarks`, `bench`, `examples`, `example`, `fuzz`, or `samples` "
    "directory are no test code. One predicate decides what is test code for the test-file check, "
    "naming (section 3), duplicate detection (section 5), and include resolution (section 2).")


TEST_NAME_PHRASES = (
    "each with any C++ source extension (`.cpp`, `.cc`, `.cxx`, `.c++`, `.cp`), so `widget.h` is "
    "tested by `widget_test.cc` or `widget_test.cpp`, next to the file, in any test location, or next "
    "to the file's pair.",
    "else at the header's path with its nearest `include` directory replaced by `src`, `source`, or "
    "`lib` (tried in that order), and when that fails with the directory after `include` dropped too "
    "(`include/fmt/format.h` pairs with `src/format.cc`), else the one source of that stem below a "
    "`src`, `source`, or `lib` directory at the project root; several candidates at a step give no "
    "pair.",
    "Of a pair, the check flags the source and never the header, a header without a source of its own "
    "(header-only code) is flagged itself, and a part is never flagged: its base header counts as "
    "defining a function when the part does (`foo-inl.h` lends its bodies to `foo.h`).",
    "on open-source repositories the check reported 155 of the 578 main files of abseil-cpp, 1 of 20 "
    "of fmt, 59 of 120 of spdlog, 52 of 442 of nlohmann/json, 45 of 72 of Stockfish, and 6 of 92 of "
    "Detours, so a project names its own conventions with `test_presence.patterns` or leaves files out "
    "with `exemptions` (section 10).")


def test_the_test_file_section_covers_cpp():
    block = _config_section(6)
    assert ("For C++, the sources (`.cpp`, `.cc`, `.cxx`, `.c++`, `.cp`), the headers (`.hpp`, `.hh`, `.hxx`, "
            "`.h++`, `.h`), and the module units (`.cppm`, `.ixx`) are checked, and the parts (`.ipp`, `.inl`, "
            "`.tpp`, `.tcc`) need no test of their own.") in block
    assert CPP_SOURCE_SUFFIXES == (".cpp", ".cc", ".cxx", ".c++", ".cp")
    assert CPP_HEADER_SUFFIXES == (".hpp", ".hh", ".hxx", ".h++", ".h")
    assert CPP_PART_SUFFIXES == (".ipp", ".inl", ".tpp", ".tcc") and CPP_MODULE_SUFFIXES == (".cppm", ".ixx")
    needs_no_test = _line(block, "- **Files that do not require tests**:")
    for phrase in NO_TEST_NEEDED_PHRASES:
        assert phrase in needs_no_test, phrase
    counts = _line(block, "- **What counts as a test file**:")
    for phrase in TEST_CODE_PHRASES:
        assert phrase in counts, phrase
    assert CPP_TEST_DIRS == {"test", "tests", "testing", "unittest", "unittests", "gtest"}
    assert CPP_TEST_INCLUDE_PREFIXES == ("gtest/", "gmock/", "catch2/", "doctest/", "boost/test/")
    assert CPP_TEST_INCLUDE_NAMES == {"catch.hpp", "catch_amalgamated.hpp", "doctest.h", "gtest.h"}
    for path in ("UnitTests/a.cpp", "x/Tests/a.cpp", "gtest/a.cc", "foo_test.cc", "FooTest.cpp", "foo_tests.cc",
                 "FooTests.cc", "test_foo.cc", "foo_unittest.cc", "foo-test.cc", "unit-foo.cpp"):
        assert is_cpp_test_path(path), path
    for path in ("footest.cc", "Unit-foo.cpp", "samples/a_x.cpp", "src/foo.cc", "testdata/a.cpp"):
        assert not is_cpp_test_path(path), path
    item = _line(block, "  - C++: `<stem>_test`")
    for phrase in TEST_NAME_PHRASES:
        assert phrase in item, phrase
    assert [name.format(stem="<stem>", ext="") for name in CPP_TEST_NAMES] == [
        "<stem>_test", "<stem>Test", "<stem>_tests", "<stem>Tests", "test_<stem>", "<stem>_unittest", "<stem>-test",
        "unit-<stem>"]
    assert ("For a C++ file, it names `tests/<stem>_test<ext>`, where `<ext>` is the source extension most of the "
            "project's C++ sources have (`.cpp` when none leads), for a header as well, for example "
            "`tests/widget_test.cc` for `widget.h` in a project of `.cc` sources, and, in place of `<stem>_test`, the "
            "test-name form the most of the project's C++ test files have (`<stem>Test`, `test_<stem>`, or another "
            "of the names above; `<stem>_test` when none leads), for example `tests/test_widget.cpp` in a project "
            "whose tests are named `test_<stem>.cpp`.") in block


def _flagged(tmp_path, files):
    root = _write(tmp_path, {"CMakeLists.txt": "project(app CXX)\n", **files})
    guard = Headrace(str(root))
    return {path: [v.suggestion for v in guard.check_file(path).violations if v.type == "test_presence"]
            for path in files if not path.startswith(".")}


def test_the_test_file_rules_are_real(tmp_path):
    found = _flagged(tmp_path / "a", {
        "include/fmt/format.h": "int format(int x);\n", "src/format.cc": "int format(int x) { return x; }\n",
        "include/fmt/only.h": "inline int only() { return 1; }\n",
        "src/decl.h": "int declared();\nstruct S { S() = default; };\n",
        "src/base.h": "int base();\n", "src/base-inl.h": "inline int base() { return 1; }\n",
        "src/part.ipp": "int p() { return 1; }\n",
        "src/main.cc": "int helper() { return 1; }\n",
        "src/app.cc": "int main() { return 0; }\n",
        "src/tool.cc": "int main() { return 0; }\nint helper2() { return 1; }\n",
        "samples/s.cc": "int s() { return 1; }\n", "third_party/v.cc": "int v() { return 1; }\n",
        "src/has_macro.cc": "TEST(A, B) {}\n", "src/uses.cc": "#include <catch2/catch_all.hpp>\nint u() { return 1; }\n",
        "src/x.cc": "int x() { return 1; }\n", "src/y.cc": "int y() { return 1; }\n"})
    assert found["src/format.cc"] == ["consider adding a test file (for example tests/format_test.cc), or name the project's test files in test_presence.patterns"]
    assert found["include/fmt/format.h"] == []
    assert found["include/fmt/only.h"] == ["consider adding a test file (for example tests/only_test.cc), or name the project's test files in test_presence.patterns"]
    assert found["src/base.h"] == ["consider adding a test file (for example tests/base_test.cc), or name the project's test files in test_presence.patterns"]
    for path in ("src/decl.h", "src/base-inl.h", "src/part.ipp", "src/main.cc", "src/app.cc", "samples/s.cc",
                 "third_party/v.cc", "src/has_macro.cc", "src/uses.cc"):
        assert found[path] == [], path
    assert found["src/tool.cc"] != []
    # A test next to the pair counts; the Test form when it leads; .cpp when no extension leads
    found = _flagged(tmp_path / "b", {"include/w/widget.h": "int w();\n", "src/widget.cpp": "int w() { return 1; }\n",
                                      "include/w/widget_test.cc": "", "src/other.cc": "int o() { return 1; }\n",
                                      "tests/FooTest.cpp": "", "tests/BarTest.cpp": "", "tests/QuxTest.cpp": "",
                                      "tests/baz_test.cpp": ""})
    assert found["src/widget.cpp"] == []
    assert found["src/other.cc"] == ["consider adding a test file (for example tests/otherTest.cpp), or name the project's test files in test_presence.patterns"]
    # The test_<stem> form when it leads (follow-up item 29: spdlog)
    found = _flagged(tmp_path / "c", {"include/w/widget.h": "int w();\n", "src/widget.cpp": "int w() { return 1; }\n",
                                      "tests/test_x.cpp": "", "tests/test_y.cpp": "", "tests/z_test.cpp": ""})
    assert found["src/widget.cpp"] == ["consider adding a test file (for example tests/test_widget.cpp), or name the project's test files in test_presence.patterns"]
