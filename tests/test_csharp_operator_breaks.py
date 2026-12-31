"""The C# side of queue row SW-1: an operator head with a line break (or a space) at every token boundary. C# reads
whitespace between the tokens of a head as nothing, so each form of FORMS, written with a space at each boundary,
is broken at each of them in turn and must be read as the form on one line is: one operator recorded (named and
compared for duplicates) and its shape noted (operator or conversion operator). Where tree-sitter is installed, the
grammar's reading is held to the same, so that the forms say what the grammar says. Found from real code: a conversion
operator to a nullable type whose ? stands on the line after the type (Newtonsoft.Json's explicit operator byte, then
?(JToken value) on the next line)."""
import pytest

from headrace import tree_sitter_parser
from headrace.core_function_shapes import shapes_in
from headrace.csharp_symbols import parse_csharp_source

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
BREAK = "\n        "
# (the head with a space at each token boundary, the shape it holds)
FORMS = [
    ("public static explicit operator byte ? ( W w ) { return null ; }", "conversion operator"),
    ("public static implicit operator int [ ] ( W w ) => null ;", "conversion operator"),
    ("public static implicit operator int ? [ ] ( W w ) => null ;", "conversion operator"),
    ("public static unsafe implicit operator int * ( W w ) => null ;", "conversion operator"),
    ("public static explicit operator V < int , int > ( W w ) => default ;", "conversion operator"),
    ("public static implicit operator ( int , int ) ( W w ) => default ;", "conversion operator"),
    ("public static W operator + ( W a , W b ) => a ;", "operator"),
    ("public static W ? operator - ( W a ) => a ;", "operator"),
    ("public static bool operator true ( W w ) => true ;", "operator"),
]


def _breaks():
    for form, shape in FORMS:
        parts = form.split(" ")
        for index in range(1, len(parts)):
            code = "struct W\n{\n    " + " ".join(parts[:index]) + BREAK + " ".join(parts[index:]) + "\n}\n"
            yield f"{form} | {index}", code, shape


BREAKS = list(_breaks())


def _operators(code: str) -> int:
    return sum(1 for function in parse_csharp_source(code)[0] if function.startswith("operator"))


@pytest.mark.parametrize("key,code,shape", BREAKS, ids=[key for key, _, _ in BREAKS])
def test_an_operator_head_broken_at_any_boundary_is_read_as_on_one_line(key, code, shape):
    assert (_operators(code), shapes_in(code, "csharp")) == (1, {shape})


# The name each form is recorded by, as written on one line without spaces (C# reads the spaces as nothing): the ?,
# [] and * after a conversion operator's type belong to its name
NAMES = ["operator byte?", "operator int[]", "operator int?[]", "operator int*", "operator V<int,int>",
         "operator (int,int)", "operator+", "operator-", "operator true"]


@pytest.mark.parametrize("key,code,shape", BREAKS, ids=[key for key, _, _ in BREAKS])
def test_an_operator_head_broken_at_any_boundary_keeps_its_name(key, code, shape):
    name = NAMES[[form for form, _ in FORMS].index(key.split(" | ")[0])]
    assert [function for function in parse_csharp_source(code)[0] if function.startswith("operator")] == [name]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
def test_the_grammar_reads_every_break_as_one_operator():
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["c_sharp"]
    wrong = []
    for key, code, shape in BREAKS:
        tree = parser.parse(code.encode("utf-8"))
        kinds = []
        stack = [tree.root_node]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if node.type in ("operator_declaration", "conversion_operator_declaration"):
                kinds.append("conversion operator" if node.type.startswith("conversion") else "operator")
        if tree.root_node.has_error or kinds != [shape]:
            wrong.append((key, tree.root_node.has_error, kinds))
    assert wrong == []


CHANGELOG_CLAUSE = ("A C# operator or conversion operator whose type is written with a space or a line break before its "
                    "`?`, `[]`, or `*` (`explicit operator byte` and then `?(JToken value)` on the next line) is now "
                    "recorded and noted as it is on one line")


def test_the_documents_say_it():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert CHANGELOG_CLAUSE in (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "A conversion operator to a nullable type whose `?` stands on the line after the type" not in (
        root / "docs/GUIDE.md").read_text(encoding="utf-8")
