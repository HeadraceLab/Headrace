"""Functions that share a name are judged by the longest one: when that one is a leaf, the scan results keep no
nested_functions or own_function_lines for the name, even though an earlier function of the name was a container.
The JS/TS case uses a stand-in for the tree-sitter parser, so it runs with or without the extra."""
from headrace import tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_python_source
from headrace.tree_sitter_parser import TSFileResult

PYTHON = ("def run():\n"
          "    def helper():\n"
          "        return 1\n"
          "    return helper\n"
          "\n"
          "def run():\n" + "    x = 1\n" * 8)

JS = ("function run() {\n"
      "  function helper() {\n"
      "    return 1;\n"
      "  }\n"
      "  return helper;\n"
      "}\n"
      "\n"
      "function run() {\n" + "  let x = 1;\n" * 8 + "}\n")


def _entry(root, language, rel):
    project_map = ProjectScanner(root, language, gitignore=None).scan()
    return {entry["path"]: entry for entry in project_map["files"]}[rel]


def test_python_later_longer_leaf_leaves_no_container_entries():
    symbols = parse_python_source(PYTHON, "a.py")
    assert symbols[4]["run"] == 9
    assert "run" not in symbols.nested_functions and "run" not in symbols.own_function_lines


def test_js_first_run_alone_is_a_container(tmp_path, monkeypatch):
    """The stand-in's first run is recorded as a container when no longer run follows"""
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StandIn())
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "a.js").write_text(JS.split("\n\n")[0] + "\n", encoding="utf-8")
    entry = _entry(tmp_path, "javascript", "a.js")
    assert entry["nested_functions"] == {"run": 1} and entry["own_function_lines"] == {"run": 4}, entry


def test_python_scan_entry_of_a_later_longer_leaf(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "a.py").write_text(PYTHON, encoding="utf-8")
    entry = _entry(tmp_path, "python", "a.py")
    assert entry["function_lines"]["run"] == 9
    assert "run" not in entry.get("nested_functions", {}) and "run" not in entry.get("own_function_lines", {}), entry


class _StandIn:
    """Stands in for the tree-sitter parser: the first run (line 1) is a 6-line container with 4 lines of its own,
    and the second run (line 8) a 10-line leaf"""

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[
            {"name": "run", "line": 1, "length": 6, "nested_functions": 1, "own_lines": 4},
            {"name": "helper", "line": 2, "length": 3, "nested_functions": 0},
            {"name": "run", "line": 8, "length": 10, "nested_functions": 0}])


def test_js_scan_entry_of_a_later_longer_leaf(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StandIn())
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "a.js").write_text(JS, encoding="utf-8")
    entry = _entry(tmp_path, "javascript", "a.js")
    assert entry["function_lines"] == {"run": 10, "helper": 3}, entry
    assert "run" not in entry.get("nested_functions", {}) and "run" not in entry.get("own_function_lines", {}), entry
