"""forbidden_patterns: names resolve scope by scope. Each scope (the module, a function or lambda, a class body, a
comprehension) has its own imports and bindings, and a call looks its name up from the innermost scope it can see
outwards: an import inside one function does not change what a name means in another, a binding that shadows an
imported name hides the dangerous call, and a direct call in a class body sees the class's own names (methods do not).
Decorators, default values, annotations and base classes belong to the scope around the definition, and the variables
of a comprehension stay inside it. JS/TS: without semicolons, eval(code) followed by a block on a later line is still a
call; a definition named eval whose body starts on a later line is recognized after a modifier such as function."""
import pytest

from headrace.checkers.patterns import ForbiddenPatternChecker


def _found(code, language="python"):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [(v.line, v.message) for v in checker.check(code, language, file_path="a")]


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


# ---------- imports belong to the scope that holds them ----------

@pytest.mark.parametrize("code, expected", [
    # An import inside helper does not hide the built-in eval in danger
    ("def helper():\n    from safe import eval\n    return eval\n\ndef danger(s):\n    return eval(s)\n",
     [(6, "eval")]),
    # A nested import of another loads does not hide the module-level pickle.loads
    ("from pickle import loads\n\ndef f(b):\n    from mylib import loads\n    return loads(b)\n\nloads(data)\n",
     [(7, "pickle.loads")]),
    # An import in a nested function stays in it: the enclosing function still calls the built-in
    ("def outer(s):\n    def inner():\n        from safe import eval\n        return eval(s)\n    return eval(s)\n",
     [(5, "eval")]),
    # An import in a function is seen by the functions it encloses
    ("def f():\n    from os import system\n    def g(c):\n        return system(c)\n    return g\n",
     [(4, "os.system")]),
    # A class-body import is seen by the direct calls of the body, not by its methods
    ("class Box:\n    from safe import eval\n    x = eval('1')\n    def m(self, s):\n        return eval(s)\n",
     [(5, "eval")]),
])
def test_imports_resolve_in_their_own_scope(code, expected):
    assert _found(code) == [(line, _dangerous(name)) for line, name in expected]


@pytest.mark.parametrize("code", [
    # A parameter that shadows an imported name hides the dangerous call
    "from os import system\n\ndef run(system):\n    return system('ls')\n",
    "import os\n\ndef run(os):\n    return os.system('ls')\n",
    # So does a local assignment
    "import pickle\n\ndef f(b):\n    pickle = make()\n    return pickle.loads(b)\n",
    # A class attribute is seen by a direct call in the class body
    "class Box:\n    eval = staticmethod(len)\n    x = eval('ab')\n",
    # A relative import binds a project name, not the built-in
    "from .safe import eval\neval(x)\n",
])
def test_bindings_that_shadow_a_name_hide_the_call(code):
    assert _found(code) == []


def test_a_class_attribute_is_not_seen_by_the_methods():
    code = "class Box:\n    eval = staticmethod(len)\n    def m(self, s):\n        return eval(s)\n"
    assert _found(code) == [(4, _dangerous("eval"))]


# ---------- what belongs to the scope around a definition ----------

@pytest.mark.parametrize("code, line, name", [
    # A default value is evaluated in the scope around the function, where exec is the built-in
    ("def run(exec, x=exec('ls')):\n    pass\n", 1, "exec"),
    ("def run(*, exec, x=exec('ls')):\n    pass\n", 1, "exec"),
    ("f = lambda eval=eval('1'): eval\n", 1, "eval"),
    # A decorator likewise
    ("@register(eval('x'))\ndef handler(eval):\n    return eval\n", 1, "eval"),
    # An annotation likewise
    ("def f(eval: eval('int')) -> None:\n    pass\n", 1, "eval"),
    ("def f(eval) -> eval('int'):\n    pass\n", 1, "eval"),
    # A base class of a class is evaluated outside the class body
    ("class A(eval('B')):\n    eval = 1\n", 1, "eval"),
])
def test_decorators_defaults_and_annotations_belong_to_the_outer_scope(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code, expected", [
    # The variable of a comprehension does not leak into the module
    ("[eval for eval in fns]\neval(s)\n", [2]),
    ("{compile: 1 for compile in fns}\ncompile(s, 'f', 'exec')\n", [2]),
    # Inside the comprehension it hides the built-in
    ("[eval(x) for eval in fns]\n", []),
    # The first iterable is evaluated in the scope around the comprehension
    ("[eval(1) for eval in eval(s)]\n", [1]),
])
def test_comprehension_variables_stay_inside(code, expected):
    assert [line for line, _ in _found(code)] == expected


# ---------- JS/TS: a call followed by a block on a later line ----------

@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("code, line", [
    ("if (ok) {\n  eval(code)\n  {\n    run()\n  }\n}\n", 2),
    ("eval(code)\n{\n  run()\n}\n", 1),
    ("function f() {\n  eval(code)\n\n  {\n    let y = 1\n  }\n}\n", 2),
    ("class A {\n  eval(node)\n  {\n    return node\n  }\n}\n", 2),
])
def test_js_eval_followed_by_a_block_on_a_later_line_is_a_call(code, line, language):
    assert _found(code, language) == [(line, _dangerous("eval"))]


@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("code", [
    "function eval(node)\n{\n  return node\n}\n",
    "class A {\n  static eval(node)\n  {\n    return node\n  }\n}\n",
    "class A {\n  async eval(node)\n  {\n    return node\n  }\n}\n",
    "const o = {\n  get eval()\n  {\n    return 1\n  }\n}\n",
    "if (ok) {\n  eval(node) { }\n}\n",
])
def test_js_definitions_after_a_modifier_or_with_the_body_on_the_same_line(code, language):
    assert _found(code, language) == []


@pytest.mark.parametrize("code, expected", [
    # Of two imports of one name in a scope, the later one counts
    ("from safe import system\nfrom os import system\nsystem('x')\n", [3]),
    ("from os import system\nfrom safe import system\nsystem('x')\n", []),
    # Above the call, the last binding of the name in its scope answers: a def after the import is the project's own
    # function (K10 A1, the lead's ruling of 2026-12-23 09:40; before, the import counted over it)
    ("from os import system\n\ndef system(c):\n    return c\n\nsystem('x')\n", []),
    ("def system(c):\n    return c\n\nfrom os import system\n\nsystem('x')\n", [6]),
])
def test_imports_of_one_name_in_one_scope(code, expected):
    assert [line for line, _ in _found(code)] == expected
