"""Round-3 leftover fix R3R-5: the Windows main data stream form 'a.py::$DATA' (on NTFS this is a.py itself) has the suffix stripped before classification
and is checked as code as usual; the test-coverage and file-naming checks use the same canonical file name (trailing dots and spaces are stripped as well)."""
import os

import pytest

from headrace import Headrace
from headrace.checkers.base import is_code_file, is_test_path, language_for_path, windows_file_name
from headrace.checkers.coverage import TestCoverageChecker as CoverageChecker
from headrace.cli_commands import _is_code_file

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""


def _types(result):
    return [v.type for v in result.violations]


@pytest.mark.parametrize("path, project_language, expected", [
    ("a.py::$DATA", "python", "python"),
    ("pkg/a.PY::$data", "javascript", "python"),
    ("gui.pyw::$Data", "python", "python"),
    ("web/x.ts::$DATA", "python", "typescript"),
    ("web/x.mjs::$DATA", "python", "javascript"),
    ("a.py.::$DATA", "python", "python"),
    ("a.py::$DATA.", "python", "python"),
    ("a.py::$DATA ", "python", "python"),
    ("main.go::$DATA", "go", "go"),
    ("README.md::$DATA", "python", None),
    ("x::$DATA", "python", None),
    ("::$DATA", "python", None),
    # A named data stream is not the file's own content
    ("a.py:$DATA", "python", None),
    ("a.py:evil:$DATA", "python", None),
    ("a.py:evil", "python", None),
])
def test_main_data_stream_suffix_is_ignored_for_classification(path, project_language, expected):
    assert language_for_path(path, project_language) == expected


@pytest.mark.parametrize("path, expected", [
    ("pkg/a.py::$DATA", "a.py"), ("a.py. ", "a.py"), ("a.py.::$data", "a.py"), ("pkg/a.py", "a.py"),
    ("a.py:evil", "a.py:evil"), ("", ""),
])
def test_windows_file_name(path, expected):
    assert windows_file_name(path) == expected


def test_pre_commit_filter_accepts_the_main_stream_form():
    assert is_code_file("src/a.py::$DATA") and _is_code_file("src/a.py::$DATA")
    assert not is_code_file("docs/README.md::$DATA")


@pytest.mark.parametrize("name", ["pkg/a.py::$DATA", "pkg/a.PY::$data"])
def test_main_stream_python_is_parsed_and_checked(tmp_path, name):
    guard = Headrace(str(tmp_path))
    broken = guard.check_new_code(name, "def f(:\n")
    assert "parse_error" in _types(broken) and broken.go_ahead is False
    assert "naming" in _types(guard.check_new_code(name, "def BadName():\n    pass\n"))


@pytest.fixture
def layered(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "repositories").mkdir(parents=True)
    (tmp_path / "src" / "repositories" / "user.py").write_text("class User:\n    pass\n", encoding="utf-8")
    (tmp_path / "src" / "repositories" / "repo.js").write_text("export const r = 1;\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("path, code", [
    ("src/views/a.py::$DATA", "from src.repositories.user import User\n"),
    ("src/views/a.py::$DATA", "from ..repositories import user\n"),
    ("src/views/a.py::$DATA", "from ..repositories.user import User\n"),
    ("src/views/a.js::$DATA", "import { r } from '../repositories/repo.js';\n"),
    ("src/views/a.ts::$DATA", "const r = require('../repositories/repo');\n"),
])
def test_layer_rules_apply_to_the_main_stream_form(layered, path, code):
    result = Headrace(str(layered)).check_new_code(path, code)
    assert "dependency" in _types(result), result.violations
    assert result.go_ahead is False


@pytest.mark.parametrize("path", ["pkg/a.py::$DATA", "pkg/a.py.", "pkg/a.py "])
def test_test_coverage_uses_the_windows_file_name(tmp_path, path):
    (tmp_path / "pkg").mkdir()
    checker = CoverageChecker(tmp_path, "python", gitignore=None)
    assert [v.type for v in checker.check(path)] == ["test_presence"]
    (tmp_path / "pkg" / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    checker.refresh()
    assert checker.check(path) == []


def test_test_files_in_the_main_stream_form_are_tests():
    assert is_test_path("test_a.py::$DATA") and is_test_path("pkg/a_test.py.")
    assert is_test_path("web/a.test.ts::$DATA")
    assert not is_test_path("pkg/a.py::$DATA")


@pytest.mark.parametrize("path", ["pkg/my_mod.py::$DATA", "pkg/my_mod.py.", "pkg/my_mod.py "])
def test_file_name_rule_uses_the_windows_file_name(tmp_path, path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming:\n  files: snake_case\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    result = guard.check_new_code(path, "def run():\n    return 1\n")
    assert [v for v in result.violations if v.type == "naming"] == []
    bad = guard.check_new_code(path.replace("my_mod", "MyMod"), "def run():\n    return 1\n")
    assert any(v.type == "naming" and "MyMod" in v.message for v in bad.violations)


@pytest.mark.skipif(os.name == "nt", reason="on Windows this name is a.py itself")
def test_check_file_reads_a_literal_main_stream_name_on_posix(tmp_path):
    (tmp_path / "a.py::$DATA").write_text("def f(:\n", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("a.py::$DATA")
    assert "parse_error" in _types(result) and result.go_ahead is False
