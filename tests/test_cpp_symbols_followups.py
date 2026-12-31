"""The C++ recognizer (cpp_symbols): the list members with a test of their own, the tdd lens of round 2
and one walk per file per check (split out of tests/test_cpp_symbols.py, whose docstring describes the
rules)."""
import pytest

from headrace.cpp_symbols import (_vendored, blank_macro_words, clear_cpp_symbols_cache, cpp_gates_exclusive, cpp_symbols,
                                is_cpp_test_file, is_generated_cpp, takes_part_in_duplicates)
from headrace.source_walk import CPP_VENDORED_DIRS, is_cpp_vendored_path

from _cpp_symbols import AFTER


# ---------- list members with a test of their own (tdd 10, 9) ----------

@pytest.mark.parametrize("name", ["a.ipp", "a.inl", "a.tpp", "a.tcc", "a.TCC", "a-inl.h", "a-inl.hpp"])
def test_every_part_suffix_takes_no_part_in_duplicates(name):
    """Mutant A07: a part suffix dropped from the list (.tcc had no row)"""
    record = cpp_symbols("void free_f() {}\n").functions[0]
    assert takes_part_in_duplicates(record, False, "src/a.cc")
    assert not takes_part_in_duplicates(record, False, "src/" + name)


@pytest.mark.parametrize("path", [f"{directory}/lib/a.cc" for directory in CPP_VENDORED_DIRS] + [
    "single_include/a.hpp", "src/catch_amalgamated.cpp", "src/gtest-all.cc", "src/x-all.cpp", "src/x-all.h",
    "src/x-all.hpp", "src/third_party/a.cc", "src/a.cc", "vendor.cc", "Vendor/a.cc"])
def test_the_duplicate_rule_reads_the_vendored_list_of_source_walk(path):
    """tdd 9: the copy of the vendored rule in cpp_symbols equals source_walk's (mutant A08: subprojects dropped from
    the copy)"""
    assert _vendored(path) == is_cpp_vendored_path(path)


@pytest.mark.parametrize("tool", ["protoc", "flex", "bison"])
def test_each_tool_line_marks_a_generated_file(tool):
    """Mutant A17: a tool dropped from the tool-line rule (bison had no row)"""
    assert is_generated_cpp(f"// parser tables generated with {tool} 3.8\nint x;\n")
    assert not is_generated_cpp(f"// parser tables written with {tool} 3.8\nint x;\n")


@pytest.mark.parametrize("word", ["WINAPI", "APIENTRY", "CALLBACK", "NTAPI", "CONST", "STDMETHODCALLTYPE", "STDAPI"])
def test_each_win32_word_is_blanked(word):
    """Mutant A20: a word dropped from the list (STDAPI, APIENTRY, NTAPI, CONST and STDMETHODCALLTYPE had no row)"""
    code = f"int {word} f();\n".encode()
    assert blank_macro_words(code) == b"int " + b" " * len(word) + b" f();\n"


@pytest.mark.parametrize("include", [f"system:{prefix}x.h" for prefix in
                                     ("gtest/", "gmock/", "catch2/", "doctest/", "boost/test/")] +
                         [f"local:dir/{name}" for name in
                          ("catch.hpp", "catch_amalgamated.hpp", "doctest.h", "gtest.h")])
def test_each_test_framework_include_marks_test_code(include):
    """Mutant A04: a prefix or name dropped from the list (boost/test/ was pinned only by a table test)"""
    assert is_cpp_test_file("src/a.cc", {"imports": [include]})
    assert not is_cpp_test_file("src/a.cc", {"imports": ["system:vector"]})


@pytest.mark.parametrize("head,name", [
    ('TEST_CASE(R"(raw name)")', "raw name"),
    ('TEST_CASE(R"x(a "quoted" name)x", "[t]")', 'a "quoted" name'),
    ('TEST_CASE(u8R"(utf)")', "utf"),
    ('TEST_CASE("vectors \\"quoted\\" and \\\\ back")', 'vectors "quoted" and \\ back'),
    ('TEST_CASE("plain")', "plain"),
    ("TEST_CASE()", "TEST_CASE"),
    ("SCENARIO()", "SCENARIO"),
])
def test_test_names_read_raw_strings_and_escapes(head, name):
    """behaviour-A 10, behaviour-C 9 and 10: a raw string's delimiters are stripped, \\" and \\\\ unescaped, and an
    unnamed test is named by its head macro. Mutant: the literal kept verbatim"""
    test = cpp_symbols(head + " {\n}\n" + AFTER).functions[0]
    assert (test.name, test.kind) == (name, "test")


@pytest.mark.parametrize("code,qualified,container", [
    ("void ::ns::g() {}", "ns::g", "ns"),
    ("std::string ::ns::k() { return {}; }", "ns::k", "ns"),
    ("void ::top() {}", "top", ""),
    ("void ns::g() {}", "ns::g", "ns"),
    ("A::A() {}", "A::A", "A"),
])
def test_a_leading_global_qualifier_starts_the_name(code, qualified, container):
    """behaviour-C 13: a :: after the return type, separated from it by whitespace, starts the declarator's name.
    Mutant: the return type joins the qualifiers"""
    function = cpp_symbols(code + AFTER).functions[0]
    assert (function.qualified, function.container) == (qualified, container)


def test_a_leading_global_qualifier_on_a_constant():
    constant = cpp_symbols("const int ::ns::kX = 1;\n").constants[0]
    assert (constant.name, constant.container, constant.out_of_line) == ("kX", "ns", True)


# ---------- round 2, tdd lens ----------

@pytest.mark.parametrize("code,qualified,container", [
    ("void a::b::C::f() {}", "a::b::C::f", "a::b::C"),
    ("void a::B<int>::C::f() {}", "a::B::C::f", "a::B::C"),
    ("namespace n { void a::b::C::f() {} }", "n::a::b::C::f", "n::a::b::C"),
])
def test_an_out_of_line_qualifier_chain_keeps_its_order(code, qualified, container):
    """tdd round 2, finding 1 (d97bd5b): the chain is built by append and one reverse. Mutant: no reverse gives
    C::b::a::f"""
    function = cpp_symbols(code + AFTER).functions[0]
    assert (function.qualified, function.container, function.out_of_line) == (qualified, container, True)


def test_an_out_of_line_constant_qualifier_chain_keeps_its_order():
    """tdd round 2, finding 1: the constant branch. Mutant: no reverse gives the container C::b::a"""
    constant = cpp_symbols("const int a::b::C::k = 1;\n").constants[0]
    assert (constant.name, constant.container, constant.out_of_line) == ("k", "a::b::C", True)


@pytest.mark.parametrize("first,second", [
    ("((defined(X)))", "!defined(X)"),
    ("!((A || B))", "A || B"),
    ("( (defined(X)) )", "!defined(X)"),
])
def test_several_outer_parentheses_are_stripped(first, second):
    """tdd round 2, finding 2 (a8411b8): every outer pair is stripped before the comparison. Mutant: one pair only
    leaves ((defined(X))) a different atom than defined(X)"""
    assert cpp_gates_exclusive(((1, 0, first),), ((2, 0, second),))
    from headrace.cpp_symbols import _normal
    assert _normal("((A))") == "A"


def test_the_duplicate_rule_delegates_to_the_vendored_rule_of_source_walk(monkeypatch):
    """tdd round 2, A08: cpp_symbols keeps no copy of the vendored list; a directory added to source_walk's list is
    vendored for the duplicate rule at once. Mutant: a copy of the list misses the new directory"""
    import headrace.source_walk as source_walk
    monkeypatch.setattr(source_walk, "CPP_VENDORED_DIRS", tuple(CPP_VENDORED_DIRS) + ("imported",))
    function = cpp_symbols("void f() {}\n").functions[0]
    assert takes_part_in_duplicates(function, False, "src/a.cc")
    assert not takes_part_in_duplicates(function, False, "imported/lib/a.cc")


# ---------- follow-up item 28: one walk per file per check ----------

def _count_walks(monkeypatch):
    import headrace.cpp_symbols as module
    walks = []
    original = module._Walk.run

    def counted(self):
        walks.append(self.code)
        return original(self)
    monkeypatch.setattr(module._Walk, "run", counted)
    module.clear_cpp_symbols_cache()
    return walks


def test_each_cpp_file_is_walked_once_per_check(tmp_path, monkeypatch):
    """Item 28: naming, duplicate detection, the test-file check and the function length check read one walk of
    the file (a memo of four entries inside cpp_symbols). Mutant: without the memo the file is walked four times"""
    from headrace import Headrace
    code = ("namespace app {\nclass Widget {\n public:\n  void run();\n};\nvoid Widget::run() {}\n"
            "int helper() { return 1; }\n}  // item 28\n")
    (tmp_path / "CMakeLists.txt").write_text("", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "widget.cpp").write_text(code, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.project_map["files"]
    walks = _count_walks(monkeypatch)
    result = guard.check_file("src/widget.cpp")
    assert walks.count(code) == 1, len(walks)
    assert any(v.type == "test_presence" for v in result.violations)  # the test-file check ran


def test_the_memo_returns_one_result_and_keeps_four_entries(monkeypatch):
    """Item 28: the same code gives the same CppSymbols without a second walk; a fifth code evicts the oldest, and
    the pre-parse walk of rewrite_test_heads is memoized by its text the same way"""
    from headrace.cpp_symbols import rewrite_test_heads
    walks = _count_walks(monkeypatch)
    codes = [f"void f{index}() {{}}\n" for index in range(5)]
    first = cpp_symbols(codes[0])
    assert cpp_symbols(codes[0]) is first and len(walks) == 1
    for code in codes[1:]:
        cpp_symbols(code)
    assert len(walks) == 5
    cpp_symbols(codes[4])
    assert len(walks) == 5
    cpp_symbols(codes[0])
    assert len(walks) == 6
    source = b"TEST(A, b) {\n}\n"
    assert rewrite_test_heads(source) == rewrite_test_heads(source) and len(walks) == 7


def test_the_memo_keeps_four_entries_and_the_clear_empties_both(monkeypatch):
    """Review round 1, tdd M7 and L11: the first of four codes is still a hit after the three others (size four, for
    cpp_symbols and for the pre-parse walk of rewrite_test_heads), a fifth evicts it, and clear_cpp_symbols_cache
    makes the next call of each walk again, so the timing helpers time real walks. Mutants: a memo of one entry;
    the pre-parse memo unbounded; the clear leaving the pre-parse memo"""
    from headrace.cpp_symbols import rewrite_test_heads
    for run in (cpp_symbols, lambda code: rewrite_test_heads(code.encode())):
        clear_cpp_symbols_cache()
        walks = _count_walks(monkeypatch)
        codes = [f"TEST(A, b{index}) {{\n}}\n" for index in range(5)]
        for code in codes[:4]:
            run(code)
        run(codes[0])
        assert len(walks) == 4
        run(codes[4])
        run(codes[1])
        assert len(walks) == 6
        clear_cpp_symbols_cache()
        run(codes[4])
        assert len(walks) == 7
