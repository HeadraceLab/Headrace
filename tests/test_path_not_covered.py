"""An existing path the scan does not cover (follow-up ruling S4): a file of a type no language reads, a file or a
directory with nothing scanned under it is answered "path is not covered by the scan: <path>" in scan_project,
suggest_refactoring, visualize_dependencies, dependency_report and Headrace.dependency_diagram; a path that does not
exist keeps "path does not exist in the project: <path>".

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

TOOLS = (ScanProjectTool, SuggestRefactoringTool, DependencyVisualizationTool, DependencyReportTool)
FILES = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "src/app/__init__.py": "",
    "src/app/a.py": "from app import b\n",
    "src/app/b.py": "x = 1\n",
    "docs/guide.md": "# Guide\n",
    "docs/deep/notes.txt": "notes\n",
    "node_modules/pkg/index.py": "x = 1\n",
}
NOT_COVERED = [("pyproject.toml", "pyproject.toml"), ("docs/guide.md", "docs/guide.md"), ("docs", "docs"),
               ("./docs/deep/", "docs/deep"), ("node_modules", "node_modules"),
               ("node_modules/pkg/index.py", "node_modules/pkg/index.py")]


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool().get_tool_name())
@pytest.mark.parametrize("path, shown", NOT_COVERED)
def test_an_existing_path_the_scan_does_not_cover_has_its_own_text(guard, tool, path, shown):
    """Mutant: the coverage check made on files only (a directory without scanned files is answered again)"""
    assert tool().execute(guard, {"path": path}) == {"error": f"path is not covered by the scan: {shown}"}


@pytest.mark.parametrize("path, shown", NOT_COVERED)
def test_the_api_raises_the_same_text(guard, path, shown):
    """Mutant: dependency_diagram left with the text of a missing path"""
    with pytest.raises(ValueError) as raised:
        guard.dependency_diagram("t", path)
    assert str(raised.value) == f"path is not covered by the scan: {shown}"


@pytest.mark.parametrize("path", ["nope", "docs/nope.md", "src/app/c.py"])
def test_a_path_that_does_not_exist_keeps_its_text(guard, path):
    for tool in TOOLS:
        assert tool().execute(guard, {"path": path}) == {"error": f"path does not exist in the project: {path}"}
    with pytest.raises(ValueError, match=f"^path does not exist in the project: {path}$"):
        guard.dependency_diagram("t", path)


@pytest.mark.parametrize("path", ["src", "src/app", "src/app/a.py", "."])
def test_a_covered_path_is_answered(guard, path):
    for tool in TOOLS:
        assert "error" not in tool().execute(guard, {"path": path})
    assert guard.dependency_diagram("t", path)[0]


def test_the_api_document_says_so():
    """Mutant: docs/API.md left as before"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("an existing path the scan does not cover (a file of a type no language reads, a file or a directory with "
            "nothing scanned under it) is an argument error with its own text (`path is not covered by the scan: "
            "<path>`)") in api
