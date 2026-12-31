"""size.overrides beyond the file checks (design A6 rulings 12-14; decisions "Batch 2, A6" answer 3): the MCP
instructions list the overrides, suggest_refactoring judges each file against its own limits, and the size trend
counts what the check reports."""
from headrace import Headrace
from headrace.mcp_server import server_instructions
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace import trend

from _size_limits import CLASS, FILE, FUNCTION, limit


def _project(root, rules, files=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name, text in (files or {"src/app.py": "x = 1\n"}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _lines(root):
    return server_instructions(Headrace(str(root))).splitlines()


# ---------- Ruling 12: the MCP instructions ----------

def test_the_instructions_list_each_override_after_the_size_limits(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n"
                              "    - {pattern: 'tests/**', max_file_lines: 1000, warn_file_lines: 900, "
                              "max_function_lines: 80}\n"
                              "    - {pattern: '**/__tests__/**', warn_function_lines: 40, max_class_methods: 30, "
                              "severity: info, container_severity: warning}\n"
                              "    - {pattern: 'gen/**', severity: {file: info}, reason: generated}\n"
                              "    - {pattern: 'odd/**', reason: nothing set}\n")
    lines = _lines(root)
    index = lines.index(f"Size limits: {limit('python', FILE)} lines per file, {limit('python', FUNCTION)} lines per "
                        f"function, {limit('python', CLASS)} methods per class; up to 10 % over a limit is an info "
                        "finding.")
    assert lines[index + 1] == (
        "Size overrides (first match applies): 'tests/**' (1000 lines per file (soft threshold 900), 80 lines per "
        "function); '**/__tests__/**' (soft threshold 40 lines per function, 30 methods per class, severity info, "
        "container severity warning); 'gen/**' (severity file info); 'odd/**' (no size key).")


def test_the_overrides_are_capped_as_the_other_lists(tmp_path):
    entries = "".join(f"    - {{pattern: 'd{n}/**', max_file_lines: 900}}\n" for n in range(10))
    lines = _lines(_project(tmp_path, "size:\n  overrides:\n" + entries))
    line = next(line for line in lines if line.startswith("Size overrides"))
    shown = "; ".join(f"'d{n}/**' (900 lines per file)" for n in range(8))
    assert line == f"Size overrides (first match applies): {shown}; and 2 more."


def test_a_pattern_is_written_on_one_line_without_double_quotes(tmp_path):
    lines = _lines(_project(tmp_path, "size:\n  overrides:\n    - {pattern: \"a\\tb\\\"c/**\", max_file_lines: 900}\n"))
    assert "Size overrides (first match applies): 'a b''c/**' (900 lines per file)." in lines


def test_without_overrides_there_is_no_overrides_line(tmp_path):
    for rules in ("size:\n  max_file_lines: 300\n", "size:\n  overrides: []\n"):
        lines = _lines(_project(tmp_path, rules))
        assert not any(line.startswith("Size overrides") for line in lines)


# ---------- Ruling 13: suggest_refactoring ----------

SIZED = ("size:\n  max_file_lines: 10\n  max_function_lines: 5\n  overrides:\n"
         "    - {pattern: 'tests/**', max_file_lines: 20, max_function_lines: 8}\n")


def _function(body_lines, name="f"):
    return f"def {name}():\n" + "    x = 1\n" * body_lines


def _sized_project(tmp_path):
    return _project(tmp_path, SIZED, {
        "src/big.py": "x = 1\n" * 15,                    # 15 > 10: 1.5 times the limit
        "tests/test_long.py": "x = 1\n" * 15,            # within 20
        "tests/test_huge.py": "x = 1\n" * 25,            # 25 > 20: 1.25 times the limit
        "src/funcs.py": _function(6, "f"),               # 7 > 5
        "tests/test_funcs.py": _function(6, "test_f") + _function(8, "test_g"),  # 7 within 8; 9 > 8
    })


def test_suggestions_judge_each_file_against_its_own_limits(tmp_path):
    suggestions = Headrace(str(_sized_project(tmp_path))).suggest_refactoring()
    files = [(item["file"], item.get("size_override")) for item in suggestions if item["type"] == "large_file"]
    assert sorted(files) == [("src/big.py", None), ("tests/test_huge.py", "tests/**")]
    huge = next(item for item in suggestions if item["file"] == "tests/test_huge.py")
    assert huge["suggestion"] == ("file exceeds 20 lines (25 lines), look at whether the file holds more than one responsibility; "
                                 "if it is one unit, say so in overrides with a reason")
    functions = [(item["function"], item.get("size_override")) for item in suggestions
                 if item["type"] == "large_function"]
    assert sorted(functions) == [("f", None), ("test_g", "tests/**")]
    g = next(item for item in suggestions if item.get("function") == "test_g")
    assert g["suggestion"] == "function 'test_g' exceeds 8 lines (9 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"


def test_suggestions_without_an_override_carry_no_override_key(tmp_path):
    suggestions = Headrace(str(_sized_project(tmp_path))).suggest_refactoring()
    big = next(item for item in suggestions if item["file"] == "src/big.py")
    assert "size_override" not in big


def test_suggestions_are_sorted_by_the_ratio_to_their_own_limit(tmp_path):
    guard = Headrace(str(_sized_project(tmp_path)))
    shown = SuggestRefactoringTool().execute_tool(guard, {"limit": 0})["suggestions"]
    assert [item.get("function") or item["file"] for item in shown] == [
        "src/big.py", "f", "tests/test_huge.py", "test_g"]


# ---------- Ruling 14 (answer 3): the size trend ----------

def test_the_trend_counts_against_each_file_own_limits(tmp_path):
    root = _sized_project(tmp_path)
    Headrace(str(root)).scan_project()
    snapshot = trend.read_history(root)[-1]
    # src/big.py and tests/test_huge.py are over their limits, tests/test_long.py is not; f and test_g likewise
    assert (snapshot["files_over_limit"], snapshot["functions_over_limit"]) == (2, 2)
    assert (snapshot["max_file_lines"], snapshot["max_function_lines"]) == (10, 5)
    assert snapshot["size_overrides"] == 1


def test_the_trend_without_overrides_has_no_overrides_count(tmp_path):
    root = _project(tmp_path, "size:\n  max_file_lines: 10\n  max_function_lines: 5\n  overrides: []\n",
                    {"src/big.py": "x = 1\n" * 15, "tests/test_long.py": "x = 1\n" * 15})
    Headrace(str(root)).scan_project()
    snapshot = trend.read_history(root)[-1]
    assert snapshot["files_over_limit"] == 2
    assert "size_overrides" not in snapshot


def test_build_snapshot_takes_the_limits_of_each_file():
    project_map = {"files": [
        {"path": "a.py", "language": "python", "lines": 15, "functions": ["f"], "function_lines": {"f": 7}},
        {"path": "t/b.py", "language": "python", "lines": 15, "functions": ["g"], "function_lines": {"g": 7}}]}
    limits = {"a.py": (10, 5), "t/b.py": (20, 8)}
    snapshot = trend.build_snapshot(project_map, 10, 5, limits_of=limits.get, size_overrides=1, now=0)
    assert (snapshot["files_over_limit"], snapshot["functions_over_limit"], snapshot["size_overrides"]) == (1, 1, 1)
    assert "size_overrides" not in trend.build_snapshot(project_map, 10, 5, now=0)


# ---------- Ruling 18 (answer 4): generate_rules passes size through and infers no override ----------

def test_generate_rules_keeps_the_overrides_of_the_rules_in_effect(tmp_path):
    root = _project(tmp_path, SIZED, {"src/app.py": "x = 1\n", "tests/test_app.py": "x = 1\n"})
    assert Headrace(str(root)).generate_rules()["size"]["overrides"] == [
        {"pattern": "tests/**", "max_file_lines": 20, "max_function_lines": 8}]


def test_generate_rules_infers_no_override(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for name in ("src/app.py", "tests/test_app.py", "src/__tests__/a.py"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x = 1\n" * 900, encoding="utf-8")
    assert "overrides" not in (Headrace(str(root)).generate_rules().get("size") or {})
