"""forbidden_patterns: a Python name the module binds hides a built-in dangerous call only in the scopes where Python
would look it up (module-level bindings and the local bindings of the functions that enclose the call; a method a
class body defines is an attribute, not a binding of any of these); findings come out ordered by line whatever their
kind; edge forms of the built-in Python and JS/TS calls; a JS/TS function or method definition named eval is not a
call; custom patterns number lines like the interpreter with CRLF and lone CR line breaks."""
import pytest

from headrace.checkers.patterns import ForbiddenPatternChecker

CUSTOM = [{"id": "no-print", "regex": r"\bprint\("}, {"id": "ends-with-x", "regex": r"x\)$"}]


def _found(code, language="python", dangerous=True, custom=()):
    checker = ForbiddenPatternChecker({"dangerous_calls": dangerous, "custom": list(custom)})
    return [(v.line, v.message) for v in checker.check(code, language, file_path="a")]


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


# ---------- Python: which bindings hide a built-in ----------

@pytest.mark.parametrize("code, line, name", [
    # A method named eval is an attribute of the class: the module function still calls the built-in
    ("class C:\n    def eval(self, n):\n        return n\n\ndef g(x):\n    return eval(x)\n", 6, "eval"),
    # Inside a method, the class's own eval is not in scope either
    ("class C:\n    def eval(self, n):\n        return n\n\n    def run(self, s):\n        return eval(s)\n", 6,
     "eval"),
    # A class attribute named exec does not hide the built-in at module level
    ("class C:\n    exec = None\n\nexec(code)\n", 4, "exec"),
    # A local of another function is not in scope
    ("def f():\n    compile = make()\n    return compile\n\ndef g(s):\n    return compile(s, 'f', 'exec')\n", 6,
     "compile"),
    # A parameter of another function is not in scope
    ("def f(eval):\n    return eval\n\ndef g(s):\n    return eval(s)\n", 5, "eval"),
])
def test_bindings_outside_the_scope_of_the_call_do_not_hide_the_built_in(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code", [
    # Module-level bindings, before or after the call
    "def compile(rules):\n    return rules\ncompile(x)\n",
    "def run(s):\n    return eval(s)\n\ndef eval(s):\n    return s\n",
    "class eval:\n    pass\neval(s)\n",
    # Local bindings of the function that holds the call, and of the functions around it
    "def run(exec):\n    return exec(cmd)\n",
    "def outer():\n    eval = make()\n    def inner(s):\n        return eval(s)\n    return inner\n",
    "def outer(compile):\n    return lambda s: compile(s)\n",
    "f = lambda eval: eval(s)\n",
])
def test_bindings_in_scope_of_the_call_hide_the_built_in(code):
    assert _found(code) == []


# ---------- Ordering ----------

def test_dangerous_calls_and_custom_patterns_interleave_by_line():
    code = "print(1)\neval(s)\nprint(2)\ndef f():\n    print(3)\n    eval(t)\nprint(4)\nexec(u)\n"
    assert _found(code, custom=CUSTOM) == [
        (1, "forbidden pattern 'no-print'"), (2, _dangerous("eval")), (3, "forbidden pattern 'no-print'"),
        (5, "forbidden pattern 'no-print'"), (6, _dangerous("eval")), (7, "forbidden pattern 'no-print'"),
        (8, _dangerous("exec"))]


def test_module_level_and_function_body_calls_interleave_by_line():
    code = ("import os\ndef f():\n    def g():\n        os.system('a')\n    eval(s)\nexec(t)\n"
            "class C:\n    def m(self):\n        os.popen('b')\ncompile(u, 'f', 'exec')\n")
    assert [line for line, _ in _found(code)] == [4, 5, 6, 9, 10]


def test_js_dangerous_calls_and_custom_patterns_interleave_by_line():
    code = "print(1);\nconst cp = require('child_process');\ncp.exec(c);\nprint(2);\neval(s);\n"
    assert _found(code, "javascript", custom=CUSTOM) == [
        (1, "forbidden pattern 'no-print'"), (3, _dangerous("child_process.exec")),
        (4, "forbidden pattern 'no-print'"), (5, _dangerous("eval"))]


# ---------- Edge forms of the built-in calls ----------

@pytest.mark.parametrize("code", [
    # Keyword arguments unpacked from a mapping may hold the Loader
    "import yaml\nyaml.load(s, **kw)\n",
    # A relative import names a module of the project, not the standard library's os
    "from .os import system\nsystem('x')\n",
    "from ..os import popen as p\np('x')\n",
])
def test_python_edge_forms_that_are_not_dangerous_calls(code):
    assert _found(code) == []


@pytest.mark.parametrize("code, line, name", [
    ("require('child_process')?.exec(cmd);\n", 1, "child_process.exec"),
    ("require('node:child_process') ?. execSync(cmd);\n", 1, "child_process.execSync"),
    ("import def, * as cp from 'child_process';\ncp.exec(x);\n", 2, "child_process.exec"),
])
def test_js_edge_forms_of_child_process_calls(code, line, name):
    assert _found(code, "javascript") == [(line, _dangerous(name))]


def test_js_default_and_namespace_import_of_child_process_are_both_bindings():
    code = "import cpd, * as cp from 'child_process';\ncpd.execSync(x);\ncp.exec(y);\n"
    assert _found(code, "javascript") == [(2, _dangerous("child_process.execSync")), (3, _dangerous("child_process.exec"))]


@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("code", [
    "class A {\n  eval(node) {\n    return node;\n  }\n}\n",
    "class A {\n  static eval(node) { return node; }\n}\n",
    "class A {\n  async eval(node) {\n    return node;\n  }\n}\n",
    "const o = { eval(n) { return n; } };\n",
    "const o = {\n  a: 1,\n  eval(n) {\n    return n;\n  },\n};\n",
    "function eval(node) {\n  return node;\n}\n",
])
def test_js_definitions_named_eval_are_not_calls(code, language):
    assert _found(code, language) == []


def test_ts_method_with_a_return_type_named_eval_is_not_a_call():
    code = "class A {\n  eval(node: Node): string {\n    return '';\n  }\n  private eval2(): void {}\n}\n"
    assert _found(code, "typescript") == []


@pytest.mark.parametrize("code, line", [
    ("const v = c ? eval(y) : z;\n", 1),
    ("if (ok) {\n  eval(s);\n}\n", 2),
    ("const o = { k: eval(s) };\n", 1),
    ("run(eval(s), x);\n", 1),
    ("class A {\n  run() {\n    return eval(this.src);\n  }\n}\n", 3),
])
def test_js_eval_calls_next_to_definitions_are_still_calls(code, line):
    assert _found(code, "javascript") == [(line, _dangerous("eval"))]


# ---------- Line breaks ----------

def test_custom_pattern_with_an_end_anchor_matches_before_crlf():
    for language in ("python", "javascript"):
        code = "a = 1\r\nf(x)\r\ng(y)\r\n"
        assert _found(code, language, dangerous=False, custom=CUSTOM) == [(2, "forbidden pattern 'ends-with-x'")]


@pytest.mark.parametrize("language", ["python", "javascript"])
def test_custom_pattern_line_numbers_with_lone_cr_line_breaks(language):
    code = "a = 1\rprint(x)\rb = 2\rprint(y)\r"
    assert _found(code, language, dangerous=False, custom=CUSTOM) == [
        (2, "forbidden pattern 'no-print'"), (2, "forbidden pattern 'ends-with-x'"),
        (4, "forbidden pattern 'no-print'")]


def test_python_lone_cr_line_numbers_agree_between_custom_patterns_and_dangerous_calls():
    code = "a = 1\rprint(x)\reval(s)\rprint(y)\r"
    assert _found(code, custom=CUSTOM[:1]) == [
        (2, "forbidden pattern 'no-print'"), (3, _dangerous("eval")), (4, "forbidden pattern 'no-print'")]
