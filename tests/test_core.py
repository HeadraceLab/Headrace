"""Tests for core module"""
from pathlib import Path
from headrace.core import CoreChecker, Violation, CheckResult


class TestViolation:
    def test_creation(self):
        v = Violation(type="naming", severity="warning", message="test message")
        assert v.type == "naming"
        assert v.severity == "warning"
        assert v.message == "test message"
        assert v.line == 0
        assert v.file == ""
        assert v.suggestion == ""

    def test_with_line(self):
        v = Violation(type="size", severity="error", message="too long", line=42)
        assert v.line == 42


class TestCheckResult:
    def test_creation(self):
        r = CheckResult(file="test.py")
        assert r.file == "test.py"
        assert r.violations == []
        assert r.risk_score == 0
        assert r.go_ahead is True

    def test_with_violations(self):
        v = Violation(type="naming", severity="warning", message="bad name")
        r = CheckResult(file="test.py", violations=[v], risk_score=10)
        assert len(r.violations) == 1
        assert r.risk_score == 10


class TestCoreChecker:
    def test_init(self):
        checker = CoreChecker(Path("."), "python", {"naming": {}, "layers": [], "size": {}}, gitignore=None)
        assert checker.language == "python"

    def test_check_new_code_good(self):
        config = {"naming": {"functions": "snake_case"}, "layers": [], "size": {"max_file_lines": 500}}
        checker = CoreChecker(Path("."), "python", config, gitignore=None)
        code = "def my_function():\n    pass"
        result = checker.check_new_code("test.py", code, {"files": [], "functions": {}, "imports": {}})
        assert result.go_ahead is True

    def test_check_new_code_bad_naming(self):
        config = {"naming": {"functions": "snake_case"}, "layers": [], "size": {"max_file_lines": 500}}
        checker = CoreChecker(Path("."), "python", config, gitignore=None)
        code = "def BadFunctionName():\n    pass"
        result = checker.check_new_code("test.py", code, {"files": [], "functions": {}, "imports": {}})
        naming_violations = [v for v in result.violations if v.type == "naming"]
        assert len(naming_violations) > 0

    def test_risk_score_calculation(self):
        config = {"naming": {}, "layers": [], "size": {"max_file_lines": 500}}
        checker = CoreChecker(Path("."), "python", config, gitignore=None)
        code = "x = 1"
        result = checker.check_new_code("test.py", code, {"files": [], "functions": {}, "imports": {}})
        assert 0 <= result.risk_score <= 100
