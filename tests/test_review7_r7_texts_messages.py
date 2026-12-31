"""Review round 7, T-1: the text produced by the checkers, verdict summaries, refactoring suggestions and
dependency graphs is plain English.

These tests take the real messages at run time (after interpolation): the checker messages, suggestions and
summaries contain no CJK characters and no full-width punctuation, and every comma, semicolon or colon is
followed by a space (tests/_wording.py, shared with the command-line output tests); code identifiers (snake_case,
ignore_patterns, file names and so on) appear as usual. Verdict logic is unchanged.
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.naming import NamingChecker
from headrace.checkers.size import SizeChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.config import ConfigManager
from headrace.core import CoreChecker, Violation
from headrace.dep_graph import DepGraph, visualize_project_deps
from headrace.visualization import DependencyVisualizer

from _wording import assert_fluent

NAMING = {"functions": "snake_case", "classes": "PascalCase", "constants": "UPPER_SNAKE_CASE", "files": "snake_case"}


def _texts(violations):
    for v in violations:
        yield f"{v.type}.message", v.message
        if v.suggestion:
            yield f"{v.type}.suggestion", v.suggestion


# ---------- Naming ----------

def test_python_naming_messages():
    code = "def BadFunc():\n    pass\n\n\nclass bad_class:\n    pass\n\n\nlimit_value: int = 3\n"
    violations = NamingChecker(NAMING, "python").check(code, "pkg/BadModule.py")
    assert {v.message for v in violations} == {
        "file name 'BadModule.py' does not follow the naming convention",
        "function name 'BadFunc' does not follow the naming convention",
        "class name 'bad_class' does not follow the naming convention",
        "constant name 'limit_value' does not follow the naming convention",
    }
    suggestions = {v.message.split(" '")[0]: v.suggestion for v in violations}
    assert suggestions["function name"] == "use snake_case naming"
    assert suggestions["class name"] == "use PascalCase naming"
    assert suggestions["file name"] == "use snake_case naming"
    assert suggestions["constant name"].startswith("use UPPER_SNAKE_CASE naming for module-level constants (")
    for where, text in _texts(violations):
        assert_fluent(text, where)


def test_js_naming_messages():
    code = "function bad_func() {}\nclass bad_class {}\nconst MAX_$VALUE = 1;\n"
    violations = NamingChecker({**NAMING, "functions": "camelCase", "files": None}, "javascript").check(code, "a.js")
    by_kind = {v.message.split(" '")[0]: v for v in violations}
    assert by_kind["function name"].suggestion == "use camelCase or PascalCase naming"
    assert by_kind["class name"].suggestion == "use PascalCase naming"
    assert by_kind["constant name"].suggestion == "use UPPER_SNAKE_CASE naming"
    for where, text in _texts(violations):
        assert_fluent(text, where)


# ---------- Duplication, size, tests, dependencies ----------

def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_duplication_message(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    for name in ("alpha", "beta"):
        _write(tmp_path / "pkg" / f"{name}.py", "def shared_helper():\n    return 1\n")
    guard = Headrace(str(tmp_path), language="python")
    dup = [v for v in guard.check_file("pkg/beta.py").violations if v.type == "duplication"]
    assert len(dup) == 1
    assert dup[0].message == "function name 'shared_helper' is already defined in other files: pkg/alpha.py"
    assert dup[0].suggestion == "consider renaming it or reusing the existing function"
    for where, text in _texts(dup):
        assert_fluent(text, where)


def test_duplication_message_with_many_files(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    for i in range(6):
        _write(tmp_path / "pkg" / f"mod{i}.py", "def shared_helper():\n    return 1\n")
    guard = Headrace(str(tmp_path), language="python")
    dup = [v for v in guard.check_file("pkg/mod0.py").violations if v.type == "duplication"]
    assert dup[0].message.endswith("pkg/mod1.py, pkg/mod2.py, pkg/mod3.py and others (5 files in all)"), dup[0].message
    assert_fluent(dup[0].message, "duplication.message")


def test_size_message():
    violations = SizeChecker({"max_file_lines": 3}).check_file_lines("a = 1\n" * 5, "pkg/big.py")
    assert violations[0].message == "file exceeds 3 lines (5 lines)"
    assert violations[0].suggestion == "look at whether the file holds more than one responsibility; if it is one unit, say so in overrides with a reason"
    for where, text in _texts(violations):
        assert_fluent(text, where)


def test_test_coverage_message(tmp_path):
    _write(tmp_path / "pkg" / "service.py", "x = 1\n")
    violations = TestCoverageChecker(tmp_path, "python", gitignore=None).check("pkg/service.py")
    assert violations[0].message == "no test file named after this file was found (the check goes by file name)"
    assert violations[0].suggestion == "consider adding a test file (for example test_service.py), or name the project's test files in test_presence.patterns"
    for where, text in _texts(violations):
        assert_fluent(text, where)


def test_dependency_message():
    layers = [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
              {"name": "repositories", "pattern": "src/repositories/**", "forbidden_dependencies": []}]
    violations = DependencyChecker(layers, "python").check("src/views/page.py",
                                                           "from src.repositories.repo import get\n", {})
    assert violations[0].message == "dependency from the 'views' layer on the 'repositories' layer is forbidden (from src.repositories.repo import get)"
    assert violations[0].suggestion == "consider decoupling through an interface or dependency injection"
    for where, text in _texts(violations):
        assert_fluent(text, where)


# ---------- Verdict summaries ----------

def _checker(tmp_path):
    return CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None)


@pytest.mark.parametrize("violations,score,expected", [
    ([Violation(type="x", severity="info", message="")], 5, "✅ low risk (5/100): 0 errors, 0 warnings, 1 info"),
    ([Violation(type="x", severity="warning", message="")] * 3, 30, "⚠️ medium risk (30/100): 0 errors, 3 warnings, 0 info"),
    ([Violation(type="x", severity="error", message="")], 30,
     "❌ high risk (30/100, error-level violations exist, does not pass): 1 error, 0 warnings, 0 info"),
    ([Violation(type="x", severity="warning", message="")] * 6, 60,
     "❌ high risk (60/100, risk score reached threshold 60: x 60, does not pass): 0 errors, 6 warnings, 0 info"),
])
def test_summary_text(tmp_path, violations, score, expected):
    summary = _checker(tmp_path)._generate_summary(violations, score)
    assert summary == expected
    assert_fluent(summary, "summary")


def test_missing_file_message(tmp_path):
    result = Headrace(str(tmp_path), language="python").check_file("pkg/missing.py")
    assert [v.message for v in result.violations] == ["file does not exist: pkg/missing.py"]
    assert_fluent(result.summary, "summary")


def test_not_a_file_message(tmp_path):
    (tmp_path / "pkg" / "folder.py").mkdir(parents=True)
    result = Headrace(str(tmp_path), language="python").check_file("pkg/folder.py")
    assert [v.message for v in result.violations] == ["not a file: pkg/folder.py"]


def test_ignored_file_summary(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": ["gen/*"]}}), encoding="utf-8")
    _write(tmp_path / "gen" / "out.py", "def BadName():\n    pass\n")
    result = Headrace(str(tmp_path), language="python").check_file("gen/out.py")
    assert result.go_ahead and not result.violations
    assert result.summary == "⏭️ exempted from checks by ignore_patterns: gen/out.py"


# ---------- Refactoring suggestions and dependency graphs ----------

BETA = "from pkg.alpha import one\n\n\ndef two():\n" + "    x = 1\n" * 60 + "    return x\n"


def _cyclic_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "alpha.py", "from pkg.beta import two\n\n\ndef one():\n    return two()\n")
    _write(tmp_path / "pkg" / "beta.py", BETA)
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "size:\n  max_file_lines: 10\n  max_function_lines: 20\n", encoding="utf-8")
    return Headrace(str(tmp_path), language="python")


def test_refactoring_suggestions(tmp_path):
    guard = _cyclic_project(tmp_path)
    suggestions = {s["type"]: s["suggestion"] for s in guard.suggest_refactoring()}
    assert len(BETA.splitlines()) == 65
    assert suggestions["large_file"] == ("file exceeds 10 lines (65 lines), look at whether the file holds more than one responsibility; "
                                    "if it is one unit, say so in overrides with a reason")
    assert suggestions["large_function"] == "function 'two' exceeds 20 lines (62 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"
    assert suggestions["circular_dependency"] == "file-level circular dependency detected: pkg/alpha.py -> pkg/beta.py -> pkg/alpha.py"
    for where, text in suggestions.items():
        assert_fluent(text, where)


def _mermaid_comments(mermaid):
    return [line.strip()[2:].strip() for line in mermaid.splitlines() if line.strip().startswith("%%")]


def test_guard_visualizations(tmp_path):
    guard = _cyclic_project(tmp_path)
    deps = guard.visualize("dependencies")
    assert "%% Dependencies" in deps
    assert _mermaid_comments(deps)[0] == "Dependencies"
    assert _mermaid_comments(guard.visualize_dependencies())[0] == "Project dependencies"
    cycles = guard.visualize("cycles")
    assert _mermaid_comments(cycles)[0] == "Circular dependencies"
    comments = _mermaid_comments(deps) + _mermaid_comments(cycles)
    assert "Circular dependency edges" in comments
    for text in comments:
        assert text.isascii(), text


def test_visualizer_defaults_and_empty_states():
    visualizer = DependencyVisualizer()
    assert _mermaid_comments(visualizer.generate_mermaid())[0] == "Dependency graph"
    empty = visualizer.generate_cyclic_mermaid([])
    assert "A[No circular dependencies] --> B[✅]" in empty
    assert visualizer.generate_dependency_table().splitlines() == [
        "| Source | Target | Type |", "|---|------|------|", "| No dependencies | - | - |"]
    visualizer.add_edge("a", "b")
    assert visualizer.generate_dependency_table().splitlines()[0] == "| Source | Target | Type |"


def test_dep_graph_titles(tmp_path):
    graph = DepGraph()
    graph.add_node("a", "module", "a.py")
    mermaid = graph.to_mermaid()
    assert _mermaid_comments(mermaid)[0] == "Dependency graph"
    assert "Dependencies" in _mermaid_comments(mermaid)
    _write(tmp_path / "a.py", "import b\n")
    _write(tmp_path / "b.py", "x = 1\n")
    project = visualize_project_deps(str(tmp_path), language="python", gitignore=None)
    assert _mermaid_comments(project)[0] == "Project dependencies"
    for text in _mermaid_comments(mermaid) + _mermaid_comments(project):
        assert text.isascii(), text


# ---------- MCP argument validation ----------

@pytest.mark.parametrize("schema,value,expected", [
    ({"type": "integer"}, None, "argument limit should be an integer, got null"),
    ({"type": ["integer", "null"]}, "x", "argument limit should be an integer or null, got a string"),
    ({"type": ["string", "array"]}, 3, "argument limit should be a string or an array, got an integer"),
])
def test_argument_type_messages(schema, value, expected):
    from headrace.tools.base import validate_arguments
    message = validate_arguments({"type": "object", "properties": {"limit": schema}}, {"limit": value})
    assert message == expected
    assert_fluent(message, "argument type message")
