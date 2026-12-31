"""Tests for checkers.duplication module"""
from headrace.checkers.duplication import DuplicationChecker


class TestDuplicationChecker:
    def test_init(self):
        checker = DuplicationChecker("python")
        assert checker.language == "python"
        assert checker.enabled is True

    def test_no_duplication(self):
        checker = DuplicationChecker("python")
        code = "def unique_function():\n    pass"
        project_map = {"functions": {"other_function": {"file": "other.py"}}}
        violations = checker.check(code, project_map, "test.py")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) == 0

    def test_duplication_found(self):
        checker = DuplicationChecker("python")
        code = "def my_function():\n    pass"
        project_map = {"functions": {"my_function": {"file": "other.py"}}}
        violations = checker.check(code, project_map, "test.py")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) > 0

    def test_skip_same_file(self):
        checker = DuplicationChecker("python")
        code = "def my_function():\n    pass"
        project_map = {"functions": {"my_function": {"file": "test.py"}}}
        violations = checker.check(code, project_map, "test.py")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) == 0

    def test_skip_common_names(self):
        checker = DuplicationChecker("python")
        code = "def main():\n    pass"
        project_map = {"functions": {"main": {"file": "other.py"}}}
        violations = checker.check(code, project_map, "test.py")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) == 0

    def test_skip_dunder(self):
        checker = DuplicationChecker("python")
        code = "class MyClass:\n    def __init__(self): pass"
        project_map = {"functions": {"__init__": {"file": "other.py"}}}
        violations = checker.check(code, project_map, "test.py")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) == 0

    def test_disabled(self):
        checker = DuplicationChecker("python", {"enabled": False})
        code = "def my_function():\n    pass"
        project_map = {"functions": {"my_function": {"file": "other.py"}}}
        violations = checker.check(code, project_map, "test.py")
        assert len(violations) == 0

    def test_js_duplication(self):
        checker = DuplicationChecker("javascript")
        code = "function myFunc() {}"
        project_map = {"functions": {"myFunc": {"file": "other.js"}}}
        violations = checker.check(code, project_map, "test.js")
        dup_violations = [v for v in violations if v.type == "duplication"]
        assert len(dup_violations) > 0
