"""With path, the directory diagram's depth is counted from the path (the designer's round, rework RS2, review finding L3-2).

A part with more files than max_nodes is drawn per directory, cut at the deepest depth below the path whose
directories number at most max_nodes; when none does, at depth 1 below the path, never at the path alone, so the
sub-directories of the part and the edges between them stay visible. The note gives the depth below the path and
names a narrower path (a directory under the path) only when one exists; when every file of the part lies directly
in it, it says to raise max_nodes.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

# Lens 3's smallest reproduction ($R/p3): a/b/s1..s5/m.py import each other in a ring, plus a file at "x y/z.py"
RING = {"a/__init__.py": "", "a/b/__init__.py": "", "x y/z.py": "x = 1\n"}
for _number in range(1, 6):
    RING[f"a/b/s{_number}/__init__.py"] = ""
    RING[f"a/b/s{_number}/m.py"] = f"import a.b.s{_number % 5 + 1}.m\n"


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _labels(mermaid):
    return re.findall(r'\["([^"]*)"\]', mermaid)


def _edges(mermaid):
    """The edges of a directory diagram as (source, count, target), each end named by its label without the file
    count (the ids are d1, d2, ..., rework RS12)"""
    names = {node_id: label.rsplit(" (", 1)[0] for node_id, label in re.findall(r'^\s+(\S+?)\["([^"]*)"\]', mermaid, re.M)}
    return [(names[source], count, names[target])
            for source, count, target in re.findall(r"^\s+(\S+) -->\|(\d+)\| (\S+)$", mermaid, re.M)]


@pytest.fixture
def ring(tmp_path):
    return Headrace(str(_write(tmp_path / "p3", RING)))


def test_the_reviewers_ring_keeps_its_sub_directories_and_edges(ring):
    """Before: one node "a/b/ (11 files)" and no edge. With max_nodes 3 no depth below a/b fits, so depth 1 below it is
    drawn with the 3 directories that hold the most files (rework RS9); with max_nodes 6 depth 1 fits whole.
    Mutant: the depth counted from the root (depth 2)"""
    result = DependencyVisualizationTool().execute(ring, {"path": "a/b", "max_nodes": 3})
    assert result["granularity"] == "directory"
    assert _labels(result["mermaid"]) == [f"s{number}/ (2 files)" for number in range(1, 4)]
    assert sorted(_edges(result["mermaid"])) == sorted(
        (f"s{number}/", "1", f"s{number + 1}/") for number in range(1, 3))
    whole = DependencyVisualizationTool().execute(ring, {"path": "a/b", "max_nodes": 6})
    assert _labels(whole["mermaid"]) == ["./ (1 file)"] + [f"s{number}/ (2 files)" for number in range(1, 6)]
    assert sorted(_edges(whole["mermaid"])) == sorted(
        (f"s{number}/", "1", f"s{number % 5 + 1}/") for number in range(1, 6))


def test_the_note_counts_the_depth_from_the_path_and_names_directories_under_it(ring):
    """Mutant: the note of before (depth from the root, "one of these directories")"""
    note = DependencyVisualizationTool().execute(ring, {"path": "a/b", "max_nodes": 6})["note"]
    assert note == ("11 files are more than max_nodes (6), so the diagram has one node per directory (directories cut "
                    "to depth 1 below a/b, edges labelled with the number of file imports); for the file diagram of a "
                    "part, call visualize_dependencies with path set to one of these directories under a/b, or raise "
                    "max_nodes")


def test_the_python_api_gives_the_depth_below_the_path(ring):
    """Mutant: the absolute depth returned"""
    mermaid, granularity, depth, drawn, left_out = ring.dependency_diagram("t", "a/b", 3)
    assert (granularity, depth, drawn) == ("directory", 1, 11)
    assert ring.dependency_diagram("t", ".", 3)[1:4] == ("directory", 2, 13)


def test_the_deepest_depth_below_the_path_that_fits_is_taken(tmp_path):
    """part/k1..k3/l/m{1,2}.py: depth 2 below part has 3 directories and fits max_nodes 4, depth 3 has 6 and does
    not. Mutant: the search stops at depth 1 below the path"""
    files = {"pyproject.toml": ""}
    for k in range(1, 4):
        for m in range(1, 3):
            files[f"part/k{k}/l/m{m}/f.py"] = "x = 1\n"
            files[f"part/k{k}/l/m{m}/g.py"] = "x = 2\n"
    guard = Headrace(str(_write(tmp_path / "deep", files)))
    result = DependencyVisualizationTool().execute(guard, {"path": "part", "max_nodes": 4})
    assert _labels(result["mermaid"]) == [f"k{k}/l/ (4 files)" for k in range(1, 4)]
    assert "cut to depth 2 below part" in result["note"]


def test_a_part_whose_files_lie_directly_in_it_is_not_sent_back_to_the_same_path(tmp_path):
    """flat/ holds 4 files that import lib/: no directory under flat holds a file, so the note names none.
    Mutant: the note always names "these directories" """
    files = {"pyproject.toml": "", "lib/base.py": "x = 1\n"}
    for number in range(4):
        files[f"flat/m{number}.py"] = "import lib.base\n"
    guard = Headrace(str(_write(tmp_path / "flat", files)))
    for tool in (DependencyVisualizationTool(), DependencyReportTool()):
        result = tool.execute(guard, {"path": "flat", "max_nodes": 3})
        assert result["granularity"] == "directory"
        assert result["note"] == ("5 files are more than max_nodes (3), so the diagram has one node per directory "
                                  "(directories cut to depth 1 below flat, edges labelled with the number of file "
                                  "imports); no directory under flat holds a file, so raise max_nodes for the file "
                                  "diagram")


def test_without_path_the_diagram_and_note_are_as_before(ring):
    """The root keeps today's depth search and note"""
    result = DependencyVisualizationTool().execute(ring, {"max_nodes": 3})
    assert result["note"].endswith("(directories cut to depth 2, edges labelled with the number of file imports); "
                                   "for the file diagram of a part, call visualize_dependencies with path set to one "
                                   "of these directories, or raise max_nodes")


def test_the_documents_say_the_depth_is_counted_from_the_path():
    """Mutant: the GUIDE and docs/API.md sentences left as before"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("cut to the deepest common depth below `path` (below the root without it) that keeps the node count "
            "within `max_nodes`, or to depth 1 below it when none does") in readme
    assert "the directory depth (counted from `path`)" in api
