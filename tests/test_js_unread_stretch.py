"""Ruling J3 (follow-up round of 2026-11-13, review finding B-1): on a line that holds more than one recognized
function declaration, the "could not read N functions" count takes a function only when an error or missing node
touches its own stretch of the line: from the start of its declaration to the start of the next recognized
declaration on that line, or the line's end. A line with one declaration keeps the rule of rework RJ5 (the line lies
in or touches an error or missing node).

Before, one syntax error anywhere on a one-line (minified) file counted every clean immediately invoked function on
it (`var A=function(){...}()`, which the grammar reads as a call and gives no record).

Mutant: every declaration on a line with an error counts again (the stretch tests fail).
"""
import pytest

from headrace import tree_sitter_parser
from headrace.scanner import parse_js_symbols
from _timing import fastest

# Lens B's min1.js: two clean IIFEs and a measured function; the error (`foo(1 2)`) lies in the stretch of `ok`
MIN1 = "var A=function(){return 1}();var B=function(x){return x}(2);function ok(){return 3}foo(1 2);\n"
# The error inside B's stretch (its call's arguments): B counts, A does not
IN_B = "var A=function(){return 1}();var B=function(x){return x}(1 2);function ok(){return 3}\n"
# Several clean IIFEs, the error at the start of the line, before the first declaration: none counts
BEFORE_ALL = "foo(1 2);var A=function(){return 1}();var B=function(){return 2}();var C=function(){return 3}();\n"
# Non-ASCII text before the error, which lies three characters before `function ok`: the columns are compared in the
# grammar's unit (bytes); read in characters against byte columns, the error would fall into the stretch of `ok`
WIDE = "var A=function(){return 'ääääää'}();var B=function(x){return x}(1 2);function ok(){return 3}\n"
# Rework RJ, RJ-4 (lens 2, L2-5): the error node `foo(1 2)` ends (its end column is exclusive) exactly where `var B`
# starts; it touches no declaration's stretch. Read inclusive, it would touch B's
ENDS_AT_B = "foo(1 2)var B=function(){return 2}();var C=function(){return 3}();\n"
# One declaration on the line: today's rule, the line holds an error, so it counts
ONE = "var A=function(){return 1}();foo(1 2);\n"
# A multi-line file: one declaration per line, unchanged
FLOW = ("// @flow\nexport function ta(a: number): number | string {\n  const y = <any>a;\n  return y;\n}\n"
        "foo(1);\n")


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(code, name="a.js"):
    return tree_sitter_parser.declared_function_report(name, code, parse_js_symbols(code)[0])


@pytest.mark.parametrize("name", ["a.js", "a.ts"])
def test_an_error_outside_the_stretches_of_clean_iifes_counts_none(name):
    _real_grammars()
    details, reason, unread = _report(MIN1, name)
    assert details == {("ok", 1): (1, 0, 1)} and reason is None and unread == 0


@pytest.mark.parametrize("code, unread", [(IN_B, 1), (BEFORE_ALL, 0), (WIDE, 1), (ENDS_AT_B, 0)],
                         ids=["error-in-b", "error-before-all", "non-ascii-before", "error-ending-where-b-starts"])
def test_only_the_function_whose_stretch_the_error_touches_counts(code, unread):
    _real_grammars()
    _, reason, count = _report(code)
    assert count == unread
    assert reason == (tree_sitter_parser.UNREADABLE if unread else None)


@pytest.mark.parametrize("code", [ONE, FLOW], ids=["one-declaration", "multi-line"])
def test_a_line_with_one_declaration_keeps_the_line_rule(code):
    _real_grammars()
    _, reason, unread = _report(code)
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


# The rule on given nodes ([first line, last line, first byte column, end byte column]) and stretches
# ({line: [(name, column, next declaration's column or None)]}), without a grammar
THREE = [("a", 0, 10), ("b", 10, 20), ("c", 20, None)]


@pytest.mark.parametrize("spans, touched", [
    ([[2, 2, 12, 14]], {("b", 2)}),
    ([[2, 2, 9, 11]], {("a", 2), ("b", 2)}),
    ([[2, 2, 10, 10]], {("b", 2)}),
    ([[2, 2, 25, 26]], {("c", 2)}),
    ([[1, 3, 5, 2]], {("a", 2), ("b", 2), ("c", 2), ("a", 3)}),
    ([[1, 2, 5, 3]], {("a", 2)}),
    ([[2, 4, 15, 1]], {("b", 2), ("c", 2), ("a", 3), ("b", 3), ("c", 3)}),
    ([[2, 2]], {("a", 2), ("b", 2), ("c", 2)}),
    ([[5, 5, 0, 30]], set()),
    ([[2, 2, 5, 10]], {("a", 2)}),
], ids=["inside-b", "across-a-and-b", "missing-at-b", "in-c-to-the-end", "from-an-earlier-line",
        "ending-in-a", "to-a-later-line", "no-columns", "other-line", "ending-where-b-starts"])
def test_the_stretches_a_node_touches(spans, touched):
    from headrace.ts_report import _touched_stretches
    assert _touched_stretches(spans, {2: THREE, 3: THREE, 4: [("d", 0, None)]}) == touched


def test_the_stretch_lookup_stays_near_linear():
    """House timing rule: four times the lines and nodes in at most eight times the time (fastest of five,
    floor 100 ms); every node spans many lines"""
    from headrace.ts_report import _touched_stretches

    def run(n):
        stretches = {line: THREE for line in range(1, n + 1)}
        spans = [[line, min(n, line + n // 2), 3, 4] for line in range(1, n + 1)]
        return fastest(_touched_stretches, spans, stretches)

    small, large = run(5000), run(20000)
    assert large < 8 * max(small, 0.1), f"{small * 1000:.1f}ms -> {large * 1000:.1f}ms"
