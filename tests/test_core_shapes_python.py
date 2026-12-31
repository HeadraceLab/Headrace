"""Python's kinds of function that function length does not measure (queue row KN-1, headrace.core_shapes_python): a
lambda outside every def, read by Python's syntax tree. The samples of tests/test_shape_readers.py hold the forms; here
the reader's own edges: the tree the check already parsed is read in place of the code, a source Python cannot parse
holds none, and a long chain of operators (a deep tree) is walked without recursion."""
import ast

from headrace.core_shapes_python import CLASS_BODY, MODULE_LEVEL, python_shapes


def test_the_tree_of_the_check_is_read_in_place_of_the_code():
    """Mutant: the tree is ignored and the code parsed"""
    tree = ast.parse("class A:\n    key = lambda self: 1\n")
    assert python_shapes("", tree) == {CLASS_BODY}


def test_a_source_python_cannot_parse_holds_none():
    assert python_shapes("key = lambda x:\n") == frozenset()


def test_a_long_chain_of_operators_is_walked_without_recursion():
    code = "key = " + " + ".join(["1"] * 1500) + " + (lambda: 1)()\n"
    assert python_shapes(code) == {MODULE_LEVEL}


def test_both_kinds_in_one_file():
    assert python_shapes("f = lambda: 1\nclass A:\n    g = lambda self: 1\n") == {MODULE_LEVEL, CLASS_BODY}


def test_a_lambda_in_a_decorator_stands_before_the_def_line_and_is_named():
    """The review's L3 (r-3): the decorators of a def are read, its body is not"""
    assert python_shapes("@register(lambda: 1)\ndef run():\n    return 1\n") == {MODULE_LEVEL}
    assert python_shapes("def run(key=lambda x: x):\n    return (lambda: 1)()\n") == frozenset()


def test_shapes_in_reads_the_tree_the_check_holds(monkeypatch):
    """A Python file's shapes are read from the syntax tree the check already holds (the table's engine for Python's
    function length is ast): the source is not parsed again (KN-1 round 3, the guard of patterns-dispatch)"""
    import ast
    from headrace import core_shapes_python
    from headrace.core_function_shapes import shapes_in
    code = "f = lambda: 1\n"
    tree = ast.parse(code)
    monkeypatch.setattr(core_shapes_python, "_parsed_shapes", lambda *_: (_ for _ in ()).throw(AssertionError("parsed")))
    assert shapes_in(code, "python", tree) == frozenset({core_shapes_python.MODULE_LEVEL})
