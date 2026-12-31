"""Every choice of Python's ast against the other readers asks the table (queue row PD-2, class A: one fact in one place).

The language table holds how each language is read (language_table ROW.reader: AST for Python, Headrace's own reader
for the rest), and docs/LANGUAGES.md is printed from it; on main 465ac826 about two dozen places chose Python's parser
by comparing the language with the literal "python". Each now asks language_table.read_by_ast. No output changes:
- read_by_ast answers every value as the comparison with "python" did: the table's names, the families, titles,
  aliases, "" and None (a name outside the table is read by no ast, as `!= "python"` said);
- no function that asks it compares with "python" too (found by a reading of the syntax trees of src/headrace); that
  each site asks with main's operand on main's side is held by behaviour: one mutant per site that flips the side
  (the stream's mutants 15 to 40), each killed by a test that reads the site's output (the lead's ruling C of
  2026-12-06, which retired the exact list of the sites this file held);
- the table decides: a row whose reader is changed at run time changes the answer.
"""
import ast
from pathlib import Path

import pytest

from headrace import language_table
from headrace.language_table import AST, FAMILY_ROWS, OWN, ROWS, read_by_ast

PACKAGE = Path(language_table.__file__).resolve().parent

# The values a caller may pass: every name of the table, every family, the titles and labels, the suffixes, aliases
# that are not names of the table, no name at all, and unhashable values (a list, a dict: the comparison answered
# False, the table's dict must not raise TypeError)
OUTSIDE = ("", None, "Python", "PYTHON", "py", "python3", " python", "jsx", "tsx", "js", "jvm", "R", "Go", "cobol",
           "c", "h", "objc", "kt", "ast", 1, ("python",), ["python"], {})
VALUES = tuple(row.name for row in ROWS) + tuple(family.name for family in FAMILY_ROWS) \
    + tuple(row.title for row in ROWS) + tuple(row.label for row in ROWS) \
    + tuple(suffix for row in ROWS for suffix in row.extensions) + OUTSIDE

def _askers() -> set:
    """{(module, function)} of every function under src/headrace but read_by_ast's own module that calls read_by_ast (the
    side of each call is held by behaviour tests, not here: ruling C of 2026-12-06)"""
    found = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        rel = path.relative_to(PACKAGE).as_posix()
        if rel == "language_table.py":
            continue

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                name = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = f"{scope}.{child.name}" if scope else child.name
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == "read_by_ast":
                    found.add((rel, scope or "<module>"))
                visit(child, name)

        visit(ast.parse(path.read_text(encoding="utf-8")), "")
    return found


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_read_by_ast_answers_every_value_as_the_comparison_with_python_did(value):
    """Mutants: ROW[language] in place of ROW.get (a name outside the table raises KeyError where main answered);
    ROW.get without its isinstance guard (a list or a dict raises TypeError where the comparison answered False)"""
    assert read_by_ast(value) is (value == "python")


def test_read_by_ast_asks_the_row(monkeypatch):
    """Mutant: read_by_ast returns language == "python" (a literal again, not the table)"""
    monkeypatch.setitem(language_table.ROW, "go", language_table.ROW["go"]._replace(reader=AST))
    monkeypatch.setitem(language_table.ROW, "python", language_table.ROW["python"]._replace(reader=OWN))
    assert read_by_ast("go") and not read_by_ast("python")


def test_no_function_that_asks_the_table_compares_with_python_too():
    """The other half of the move: no function that asks read_by_ast still compares its language with the literal
    "python" (the guard tests/test_reader_by_language_literal.py holds every other function of src/headrace)"""
    askers = _askers()
    assert askers, "no function asks read_by_ast: the reading of the syntax trees found nothing"
    left = set()
    for module, function in askers:
        tree = ast.parse((PACKAGE / module).read_text(encoding="utf-8"))
        node = tree
        for part in function.split("."):
            node = next(child for child in ast.iter_child_nodes(node)
                        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                        and child.name == part)
        if any(isinstance(sub, ast.Compare) and any(isinstance(side, ast.Constant) and side.value == "python"
                                                    for side in [sub.left, *sub.comparators])
               for sub in ast.walk(node)):
            left.add((module, function))
    assert not left
