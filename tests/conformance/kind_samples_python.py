"""The samples of Python's kinds of function that the function length check does not measure (queue row KN-1): a
lambda outside every def (a def's own lines are measured, its decorators stand before them), at module level or in a
class body; read by Python's ast, exactly."""
from typing import Dict, List, Tuple

_PROJECT = ({"setup.py": ""}, "src/a.py")

_MODULE = {
    "positive": [("one line", "key = lambda x: x\n"),
                 ("in a call", "items = sorted([2, 1], key=lambda x: x)\n"),
                 ("in a decorator of a function", "@register(lambda: 1)\ndef run():\n    return 1\n"),
                 ("in a lambda at module level", "make = lambda: (lambda x: x)\n")],
    "broken": [("next line", "key = (\n    lambda x: x\n)\n"),
               ("comment between", "key = (  # the key\n    lambda x:\n    x\n)\n")],
    "negative": [("string", "s = 'lambda x: x'\n"),
                 ("comment", "# key = lambda x: x\nkey = 1\n"),
                 ("identifier", "lambda_count = 1\n"),
                 ("call", "def run(xs):\n    return sorted(xs, key=lambda x: x)\n"),
                 ("default of a parameter", "def run(key=lambda x: x):\n    return key\n"),
                 ("in a class body", "class A:\n    key = lambda self: 1\n")],
}
_CLASS = {
    "positive": [("one line", "class A:\n    key = lambda self: 1\n"),
                 ("in a call", "class A:\n    items = sorted([2, 1], key=lambda x: x)\n"),
                 ("in a decorator of a method", "class A:\n    @wrap(lambda: 1)\n    def run(self):\n        return 1\n"),
                 ("in a nested class", "class A:\n    class B:\n        key = lambda self: 1\n")],
    "broken": [("next line", "class A:\n    key = (\n        lambda self: 1\n    )\n"),
               ("comment between", "class A:\n    key = (  # the key\n        lambda self:\n        1\n    )\n")],
    "negative": [("string", "class A:\n    s = 'lambda self: 1'\n"),
                 ("comment", "class A:\n    # key = lambda self: 1\n    key = 1\n"),
                 ("identifier", "class A:\n    lambda_value = 1\n"),
                 ("call", "class A:\n    def run(self):\n        return (lambda: 1)()\n"),
                 ("at module level", "key = lambda x: x\n"),
                 ("class in a function", "def make():\n    class A:\n        key = lambda self: 1\n    return A\n")],
}

PYTHON_SAMPLES: Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]] = {
    ("python", "lambda at module level"): (*_PROJECT, _MODULE),
    ("python", "lambda in a class body"): (*_PROJECT, _CLASS),
}

_BODY = "".join(f"    a{index} = compute({index}, [1, 2, 3], {{'k': {index}}}) + 1\n" for index in range(8)) + "    return a7\n"
# (language, shape) -> (marker files, path, code) for tests/test_core_language_matrix_runs.py: two of the kind with
# one body beside two plain functions with one body (the duplicate-bodies check finds the plain ones alone)
_PLAIN = "def f1():\n" + _BODY + "def f2():\n" + _BODY
_LAMBDA = "(lambda: [1, 2, 3, 4, 5, 6, 7, 8])"
PYTHON_MATRIX = {
    ("python", "lambda at module level"): (*_PROJECT, f"g1 = {_LAMBDA}\ng2 = {_LAMBDA}\n" + _PLAIN),
    ("python", "lambda in a class body"): (*_PROJECT, f"class A:\n    g1 = {_LAMBDA}\n    g2 = {_LAMBDA}\n" + _PLAIN),
}
