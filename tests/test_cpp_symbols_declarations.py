"""The C++ recognizer (cpp_symbols): heads, blocks, constants, includes, directives and module units,
tests and sections, suppressions, test code and duplicates (split out of tests/test_cpp_symbols.py,
whose docstring describes the rules)."""
import pytest

from headrace.cpp_symbols import (cpp_constant_entry, cpp_symbols, is_cpp_test_file, is_cpp_test_path,
                                takes_part_in_duplicates)

from _cpp_symbols import _functions, _names, _types, AFTER


# ---------- heads (R5, R10, R11) ----------

@pytest.mark.parametrize("code,expected", [
    ("int f(int a, int b) { return a + b; }", [("f", "function")]),
    ("bool operator==(const A& a, const A& b);", [("operator==", "operator")]),
    ("bool operator<(const A& a, const A& b) { return true; }", [("operator<", "operator")]),
    ("std::ostream& operator<<(std::ostream& os, const A& a) { return os; }", [("operator<<", "operator")]),
    ("struct F { int operator()(int x) const { return x; } };", [("operator()", "operator")]),
    ("struct F { int& operator[](int i); };", [("operator[]", "operator")]),
    ("auto operator<=>(const A&, const A&) = default;", [("operator<=>", "operator")]),
    ("long double operator\"\"_km(long double x) { return x; }", [('operator""_km', "operator")]),
    ("void* operator new(std::size_t n);", [("operator new", "operator")]),
    ("struct B { explicit operator bool() const { return true; } };", [("operator bool", "conversion")]),
    ("decltype(auto) f() { return 1; }", [("f", "function")]),
    ("std::function<void()> f() { return {}; }", [("f", "function")]),
    ("auto f(int a) -> decltype(a + 1) { return a; }", [("f", "function")]),
    ("auto f() -> std::pair<int, int> { return {}; }", [("f", "function")]),
    ("int f(std::function<int()> g = [] { return 1; }) { return 0; }", [("f", "function")]),
    ("Foo f(Bar b = {1, 2}) { return {}; }", [("f", "function")]),
    ("void f() try { g(); } catch (...) { }", [("f", "function")]),
    ("A::A(int x) try : y(x) { } catch (...) { }", [("A", "constructor")]),
    ("template <> void f<int>(int) {}", [("f", "function")]),
    ("template <typename T> requires Small<T> && Fast<T> void f(T t) {}", [("f", "function")]),
    ("SPDLOG_INLINE void logger::log() {}", [("log", "method")]),
    ("FMT_CONSTEXPR int f() { return 1; }", [("f", "function")]),
    ("DWORD WINAPI f(LPVOID p) { return 0; }", [("f", "function")]),
    ("JSON_HEDLEY_DEPRECATED_FOR(3.11.0, other)\nvoid old_one();", [("old_one", "function")]),
    ("JSON_HEDLEY_NON_NULL(1)\nJSON_HEDLEY_RETURNS_NON_NULL\ninline char* append_exponent(char* b, int e) "
     "{ return b; }", [("append_exponent", "function")]),
    ("GTEST_DISABLE_MSC_WARNINGS_PUSH_(4251 \\\n/* x */)\nnamespace testing { void t(); }", [("t", "function")]),
    ("int proto(int, int);", [("proto", "function")]),
    ("Foo vexing(1, 2);", []),
    ("Foo vexing(x, \"y\");", []),
    ("int (*fp)(int);", []),
    ("std::function<void()> cb = [] {};", []),
    ("MOCK_METHOD(int, Foo, (), (override));", []),
    ("DECLARE(x);", []),
    ("UNKNOWN_MACRO(x) { int inside() { return 1; } }", []),
    ("static_assert(sizeof(int) == 4, \"x\");", []),
    ("using namespace std;", []),
    ("struct D : B { using B::f; };", []),
])
def test_heads(code, expected):
    """Mutants: <> counted inside (...) (std::function<void()>), the first { as the body (default arguments, the
    initializer list), operator tokens read after the <> count (operator<), MACRO(...) taken for the parameter list,
    the vexing-parse test dropped (Foo vexing(1, 2);) each fail a line"""
    assert _functions(code + AFTER) == expected + [("after", "function")]


def test_the_name_line_and_out_of_line_members():
    """R23: a qualified declarator is out_of_line with the class as container"""
    code = "namespace ns {\nclass W {\n public:\n  W();\n  ~W();\n  void m();\n};\nW::W() {}\nW::~W() {}\n" \
           "template <typename T>\nvoid\nW::m() {}\n}\n"
    functions = cpp_symbols(code).functions
    assert [(f.name, f.kind, f.line, f.out_of_line, f.container) for f in functions] == [
        ("W", "constructor", 4, False, "ns::W"), ("~W", "destructor", 5, False, "ns::W"),
        ("m", "method", 6, False, "ns::W"), ("W", "constructor", 8, True, "ns::W"),
        ("~W", "destructor", 9, True, "ns::W"), ("m", "method", 12, True, "ns::W")]
    assert functions[-1].qualified == "ns::W::m" and functions[-1].template == 1


@pytest.mark.parametrize("code,expected", [
    ("class FMT_API Foo { };", [("Foo", "class")]),
    ("struct ABC final { };", [("ABC", "struct")]),
    ("struct ABC { };", [("ABC", "struct")]),
    ("class alignas(16) V { };", [("V", "class")]),
    ("union U { int a; };", [("U", "union")]),
    ("enum class E : int { kA };", [("E", "enum class")]),
    ("enum struct E { kA };", [("E", "enum class")]),
    ("enum E { kA };", [("E", "enum")]),
    ("class Fwd;", []),
    ("struct stat st;", []),
    ("enum E e;", []),
    ("typedef struct Tag T;", []),
    ("typedef struct T_ { int a; } T_t;", [("T_", "struct")]),
    ("typedef struct { int a; } T_t;", [("T_t", "struct")]),
    ("using Alias = std::vector<int>;", [("Alias", "typealias")]),
    ("template <typename T> using Vec = std::vector<T>;", [("Vec", "typealias")]),
    ("typedef unsigned long Size;", [("Size", "typealias")]),
    ("typedef BOOL (WINAPI *PF_X)(int, int);", [("PF_X", "typealias")]),
    ("template <typename T> concept Small = sizeof(T) < 4;", [("Small", "concept")]),
    ("namespace fs = std::filesystem;", []),
    ("template <> struct hash<Foo> { };", [("hash", "struct")]),
])
def test_type_heads(code, expected):
    """Mutants: final read as a name, an export macro read as the name, a forward declaration recorded"""
    assert _types(code + AFTER) == expected
    assert _names(code + AFTER)[-1] == "after"


def test_type_fields():
    code = ("namespace a { namespace {\nstruct Hidden {};\n}\ntemplate <typename T, int N>\nclass Box : public Base, "
            "private ns::Other<int> {\n  struct Inner {};\n};\ntemplate <> class Box<int, 1> {};\n}\n")
    hidden, box, inner, special = cpp_symbols(code).types
    assert (hidden.qualified, hidden.linkage) == ("a::(anonymous)::Hidden", "internal")
    assert (box.qualified, box.template, box.bases, box.nested, box.access) == ("a::Box", 2, ("Base", "ns::Other"),
                                                                                False, "")
    assert (inner.qualified, inner.container, inner.nested, inner.access) == ("a::Box::Inner", "a::Box", True,
                                                                              "private")
    assert (special.template, special.specialization) == (0, True)


# ---------- blocks (R7) ----------

@pytest.mark.parametrize("code", [
    "constexpr std::array<int, 2> kTable = []() { const int k = 1; struct S {}; return std::array<int, 2>{}; }();",
    "void f() { struct Local { void m() {} }; auto l = [] { return 1; }; }",
    "int x{5};",
    "int arr[] = {1, 2, {3}};",
    "auto v = ({ int y = 1; y; });",
    "template <typename T> constexpr bool k = requires { T(); };",
])
def test_skipped_blocks_record_nothing_inside(code):
    """Mutant: a block read as a declaration level records the local struct or the inner function"""
    symbols = cpp_symbols(code + AFTER)
    assert [f.name for f in symbols.functions if f.name != "f"] == ["after"]
    assert [t.name for t in symbols.types] == []
    assert [c.name for c in symbols.constants if c.name not in ("kTable", "k")] == []


def test_namespace_extern_and_class_bodies_are_read():
    code = ("namespace a::b { inline namespace v1 { void f(); } }\nnamespace { void g(); }\n"
            "extern \"C\" { int c_api(void); }\nextern \"C\" int c_one(int);\nextern \"C++\" { void cpp_one(); }\n")
    symbols = cpp_symbols(code + AFTER)
    assert [(f.qualified, f.linkage, f.parameters) for f in symbols.functions] == [
        ("a::b::v1::f", "external", 0), ("(anonymous)::g", "internal", 0), ("c_api", "C", 0), ("c_one", "C", 1),
        ("cpp_one", "external", 0), ("after", "external", 0)]
    assert symbols.namespaces == ["a::b", "a::b::v1", "(anonymous)"]


def test_namespace_macros_open_no_brace():
    code = "FMT_BEGIN_NAMESPACE\nclass X {};\nFMT_END_NAMESPACE\nABSL_NAMESPACE_BEGIN\nvoid f();\nABSL_NAMESPACE_END\n"
    assert _types(code + AFTER) == [("X", "class")] and _names(code + AFTER) == ["f", "after"]


def test_access_labels_and_qt_sections():
    code = ("class Q : public QObject {\n  Q_OBJECT\n public:\n  void pub();\n signals:\n  void changed();\n"
            " private slots:\n  void onX();\n protected:\n  void prot();\n  int bits : 3;\n};\nstruct S { void s(); };\n")
    functions = cpp_symbols(code + AFTER).functions
    assert [(f.name, f.access, f.attributes) for f in functions] == [
        ("pub", "public", ()), ("changed", "public", ("signals",)), ("onX", "private", ("slots",)),
        ("prot", "protected", ()), ("s", "public", ()), ("after", "", ())]


def test_linkage_kinds():
    code = ("static void s() {}\ninline void i() {}\nconstexpr int c() { return 1; }\ntemplate <class T> void t() {}\n"
            "void e() {}\nstruct K { void in_class() {} void decl(); };\n")
    assert [(f.name, f.linkage) for f in cpp_symbols(code).functions] == [
        ("s", "internal"), ("i", "inline"), ("c", "inline"), ("t", "inline"), ("e", "external"),
        ("in_class", "inline"), ("decl", "external")]


def test_override_and_final_tails_but_not_virtual():
    """R8: virtual alone is no override"""
    code = "struct D : B {\n  virtual void a();\n  void b() override;\n  void c() final {}\n  virtual void d() const " \
           "noexcept override;\n};\n"
    assert [(f.name, f.override) for f in cpp_symbols(code).functions] == [
        ("a", False), ("b", True), ("c", True), ("d", True)]


def test_has_body_and_parameters():
    code = ("struct A {\n  A() = default;\n  A(const A&) = delete;\n  virtual void p() = 0;\n  void v(void);\n"
            "  void pack(Ts... ts, ...);\n};\n")
    assert [(f.name, f.has_body, f.parameters) for f in cpp_symbols(code).functions] == [
        ("A", False, 0), ("A", False, 1), ("p", False, 0), ("v", False, 0), ("pack", False, 2)]


# ---------- constants ----------

def test_constants_enumerators_and_macros():
    code = ("#define MAX_SIZE 10\n#define SQUARE(x) ((x) * (x))\nconstexpr int kA = 1;\nconst char* const kName = "
            "\"x\";\nstatic const int kB = 2;\ninline constexpr int kC = 3;\nint not_const = 4;\nnamespace n {\n"
            "class K {\n  static constexpr int kInner = 5;\n  static const int kOut;\n  const int member_ = 1;\n"
            "  enum Mode { kOn = 1 << 2, kOff = (3), kSz = sizeof(int) };\n};\nconst int K::kOut = 6;\n}\n"
            "void f() { const int local = 1; }\n")
    constants = cpp_symbols(code).constants
    assert [(c.name, c.kind, c.container, c.out_of_line) for c in constants] == [
        ("MAX_SIZE", "macro", "", False), ("SQUARE", "macro", "", False), ("kA", "constexpr", "", False),
        ("kName", "const", "", False), ("kB", "const", "", False), ("kC", "constexpr", "", False),
        ("kInner", "constexpr", "n::K", False), ("kOut", "const", "n::K", False),
        ("kOn", "enumerator", "n::K::Mode", False), ("kOff", "enumerator", "n::K::Mode", False),
        ("kSz", "enumerator", "n::K::Mode", False), ("kOut", "const", "n::K", True)]
    assert [cpp_constant_entry(c) for c in constants] == [
        "MAX_SIZE", "SQUARE", "kA", "kName", "kB", "kC", "K.kInner", "K.kOut", "Mode.kOn", "Mode.kOff", "Mode.kSz",
        "K.kOut"]


# ---------- includes, directives and module units ----------

def test_includes_and_directives():
    code = ('#include "app/widget.h"\n#include <vector>\n#include MACRO_HEADER\n#import <x.h>\n'
            '#if __has_include(<optional>)\n#include <optional>\n#endif\n#ifdef A\n#define X(y) y\n#endif\n')
    symbols = cpp_symbols(code)
    assert [(i.path, i.written, i.kind, i.line, i.gates) for i in symbols.includes] == [
        ("local:app/widget.h", '"app/widget.h"', "local", 1, ()), ("system:vector", "<vector>", "system", 2, ()),
        ("system:optional", "<optional>", "system", 6, ((5, 0, "__has_include(<optional>)"),))]
    assert [(d.name, d.value, d.detail) for d in symbols.directives] == [
        ("include", '"app/widget.h"', "local"), ("include", "<vector>", "system"), ("include", "", ""),
        ("import", "", ""), ("if", "__has_include(<optional>)", ""), ("include", "<optional>", "system"),
        ("endif", "", ""), ("ifdef", "defined(A)", ""), ("define", "X", "function"), ("endif", "", "")]


def test_a_module_unit_names_the_namespace():
    assert cpp_symbols("export module a.b;\nimport std;\nexport void f();\n").namespaces == ["a.b"]
    assert cpp_symbols("module;\n#include <x>\nexport module m;\nnamespace n { }\n").namespaces == ["n"]


# ---------- tests and sections (R38, Addendum 3 item 1) ----------

def test_test_heads_and_sections():
    code = ("TEST(MySuite, MyName) {\n  SECTION(\"first\") { int x; }\n}\nTEST_F(\n    Fixture,\n    Works) {\n}\n"
            "TYPED_TEST(Suite, T1) {}\nMY_TEST(A, B) {}\nBOOST_AUTO_TEST_CASE(my_case) {}\n"
            "TEST_CASE(\"vectors can be sized\", \"[vector]\") {\n  SECTION(\"resize\") { SECTION(\"inner\") {} }\n"
            "  if (x) { SECTION(\"hidden\") {} }\n}\nSCENARIO(\"a story\") { GIVEN(\"x\") { WHEN(\"y\") {} } }\n"
            "TEST_CASE_METHOD(Fix, \"named\", \"[t]\") {}\nTEMPLATE_TEST_CASE(\"tmpl\", \"\", int, long) {}\n"
            "BOOST_FIXTURE_TEST_CASE(fixture_case, F) {}\nBENCHMARK(BM_x)->Arg(8);\n")
    functions = cpp_symbols(code + AFTER).functions
    assert [(f.name, f.kind, f.macro, f.line, f.container) for f in functions] == [
        ("MySuite.MyName", "test", "TEST", 1, ""), ("first", "section", "SECTION", 2, "MySuite.MyName"),
        ("Fixture.Works", "test", "TEST_F", 4, ""), ("Suite.T1", "test", "TYPED_TEST", 8, ""),
        ("A.B", "test", "MY_TEST", 9, ""), ("my_case", "test", "BOOST_AUTO_TEST_CASE", 10, ""),
        ("vectors can be sized", "test", "TEST_CASE", 11, ""),
        ("resize", "section", "SECTION", 12, "vectors can be sized"),
        ("inner", "section", "SECTION", 12, "vectors can be sized"),
        ("hidden", "section", "SECTION", 13, "vectors can be sized"),
        ("a story", "test", "SCENARIO", 15, ""), ("x", "section", "GIVEN", 15, "a story"),
        ("y", "section", "WHEN", 15, "a story"),
        ("named", "test", "TEST_CASE_METHOD", 16, ""), ("tmpl", "test", "TEMPLATE_TEST_CASE", 17, ""),
        ("fixture_case", "test", "BOOST_FIXTURE_TEST_CASE", 18, ""), ("after", "function", "", 21, "")]


# ---------- suppressions (P7) ----------

def test_suppressions():
    code = ("int a_Bad(); // NOLINT\nint b_Bad(); // NOLINT(readability-identifier-naming)\n"
            "int c_Bad(); // NOLINT(readability-*)\nint d_Bad(); // NOLINT(*)\nint e_Bad(); // NOLINT(bugprone-*)\n"
            "// NOLINTNEXTLINE\n\nint f_Bad();\n/* NOLINTNEXTLINE(google-*) */\nint g_Bad();\n"
            "// NOLINTBEGIN(readability-*)\nint h_Bad();\n// NOLINTEND(readability-*)\nint i_Bad();\n"
            "// NOLINTBEGIN\nint j_Bad();\n#define k_Bad 1 /* NOLINT */\n")
    symbols = cpp_symbols(code)
    allowed = {f.name: f.allowed for f in symbols.functions}
    assert allowed == {"a_Bad": True, "b_Bad": True, "c_Bad": True, "d_Bad": True, "e_Bad": False, "f_Bad": True,
                       "g_Bad": False, "h_Bad": True, "i_Bad": False, "j_Bad": True}
    assert symbols.constants[0].allowed is True
    assert [line for line, _ in symbols.comments] == [1, 2, 3, 4, 5, 6, 9, 11, 13, 15, 17]


# ---------- test code and duplicates ----------

@pytest.mark.parametrize("path,expected", [
    ("test/a.cc", True), ("Tests/a.cpp", True), ("UnitTests/x/a.cpp", True), ("googletest/gtest/a.h", True),
    ("src/foo_test.cc", True), ("src/FooTest.cpp", True), ("src/foo_tests.cc", True), ("src/FooTests.cc", True),
    ("src/test_foo.cpp", True), ("src/foo_unittest.cc", True), ("src/foo-test.cc", True),
    ("tests/unit-foo.cpp", True), ("src/unit-foo.cpp", True), ("src/_test.cc", False), ("src/test_.cc", False),
    ("src/foo.cc", False), ("src/testing.cc", False), ("src/contest.cc", False), ("src/foo_TEST.cc", False),
])
def test_is_cpp_test_path(path, expected):
    """R27: directories without regard to case; stems case-sensitively"""
    assert is_cpp_test_path(path) is expected


def test_is_cpp_test_file_reads_the_content():
    assert is_cpp_test_file("src/a.cc", {"test_macros": 1, "imports": []})
    assert is_cpp_test_file("src/a.cc", {"test_macros": 0, "imports": ["system:gtest/gtest.h"]})
    assert is_cpp_test_file("src/a.cc", {"test_macros": 0, "imports": ["local:doctest.h"]})
    assert is_cpp_test_file("src/a.cc", {"test_macros": 0, "imports": ["system:catch2/catch_test_macros.hpp"]})
    assert not is_cpp_test_file("src/a.cc", {"test_macros": 0, "imports": ["system:vector"]})


def test_takes_part_in_duplicates():
    code = ("void free_f() {}\nstatic void st() {}\ninline void il() {}\nvoid decl();\nnamespace { void anon() {} }\n"
            "struct S { void in_class() {} void m(); struct N {}; };\nvoid S::m() {}\nint main() {}\n"
            "template <> struct hash<S> {};\nextern \"C\" void c_f() {}\n")
    symbols = cpp_symbols(code)
    taking = [r.name for r in symbols.functions + symbols.types if takes_part_in_duplicates(r, False, "src/a.cc")]
    assert taking == ["free_f", "m", "c_f", "S"]
    assert not any(takes_part_in_duplicates(r, False, path) for r in symbols.types for path in
                   ("third_party/a.cc", "samples/x/a.cc", "src/a_test.cc", "src/a.ipp", "src/a-inl.h"))
    assert not any(takes_part_in_duplicates(r, True, "src/a.cc") for r in symbols.types)
