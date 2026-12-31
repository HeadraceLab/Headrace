"""A JS/TS function whose generic parameter list holds an arrow type is recognized.

`function wrap<F extends (...args: any[]) => any>(fn: F)` (TypeScript) and `function wrap<F: (...Array<Args>) =>
mixed>(fn: F)` (Flow) used to be missing from the recognized functions: the generic list was taken to end at the `>`
of `=>`, where no parameter list follows. Inside a generic list `=>` is now read as one token, so the list ends at its
own `>`. The shapes are the ones found in React (commit cb7c59e) and the TypeScript form; the same generic list in
front of an arrow function assigned with const is read the same way. Recognition stays linear.

Mutant: `=>` no longer read as one token in a generic list (the shape tests fail).
"""

import pytest

from headrace.checkers import base
from headrace.checkers.base import js_function_names, js_symbols
from headrace.checkers.naming import NamingChecker
from headrace.scanner import ProjectScanner, parse_js_symbols
from _timing import fastest as _best

# Each shape: (file name, code, the functions recognized with their lines)
SHAPES = {
    "react-hooks-flow": (
        "ReactHooks.js",
        "export function useEffectEvent<Args, F: (...Array<Args>) => mixed>(\n  callback: F,\n): F {\n"
        "  return callback;\n}\n",
        [("useEffectEvent", 1)]),
    "react-fiber-hooks-flow": (
        "ReactFiberHooks.js",
        "function useEffectEventImpl<Args, Return, F: (...Array<Args>) => Return>(\n"
        "  payload: EventFunctionPayload<Args, Return, F>,\n) {\n  return payload;\n}\n",
        [("useEffectEventImpl", 1)]),
    "react-scheduler-flow": (
        "Scheduler.js",
        "function unstable_wrapCallback<T: (...Array<mixed>) => mixed>(callback: T): T {\n  return callback;\n}\n",
        [("unstable_wrapCallback", 1)]),
    "react-server-action-flow": (
        "ReactFlightDOMServerNode.js",
        "export function loadServerAction<F: (...any[]) => any>(id: string): Promise<F> {\n  return load(id);\n}\n",
        [("loadServerAction", 1)]),
    "react-devtools-flow": (
        "withPermissionsCheck.js",
        "export function withPermissionsCheck<T: (...$ReadOnlyArray<empty>) => mixed>(\n  options: PermissionsOptions,\n"
        "  callback: T,\n): T | (() => Promise<ReturnType<T>>) {\n  return callback;\n}\n",
        [("withPermissionsCheck", 1)]),
    "typescript": (
        "wrap.ts",
        "export function wrap<F extends (...args: any[]) => any>(fn: F): F {\n  return fn;\n}\n",
        [("wrap", 1)]),
    "typescript-two-arrows": (
        "pipe.ts",
        "function pipe<A extends () => void, B extends (a: A) => Array<Map<string, A>>>(a: A, b: B) {}\n",
        [("pipe", 1)]),
    "typescript-arrow-in-nested-generic": (
        "lazy.ts",
        "function lazy<T extends Promise<() => void>>(load: T) {}\n",
        [("lazy", 1)]),
    "typescript-generator": (
        "gen.ts",
        "function* each<F extends (x: number) => void>(fn: F) {}\n",
        [("each", 1)]),
    "typescript-arrow-function-value": (
        "bind.ts",
        "const bind = <F extends (...args: any[]) => any>(fn: F): F => fn;\n",
        [("bind", 1)]),
    "after-another-function": (
        "two.ts",
        "function first() {}\nfunction second<F extends () => void>(fn: F) {}\nfunction third() {}\n",
        [("first", 1), ("second", 2), ("third", 3)]),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_a_generic_list_with_an_arrow_type_is_recognized(shape):
    _, code, expected = SHAPES[shape]
    assert js_function_names(code) == expected
    assert js_symbols(code)[0] == expected
    assert parse_js_symbols(code)[0] == expected


@pytest.mark.parametrize("shape", ["react-scheduler-flow", "typescript"])
def test_the_scan_entry_lists_the_function(tmp_path, shape):
    name, code, expected = SHAPES[shape]
    (tmp_path / name).write_text(code, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "javascript", gitignore=None)
    scanner._use_tree_sitter = False
    entry = scanner.scan()["files"][0]
    assert entry["functions"] == [function for function, _ in expected]


def test_the_naming_check_sees_the_function():
    code = "export function Bad_name<F extends (...args: any[]) => any>(fn: F): F {\n  return fn;\n}\n"
    found = NamingChecker({}, "typescript").check(code, "src/wrap.ts")
    assert [(v.line, v.message) for v in found] == [
        (1, "function name 'Bad_name' does not follow the naming convention")]


# What stays as it was: the `>` that ends a generic list, comparisons, and a default type
UNCHANGED = {
    "generic-default": ("function make<T = any>(value: T) {}\n", [("make", 1)]),
    "generic-default-arrow-value": ("const make = <T = unknown>(value: T) => value;\n", [("make", 1)]),
    "comparison-then-call": ("const less = a < b && c > (d);\n", []),
    "arrow-result-compared": ("const check = a < (() => 1) > (b);\n", []),
    "generic-without-parameters": ("function broken<F extends () => void> {}\n", []),
}


@pytest.mark.parametrize("case", sorted(UNCHANGED))
def test_other_shapes_are_read_as_before(case):
    code, expected = UNCHANGED[case]
    assert js_function_names(code) == expected


# ---------- linear time ----------

# The small inputs; the large ones are four times as long
PATHOLOGICAL = {
    "arrows-in-unbalanced-generics": "function f<a => " * 8000,
    "arrow-types-never-closed": "function f<F extends (x) => " * 5000,
    "arrows-only": "function f<" + "=>" * 60000,
    "arrow-value-generics": "const f = <a => " * 8000,
    "closed-lists-without-parameters": "function f<a => b> " * 8000,
}


@pytest.mark.parametrize("kind", sorted(PATHOLOGICAL))
def test_arrow_types_in_generic_lists_stay_linear(kind):
    """Four times the input in at most eight times the time (the fastest of five runs, the baseline at least
    100 ms; quadratic would be sixteen times)"""
    small = PATHOLOGICAL[kind]
    large = small * 4

    def run(code):
        return _best(lambda: (parse_js_symbols(code), base.js_declarations(code, base.JS_FUNCTION_DECL)))

    t_small, t_large = run(small), run(large)
    assert t_large < 8 * max(t_small, 0.1), f"{t_small * 1000:.1f}ms -> {t_large * 1000:.1f}ms"
