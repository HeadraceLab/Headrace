"""The C# statement readers (csharp_syntax.py), pinned before _function_head is cut (self-compliance design
C-recognizers, the characterization tests of section 6): one detail of the constructor form that no other test
pinned; and the cut itself, along the two forms a head can have: _operator_head reads an operator, _unqualified drops
the qualifier of an explicitly implemented member, and _named_head reads a destructor, a constructor, a method or a
local function. Each docstring names the planted change its test fails on."""
from headrace.csharp_symbols import csharp_symbols
from headrace.csharp_syntax import _OPERATOR, _function_head, _named_head, _operator_head, _unqualified


def test_new_before_the_type_name_is_not_a_constructor():
    """Planted change: `if in_type and name == enclosing and "new" not in modifiers:` in _function_head becomes
    `if in_type and name == enclosing:`, so the statement `new Foo(1) { }` is recorded as a constructor"""
    symbols = csharp_symbols("class Foo { new Foo(1) { } void M() { } }")
    assert [(f.name, f.kind) for f in symbols.functions] == [("M", "method")]


def test_an_operator_head_is_read_by_operator_head():
    """Planted change: the modifiers of _operator_head are all the words before the operator, the return type
    included"""
    head = "public static Foo operator +"
    assert _operator_head(head, _OPERATOR.search(head), 28) == ("operator+", 18, "operator", ("public", "static"), 28)
    head = "return x operator +"
    assert _operator_head(head, _OPERATOR.search(head), 19) is None
    assert (_function_head("public static implicit operator int(Foo f)", True, "X")
            == ("operator int", 23, "operator", ("public", "static"), 35))


def test_the_operator_test_comes_before_the_equals_rule():
    """Planted change: _function_head returns None for a head holding = before it looks for an operator"""
    assert _function_head("public static bool operator ==(A a, A b)", True, "A")[:3] == ("operator==", 19, "operator")
    assert _function_head("var y = Foo(1)", True, "X") is None


def test_the_qualifier_of_an_explicitly_implemented_member_is_dropped():
    """Planted change: _unqualified returns the text unchanged when it ends in a qualifier and the statement is no
    member of a type, so a call of a member reads as a local function"""
    assert _unqualified("void IFoo.", True) == "void"
    assert _unqualified("public void IFoo<int>.", True) == "public void"
    assert _unqualified("static int @", False) == "static int"
    assert _unqualified("int", False) == "int"
    assert _unqualified("x.", False) is None
    assert _unqualified("void (x).", True) is None
    assert _function_head("void IFoo.Bar(int a)", False, "X") is None


def test_a_named_head_is_a_destructor_a_constructor_a_method_or_a_local_function():
    """Planted change: _named_head reads a destructor outside a type as well"""
    assert _named_head("~Foo", True, "Foo", 4) == ("~Foo", 0, "destructor", (), 4)
    assert _named_head("~Foo", False, "Foo", 4) is None
    assert _named_head("public Foo", True, "Foo", 10) == ("Foo", 7, "constructor", ("public",), 10)
    assert _named_head("Foo", True, "Bar", 3) is None
    assert _named_head("public void IFoo.Bar", True, "X", 20) == ("Bar", 17, "method", ("public",), 20)
    assert _named_head("static int @class", False, "X", 17) == ("class", 12, "local", ("static",), 17)
    assert _function_head("public int Get<T>(T a)", True, "X") == ("Get", 11, "method", ("public",), 17)
