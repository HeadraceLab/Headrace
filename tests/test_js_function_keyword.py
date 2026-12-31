"""`function` is the keyword only when white space or `*` follows it (ruling D11.5).

`functionError('useState', 'handleClick')` (a call, React's ESLintRulesOfHooks-test.js) used to be recognized as a
function named `Error`. The keyword now needs white space or `*` after it, so such calls are no functions; the
shapes recognized before keep their results, and recognition stays linear.

Mutant: the keyword followed by nothing (`function\\s*`): the call tests fail.
"""

import pytest

from headrace.checkers import base
from headrace.checkers.base import js_function_names, js_symbols
from headrace.scanner import parse_js_symbols
from _timing import fastest as _best

CALLS = {
    "call": "functionError('useState', 'handleClick');\n",
    "call-in-array": "errors: [functionError('useState', 'a'), functionError('useState', 'b')],\n",
    "call-across-lines": "functionError(\n  'useHookInsideNormalFunction',\n  'normalFunctionWithHook',\n);\n",
    "member-like-name": "const x = functionName(1) + functional(2);\n",
}


@pytest.mark.parametrize("case", sorted(CALLS))
def test_a_call_whose_name_starts_with_function_is_no_function(case):
    code = CALLS[case]
    assert js_function_names(code) == []
    assert js_symbols(code)[0] == []
    assert parse_js_symbols(code)[0] == []


KEPT = {
    "declaration": ("function plain(a) {}\n", [("plain", 1)]),
    "generator-star-after": ("function* gen() {}\n", [("gen", 1)]),
    "generator-star-before-name": ("function *gen() {}\n", [("gen", 1)]),
    "generator-no-space": ("function*gen() {}\n", [("gen", 1)]),
    "tab-and-newline": ("function\t\n  spaced(a) {}\n", [("spaced", 1)]),
    "async-export": ("export async function load() {}\n", [("load", 1)]),
    "generic": ("function wrap<T>(value: T): T { return value; }\n", [("wrap", 1)]),
    "named-expression-value": ("module.exports = function named(x) {};\n", [("named", 1)]),
    "anonymous-expression": ("const f = function (x) {};\n", [("f", 1)]),
    "anonymous-generator-expression": ("const g = function*() {};\n", [("g", 1)]),
    "call-then-declaration": ("functionError('a');\nfunction real() {}\n", [("real", 2)]),
}


@pytest.mark.parametrize("case", sorted(KEPT))
def test_the_shapes_recognized_before_keep_their_results(case):
    code, expected = KEPT[case]
    assert js_function_names(code) == expected
    assert parse_js_symbols(code)[0] == expected


PATHOLOGICAL = {
    "keyword-then-spaces": "function" + " " * 40000 + "(",
    "repeated-keyword-spaces": "function      " * 8000,
    "repeated-call-like": "functionError(" * 8000,
    "stars-and-spaces": "function * * " * 8000,
}


@pytest.mark.parametrize("kind", sorted(PATHOLOGICAL))
def test_the_keyword_rule_stays_linear(kind):
    """Four times the input in at most eight times the time (the fastest of five runs, the baseline at least
    100 ms)"""
    small = PATHOLOGICAL[kind]
    large = small * 4

    def run(code):
        return _best(lambda: (parse_js_symbols(code), base.js_declarations(code, base.JS_FUNCTION_DECL)))

    t_small, t_large = run(small), run(large)
    assert t_large < 8 * max(t_small, 0.1), f"{t_small * 1000:.1f}ms -> {t_large * 1000:.1f}ms"
