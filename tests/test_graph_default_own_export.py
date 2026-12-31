"""A reader of the external default refuses a default that resolves to Headrace's own export (review G3 of
graph-default-path, ruled 2026-11-30).

A link planted at .headrace/external-graph.json (or at the default of earlier versions while it is the one read) that
points at .headrace/graph.json lets sync_export without a path, sync auto and the post-commit hook write a file that is
then read back as the external graph. Every reading of the default without a path refuses it, with a sentence that
says why: the API (DataSync.import_graph_json, GraphJsonReader.load), the command line (sync import, sync auto with
force, visualize from graph.json) and the MCP tools that read it (sync_import, sync_auto, the three graph_json_*
tools). Nothing else changes: the writers write as before, and a path given by the caller is read as given."""
import json
import os
import sys

import pytest

from conformance.tool_calls import call
from headrace import DataSync, GraphJsonReader, Headrace
from headrace.cli import main

GOOD = {"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b", "relation": "imports"}]}
GRAPH_TOOLS = ("graph_json_visualize", "graph_json_cycles", "graph_json_edge_types")


def refused(path):
    return (f"{path} is not read as the external graph.json: it leads to .headrace/graph.json, Headrace's own export "
            "(remove the link, or give the path of the other program's graph)")


def _project(tmp_path, place, target):
    root = tmp_path / "project"
    for rel, text in {"pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "",
                      "src/app/a.py": "def run():\n    return 1\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / place).parent.mkdir(parents=True, exist_ok=True)
    (root / ".headrace").mkdir(exist_ok=True)
    try:
        os.symlink(target, root / place)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be made here")
    return root


# (the place of the link, its target as written): the new default, a link through a directory, the old default
LINKS = [(".headrace/external-graph.json", "graph.json"), (".headrace/external-graph.json", "./sub/../graph.json"),
         ("graphify-out/graph.json", "../.headrace/graph.json")]


@pytest.fixture(params=LINKS, ids=["new", "dotted", "old"])
def planted(request, tmp_path):
    place, target = request.param
    root = _project(tmp_path, place, target)
    (root / ".headrace" / "sub").mkdir()
    return root, place


def cli(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def answer_of(guard, tool, arguments):
    response, escaped = call(guard, tool, arguments)
    assert escaped is None, (tool, escaped)
    return json.loads(response["result"]["content"][0]["text"])


@pytest.mark.parametrize("exported", [False, True], ids=["before-export", "after-export"])
def test_every_reader_refuses_a_default_that_leads_to_headrace_s_own_export(planted, monkeypatch, capsys, exported):
    root, place = planted
    if exported:  # the writers write as before: the export without a path goes where it always went
        assert answer_of(Headrace(str(root)), "sync_export", {})["success"] is True
        assert DataSync.is_previous_export(root / ".headrace" / "graph.json")
    sentence = refused(place)
    scan, result = DataSync(str(root)).import_graph_json()
    assert (scan, result.success, result.message) == (None, False, sentence)
    reader = GraphJsonReader(str(root))
    assert reader.load() is False and (reader.last_error_kind, reader.last_error) == ("invalid", sentence)
    assert reader.nodes == {}
    code, out, err = cli(root, monkeypatch, capsys, "sync", "import")
    assert code == 1 and out.splitlines()[-1] == f"❌ {sentence}", out + err
    code, out, err = cli(root, monkeypatch, capsys, "visualize", "--source", "graph-json")
    assert code == 1 and out.splitlines()[0] == f"❌ {sentence}", out + err  # nothing was parsed (review, ruling 9a)
    guard = Headrace(str(root))
    answer = answer_of(guard, "sync_import", {})
    assert (answer["success"], answer["error"]) == (False, sentence), answer
    for tool in GRAPH_TOOLS:
        assert answer_of(guard, tool, {}).get("error") == sentence, tool


def test_sync_auto_reports_the_refusal_and_still_exports(planted, monkeypatch, capsys):
    """The export the link leads to is written first (sync_export without a path; a link that leads nowhere is a file
    that does not exist, which auto does not read, as before); then auto reads the default and refuses it"""
    root, place = planted
    sentence = refused(place)
    assert answer_of(Headrace(str(root)), "sync_export", {})["success"] is True
    forced = DataSync(str(root)).auto(Headrace(str(root)).scan_project(), force=True)
    assert forced.success and forced.details.get("external_error") == sentence, forced
    assert forced.message == f"{sentence}; exported to .headrace/graph.json"
    answer = answer_of(Headrace(str(root)), "sync_auto", {"force": True})
    assert answer.get("external_error") == sentence, answer
    code, out, err = cli(root, monkeypatch, capsys, "sync", "auto", "--force")
    assert code == 0 and sentence in out, out + err


def test_a_path_given_by_the_caller_is_read_as_given(planted):
    """Nothing else changes: the caller who names Headrace's own export reads it"""
    root, _ = planted
    assert answer_of(Headrace(str(root)), "sync_export", {})["success"] is True
    for given in (".headrace/graph.json", ".headrace/external-graph.json"):
        if not os.path.lexists(root / given):
            continue
        scan, result = DataSync(str(root)).import_graph_json(given)
        assert result.success, result
        assert GraphJsonReader(str(root)).load(given) is True
        answer = answer_of(Headrace(str(root)), "sync_import", {"graph_json_path": given})
        assert answer["success"] is True, answer


@pytest.mark.parametrize("target", ["theirs.json", "../data/g.json"])
def test_a_default_that_leads_elsewhere_is_read_as_before(tmp_path, target):
    root = _project(tmp_path, ".headrace/external-graph.json", target)
    destination = (root / ".headrace" / target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(GOOD), encoding="utf-8")
    scan, result = DataSync(str(root)).import_graph_json()
    assert result.success and result.nodes_synced == 2, result
    reader = GraphJsonReader(str(root))
    assert reader.load() is True and sorted(reader.nodes) == ["a", "b"]
    assert answer_of(Headrace(str(root)), "sync_import", {})["success"] is True


def test_a_hard_link_to_headrace_s_own_export_is_refused(tmp_path):
    """A hard link at the default is the export itself: the file's identity decides where both exist (ruling 9b)"""
    root = _project(tmp_path, ".headrace/unused", "x")
    assert answer_of(Headrace(str(root)), "sync_export", {})["success"] is True
    try:
        os.link(root / ".headrace" / "graph.json", root / ".headrace" / "external-graph.json")
    except OSError:
        pytest.skip("hard links cannot be made here")
    sentence = refused(".headrace/external-graph.json")
    scan, result = DataSync(str(root)).import_graph_json()
    assert (result.success, result.message) == (False, sentence)
    reader = GraphJsonReader(str(root))
    assert reader.load() is False and reader.last_error == sentence and reader.refusal == sentence
    (root / "bad.json").write_text("{", encoding="utf-8")
    assert reader.load("bad.json") is False and reader.refusal is None  # each load says its own reason
    assert answer_of(Headrace(str(root)), "sync_import", {})["error"] == sentence


def test_a_place_that_does_not_exist_is_compared_by_its_resolved_path_as_written(tmp_path):
    """Where one side does not exist, the resolved paths are compared as they are (no case folding): another spelling
    of case is another file on a case-sensitive volume, and on a case-insensitive one it becomes the export itself
    once written, which the identity then catches (ruling 9c)"""
    from headrace.graph_json import own_export_refusal
    root = tmp_path.resolve()
    (root / ".headrace").mkdir()
    assert own_export_refusal(root, root / ".headrace" / "GRAPH.json", "x") is None
    assert own_export_refusal(root, root / ".headrace" / "graph.json", "x") == refused("x")
