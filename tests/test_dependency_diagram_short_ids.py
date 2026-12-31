"""Short, sequential node ids and path-relative labels in the diagrams this round adds (the designer's round, rework RS12,
Addendum 16).

The directory diagram numbers its nodes d1, d2, ... and a diagram drawn with a path numbers its file nodes f1, f2, ...,
both in the order of the node list, so the ids are stable between runs. With a path, the labels are relative to the
path's directory: "./" is that directory, a file or directory outside it starts with "/" (the project root), and the
diagram's title comment names the path. The whole-project file diagram keeps main's ids byte for byte.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyVisualizationTool

FILES = {
    "pyproject.toml": "",
    "main.py": "import pkg.app.one\n",
    "pkg/app/one.py": "import pkg.app.two\nimport lib.base\n",
    "pkg/app/two.py": "x = 1\n",
    "pkg/app/sub/three.py": "import pkg.app.one\n",
    "lib/base.py": "y = 2\n",
}


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _nodes(mermaid):
    """(id, label) of each node, in the order of the diagram"""
    return re.findall(r'^\s+(\S+?)\["([^"]*)"\]', mermaid, re.M)


def _arrows(mermaid):
    return re.findall(r"^\s+(\S+) -->(?:\|\d+\|)? (\S+)$", mermaid, re.M)


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(_write(tmp_path / "proj", FILES)))


def test_the_whole_project_file_diagram_keeps_the_ids_of_before(guard):
    """Mutant: the short ids used without path as well"""
    mermaid = guard.dependency_diagram("t")[0]
    assert mermaid == guard.visualize("dependencies", "t")
    assert not re.search(r"^\s+f\d+\[", mermaid, re.M)


def test_the_file_diagram_of_a_path_has_short_ids_and_relative_labels(guard):
    """pkg/app: one.py, two.py, sub/three.py under it, lib/base.py imported from outside.
    Mutant: the ids of before (mermaid_id of the path)"""
    mermaid, granularity = guard.dependency_diagram("t", "pkg/app")[:2]
    assert granularity == "file"
    nodes = [(node_id, label) for node_id, label in _nodes(mermaid) if label != "no layer"]
    assert sorted(label for _, label in nodes) == ["/lib/base.py", "one.py", "sub/three.py", "two.py"]
    assert sorted(node_id for node_id, _ in nodes) == ["f1", "f2", "f3", "f4"]
    ids = {label: node_id for node_id, label in nodes}
    assert sorted(_arrows(mermaid)) == sorted([(ids["one.py"], ids["two.py"]), (ids["one.py"], ids["/lib/base.py"]),
                                               (ids["sub/three.py"], ids["one.py"])])
    assert "    %% t (paths relative to pkg/app/; a path starting with / is relative to the project root)" in mermaid


def test_the_ids_follow_the_order_of_the_node_list(guard):
    """The files of the part in scan order, then the files they import: f1 is the first. Mutant: ids numbered in the
    reverse order"""
    mermaid = guard.dependency_diagram("t", "pkg/app")[0]
    ids = {label: node_id for node_id, label in _nodes(mermaid)}
    assert ids["/lib/base.py"] == "f4"
    assert [ids[label] for label in ("one.py", "sub/three.py", "two.py")] == ["f1", "f2", "f3"]


def test_the_directory_diagram_has_short_ids(guard):
    """Without path the labels stay the project paths; the ids are d1, d2, ... in the order of the labels.
    Mutant: the ids of before (dir_ and mermaid_id)"""
    mermaid, granularity = guard.dependency_diagram("t", ".", 3)[:2]
    assert granularity == "directory"
    assert _nodes(mermaid) == [("d1", "./ (1 file)"), ("d2", "lib/ (1 file)"), ("d3", "pkg/app/ (3 files)")]
    assert sorted(_arrows(mermaid)) == [("d1", "d3"), ("d3", "d2")]


def test_the_directory_diagram_of_a_path_has_relative_labels(guard):
    """Mutant: the labels of a path diagram left as project paths"""
    mermaid = guard.dependency_diagram("t", "pkg/app", 3)[0]
    assert _nodes(mermaid) == [("d1", "/lib/ (1 file)"), ("d2", "./ (2 files)"), ("d3", "sub/ (1 file)")]
    assert sorted(_arrows(mermaid)) == [("d2", "d1"), ("d3", "d2")]
    assert "(paths relative to pkg/app/; a path starting with / is relative to the project root)" in mermaid


def test_a_file_path_is_read_relative_to_its_directory(guard):
    mermaid = guard.dependency_diagram("t", "pkg/app/one.py")[0]
    labels = sorted(label for _, label in _nodes(mermaid) if label != "no layer")
    assert labels == ["/lib/base.py", "one.py", "two.py"]


def test_the_ids_are_stable_between_runs(tmp_path):
    first = Headrace(str(_write(tmp_path / "a", FILES))).dependency_diagram("t", "pkg/app", 3)
    second = Headrace(str(_write(tmp_path / "b", FILES))).dependency_diagram("t", "pkg/app", 3)
    assert first == second


def test_a_large_part_stays_small(tmp_path):
    """The 400-directory part of the RS9 test: the diagram of 150 directories with short ids is under 12 KB (26 KB before).
    Mutant: the ids of before"""
    files = {"pyproject.toml": "", "lib/base.py": "x = 1\n"}
    for number in range(400):
        files[f"tests/case_{number:03d}/test_it.py"] = \
            f"import lib.base\nimport tests.case_{(number + 1) % 400:03d}.test_it\n"
    guard = Headrace(str(_write(tmp_path / "many", files)))
    result = DependencyVisualizationTool().execute(guard, {"path": "tests"})
    assert len(result["mermaid"]) < 12_000


def test_the_documents_describe_the_ids_and_labels():
    """Mutant: GUIDE.md and docs/API.md left as before"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    sentence = ("In the directory diagram and in a diagram drawn with `path`, the node ids are `d1`, `d2`, ... for "
                "directories and `f1`, `f2`, ... for files, and with `path` the labels are relative to it (a label "
                "starting with `/` is relative to the project root; the title comment names the path)")
    assert sentence in (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert sentence in (root / "docs" / "API.md").read_text(encoding="utf-8")
