"""The default path of earlier versions, graphify-out/graph.json, is read until the next tag while the new default
.headrace/external-graph.json does not exist (the designer's answer 1.2 of 2026-11-29; the lead's rulings on milestone 0
of graph-default-path): only the old file exists, it is read with the line that says where to move it; both exist,
the new one is read and the old one named as not read; only the new one or neither, no line. Only a reading without a
path says it: the command line with "info: " on standard error, the MCP answers and the Python API as path_note. The
old path is named in one constant of the source, the one Deprecated entry of the CHANGELOG and these tests, and
sync_export refuses to write Headrace's own export where the external file is read from.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import _changelog
from headrace import DataSync, GraphJsonReader, Headrace, cli
from headrace.tools.sync_tools import SyncAutoTool, SyncExportTool, SyncImportTool, SyncStatusTool
from headrace.tools.visualization_tools import GraphJsonCycleTool, GraphJsonEdgeTypeTool, GraphJsonVisualizationTool

NEW, OLD = ".headrace/external-graph.json", "graphify-out/graph.json"
MOVE = f"{OLD} is read until the next tag; move the file to {NEW}"
NOT_READ = f"{OLD} is not read: {NEW} is used"
ROOT = Path(__file__).resolve().parents[1]
OTHER_TOOL = re.compile("graphify", re.IGNORECASE)


def _graph(cycle: bool) -> dict:
    links = [{"source": "a.py", "target": "b.py", "relation": "imports"}]
    if cycle:
        links.append({"source": "b.py", "target": "a.py", "relation": "imports"})
    return {"directed": True, "multigraph": False, "graph": {}, "nodes": [{"id": "a.py"}, {"id": "b.py"}],
            "links": links}


def _project(tmp_path: Path, old: bool, new: bool) -> Path:
    """A project holding the old file (a graph with one cycle), the new one (a graph without), both or neither"""
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    for rel, present, cycle in ((OLD, old, True), (NEW, new, False)):
        if present:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(json.dumps(_graph(cycle)), encoding="utf-8")
    return root


STATES = [(True, False, OLD, MOVE), (True, True, NEW, NOT_READ), (False, True, NEW, None), (False, False, NEW, None)]


@pytest.mark.parametrize("old,new,read,note", STATES)
def test_the_python_api_reads_by_the_three_states(tmp_path, old, new, read, note):
    """GraphJsonReader.load() and DataSync.import_graph_json() read the old file only while the new one does not
    exist, with the path note. Mutant: the old file read whenever it exists"""
    root = _project(tmp_path, old, new)
    reader = GraphJsonReader(str(root))
    assert reader.load() is (old or new)
    assert reader.path_note == note
    if old or new:
        assert len(reader.edges) == (2 if read == OLD else 1)
    _, result = DataSync(str(root)).import_graph_json()
    assert result.message.startswith(f"read {read}:" if (old or new) else f"file does not exist: {read}")
    assert result.details.get("path_note") == note


@pytest.mark.parametrize("old,new,read,note", STATES)
def test_the_mcp_tools_carry_path_note(tmp_path, old, new, read, note):
    """sync_import, sync_status, sync_auto and the three graph_json_* tools carry path_note without a path, and their
    paths follow the file read. Mutant: path_note left out of sync_status"""
    root = _project(tmp_path, old, new)
    guard = Headrace(str(root))
    answers = [tool().execute_tool(guard, {}) for tool in
               (SyncImportTool, SyncStatusTool, GraphJsonCycleTool, GraphJsonVisualizationTool, GraphJsonEdgeTypeTool)]
    answers.append(SyncAutoTool().execute_tool(guard, {"force": True}))
    for answer in answers:
        assert answer.get("path_note") == note, answer
    status = answers[1]
    assert status["graph_json_path"] == read and status["graph_json_exists"] is (old or new)
    assert status["needs_sync"] is (old or new)
    if old or new:
        assert answers[2]["total_cycles"] == (1 if read == OLD else 0)
    else:
        assert answers[2]["path"] == read


def test_a_given_path_carries_no_note(tmp_path):
    """With graph_json_path given (even the old path itself), no answer carries path_note. Mutant: the note set
    whatever path is given"""
    root = _project(tmp_path, True, False)
    guard = Headrace(str(root))
    for tool in (SyncImportTool, GraphJsonCycleTool, GraphJsonVisualizationTool, GraphJsonEdgeTypeTool):
        assert "path_note" not in tool().execute_tool(guard, {"graph_json_path": OLD}), tool.__name__
    reader = GraphJsonReader(str(root))
    assert reader.load(OLD) and reader.path_note is None


def test_a_failed_reading_of_the_old_file_carries_the_note(tmp_path):
    """An old file that cannot be parsed fails, and the failure still says where to move it. Mutant: the note added
    to successful answers only"""
    root = _project(tmp_path, True, False)
    (root / OLD).write_text("{", encoding="utf-8")
    guard = Headrace(str(root))
    assert SyncImportTool().execute_tool(guard, {})["path_note"] == MOVE
    assert GraphJsonCycleTool().execute_tool(guard, {})["path_note"] == MOVE


def test_the_background_sync_carries_the_note(tmp_path):
    """The post-call sync reports the note with its result. Mutant: guard_sync leaving the note out"""
    root = _project(tmp_path, True, False)
    assert Headrace(str(root)).post_call_sensing_and_sync()["sync_result"]["path_note"] == MOVE


def _cli(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    cli.main()
    return capsys.readouterr()


@pytest.mark.parametrize("argv", [("sync", "import", "--path", "{root}"), ("sync", "status", "--path", "{root}"),
                                  ("sync", "auto", "--path", "{root}", "--force"),
                                  ("visualize", "{root}", "--source", "graph-json", "--type", "cycles"),
                                  ("visualize", "{root}", "--type", "edge-types")])
@pytest.mark.parametrize("old,new,read,note", STATES)
def test_the_command_line_prints_the_line_on_standard_error(tmp_path, monkeypatch, capsys, argv, old, new, read,
                                                            note):
    """Each command that reads the default prints the note on standard error as "info: <line>", and nothing else
    there. Mutant: sync status printing no line"""
    root = _project(tmp_path, old, new)
    captured = _cli(monkeypatch, capsys, *[arg.format(root=root) for arg in argv])
    assert captured.err.splitlines() == ([f"info: {note}"] if note else [])
    assert MOVE not in captured.out and NOT_READ not in captured.out


def test_the_command_line_with_a_path_prints_no_line(tmp_path, monkeypatch, capsys):
    """visualize --graph-json given: no line. Mutant: the note printed whatever path is given"""
    root = _project(tmp_path, True, False)
    captured = _cli(monkeypatch, capsys, "visualize", str(root), "--source", "graph-json", "--graph-json", OLD,
                    "--type", "cycles")
    assert captured.err == ""


@pytest.mark.parametrize("value", [NEW, ".HEADRACE/External-Graph.json", "./.headrace/../.headrace/external-graph.json"])
def test_sync_export_refuses_the_place_the_external_file_is_read_from(tmp_path, value):
    """Headrace's own export never lands where the external file is read from: the refusal says why and names
    .headrace/graph.json; nothing is written. Mutant: the rule's case of the external default removed"""
    root = _project(tmp_path, False, False)
    answer = SyncExportTool().execute_tool(Headrace(str(root)), {"output_path": value})
    assert answer["success"] is False
    assert answer["error"].startswith("cannot export to the place the external graph.json is read from: ")
    assert answer["error"].endswith(" (Headrace's own export goes to .headrace/graph.json)")
    assert answer["error"].casefold().count(NEW) == 1
    assert not (root / NEW).exists()


def test_sync_export_refuses_a_link_to_the_external_place(tmp_path):
    """A link under .headrace/ that resolves to the external default is refused as the default is, compared after the
    link is resolved. Mutant: the rule comparing the path as written"""
    root = _project(tmp_path, False, False)
    (root / ".headrace").mkdir()
    try:
        (root / ".headrace" / "alias.json").symlink_to(root / NEW)
    except (OSError, NotImplementedError):
        pytest.skip("no symbolic links here")
    answer = SyncExportTool().execute_tool(Headrace(str(root)), {"output_path": ".headrace/alias.json"})
    assert answer["success"] is False and "is read from" in answer["error"]


def _naming_lines():
    """(relative path, stripped line) of every line naming the other tool in the program and its documents: every file
    git tracks or would track (git ls-files, hidden files included: .mcp.json, .pre-commit-hooks.yaml, ...) outside
    tests/ (review F3)"""
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            capture_output=True)
    if listed.returncode != 0:
        pytest.skip("not a git working tree")
    found = []
    for rel in sorted(set(os.fsdecode(name) for name in listed.stdout.split(b"\0") if name)):
        if rel.startswith("tests/") or not (ROOT / rel).is_file():
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found += [(rel, line.strip()) for line in text.splitlines() if OTHER_TOOL.search(line)]
    return found


def test_the_old_path_is_named_only_in_the_allowed_places():
    """The constant of the source, the repository's own .gitignore (kept while the old path is read) and the one
    Deprecated entry of the CHANGELOG under [Unreleased]; nothing else. In the outputs, the old path comes only from
    that constant: in the two lines, in the messages of a reading of the old file (its refusal by the system among
    them, review F1) and in sync_status's graph_json_path while it is the file read. Mutants: the old path written back
    into README.md, and into .pre-commit-hooks.yaml (a hidden tracked file)"""
    found = _naming_lines()
    places = [rel for rel, _ in found]
    assert sorted(places) == [".gitignore", "docs/CHANGELOG.md", "src/headrace/graph_json.py"], found
    assert dict(found)["src/headrace/graph_json.py"] == 'OLD_GRAPH_JSON = Path("graphify-out") / "graph.json"'
    assert dict(found)[".gitignore"] == "graphify-out/"
    deprecated = _changelog.subsection("internal 0.1.3", "Deprecated")
    assert dict(found)["docs/CHANGELOG.md"] in deprecated
    assert MOVE in dict(found)["docs/CHANGELOG.md"] and NOT_READ in dict(found)["docs/CHANGELOG.md"]
