"""Rework RJ7 (Addendum 15): a length from the second (TSX) parse of a JavaScript file is used when every error or
missing node inside the function's node is local by the rule the other languages use (`_error_is_local`: the errors
on one line, the node ending on the line of the } that closes its body's {), with three adaptations for JS/TS: the
body type `statement_block` (an arrow function with an expression body that holds an error stays refused), the brace
pairs found on code masked with `mask_js`, and the function value node of a const/let/var record. Any other error
refuses the length (RJ1).

Flow-only syntax the TSX grammar recovers from on one line, an inexact object type `{ ..., ... }` or a variance mark
`+a`, leaves the right length; lens 4's runaway case (65 lines for a 4-line function) stays refused.

Mutants: every error refused again (the measured tests fail); the brace pairs found on unmasked code (the `}` in a
string test fails).
"""
import pytest

from headrace import tree_sitter_parser
from headrace.scanner import parse_js_symbols

FILL = "".join(f"foo({i});\n" for i in range(60))
SYN4 = ("// @flow\nexport function ta(a: number): number | string {\n  const y = <any>a;\n  return y;\n}\n\n" + FILL)
# A { in a string inside the runaway function, a } in a string on the last line
SYN4_BRACES = ('// @flow\nexport function ta(a: number): number | string {\n  const s = "{";\n  const y = <any>a;\n'
               '  return y;\n}\n\n' + FILL + 'foo("}");\n')
INEXACT = "export function pick(o: {a: number, ...}): number | string {\n  return o.a;\n}\n"
INEXACT_LINES = "export function pick(o: {\n  a: number,\n  ...\n}): number | string {\n  return o.a;\n}\n"
VARIANCE = "export function pick(o: {+a: number}): number | string {\n  return o.a;\n}\n"
CONST_INEXACT = "const pick = (o: {a: number, ...}): number | string => {\n  return o.a;\n};\n"
# A } in a string in the body: on unmasked code it would close the body's {
CLOSE_IN_STRING = 'export function pick(o: {a: number, ...}): number | string {\n  const s = "}";\n  return o.a + s;\n}\n'
# React's getDispatcherRef shape: a variance mark and `...` on two lines of the signature
TWO_LINES = ("export function getDispatcherRef(renderer: {\n  +currentDispatcherRef?: X | Y,\n  ...\n}): void | Z {\n"
             "  return renderer;\n}\n")
# An expression-bodied arrow whose node holds an error: no body brace, refused
EXPRESSION_BODY = "const pick = (o: {+a: number}): number | string =>\n  o.a;\n"


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(code):
    return tree_sitter_parser.declared_function_report("a.js", code, parse_js_symbols(code)[0])


@pytest.mark.parametrize("code, key, length", [
    (INEXACT, ("pick", 1), 3),
    (INEXACT_LINES, ("pick", 1), 6),
    (VARIANCE, ("pick", 1), 3),
    (CONST_INEXACT, ("pick", 1), 3),
    (CLOSE_IN_STRING, ("pick", 1), 4),
], ids=["inexact-object", "inexact-object-over-lines", "variance-mark", "const-arrow", "closing-brace-in-string"])
def test_a_local_error_keeps_the_second_parse_length(code, key, length):
    _real_grammars()
    details, reason, unread = _report(code)
    assert details == {key: (length, 0, length)} and reason is None and unread == 0


@pytest.mark.parametrize("code, key", [
    (SYN4, ("ta", 2)),
    (SYN4_BRACES, ("ta", 2)),
    (TWO_LINES, ("getDispatcherRef", 1)),
    (EXPRESSION_BODY, ("pick", 1)),
], ids=["lens-4-runaway", "runaway-with-braces-in-strings", "errors-on-two-lines", "expression-body"])
def test_any_other_error_refuses_the_length(code, key):
    _real_grammars()
    details, reason, unread = _report(code)
    assert key not in details
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1
