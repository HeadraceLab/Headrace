"""Round 4, K3: the core verdict (contract C4) and CoreChecker branches, with tests added item by item from the test-quality audit (FC).

FC-10 the risk score is capped at 100; FC-19 non-source files get no language checks; FC-28 JS files in a TS project follow the configured naming rules;
FC-36 threshold boundaries of refactoring suggestions; FC-43 line numbers of decode errors; FC-51 a parse failure still reports line counts and test coverage, an internal checker
RecursionError becomes parse_error, and the legacy _generate_summary works out the level itself when given only two arguments.
"""
import pytest

from _size_limits import FUNCTION, limit, over
from headrace import Headrace
from headrace.checkers.base import Violation
from headrace.config import ConfigManager
from headrace.core import CoreChecker, risk_score_of


def _bad_functions(n):
    return "".join(f"def BadName{i}():\n    pass\n\n\n" for i in range(n))


# ---------- FC-10: the risk score is capped at 100 ----------

def test_risk_score_is_capped_at_100(tmp_path):
    guard = Headrace(str(tmp_path), language="python")
    result = guard.check_new_code("pkg/__main__.py", _bad_functions(11))
    assert len(result.violations) == 11
    assert result.risk_score == 100
    # The reason gives the sum and says it is counted as 100 (feature wish W1, ruling A5 of 2026-11-20)
    assert "100/100" in result.summary and "naming 110, counted as 100" in result.summary


def test_risk_score_of_caps_errors_too():
    errors = [Violation(type="x", severity="error", message="") for _ in range(4)]
    assert risk_score_of(errors) == 100
    warnings = [Violation(type="x", severity="warning", message="") for _ in range(9)]
    assert risk_score_of(warnings) == 90


# ---------- FC-19: non-source files ----------

@pytest.mark.parametrize("name", ["README.md", "rules.yaml", "notes.txt", "data.json", "Makefile"])
def test_non_source_files_get_no_language_checks(tmp_path, name):
    guard = Headrace(str(tmp_path), language="python")
    text = "BadName line that is long\n" * 600
    result = guard.check_new_code(name, text)
    assert result.violations == [] and result.risk_score == 0 and result.go_ahead
    (tmp_path / name).write_text(text, encoding="utf-8")
    on_disk = guard.check_file(name)
    assert on_disk.violations == [] and on_disk.risk_score == 0


# ---------- FC-28: .js files in a TS project follow the configured naming rules; other languages inherit only ignore ----------

def _ts_project(root, naming):
    (root / "tsconfig.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(naming, encoding="utf-8")
    return Headrace(str(root))


def test_js_file_in_typescript_project_uses_configured_naming(tmp_path):
    guard = _ts_project(tmp_path, "naming:\n  functions: snake_case\n")
    assert guard.language == "typescript"
    found = guard.check_naming("function doThing() {}\n", "src/util.js")
    assert len(found) == 1 and "doThing" in found[0].message
    assert guard.check_naming("function do_thing() {}\n", "src/util.js") == []


def test_python_file_in_typescript_project_only_keeps_ignore(tmp_path):
    guard = _ts_project(tmp_path, "naming:\n  functions: camelCase\n  ignore: [legacyThing]\n")
    code = "def do_thing():\n    pass\n\n\ndef legacyThing():\n    pass\n\n\ndef otherThing():\n    pass\n"
    names = [v.message for v in guard.check_naming(code, "tools/gen.py")]
    assert len(names) == 1 and "otherThing" in names[0]


# ---------- FC-36: threshold boundaries of suggest_refactoring ----------

def _suggestions(tmp_path, project_map):
    return CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None).suggest_refactoring(project_map)


def test_large_file_boundary(tmp_path):
    at_limit = {"files": [{"path": "a.py", "lines": limit("python")}]}  # Python's limit (design A)
    over = {"files": [{"path": "a.py", "lines": limit("python") + 1}]}
    assert [s for s in _suggestions(tmp_path, at_limit) if s["type"] == "large_file"] == []
    assert [s["file"] for s in _suggestions(tmp_path, over) if s["type"] == "large_file"] == ["a.py"]


def test_large_function_boundary(tmp_path):
    at_limit = {"functions": {"f": {"file": "a.py", "lines": limit("python", FUNCTION)}}}
    over = {"functions": {"f": {"file": "a.py", "lines": limit("python", FUNCTION) + 1}}}
    assert [s for s in _suggestions(tmp_path, at_limit) if s["type"] == "large_function"] == []
    assert [s["function"] for s in _suggestions(tmp_path, over) if s["type"] == "large_function"] == ["f"]


# ---------- FC-43: decode errors carry line numbers ----------

def test_decode_error_line_number(tmp_path):
    (tmp_path / "mod.py").write_bytes(b"x = 1\ny = 2\nz = '\xff'\n")
    result = Headrace(str(tmp_path), language="python").check_file("mod.py")
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert [v.line for v in errors] == [3]


# ---------- FC-51 ----------

def test_parse_failure_still_reports_size_and_coverage(tmp_path):
    guard = Headrace(str(tmp_path), language="python")
    code = "def broken(:\n" + "x = 1\n" * over("python")  # past the range of Python's file limit (design A)
    types = sorted({v.type for v in guard.check_new_code("pkg/mod.py", code).violations})
    assert types == ["parse_error", "size", "test_presence"]


def test_recursion_error_inside_a_checker_is_a_parse_error(tmp_path, monkeypatch):
    guard = Headrace(str(tmp_path), language="python")

    def explode(*args, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(guard._checker.naming_checker, "check", explode)
    result = guard.check_new_code("pkg/mod.py", "x = 1\n")
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert errors and "RecursionError" in errors[0].message
    assert not result.go_ahead and result.risk_level == "high"


@pytest.mark.parametrize("violations,score,expected", [
    ([Violation(type="x", severity="warning", message="")] * 3, 30, "⚠️ medium risk"),
    ([Violation(type="x", severity="info", message="")], 5, "✅ low risk"),
    ([Violation(type="x", severity="error", message="")], 30, "❌ high risk"),
    ([Violation(type="x", severity="warning", message="")] * 6, 60, "❌ high risk"),
])
def test_generate_summary_with_two_arguments_derives_level(tmp_path, violations, score, expected):
    checker = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None)
    assert checker._generate_summary(violations, score).startswith(expected)
