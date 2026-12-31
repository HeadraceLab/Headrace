"""The "Features" table of GUIDE.md describes the C++ support the way the code behaves: the layer, naming, duplicate,
test-file, pattern, cycle and skipped-check cells, the directory mode and `HEADRACE_LANGUAGE` (split out of
tests/test_cpp_docs.py, whose module docstring describes the whole guard)."""
from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.naming import NamingChecker
from headrace.cpp_symbols import CPP_TEST_DIRS, CPP_UNTESTED_DIRS
from _cpp_docs import NO_TESTS, OUTSIDE_NOTE, README, _cpp_project, _kinds, _messages, _names, _write
from test_cpp_docs import _feature_row, _line


# ---------- Features ----------

def test_the_layer_row_gives_the_cpp_package_names(tmp_path):
    layers = _feature_row("Layer dependencies")[1]
    assert ("to the files that declare the types, and by the first `/` component of an include's path in C++, or a "
            "bare header's name without its extension, for example `boost` for `<boost/asio.hpp>` or `windows` for "
            "`<windows.h>`, where the include roots map each `#include` to the scanned file it names (see section 2 "
            "of [CONFIG.md](../CONFIG.md))") in layers
    root = _cpp_project(tmp_path, {"src/a.cpp": "#include <boost/asio.hpp>\n#include <windows.h>\n#include <boostx.h>\n"},
                        "forbidden_packages: [boost, windows]\n" + NO_TESTS)
    assert _messages(Headrace(str(root)), "src/a.cpp", "dependency") == [
        (1, "no file may import the package 'boost' (imported as '<boost/asio.hpp>')"),
        (2, "no file may import the package 'windows' (imported as '<windows.h>')")]


def test_the_naming_row_gives_the_cpp_defaults():
    defaults = NamingChecker.LANGUAGE_DEFAULTS["cpp"]
    assert defaults == {"files": None, "classes": "PascalCase", "functions": "camelCase|snake_case",
                        "constants": "kPascalCase|UPPER_SNAKE_CASE|PascalCase", "macros": "UPPER_SNAKE_CASE",
                        "namespaces": "snake_case"}
    row = _feature_row("Naming")[1]
    assert ("or a `// swift-format-ignore` comment exempts a name; for C++, type names (classes, structs, unions, "
            "enums, type aliases, and concepts) in `PascalCase`, function and method names in `camelCase` or "
            "`snake_case`, constants (`constexpr` and `const` variables at namespace and class scope, and "
            "enumerators) in `kPascalCase`, `UPPER_SNAKE_CASE`, or `PascalCase`, macros in `UPPER_SNAKE_CASE`, and "
            "namespaces in `snake_case` by default, with file names checked only when configured and `headrace init` "
            "writing the styles the project's own code uses, and a `// NOLINT` comment with no list or one for "
            "`readability-identifier-naming` exempts a name (see section 3 of [CONFIG.md](../CONFIG.md))") in row
    assert _names("class bad_t {};\nusing bad_alias = int;\nvoid Bad_F();\nconstexpr int maxSize = 1;\n"
                  "enum E { lower_value };\n#define badMacro 1\nnamespace BadNs { }\n"
                  "class Good {};\nvoid good_f();\nvoid goodF();\nconstexpr int kMax = 1;\nconstexpr int MAX_X = 1;\n"
                  "#define GOOD_MACRO 1\nnamespace good_ns { }\n", "src/lower-case-file.cc") == [
        (1, "class name 'bad_t'"), (2, "type name 'bad_alias'"), (3, "function name 'Bad_F'"),
        (4, "constant name 'maxSize'"), (5, "constant name 'lower_value'"), (6, "macro name 'badMacro'"),
        (7, "namespace name 'BadNs'")]
    # Wrong variant: C++ functions in PascalCase
    assert "for C++, type names (classes, structs, unions, enums, type aliases, and concepts) in `PascalCase`, " \
           "function and method names in `PascalCase`" not in row


def test_the_duplicate_row_gives_the_cpp_rule(tmp_path):
    row = _feature_row("Duplicate detection")[1]
    assert ("and Swift has no common names. In C++, the check compares types (classes, structs, unions, enums, type "
            "aliases, and concepts) by their qualified names (`app::Widget`), a class template with its number of "
            "template parameters, and the free functions and the methods defined outside their class that have a "
            "body by their qualified name and number of parameters (`app::parse/2`), case-sensitively; two "
            "declarations whose `#if` conditions exclude each other (the branches of one directive, `X` against "
            "`!X`, `defined(X)` against `!defined(X)`, or two platforms such as `_WIN32` and `__linux__`) are no "
            "duplicates; `static` functions and those in an anonymous namespace, `inline`, `constexpr`, and "
            "template functions, declarations, functions defined inside their class, nested types, "
            "specializations, the entry points (`main`, `DllMain`, and the like), parts, generated and vendored "
            "files, test code, and the files below a `benchmark`, `examples`, or `samples` directory (and the "
            "like) do not participate, and C++ has no common names.") in row
    assert {"benchmark", "examples", "samples"} <= set(CPP_UNTESTED_DIRS)
    root = _cpp_project(tmp_path, {
        "src/a.cpp": ("namespace app { struct Widget {}; template <class T> struct Box {};\n"
                      "int parse(int a, int b) { return a; }\nint load(int a) { return a; }\n"
                      "static int hidden() { return 1; }\ninline int fast() { return 1; }\n"
                      "namespace { int anon() { return 1; } }\nstruct InA { void m() {} };\n"
                      "void Widget2::draw() {}\nint main() { return 0; } }\n"
                      "#ifdef _WIN32\nstruct Socket {};\n#endif\n"),
        "src/b.cpp": ("namespace app { struct Widget {}; template <class T, class U> struct Box {};\n"
                      "int parse(int a, int c) { return a; }\nint load(int a, int b) { return a; }\n"
                      "static int hidden() { return 1; }\ninline int fast() { return 1; }\n"
                      "namespace { int anon() { return 1; } }\nstruct InB { void m() {} };\n"
                      "void Widget2::draw() {}\nint main() { return 0; } }\n"
                      "#ifdef __linux__\nstruct Socket {};\n#endif\n"),
        "third_party/c.cpp": "namespace app { struct Widget {}; }\n",
        "tests/d_test.cpp": "namespace app { struct Widget {}; }\n",
        "samples/one.cpp": "int helper() { return 1; }\n", "samples/two.cpp": "int helper() { return 1; }\n"})
    guard = Headrace(str(root))
    assert sorted(m for _, m in _messages(guard, "src/a.cpp", "duplication")) == [
        "class name 'Widget' is already defined in other files: src/b.cpp",
        "function name 'draw' is already defined in other files: src/b.cpp",
        "function name 'parse' is already defined in other files: src/b.cpp"]
    assert _messages(guard, "samples/one.cpp", "duplication") == []


def test_the_test_file_row_gives_the_cpp_rule(tmp_path):
    row = _feature_row("Test-file check")[1]
    assert ("and the files of benchmark packages need no test; for C++, the default test names are `<stem>_test`, "
            "`<stem>Test`, `<stem>_tests`, `<stem>Tests`, `test_<stem>`, `<stem>_unittest`, `<stem>-test`, and "
            "`unit-<stem>` with any C++ source extension, next to the source, in any test location (below a "
            "directory named `test`, `tests`, `testing`, `unittest`, `unittests`, or `gtest`, in any case), or next "
            "to the file's pair; of a header and the source of its stem, the source is checked, a header without a "
            "source of its own is checked itself, and a part never is; and a file without a function body, a file "
            "named `main` or whose function bodies are all entry points, and the files below a `benchmark`, "
            "`benchmarks`, `bench`, `examples`, `example`, `fuzz`, or `samples` directory need no test (see section "
            "6 of [CONFIG.md](../CONFIG.md))") in row
    assert set(CPP_TEST_DIRS) == {"test", "tests", "testing", "unittest", "unittests", "gtest"}
    assert set(CPP_UNTESTED_DIRS) == {"benchmark", "benchmarks", "bench", "examples", "example", "fuzz", "samples"}
    assert is_test_path("UnitTests/a.cpp") and is_test_path("src/widget_unittest.cc")
    root = _write(tmp_path, {"CMakeLists.txt": "",
                             "include/w/widget.h": "int w();\n", "src/widget.cpp": "int w() { return 1; }\n",
                             "include/w/only.h": "inline int only() { return 1; }\n",
                             "src/decl.h": "int declared();\n", "src/part.ipp": "int p() { return 1; }\n",
                             "src/main.cc": "int helper() { return 1; }\n", "src/app.cc": "int main() { return 0; }\n",
                             "fuzz/f.cc": "int f() { return 1; }\n", "src/tested.cc": "int t() { return 1; }\n",
                             "tests/tested_test.cc": ""})
    guard = Headrace(str(root))
    flagged = {path for path in ("include/w/widget.h", "src/widget.cpp", "include/w/only.h", "src/decl.h",
                                 "src/part.ipp", "src/main.cc", "src/app.cc", "fuzz/f.cc", "src/tested.cc")
               if _messages(guard, path, "test_presence")}
    assert flagged == {"src/widget.cpp", "include/w/only.h"}


def test_the_pattern_row_gives_the_cpp_calls(tmp_path):
    row = _feature_row("Forbidden patterns")[1]
    assert ("and of the own modules it imports; in C++ `system(`, `popen(`, `ShellExecute(`, an `exec` call that runs "
            "a shell with `-c`, and `CreateProcess(` with `cmd.exe` or `/c`, `dlopen(` and `LoadLibrary(`, `dlsym(` "
            "and `GetProcAddress(` whose symbol is not a string literal, `sqlite3_exec(`, `mysql_query(`, `PQexec(`, "
            "and the like with a statement built from values, `gets(`, `strcpy(`, `strcat(`, `sprintf(`, and a "
            "`scanf(` whose `%s` has no field width, and the `printf` family with a format that is not literal, each "
            "called bare or qualified by `std::` or `::`, while a bare call of a function the project defines at "
            "global scope or with C linkage is not reported; `custom` adds") in row
    assert _kinds('void f(char* s, const char* m) { std::system(m); ::popen(m, "r"); mysql_query(c, '
                  '(std::string("x") + m).c_str()); strcat(s, m); scanf("%s", s); fprintf(stderr, m); obj.system(m); '
                  'scanf("%20s", s); }\n') == ["shell command", "shell command", "sql with built text",
                                               "unbounded write", "unbounded write", "format string from values"]
    root = _cpp_project(tmp_path, {"src/own.cpp": "int system(const char* c) { return 0; }\n",
                                   "src/use.cpp": "void f(const char* c) { system(c); std::system(c); }\n"},
                        "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS)
    assert [m for _, m in _messages(Headrace(str(root)), "src/use.cpp", "pattern")] == [
        "forbidden pattern 'shell command': dangerous call"]


def test_the_cycle_row_gives_the_gate_rule(tmp_path):
    cycles = _feature_row("Circular dependencies")[1]
    assert ("so most files of a module usually form one cycle; in C++, two headers that include each other form a "
            "cycle, and so does a part (`-inl.h`, `.ipp`) that includes its own header back, unless the two includes "
            "stand under `#if` conditions that exclude each other (spdlog's `#ifdef SPDLOG_HEADER_ONLY` against "
            "`#ifndef SPDLOG_HEADER_ONLY`)") in cycles
    from headrace.dep_graph import build_dep_graph
    header, part = "include/app/logger.h", "include/app/logger-inl.h"
    gated = {header: ('#pragma once\nclass logger { void log(); };\n#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n'
                      '#endif\n'),
             part: "#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\ninline void logger::log() {}\n"}
    plain = {header: '#pragma once\n#include "logger-inl.h"\n', part: "#pragma once\n#include <app/logger.h>\n",
             "include/app/a.h": '#include "b.h"\n', "include/app/b.h": '#include "a.h"\n'}
    for name, files, expected in (("gated", gated, 0), ("plain", plain, 2)):
        root = _cpp_project(tmp_path / name, {"src/main.cpp": "#include <app/logger.h>\n", **files})
        guard = Headrace(str(root))
        assert len(build_dep_graph(str(root), project_map=guard.project_map, gitignore=None).to_json()["cycles"]) == expected, name


def test_the_skipped_row_names_the_cpp_notes():
    skipped = _feature_row("Skipped checks")[1]
    assert ("set --language swift to check Swift files)`, a C++ file other than a `.h` header or a part, in a "
            "project whose language is not `cpp`, lists `all checks (the project language is <language>; set "
            "--language cpp to check C++ files)`") in skipped
    assert "a generated Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, or R file" in skipped
    from headrace.core import CPP_FILE_OUTSIDE_CPP_PROJECT
    assert CPP_FILE_OUTSIDE_CPP_PROJECT.format(language="<language>") == OUTSIDE_NOTE


def test_the_directory_mode_and_the_language_variable_name_cpp_files(tmp_path, capsys):
    assert ("in a C# project the `.cs` files, in a Swift project the `.swift` files (`check` lists the package "
            "manifests with their note alone, and `report` leaves them out), and in a C++ project the C++ files, "
            "headers and parts included;") in _line(README, "For a directory, `check` and `report` check")
    assert ("the `.cs` files when it is `csharp`, the `.swift` files when it is `swift`, and the C++ files, headers "
            "and parts included, when it is `cpp`") in _line(README, "| `HEADRACE_LANGUAGE` |")
    from unittest.mock import patch
    from headrace.cli import main
    root = _cpp_project(tmp_path / "dir", {"src/a.cpp": "void Bad_Name() {}\n", "src/a.h": "void Bad_Header();\n",
                                           "src/p.ipp": ""})
    with patch("sys.argv", ["headrace", "report", str(root)]):
        main()
    assert "- **Files**: 3\n" in capsys.readouterr().out
    with patch("sys.argv", ["headrace", "check", str(root)]):
        main()
    out = capsys.readouterr().out
    assert "(src/a.cpp:1) function name 'Bad_Name'" in out and "(src/a.h:1) function name 'Bad_Header'" in out
    python = _write(tmp_path / "py", {"pyproject.toml": "\n", "ext/a.cpp": "void f() {}\n", "ext/a.h": "",
                                      "m.py": "x = 1\n"})
    assert Headrace(str(python), language="cpp").project_map["languages"] == {"cpp": 2, "python": 1}
    assert Headrace(str(python)).project_map["languages"] == {"python": 1}
