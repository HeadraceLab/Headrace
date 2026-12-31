"""size soft thresholds, per-kind severity, and the thresholds in effect reported with every check result.

- size.warn_file_lines / size.warn_function_lines (optional positive integers below the matching max_*): a file or
  function above the soft threshold but within the limit is recorded as an info-level size violation, whatever
  size.severity says; above the limit only the limit's own violation is recorded. Methods per class have no soft
  threshold.
"""
import json
import logging
import sys

import pytest

from headrace import Headrace, cli
from headrace.checkers.size import SizeChecker
from headrace.config_keys import DEFAULT_RANGE_PERCENT, largest_size_default
from _size_limits import CLASS, FILE, FUNCTION, limit
from headrace.config import ConfigManager
from headrace.core import CheckResult
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool

SOFT = {"max_file_lines": 10, "warn_file_lines": 8, "max_function_lines": 5, "warn_function_lines": 3,
        "max_class_methods": 2}


def _lines(n):
    return "x = 1\n" * n


def _function(body_lines, name="f"):
    """A Python function of 1 + body_lines lines"""
    return f"def {name}():\n" + "    x = 1\n" * body_lines


def _sizes(violations):
    return [(v.message, v.severity) for v in violations if v.type == "size"]


# ---------- 1. Soft thresholds ----------

def test_file_above_soft_threshold_is_an_info_violation():
    violations = SizeChecker(dict(SOFT)).check_file_lines(_lines(9), "a.py")
    assert _sizes(violations) == [("file exceeds 8 lines (9 lines); the limit is 10", "info")]
    assert violations[0].suggestion == "look at whether the file holds more than one responsibility"


@pytest.mark.parametrize("count", [0, 8])
def test_file_at_or_below_soft_threshold_has_no_size_violation(count):
    assert SizeChecker(dict(SOFT)).check_file_lines(_lines(count), "a.py") == []


def test_file_at_the_limit_is_still_only_a_soft_violation():
    assert _sizes(SizeChecker(dict(SOFT)).check_file_lines(_lines(10), "a.py")) == [
        ("file exceeds 8 lines (10 lines); the limit is 10", "info")]


def test_file_above_the_limit_records_only_the_limit():
    """Above the limit, the limit's finding alone: within the range above it at info, above the range a warning"""
    assert _sizes(SizeChecker(dict(SOFT)).check_file_lines(_lines(11), "a.py")) == [
        ("file exceeds 10 lines (11 lines)", "info")]
    assert _sizes(SizeChecker(dict(SOFT)).check_file_lines(_lines(12), "a.py")) == [
        ("file exceeds 10 lines (12 lines)", "warning")]


def test_function_above_soft_threshold_is_an_info_violation():
    violations = SizeChecker({**SOFT, "max_file_lines": 500}).check(_function(3), file_path="a.py")
    assert _sizes(violations) == [("function 'f' exceeds 3 lines (4 lines); the limit is 5", "info")]
    assert violations[0].line == 1
    assert violations[0].suggestion == "look at whether the function does more than one thing"


def test_function_above_the_limit_records_only_the_limit():
    violations = SizeChecker({**SOFT, "max_file_lines": 500}).check(_function(5), file_path="a.py")
    assert _sizes(violations) == [("function 'f' exceeds 5 lines (6 lines)", "warning")]


def test_function_lengths_measured_elsewhere_use_the_soft_threshold():
    checker = SizeChecker(dict(SOFT))
    assert _sizes(checker.check_function_lengths([("small", 1, 3), ("mid", 5, 4), ("big", 9, 6)], "a.js")) == [
        ("function 'mid' exceeds 3 lines (4 lines); the limit is 5", "info"),
        ("function 'big' exceeds 5 lines (6 lines)", "warning"),
    ]


@pytest.mark.parametrize("severity", ["error", "warning", "info"])
def test_soft_violations_are_info_whatever_size_severity_says(severity):
    checker = SizeChecker({**SOFT, "severity": severity})
    assert [s for _, s in _sizes(checker.check_file_lines(_lines(9), "a.py"))] == ["info"]
    assert [s for _, s in _sizes(checker.check_function_lengths([("f", 1, 4)], "a.py"))] == ["info"]


def test_without_soft_thresholds_nothing_below_the_limit_is_reported():
    checker = SizeChecker({"max_file_lines": 10, "max_function_lines": 5})
    assert checker.check_file_lines(_lines(10), "a.py") == []
    assert checker.check_function_lengths([("f", 1, 5)], "a.py") == []


@pytest.mark.parametrize("value", [True, 0, 10, 12, "8"])
def test_checker_on_its_own_ignores_an_unusable_soft_threshold(value):
    """Used on its own, SizeChecker takes the section as given: a soft threshold that is not a positive integer below
    the limit has no effect"""
    checker = SizeChecker({"max_file_lines": 10, "warn_file_lines": value,
                           "max_function_lines": 10, "warn_function_lines": value})
    assert checker.check_file_lines(_lines(10), "a.py") == []
    assert checker.check_function_lengths([("f", 1, 10)], "a.py") == []


def test_methods_per_class_have_no_soft_threshold():
    code = "class A:\n    def a(self):\n        pass\n    def b(self):\n        pass\n"
    checker = SizeChecker({"max_class_methods": 2, "warn_class_methods": 1})
    assert _sizes(checker.check(code, file_path="a.py")) == []


def _project(tmp_path, size_rules, files=None):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("size:\n" + size_rules, encoding="utf-8")
    for name, text in (files or {}).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path), language="python")


def test_rules_file_soft_thresholds_reach_check_file_and_check_new_code(tmp_path):
    guard = _project(tmp_path, "  max_file_lines: 10\n  warn_file_lines: 8\n"
                               "  max_function_lines: 5\n  warn_function_lines: 3\n",
                     {"a.py": _function(3) + _lines(5)})
    expected = [("file exceeds 8 lines (9 lines); the limit is 10", "info"),
                ("function 'f' exceeds 3 lines (4 lines); the limit is 5", "info")]
    assert sorted(_sizes(guard.check_file("a.py").violations)) == sorted(expected)
    assert sorted(_sizes(guard.check_new_code("b.py", _function(3) + _lines(5)).violations)) == sorted(expected)


def _size_config(tmp_path, size_rules, caplog, languages=("python",)):
    rules = tmp_path / "rules.yaml"
    rules.write_text("size:\n" + size_rules, encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        manager = ConfigManager(tmp_path, config_path=str(rules))
        manager.language, manager.languages = languages[0], languages  # the project's languages, as Headrace sets them
        size = manager.get_size_config()
    return size, [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("value", ["0", "-3", "abc", "true", "2.5", "[8]"])
@pytest.mark.parametrize("key", ["warn_file_lines", "warn_function_lines"])
def test_invalid_soft_threshold_is_dropped_with_a_warning(tmp_path, caplog, key, value):
    size, messages = _size_config(tmp_path, f"  {key}: {value}\n", caplog)
    assert key not in size
    assert any(f"size.{key}" in m for m in messages), messages


@pytest.mark.parametrize("key, limit_key, limit", [("warn_file_lines", "max_file_lines", 100),
                                                   ("warn_function_lines", "max_function_lines", 20)])
@pytest.mark.parametrize("offset", [0, 1])
def test_soft_threshold_not_below_its_limit_is_dropped_with_a_warning(tmp_path, caplog, key, limit_key, limit,
                                                                       offset):
    size, messages = _size_config(tmp_path, f"  {limit_key}: {limit}\n  {key}: {limit + offset}\n", caplog)
    assert key not in size
    assert size[limit_key] == limit
    assert any(f"size.{key}" in m and f"{limit_key} ({limit})" in m for m in messages), messages


@pytest.mark.parametrize("key, default", [("warn_file_lines", largest_size_default("max_file_lines")),
                                          ("warn_function_lines", largest_size_default("max_function_lines"))])
def test_soft_threshold_is_compared_with_the_default_limit_when_none_is_set(tmp_path, caplog, key, default):
    """Where no limit is written, a shared soft threshold is read against the largest built-in limit of the families
    (design A): it is in effect for the files whose limit lies above it, so it is kept where the project reads such a
    family (all ten here) and dropped where it lies below none of the project's (the lead's ruling 2 of 2026-12-13)"""
    every = ("python", "javascript", "go", "java", "rust", "php", "csharp", "swift", "cpp", "r")
    size, messages = _size_config(tmp_path, f"  {key}: {default}\n", caplog, every)
    assert key not in size and messages
    size, messages = _size_config(tmp_path, f"  {key}: {default - 1}\n", caplog, every)
    assert size[key] == default - 1
    size, messages = _size_config(tmp_path, f"  {key}: {default - 1}\n", caplog, ("go",))  # Go alone: below none
    assert key not in size and any(f"size.{key} should be a positive integer less than" in m for m in messages)


def test_an_invalid_limit_beside_a_soft_threshold_is_a_refusal(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  max_file_lines: zero\n  warn_file_lines: 400\n", caplog)
    assert size == {}  # a refusal (design K1, line A1): the built-in rules apply
    assert any("(size.max_file_lines at line 2 is " in m for m in messages), messages


def test_valid_soft_thresholds_are_kept_without_warnings(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  max_file_lines: 500\n  warn_file_lines: 400\n"
                                            "  max_function_lines: 50\n  warn_function_lines: 40\n", caplog)
    assert (size["warn_file_lines"], size["warn_function_lines"]) == (400, 40)
    assert messages == []


# ---------- 2. Per-kind severity ----------

LONG_FILE = _lines(12)
LONG_FUNCTION = _function(8)
BIG_CLASS = "class Big:\n" + "".join(f"    def m{i}(self):\n        pass\n" for i in range(4))
LIMITS = {"max_file_lines": 10, "max_function_lines": 5, "max_class_methods": 3}


def _severity_by_kind(checker):
    """{kind: severity} of the limit violations of a long file, a long function, and a big class"""
    found = {}
    for kind, code in (("file", LONG_FILE), ("function", LONG_FUNCTION), ("class", BIG_CLASS)):
        sizes = [v for v in checker.check(code, file_path="a.py") if v.type == "size"
                 and v.message.startswith(kind)]
        assert len(sizes) == 1, (kind, sizes)
        found[kind] = sizes[0].severity
    return found


def test_severity_mapping_sets_the_level_per_kind():
    checker = SizeChecker({**LIMITS, "severity": {"file": "error", "function": "info", "class": "warning"}})
    assert _severity_by_kind(checker) == {"file": "error", "function": "info", "class": "warning"}


def test_severity_mapping_kinds_left_out_are_warning():
    checker = SizeChecker({**LIMITS, "severity": {"class": "error"}})
    assert _severity_by_kind(checker) == {"file": "warning", "function": "warning", "class": "error"}


def test_severity_string_still_applies_to_every_kind():
    checker = SizeChecker({**LIMITS, "severity": "error"})
    assert _severity_by_kind(checker) == {"file": "error", "function": "error", "class": "error"}


def test_severity_mapping_reaches_function_lengths_measured_elsewhere():
    checker = SizeChecker({**LIMITS, "severity": {"function": "error"}})
    assert [v.severity for v in checker.check_function_lengths([("loadUser", 1, 8)], "a.js")] == ["error"]
    assert [v.severity for v in checker.check_file_lines(LONG_FILE, "a.js")] == ["warning"]


def test_soft_violations_stay_info_under_a_severity_mapping():
    checker = SizeChecker({**SOFT, "severity": {"file": "error", "function": "error"}})
    assert [v.severity for v in checker.check_file_lines(_lines(9), "a.py")] == ["info"]
    assert [v.severity for v in checker.check_function_lengths([("f", 1, 4)], "a.py")] == ["info"]


def test_valid_severity_mapping_is_kept_without_warnings(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  severity:\n    file: error\n    function: info\n", caplog)
    assert size["severity"] == {"file": "error", "function": "info"}
    assert messages == []


@pytest.mark.parametrize("value", ["fatal", "null", "1", "[error]"])
def test_invalid_severity_in_mapping_is_a_refusal(tmp_path, caplog, value):
    size, messages = _size_config(tmp_path, f"  severity:\n    file: error\n    class: {value}\n", caplog)
    assert "severity" not in size  # a refusal (design K1, line A1): the built-in rules apply
    assert any("would loosen the gate" in m and "(size.severity.class at line 4 is " in m for m in messages), messages


def test_unknown_kind_in_severity_mapping_is_a_refusal(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  severity:\n    files: error\n    function: info\n", caplog)
    assert "severity" not in size  # a refusal (design K1, line A1)
    assert any("would loosen the gate" in m and "(size.severity.files at line 3 is " in m for m in messages), messages


def test_rules_file_severity_mapping_reaches_check_file(tmp_path):
    guard = _project(tmp_path, "  max_file_lines: 10\n  max_function_lines: 5\n"
                               "  severity:\n    file: info\n    function: error\n",
                     {"a.py": LONG_FUNCTION + _lines(3)})
    sizes = sorted(_sizes(guard.check_file("a.py").violations))
    assert sizes == [("file exceeds 10 lines (12 lines)", "info"),
                     ("function 'f' exceeds 5 lines (9 lines)", "error")]


# ---------- 3. The thresholds in effect, reported with every check result ----------

# Python's built-in limits, asked of the product (design A: each family has its own; tests/_size_limits.py)
DEFAULT_THRESHOLDS = {"max_file_lines": limit("python", FILE), "max_function_lines": limit("python", FUNCTION),
                      "max_class_methods": limit("python", CLASS), "warn_file_lines": None,
                      "warn_function_lines": None, "range_percent": DEFAULT_RANGE_PERCENT, "source": "built-in defaults"}
CONFIGURED_RULES = ("  max_file_lines: 300\n  warn_file_lines: 250\n  max_function_lines: 40\n"
                    "  warn_function_lines: 30\n  max_class_methods: 12\n")
CONFIGURED_THRESHOLDS = {"max_file_lines": 300, "max_function_lines": 40, "max_class_methods": 12,
                         "warn_file_lines": 250, "warn_function_lines": 30, "range_percent": DEFAULT_RANGE_PERCENT,
                         "source": ".headrace/rules.yaml"}


def _bare_project(tmp_path, files=None):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    for name, text in (files or {"a.py": "x = 1\n"}).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def test_check_result_has_thresholds_field():
    assert CheckResult(file="a.py").thresholds == {}


def test_thresholds_without_a_rules_file_are_the_built_in_defaults(tmp_path):
    guard = Headrace(str(_bare_project(tmp_path)), language="python")
    assert guard.check_file("a.py").thresholds == DEFAULT_THRESHOLDS


def test_thresholds_from_the_rules_file_name_it_relative_to_the_project(tmp_path):
    guard = _project(tmp_path, CONFIGURED_RULES, {"a.py": "x = 1\n"})
    assert guard.check_file("a.py").thresholds == CONFIGURED_THRESHOLDS


def test_rules_file_without_size_section_is_still_the_source(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming:\n  files: snake_case\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    assert guard.check_file("a.py").thresholds == {**DEFAULT_THRESHOLDS, "source": ".headrace/rules.yaml"}


def test_unparsable_rules_file_reports_the_built_in_defaults(tmp_path):
    guard = _project(tmp_path, "  max_file_lines: [\n", {"a.py": "x = 1\n"})
    assert guard.check_file("a.py").thresholds == DEFAULT_THRESHOLDS


def test_dropped_soft_threshold_is_reported_as_null(tmp_path):
    guard = _project(tmp_path, "  max_file_lines: 300\n  warn_file_lines: 300\n", {"a.py": "x = 1\n"})
    thresholds = guard.check_file("a.py").thresholds
    assert (thresholds["max_file_lines"], thresholds["warn_file_lines"]) == (300, None)


def test_explicit_rules_file_inside_the_project_is_named_relative_to_it(tmp_path):
    root = _bare_project(tmp_path)
    (root / "config").mkdir()
    (root / "config" / "custom.yaml").write_text("size:\n" + CONFIGURED_RULES, encoding="utf-8")
    guard = Headrace(str(root), config_path=str(root / "config" / "custom.yaml"), language="python")
    assert guard.check_file("a.py").thresholds == {**CONFIGURED_THRESHOLDS, "source": "config/custom.yaml"}


def test_rules_file_reached_through_another_spelling_of_the_project_is_still_relative(tmp_path):
    """The project path and the rules file path may name the project differently (a symlinked directory, such as
    /tmp and /private/tmp on macOS): the rules file inside the project is still named relative to it"""
    (tmp_path / "real").mkdir()
    root = _bare_project(tmp_path / "real")
    (root / "config").mkdir()
    (root / "config" / "custom.yaml").write_text("size:\n" + CONFIGURED_RULES, encoding="utf-8")
    link = tmp_path / "link"
    try:
        link.symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available")
    guard = Headrace(str(link), config_path=str(root / "config" / "custom.yaml"), language="python")
    assert guard.check_file("a.py").thresholds["source"] == "config/custom.yaml"


def test_explicit_rules_file_outside_the_project_is_named_as_given(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    _bare_project(root)
    outside = tmp_path / "shared-rules.yaml"
    outside.write_text("size:\n" + CONFIGURED_RULES, encoding="utf-8")
    guard = Headrace(str(root), config_path=str(outside), language="python")
    assert guard.check_file("a.py").thresholds == {**CONFIGURED_THRESHOLDS, "source": str(outside)}


def test_every_kind_of_check_result_carries_the_thresholds(tmp_path):
    guard = _project(tmp_path, CONFIGURED_RULES, {"a.py": "x = 1\n", "notes.md": "text\n"})
    results = [guard.check_new_code("b.py", "x = 1\n"), guard.check_bytes("c.py", b"x = 1\n"),
               guard.check_file("missing.py"), guard.check_file("../outside.py"), guard.check_file("notes.md"),
               guard.check_new_code("d.py", "def f(:\n"), guard.make_result("a.py", [])]
    for result in results:
        assert result.thresholds == CONFIGURED_THRESHOLDS, result


def test_file_exempted_by_ignore_patterns_carries_the_thresholds(tmp_path):
    guard = _project(tmp_path, CONFIGURED_RULES, {"gen.py": "x = 1\n"})
    (tmp_path / ".headrace" / "enforcement.json").write_text('{"enforcement": {"ignore_patterns": ["gen.py"]}}',
                                                           encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    result = guard.check_file("gen.py")
    assert result.summary.startswith("⏭️")
    assert result.thresholds == CONFIGURED_THRESHOLDS


def test_thresholds_are_a_copy_per_result(tmp_path):
    guard = Headrace(str(_bare_project(tmp_path)), language="python")
    first = guard.check_file("a.py")
    first.thresholds["max_file_lines"] = 1
    assert guard.check_file("a.py").thresholds == DEFAULT_THRESHOLDS


def test_mcp_check_tools_return_the_thresholds(tmp_path):
    guard = _project(tmp_path, CONFIGURED_RULES, {"a.py": "x = 1\n"})
    assert CheckFileTool().execute_tool(guard, {"file_path": "a.py"})["thresholds"] == CONFIGURED_THRESHOLDS
    args = {"file_path": "b.py", "code": "x = 1\n"}
    assert CheckNewCodeTool().execute_tool(guard, args)["thresholds"] == CONFIGURED_THRESHOLDS
    assert PreFlightCheckTool().execute_tool(guard, args)["thresholds"] == CONFIGURED_THRESHOLDS


def _run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_cli_json_includes_the_thresholds(tmp_path, monkeypatch, capsys):
    _project(tmp_path, CONFIGURED_RULES, {"a.py": "x = 1\n", "b.py": "y = 2\n"})
    _, out = _run(["check", "a.py", "--format", "json"], monkeypatch, capsys, tmp_path)
    assert json.loads(out)["thresholds"] == CONFIGURED_THRESHOLDS
    _, out = _run(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    assert json.loads(out)["thresholds"] == CONFIGURED_THRESHOLDS


def test_cli_text_ends_with_the_built_in_thresholds(tmp_path, monkeypatch, capsys):
    _bare_project(tmp_path)
    _, out = _run(["check", "a.py"], monkeypatch, capsys, tmp_path)
    assert out.rstrip("\n").splitlines()[-1] == \
        (f"Thresholds: file {limit('python', FILE)} lines, function {limit('python', FUNCTION)} lines, class "
         f"{limit('python', CLASS)} methods, range {DEFAULT_RANGE_PERCENT} % (built-in defaults)")


def test_cli_text_names_soft_thresholds_and_the_rules_file(tmp_path, monkeypatch, capsys):
    _project(tmp_path, CONFIGURED_RULES, {"a.py": "x = 1\n", "b.py": "y = 2\n"})
    expected = ("Thresholds: file 300 lines (warn at 250), function 40 lines (warn at 30), class 12 methods, range 10 % "
                "(.headrace/rules.yaml)")
    for target in ("a.py", "."):
        _, out = _run(["check", target], monkeypatch, capsys, tmp_path)
        assert out.rstrip("\n").splitlines()[-1] == expected, out


def test_cli_text_thresholds_come_after_the_skipped_checks(tmp_path, monkeypatch, capsys):
    _project(tmp_path, "  max_file_lines: 1\n", {"a.py": "x = 1\ny = 2\n"})
    _, out = _run(["check", "a.py"], monkeypatch, capsys, tmp_path)
    lines = out.rstrip("\n").splitlines()
    assert lines[-2].startswith("Skipped: ")
    assert lines[-1] == (f"Thresholds: file 1 line, function {limit('python', FUNCTION)} lines, class "
                         f"{limit('python', CLASS)} methods, range 10 % (.headrace/rules.yaml)")
