"""The shared header of the C++ function-length tests: the samples, the expected records, the fake parsers
and the helpers that tests/test_cpp_sizes.py and tests/test_cpp_sizes_check.py use (split out of
tests/test_cpp_sizes.py; the grammar fixture stays defined in each test file)."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner

INSTALL_NOTE = ("function length for C++ "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for C++ (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
LOAD_FAILED_NOTE = ("function length for C++ (the tree-sitter extra is installed, but its C++ grammar could not be "
                    "loaded: tree-sitter 0.25 or newer is required)")
UNREADABLE_NOTES = {1: "function length for C++ (tree-sitter could not read 1 function of this file)",
                    2: "function length for C++ (tree-sitter could not read 2 functions of this file)"}
CPP_FILE = "src/widget.cc"

SOURCE = (
    "#include <string>\n"                                           # 1
    "\n"                                                            # 2
    "namespace ns {\n"                                              # 3
    "\n"                                                            # 4
    "int free_function(int x) {\n"                                  # 5
    "  return x;\n"                                                 # 6
    "}\n"                                                           # 7
    "\n"                                                            # 8
    "template <typename T>\n"                                       # 9
    "T templated(T value) {\n"                                      # 10
    "  return value;\n"                                             # 11
    "}\n"                                                           # 12
    "\n"                                                            # 13
    "[[nodiscard]]\n"                                               # 14
    "static int attributed() {\n"                                   # 15
    "  return 1;\n"                                                 # 16
    "}\n"                                                           # 17
    "\n"                                                            # 18
    "class Widget {\n"                                              # 19
    " public:\n"                                                    # 20
    "  Widget(int x) : x_(x) {\n"                                   # 21
    "  }\n"                                                         # 22
    "  ~Widget() {\n"                                               # 23
    "  }\n"                                                         # 24
    "  bool operator == (const Widget& other) const {\n"            # 25
    "    return x_ == other.x_;\n"                                  # 26
    "  }\n"                                                         # 27
    "  operator const char * () const {\n"                          # 28
    "    return nullptr;\n"                                         # 29
    "  }\n"                                                         # 30
    "  int get() const;\n"                                          # 31
    "  Widget(const Widget&) = default;\n"                          # 32
    "  friend bool operator!=(const Widget& a, const Widget& b) {\n"  # 33
    "    return !(a == b);\n"                                       # 34
    "  }\n"                                                         # 35
    " private:\n"                                                   # 36
    "  int x_;\n"                                                   # 37
    "};\n"                                                          # 38
    "\n"                                                            # 39
    "int Widget::get() const {\n"                                   # 40
    "  auto f = [](int y) { return y; };\n"                         # 41
    "  struct Local { void m() {} };\n"                             # 42
    "  return f(x_);\n"                                             # 43
    "}\n"                                                           # 44
    "\n"                                                            # 45
    "Widget::Widget(const char* s) try : x_(0) {\n"                 # 46
    "} catch (...) {\n"                                             # 47
    "}\n"                                                           # 48
    "\n"                                                            # 49
    "}  // namespace ns\n"                                          # 50
)
RECORDS = [("free_function", 5, 3), ("templated", 10, 3), ("attributed", 15, 3), ("Widget", 21, 2),
           ("~Widget", 23, 2), ("operator==", 25, 3), ("operator const char *", 28, 3), ("operator!=", 33, 3),
           ("get", 40, 5), ("Widget", 46, 3)]
DECLARED = [(name, line) for name, line, _ in RECORDS]
FUNCTIONS = ["free_function", "templated", "attributed", "Widget", "~Widget", "operator==", "operator const char *",
             "get", "Widget", "operator!=", "get", "Widget"]
MEASURED = {"free_function": 3, "templated": 3, "attributed": 3, "Widget": 3, "~Widget": 2, "operator==": 3,
            "operator const char *": 3, "operator!=": 3, "get": 5}
UNMEASURED = {name: 0 for name in MEASURED}

# Macro words the grammar cannot read (design 2.10, R3, R4): an export macro before the type, a namespace macro on a
# line of its own, Win32 calling conventions and SAL annotations
MACROS = (
    "ABSL_NAMESPACE_BEGIN\n"                                        # 1
    "FMT_CONSTEXPR int constexpr_f(int x) {\n"                      # 2
    "  return x * 2;\n"                                             # 3
    "}\n"                                                           # 4
    "DWORD WINAPI ThreadProc(_In_ LPVOID param) {\n"                # 5
    "  return 0;\n"                                                 # 6
    "}\n"                                                           # 7
    "BOOL CALLBACK Enum(_Outptr_result_maybenull_ LPCSTR *ppsz, _In_opt_ PVOID ctx) {\n"  # 8
    "  int x = MAX_SIZE * 2;\n"                                     # 9
    "  return x;\n"                                                 # 10
    "}\n"                                                           # 11
    "ABSL_NAMESPACE_END\n"                                          # 12
)
MACRO_RECORDS = [("constexpr_f", 2, 3), ("ThreadProc", 5, 3), ("Enum", 8, 4)]

# Test heads (design 2.2, 2.10, R2, R38, Addendum 3 item 1): each head is measured as one function under the name the
# recognizer gives it; a section inside a test body counts toward the test; BENCHMARK(x)->Arg(1); and the heads inside
# #if 0 and a #define are no functions
TESTS = (
    "TEST(Suite, Name) {\n"                                         # 1
    "  EXPECT_EQ(1, 1);\n"                                          # 2
    "}\n"                                                           # 3
    "TEST_F(\n"                                                     # 4
    "    Fixture,\n"                                                # 5
    "    LongName) {\n"                                             # 6
    "  EXPECT_TRUE(true);\n"                                        # 7
    "}\n"                                                           # 8
    "TEST_CASE(\"vectors can be sized\", \"[vector]\") {\n"         # 9
    "  SECTION(\"resizing bigger\") {\n"                            # 10
    "    REQUIRE(1 == 1);\n"                                        # 11
    "  }\n"                                                         # 12
    "  SECTION(\"résumé\") {\n"                                     # 13
    "  }\n"                                                         # 14
    "}\n"                                                           # 15
    "BENCHMARK(BM_Run)->Arg(1);\n"                                  # 16
    "#if 0\n"                                                       # 17
    "TEST(Dead, Code) {\n"                                          # 18
    "}\n"                                                           # 19
    "#endif\n"                                                      # 20
    "#define MAKE_TEST(n) TEST(Made, n) { }\n"                      # 21
    "TEST_CASE() {\n"                                               # 22
    "}\n"                                                           # 23
    "void helper() {\n"                                             # 24
    "}\n"                                                           # 25
)
TEST_LENGTHS = {"Suite.Name": 3, "Fixture.LongName": 5, "vectors can be sized": 7, "TEST_CASE": 2, "helper": 2}

# An error spread over two lines of bad: the function gets no record, the functions around it keep theirs
TWO_ERROR_LINES = (
    "void good() {\n"                                               # 1
    "  return;\n"                                                   # 2
    "}\n"                                                           # 3
    "void bad() {\n"                                                # 4
    "  int a = ) ;\n"                                               # 5
    "  int b = ) ;\n"                                               # 6
    "}\n"                                                           # 7
    "void after() {\n"                                              # 8
    "  return;\n"                                                   # 9
    "}\n"                                                           # 10
)
# An error confined to one line of a long function
ONE_LINE_ERROR = "void big() {\n" + "  x += 1;\n" * 28 + "  int a = ) ;\n" + "  x += 1;\n" * 28 + "}\n"

# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


class _NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False

    def grammar_installed(self, file_path):
        return False

    def load_failure(self, file_path):
        return None

    def parse_file(self, file_path, content):
        raise AssertionError("tree-sitter is not installed")


class _GrammarRefused(_NoTreeSitter):
    """Stands in for a parser whose tree-sitter refuses the C++ grammar for its language version"""

    def load_failure(self, file_path):
        return "tree-sitter 0.25 or newer is required" if file_path.endswith(".cc") else None


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "CMakeLists.txt").write_text("project(app CXX)\n", encoding="utf-8")
    # A CMakeLists.txt marks a C++ project with a C++ source below it
    (root / "src").mkdir()
    (root / "src" / "main.cc").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        # Only a file whose mtime lies well in the past is reused from the scan caches
        os.utime(path, (past, past))
    return root


def _entry(project_map, path):
    return next(entry for entry in project_map["files"] if entry["path"] == path)


def _func(name, lines, head="void"):
    """A C++ function of the given number of lines, from the line of its name to the closing brace"""
    return f"{head} {name}() {{\n" + "  x += 1;\n" * (lines - 2) + "}\n"


def _sizes(result):
    return [(v.line, v.message, v.severity) for v in result.violations
            if v.type == "size" and v.message.startswith("function ")]


def _checks(guard, rel, code):
    path = guard.project_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    return guard.check_file(rel), guard.check_new_code(rel, code)


def _guard(tmp_path, rules=RULES):
    return Headrace(str(_project(tmp_path, {}, rules=rules)))


def _parse(code, path="a.cc"):
    return tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)


def _records(code, path="a.cc"):
    return [(f["name"], f["line"], f["length"]) for f in _parse(code, path).functions]


def _regex(code):
    from headrace.cpp_symbols import cpp_symbols
    return [(f.macro or f.name, f.line) for f in cpp_symbols(code).functions if f.has_body and f.kind != "section"]


def _scan(tmp_path, files):
    root = _project(tmp_path, files)
    return ProjectScanner(root, "cpp", gitignore=None).scan()
