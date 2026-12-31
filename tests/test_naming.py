"""Tests for checkers.naming module"""
from headrace.checkers.naming import NamingChecker


class TestNamingChecker:
    def test_init_python(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        assert checker.language == "python"

    def test_init_javascript(self):
        checker = NamingChecker({"functions": "camelCase"}, "javascript")
        assert checker.language == "javascript"

    def test_good_function_name(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        code = "def my_function():\n    pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_bad_function_name(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        code = "def BadFunctionName():\n    pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) > 0

    def test_good_class_name(self):
        checker = NamingChecker({"classes": "PascalCase"}, "python")
        code = "class MyClass:\n    pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_bad_class_name(self):
        checker = NamingChecker({"classes": "PascalCase"}, "python")
        code = "class my_class:\n    pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) > 0

    def test_skip_dunder_methods(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        code = "class MyClass:\n    def __init__(self): pass\n    def __repr__(self): pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_skip_private_methods(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        code = "class MyClass:\n    def _private(self): pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_skip_test_framework_methods(self):
        checker = NamingChecker({"functions": "snake_case"}, "python")
        code = "class Test:\n    def setUp(self): pass\n    def tearDown(self): pass"
        violations = checker.check(code, "test.py")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_js_function_name(self):
        checker = NamingChecker({"functions": "camelCase"}, "javascript")
        code = "function myFunction() {}"
        violations = checker.check(code, "test.js")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) == 0

    def test_js_bad_function_name(self):
        checker = NamingChecker({"functions": "camelCase"}, "javascript")
        # PascalCase functions (React components) are allowed, so use a name that is neither camelCase nor PascalCase
        code = "function bad_name() {}"
        violations = checker.check(code, "test.js")
        naming_violations = [v for v in violations if v.type == "naming"]
        assert len(naming_violations) > 0
