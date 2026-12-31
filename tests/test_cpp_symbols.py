"""The C++ recognizer (cpp_symbols, design 2.2): heads read token by token at statement starts (R5), directives
inside heads (R6), the blocks that are read and skipped (R7), the override tail (R8), alias heads (R10), final and
export macros (R11), out-of-line members (R23), test and section heads with their names (R38, Addendum 3 item 1),
the #if stack with the depth restore and the 64-frame cap (D4, D5, RB-4), suppressions (P7), and linear time (R34).
Each docstring names the mutant its test kills. Every shape is followed by a function at the outer level that must
still be recorded.
"""
import tracemalloc

import pytest

from headrace.cpp_symbols import (GATES_TRUNCATED, clear_cpp_symbols_cache, cpp_gates_exclusive, cpp_symbols,
                                takes_part_in_duplicates)
from _timing import fastest
from _cpp_symbols import _names, AFTER


# ---------- linear time and memory (section 4, R34, RB-3, RB-4) ----------

def _best(function, *args):
    # item 28: every run walks the code (the setup empties the cache)
    return fastest(lambda _: function(*args), setup=clear_cpp_symbols_cache)


LARGE = {
    "one-per-line": lambda n: "int f(int a) { return a; }\n" * (n // 27),
    "one-line": lambda n: "int f(int a) { return a; } " * (n // 27),
    "qualified-heads": lambda n: "void " + "a::b<c>::" * (n // 9) + "d() {}\n",
    "operator-less": lambda n: "bool operator<(const A& a, const A& b);\n" * (n // 41),
    "unclosed-angle-one": lambda n: "template <" + "x, " * (n // 3),
    "unclosed-angle-many": lambda n: "template <class T void f();\n" * (n // 28),
    "unclosed-paren": lambda n: "void f(" + "int, " * (n // 5),
    "unclosed-brace": lambda n: "void f() {" + " {" * (n // 2),
    "unclosed-bracket": lambda n: "int a[" + "1, " * (n // 3),
    "attribute-runs": lambda n: ("[[nodiscard]] " * 70 + "int f();\n") * (n // 1000),
    "macro-runs": lambda n: ("FMT_API " * 70 + "int f();\n") * (n // 600),
    "macro-call-runs": lambda n: ("ABSL_X(1) " * 70 + "int f();\n") * (n // 700),
    "directives-in-a-head": lambda n: "void f(int a\n" + "#ifdef X\n, int b\n#endif\n" * (n // 24) + ") {}\n",
    "deep-braces": lambda n: "namespace a {\n" * (n // 14) + "}\n" * (n // 14),
    "deep-ifs": lambda n: "#if A\n" * (n // 6) + "void f();\n" + "#endif\n" * (n // 6),
    "if-else-restore": lambda n: "#ifdef A\nvoid f() {\n#else\nvoid f(int) {\n#endif\n}\n" * (n // 50),
    "tests-with-sections": lambda n: "TEST_CASE(\"x\") { SECTION(\"a\") {} SECTION(\"b\") {} }\n" * (n // 50),
    "access-labels": lambda n: "class A {\n" + "public:\n private:\n" * (n // 19) + "};\n",
    "macro-before-if": lambda n: "NS_BEGIN\n#ifdef X\nvoid a() {}\n#else\nvoid b() {}\n#endif\n" * (n // 55),
    "elif-chain": lambda n: "#if defined(COND_0)\nvoid f0() {}\n" + "".join(
        f"#elif defined(COND_{i})\nvoid f{i}() {{}}\n" for i in range(1, n // 40)) + "#endif\n",
    "head-if-in-nested-bodies": lambda n: ("struct S\n#ifdef X\n{\n" + "struct T {\n" * 20 + "#else\n{\n#endif\n"
                                           + "};\n" * 21) * (n // 260),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_recognizer_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds; a kind the recognizer refuses as too heavy to walk (REFUSED) is refused at
    both sizes, and the time until the refusal is measured"""
    if kind in REFUSED:
        assert _refused(LARGE[kind](1 << 15)) and _refused(LARGE[kind](1 << 17)), kind
    small, large = _best(_read, LARGE[kind](1 << 15)), _best(_read, LARGE[kind](1 << 17))
    assert large < 8 * max(small, 0.1), f"{kind}: 32K took {small:.4f}s, 128K took {large:.4f}s"


# The kinds and shapes whose qualified names are too heavy to walk (a name of 256 or more separators, or qualified names
# past 16 characters for each byte of the file): the recognizer refuses them (budgets.QualifiedWeight, code too complex:
# the lead's ruling (B) of 2026-12-18 on line R-E); what is measured is the work until the refusal
REFUSED = {"qualified-heads"}


def _refused(code) -> bool:
    from headrace.budgets import NameTooHeavy
    clear_cpp_symbols_cache()
    try:
        cpp_symbols(code)
    except NameTooHeavy:
        return True
    return False


def _read(code) -> None:
    """cpp_symbols, a refusal as too heavy to walk taken as the end of the read"""
    _refused(code)


def _peak(code):
    clear_cpp_symbols_cache()
    tracemalloc.start()
    _read(code)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak


def test_a_deep_frame_stack_with_if_else_restores_takes_memory_linear_in_its_size():
    """The persistent frame stack: a thousand-deep stack combined with a thousand #if/#else snapshots (extern "C"
    blocks, whose members' qualified names do not grow with the depth). Mutant: a snapshot that copies the stack"""
    def shape(n):
        return "extern \"C\" {\n" * n + "#ifdef A\nvoid f() {\n#else\nvoid f(int) {\n#endif\n}\n" * n + "}\n" * n
    small, large = _peak(shape(500)), _peak(shape(2000))
    assert large < 8 * small


@pytest.mark.parametrize("shape", [
    lambda n: "void f() " + "{\n" * n + "}\n" * n,
    lambda n: "#if A\n" * n + "void f();\n" + "#endif\n" * n,
])
def test_deep_braces_and_deep_ifs_take_memory_linear_in_their_depth(shape):
    """RB-4: the #if stack keeps at most 64 frames and records share one tuple"""
    small, large = _peak(shape(1000)), _peak(shape(4000))
    assert large < 8 * small


# ---------- round-1 rework (R1) ----------

def _shape(code):
    return [(f.name, f.qualified, f.gates) for f in cpp_symbols(code).functions], \
        [(t.name, t.qualified) for t in cpp_symbols(code).types]


def test_an_if_in_a_head_whose_branches_both_open_the_body():
    """behaviour-A 1: the #if opened in the head is read once, its later branch (with its {) passed over even when
    the head reached its body in the first branch. Mutant: restoring the #else branch leaks a brace and the gate"""
    code = ("namespace n {\nint h(\n#if defined(A)\n int a) {\n#else\n long a) {\n#endif\n return 0;\n}\n"
            "void after6() {}\nclass C { void m(); };\n}\nvoid last() {}\n")
    functions, types = _shape(code)
    assert functions == [("h", "n::h", ((3, 0, "defined(A)"),)), ("after6", "n::after6", ()),
                         ("m", "n::C::m", ()), ("last", "last", ())]
    assert types == [("C", "n::C")]


def test_a_constructor_whose_initializer_branches_both_open_the_body():
    code = ("class Q {\n Q(int x)\n#ifdef A\n : a_(x) {\n#else\n : a_(x + 1) {\n#endif\n }\n int a_;\n};\n"
            "void after7() {}\nstruct T { int t; };\n")
    functions, types = _shape(code)
    assert [(name, qualified) for name, qualified, _ in functions] == [("Q", "Q::Q"), ("after7", "after7")]
    assert functions[1][2] == ()
    assert types == [("Q", "Q"), ("T", "T")]


def test_includes_after_an_unterminated_statement_are_read_in_every_branch():
    """Addendum 8 item 5: directives are read independently of the statement state. Mutant: a passed-over branch
    loses its include"""
    code = "foo\n#ifdef X\n#include <a.h>\n#elif defined(Y)\n#include \"c.h\"\n#else\n#include <b.h>\n#endif\n"
    assert [(i.path, i.gates) for i in cpp_symbols(code).includes] == [
        ("system:a.h", ((2, 0, "defined(X)"),)), ("local:c.h", ((2, 1, "!defined(X) && defined(Y)"),)),
        ("system:b.h", ((2, 2, "!defined(X) && !defined(Y)"),))]
    nested = "int x =\n#if A\n1;\n#else\n#if B\n#include <d.h>\n#endif\n2;\n#endif\n#include <e.h>\n"
    assert [(i.path, i.gates) for i in cpp_symbols(nested).includes] == [
        ("system:d.h", ((2, 1, "!(A)"), (5, 0, "B"))), ("system:e.h", ())]


@pytest.mark.parametrize("label,access,mark", [
    ("public:", "public", ()), ("signals:", "public", ("signals",)), ("public slots:", "public", ("slots",)),
    ("Q_SIGNALS:", "public", ("signals",)), ("private:", "private", ())])
def test_a_macro_call_before_an_access_label(label, access, mark):
    """behaviour-A 2: Q_PROPERTY(...) without ; before an access label leaves the label to the class. Mutant: the
    label is read as a head token and the members after it are lost"""
    code = ("class W4 : public QObject {\n  Q_OBJECT\n  Q_PROPERTY(int value READ value WRITE setValue)\n"
            f"{label}\n  void setValue(int v);\n  enum Mode {{ A, B }};\n  static constexpr int kMax = 3;\n}};\n"
            + AFTER)
    symbols = cpp_symbols(code)
    assert [(f.name, f.access, f.attributes) for f in symbols.functions] == [
        ("setValue", access, mark), ("after", "", ())]
    assert [(t.name, t.access) for t in symbols.types] == [("W4", ""), ("Mode", access)]
    assert [c.name for c in symbols.constants] == ["A", "B", "kMax"]


@pytest.mark.parametrize("head", [
    "namespace foo FOO_VIS(default) {", "namespace foo _GLIBCXX_VISIBILITY(default) {",
    "namespace foo __attribute__((visibility(\"default\"))) {", "namespace foo __declspec(dllexport) {",
    "namespace foo [[gnu::visibility(\"default\")]] {"])
def test_a_namespace_with_an_attribute_macro(head):
    """behaviour-A 3: a call between the namespace name and { is passed over, no part of the path. Mutant: the
    macro is read as a path part and the body is swallowed"""
    code = head + "\nvoid inner() {}\nclass Inner {};\n}\nvoid f3() {}\nstruct After4 { int x; };\n"
    functions, types = _shape(code)
    assert [(name, qualified) for name, qualified, _ in functions] == [("inner", "foo::inner"), ("f3", "f3")]
    assert types == [("Inner", "foo::Inner"), ("After4", "After4")]
    assert cpp_symbols(code).namespaces == ["foo"]


@pytest.mark.parametrize("code,expected", [
    ('const char* g_mutable = "y";', []),
    ("char const* g_p = nullptr;", []),
    ("const auto& ref = other;", []),
    ("const int&& rref = 1;", []),
    ("constexpr auto& kRef = other;", []),
    ("struct S { static const char* p_; };", []),
    ("const int* const* g_pp = nullptr;", []),
    ('const char* const kGood = "x";', [("kGood", "const")]),
    ('constexpr const char* kName = "x";', [("kName", "constexpr")]),
    ("const int kA = 1;", [("kA", "const")]),
    ("int const kB = 2;", [("kB", "const")]),
    ("static const std::map<int, const char*> kMap = {};", [("kMap", "const")]),
    ("const std::pair<int&, int> kPair = make();", [("kPair", "const")]),
])
def test_only_a_const_declarator_is_a_constant(code, expected):
    """behaviour-A 8: a pointer to const is no constant (unless the pointer itself is const), a reference never.
    Mutant: any const in the first tokens makes a constant"""
    assert [(c.name, c.kind) for c in cpp_symbols(code + AFTER).constants] == expected
    assert _names(code + AFTER)[-1] == "after"


@pytest.mark.parametrize("code,expected", [
    ("_Success_(return != NULL)\nPVOID WINAPI DetourFindRemotePayload(_In_ HANDLE hProcess,\n"
     "                                     _In_ REFGUID rguid,\n                                     "
     "_Out_opt_ DWORD *pcbData)\n{\n  return NULL;\n}\n", ["DetourFindRemotePayload"]),
    ("ABSL_ATTRIBUTE_WEAK void ABSL_INTERNAL_C_SYMBOL(\n    AbslInternalOnFatalUsageError)(absl::string_view) {}\n",
     ["ABSL_INTERNAL_C_SYMBOL(AbslInternalOnFatalUsageError)"]),
    ("void ABSL_INTERNAL_C_SYMBOL(AbslInternalTraceWait)(const void* object, int x) {\n  (void)object;\n}\n",
     ["ABSL_INTERNAL_C_SYMBOL(AbslInternalTraceWait)"]),
    ("inline nlohmann::json NLOHMANN_JSON_LITERAL_OPERATOR(_json)(const char* s, std::size_t n)\n{\n"
     "  return nlohmann::json::parse(s, s + n);\n}\n", ["NLOHMANN_JSON_LITERAL_OPERATOR(_json)"]),
    ("MY_SYMBOL(x)(const int a) {}\n", ["MY_SYMBOL(x)"]),
    ("ABSL_X(1) int f(const int a);\n", ["f"]),
])
def test_a_function_like_macro_is_never_a_name(code, expected):
    """real-repos 2: a function-like macro (all-caps, or a SAL annotation _X_) followed by ( or by another head
    token is a specifier; a head whose name the macro makes (MACRO(x)(...)) is recorded under the macro text as
    written, whitespace collapsed and none next to a parenthesis (N2, round 2), marked macro_name. Mutant: the macro
    alone names the function, or the head records nothing"""
    symbols = cpp_symbols(code + AFTER)
    assert [f.name for f in symbols.functions] == expected + ["after"]
    assert [f.macro_name for f in symbols.functions] == [name.endswith(")") for name in expected] + [False]
    assert symbols.constants == []


def test_a_macro_made_name_is_a_function_like_any_other():
    """N2 (round 2): the record has the line of the macro, its body, its parameter count, its container and its
    linkage; a declaration has no body. Mutant: has_body always True, or the line of the argument"""
    code = ('namespace n {\nextern "C" void ABSL_INTERNAL_C_SYMBOL(\n    AbslFoo)(int a, int b) {\n  return;\n}\n'
            "void ABSL_INTERNAL_C_SYMBOL(AbslBar)(int);\nclass C {\n  M_NAME(get)() { return; }\n};\n}\n")
    assert [(f.name, f.qualified, f.line, f.kind, f.container, f.has_body, f.parameters, f.linkage, f.macro_name)
            for f in cpp_symbols(code + AFTER).functions] == [
        ("ABSL_INTERNAL_C_SYMBOL(AbslFoo)", "n::ABSL_INTERNAL_C_SYMBOL(AbslFoo)", 2, "function", "", True, 2, "C",
         True),
        ("ABSL_INTERNAL_C_SYMBOL(AbslBar)", "n::ABSL_INTERNAL_C_SYMBOL(AbslBar)", 6, "function", "", False, 1,
         "external", True),
        ("M_NAME(get)", "n::C::M_NAME(get)", 8, "method", "n::C", True, 0, "inline", True),
        ("after", "after", 12, "function", "", True, 0, "external", False)]


def test_a_macro_made_name_takes_no_part_in_duplicates():
    """N2: the macro text is no name the one-definition rule sees. Mutant: the record is a free function with a body"""
    function = cpp_symbols("void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int a) {}\n").functions[0]
    assert function.macro_name and function.has_body and function.linkage == "external"
    assert not takes_part_in_duplicates(function)


def test_a_parenthesized_declarator_names_the_function():
    """behaviour-C 3: int (R::min)() and result_type(max)() const (the Windows min/max guard). Mutant: the type
    before the parentheses names the function"""
    code = ("struct R {\n  static int (min)();\n  result_type(max)() const { return 0; }\n"
            "  static constexpr result_type(min)() { return 1; }\n};\nint (R::min)() { return 0; }\n")
    assert [(f.name, f.kind, f.container, f.out_of_line, f.has_body, f.line) for f in
            cpp_symbols(code + AFTER).functions] == [
        ("min", "method", "R", False, False, 2), ("max", "method", "R", False, True, 3),
        ("min", "method", "R", False, True, 4), ("min", "method", "R", True, True, 6),
        ("after", "function", "", False, True, 8)]


@pytest.mark.parametrize("first,second,expected", [
    ("!A || B", "A || B", False),
    ("!A > 1", "A > 1", False),
    ("!A && B", "A || B", False),
    ("!A && B", "A && B", True),  # item 18: the conjunct !A negates the conjunct A
    ("!defined(A) || defined(B)", "defined(A) || defined(B)", False),
    ("!(A || B)", "A || B", True),
    ("!(A) || B", "A || B", False),
    ("!!X", "!X", True),
    ("!X", "X", True),
    ("! defined(X)", "defined(X)", True),
])
def test_a_leading_not_negates_a_single_atom_only(first, second, expected):
    """Addendum 8 item 1: ! negates the whole condition only when what follows is one atom (defined(X), an
    identifier, a parenthesized group). Mutant: stripping the ! from the whole condition makes !A || B the negation
    of A || B"""
    assert cpp_gates_exclusive(((1, 0, first),), ((5, 0, second),)) is expected
    assert cpp_gates_exclusive(((5, 0, second),), ((1, 0, first),)) is expected


GATE_SHAPES = {
    # robustness 3: nested outer parentheses peeled in one pass
    "outer-parentheses": lambda n: ([(1, 0, "(" * (n // 2) + "A" + ")" * (n // 2))],
                                    [(2, 0, "!(" + "(" * (n // 2) + "B" + ")" * (n // 2) + ")")]),
    # robustness 8: every frame normalized once, rule (b) by set lookups (exclusive only at the last frames)
    "many-frames": lambda n: ([(k, 0, f"!defined(A{k}) && !defined(B{k})") for k in range(n // 60)] +
                              [(k, 0, f"!defined(E{k})") for k in range(n // 60)] + [(0, 0, "X")],
                              [(k, 0, f"defined(C{k}) || defined(D{k})") for k in range(n // 60)] +
                              [(k, 0, f"!defined(F{k})") for k in range(n // 60)] + [(0, 0, "!X")]),
    "long-atoms": lambda n: ([(k, 0, " && ".join(f"!defined(A{m})" for m in range(n // 960))) for k in range(64)],
                             [(k, 0, " || ".join(f"defined(B{m})" for m in range(n // 960))) for k in range(64)]),
}


@pytest.mark.parametrize("kind", sorted(GATE_SHAPES))
def test_cpp_gates_exclusive_is_linear(kind):
    """Four times the text takes at most eight times as long (fastest of five runs, baseline at least 100 ms).
    Mutants: peeling one pair per scan of the condition; comparing every frame with every frame"""
    def run(n):
        return _best(lambda: cpp_gates_exclusive(*GATE_SHAPES[kind](n)))
    small, large = run(1 << 15), run(1 << 17)
    assert large < 8 * max(small, 0.1), f"{kind}: 32K took {small:.4f}s, 128K took {large:.4f}s"


QUALIFIER_CHAINS = {
    "function": lambda n: "void " + "::".join(["a"] * (n // 3)) + "() {}\n",
    "constant": lambda n: "const int " + "a::" * (n // 3) + "x = 1;\n",
}


@pytest.mark.parametrize("kind", sorted(QUALIFIER_CHAINS))
def test_qualifier_chains_are_linear(kind):
    """robustness 4: an out-of-line qualifier chain is built by append and one reverse (128K and 512K, as the cost
    of the insert at the front shows only there). Mutant: insert(0, ...) per qualifier. The chains are names of more
    than 256 segments, refused as too heavy to walk once built (the lead's ruling (B) of 2026-12-18): the chain is
    built before the refusal, which is what is measured"""
    assert _refused(QUALIFIER_CHAINS[kind](1 << 17)), kind
    small, large = _best(_read, QUALIFIER_CHAINS[kind](1 << 17)), _best(_read, QUALIFIER_CHAINS[kind](1 << 19))
    assert large < 8 * max(small, 0.1), f"{kind}: 128K took {small:.4f}s, 512K took {large:.4f}s"


@pytest.mark.parametrize("shape", [
    lambda n: "struct S {\n" * n + "};\n" * n,
    lambda n: "namespace n {\n" * n + "void f();\n" + "}\n" * n,
    lambda n: "struct S { int x;\n" * n,
    lambda n: "class C {\n public:\n  static const int k = 1;\n" * n + "};\n" * n,
])
def test_deep_type_and_namespace_nesting_takes_memory_linear_in_its_depth(shape):
    """robustness 5: the qualified path keeps at most MAX_NESTING_DEPTH (64) segments, so neither the frames nor the
    records hold a path that grows with the depth. Mutant: an unbounded path is quadratic in memory. The nested types
    of 500 and 2,000 levels build more than 16 characters of qualified names a byte and are refused as too heavy to
    walk (the lead's ruling (B) of 2026-12-18); the memory until the refusal is measured"""
    small, large = _peak(shape(500)), _peak(shape(2000))
    assert large < 8 * small, f"500 deep: {small} bytes, 2000 deep: {large} bytes"


def test_the_qualified_path_keeps_the_outermost_64_segments():
    code = "namespace n {\n" * 70 + "struct T {};\n" + "}\n" * 70 + "struct U {};\n"
    deep, outer = cpp_symbols(code).types
    assert deep.qualified == "::".join(["n"] * 64 + ["T"]) and outer.qualified == "U"
    nested = "struct S {\n" * 66 + "};\n" * 66
    last = cpp_symbols(nested).types[-1]
    assert last.qualified == "::".join(["S"] * 65) and last.container == "::".join(["S"] * 64)


@pytest.mark.parametrize("depth,truncated", [(64, False), (65, True)])
def test_the_if_depth_cap_is_64(depth, truncated):
    """tdd 6: the cap driven from source, at 64 and 65 nested #if (written as numbers, not as MAX_IF_DEPTH).
    Mutant: a cap of 10**6 records 65 frames"""
    code = "#if A\n" * depth + "class C {};\n" + "#endif\n" * depth + "class D {};\n"
    deep, outer = cpp_symbols(code).types
    if truncated:
        assert len(deep.gates) == 65 and deep.gates[-1] == GATES_TRUNCATED
    else:
        assert len(deep.gates) == 64 and deep.gates[-1] == (64, 0, "A")
    assert outer.gates == ()
