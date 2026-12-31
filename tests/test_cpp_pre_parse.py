"""The pre-parse rewrites of cpp_symbols at function level (design 2.10, R2, R3, R4; their wiring into the grammar
is the tree-sitter cluster's): blank_macro_words and rewrite_test_heads keep every byte offset, are decided on the
masked source and never touch a string, a comment or a directive.
"""

import pytest

from headrace.cpp_symbols import blank_macro_words, clear_cpp_symbols_cache, rewrite_test_heads
from _timing import fastest


def _blank(text: str) -> str:
    result = blank_macro_words(text.encode("utf-8"))
    assert len(result) == len(text.encode("utf-8"))
    return result.decode("utf-8")


def _rewrite(text: str) -> str:
    result = rewrite_test_heads(text.encode("utf-8"))
    assert len(result) == len(text.encode("utf-8"))
    return result.decode("utf-8")


@pytest.mark.parametrize("code,expected", [
    ("ABSL_NAMESPACE_BEGIN\nint f();\n", "                    \nint f();\n"),
    ("FMT_CONSTEXPR int f() {}\n", "              int f() {}\n"),
    ("GTEST_API_ Foo bar();\n", "           Foo bar();\n"),
    ("SPDLOG_INLINE void logger::log() {}\n", "              void logger::log() {}\n"),
    ("int g() { x = MAX_SIZE * 2; return MAX_SIZE; }\n", "int g() { x = MAX_SIZE * 2; return MAX_SIZE; }\n"),
    ("void f(MY_TYPE& a, MY_TYPE* b);\n", "void f(MY_TYPE& a, MY_TYPE* b);\n"),
    ("BOOL WINAPI f(_In_ LPCSTR lpDllName, _Outptr_result_maybenull_ LPCSTR *ppsz);\n",
     "BOOL        f(     LPCSTR lpDllName,                           LPCSTR *ppsz);\n"),
    ("_Success_(return != FALSE) BOOL f();\n", " " * 27 + "BOOL f();\n"),
    # Addendum 5 item 5: the whitespace after the annotation may hold a line break
    ("_Success_(return != FALSE)\nBOOL f();\n", " " * 26 + "\nBOOL f();\n"),
    ("_Must_inspect_result_\r\n  BOOL f(\n    _In_\n    LPCSTR p);\n",
     " " * 21 + "\r\n  BOOL f(\n        \n    LPCSTR p);\n"),
    ("_X_\n\n(void)y;\n", "_X_\n\n(void)y;\n"),
    ("DWORD CALLBACK g(HANDLE h);\n", "DWORD          g(HANDLE h);\n"),
    ('const char* s = "FMT_API int"; // FMT_API int\n', 'const char* s = "FMT_API int"; // FMT_API int\n'),
    ("#define FMT_API __attribute__((visibility(\"default\")))\nFMT_API void f();\n",
     "#define FMT_API __attribute__((visibility(\"default\")))\n        void f();\n"),
    ("x.FMT_X y; a::B_C d; T<A_B> e;\n", "x.FMT_X y; a::B_C d; T<A_B> e;\n"),
])
def test_blank_macro_words(code, expected):
    """R3: the probe rule exactly (never a word followed by (, ;, * or &); R4: SAL annotations and the Win32 words;
    BOOL, DWORD and HANDLE untouched. Mutant: the lookahead dropped blanks MAX_SIZE in the body"""
    assert _blank(code) == expected


@pytest.mark.parametrize("code,expected", [
    ("TEST(Suite, Name) {\n  x();\n}\n", "TEST(           ) {\n  x();\n}\n"),
    ("TEST_F(\n    Fixture,\n    Works) {\n}\n", "TEST_F(\n" + " " * 12 + "\n" + " " * 9 + ") {\n}\n"),
    ("TEST_CASE() {}\n", "TEST_CASE() {}\n"),
    ("BENCHMARK(BM_x)->Arg(1);\n", "BENCHMARK(BM_x)->Arg(1);\n"),
    ("#if 0\nTEST(A, B) {}\n#endif\n", "#if 0\nTEST(A, B) {}\n#endif\n"),
    ("#define T TEST(A, B) {}\n", "#define T TEST(A, B) {}\n"),
    ('TEST_CASE("x", "[t]") {\n  SECTION("one") {}\n  WHEN("w") {}\n}\n',
     'TEST_CASE(          ) {\n  if(1' + " " * 9 + ') {}\n  if(1    ) {}\n}\n'),
])
def test_rewrite_test_heads(code, expected):
    """R2's five shapes and the section form. Mutant: a rewrite outside the masked statement starts touches the
    head in #if 0 or in the #define"""
    assert _rewrite(code) == expected


def test_nested_sections_are_rewritten_at_every_depth():
    """behaviour-C 1: every section head inside a test body, at any block depth, becomes if(1 ...), nesting kept.
    Mutant: only the sections directly in the test body are rewritten"""
    code = ('TEST_CASE("a") {\n  SECTION("b") {\n    SECTION("c") {\n      SECTION("d") { int y; }\n    }\n'
            '    SECTION("e") {}\n  }\n  for (;;) { THEN("f") {} }\n}\n'
            'SCENARIO("s") {\n  GIVEN("g") {\n    WHEN("w") {\n      THEN("t") {}\n    }\n  }\n}\n')
    expected = code
    for head in ('TEST_CASE("a")', 'SCENARIO("s")'):
        expected = expected.replace(head, head[:head.index("(") + 1] + " " * (len(head) - head.index("(") - 2) + ")")
    for head in ('SECTION("b")', 'SECTION("c")', 'SECTION("d")', 'SECTION("e")', 'THEN("f")', 'GIVEN("g")',
                 'WHEN("w")', 'THEN("t")'):
        expected = expected.replace(head, "if(1" + " " * (len(head) - 5) + ")")
    assert "SECTION" not in expected and _rewrite(code) == expected


def test_a_non_ascii_test_name_keeps_the_byte_offsets():
    code = 'TEST_CASE("größe ändern") {}\nint after;\n'
    result = rewrite_test_heads(code.encode("utf-8"))
    assert len(result) == len(code.encode("utf-8"))
    assert result.endswith(b") {}\nint after;\n") and b"gr" not in result


# ---------- follow-up item 21: tail macros ----------

def _gone(code, word):
    """code with word (and every byte of it) turned into spaces"""
    return code.replace(word, "".join(ch if ch == "\n" else " " for ch in word))


@pytest.mark.parametrize("code,words", [
    ("int f() const ABSL_LOCKS_EXCLUDED(mu_) {}\n", ["ABSL_LOCKS_EXCLUDED(mu_)"]),
    ("void g() ABSL_EXCLUSIVE_LOCKS_REQUIRED(\n    mu_) {\n}\n", ["ABSL_EXCLUSIVE_LOCKS_REQUIRED(\n    mu_)"]),
    ("T& value() & ABSL_ATTRIBUTE_LIFETIME_BOUND {\n}\n", ["ABSL_ATTRIBUTE_LIFETIME_BOUND"]),
    ("T&& value() && ABSL_ATTRIBUTE_LIFETIME_BOUND {\n}\n", ["ABSL_ATTRIBUTE_LIFETIME_BOUND"]),
    ("const T& value() const& ABSL_ATTRIBUTE_LIFETIME_BOUND;\n", ["ABSL_ATTRIBUTE_LIFETIME_BOUND"]),
    ("void h() noexcept ABSL_X_Y;\n", ["ABSL_X_Y"]),
    ("void h() override ABSL_X_Y;\n", ["ABSL_X_Y"]),
    ("Foo() ABSL_X_Y : a_(1) {}\n", ["ABSL_X_Y"]),
    ("void h() ABSL_X_Y = delete;\n", ["ABSL_X_Y"]),
    ("void h() ABSL_A_B ABSL_C_D(x, y) ABSL_E_F {}\n", ["ABSL_A_B", "ABSL_C_D(x, y)", "ABSL_E_F"]),
    ("void h() noexcept(true) ABSL_X_Y {}\n", ["ABSL_X_Y"]),
    # never in an expression or before a qualified name, a comparison, or a non-terminator
    ("int g() { return (a - b) & GENERATION_MASK; }\n", []),
    ("int g() { return (a - b) && GEN_FLAG; }\n", []),
    # review round 1, tdd M6: after a bare & or && only before { (a mask or a flag operand before ; stays)
    ("int g() { x = f(a) & SOME_MASK; }\n", []),
    ("int g() { return f(a) && GEN_FLAG; }\n", []),
    ("x = (a) + MAX_SIZE;\n", []),
    ("f() FOO_NS::bar();\n", []),
    ("if (a) MY_X == c;\n", []),
    ("void h() const Abc_Def {}\n", []),
    ('auto s = f(") ABSL_X_Y {");\n', []),
    # a cast or a condition before the word: the ( is not that of a parameter list
    ("p = (ULONG)IMAGE_ORDINAL(rva);\n", []),
    ("p = (PBYTE) DETOUR_TARGET_DYNAMIC;\n", []),
    ("if (x) ADD_FAILURE();\n", []),
    ("for (int i : v) EXPECT_EQ(i, 1);\n", []),
    ("auto l = [&]() ABSL_NO_ANALYSIS {};\n", ["ABSL_NO_ANALYSIS"]),
    # after a macro call's ): the next word starts a declaration of its own
    ("GTEST_DISABLE_MSC_WARNINGS_PUSH_(4100)\n\nACTION_P(Delete, ptr) { delete ptr; }\n", []),
    ("T* v ABSL_GUARDED_BY(mu) ABSL_PT_GUARDED_BY(mu){nullptr};\n", []),
    ("bool operator()(const A& a) const ABSL_X_Y {}\n", ["ABSL_X_Y"]),
    ("void f(std::function<void()> g) ABSL_X_Y {}\n", ["ABSL_X_Y"]),
    # review round 1 H2: one argument list of at most 512 characters; a longer one ends the run
    ("void f() ABSL_X_Y(" + "a" * 512 + ") {}\n", ["ABSL_X_Y(" + "a" * 512 + ")"]),
    ("void f() ABSL_X_Y(" + "a" * 513 + ") {}\n", []),
])
def test_tail_macros_are_blanked(code, words):
    """Item 21: an upper-case word holding _ (with one optional balanced argument list, line breaks included) after
    the ) of a parameter list or noexcept(...), or after const, noexcept or override (or const& / const&&), before {,
    ;, = or a single :, a run of them included; after a bare & or && only before {. Mutant: without the rule the
    tail macros stay"""
    expected = code
    for word in words:
        expected = _gone(expected, word)
    assert _blank(code) == expected


def _best(function, *args):
    # item 28: every run walks the code (the setup empties the cache)
    return fastest(lambda _: function(*args), setup=clear_cpp_symbols_cache)


LARGE = {
    "test-heads": (rewrite_test_heads, lambda n: b"TEST(A, B) { SECTION(\"x\") {} }\n" * (n // 32)),
    "long-head": (rewrite_test_heads, lambda n: b"TEST(A,\n" + b" x,\n" * (n // 4) + b"B) {}\n"),
    "macro-words": (blank_macro_words, lambda n: b"FMT_API _In_ WINAPI int f();\nABSL_X\n" * (n // 37)),
    "tail-macros": (blank_macro_words, lambda n: b"int f() const& ABSL_A_B ABSL_C(x) {}\n" * (n // 36)),
    "tail-unclosed": (blank_macro_words, lambda n: b"int f() ABSL_C(x\n" * (n // 16)),
    # review round 1 H2, the reviewer's shapes: a run of macro calls with no terminator after it, and an X-macro list
    "tail-run-no-terminator": (blank_macro_words, lambda n: b"int f() " + b"A_B(x) " * (n // 7) + b"x\n"),
    "x-macro-enum": (blank_macro_words, lambda n: b"enum class Op {\n" + b"".join(
        b"  MY_OPCODE(op%d, %d)\n" % (i, i) for i in range(n // 26)) + b"};\n"),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_the_rewrites_are_linear(kind):
    function, shape = LARGE[kind]
    small, large = _best(function, shape(1 << 15)), _best(function, shape(1 << 17))
    assert large < 8 * max(small, 0.1), f"{kind}: {small:.4f}s, {large:.4f}s"


# ---------- follow-up item 19: two test heads on one line ----------

TWO_HEADS = "TEST(A, x) { a(); } TEST(A, y) {\n  b();\n}\nTEST(B, z) {} TEST_F(B, w) {} TEST(B, v) {}\n"


def test_a_later_head_name_fits_the_macro_length_or_keeps_the_macro():
    """Review round 1, tdd L6: the index fits while its digits are at most the macro's length less two (_T10 for the
    eleventh TEST on a line); beyond that the head keeps its macro. Mutant: >= at the fit boundary"""
    from headrace.cpp_symbols import later_head_name
    assert [later_head_name("TEST", index) for index in (0, 1, 10, 99, 100)] == ["TEST", "_T01", "_T10", "_T99", "TEST"]
    assert later_head_name("TEST_F", 1000) == "_T1000" and later_head_name("TEST_F", 10000) == "TEST_F"


def test_later_test_heads_on_a_line_get_unique_names_of_the_same_length():
    """Item 19, option (a): the second and later test heads on one line are renamed to a unique identifier of the
    head's length (_T01, _T02; _T0001 for TEST_F), every byte offset kept. Mutant: no rename leaves two TEST heads
    on line 1"""
    assert _rewrite(TWO_HEADS) == ("TEST(    ) { a(); } _T01(    ) {\n  b();\n}\n"
                                   "TEST(    ) {} _T0001(    ) {} _T02(    ) {}\n")


def test_measured_functions_key_later_heads_on_a_line_by_the_same_names():
    """Item 19: measured_functions keys each later head on a line by the name the rewrite gives it"""
    from headrace.cpp_symbols import cpp_symbols, measured_functions
    assert measured_functions(cpp_symbols(TWO_HEADS).functions) == [
        ("TEST", 1, "A.x"), ("_T01", 1, "A.y"), ("TEST", 4, "B.z"), ("_T0001", 4, "B.w"), ("_T02", 4, "B.v")]
