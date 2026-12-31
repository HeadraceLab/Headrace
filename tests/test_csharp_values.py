"""The value readers of the dangerous C# calls (checkers/dangerous_calls/csharp_values.py): the program and arguments
of a process start and whether they run a shell, whether an expression is text built from values, and where the
value of an assignment ends. They were moved out of checkers/dangerous_calls/csharp.py unchanged (self-compliance
design E-rest, section 5), and both that module and checkers/patterns still offer every name. The names are read
through the module, so each test fails on its own."""
import pytest

from headrace.checkers import patterns
from headrace.checkers.dangerous_calls import csharp, csharp_values
from headrace.checkers.dangerous_calls.common import _go_bracket_spans

NAMES = ("_CSHARP_SHELLS", "_CSHARP_SHELL_FLAGS", "_CSHARP_VALUE_LIMIT", "_CSHARP_VALUE_STOP", "_CSHARP_PLUS",
         "_CSHARP_LEADING_TEXT", "_CSHARP_PLAIN_STRING", "_CSHARP_NAMED_ARGUMENT",
         "_CSHARP_SHELL_PARAMETERS", "_csharp_leading_flag", "_csharp_program_and_arguments", "_csharp_runs_a_shell",
         "_csharp_holes", "_csharp_concatenated", "_csharp_value_end")


@pytest.mark.parametrize("name", NAMES)
def test_the_calls_module_and_the_checker_module_offer_the_very_same_object(name):
    assert getattr(csharp, name) is getattr(csharp_values, name)
    assert getattr(patterns, name) is getattr(csharp_values, name)


def test_the_leading_flag_is_the_first_word_of_the_leading_literal_text():
    """Planted change: the whole leading text taken instead of its first word"""
    flag = csharp_values._csharp_leading_flag
    assert [flag('"/c " + x'), flag('$"-c {x}"'), flag("x"), flag('"  "')] == ["/c", "-c", None, None]


def test_named_arguments_are_bound_by_name_and_positional_ones_fill_the_rest_in_order():
    """Planted change: the named arguments ignored"""
    read = csharp_values._csharp_program_and_arguments
    assert read(['arguments: "/c x"', '"cmd.exe"']) == ('"cmd.exe"', '"/c x"')
    assert read(['"sh"']) == ('"sh"', None)
    assert read(['"sh"', '"-c ls"']) == ('"sh"', '"-c ls"')


def test_a_shell_runs_when_its_literal_program_is_a_shell_and_the_arguments_start_with_its_flag():
    """Planted change: the program compared without lowering its case"""
    runs = csharp_values._csharp_runs_a_shell
    assert runs('"CMD.exe"', '"/c dir"') is True
    assert [runs('"pwsh"', '"-c x"'), runs("name", '"-c"'), runs(None, '"-c"'), runs('"sh"', None)] == [False] * 4


def test_holes_are_single_braces_for_one_dollar_and_runs_of_as_many_braces_as_dollars():
    """Planted change: a doubled brace of a one-dollar string counted as a hole"""
    holes = csharp_values._csharp_holes
    assert [holes('$"a{{b}}"'), holes('$"a{b}"'), holes('$$"a{b}"'), holes('$$"a{{b}}"')] == [False, True, False, True]


@pytest.mark.parametrize("code, built, appended", [
    ('"a" + "b"', False, False), ('"a" + x', True, True), ('("a" + x)', True, True), ("x", False, True),
    ("f(a + b)", False, True), ("i++ ", False, True), ('$"q{x}"', True, True), ('"a" + \'b\'', False, False)])
def test_text_is_built_from_values_when_an_operand_is_no_literal(code, built, appended):
    """Planted change: the parentheses around the whole expression kept"""
    spans = _go_bracket_spans(code)
    assert csharp_values._csharp_concatenated(code, code, spans, 0, len(code)) is built
    assert csharp_values._csharp_concatenated(code, code, spans, 0, len(code), True) is appended


def test_a_value_ends_at_the_stop_of_its_own_level_within_the_limit():
    """Planted change: the brackets inside the value not jumped over"""
    masked = "x = f(a, b), c; d"
    assert csharp_values._csharp_value_end(masked, _go_bracket_spans(masked), 4) == 11
    assert csharp_values._csharp_value_end("abc", {}, 0) == 3
    assert csharp_values._csharp_value_end("a" * 5000, {}, 0) == csharp_values._CSHARP_VALUE_LIMIT == 4096
