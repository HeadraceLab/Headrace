"""visualize_dependencies and dependency_report gain path (the files under it and the files they import directly)
and max_nodes (default 150): a diagram that would hold more files than max_nodes is drawn per directory instead, one
node per directory, edges labelled with the number of file imports, directories cut to the deepest common depth that
keeps the node count within max_nodes; the result says so (granularity "file" or "directory", and a note telling how
to get the file diagram of a part) (the designer's round, ruling D12.3).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import io
import json
import re
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.tools import get_all_tools
from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool

# 7 files; file edges: main -> x/one, main -> z/one, x/one -> x/two, x/one -> y/four, x/three -> z/two,
# x/three -> z/one, x/two -> z/one, z/one -> y/four
TREE = {
    "pyproject.toml": "",
    "main.py": "import pkg_a.x.one\nimport pkg_b.z.one\n",
    "pkg_a/x/one.py": "import pkg_a.x.two\nimport pkg_a.y.four\n",
    "pkg_a/x/two.py": "import pkg_b.z.one\n",
    "pkg_a/x/three.py": "import pkg_b.z.two\nimport pkg_b.z.one\n",
    "pkg_a/y/four.py": "x = 1\n",
    "pkg_b/z/one.py": "import pkg_a.y.four\n",
    "pkg_b/z/two.py": "x = 2\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(_write(tmp_path / "proj", TREE)))


def _visualize(guard, args):
    return DependencyVisualizationTool().execute(guard, args)


def _server_call(guard, name, tool, args):
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": name, "arguments": args}, guard, {name: tool})
    finally:
        sys.stdout = saved
    result = json.loads(buffer.getvalue())["result"]
    return json.loads(result["content"][0]["text"]), result["isError"]


def _labels(mermaid):
    """The node labels of a diagram"""
    return re.findall(r'\["([^"]*)"\]', mermaid)


def _edges(mermaid):
    """The edges of a directory diagram as (source, count, target), each end named by its label without the file
    count (the ids are d1, d2, ..., rework RS12)"""
    names = {node_id: label.rsplit(" (", 1)[0] for node_id, label in re.findall(r'^    (\S+?)\["([^"]*)"\]', mermaid, re.M)}
    return [(names[source], count, names[target])
            for source, count, target in re.findall(r"^    (\S+) -->\|(\d+)\| (\S+)$", mermaid, re.M)]


def _dir(name):
    """A directory as _edges names it"""
    return name + "/"


# ---------- the file diagram ----------

def test_a_small_project_keeps_the_file_diagram_of_before(guard):
    """Mutant: max_nodes compared with < instead of <= (7 files with max_nodes 7 drawn per directory)"""
    result = _visualize(guard, {})
    assert list(result) == ["title", "mermaid", "total_files", "total_imports", "granularity"]
    assert result["granularity"] == "file"
    assert result["mermaid"] == guard.visualize("dependencies", "Project dependency graph")
    assert _visualize(guard, {"max_nodes": 7}) == result


def test_path_draws_the_files_under_it_and_the_files_they_import(guard):
    """Mutants: path ignored; the edges of files outside path kept (z/one -> y/four)"""
    result = _visualize(guard, {"path": "pkg_a/x"})
    assert result["granularity"] == "file"
    labels = [label for label in _labels(result["mermaid"]) if label.endswith(".py")]
    # Relative to the path, the files outside it from the root with a leading / (rework RS12)
    assert labels == ["one.py", "three.py", "two.py", "/pkg_a/y/four.py", "/pkg_b/z/two.py", "/pkg_b/z/one.py"]
    ids = {label: node_id for node_id, label in re.findall(r'^\s+(\S+?)\["([^"]*)"\]', result["mermaid"], re.M)}
    arrows = re.findall(r"^    (\S+) --> (\S+)$", result["mermaid"], re.M)
    assert len(arrows) == 5
    assert (ids["/pkg_b/z/one.py"], ids["/pkg_a/y/four.py"]) not in arrows
    # The totals stay those of the project
    assert (result["total_files"], result["total_imports"]) == (7, 8)
    assert _visualize(guard, {"path": "./pkg_a/x/"}) == result


def test_path_may_name_one_file(guard):
    result = _visualize(guard, {"path": "main.py"})
    assert [label for label in _labels(result["mermaid"]) if label.endswith(".py")] == \
        ["main.py", "pkg_a/x/one.py", "pkg_b/z/one.py"]  # relative to the root, the directory of main.py


# ---------- the directory diagram ----------

def test_more_files_than_max_nodes_gives_the_directory_diagram_at_the_deepest_depth_that_fits(guard):
    """Mutant: the depth searched from the top (depth 1 although depth 2 fits)"""
    result = _visualize(guard, {"max_nodes": 6})
    assert list(result) == ["title", "mermaid", "total_files", "total_imports", "granularity", "note"]
    assert result["granularity"] == "directory"
    assert _labels(result["mermaid"]) == ["./ (1 file)", "pkg_a/x/ (3 files)", "pkg_a/y/ (1 file)",
                                          "pkg_b/z/ (2 files)"]
    assert sorted(_edges(result["mermaid"])) == sorted([
        ("./", "1", _dir("pkg_a/x")), ("./", "1", _dir("pkg_b/z")),
        (_dir("pkg_a/x"), "1", _dir("pkg_a/y")), (_dir("pkg_a/x"), "3", _dir("pkg_b/z")),
        (_dir("pkg_b/z"), "1", _dir("pkg_a/y")),
    ])


def test_the_directories_are_cut_to_a_shallower_depth_when_needed(guard):
    """Mutant: imports inside one directory drawn as a self-loop"""
    result = _visualize(guard, {"max_nodes": 3})
    assert _labels(result["mermaid"]) == ["./ (1 file)", "pkg_a/ (4 files)", "pkg_b/ (2 files)"]
    assert sorted(_edges(result["mermaid"])) == sorted([
        ("./", "1", _dir("pkg_a")), ("./", "1", _dir("pkg_b")),
        (_dir("pkg_a"), "3", _dir("pkg_b")), (_dir("pkg_b"), "1", _dir("pkg_a")),
    ])


def test_depth_one_is_drawn_when_no_depth_fits(guard):
    result = _visualize(guard, {"max_nodes": 2})
    assert result["granularity"] == "directory"
    assert _labels(result["mermaid"]) == ["./ (1 file)", "pkg_a/ (4 files)", "pkg_b/ (2 files)"]


def test_the_note_tells_how_to_get_the_file_diagram_of_a_part(guard):
    """Mutant: the note left out"""
    note = _visualize(guard, {"max_nodes": 6})["note"]
    assert note == ("7 files are more than max_nodes (6), so the diagram has one node per directory (directories cut "
                    "to depth 2, edges labelled with the number of file imports); for the file diagram of a part, "
                    "call visualize_dependencies with path set to one of these directories, or raise max_nodes")


def test_path_and_max_nodes_together(guard):
    result = _visualize(guard, {"path": "pkg_a/x", "max_nodes": 3})
    assert result["granularity"] == "directory"
    assert _labels(result["mermaid"]) == ["./ (3 files)", "/pkg_a/y/ (1 file)", "/pkg_b/z/ (2 files)"]
    assert sorted(_edges(result["mermaid"])) == sorted([("./", "1", "/pkg_a/y/"), ("./", "3", "/pkg_b/z/")])


def test_the_default_max_nodes_is_150_and_keeps_the_diagram_small(tmp_path):
    """400 files in 40 directories: the default result is the directory diagram, under 10 KB. Mutant: the default
    raised to 400"""
    files = {"pyproject.toml": ""}
    for number in range(400):
        target = (number + 1) % 400
        files[f"src/pkg{number % 40:02d}/module_{number:03d}.py"] = \
            f"import src.pkg{target % 40:02d}.module_{target:03d}\n"
    guard = Headrace(str(_write(tmp_path / "large", files)))
    result, is_error = _server_call(guard, "visualize_dependencies", DependencyVisualizationTool(), {})
    assert is_error is False and result["granularity"] == "directory"
    assert len(_labels(result["mermaid"])) == 40
    assert len(json.dumps(result, indent=2)) < 10_000
    assert _visualize(guard, {"max_nodes": 400})["granularity"] == "file"


# ---------- dependency_report ----------

def test_dependency_report_draws_its_diagram_the_same_way(guard):
    """Mutant: dependency_report left as before"""
    whole = DependencyReportTool().execute(guard, {})
    assert whole["granularity"] == "file" and "note" not in whole
    assert whole["visualization"] == guard.get_dependency_report()["visualization"]
    assert whole["visualization"] == _visualize(guard, {"title": "Project dependencies"})["mermaid"]
    report = DependencyReportTool().execute(guard, {"path": "pkg_a/x", "max_nodes": 3})
    assert report["granularity"] == "directory"
    assert report["visualization"] == \
        _visualize(guard, {"path": "pkg_a/x", "max_nodes": 3, "title": "Project dependencies"})["mermaid"]
    # pkg_a/x has no directory under it (rework RS2: the note names a narrower path only when one exists)
    assert report["note"].endswith("no directory under pkg_a/x holds a file, so raise max_nodes for the file diagram")
    assert DependencyReportTool().execute(guard, {"max_nodes": 3})["note"].endswith(
        "call dependency_report with path set to one of these directories, or raise max_nodes")
    # The rest of the report stays that of the project
    for key in ("summary", "cycles", "cycle_visualization", "warnings"):
        assert report[key] == whole[key], key
    assert list(report) == ["summary", "visualization", "granularity", "note", "cycle_visualization", "cycles",
                            "warnings", "warnings_count"]  # (warnings_count: line N of design K6)


# ---------- the arguments ----------

@pytest.mark.parametrize("name, tool", [("visualize_dependencies", DependencyVisualizationTool()),
                                        ("dependency_report", DependencyReportTool())])
@pytest.mark.parametrize("args, error", [
    ({"max_nodes": 0}, "invalid arguments: argument max_nodes must not be less than 1"),
    ({"max_nodes": -3}, "invalid arguments: argument max_nodes must not be less than 1"),
    ({"max_nodes": "9"}, "invalid arguments: argument max_nodes should be an integer, got a string"),
    ({"path": 3}, "invalid arguments: argument path should be a string, got an integer"),
    ({"path": "../elsewhere"}, "path is outside the project directory: ../elsewhere"),
    ({"path": "/usr/lib"}, "path is outside the project directory: /usr/lib"),
])
def test_bad_arguments_are_the_usual_errors(guard, name, tool, args, error):
    """Mutant: the minimum of max_nodes taken out of the schema"""
    result, is_error = _server_call(guard, name, tool, args)
    assert is_error is True and result == {"error": error}
    assert tool.execute(guard, args) == result


@pytest.mark.parametrize("name, tool", [("visualize_dependencies", DependencyVisualizationTool()),
                                        ("dependency_report", DependencyReportTool())])
@pytest.mark.parametrize("empty", ["", " "])
def test_an_empty_or_blank_path_is_the_whole_project(guard, name, tool, empty):
    """Q6 row b: an empty path, or one of blanks, is the default "." (it was refused with "path is empty")"""
    result, is_error = _server_call(guard, name, tool, {"path": empty})
    assert is_error is False and (result, is_error) == _server_call(guard, name, tool, {"path": "."})


@pytest.mark.parametrize("name", ["visualize_dependencies", "dependency_report"])
def test_the_schema_and_the_description(name):
    schema = {t.get_name(): t for t in get_all_tools()}[name].get_schema()
    properties = schema["inputSchema"]["properties"]
    assert {"path", "max_nodes"} <= set(properties)
    assert properties["max_nodes"]["default"] == 150 and properties["max_nodes"]["minimum"] == 1
    description = schema["description"]
    assert "max_nodes" in description and "per directory" in description and "path" in description
