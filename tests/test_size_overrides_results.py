"""size.overrides in the results (design A6 rulings 1, 9-11): the thresholds a checked file under an override
reports are its own and name the pattern; the project's thresholds list the patterns; the text output's closing
line says which applied. Without overrides every result is as before."""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool

from _size_limits import CLASS, FUNCTION, limit

PY_CLASS = limit("python", CLASS)  # Python's built-in limits where the rules write none (design A)

RULES = ("size:\n  max_file_lines: 10\n  warn_file_lines: 8\n  max_function_lines: 5\n  overrides:\n"
         "    - pattern: 'tests/**'\n      max_file_lines: 20\n      max_function_lines: 8\n"
         "    - pattern: '**/__tests__/**'\n      max_file_lines: 30\n"
         "scope: ['src/**', 'tests/**']\n"
         "exemptions:\n  - {pattern: 'tests/fixtures/**', reason: data files}\n"
         "enforcement:\n  ignore_patterns: ['tests/ignored/**']\n")
PROJECT = {"source": ".headrace/rules.yaml", "overrides": ["tests/**", "**/__tests__/**"]}
TOP = {"max_file_lines": 10, "max_function_lines": 5, "max_class_methods": PY_CLASS, "warn_file_lines": 8,
       "warn_function_lines": None, "range_percent": 10, **PROJECT}
UNDER_TESTS = {**TOP, "max_file_lines": 20, "max_function_lines": 8, "override": "tests/**"}


def _project(tmp_path, rules=RULES):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name in ("src/a.py", "tests/test_a.py", "tests/fixtures/data.py", "tests/ignored/b.py", "scripts/c.py",
                 "tests/notes.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    return tmp_path


# ---------- Rulings 9 and 10: the thresholds ----------

def test_the_project_thresholds_list_the_patterns_in_order(tmp_path):
    assert Headrace(str(_project(tmp_path))).thresholds == TOP


def test_a_checked_file_under_an_override_reports_its_own_thresholds(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    assert guard.check_file("tests/test_a.py").thresholds == UNDER_TESTS
    assert guard.check_new_code("tests/new.py", "x = 1\n").thresholds == UNDER_TESTS
    assert guard.check_bytes("tests/test_a.py", b"x = 1\n").thresholds == UNDER_TESTS
    assert guard.check_new_code("tests/broken.py", "def f(:\n").thresholds == UNDER_TESTS


def test_a_checked_file_without_an_override_reports_the_project_thresholds(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    assert guard.check_file("src/a.py").thresholds == TOP


@pytest.mark.parametrize("rel", ["tests/fixtures/data.py", "tests/ignored/b.py", "scripts/c.py",
                                 "tests/notes.md", "tests/missing.py", "../outside.py"])
def test_a_file_no_check_ran_for_reports_the_project_thresholds(tmp_path, rel):
    guard = Headrace(str(_project(tmp_path)))
    assert guard.check_file(rel).thresholds == guard.thresholds == TOP


def test_the_mcp_check_tools_report_the_file_thresholds(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    assert CheckFileTool().execute_tool(guard, {"file_path": "tests/test_a.py"})["thresholds"] == UNDER_TESTS
    args = {"file_path": "tests/new.py", "code": "x = 1\n"}
    assert CheckNewCodeTool().execute_tool(guard, args)["thresholds"] == UNDER_TESTS
    assert PreFlightCheckTool().execute_tool(guard, args)["thresholds"] == UNDER_TESTS


@pytest.mark.parametrize("overrides", ["", "  overrides:\n", "  overrides: []\n"])
def test_without_overrides_the_thresholds_are_as_before(tmp_path, overrides):
    guard = Headrace(str(_project(tmp_path, "size:\n  max_file_lines: 10\n" + overrides)))
    expected = {"max_file_lines": 10, "max_function_lines": limit("python", FUNCTION), "max_class_methods": PY_CLASS,
                "warn_file_lines": None, "warn_function_lines": None, "range_percent": 10,
                "source": ".headrace/rules.yaml"}
    assert guard.thresholds == expected
    assert guard.check_file("tests/test_a.py").thresholds == expected


# ---------- Ruling 11: the CLI ----------

def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    cli.main()
    return capsys.readouterr().out


def test_cli_json_of_a_file_and_of_the_project(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path)
    assert json.loads(_cli(["check", "tests/test_a.py", "--format", "json"], monkeypatch, capsys,
                           root))["thresholds"] == UNDER_TESTS
    assert json.loads(_cli(["check", ".", "--format", "json"], monkeypatch, capsys, root))["thresholds"] == TOP


def test_cli_text_of_a_file_under_an_override_names_the_pattern(tmp_path, monkeypatch, capsys):
    out = _cli(["check", "tests/test_a.py"], monkeypatch, capsys, _project(tmp_path))
    assert out.rstrip("\n").splitlines()[-1] == (f"Thresholds: file 20 lines (warn at 8), function 8 lines, class "
                                                 f"{PY_CLASS} methods, range 10 % (.headrace/rules.yaml, size.overrides "
                                                 "'tests/**')")


def test_cli_text_of_the_project_counts_the_overrides(tmp_path, monkeypatch, capsys):
    out = _cli(["check", "."], monkeypatch, capsys, _project(tmp_path))
    assert out.rstrip("\n").splitlines()[-1] == (f"Thresholds: file 10 lines (warn at 8), function 5 lines, class "
                                                 f"{PY_CLASS} methods, range 10 %, 2 size overrides (.headrace/rules.yaml)")
    rules = RULES.replace("    - pattern: '**/__tests__/**'\n      max_file_lines: 30\n", "")
    out = _cli(["check", "."], monkeypatch, capsys, _project(tmp_path, rules))
    assert out.rstrip("\n").splitlines()[-1].endswith(f"class {PY_CLASS} methods, range 10 %, 1 size override "
                                                      "(.headrace/rules.yaml)")


def test_each_result_holds_its_own_list_of_patterns(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    guard.thresholds["overrides"].append("x/**")
    result = guard.check_file("src/a.py")
    result.thresholds["overrides"].append("y/**")
    guard.check_file("tests/test_a.py").thresholds["overrides"].append("z/**")
    assert guard.thresholds == TOP
    assert guard.check_file("src/a.py").thresholds == TOP
