"""Tests for checkers.dependency module"""
from headrace.checkers.dependency import DependencyChecker


class TestDependencyChecker:
    def test_init(self):
        layers = [
            {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
        ]
        checker = DependencyChecker(layers, "python")
        assert checker.language == "python"
        assert len(checker.layers) == 2

    def test_no_violation_same_layer(self):
        layers = [
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
        ]
        checker = DependencyChecker(layers, "python")
        code = "from src.services.other import something"
        violations = checker.check("src/services/user.py", code, {})
        dep_violations = [v for v in violations if v.type == "dependency"]
        assert len(dep_violations) == 0

    def test_violation_forbidden_dep(self):
        layers = [
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
            {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": []},
        ]
        checker = DependencyChecker(layers, "python")
        code = "from src.views.user_view import UserView"
        violations = checker.check("src/services/user.py", code, {})
        dep_violations = [v for v in violations if v.type == "dependency"]
        assert len(dep_violations) > 0

    def test_import_statement(self):
        layers = [
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
            {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": []},
        ]
        checker = DependencyChecker(layers, "python")
        code = "import src.views.user_view"
        violations = checker.check("src/services/user.py", code, {})
        dep_violations = [v for v in violations if v.type == "dependency"]
        assert len(dep_violations) > 0

    def test_unknown_layer(self):
        layers = [
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
        ]
        checker = DependencyChecker(layers, "python")
        code = "from src.views.user_view import UserView"
        violations = checker.check("unknown/file.py", code, {})
        dep_violations = [v for v in violations if v.type == "dependency"]
        assert len(dep_violations) == 0

    def test_empty_forbidden(self):
        layers = [
            {"name": "models", "pattern": "src/models/**", "forbidden_dependencies": []},
        ]
        checker = DependencyChecker(layers, "python")
        code = "from src.services.user import User"
        violations = checker.check("src/models/user.py", code, {})
        dep_violations = [v for v in violations if v.type == "dependency"]
        assert len(dep_violations) == 0

    def test_get_layer(self):
        layers = [
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": []},
        ]
        checker = DependencyChecker(layers, "python")
        assert checker._get_layer("src/services/user.py") == "services"
        assert checker._get_layer("unknown/file.py") == "unknown"
