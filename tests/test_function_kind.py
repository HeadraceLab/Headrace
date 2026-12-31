"""function_kind: the functions table of the scan results and the large_function refactoring suggestions name whether
a function is a container or a leaf in function_kind, a key of its own, while circular_dependency suggestions keep
kind (file or layer) for the level of the cycle."""
from headrace import Headrace
from headrace.scanner import ProjectScanner
from headrace.tools import ScanProjectTool

CONTAINER = ("def create_core():\n"
             "    def first():\n"
             "        return 1\n"
             + "    x = 1\n" * 5
             + "    return first\n")
LONG_LEAF = "def long_one():\n" + "    x = 1\n" * 7


def _project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_function_lines: 5\n", encoding="utf-8")
    (root / "a.py").write_text(CONTAINER + LONG_LEAF + "import b\n", encoding="utf-8")
    (root / "b.py").write_text("import a\n", encoding="utf-8")
    return root


def test_functions_table_names_the_kind_in_function_kind(tmp_path):
    functions = ProjectScanner(_project(tmp_path), "python", gitignore=None).scan()["functions"]
    assert functions["create_core"] == {"file": "a.py", "lines": 9, "function_kind": "container"}
    assert functions["long_one"] == {"file": "a.py", "lines": 8, "function_kind": "leaf"}
    assert functions["first"] == {"file": "a.py", "lines": 2, "function_kind": "leaf"}


def test_large_function_suggestions_name_the_kind_in_function_kind(tmp_path):
    suggestions = Headrace(str(_project(tmp_path))).suggest_refactoring()
    large = {s["function"]: s for s in suggestions if s["type"] == "large_function"}
    assert {name: s["function_kind"] for name, s in large.items()} == {"create_core": "container", "long_one": "leaf"}
    assert all("kind" not in s for s in large.values())


def test_circular_dependency_suggestions_keep_kind(tmp_path):
    suggestions = Headrace(str(_project(tmp_path))).suggest_refactoring()
    cycles = [s for s in suggestions if s["type"] == "circular_dependency"]
    assert [(s["kind"], s["cycle"]) for s in cycles] == [("file", ["a.py", "b.py"])]
    assert all("function_kind" not in s for s in cycles)


def test_scan_project_tool_returns_function_kind(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    functions = ScanProjectTool().execute(guard, {"detail": "full"})["functions"]
    assert functions["create_core"]["function_kind"] == "container" and "kind" not in functions["create_core"]
