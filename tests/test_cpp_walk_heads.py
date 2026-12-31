"""Statement heads in the C++ declaration walk (cpp_walk_heads.py): test and section heads, the specifiers before a
declaration's keyword or name, read one at a time into a _Prefix (specifier, macro_word), and the head by its keyword
(by_keyword) (self-compliance design A-cpp, section 2.1 and the cut of head in section 3)."""
from headrace.cpp_symbols import _walked, cpp_symbols
from headrace import cpp_walk_heads
from headrace.cpp_walk_heads import CPP_SECTION_HEADS, CPP_TEST_HEADS, _Heads

from test_cpp_walk_directives import _fresh


def test_test_and_section_heads_are_recorded_with_their_spans():
    """Planted change: a section head inside a test body no longer recorded"""
    walk, _ = _walked('TEST(Suite, Name) { SECTION("s") {} }\n')
    assert isinstance(walk, _Heads)
    assert walk.test_spans == [("test", 0, 4, 16), ("section", 20, 27, 31)]
    assert [(record.kind, record.fields["name"]) for record in walk.records] == [
        ("function", "Suite.Name"), ("function", "s")]
    assert "TEST" in CPP_TEST_HEADS and "SECTION" in CPP_SECTION_HEADS


def test_a_head_ending_in_test_is_a_test_head():
    """Planted change: the *_TEST suffix rule dropped"""
    functions = cpp_symbols("MY_TEST(Suite, Name) {}\n").functions
    assert [(f.name, f.kind, f.macro) for f in functions] == [("Suite.Name", "test", "MY_TEST")]


def test_specifiers_give_the_linkage_and_the_template():
    """Planted changes: static no longer a modifier; extern "C" not read on one declaration"""
    functions = cpp_symbols('static inline void g() {}\nextern "C" void h();\n'
                            'template <class T> T id(T v) { return v; }\n').functions
    assert [(f.name, f.linkage, f.template) for f in functions] == [
        ("g", "internal", None), ("h", "C", None), ("id", "inline", 1)]


def _fields(prefix) -> dict:
    return {name: getattr(prefix, name) for name in type(prefix).__slots__}


def test_a_prefix_starts_empty_and_holds_only_its_five_fields():
    """_Prefix. Planted change: c_linkage starting true"""
    prefix = cpp_walk_heads._Prefix()
    assert _fields(prefix) == {"attributes": [], "specifiers": set(), "template": None,
                               "explicit_specialization": False, "c_linkage": False}
    assert not hasattr(prefix, "__dict__")


def _specifier(code: str):
    walk = _fresh(code)
    prefix = cpp_walk_heads._Prefix()
    return walk.specifier(0, 0, prefix), _fields(prefix), walk.frames.kind


def test_a_specifier_goes_on_names_no_specifier_or_ends_the_statement():
    """specifier, its three results. Planted changes: a modifier not kept; template <> not an explicit
    specialization; an unclosed template < or extern "C" { not ending the statement"""
    empty = _fields(cpp_walk_heads._Prefix())
    assert _specifier("int x;") == (None, empty, "file")
    assert _specifier("static int x;") == ((1, False), dict(empty, specifiers={"static"}), "file")
    assert _specifier("[[nodiscard]] int f();") == ((5, False), dict(empty, attributes=["nodiscard"]), "file")
    assert _specifier("template <class T> T f();") == ((5, False), dict(empty, template=1), "file")
    assert _specifier("template <> void f<int>();") == (
        (3, False), dict(empty, template=0, explicit_specialization=True), "file")
    assert _specifier('extern "C" int f();') == ((2, False), dict(empty, c_linkage=True), "file")
    assert _specifier("template class X<int>; int y;") == ((7, True), empty, "file")
    assert _specifier("template < a ; int y;") == ((4, True), empty, "file")
    assert _specifier('extern "C" { int f(); }') == ((3, True), empty, "extern")


def _macro_word(code: str, specifiers=()):
    walk = _fresh(code)
    prefix = cpp_walk_heads._Prefix()
    prefix.specifiers.update(specifiers)
    step = walk.macro_word(0, 0, prefix)
    return step, prefix.attributes, walk.frames.kind, [record.fields["name"] for record in walk.records]


def test_a_macro_word_is_a_specifier_a_statement_of_its_own_or_none():
    """macro_word, its three results. Planted changes: an export macro not kept among the attributes; an unknown
    macro with a body opening no block; a macro line after a specifier read as a statement of its own"""
    assert _macro_word("EXPORT_API int f();") == ((1, False), ["EXPORT_API"], "file", [])
    assert _macro_word("API(x) int f();") == ((4, False), ["API"], "file", [])
    assert _macro_word("MOCK_METHOD(int, f, ()); int y;") == ((10, True), [], "file", [])
    assert _macro_word("MOCK_METHOD(int, f, ()); int y;", {"static"}) == (None, [], "file", [])
    assert _macro_word("DEFINE_THING(x) { } int y;") == ((5, True), [], "block", [])
    assert _macro_word("ABSL_SYM(x)(int a) { } int y;") == ((9, True), [], "block", ["ABSL_SYM(x)"])
    assert _macro_word("FOO final;") == (None, [], "file", [])
    assert _macro_word("FOO = 3;") == (None, [], "file", [])


def _by_keyword(code: str, template=None):
    walk = _fresh(code)
    prefix = cpp_walk_heads._Prefix()
    prefix.template = template
    end = walk.by_keyword(0, 0, prefix)
    return walk.text(end), walk.frames.kind, [(record.kind, record.fields["name"]) for record in walk.records]


def test_a_head_is_read_by_its_keyword():
    """by_keyword. Planted changes: the catch of a function-try-block opening no block; a concept not recorded;
    import not passed over"""
    assert _by_keyword("namespace a { }") == ("}", "ns", [])
    assert _by_keyword("catch (...) { }") == ("}", "block", [])
    assert _by_keyword("concept C = true; int y;", template=1) == ("int", "file", [("type", "C")])
    assert _by_keyword("import x(int); int y;") == ("int", "file", [])  # passed over whole, read as no function
    assert _by_keyword("struct S { };") == ("}", "class", [("type", "S")])
    assert _by_keyword("struct S s; int y;") == ("int", "file", [])
    assert _by_keyword("int f();") == ("", "file", [("function", "f")])
