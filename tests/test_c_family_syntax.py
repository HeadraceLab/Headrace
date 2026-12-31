"""What one declaration-level statement says (c_family_syntax.py), moved out of c_family.py unchanged
(self-compliance design C-recognizers, the module of the cut of walk_c_family): the cleaning of a statement, the name
of the function it declares, and the Java readers of annotations, type kinds and compact constructors. c_family
re-exports every moved name. Each docstring of a behaviour names the planted change its test fails on."""
from headrace.c_family_syntax import (_cf_clean, _cf_function_name, _java_annotations, _java_function_position,
                                    _java_type, _record_constructor)

from _split import assert_moved, headrace_imports

MOVED = (
    "_CF_CONTROL", "_CF_MODIFIERS", "_CF_NAME", "_CF_NAME_WINDOW", "_CF_PRIMITIVES", "_CF_REJECT_PREFIX", "_CPP_LABEL",
    "_CPP_PREFIXES", "_CSHARP_ATTRIBUTE", "_JAVA_ANNOTATION", "_JAVA_ANNOTATION_NAME", "_JAVA_CONTROL",
    "_JAVA_IDENTIFIER", "_JAVA_KIND", "_JAVA_KINDS", "_JAVA_NAME", "_JAVA_PRIMITIVES", "_JAVA_REJECT_PREFIX", "_SPACES",
    "_cf_clean", "_cf_function_name", "_cf_name_pattern", "_first_paren", "_java_annotations",
    "_java_function_position", "_java_type", "_record_constructor", "_reserved", "_skip_spaces",
    "_strip_balanced_prefix", "_strip_trailing_generic")


def test_the_names_moved_unchanged_and_c_family_reexports_them():
    assert_moved("headrace.c_family", "headrace.c_family_syntax", MOVED)


def test_the_module_imports_only_source_masking():
    import headrace.c_family_syntax as module
    assert headrace_imports(module.__file__) == {"source_masking"}


def test_a_statement_is_cleaned_of_what_comes_before_the_declaration():
    """Planted change: the loop over the C++ access labels in _cf_clean breaks at once"""
    assert _cf_clean("@Override\n  public   void f(int a)", "java") == "public void f(int a)"
    assert _cf_clean("[Obsolete] public void M()", "csharp") == "public void M()"
    assert _cf_clean("template <class T>\nT max(T a, T b)", "cpp") == "T max(T a, T b)"
    assert _cf_clean("public:\n void f()", "cpp") == "void f()"


def test_the_name_of_a_function_constructor_or_destructor():
    """Planted change: the owner of a head without a return type, `... if len(parts) >= 2 else enclosing` in
    _cf_function_name, becomes `... else None`"""
    assert _cf_function_name("public void f(int a)", "java", "A") == "f"
    assert _cf_function_name("A()", "java", "A") == "A"
    assert _cf_function_name("~Foo()", "cpp", "Foo") == "Foo"
    assert _cf_function_name("public List<T> Get<T>()", "csharp", "A") == "Get"
    assert _cf_function_name("if (x)", "java", "A") is None
    assert _cf_function_name("int x = f(1)", "java", "A") is None


def test_java_annotations_are_named_and_blanked_with_their_arguments():
    """Planted change: the argument list of an annotation is no longer blanked (`end` stays at the name)"""
    names, blanked = _java_annotations('@Deprecated @SuppressWarnings("x") public void f()')
    assert names == ("Deprecated", "SuppressWarnings")
    assert blanked == " " * 35 + "public void f()"


def test_the_position_of_a_java_method_name_is_right_before_its_parenthesis():
    """Planted change: _java_function_position returns `blanked.rfind(name)` at once"""
    assert _java_function_position("  public void run()", "run") == 14
    assert _java_function_position("void run(Runnable run)", "run") == 5


def test_a_java_type_gives_its_kind_name_offset_and_modifiers():
    """Planted change: the modifiers before the kind keyword are no longer read (`modifiers = ()`)"""
    assert _java_type("public final class Foo", "Foo") == ("class", 19, ("public", "final"))
    assert _java_type("@interface Ann", "Ann") == ("annotation", 11, ())
    assert _java_type("enum E", "E") == ("enum", 5, ())


def test_a_compact_constructor_is_the_record_name_alone_after_its_modifiers():
    """Planted change: the modifiers are no longer dropped before the comparison in _record_constructor"""
    assert _record_constructor("Point", "Point") == "Point"
    assert _record_constructor("public Point", "Point") == "Point"
    assert _record_constructor("Other", "Point") is None
    assert _record_constructor("Point", None) is None
