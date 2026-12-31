"""size.severity: the level of size violations is configurable (error / warning / info, default warning), like
duplication.severity and test_presence.severity; it applies to file length, function length, and methods per class."""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.size import SizeChecker

LONG_FILE = "x = 1\n" * 12
LONG_FUNCTION = "def long_one():\n" + "    x = 1\n" * 8
BIG_CLASS = "class Big:\n" + "".join(f"    def m{i}(self):\n        pass\n" for i in range(4))
LIMITS = {"max_file_lines": 10, "max_function_lines": 5, "max_class_methods": 3}


def _size_violations(checker, code):
    return [v for v in checker.check(code, file_path="a.py") if v.type == "size"]


@pytest.mark.parametrize("code", [LONG_FILE, LONG_FUNCTION, BIG_CLASS], ids=["file", "function", "class"])
def test_default_severity_is_warning(code):
    violations = _size_violations(SizeChecker(dict(LIMITS)), code)
    assert violations and {v.severity for v in violations} == {"warning"}


@pytest.mark.parametrize("severity", ["error", "info"])
@pytest.mark.parametrize("code", [LONG_FILE, LONG_FUNCTION, BIG_CLASS], ids=["file", "function", "class"])
def test_configured_severity_applies_to_every_size_violation(code, severity):
    checker = SizeChecker({**LIMITS, "severity": severity})
    assert checker.severity == severity
    violations = _size_violations(checker, code)
    assert violations and {v.severity for v in violations} == {severity}


def test_file_lines_only_check_uses_configured_severity():
    checker = SizeChecker({**LIMITS, "severity": "info"})
    violations = checker.check_file_lines(LONG_FILE, "a.js")
    assert [v.severity for v in violations] == ["info"]


def _project(tmp_path, rules):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (tmp_path / "a.py").write_text(LONG_FILE, encoding="utf-8")
    return Headrace(str(tmp_path), language="python")


def test_rules_file_size_severity_reaches_check_file(tmp_path):
    guard = _project(tmp_path, "size:\n  max_file_lines: 10\n  severity: info\n")
    sizes = [v for v in guard.check_file("a.py").violations if v.type == "size"]
    assert [v.severity for v in sizes] == ["info"]


@pytest.mark.parametrize("value", ["fatal", "1", "[error]", "true"])
def test_invalid_size_severity_is_a_refusal(tmp_path, caplog, value):
    """A level dropped could be lower than meant: a refusal (design K1, line A1)"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, f"size:\n  max_file_lines: 10\n  severity: {value}\n")
        guard.check_file("a.py")
    messages = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("a mistake in it would loosen the gate" in m and "(size.severity at line 3 is " in m for m in messages), \
        messages


# ---------- JS/TS function length (measured with tree-sitter) follows size.severity too ----------

LONG_JS = "function longOne() {\n" + "  let a = 1;\n" * 6 + "}\n"


class _FakeTreeSitter:
    """Stands in for the tree-sitter parser: supports every JS/TS file and reports one 8-line function"""

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        from headrace.tree_sitter_parser import TSFileResult
        return TSFileResult(path=file_path, language="javascript",
                            functions=[{"name": "longOne", "line": 1, "length": 8}])


@pytest.mark.parametrize("severity", ["error", "info"])
def test_function_lengths_measured_elsewhere_use_configured_severity(severity):
    checker = SizeChecker({**LIMITS, "severity": severity})
    violations = checker.check_function_lengths([("longOne", 1, 8)], "a.js")
    assert [v.severity for v in violations] == [severity]


@pytest.mark.parametrize("severity", ["error", "info"])
def test_rules_file_size_severity_reaches_js_function_length(tmp_path, monkeypatch, severity):
    from headrace import tree_sitter_parser
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _FakeTreeSitter())
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        f"size:\n  max_function_lines: 5\n  severity: {severity}\n", encoding="utf-8")
    (tmp_path / "a.js").write_text(LONG_JS, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    for result in (guard.check_file("a.js"), guard.check_new_code("b.ts", LONG_JS)):
        sizes = [v for v in result.violations if v.type == "size"]
        assert [(v.message, v.severity) for v in sizes] == [("function 'longOne' exceeds 5 lines (8 lines)", severity)]
