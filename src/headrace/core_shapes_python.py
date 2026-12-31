"""
Python shapes - the kinds of Python function the function length check does not measure that a source holds (queue
row KN-1; language_checks.UNMEASURED_SHAPES): a lambda outside every def, at module level or in a class body, read
by Python's ast, the reader of Python's functions (a def's lines are measured from its def line, so a lambda in a
decorator stands outside them; one in a parameter's default or the body is measured with the def)
"""
import ast
from functools import lru_cache
from typing import FrozenSet, Optional

MODULE_LEVEL, CLASS_BODY = "lambda at module level", "lambda in a class body"
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _held(tree: ast.AST) -> set:
    """The shapes of the lambdas in a tree outside every def, by an explicit stack (a long chain of operators is a deep
    tree): a node with where it lies (MODULE_LEVEL, CLASS_BODY)"""
    held, stack = set(), [(tree, MODULE_LEVEL)]
    while stack:
        node, where = stack.pop()
        if isinstance(node, _DEFS):  # its decorators stand before the def line, outside the measured lines
            parts = node.decorator_list
        elif isinstance(node, ast.ClassDef):
            parts = node.decorator_list + node.bases + node.keywords
            stack.extend((statement, CLASS_BODY) for statement in node.body)
        else:
            if isinstance(node, ast.Lambda):
                held.add(where)
            parts = ast.iter_child_nodes(node)
        stack.extend((part, where) for part in parts)
    return held


def python_shapes(code: str, tree: Optional[ast.AST] = None) -> FrozenSet[str]:
    """The shapes a Python source holds (none for a source Python cannot parse); tree: its syntax tree where the
    caller has it (the check of a file parses it once)"""
    return frozenset(_held(tree)) if tree is not None else _parsed_shapes(code)


def _parsed_shapes(code: str) -> FrozenSet[str]:
    """The shapes of a source the caller holds no tree of, none where Python's parse refuses or fails: the file's own
    result holds the parse error (row C05b-16)"""
    try:
        return _shapes_of_source(code)
    except MemoryError:  # transient: it depends on the machine, so it is not remembered
        return frozenset()


@lru_cache(maxsize=8)
def _shapes_of_source(code: str) -> FrozenSet[str]:
    """The shapes of a source parsed through the one entry of Python's parse (utils.parse_python_ast, under the guard
    of parse_isolation: content it refuses is not parsed here either); a failure that depends on the machine
    (transient) is raised, so the cache never holds it"""
    from . import utils
    try:
        tree = utils.parse_python_ast(code)
    except MemoryError as error:  # a refusal of the guard (TooComplex) or a source too large
        if getattr(error, "transient", False):
            raise
        return frozenset()
    except (SyntaxError, ValueError, RecursionError):
        return frozenset()
    return frozenset(_held(tree))
