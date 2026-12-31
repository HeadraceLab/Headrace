"""The nesting depth of a Python function (design-nesting-and-detection-20261128 section 1, tests 2 and 4; stream
q24a): read from checkers.nesting for every function the size check lists, since no output shows it yet."""
import ast

import pytest

from headrace.checkers.nesting import python_nesting_depths

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def depths(code: str) -> dict:
    """name -> nesting depth of every function the size check lists (ast.walk order, as SizeChecker.check)"""
    tree = ast.parse(code)
    found = python_nesting_depths(node for node in ast.walk(tree) if isinstance(node, _FUNCTIONS))
    return {node.name: depth for node, depth in found.items()}


def _nest(*heads: str, body: str = "g()") -> str:
    """def f(): with the heads one inside another around body"""
    lines = ["def f():"]
    for level, head in enumerate(heads, start=1):
        lines.append("    " * level + head)
    lines.append("    " * (len(heads) + 1) + body)
    return "\n".join(lines) + "\n"


SHAPES = [
    ("plain", "def f():\n    g()\n", {"f": 0}),
    ("if", _nest("if a:"), {"f": 1}),
    ("elif_chain", "def f():\n    if a:\n        g()\n" + "".join(f"    elif b{n}:\n        g()\n" for n in range(9))
     + "    else:\n        g()\n", {"f": 1}),
    ("if_in_else_block", "def f():\n    if a:\n        g()\n    else:\n        if b:\n            g()\n", {"f": 2}),
    ("for", _nest("for x in xs:"), {"f": 1}),
    ("async_for", "async def f():\n    async for x in xs:\n        g()\n", {"f": 1}),
    ("while_else", "def f():\n    while a:\n        g()\n    else:\n        if b:\n            g()\n", {"f": 2}),
    ("try", "def f():\n    try:\n        g()\n    except E:\n        if a:\n            g()\n    else:\n        g()\n"
     "    finally:\n        g()\n", {"f": 2}),
    ("try_body", "def f():\n    try:\n        if a:\n            g()\n    except Exception:\n        pass\n", {"f": 2}),
    ("with", _nest("with open(p) as h:"), {"f": 1}),
    ("async_with", "async def f():\n    async with a:\n        g()\n", {"f": 1}),
    ("match_case_opens_none", "def f():\n    match a:\n        case 1:\n            if b:\n                g()\n",
     {"f": 2}),
    ("comprehension_and_conditional", "def f():\n    v = [x for x in xs if x] if a and b else {y: 1 for y in ys}\n"
     "    w = (lambda x: x if x else 0)\n", {"f": 0}),
    ("named_inner_alone", "def f():\n    def inner():\n        if a:\n            if b:\n                g()\n"
     "    g()\n",
     {"f": 0, "inner": 2}),
    ("class_in_function", "def f():\n    class L:\n        def m(self):\n            if a:\n                g()\n",
     {"f": 0, "m": 1}),
    ("deep", _nest("if a:", "for x in xs:", "while b:", "with c:", "try:", body="g()\n" + " " * 20 + "except E:\n"
                   + " " * 24 + "g()"), {"f": 5}),
    ("ten_ifs", _nest(*[f"if a{n}:" for n in range(10)]), {"f": 10}),
]


@pytest.mark.parametrize("name, code, expected", SHAPES, ids=[item[0] for item in SHAPES])
def test_each_python_shape(name, code, expected):
    assert depths(code) == expected


def test_try_star_is_a_level():
    if not hasattr(ast, "TryStar"):
        pytest.skip("except* needs Python 3.11")
    code = "def f():\n    try:\n        g()\n    except* E:\n        if a:\n            g()\n"
    assert depths(code) == {"f": 2}


def test_an_elif_is_told_from_an_if_under_else_by_its_column():
    """else: followed by a lone if one level in is a deeper if, not an elif"""
    assert depths("def f():\n    if a:\n        g()\n    elif b:\n        if c:\n            g()\n") == {"f": 2}
