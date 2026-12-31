"""The nesting depth of a Python function (the measure behind size.max_nesting; the grammars' measure is ts_nesting,
R's the own reader's): the greatest number of the constructs below open one inside another at any place of its body,
the body itself being depth 0. A level is an if (an elif stays at the level of its if; an if written inside the
block of an else is one deeper), a for or while loop, a try (its except, else and finally stay at its level), a
with, and a match (a case opens none). A comprehension, a conditional expression, and / or and a lambda (one
expression) open none; a function defined inside another is measured on its own from 0 and adds nothing to the
function that holds it. The walk has no recursion."""
import ast
from typing import Dict, Iterable, List, Tuple

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_WITHS = (ast.With, ast.AsyncWith)
_TRIES = (ast.Try,) + ((ast.TryStar,) if hasattr(ast, "TryStar") else ())


def _is_elif(node: ast.If) -> bool:
    """Whether the else branch of an if is an elif: its one statement is an if at the column of the if (an if
    written inside the block of an else stands at a deeper column)"""
    return len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If) \
        and node.orelse[0].col_offset == node.col_offset


def _inner_blocks(node: ast.AST) -> List[Tuple[List[ast.stmt], bool]]:
    """The statement lists of a statement, each with whether it lies one level deeper (False for the statements of
    a class body, and for the elif that continues an if, which stands at the level of that if)"""
    if isinstance(node, ast.If):
        blocks = [(node.body, True)]
        return blocks + [(node.orelse, not _is_elif(node))]
    if isinstance(node, _LOOPS):
        return [(node.body, True), (node.orelse, True)]
    if isinstance(node, _TRIES):
        return [(node.body, True), (node.orelse, True), (node.finalbody, True)] + [
            (handler.body, True) for handler in node.handlers]
    if isinstance(node, _WITHS):
        return [(node.body, True)]
    if isinstance(node, ast.Match):
        return [(case.body, True) for case in node.cases]
    if isinstance(node, ast.ClassDef):
        return [(node.body, False)]
    return []


def python_nesting_depth(function: ast.AST) -> int:
    """The nesting depth of one Python function node (def / async def)"""
    deepest = 0
    pending: List[Tuple[ast.stmt, int]] = [(statement, 0) for statement in function.body]
    while pending:
        node, depth = pending.pop()
        if isinstance(node, _FUNCTION_NODES):
            continue  # measured on its own
        for statements, deeper in _inner_blocks(node):
            inner = depth + 1 if deeper else depth
            if statements and inner > deepest:
                deepest = inner
            pending.extend((statement, inner) for statement in statements)
    return deepest


def python_nesting_depths(function_nodes: Iterable[ast.AST]) -> Dict[ast.AST, int]:
    """node -> nesting depth of the Python function nodes the size check lists (checkers.size.SizeChecker.check)"""
    return {node: python_nesting_depth(node) for node in function_nodes}
