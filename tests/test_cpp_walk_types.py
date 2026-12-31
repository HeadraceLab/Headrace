"""Namespaces, aliases and types in the C++ declaration walk (cpp_walk_types.py): the namespaces a file opens, the
types with their bases and access sections, enumerators, and aliases, and the parts of a class head read by
type_attributes, type_name and base_list (self-compliance design A-cpp, section 2.1 and the cut of type_head in
section 3)."""
from headrace.cpp_symbols import _walked, cpp_symbols
from headrace.cpp_walk_types import _CLASS_KEYS, _Types

from test_cpp_walk_directives import _fresh


def test_namespaces_are_recorded_with_their_qualified_names():
    """Planted change: an unnamed namespace given another name"""
    walk, _ = _walked("namespace { int hidden(); }\nnamespace outer { inline namespace v1 { void k(); } }\n"
                      "namespace a::b { void m(); }\n")
    assert isinstance(walk, _Types)
    assert walk.namespaces == ["(anonymous)", "outer", "outer::v1", "a::b"]
    assert [function.qualified for function in cpp_symbols(walk.code).functions] == [
        "(anonymous)::hidden", "outer::v1::k", "a::b::m"]


def test_a_type_records_its_bases_and_its_members_their_access():
    """Planted change: the default access of a struct made private"""
    symbols = cpp_symbols("struct S : public B, C<int> { int m() const; };\nclass K { int n(); };\n")
    assert [(t.name, t.kind, t.bases) for t in symbols.types] == [("S", "struct", ("B", "C")), ("K", "class", ())]
    assert [(f.qualified, f.access) for f in symbols.functions] == [("S::m", "public"), ("K::n", "private")]
    assert _CLASS_KEYS == {"class", "struct", "union", "enum"}


def test_enumerators_are_constants_and_aliases_are_types():
    """Planted change: an enumerator after one with a value not recorded"""
    symbols = cpp_symbols("enum E { X = 1, Y };\nusing T = int;\ntypedef struct { int q; } Q;\n")
    assert [(c.name, c.container) for c in symbols.constants] == [("X", "E"), ("Y", "E")]
    assert [(t.name, t.kind) for t in symbols.types] == [("E", "enum"), ("T", "typealias"), ("Q", "struct")]


def test_the_attributes_and_export_macros_before_a_type_name_are_passed_over():
    """type_attributes. Planted changes: alignas not passed over; an export macro with arguments not passed over"""
    walk = _fresh("struct [[nodiscard]] alignas(8) EXPORT_API Outer::Box<int> final : B { };")
    assert walk.text(walk.type_attributes(1)) == "Outer"
    walk = _fresh("class DECLARE(x) Name { };")
    assert walk.text(walk.type_attributes(1)) == "Name"
    walk = _fresh("struct { int x; };")
    assert walk.type_attributes(1) == 1


def test_a_type_name_is_read_with_its_qualifiers_and_template_arguments():
    """type_name, with and without a closed <. Planted changes: template arguments not making a specialization; an
    unclosed < read as a closed one"""
    walk = _fresh("struct Outer::Box<int> final : B { };")
    token, qualifiers, specialization, k = walk.type_name(1, False)
    assert (token.text, qualifiers, specialization, walk.text(k)) == ("Box", ["Outer"], True, "final")
    token, qualifiers, specialization, k = _fresh("struct A ;").type_name(1, True)
    assert (token.text, qualifiers, specialization, k) == ("A", [], True, 2)
    assert _fresh("struct { int x; };").type_name(1, False) == (None, [], False, 1)
    assert _fresh("struct A<B ; { int x; }").type_name(1, False) is None


def test_a_base_list_holds_the_bases_as_written_and_ends_at_a_brace_or_a_semicolon():
    """base_list. Planted changes: virtual kept in a base; a base after a comma not recorded"""
    walk = _fresh("struct S : public B, virtual C<int>, D::E... { };")
    bases, k = walk.base_list(3)
    assert (bases, walk.text(k)) == (["B", "C", "D::E"], "{")
    walk = _fresh("class W : public Base ;")
    assert walk.base_list(3) == (["Base"], 5)
    assert [t.bases for t in cpp_symbols("enum class E : int { A };\n").types] == [()]
