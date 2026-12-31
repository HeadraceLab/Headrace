"""Where a C# file uses the classes of the dangerous C# calls (checkers/dangerous_calls/csharp.py): _csharp_calls
reads them through a _CsharpUses, which finds the constructions and static calls of a class under the names the file
binds and reads a call's arguments (self-compliance design E-rest, section 5). The file is not named test_csharp.py:
that name would also count as the test file of scan_entries/csharp.py, which it does not test. The names are read
through the module, so each test fails on its own."""
from headrace.checkers.dangerous_calls import csharp
from headrace.checkers.dangerous_calls.common import _go_bracket_spans
from headrace.source_masking import mask_source

CODE = ('using System.Diagnostics;\nusing static System.Reflection.Assembly;\nclass A {\n'
        '  void M(string x) {\n    var p = new Process();\n    ProcessStartInfo i = new() { FileName = "sh" };\n'
        '    Process.Start("sh", "-c " + x);\n    System.Diagnostics.Process.Start<int>(x);\n'
        '    LoadFrom(x);\n  }\n  static void Load(string y) {}\n}\n')
MASKED = mask_source(CODE, "csharp")


def _uses():
    names = csharp._CsharpNames(CODE, MASKED)
    return csharp._CsharpUses(CODE, MASKED, _go_bracket_spans(MASKED), names)


def test_the_uses_hold_the_file_and_have_no_instance_dictionary():
    uses = _uses()
    assert (uses.code, uses.masked) == (CODE, MASKED) and uses.names.static_bound("Assembly")
    assert not hasattr(uses, "__dict__")


def test_a_construction_is_new_with_the_class_or_new_after_a_declaration_with_it():
    """Planted change: the declared variable's new() not read"""
    uses = _uses()
    created = MASKED.index("new Process()")
    assert uses.constructions("Process") == [(created, created + len("new Process"))]
    declared = MASKED.index("ProcessStartInfo i")
    assert uses.constructions("ProcessStartInfo") == [(declared, MASKED.index("new()", declared) + 3)]
    assert uses.constructions("BinaryFormatter") == []


def test_the_static_calls_are_the_qualified_ones_with_or_without_type_arguments():
    """Planted change: the type arguments of a generic call not allowed"""
    uses = _uses()
    plain = MASKED.index("Process.Start(")
    generic = MASKED.index("System.Diagnostics.Process.Start<")
    assert list(uses.calls("Process", ("Start",))) == [
        (plain, "Start", plain + len("Process.Start")), (generic, "Start", MASKED.index("(x)", generic))]


def test_a_using_static_binds_the_calls_bare_but_not_a_declaration_of_that_name():
    """Planted change: a declaration of the method counted as a call"""
    uses = _uses()
    bare = MASKED.index("LoadFrom(")
    assert list(uses.calls("Assembly", ("Load", "LoadFrom"))) == [(bare, "LoadFrom", bare + len("LoadFrom"))]


def test_the_arguments_are_read_from_the_code_and_are_empty_where_there_is_no_call():
    """Planted change: None returned where there is no call"""
    uses = _uses()
    assert uses.arguments(MASKED.index("Process.Start(") + len("Process.Start")) == ['"sh"', '"-c " + x']
    assert uses.arguments(0) == []
