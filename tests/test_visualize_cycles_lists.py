"""The MCP tool visualize_cycles returns the cycles as lists (cycles, the path lists dependency_report has) and their
number (total_cycles) beside the Mermaid diagram (the designer's round, ruling D12.4).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

from headrace import Headrace
from headrace.tools import get_all_tools
from headrace.tools.visualization_tools import CycleVisualizationTool, DependencyReportTool

# A file cycle (views <-> services) that is also a layer cycle of the default rules
CYCLE = {
    "pyproject.toml": "",
    "src/views/user_view.py": "from src.services.user_service import load\n\n\ndef show():\n    return load()\n",
    "src/services/user_service.py": "from src.views.user_view import show\n\n\ndef load():\n    return show\n",
    "src/models/item.py": "class Item:\n    pass\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_cycles_are_returned_as_lists_beside_the_diagram(tmp_path):
    """Mutant: cycles left out of the result"""
    guard = Headrace(str(_write(tmp_path / "proj", CYCLE)))
    result = CycleVisualizationTool().execute(guard, {})
    assert list(result) == ["mermaid", "cycles", "total_cycles"]
    assert result["cycles"] == [["src/services/user_service.py", "src/views/user_view.py"], ["services", "views"]]
    assert result["total_cycles"] == 2
    assert result["mermaid"] == guard.visualize("cycles")


def test_the_lists_are_those_of_dependency_report(tmp_path):
    """Mutant: only the file cycles returned -> the layer cycle is missing and total_cycles is 1"""
    guard = Headrace(str(_write(tmp_path / "proj", CYCLE)))
    result = CycleVisualizationTool().execute(guard, {})
    report = DependencyReportTool().execute(guard, {})
    assert result["cycles"] == report["cycles"]
    assert result["total_cycles"] == report["summary"]["total_cycles"] == len(result["cycles"])


def test_a_project_without_cycles_gives_an_empty_list(tmp_path):
    guard = Headrace(str(_write(tmp_path / "proj", {"pyproject.toml": "", "a.py": "import b\n", "b.py": "x = 1\n"})))
    result = CycleVisualizationTool().execute(guard, {})
    assert (result["cycles"], result["total_cycles"]) == ([], 0)


def test_the_description_names_the_lists():
    """Mutant: the description of before"""
    description = {t.get_name(): t for t in get_all_tools()}["visualize_cycles"].get_schema()["description"]
    assert "cycles" in description and "total_cycles" in description
