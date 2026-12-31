"""The diagram of a part stays bounded and readable (the designer's round, rework RS9 and RS10, Addendum 12).

RS9: below a path, when no depth fits max_nodes, depth 1 below the path is drawn with the max_nodes directories that
hold the most files (ties by name) and the edges among them; the note says how many directories were left out and
that a narrower path shows them. Headrace.dependency_diagram returns that number as a fifth value.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

# part/k1..k6 hold 5, 4, 3, 2, 1, 1 files; imports k1 -> k2, k2 -> k3, k5 -> k1, k4 -> k6
SIZES = {"k1": 5, "k2": 4, "k3": 3, "k4": 2, "k5": 1, "k6": 1}
IMPORTS = {"k1": "k2", "k2": "k3", "k5": "k1", "k4": "k6"}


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
def wide(tmp_path):
    files = {"pyproject.toml": ""}
    for name, size in SIZES.items():
        for number in range(size):
            target = IMPORTS.get(name) if number == 0 else None
            files[f"part/{name}/m{number}.py"] = f"import part.{target}.m0\n" if target else "x = 1\n"
    return Headrace(str(_write(tmp_path / "wide", files)))


def test_the_directories_with_the_most_files_are_drawn(wide):
    """Mutant: every directory drawn (the depth-1 fallback of before)"""
    mermaid, granularity, depth, drawn, left_out = wide.dependency_diagram("t", "part", 3)
    assert (granularity, depth, drawn, left_out) == ("directory", 1, 16, 3)
    assert _labels(mermaid) == ["k1/ (5 files)", "k2/ (4 files)", "k3/ (3 files)"]
    assert sorted(_edges(mermaid)) == [("k1/", "1", "k2/"), ("k2/", "1", "k3/")]


def test_ties_are_broken_by_name(wide):
    """k5 and k6 hold one file each: with max_nodes 5, k5 is drawn. Mutant: ties broken by the reverse name"""
    mermaid, _, _, _, left_out = wide.dependency_diagram("t", "part", 5)
    assert left_out == 1
    assert "k5/ (1 file)" in _labels(mermaid) and "k6/ (1 file)" not in _labels(mermaid)


def test_the_note_says_how_many_directories_were_left_out(wide):
    """Mutant: the note of RS2 (no word of the left-out directories)"""
    for tool in (DependencyVisualizationTool(), DependencyReportTool()):
        name = tool.get_tool_name()
        assert tool.execute(wide, {"path": "part", "max_nodes": 3})["note"] == (
            "16 files are more than max_nodes (3), so the diagram has one node per directory (directories cut to "
            "depth 1 below part, edges labelled with the number of file imports); it shows the 3 directories with "
            "the most files and leaves out 3 more, which a narrower path shows: call "
            f"{name} with path set to a directory under part, or raise max_nodes")


def test_a_depth_that_fits_and_the_root_are_as_before(wide):
    """Nothing is left out when a depth fits; without path the depth-1 fallback of Addendum 5 draws every directory.
    Mutant: the cut applied to the root as well"""
    assert wide.dependency_diagram("t", "part", 6)[4] == 0
    mermaid, granularity, depth, _, left_out = wide.dependency_diagram("t", ".", 3)
    assert (granularity, depth, left_out) == ("directory", 1, 0)
    assert _labels(mermaid) == ["part/ (16 files)"]


def test_a_part_of_hundreds_of_directories_stays_bounded(tmp_path):
    """Lens 3's Django case in small: 400 sub-directories under tests, one file each, each importing the next and
    lib/base.py; with the default max_nodes the diagram has 150 nodes, less than half the size of all 401. Mutant: every
    directory drawn"""
    files = {"pyproject.toml": "", "lib/base.py": "x = 1\n"}
    for number in range(400):
        files[f"tests/case_{number:03d}/test_it.py"] = \
            f"import lib.base\nimport tests.case_{(number + 1) % 400:03d}.test_it\n"
    guard = Headrace(str(_write(tmp_path / "many", files)))
    result = DependencyVisualizationTool().execute(guard, {"path": "tests"})
    assert result["granularity"] == "directory"
    assert len(_labels(result["mermaid"])) == 150
    assert "leaves out 250 more" in result["note"]  # 251 before S3: lib/ counted with them
    unbounded = DependencyVisualizationTool().execute(guard, {"path": "tests", "max_nodes": 1000})
    assert len(result["mermaid"]) < len(unbounded["mermaid"]) / 2


def test_the_documents_describe_the_bounded_diagram():
    """Mutant: GUIDE.md and docs/API.md left as before"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("or to depth 1 below it when none does, and then, below a `path`, to the `max_nodes` directories that "
            "hold the most files, those under a directory `path` first (the `note` says how many of them were left "
            "out)") in readme
    assert "-> Tuple[str, str, int, int, int]`" in api
    assert api.count("the number of files of the diagram, and the number of directories or files left out") == 2
