"""Container and leaf functions: a function whose body defines named functions (at any depth) is a container, any
other function a leaf. max_function_lines and warn_function_lines apply to the lines of a leaf and to the own lines of
a container (see test_size_own_lines); a container longer than max_function_lines is also one size violation at the
level of size.container_severity (default info) that names its nested functions."""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.size import SizeChecker
from headrace.cli_commands import lint_rules

LIMITS = {"max_file_lines": 500, "max_function_lines": 5, "max_class_methods": 20}

# create_core spans 8 lines and defines 3 nested functions (first, second, and third inside second); second is a
# container of 4 lines, first and third are leaves
CONTAINER = ("def create_core():\n"
             "    def first():\n"
             "        return 1\n"
             "    def second():\n"
             "        def third():\n"
             "            return 3\n"
             "        return third\n"
             "    return first, second\n")
LONG_LEAF = "def long_one():\n" + "    x = 1\n" * 7
CONTAINER_MESSAGE = "container function 'create_core' spans 8 lines and defines 3 nested functions"
# a container function gets the function's sentence (the lead's ruling A of 2026-12-06 on the designer's section 1)
CONTAINER_SUGGESTION = FUNCTION_ADVICE = (
    "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason")
REFUSED = "rules file cannot be loaded, a mistake in it would loosen the gate: "


def _sizes(checker, code):
    return [(v.message, v.severity, v.line) for v in checker.check(code, file_path="a.py") if v.type == "size"]


def test_long_container_is_one_info_violation_naming_its_nested_functions():
    violations = [v for v in SizeChecker(dict(LIMITS)).check(CONTAINER, file_path="a.py") if v.type == "size"]
    assert [(v.message, v.severity, v.line, v.suggestion) for v in violations] == [
        (CONTAINER_MESSAGE, "info", 1, CONTAINER_SUGGESTION)]


def test_long_leaf_keeps_the_function_length_violation():
    assert _sizes(SizeChecker(dict(LIMITS)), LONG_LEAF) == [("function 'long_one' exceeds 5 lines (8 lines)", "warning", 1)]


@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_container_severity_sets_the_level_of_container_violations(level):
    checker = SizeChecker({**LIMITS, "container_severity": level, "severity": "error"})
    assert _sizes(checker, CONTAINER) == [(CONTAINER_MESSAGE, level, 1)]


def test_size_severity_does_not_set_the_level_of_containers():
    assert _sizes(SizeChecker({**LIMITS, "severity": {"function": "error"}}), CONTAINER) == [(CONTAINER_MESSAGE, "info", 1)]


def test_soft_threshold_passes_a_container_whose_own_lines_are_within_it():
    # create_core has 2 lines of its own: its nested functions cover lines 2-7
    checker = SizeChecker({"max_function_lines": 10, "warn_function_lines": 4})
    assert _sizes(checker, CONTAINER) == []
    assert _sizes(checker, LONG_LEAF) == [("function 'long_one' exceeds 4 lines (8 lines); the limit is 10", "info", 1)]


def test_container_within_the_limit_is_not_reported():
    assert _sizes(SizeChecker({"max_function_lines": 8}), CONTAINER) == []


def test_methods_of_a_class_defined_inside_count_as_nested_functions():
    code = ("def make():\n"
            "    class Local:\n"
            "        def run(self):\n"
            "            return 1\n"
            "        async def stop(self):\n"
            "            return 2\n"
            "    return Local\n")
    assert _sizes(SizeChecker(dict(LIMITS)), code) == [
        ("container function 'make' spans 7 lines and defines 2 nested functions", "info", 1)]


def test_async_container_with_one_nested_function():
    code = "async def outer():\n    async def inner():\n        return 1\n" + "    x = 1\n" * 4 + "    return inner\n"
    assert _sizes(SizeChecker(dict(LIMITS)), code) == [
        ("function 'outer' has 6 lines of its own (8 lines in all, 1 nested function) and exceeds 5 lines",
         "warning", 1),
        ("container function 'outer' spans 8 lines and defines 1 nested function", "info", 1)]


def test_lambdas_do_not_make_a_container():
    code = "def handlers():\n    first = lambda: 1\n    second = lambda: 2\n" + "    x = 1\n" * 4 + "    return first, second\n"
    assert _sizes(SizeChecker(dict(LIMITS)), code) == [("function 'handlers' exceeds 5 lines (8 lines)", "warning", 1)]


def test_sibling_functions_are_not_nested_in_each_other():
    code = LONG_LEAF + "def other():\n" + "    y = 2\n" * 7
    assert _sizes(SizeChecker(dict(LIMITS)), code) == [("function 'long_one' exceeds 5 lines (8 lines)", "warning", 1),
                                                       ("function 'other' exceeds 5 lines (8 lines)", "warning", 9)]


def test_container_whose_last_lines_are_a_nested_function():
    code = "def register():\n" + "    x = 1\n" * 4 + "    def handler():\n        return x\n"
    assert _sizes(SizeChecker(dict(LIMITS)), code) == [
        ("container function 'register' spans 7 lines and defines 1 nested function", "info", 1)]


def test_function_lengths_measured_elsewhere_take_an_optional_nested_count():
    checker = SizeChecker({"max_function_lines": 50})
    violations = checker.check_function_lengths([("createArchiveCore", 3, 374, 16), ("loadUser", 400, 64, 0),
                                                 ("render", 470, 60)], "src/a.js")
    assert [(v.message, v.severity, v.line, v.suggestion) for v in violations] == [
        ("container function 'createArchiveCore' spans 374 lines and defines 16 nested functions", "info", 3,
         CONTAINER_SUGGESTION),
        ("function 'loadUser' exceeds 50 lines (64 lines)", "warning", 400, FUNCTION_ADVICE),
        ("function 'render' exceeds 50 lines (60 lines)", "warning", 470, FUNCTION_ADVICE),
    ]


@pytest.mark.parametrize("value", ["fatal", 3, ["error"], None])
def test_standalone_checker_with_an_unusable_container_severity_uses_info(value):
    assert _sizes(SizeChecker({**LIMITS, "container_severity": value}), CONTAINER) == [(CONTAINER_MESSAGE, "info", 1)]


def test_nested_span_counts_counts_every_depth_and_merges_equal_spans():
    from headrace.checkers.size import nested_span_counts
    spans = [(1, 100), (2, 10), (3, 5), (3, 5), (20, 30), (90, 100), (200, 300)]
    assert nested_span_counts(spans) == {(1, 100): 4, (2, 10): 1, (3, 5): 0, (20, 30): 0, (90, 100): 0, (200, 300): 0}


# ---------- size.container_severity in the rules file ----------

def _project(tmp_path, size_rules):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("size:\n  max_function_lines: 5\n" + size_rules, encoding="utf-8")
    (tmp_path / "a.py").write_text(CONTAINER, encoding="utf-8")
    return Headrace(str(tmp_path), language="python")


def _check_sizes(guard):
    return [(v.message, v.severity) for v in guard.check_file("a.py").violations if v.type == "size"]


def test_rules_file_container_severity_reaches_check_file(tmp_path):
    guard = _project(tmp_path, "  container_severity: error\n")
    assert _check_sizes(guard) == [(CONTAINER_MESSAGE, "error")]
    assert guard.check_file("a.py").go_ahead is False


def test_default_container_severity_is_info(tmp_path):
    guard = _project(tmp_path, "")
    assert _check_sizes(guard) == [(CONTAINER_MESSAGE, "info")]


@pytest.mark.parametrize("value", ["fatal", "1", "[error]", "true"])
def test_invalid_container_severity_is_a_refusal(tmp_path, caplog, value):
    """A wrong level could check less: the rules file cannot be loaded (design K1, line A1), where the level fell back
    to info beside the file's other keys; the check fails with the rules file's finding"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, f"  container_severity: {value}\n")
        result = guard.check_file("a.py")
    assert guard._config_manager.loaded_from is None and guard.config["size"].get("max_function_lines") != 5
    assert [v.type for v in result.violations if v.severity == "error"] == ["rules_file"] and not result.go_ahead
    messages = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(m.startswith(REFUSED) and "(size.container_severity at line 3 is " in m for m in messages), messages


def test_rules_check_reports_an_invalid_container_severity(tmp_path):
    _project(tmp_path, "  container_severity: fatal\n")
    findings = lint_rules(tmp_path)
    assert any(f["level"] == "error" and f["message"] == REFUSED + ".headrace/rules.yaml (size.container_severity at line "
               "3 is 'fatal'; a right value is error, warning or info)" for f in findings), findings
