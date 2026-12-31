"""Functions and variables in the C++ declaration walk (cpp_walk_functions.py): methods with their tails, operators
and conversions (operator_function), the name candidate of a parenthesis and what it names (name_before,
function_named), constant variables, and the tail of a function head (function_tail) (self-compliance design A-cpp,
section 2.1 and the cuts of declaration and function in section 3)."""
from headrace.cpp_symbols import _walked, cpp_symbols
from headrace.cpp_walk_functions import _Functions

from test_cpp_walk_directives import _fresh

CLASS = ("class A { public: int f(int) const noexcept override; bool operator==(const A&) const; "
         "operator bool() const; };\n")


def test_a_method_tail_with_override_is_read():
    """Planted change: override in the tail not recorded"""
    walk, _ = _walked(CLASS)
    assert isinstance(walk, _Functions)
    f = cpp_symbols(CLASS).functions[0]
    assert (f.qualified, f.kind, f.parameters, f.override, f.has_body, f.access) == (
        "A::f", "method", 1, True, False, "public")


def test_operators_and_conversions_are_named_by_their_symbol_or_type():
    """Planted change: a conversion operator recorded as an operator"""
    assert [(f.name, f.kind) for f in cpp_symbols(CLASS).functions[1:]] == [
        ("operator==", "operator"), ("operator bool", "conversion")]


def test_constant_variables_are_recorded_with_their_kind():
    """Planted change: every variable read as constexpr"""
    symbols = cpp_symbols("static const int kMax = 3;\nint counter = 0;\nconstexpr double kPi = 3.14;\n")
    assert [(c.name, c.kind) for c in symbols.constants] == [("kMax", "const"), ("kPi", "constexpr")]
    assert symbols.functions == []


def _tail(code: str):
    """function_tail from the token after the first ) of code: the index it stops at, the text there, whether
    override or final stood in the tail, and the number of tokens"""
    walk = _fresh(code)
    close = [token.text for token in walk.tokens].index(")")
    return walk.function_tail(close + 1) + (walk.n,)


def test_a_function_tail_stops_at_a_body_or_at_the_end_of_a_declaration():
    """function_tail, the stops that end a function head: {, ;, } and the end of the input. Planted changes: override
    or final not noted; the end of the input reported as a ;"""
    assert _tail("int f() const override {}") == (6, "{", True, 8)
    assert _tail("void f() final;") == (5, ";", True, 6)
    assert _tail("void f() }") == (4, "}", False, 5)
    assert _tail("void f() &&") == (6, "", False, 6)


def test_a_function_tail_stops_at_an_equals_sign_and_at_a_stray_separator():
    """function_tail, the stops that end the head without a body: = (= default, = delete, = 0), and a , or ) that
    makes the head no function. Planted changes: = not a stop; ) not a stop"""
    assert _tail("W() = default;") == (3, "=", False, 6)
    assert _tail("int f(int));") == (5, ")", False, 7)
    assert _tail("int f(int), g;") == (5, ",", False, 8)


def test_a_function_tail_passes_over_a_trailing_return_type_and_an_initializer_list():
    """function_tail reads through noexcept(...), -> T (its template arguments included), try and a constructor's
    initializer list to the body. Planted change: -> not read as the start of a trailing return type"""
    assert _tail("auto f() -> std::map<int, int> {}") == (13, "{", False, 15)
    assert _tail("void f() noexcept(true) -> int try : a(1) {}") == (16, "{", False, 18)


def test_function_takes_the_way_its_tail_ends():
    """function after function_tail: at = the function is recorded without a body and its statement passed over; at
    { it is recorded with a body, whose frame it opens. Planted changes: the = way not taken (the walk would go on at
    the =); the body's frame not opened"""
    walk = _fresh("W() = default; int x;")
    assert walk.function(0, 1, "W", "function", 0, set(), [], None, False, False) == 6
    assert [(record.fields["name"], record.fields["has_body"]) for record in walk.records] == [("W", False)]
    walk = _fresh("void f() {} int x;")
    assert walk.function(1, 2, "f", "function", 0, set(), [], None, False, False) == 5
    assert [(record.fields["name"], record.fields["has_body"]) for record in walk.records] == [("f", True)]
    assert walk.frames.kind == "block"


def _records(walk) -> list:
    return [(record.kind, record.fields["name"], record.fields["kind"]) for record in walk.records]


def test_an_operator_function_is_named_by_its_symbol_or_by_its_type():
    """operator_function. Planted changes: a symbol operator named with a space; a conversion operator recorded as an
    operator; an operator with no parameter list recorded (with no ( at all, the statement is passed over
    from the same place either way)"""
    walk = _fresh("bool operator==(const A&) const; int x;")
    assert walk.text(walk.operator_function(1, 0, set(), [], None, False, False)) == "int"
    assert _records(walk) == [("function", "operator==", "operator")]
    walk = _fresh("operator bool() const; int x;")
    assert walk.text(walk.operator_function(0, 0, set(), [], None, False, False)) == "int"
    assert _records(walk) == [("function", "operator bool", "conversion")]
    walk = _fresh("int operator+ x; int y;")
    assert walk.operator_function(1, 0, set(), [], None, False, False) == 5 and _records(walk) == []
    walk = _fresh("int operator x; int y;")
    assert walk.operator_function(1, 0, set(), [], None, False, False) == 4 and _records(walk) == []


def test_the_name_candidate_of_a_parenthesis_is_the_token_before_it_or_before_its_template_arguments():
    """name_before. Planted change: template arguments before the ( not making a specialization"""
    assert _fresh("int f(int);").name_before(2, 0, False) == (1, False)
    assert _fresh("void f<int>(int);").name_before(5, 0, False) == (1, True)
    assert _fresh("int (f)(int);").name_before(1, 0, True) == (0, True)


def test_a_name_candidate_names_a_function_unless_it_is_a_macro_specifier():
    """function_named: a plain name, a destructor, a macro-made name, a parenthesized declarator, and None for a
    macro specifier with arguments. Planted changes: each of the four ways not taken"""
    walk = _fresh("int f(int); int x;")
    assert walk.function_named(2, 4, 1, 0, False, set(), [], None, False) == 6
    assert _records(walk) == [("function", "f", "function")]
    walk = _fresh("~W(); int x;")
    assert walk.function_named(2, 3, 1, 0, False, set(), [], None, False) == 5
    assert _records(walk) == [("function", "~W", "destructor")]
    walk = _fresh("ABSL_SYM(x)(int a) { } int y;")
    assert walk.function_named(1, 3, 0, 0, False, set(), [], None, False) == 9
    assert _records(walk) == [("function", "ABSL_SYM(x)", "function")]
    walk = _fresh("int (R::min)(int); int x;")
    assert walk.function_named(1, 5, 0, 0, False, set(), [], None, False) == 10
    assert _records(walk) == [("function", "min", "method")]
    walk = _fresh("_Success_(return != 0) static const int kLimit = 3;")
    assert walk.function_named(1, 6, 0, 0, False, set(), [], None, False) is None and _records(walk) == []
