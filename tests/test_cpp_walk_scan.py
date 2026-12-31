"""Passing over code in the C++ declaration walk (cpp_walk_scan.py): balanced brackets, template arguments, whole
statements, and the readers of an argument list (self-compliance design A-cpp, section 2.1)."""
from headrace.cpp_symbols import _walked
from headrace.cpp_walk_scan import _argument_name, _count_arguments, _parameters, _Scan

DECLARATION = "void f(int a, int b = g(1, 2), T<x, y> c);\n"


def test_brackets_template_arguments_and_statements_are_passed_over():
    """Planted changes: balanced stops at the first closing bracket; angle_end stops at the first comma"""
    walk, _ = _walked(DECLARATION)
    assert isinstance(walk, _Scan)
    assert [token.text for token in walk.tokens][2:3] + [walk.text(23), walk.text(14), walk.text(21)] == [
        "(", ")", ")", ">"]
    assert (walk.balanced(2, "(", ")"), walk.balanced(10, "(", ")"), walk.angle_end(17)) == (23, 14, 21)
    assert walk.skip_statement(0) == walk.n == 25


def test_an_argument_list_is_counted_and_its_parameters_read():
    """Planted change: _count_arguments counts the commas inside nested brackets"""
    walk, _ = _walked(DECLARATION)
    assert _count_arguments(walk, 2, 23) == 3
    assert _parameters(walk, 2, 23) == (3, True)
    empty, _ = _walked("void g();\n")
    assert (_count_arguments(empty, 2, 3), _parameters(empty, 2, 3)) == (0, (0, True))
    values, _ = _walked("int x(1, 2);\n")
    assert _parameters(values, 2, 6) == (2, False)


def test_a_test_head_names_suite_and_name_for_googletest():
    """Planted change: the GoogleTest name joined with an underscore"""
    walk, _ = _walked("TEST(Suite, Name) {}\n")
    assert _argument_name(walk, 1, 5, True) == "Suite.Name"
