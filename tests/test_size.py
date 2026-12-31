"""Tests for checkers.size module"""
from headrace.checkers.size import SizeChecker


class TestSizeChecker:
    def test_init(self):
        config = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20}
        checker = SizeChecker(config)
        assert checker.max_file_lines == 500
        assert checker.max_function_lines == 50
        assert checker.max_class_methods == 20

    def test_good_file_size(self):
        config = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20}
        checker = SizeChecker(config)
        code = "x = 1\n" * 100
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size"]
        assert len(size_violations) == 0

    def test_bad_file_size(self):
        config = {"max_file_lines": 10, "max_function_lines": 50, "max_class_methods": 20}
        checker = SizeChecker(config)
        code = "x = 1\n" * 20
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size"]
        assert len(size_violations) > 0

    def test_good_function_size(self):
        config = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20}
        checker = SizeChecker(config)
        code = "def my_func():\n" + "    x = 1\n" * 10
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size" and v.message.startswith("function ")]
        assert len(size_violations) == 0

    def test_bad_function_size(self):
        config = {"max_file_lines": 500, "max_function_lines": 5, "max_class_methods": 20}
        checker = SizeChecker(config)
        code = "def my_func():\n" + "    x = 1\n" * 10
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size" and v.message.startswith("function ")]
        assert len(size_violations) > 0

    def test_good_class_methods(self):
        config = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20}
        checker = SizeChecker(config)
        code = "class MyClass:\n" + "    def method(self): pass\n" * 5
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size" and v.message.startswith("class ")]
        assert len(size_violations) == 0

    def test_bad_class_methods(self):
        config = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 3}
        checker = SizeChecker(config)
        code = "class MyClass:\n" + "    def method(self): pass\n" * 10
        violations = checker.check(code)
        size_violations = [v for v in violations if v.type == "size" and v.message.startswith("class ")]
        assert len(size_violations) > 0
