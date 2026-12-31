"""The nesting depth is computed only when a caller asks for it (stream q24a, the lead's repair of 2026-11-28): a
project that does not use the limit pays nothing. Off by default on every path, the records carry no depth, the
details stay (lines, nested, own lines) and the measured functions (name, line, lines, nested, own lines); asked for
(nesting=True), the tree-sitter walk, in this process and in the worker, and R's pass give it."""
import pytest

from headrace import tree_sitter_parser
from headrace.checkers.duplication import measured_function_report
from headrace.r_symbols import measured_r_functions, r_symbols

JS = "function f(a) {\n  if (a) {\n    for (const x of a) {\n      g(x);\n    }\n  }\n}\n"
R = "f <- function(x) {\n  if (x) {\n    for (i in x) {\n      g(i)\n    }\n  }\n}\n"


def _grammars():
    pytest.importorskip("tree_sitter")
    if "javascript" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for JavaScript is not installed")


@pytest.mark.parametrize("worker", [False, True], ids=["in-process", "worker"])
def test_the_walk_computes_no_depth_unless_asked(worker):
    _grammars()
    parser = tree_sitter_parser.get_tree_sitter_parser() if worker else tree_sitter_parser.TreeSitterParser(
        use_worker=False)
    plain = parser.parse_file("a.js", JS)
    asked = parser.parse_file("a.js", JS, nesting=True)
    assert all("nesting_depth" not in record for record in plain.functions)
    assert [record["nesting_depth"] for record in asked.functions] == [2]


def test_the_details_carry_the_depth_only_when_asked():
    _grammars()
    plain, reason, _ = tree_sitter_parser.declared_function_report("a.js", JS, [("f", 1)])
    asked, _, _ = tree_sitter_parser.declared_function_report("a.js", JS, [("f", 1)], nesting=True)
    assert reason is None and plain == {("f", 1): (7, 0, 7)} and asked == {("f", 1): (7, 0, 7, 2)}


def test_the_measured_functions_carry_the_depth_only_when_asked():
    _grammars()
    assert measured_function_report("a.js", JS, "javascript")[0] == [("f", 1, 7, 0, 7)]
    assert measured_function_report("a.js", JS, "javascript", nesting=True)[0] == [("f", 1, 7, 0, 7, 2)]


def test_r_measures_the_depth_only_when_asked():
    assert measured_r_functions(R) == [("f", 1, 7, 0, 7)]
    assert measured_r_functions(R, nesting=True) == [("f", 1, 7, 0, 7, 2)]
    assert r_symbols(R).functions[0].nesting_depth == 0
    assert r_symbols(R, nesting=True).functions[0].nesting_depth == 2
    assert measured_function_report("R/a.R", R, "r")[0] == [("f", 1, 7, 0, 7)]
    assert measured_function_report("R/a.R", R, "r", nesting=True)[0] == [("f", 1, 7, 0, 7, 2)]


def test_the_size_check_does_not_measure_python_depths(monkeypatch):
    from headrace.checkers import nesting
    from headrace.checkers.size import SizeChecker

    def refuse(_):
        raise AssertionError("the depth was computed")

    monkeypatch.setattr(nesting, "python_nesting_depth", refuse)
    SizeChecker({}).check("def f():\n    if a:\n        g()\n", file_path="a.py")
