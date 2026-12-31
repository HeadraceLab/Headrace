"""A function a file defines more than once: suggest_refactoring lists each definition over the limit, as the function
length check and the size trend count it (the designer's reports, id wo-23: one file defining a 62-line f twice gave 2 size
warnings and 2 functions over the limit in the trend, but 1 large_function suggestion)."""
from pathlib import Path

import pytest

from _size_limits import FUNCTION, limit
from headrace import Headrace
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.trend_tools import ScanTrendTool

ROOT = Path(__file__).resolve().parents[1]
PY = limit("python", FUNCTION)  # Python's built-in function limit, asked of the product (design A)


def _function(name: str, lines: int) -> str:
    return f"def {name}():\n" + "    x = 1\n" * (lines - 2) + "    return x\n\n\n"


def _guard(tmp_path, text: str) -> Headrace:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "a.py").write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path))


def _functions(guard):
    return [(s["function"], s["lines"]) for s in guard.suggest_refactoring() if s["type"] == "large_function"]


def test_each_definition_over_the_limit_is_listed(tmp_path):
    """Planted change: the definitions of a name collapsed to the longest one again"""
    guard = _guard(tmp_path, _function("f", PY + 12) + _function("f", PY + 12))
    assert _functions(guard) == [("f", PY + 12), ("f", PY + 12)]
    size = [v for v in guard.check_file("a.py").violations if v.type == "size"]
    assert len(size) == 2
    guard.scan_project()
    assert ScanTrendTool().execute(guard, {})["snapshots"][-1]["functions_over_limit"] == 2
    result = SuggestRefactoringTool().execute(guard, {})
    assert result["total"] == 2 and result["by_type"] == {"large_function": 2}


def test_the_definitions_keep_their_source_order_and_their_own_lengths(tmp_path):
    guard = _guard(tmp_path, _function("f", PY + 12) + _function("f", PY + 20) + _function("f", PY + 5))
    assert _functions(guard) == [("f", PY + 12), ("f", PY + 20), ("f", PY + 5)]


def test_a_definition_within_the_limit_is_not_listed(tmp_path):
    guard = _guard(tmp_path, _function("f", 10) + _function("f", PY + 12))
    assert _functions(guard) == [("f", PY + 12)]


def test_the_api_row_says_each_definition_is_listed():
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    row = next(line for line in api.splitlines() if line.startswith("| `suggest_refactoring() -> List[Dict]` |"))
    assert "a name a file defines more than once gives one entry for each definition over the limit" in row


def _container(name: str, own: int, nested: int) -> str:
    """A function of own + nested lines, nested of which a nested function covers"""
    inner = "    def inner():\n" + "        y = 1\n" * (nested - 2) + "        return y\n"
    return f"def {name}():\n{inner}" + "    x = 1\n" * (own - 2) + "    return x\n\n\n"


def _entries(guard):
    return [(s.get("line"), s["function_kind"], s["lines"], s["own_lines"], s["nested_functions"])
            for s in guard.suggest_refactoring() if s["type"] == "large_function" and s["function"] == "f"]


def test_definitions_judged_alike_each_carry_their_line_and_description(tmp_path):
    """Low finding on fix/designer-a: a 61-line leaf f at line 1 and a container f at line 64 (99 lines, 61 of its own)
    are judged alike, and the container's description went to the leaf. Each entry carries the line of its
    definition. Planted change: the description given to the first definition judged as long as the longest"""
    guard = _guard(tmp_path, _function("f", PY + 11) + _container("f", PY + 11, 38))
    assert guard.scan_project()["files"][0]["function_definition_lines"] == {"f": [PY + 11, PY + 11]}
    assert sorted(_entries(guard)) == [(1, "leaf", PY + 11, PY + 11, 0), (PY + 14, "container", PY + 49, PY + 11, 1)]
    lines = {v.line for v in guard.check_file("a.py").violations if v.type == "size"}
    assert lines == {1, PY + 14}


def test_the_container_first_keeps_its_description(tmp_path):
    guard = _guard(tmp_path, _container("f", PY + 11, 38) + _function("f", PY + 11))
    assert sorted(_entries(guard)) == [(1, "container", PY + 49, PY + 11, 1), (PY + 52, "leaf", PY + 11, PY + 11, 0)]


def test_a_name_defined_once_carries_no_line(tmp_path):
    guard = _guard(tmp_path, _function("f", PY + 11))
    assert _entries(guard) == [(None, "leaf", PY + 11, PY + 11, 0)]


@pytest.mark.parametrize("name, text", [
    pytest.param("a.js", "function f() {\n" + "  x();\n" * 59 + "}\n" * 1 + "function f() {\n"
                 + "  function inner() {\n" + "    y();\n" * 36 + "  }\n" + "  x();\n" * 59 + "}\n", id="js"),
    # Go: 81-line functions, over Go's function limit (design A)
    pytest.param("a.go", "package a\n\nfunc f() {\n" + "\tx()\n" * 79 + "}\n\nfunc (t T) f() {\n" + "\tx()\n" * 79
                 + "}\n", id="go"),
])
def test_the_tree_sitter_families_carry_the_line_of_each_definition(tmp_path, monkeypatch, name, text):
    pytest.importorskip("tree_sitter")
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    (tmp_path / ("package.json" if name.endswith(".js") else "go.mod")).write_text(
        "{}" if name.endswith(".js") else "module a\n", encoding="utf-8")
    (tmp_path / name).write_text(text, encoding="utf-8")
    entries = [(s.get("line"), s["function_kind"], s["lines"]) for s in Headrace(str(tmp_path)).suggest_refactoring()
               if s["type"] == "large_function"]
    if name.endswith(".js"):
        assert sorted(entries) == [(1, "leaf", 61), (62, "container", 99)]
    else:
        assert sorted(entries) == [(3, "leaf", 81), (85, "leaf", 81)]


def test_both_scan_caches_keep_the_first_lines(tmp_path):
    """The second run of each cache path is a cache hit and keeps function_definition_starts"""
    from headrace.scanning import ProjectScanning
    _guard(tmp_path, _function("f", 61) + _container("f", 61, 38))
    expected = {"f": {"starts": [1, 64], "described": 64}}
    for _ in range(2):
        for project_map in (ProjectScanning(str(tmp_path), "python", gitignore=None).project_map,
                            ProjectScanning(str(tmp_path), "python", gitignore=None).scan_parallel()):
            assert project_map["files"][0]["function_definition_starts"] == expected
