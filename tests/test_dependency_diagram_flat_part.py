"""A part whose directory diagram would have no edge is drawn as a file diagram of its best-connected files (the designer's round,
rework RS10, Addendum 12; React's packages/react-reconciler/src: 82 files in one directory and a __tests__ directory
that share no import, drawn before as 4 nodes and no edge).

When, with path, the directory diagram would have no edge while files under the path import each other (within one
directory), the file diagram is drawn for the max_nodes files under the path with the most import edges among the
files under it (ties by path), with the edges among them; granularity is "file", and the note says how many files
were left out.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

# flat/a0, flat/f0..f5 and flat/tests/t0..t4 (12 files); imports f0 -> f1, f0 -> f2, f1 -> f2, f3 -> f4; none
# between flat/ and flat/tests/, so the directory diagram would have no edge between the two directories of the part
FILES = {"pyproject.toml": "", "lib/base.py": "x = 1\n", "flat/a0.py": "x = 1\n",
         "flat/f0.py": "import flat.f1\nimport flat.f2\n", "flat/f1.py": "import flat.f2\n", "flat/f2.py": "x = 1\n",
         "flat/f3.py": "import flat.f4\n", "flat/f4.py": "x = 1\n", "flat/f5.py": "x = 1\n"}
FILES.update({f"flat/tests/t{number}.py": "x = 1\n" for number in range(5)})


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _nodes(mermaid):
    """The labels of the nodes (the file paths; the label of the layer group "no layer" left out)"""
    return [label for label in re.findall(r'\["([^"]*)"\]', mermaid) if label.endswith(".py")]


def _arrows(mermaid):
    return re.findall(r"^\s+(\S+) --> (\S+)$", mermaid, re.M)


@pytest.fixture
def flat(tmp_path):
    return Headrace(str(_write(tmp_path / "flat", FILES)))


def test_the_best_connected_files_are_drawn_as_a_file_diagram(flat):
    """f0, f1, f2 have 2 edges each inside the part, f3 and f4 one: with max_nodes 4, f0..f3 are drawn.
    Mutant: the directory diagram kept (granularity "directory")"""
    mermaid, granularity, depth, drawn, left_out = flat.dependency_diagram("t", "flat", 4)
    assert (granularity, depth, drawn, left_out) == ("file", 0, 12, 8)
    assert sorted(_nodes(mermaid)) == ["f0.py", "f1.py", "f2.py", "f3.py"]
    ids = {label: node_id for node_id, label in re.findall(r'^\s+(\S+?)\["([^"]*)"\]', mermaid, re.M)}
    assert sorted(_arrows(mermaid)) == sorted([(ids["f0.py"], ids["f1.py"]), (ids["f0.py"], ids["f2.py"]),
                                               (ids["f1.py"], ids["f2.py"])])


def test_files_are_ranked_by_their_edges_then_by_path(flat):
    """a0 sorts first but has no edge; f3 and f4 have one edge each, f3 sorts first. Mutant: ranked by path only"""
    nodes = _nodes(flat.dependency_diagram("t", "flat", 4)[0])
    assert "a0.py" not in nodes and "f3.py" in nodes and "f4.py" not in nodes


def test_the_note_says_how_many_files_were_left_out(flat):
    """Mutant: the note left out of a file diagram"""
    for tool in (DependencyVisualizationTool(), DependencyReportTool()):
        result = tool.execute(flat, {"path": "flat", "max_nodes": 4})
        assert result["granularity"] == "file"
        assert result["note"] == (
            "12 files are more than max_nodes (4) and the directories of the part share no import, so the diagram "
            "shows the 4 files under flat with the most imports among them and leaves out 8 more; raise max_nodes to "
            "see more")


def test_a_part_without_any_import_inside_keeps_the_directory_diagram(tmp_path):
    """No edge among the files of the part: a file diagram would show nothing more. Mutant: the condition on the
    edges inside the part left out"""
    files = {"pyproject.toml": "", **{f"quiet/q{number}.py": "x = 1\n" for number in range(4)},
             **{f"quiet/sub/s{number}.py": "x = 1\n" for number in range(2)}}
    guard = Headrace(str(_write(tmp_path / "quiet", files)))
    assert guard.dependency_diagram("t", "quiet", 3)[1] == "directory"


def test_a_directory_diagram_with_edges_and_the_root_are_as_before(flat):
    """Mutant: the file diagram also drawn without path"""
    assert flat.dependency_diagram("t", ".", 4)[1] == "directory"
    assert DependencyVisualizationTool().execute(flat, {"path": "flat", "max_nodes": 20})["granularity"] == "file"
    assert "note" not in DependencyVisualizationTool().execute(flat, {"path": "flat", "max_nodes": 20})


def test_the_documents_describe_the_file_diagram_of_a_flat_part():
    """Mutant: GUIDE.md and docs/API.md left as before"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    sentence = ("When the directories of a part under `path` share no import while its files import each other, the "
                "file diagram of the `max_nodes` files with the most imports among them is drawn instead, and its "
                "`note` says how many files were left out")
    assert sentence in (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert sentence in (root / "docs" / "API.md").read_text(encoding="utf-8")
