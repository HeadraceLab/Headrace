"""The MCP tool suggest_refactoring is ordered and limited (the designer's round, ruling D12.2): limit (default 50, 0 = all) and
path (a directory or a file of the project); the result gains total, shown and by_type; the suggestions come cycles
first, then by how far over its limit the item is (largest ratio first), ties by path. The Python API
(Headrace.suggest_refactoring) is unchanged.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import io
import json
import sys
from pathlib import Path

import pytest

from _size_limits import limit
from headrace import Headrace, mcp_server
from headrace.tools import get_all_tools
from headrace.tools.refactor_tools import SuggestRefactoringTool


def _function(name: str, lines: int) -> str:
    """A Python function of exactly lines lines"""
    return f"def {name}():\n" + "    x = 1\n" * (lines - 2) + "    return x\n\n\n"


# The ratios to Python's built-in limits, asked of the product (design A); the names keep the ratios of before
FILE, FUNCTION = limit("python"), limit("python", "max_function_lines")
PROJECT = {
    "pyproject.toml": "",
    "a.py": "import b\n",
    "b.py": "import a\n",
    "big.py": "x = 1\n" * round(FILE * 1.2),                                     # 1.2
    "huge.py": "x = 1\n" * round(FILE * 2.2),                                    # 2.2
    "funcs.py": _function("f80", round(FUNCTION * 1.6)) + _function("f120", round(FUNCTION * 2.4)),  # 1.6 and 2.4
    "sub/g.py": _function("g80", round(FUNCTION * 1.6)),                          # 1.6, a tie with f80 broken by path
    "zz.py": "x = 1\n" * round(FILE * 1.6),            # 1.6: the Python API lists it before f80 and g80
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(_write(tmp_path / "proj", PROJECT)))


def _tool(guard, args):
    return SuggestRefactoringTool().execute(guard, args)


def _server_call(guard, args):
    tool = SuggestRefactoringTool()
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": "suggest_refactoring", "arguments": args}, guard,
                                     {"suggest_refactoring": tool})
    finally:
        sys.stdout = saved
    result = json.loads(buffer.getvalue())["result"]
    return json.loads(result["content"][0]["text"]), result["isError"]


def _labels(suggestions):
    return [s.get("function") or s.get("file") or tuple(s["cycle"]) for s in suggestions]


def test_the_suggestions_are_ordered_cycles_first_then_by_ratio_ties_by_path(guard):
    """Mutants: the order of the Python API kept (files, functions, cycles); the path left out of the sort key (the
    large file zz.py then stays before f80 and g80, as the Python API lists files before functions)"""
    result = _tool(guard, {})
    assert _labels(result["suggestions"]) == [("a.py", "b.py"), "f120", "huge.py", "f80", "g80", "zz.py", "big.py"]


def test_the_result_holds_every_suggestion_of_the_python_api(guard):
    api = guard.suggest_refactoring()
    result = _tool(guard, {})
    assert sorted(map(json.dumps, result["suggestions"])) == sorted(map(json.dumps, api))
    # warnings: the sentences of scan_project when function lengths were not measured (queue row AZL-20, U3)
    assert list(result) == ["total", "shown", "by_type", "suggestions", "left_out", "warnings",
                            "warnings_count"]  # (warnings_count: line N of design K6)
    assert (result["total"], result["shown"]) == (7, 7)
    assert result["by_type"] == {"circular_dependency": 1, "large_file": 3, "large_function": 3}


def test_limit_cuts_the_list_and_total_and_by_type_count_all(guard):
    """Mutant: by_type counted over the shown suggestions"""
    result = _tool(guard, {"limit": 2})
    assert _labels(result["suggestions"]) == [("a.py", "b.py"), "f120"]
    assert (result["total"], result["shown"]) == (7, 2)
    assert result["by_type"] == {"circular_dependency": 1, "large_file": 3, "large_function": 3}
    assert _tool(guard, {"limit": 0}) == _tool(guard, {"limit": 100}) == _tool(guard, {})


def test_the_default_limit_is_50(tmp_path):
    """Mutant: the default limit raised to 51"""
    files = {"pyproject.toml": ""}
    for number in range(60):
        files[f"m{number // 8}.py"] = files.get(f"m{number // 8}.py", "") + _function(f"long_{number:02d}", FUNCTION + 2)
    guard = Headrace(str(_write(tmp_path / "many", files)))
    result = _tool(guard, {})
    assert (result["total"], result["shown"], len(result["suggestions"])) == (60, 50, 50)
    assert _tool(guard, {"limit": 0})["shown"] == 60


def test_path_narrows_to_the_files_under_it(guard):
    """Mutant: path ignored"""
    result = _tool(guard, {"path": "sub"})
    assert _labels(result["suggestions"]) == ["g80"]
    assert (result["total"], result["shown"], result["by_type"]) == (1, 1, {"large_function": 1})
    assert _labels(_tool(guard, {"path": "funcs.py"})["suggestions"]) == ["f120", "f80"]
    assert _tool(guard, {"path": "./sub/"}) == result
    # su is no prefix of sub's files; an existing directory with nothing scanned is an error (follow-up ruling S4)
    (Path(guard.project_path) / "su").mkdir()
    assert _tool(guard, {"path": "su"}) == {"error": "path is not covered by the scan: su"}
    (Path(guard.project_path) / "su" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    assert _tool(Headrace(str(guard.project_path)), {"path": "su"})["total"] == 0


def test_a_file_cycle_is_kept_when_one_of_its_files_is_under_path(guard):
    """Mutant: a cycle kept only when all its files are under path"""
    assert _labels(_tool(guard, {"path": "a.py"})["suggestions"]) == [("a.py", "b.py")]
    assert _tool(guard, {"path": "sub"})["by_type"].get("circular_dependency") is None


def test_layer_cycles_are_kept_with_any_path(tmp_path):
    """A layer cycle names layers, not files: path does not narrow it (the ruling is silent; today's behaviour)"""
    files = {
        "pyproject.toml": "",
        "src/views/user_view.py": "from src.services.user_service import load\n",
        "src/services/user_service.py": "from src.views.user_view import show\n",
        "src/models/item.py": "x = 1\n",
    }
    guard = Headrace(str(_write(tmp_path / "layers", files)))
    result = _tool(guard, {"path": "src/models"})
    assert [(s["kind"], s["cycle"]) for s in result["suggestions"]] == [("layer", ["services", "views"])]


@pytest.mark.parametrize("args, error", [
    ({"limit": -1}, "invalid arguments: argument limit must not be less than 0"),
    ({"limit": "5"}, "invalid arguments: argument limit should be an integer, got a string"),
    ({"limit": 1.5}, "invalid arguments: argument limit should be an integer, got a number"),
    ({"path": 3}, "invalid arguments: argument path should be a string, got an integer"),
    ({"path": "../elsewhere"}, "path is outside the project directory: ../elsewhere"),
    ({"path": "/usr/lib"}, "path is outside the project directory: /usr/lib"),
])
def test_bad_arguments_are_the_usual_errors(guard, args, error):
    """Mutant: the minimum of limit taken out of the schema"""
    result, is_error = _server_call(guard, args)
    assert is_error is True and result == {"error": error}
    assert _tool(guard, args) == result


@pytest.mark.parametrize("empty", ["", " "])
def test_an_empty_or_blank_path_is_the_whole_project(guard, empty):
    """Q6 row b: an empty path, or one of blanks, is the default "." (it was refused with "path is empty")"""
    result, is_error = _server_call(guard, {"path": empty})
    assert is_error is False and (result, is_error) == _server_call(guard, {"path": "."})


def test_the_schema_and_the_description():
    """Mutant: the description of before"""
    schema = {t.get_name(): t for t in get_all_tools()}["suggest_refactoring"].get_schema()
    properties = schema["inputSchema"]["properties"]
    assert sorted(properties) == ["limit", "path"]
    assert properties["limit"]["type"] == "integer" and properties["limit"]["minimum"] == 0
    assert properties["limit"]["default"] == 50
    description = schema["description"]
    for words in ("circular dependencies first", "largest first", "limit", "path", "total", "by_type"):
        assert words in description, words
