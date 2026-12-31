"""suggest_refactoring and analyze_architecture answer from the scan, and so carry the sentences scan_project gives in
`warnings` when function lengths were not measured (queue row AZL-20, ruling U3): the sentence of the languages
without the tree-sitter extra (made by one function, unmeasured_lengths_warning) and the scan's own per-file warnings,
each about functions tree-sitter could not measure. scan_project's answer does not change; suggest_refactoring has
`warnings` always, as scan_project has (an empty list when there is nothing to say), narrowed to its path as
scan_project narrows them; the Python API returns what it returned.

The projects: without the extra, JS files (their functions not measured); with it and its PHP grammar, the PHP files
of three functions tree-sitter cannot read. Each docstring names the mutant run against the implementation."""
from pathlib import Path

import pytest

from headrace import tree_sitter_parser
from headrace.guard import Headrace
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool

from test_check_unmeasured_functions import ONE, TWO

ADD = "function add(a, b) {\n  return a + b;\n}\nmodule.exports = { add };\n"


def _reads(name: str) -> bool:
    parser = tree_sitter_parser.get_tree_sitter_parser()
    return parser.is_available() and parser.supports_file(name)


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    """Unmeasured functions under a/ and a measured Python file under b/: the JS files without the extra, the PHP
    fixture with it"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    if not _reads("a.js"):
        files = {"package.json": "{}\n", "a/app.js": ADD, "a/more.js": ADD}
    elif _reads("a.php"):
        files = {"composer.json": "{}\n", "a/Two.php": TWO, "a/One.php": ONE}
    else:
        pytest.skip("needs either no tree-sitter extra or the extra with its PHP grammar")
    files["b/tool.py"] = "def tool():\n    return 1\n"
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _clean(tmp_path) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "src/app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    return tmp_path


def _scan(root, **args):
    return ScanProjectTool().execute_tool(Headrace(str(root)), args)["warnings"]


def test_analyze_architecture_gives_the_warnings_scan_project_gives(project):
    """The sentence of the scan (the missing extra, or the unreadable functions) in both. Mutant: analyze_architecture
    without the sentence of the missing extra"""
    warnings = AnalyzeArchitectureTool().execute_tool(Headrace(str(project)), {})["warnings"]
    assert warnings == _scan(project) != []


def test_suggest_refactoring_gives_the_same_sentence(project):
    """Mutant: suggest_refactoring without the warnings key"""
    answer = SuggestRefactoringTool().execute_tool(Headrace(str(project)), {})
    assert answer["warnings"] == _scan(project) != []


@pytest.mark.parametrize("path", ["a", "b"])
def test_suggest_refactoring_narrows_them_to_its_path_as_scan_project_does(project, path):
    """Under a/ the sentence, under b/ (a measured Python file) none. Mutant: the warnings of the whole project for
    every path"""
    answer = SuggestRefactoringTool().execute_tool(Headrace(str(project)), {"path": path})
    assert answer["warnings"] == _scan(project, path=path)
    assert bool(answer["warnings"]) == (path == "a")


def test_with_nothing_to_say_both_have_an_empty_list(tmp_path):
    """As scan_project: the key with an empty list. Mutant: the key left out when empty"""
    root = _clean(tmp_path)
    assert _scan(root) == []
    assert SuggestRefactoringTool().execute_tool(Headrace(str(root)), {})["warnings"] == []
    assert AnalyzeArchitectureTool().execute_tool(Headrace(str(root)), {})["warnings"] == []


def test_the_python_api_returns_what_it_returned(project):
    """Headrace.suggest_refactoring() still returns the list of suggestions, no warning in it"""
    suggestions = Headrace(str(project)).suggest_refactoring()
    assert isinstance(suggestions, list) and all("warnings" not in item for item in suggestions)
