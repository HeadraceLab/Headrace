"""A diagram drawn for a file path (rework RF3, review round 2 C-3): the notes speak of the file, not of directories
below or under it; the file is part of its own diagram; the counts in the notes have the right singular and plural;
and an existing file the scan does not cover is an argument error with its own text (follow-up ruling S4; rework RF3
answered it as a path that does not exist).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool
from headrace.utils import UncoveredPath

DIAGRAM_TOOLS = (DependencyVisualizationTool, DependencyReportTool)
# app/main.py imports two files of lib and two of ext: its own directory holds the fewest files of the diagram
FILES = {
    "pyproject.toml": "[project]\nname = 'p'\n",
    "docs/guide.md": "# Guide\n",
    "app/__init__.py": "",
    "app/main.py": "import lib.one\nimport lib.two\nimport ext.three\nimport ext.four\n",
    "lib/__init__.py": "",
    "lib/one.py": "x = 1\n",
    "lib/two.py": "x = 2\n",
    "ext/__init__.py": "",
    "ext/three.py": "x = 3\n",
    "ext/four.py": "x = 4\n",
    "flat/a.py": "import flat.b\n",
    "flat/b.py": "import flat.c\n",
    "flat/c.py": "x = 5\n",
    "flat/__init__.py": "",
}


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _labels(mermaid):
    return re.findall(r'\["([^"]*)"\]', mermaid)


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(_write(tmp_path / "proj", FILES)))


@pytest.mark.parametrize("tool", DIAGRAM_TOOLS, ids=lambda tool: tool().get_tool_name())
def test_the_file_keeps_its_own_directory_among_the_drawn_ones(guard, tool):
    """Mutant: the directories ranked by their files alone (e62d1e7a: the file's directory, with the fewest files, is
    left out)"""
    result = tool().execute(guard, {"path": "app/main.py", "max_nodes": 2})
    mermaid = result.get("mermaid") or result["visualization"]
    assert result["granularity"] == "directory"
    labels = _labels(mermaid)
    assert "./ (1 file)" in labels and len([label for label in labels if label.endswith(("file)", "files)"))]) == 2


@pytest.mark.parametrize("tool", DIAGRAM_TOOLS, ids=lambda tool: tool().get_tool_name())
def test_the_note_of_a_file_speaks_of_the_file(guard, tool):
    """Mutant: the note of a directory path (e62d1e7a: "below app/main.py", "a directory under app/main.py")"""
    note = tool().execute(guard, {"path": "app/main.py", "max_nodes": 2})["note"]
    assert note == (
        "5 files are more than max_nodes (2), so the diagram has one node per directory (directories cut to depth 1 "
        "below the directory of app/main.py, edges labelled with the number of file imports); it shows the directory "
        "of app/main.py and the 1 other directory with the most files and leaves out 1 more; raise max_nodes for the "
        "file diagram of app/main.py and the files it imports")
    one = tool().execute(guard, {"path": "app/main.py", "max_nodes": 1})
    assert _labels(one.get("mermaid") or one["visualization"]) == ["./ (1 file)"]
    assert one["note"].endswith(
        "it shows the directory of app/main.py and leaves out 2 more; raise max_nodes for the file diagram of "
        "app/main.py and the files it imports")


def test_a_file_whose_diagram_leaves_nothing_out(guard):
    """All three directories fit at max_nodes 3, but the five files do not"""
    note = DependencyVisualizationTool().execute(guard, {"path": "app/main.py", "max_nodes": 3})["note"]
    assert note.endswith("imports); raise max_nodes for the file diagram of app/main.py and the files it imports")
    assert " under app/main.py" not in note and "below app/main.py" not in note


def test_one_directory_and_one_file_are_singular(guard):
    """Mutant: the plural written whatever the count (e62d1e7a: "the 1 directories", "the 1 files")"""
    note = DependencyVisualizationTool().execute(guard, {"path": ".", "max_nodes": 1})["note"]
    assert "directories cut to depth" in note
    part = DependencyVisualizationTool().execute(guard, {"path": "flat", "max_nodes": 1})
    assert part["granularity"] == "file"
    assert part["note"] == (
        "4 files are more than max_nodes (1) and the directories of the part share no import, so the diagram shows "
        "the 1 file under flat with the most imports among them and leaves out 3 more; raise max_nodes to see more")


def test_one_directory_of_a_directory_path_is_singular(tmp_path):
    files = {"pyproject.toml": ""}
    for name, size in {"k1": 3, "k2": 2, "k3": 1}.items():
        for number in range(size):
            files[f"part/{name}/m{number}.py"] = "import part.k2.m0\n" if name == "k1" and number == 0 else "x = 1\n"
    guard = Headrace(str(_write(tmp_path / "wide", files)))
    note = DependencyVisualizationTool().execute(guard, {"path": "part", "max_nodes": 1})["note"]
    assert "it shows the 1 directory with the most files and leaves out 2 more" in note


@pytest.mark.parametrize("tool", [ScanProjectTool, SuggestRefactoringTool, *DIAGRAM_TOOLS],
                         ids=lambda tool: tool().get_tool_name())
@pytest.mark.parametrize("path", ["pyproject.toml", "docs/guide.md", "./docs/guide.md"])
def test_an_existing_file_the_scan_does_not_cover_is_the_argument_error(guard, tool, path):
    """Mutant: the existence check alone (e62d1e7a: an empty part "relative to pyproject.toml/")"""
    shown = path[2:] if path.startswith("./") else path
    assert tool().execute(guard, {"path": path}) == {"error": f"path is not covered by the scan: {shown}"}


def test_the_api_raises_the_same_error_for_it(guard):
    with pytest.raises(UncoveredPath, match=r"^path is not covered by the scan: pyproject\.toml$"):
        guard.dependency_diagram("t", "pyproject.toml")


@pytest.mark.parametrize("path", ["app/main.py", "app"])
def test_a_scanned_file_and_a_directory_are_answered(guard, path):
    for tool in (ScanProjectTool, SuggestRefactoringTool, *DIAGRAM_TOOLS):
        assert "error" not in tool().execute(guard, {"path": path})
