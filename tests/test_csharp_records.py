"""The records of the C# recognizer (csharp_records.py), moved out of csharp_syntax.py unchanged (self-compliance
design C-recognizers, the module that makes room for the cut of _function_head): CsharpFunction, CsharpType,
CsharpConstant, CsharpUsing, CsharpNamespace and CsharpSymbols. csharp_syntax and csharp_symbols re-export every
record. Each docstring of a behaviour names the planted change its test fails on."""
from headrace.csharp_records import (CsharpConstant, CsharpFunction, CsharpNamespace, CsharpSymbols, CsharpType,
                                   CsharpUsing)
from headrace.csharp_symbols import csharp_symbols

from _split import assert_moved, headrace_imports

MOVED = ("CsharpFunction", "CsharpType", "CsharpConstant", "CsharpUsing", "CsharpNamespace", "CsharpSymbols")


def test_the_records_moved_unchanged_and_csharp_syntax_reexports_them():
    assert_moved("headrace.csharp_syntax", "headrace.csharp_records", MOVED)


def test_the_module_imports_nothing_from_the_package():
    import headrace.csharp_records as module
    assert headrace_imports(module.__file__) == set()


def test_each_record_keeps_its_fields_in_order():
    """Planted change: the fields alias and global_ of CsharpUsing change places"""
    assert CsharpFunction._fields == ("name", "line", "kind", "container", "owner", "namespace", "modifiers",
                                      "attributes", "has_body", "test", "allowed")
    assert CsharpType._fields == ("name", "line", "kind", "arity", "modifiers", "container", "owner", "namespace",
                                  "attributes", "allowed", "members", "holders")
    assert CsharpConstant._fields == ("name", "line", "container", "owner", "namespace", "modifiers", "allowed")
    assert CsharpUsing._fields == ("path", "name", "kind", "line", "namespace", "alias", "global_")
    assert CsharpNamespace._fields == ("name", "line", "braced")
    assert CsharpSymbols._fields == ("namespace", "namespaces", "functions", "types", "constants", "usings")


def test_the_optional_fields_keep_their_defaults():
    """Planted change: the default of CsharpUsing.global_ becomes True"""
    using = CsharpUsing("A.B", "A.B", "namespace", 1, "")
    assert (using.alias, using.global_) == (None, False)
    assert CsharpType("A", 1, "class", 0, (), "", "", "", (), False).members == ()


def test_the_recognizer_returns_these_records():
    """Planted change: csharp_syntax defines a CsharpUsing of its own (a subclass of the record) after the re-export,
    so the walk records its usings as another type"""
    symbols = csharp_symbols("namespace N;\nusing A.B;\nenum E { P }\nclass C { const int X = 1; void M() { } }\n")
    assert type(symbols) is CsharpSymbols
    assert symbols.namespaces == [CsharpNamespace("N", 1, False)]
    assert symbols.usings == [CsharpUsing("A.B", "A.B", "namespace", 2, "N")]
    assert symbols.types[0].members == ("P",)
    items = symbols.namespaces + symbols.usings + symbols.types + symbols.functions + symbols.constants
    assert [type(item) for item in items] == [CsharpNamespace, CsharpUsing, CsharpType, CsharpType, CsharpFunction,
                                              CsharpConstant]
