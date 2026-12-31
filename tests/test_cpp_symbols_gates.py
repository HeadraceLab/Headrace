"""The C++ recognizer (cpp_symbols): the #if stack, the exclusive gates, the first-branch rule, the
macro lines before an #if, the #elif gates, the high-water mark and the frame restore (split out of
tests/test_cpp_symbols.py, whose docstring describes the rules)."""
import pytest

from headrace.cpp_symbols import GATES_TRUNCATED, MAX_IF_DEPTH, cpp_gates_exclusive, cpp_symbols

from _cpp_symbols import _names, _types, AFTER


# ---------- the #if stack (D4, D5, R6, RB-4) ----------

def test_gates_once_per_branch():
    code = ("#ifdef _WIN32\nint win();\n#elif defined(__linux__)\nint lin();\n#else\nint other();\n#endif\n"
            "#ifndef X\nint nx();\n#else\nint x();\n#endif\n#if A\nint a();\n#else\nint na();\n#endif\n")
    assert [(f.name, f.gates) for f in cpp_symbols(code).functions] == [
        ("win", ((1, 0, "defined(_WIN32)"),)), ("lin", ((1, 1, "!defined(_WIN32) && defined(__linux__)"),)),
        ("other", ((1, 2, "!defined(_WIN32) && !defined(__linux__)"),)), ("nx", ((8, 0, "!defined(X)"),)),
        ("x", ((8, 1, "defined(X)"),)), ("a", ((13, 0, "A"),)), ("na", ((13, 1, "!(A)"),))]


@pytest.mark.parametrize("guard", ["#ifndef APP_H\n#define APP_H\n", "#if !defined(APP_H)\n// a comment\n\n#define APP_H\n",
                                   "#if !defined APP_H\n#define APP_H 1\n"])
def test_an_include_guard_leaves_the_gate_stack(guard):
    """Addendum 6 item 7: #ifndef X or #if !defined(X) immediately followed by #define X is an include guard, no
    gate; the gates inside it start below it. Mutant: the guard kept as a frame gives every record its frame"""
    code = guard + "#ifdef APP_HEADER_ONLY\n#include \"app-inl.h\"\n#endif\nvoid f();\n#endif\n"
    symbols = cpp_symbols(code)
    line = guard.count("\n") + 1
    assert [(i.path, i.gates) for i in symbols.includes] == [("local:app-inl.h", ((line, 0, "defined(APP_HEADER_ONLY)"),))]
    assert symbols.functions[0].gates == ()


@pytest.mark.parametrize("code", [
    "#ifndef APP_H\nvoid g();\n#define APP_H\nvoid f();\n#endif\n",
    "#ifndef APP_H\n#define OTHER_H\nvoid f();\n#endif\n",
    "#ifdef APP_H\n#define APP_H\nvoid f();\n#endif\n",
    "#if !defined(APP_H) && X\n#define APP_H\nvoid f();\n#endif\n",
])
def test_a_gate_that_is_no_include_guard_stays(code):
    """Code before the #define, another macro, #ifdef and a compound condition are gates"""
    assert cpp_symbols(code).functions[-1].gates != ()


def test_the_else_branch_of_an_include_guard_is_a_gate():
    code = "#ifndef APP_H\n#define APP_H\nvoid f();\n#else\nvoid g();\n#endif\n"
    assert [(f.name, f.gates) for f in cpp_symbols(code).functions] == [("f", ()), ("g", ((1, 1, "defined(APP_H)"),))]


@pytest.mark.parametrize("prefix,suffix", [("", ""), ("#if OUTER\n", "#endif\n")])
def test_the_else_branch_restores_the_depth(prefix, suffix):
    """Mutant: no restore at #else leaves the walk one block deep and after() unrecorded"""
    code = prefix + "#ifdef A\nvoid f() {\n#else\nvoid f(int) {\n#endif\n}\n" + suffix
    assert _names(code + AFTER) == ["f", "f", "after"]
    complete = prefix + "#ifdef A\nvoid f() {}\n#else\nvoid f(int) {}\n#endif\n" + suffix
    assert _names(complete + AFTER) == ["f", "f", "after"]


def test_directives_inside_heads():
    """R6: the three json shapes, each with a function after it"""
    initializers = ("class A {\n  A(int x)\n#ifdef JSON_X\n      : m_x(x), m_y(1)\n#else\n      : m_x(x)\n#endif\n"
                    "  {}\n  void after1() {}\n};\n")
    assert [(f.name, f.has_body) for f in cpp_symbols(initializers + AFTER).functions] == [
        ("A", True), ("after1", True), ("after", True)]
    tail = ("struct B {\n  template <typename T>\n  T get() const\n#ifdef X\n  = delete;\n#else\n  { return T(); }\n"
            "#endif\n  void after2() {}\n};\n")
    assert _names(tail + AFTER) == ["get", "after2", "after"]
    bases = ("template <typename J>\nstruct from_json_fn\n#ifdef JSON_HAS\n    : base_a\n#else\n    : base_b\n#endif\n"
             "{\n  void member() {}\n};\n")
    assert _types(bases + AFTER) == [("from_json_fn", "struct")]
    assert _names(bases + AFTER) == ["member", "after"]


def test_a_later_branch_of_an_if_opened_in_a_head_is_passed_over():
    """R6: the first branch is the head's. Mutant: reading both branches counts three parameters"""
    code = "void f(int a\n#ifdef X\n, int b\n#else\n, long b\n#endif\n) {}\n"
    assert [(f.name, f.parameters) for f in cpp_symbols(code + AFTER).functions] == [("f", 2), ("after", 0)]


def test_if_0_holding_an_unbalanced_brace():
    assert _names("#if 0\nvoid old() {\n#endif\nvoid kept() {}\n" + AFTER) == ["kept", "after"]


def test_nesting_past_64_is_truncated():
    depth = MAX_IF_DEPTH + 3
    code = "".join(f"#if C{d}\n" for d in range(depth)) + "void deep();\n" + "#endif\n" * depth + "void out();\n"
    deep, out = cpp_symbols(code).functions
    assert len(deep.gates) == MAX_IF_DEPTH + 1 and deep.gates[-1] == GATES_TRUNCATED and out.gates == ()


def test_records_under_one_stack_share_one_tuple():
    a, b = cpp_symbols("#if A\nvoid a();\nvoid b();\n#endif\n").functions
    assert a.gates is b.gates


def test_an_unbalanced_endif_is_ignored_and_an_open_if_closes_at_the_end():
    assert [(f.name, f.gates) for f in cpp_symbols("#endif\nvoid f();\n#if A\nvoid g();\n").functions] == [
        ("f", ()), ("g", ((3, 0, "A"),))]


def test_a_continued_comment_before_a_function():
    assert _names("// a comment \\\nvoid hidden();\nvoid shown();\n") == ["shown"]


# ---------- exclusive gates (R29) ----------

@pytest.mark.parametrize("first,second,expected", [
    (((1, 0, "defined(_WIN32)"),), ((1, 1, "!defined(_WIN32)"),), True),
    # Addendum 9: no rule for two branches of one #if (rule (a) is removed); #if V == 1 / #elif V == 2 is not read
    (((1, 0, "V == 1"),), ((1, 1, "V == 2"),), False),
    (((1, 0, "X"),), ((5, 1, "!X"),), True),
    (((1, 0, "A && B"),), ((5, 1, "!(A && B)"),), True),
    (((1, 0, "defined(_WIN32)"),), ((5, 0, "defined(__linux__)"),), True),
    (((1, 0, "defined(_WIN32)"),), ((5, 0, "defined(_WIN64)"),), False),
    (((1, 0, "defined(__linux__)"),), ((5, 0, "defined(__APPLE__) || defined(_WIN32)"),), True),
    (((1, 0, "defined(__linux__)"),), ((5, 0, "defined(__APPLE__) || defined(__FreeBSD__)"),), False),
    (((1, 0, "!defined(A) && !defined(B)"),), ((5, 0, "defined(A) || defined(B)"),), True),
    (((1, 0, "!defined(A) &&\n    !defined(B)"),), ((5, 0, "defined(B)  ||  defined(A)"),), True),
    (((1, 0, "defined(__ANDROID__)"),), ((5, 0, "defined(__linux__)"),), False),
    (((1, 0, "A"), (2, 0, "B")), ((1, 0, "A"), (7, 0, "!B")), True),
    # Addendum 6 item 7: rule (b) holds between any frame of one and any frame of the other, whatever the others
    (((1, 0, "A"), (2, 0, "B")), ((1, 0, "C"), (7, 0, "!B")), True),
    (((1, 0, "defined(G)"), (2, 0, "defined(X)")), ((5, 0, "!defined(X)"),), True),
    (((5, 0, "!defined(X)"),), ((1, 0, "defined(G)"), (2, 0, "defined(X)")), True),
    (((1, 0, "!defined(A) && !defined(B)"),), ((1, 0, "C"), (3, 0, "D"), (9, 1, "defined(B) || defined(A)")),
     True),
    # ... but rule (c) only at the depths where the shallower frames agree
    (((1, 0, "A"), (2, 0, "defined(_WIN32)")), ((1, 0, "C"), (7, 0, "defined(__linux__)")), False),
    (((1, 0, "A"), (2, 0, "B")), ((1, 0, "C"), (2, 1, "!B2")), False),
    (((1, 0, "A"), (2, 0, "B")), ((1, 0, "C"), (7, 0, "D")), False),
    ((), ((1, 0, "A"),), False),
    ((GATES_TRUNCATED,), ((1, 0, "A"),), True),
])
def test_cpp_gates_exclusive(first, second, expected):
    assert cpp_gates_exclusive(first, second) is expected
    with pytest.raises(TypeError):  # Addendum 10 item 1: the same_file parameter is gone
        cpp_gates_exclusive(first, second, True)


# ---------- round 2, N1: the first-branch rule holds only while the statement is unfinished (Addendum 11) ----------

COMPARE_HEAD = ("namespace absl {\nABSL_NAMESPACE_BEGIN\n\n#ifdef ABSL_USES_STD_ORDERING\n\nusing std::partial_ordering;\n"
                "using std::strong_ordering;\nusing std::weak_ordering;\n\n#else\n\nnamespace compare_internal {\n\n"
                "using value_type = int8_t;\n\nclass OnlyLiteralZero {\n public:\n"
                "  constexpr OnlyLiteralZero(int n) {}\n};\n\n}  // namespace compare_internal\n\n"
                "class partial_ordering {\n public:\n  bool ok() const { return true; }\n};\n\n#endif\n"
                "void after_endif() {}\nABSL_NAMESPACE_END\n}  // namespace absl\n")


@pytest.mark.parametrize("code,functions,types", [
    ("namespace absl {\nABSL_NAMESPACE_BEGIN\n#ifdef X\nvoid a() {}\n#else\nvoid b() {}\n#endif\nvoid c() {}\n}\n",
     ["absl::a", "absl::b", "absl::c"], []),
    ("class W : public QObject { Q_OBJECT\n#ifdef X\nvoid a();\n#else\nvoid b();\n#endif\nvoid c(); };\n",
     ["W::a", "W::b", "W::c"], ["W"]),
    ("GTEST_DISABLE_DEPRECATED_POP_()\n#ifdef WIN\nvoid Abort();\n#else\ninline void Abort() { abort(); }\n#endif\n"
     "void c() {}\n", ["Abort", "Abort", "c"], []),
    ("template <typename T>\n#if C\nvoid f(T) {}\n#else\nvoid f(T, int) {}\n#endif\nvoid c() {}\n",
     ["f", "f", "c"], []),
    ("template <typename... Args>\n#if C\nusing A = x;\n#else\nusing A = y;\n#endif\nvoid c() {}\n", ["c"],
     ["A", "A"]),
    ("template <typename T>\n#if C\nstruct S {};\n#else\nstruct S { int x; };\n#endif\nvoid c() {}\n", ["c"],
     ["S", "S"]),
    (COMPARE_HEAD, ["absl::compare_internal::OnlyLiteralZero::OnlyLiteralZero", "absl::partial_ordering::ok",
                    "absl::after_endif"],
     ["value_type", "OnlyLiteralZero", "partial_ordering"]),
])
def test_after_a_finished_statement_every_branch_of_an_if_is_read(code, functions, types):
    """N1 (round 2): an #if met while a head was pending (a macro line without ;, the lookahead after it, or a
    template head) whose first branch finished the statement has its #else branch read as new statements, as before
    the first-branch rule. Mutant: passing over every later branch of an #if opened in a head loses b, the second
    overload, the second alias and the whole #else of compare.h"""
    symbols = cpp_symbols(code + AFTER)
    assert [f.qualified for f in symbols.functions] == functions + ["after"]
    assert [t.name for t in symbols.types] == types


def test_the_else_branch_after_a_finished_statement_carries_its_gate():
    """N1: the #else branch read again carries the negated gate, and the gate ends at #endif. Mutant: the frames of
    the first branch kept at #else"""
    code = "namespace n {\nNS_BEGIN\n#ifdef X\nvoid a() {}\n#else\nvoid b() {}\n#endif\nvoid c() {}\n}\n"
    assert [(f.qualified, f.gates) for f in cpp_symbols(code).functions] == [
        ("n::a", ((3, 0, "defined(X)"),)), ("n::b", ((3, 1, "!defined(X)"),)), ("n::c", ())]


def test_a_split_initializer_finished_in_the_first_branch_reads_the_else_branch():
    """N1 with Stockfish's nnue_embed.cpp shape: the initializer's statement ends in the first branch, so the #else
    branch is read as new statements and its constant is recorded under its own gate. Mutant: the pass-over keeps
    only the first padding"""
    code = ("extern const unsigned char data[] =\n#ifdef __has_embed\n{\n 1\n};\nconst unsigned int padding = 0;\n"
            "#else\n#include \"dump.inc\"\n;\nconst unsigned int padding = 1;\n#endif\n"
            "const unsigned int kSize = 4;\n")
    assert [(c.name, c.gates) for c in cpp_symbols(code + AFTER).constants] == [
        ("padding", ((2, 0, "defined(__has_embed)"),)), ("padding", ((2, 1, "!defined(__has_embed)"),)),
        ("kSize", ())]
    assert _names(code + AFTER) == ["after"]


# ---------- follow-up item 17: a bare all-caps macro line followed by an #if is a statement of its own ----------

@pytest.mark.parametrize("first,types,constants,functions", [
    ("class A1 {};", ["A1", "Z"], [], []),
    ("struct A1 { int m(); };", ["A1", "Z"], [], ["n::A1::m"]),
    ("enum class A1 { k };", ["A1", "Z"], ["k"], []),
    ("using A1 = int;", ["A1", "Z"], [], []),
    ("constexpr int kA1 = 1;", ["Z"], ["kA1"], []),
    ("template <class T> class A1 {};", ["A1", "Z"], [], []),
    ("void a1() {}", ["Z"], [], ["n::a1"]),
])
def test_a_bare_macro_line_before_an_if_keeps_the_first_branch(first, types, constants, functions):
    """Item 17 (L4): an all-caps identifier that starts a statement and is followed by a directive is a macro line
    of its own (the N1 rule applied to the first branch), so the first branch's type, alias or constant is read as a
    new statement. Mutant: without the rule ABSL_NAMESPACE_BEGIN swallows class A1 as a variable's type"""
    code = "namespace n {\nABSL_NAMESPACE_BEGIN\n#ifdef X\n%s\n#endif\nclass Z {};\n}\n" % first
    symbols = cpp_symbols(code + AFTER)
    assert [t.name for t in symbols.types] == types
    assert [c.name for c in symbols.constants] == constants
    assert [f.qualified for f in symbols.functions] == functions + ["after"]
    if types[0] == "A1":
        assert symbols.types[0].gates == ((3, 0, "defined(X)"),)


@pytest.mark.parametrize("before", ["template <class T> FOO", "static FOO", "inline FOO"])
def test_a_macro_that_does_not_start_its_statement_is_no_macro_line(before):
    """Review round 1, tdd M5: the item-17 rule reads an all-caps identifier followed by a directive as a macro line
    only when it starts the statement; after template <...>, static or inline it belongs to the head being read, so
    the first branch is not read as a new statement (no C) and the walk goes on after the #endif. Mutant: the
    statement-start guard dropped records C"""
    symbols = cpp_symbols(f"{before}\n#ifdef A\nclass C {{}};\n#endif\nint after() {{ return 0; }}\n")
    assert [t.name for t in symbols.types] == [] and [f.name for f in symbols.functions] == ["after"]


def test_abseil_and_fmt_shapes_after_a_bare_macro_line():
    """Item 17: abseil's StatusCode and BadStatusOrAccess and fmt's as_identifiers_t are recovered"""
    status = ("namespace absl {\nABSL_NAMESPACE_BEGIN\n\n#ifdef ABSL_X\nenum class StatusCode : int {\n  kOk = 0,\n};"
              "\n#endif\n\nclass ABSL_MUST_USE_RESULT Status final {\n};\nABSL_NAMESPACE_END\n}\n")
    assert [t.qualified for t in cpp_symbols(status).types] == ["absl::StatusCode", "absl::Status"]
    statusor = ("namespace absl {\nABSL_NAMESPACE_BEGIN\n#if defined(ABSL_X)\n"
                "class BadStatusOrAccess : public std::exception {\n public:\n  explicit BadStatusOrAccess(int s);\n"
                "};\n#endif\nABSL_NAMESPACE_END\n}\n")
    assert [t.qualified for t in cpp_symbols(statusor).types] == ["absl::BadStatusOrAccess"]
    fmt = ("FMT_BEGIN_NAMESPACE\n#if FMT_USE_NONTYPE_TEMPLATE_ARGS\ntemplate <typename T, typename... Args>\n"
           "using as_identifiers_t = int;\n#endif\nFMT_END_NAMESPACE\n")
    assert [t.name for t in cpp_symbols(fmt).types] == ["as_identifiers_t"]


# ---------- follow-up item 18: an #elif gate holds the negation of every earlier condition ----------

def test_an_elif_gate_negates_the_earlier_conditions():
    """Item 18: an #elif frame's condition is the negation of each earlier condition of its chain and its own
    condition, joined with &&, as an #else is written; an own condition with || is parenthesized. Mutant: the own
    condition alone"""
    code = ("#if A\nint a();\n#elif B\nint b();\n#elif C || D\nint c();\n#elifdef E\nint e();\n#elifndef F\n"
            "int f();\n#else\nint g();\n#endif\n")
    assert [(f.name, f.gates) for f in cpp_symbols(code).functions] == [
        ("a", ((1, 0, "A"),)), ("b", ((1, 1, "!(A) && B"),)), ("c", ((1, 2, "!(A) && !(B) && (C || D)"),)),
        ("e", ((1, 3, "!(A) && !(B) && !(C || D) && defined(E)"),)),
        ("f", ((1, 4, "!(A) && !(B) && !(C || D) && !defined(E) && !defined(F)"),)),
        ("g", ((1, 5, "!(A) && !(B) && !(C || D) && !defined(E) && defined(F)"),))]
    # review round 1, tdd L5: an own condition with ?: is parenthesized too
    ternary = cpp_symbols("#if A\nint a();\n#elif B ? C : D\nint b();\n#endif\n").functions[1].gates
    assert ternary == ((1, 1, "!(A) && (B ? C : D)"),)


def test_an_elif_gate_negates_at_most_eight_earlier_conditions():
    """Review round 1 H1: an #elif gate carries the negation of the earlier conditions of its chain while there are
    at most eight of them; beyond that cap it carries its own condition only, as before item 18, so a long chain's
    gate strings stay bounded. Mutant: no cap"""
    code = "#if C0\nint f0();\n" + "".join(f"#elif C{i}\nint f{i}();\n" for i in range(1, 12)) + "#endif\n"
    gates = {f.name: f.gates[0][2] for f in cpp_symbols(code).functions}
    assert gates["f8"] == " && ".join(f"!(C{i})" for i in range(8)) + " && C8"
    assert gates["f9"] == "C9" and gates["f11"] == "C11"


def test_a_long_elif_chain_keeps_its_gate_text_linear():
    """Review round 1 H1, the reviewer's shape: n #elif defined(COND_i) branches each holding a function; the gate
    text of all records together stays within a small multiple of the source (on 3e6c081 it grew with n squared:
    44 M characters for 80 KB)"""
    code = "#if defined(COND_0)\nvoid f0() {}\n" + "".join(
        f"#elif defined(COND_{i})\nvoid f{i}() {{}}\n" for i in range(1, 2000)) + "#endif\n"
    functions = cpp_symbols(code).functions
    assert len(functions) == 2000
    assert sum(len(gate[2]) for f in functions for gate in f.gates) < 4 * len(code)


@pytest.mark.parametrize("first,second,expected", [
    # rule (b): a conjunct of an && negates a condition (or a conjunct) of the other stack
    ("A", "!(A) && B", True),
    ("defined(X)", "!defined(X) && defined(Y)", True),
    ("B", "!(A) && B", False),
    ("C && A", "!(A) && B", True),
    ("A || B", "!(A || B) && C", True),
    ("A || B", "!(A) && B", False),
    # rule (c): a platform atom among the conjuncts is the frame's platform
    ("defined(__APPLE__)", "!defined(_WIN32) && defined(__linux__)", True),
    ("defined(__linux__)", "!defined(_WIN32) && defined(__linux__)", False),
    ("defined(_WIN32) || defined(__APPLE__)", "!defined(_WIN64) && defined(__linux__)", True),
    ("!defined(_WIN32) && defined(__APPLE__)", "!defined(_WIN32) && defined(__linux__)", True),
    ("defined(_WIN64)", "!defined(__linux__) && defined(_WIN32)", False),
])
def test_elif_gates_stay_exclusive(first, second, expected):
    """Item 18: rule (b) tests the conjuncts of an && against the other stack, and rule (c) reads a platform atom
    among the conjuncts, so the elif branches stay exclusive with what their own condition excluded before.
    Mutant: rule (c) on the whole condition only"""
    assert cpp_gates_exclusive(((1, 0, first),), ((5, 1, second),)) is expected
    assert cpp_gates_exclusive(((5, 1, second),), ((1, 0, first),)) is expected


def test_the_branches_of_an_elif_chain_are_exclusive_across_files():
    """Item 18: a record under #ifdef _WIN32 ... #elif defined(__linux__) against #ifdef __APPLE__ and #ifdef _WIN32
    of another file"""
    chain = cpp_symbols("#ifdef _WIN32\nstruct W {};\n#elif defined(__linux__)\nstruct L {};\n#endif\n").types
    apple = cpp_symbols("#ifdef __APPLE__\nstruct L {};\n#endif\n").types[0].gates
    win = cpp_symbols("#ifdef _WIN32\nstruct L {};\n#endif\n").types[0].gates
    linux = cpp_symbols("#ifdef __linux__\nstruct L {};\n#endif\n").types[0].gates
    assert cpp_gates_exclusive(chain[1].gates, apple) and cpp_gates_exclusive(chain[1].gates, win)
    assert not cpp_gates_exclusive(chain[1].gates, linux)
    assert cpp_gates_exclusive(chain[0].gates, chain[1].gates)


# ---------- follow-up item 20: the walk-level high-water mark and the jump table ----------

SECTION_SPLIT = 'TEST(A, b) {\n  SECTION("x"\n#ifdef X\n  , 1\n#else\n  , 2 {\n#endif\n  );\n}\nvoid after() {}\n'
SECTION_INCLUDE = 'TEST(A, b) {\n  SECTION("x"\n#include "a.h"\n  );\n  x();\n}\nvoid after() {}\n'


def test_the_walk_jumps_over_a_branch_a_section_head_passed_over():
    """Item 20: a section head whose argument list holds an #if/#else and is not followed by { is read again token by
    token by the walk; at the #else the walk takes the jump table to the #endif, so the { of the passed-over branch
    opens nothing. Mutant: without the walk-level jump the { swallows after() and the #ifdef is read twice"""
    symbols = cpp_symbols(SECTION_SPLIT)
    assert [(f.qualified, f.kind, f.gates) for f in symbols.functions] == [
        ("A.b", "test", ()), ("after", "function", ())]


def test_the_walk_reads_each_directive_once_after_a_section_head():
    """Item 20: the walk-level high-water mark: the directives inside the section head's arguments were read by the
    head, and the walk passes over them. Mutant: without the mark the include is recorded twice and the #ifdef of
    SECTION_SPLIT leaves its gate open on after()"""
    assert [i.path for i in cpp_symbols(SECTION_INCLUDE).includes] == ["local:a.h"]
    assert [(f.qualified, f.gates) for f in cpp_symbols(SECTION_SPLIT).functions][-1] == ("after", ())


# ---------- follow-up item 29 (L2): the frame restore of an #if that becomes an ordinary one ----------

@pytest.mark.parametrize("code,functions,types", [
    ("template <class T>\n#if C\nvoid f(T);\nnamespace a {\n#else\nnamespace b {\n#endif\nvoid h() {}\n}\n",
     [("f", ((2, 0, "C"),)), ("a::h", ())], []),
    ("template <class T>\n#if C\nvoid f(T);\nstruct S {\n#else\nstruct T {\n#endif\n  void m();\n};\n",
     [("f", ((2, 0, "C"),)), ("S::m", ())], ["S", "T"]),
    ("namespace n {\ntemplate <class T>\n#ifdef X\nvoid g(T);\nnamespace a {\n#else\nnamespace b {\n#endif\n"
     "void h() {}\n}\nvoid k() {}\n}\n",
     [("n::g", ((3, 0, "defined(X)"),)), ("n::a::h", ()), ("n::k", ())], []),
])
def test_an_if_opened_in_a_finished_template_head_restores_the_frames_at_the_if(code, functions, types):
    """Item 29 (L2): a template head whose statement finished in the first branch makes its #if an ordinary one
    (opened_in_head): the #else branch is read from the frames at the #if (gate[4] = gate[8]) and the #if is no
    longer treated as opened in a head (gate[6] = False), so the namespace or class opened in the first branch holds
    what follows the #endif, and the gate ends there. Mutants: without the restore h lands in a::b, without the
    reset the second branch's namespace is lost"""
    symbols = cpp_symbols(code + AFTER)
    assert [(f.qualified, f.gates) for f in symbols.functions] == functions + [("after", ())]
    assert [t.name for t in symbols.types] == types
