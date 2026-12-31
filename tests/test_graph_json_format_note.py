"""What the reader does with the format number (ruling F4 of brief r0-graph).

A file of Headrace's generator with no format (an export of before the number) or a format from 1 up to the reader's own
is read as before, cycle marks honoured. One with a newer format, or a format that is no positive whole number, is read
as a file of any other tool (every link counts) and every answer built from it carries one sentence naming the file's
format and the highest this Headrace reads: format_note in the MCP answers and the Python API, one line on standard error
for the command line. A file of another generator is read as before, whatever format it carries; attributes the
reader does not know are ignored on the graph, on a node and on a link."""
import json
import sys
from pathlib import Path

import pytest

from headrace import DataSync, GraphJsonReader, Headrace, cli
from headrace.graph_json_format import GRAPH_JSON_FORMAT, format_note
from headrace.sync import SyncManager
from headrace.tools.sync_tools import SyncAutoTool, SyncImportTool
from headrace.tools.visualization_tools import GraphJsonCycleTool, GraphJsonEdgeTypeTool, GraphJsonVisualizationTool

from test_graph_json_cycle_marks import CASES, COCHANGE, DRIFT, _exported

EXTERNAL = ".headrace/external-graph.json"
NOT_READ = [2, GRAPH_JSON_FORMAT + 1, 0, -1, 1.5, "1", True, False, None, [1], {"n": 1}]
READ = [1, 1.0]


def _write(root: Path, data: dict, rel: str = EXTERNAL) -> str:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(json.dumps(data), encoding="utf-8")
    return rel


def _rust(root: Path, **graph):
    """The Rust project whose one ancestor edge is marked: [] with the marks honoured, one cycle without"""
    guard, data = _exported(root, *CASES["rust-ancestor"][:2])
    data["graph"].update(graph)
    return guard, data


def _cli(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    cli.main()
    return capsys.readouterr()


@pytest.mark.parametrize("value", NOT_READ)
def test_a_format_the_reader_does_not_read_gets_a_note_naming_both_numbers(value):
    note = format_note({"generator": "headrace", "format": value}, "headrace")
    shown = {list: "an array", dict: "an object"}.get(type(value)) or json.dumps(value)
    assert note is not None and note.startswith(f"graph.json format {shown} is not one this Headrace reads ")
    assert f"the highest it reads is {GRAPH_JSON_FORMAT}" in note and "\n" not in note


@pytest.mark.parametrize("graph", [{"generator": "headrace"}, *({"generator": "headrace", "format": v} for v in READ),
                                   {"generator": "other", "format": 99}, {"format": 99}, None, [], "headrace"])
def test_no_note_for_a_format_it_reads_no_format_or_another_generator(graph):
    assert format_note(graph, "headrace") is None


def test_only_whole_numbers_up_to_its_own_are_read_once_the_number_is_raised(monkeypatch):
    from headrace import graph_json_format
    monkeypatch.setattr(graph_json_format, "GRAPH_JSON_FORMAT", 2)
    assert [graph_json_format.readable_format(v) for v in (1, 2, 2.0, 1.5, 3, float("nan"), float("inf"))] == [
        True, True, True, False, False, False, False]


def test_the_shown_format_is_short_and_one_line():
    note = format_note({"generator": "headrace", "format": "x\n" * 100}, "headrace")
    assert "\n" not in note and len(note) < 300


@pytest.mark.parametrize("value", READ + ["absent"])
def test_a_format_it_reads_keeps_the_marks(tmp_path, value):
    guard, data = _rust(tmp_path)
    if value == "absent":
        data["graph"].pop("format")
    else:
        data["graph"]["format"] = value
    answer = GraphJsonCycleTool().execute_tool(guard, {"graph_json_path": _write(tmp_path, data)})
    assert answer["cycles"] == [] and "format_note" not in answer


@pytest.mark.parametrize("value", NOT_READ)
def test_a_format_it_does_not_read_counts_every_link_and_says_so(tmp_path, value):
    guard, data = _rust(tmp_path, format=value)
    answer = GraphJsonCycleTool().execute_tool(guard, {"graph_json_path": _write(tmp_path, data)})
    assert answer["cycles"] == [[DRIFT, COCHANGE]]
    assert answer["format_note"] == format_note(data["graph"], "headrace")


def test_another_generator_reads_as_before_whatever_its_format(tmp_path):
    guard, data = _rust(tmp_path, generator="other", format=GRAPH_JSON_FORMAT + 1)
    answer = GraphJsonCycleTool().execute_tool(guard, {"graph_json_path": _write(tmp_path, data)})
    assert answer["cycles"] == [[DRIFT, COCHANGE]] and "format_note" not in answer


def test_every_mcp_tool_that_reads_the_file_carries_the_note(tmp_path):
    guard, data = _rust(tmp_path, format=GRAPH_JSON_FORMAT + 1)
    args = {"graph_json_path": _write(tmp_path, data)}
    note = format_note(data["graph"], "headrace")
    for tool in (GraphJsonCycleTool(), GraphJsonVisualizationTool(), GraphJsonEdgeTypeTool(), SyncImportTool()):
        assert tool.execute_tool(guard, args)["format_note"] == note, tool.get_tool_name()
    assert SyncAutoTool().execute_tool(guard, {"force": True})["format_note"] == note
    data["graph"]["format"] = GRAPH_JSON_FORMAT
    _write(tmp_path, data)
    for tool in (GraphJsonCycleTool(), GraphJsonVisualizationTool(), GraphJsonEdgeTypeTool(), SyncImportTool()):
        assert "format_note" not in tool.execute_tool(guard, args), tool.get_tool_name()
    assert "format_note" not in SyncAutoTool().execute_tool(guard, {"force": True})


def test_sync_auto_carries_no_note_when_it_does_not_read_the_external_file(tmp_path):
    guard, data = _rust(tmp_path, format=GRAPH_JSON_FORMAT + 1)
    _write(tmp_path, data)
    SyncAutoTool().execute_tool(guard, {"force": True})
    answer = SyncAutoTool().execute_tool(guard, {})
    assert "external" not in answer and "format_note" not in answer


def test_the_python_api_carries_the_note(tmp_path):
    guard, data = _rust(tmp_path, format=GRAPH_JSON_FORMAT + 1)
    _write(tmp_path, data)
    note = format_note(data["graph"], "headrace")
    reader = GraphJsonReader(str(tmp_path))
    assert reader.load() and reader.format_note == note
    _, result = DataSync(str(tmp_path)).import_graph_json()
    assert result.details["format_note"] == note
    assert Headrace(str(tmp_path)).post_call_sensing_and_sync()["sync_result"]["format_note"] == note
    assert SyncManager(str(tmp_path)).auto_sync(guard, force=True).details["format_note"] == note
    data["graph"]["format"] = GRAPH_JSON_FORMAT
    _write(tmp_path, data)
    assert reader.load() and reader.format_note is None
    assert "format_note" not in DataSync(str(tmp_path)).import_graph_json()[1].details
    assert "format_note" not in SyncManager(str(tmp_path)).auto_sync(guard, force=True).details


@pytest.mark.parametrize("argv", [("visualize", "{root}", "--source", "graph-json", "--type", "cycles"),
                                  ("visualize", "{root}", "--type", "edge-types"),
                                  ("sync", "import", "--path", "{root}"),
                                  ("sync", "auto", "--path", "{root}", "--force")])
def test_the_command_line_prints_the_note_on_standard_error(tmp_path, monkeypatch, capsys, argv):
    _, data = _rust(tmp_path, format=GRAPH_JSON_FORMAT + 1)
    _write(tmp_path, data)
    argv = [arg.format(root=tmp_path) for arg in argv]
    captured = _cli(monkeypatch, capsys, *argv)
    assert captured.err.splitlines() == [f"warning: {format_note(data['graph'], 'headrace')}"]
    assert "graph.json format" not in captured.out
    data["graph"]["format"] = GRAPH_JSON_FORMAT
    _write(tmp_path, data)
    assert _cli(monkeypatch, capsys, *argv).err == ""


def _unknown(data: dict) -> dict:
    """data with an attribute the reader does not know on the graph, on each node and on each link"""
    data = json.loads(json.dumps(data))
    data["graph"]["later"] = {"x": [1]}
    for item in data["nodes"] + data["links"]:
        item["later"] = "value"
    return data


def _readings(guard: Headrace, root: Path, data: dict) -> list:
    args = {"graph_json_path": _write(root, data)}
    return [GraphJsonCycleTool().execute_tool(guard, args), GraphJsonVisualizationTool().execute_tool(guard, args),
            GraphJsonEdgeTypeTool().execute_tool(guard, args), SyncImportTool().execute_tool(guard, args)["summary"]]


@pytest.mark.parametrize("case", sorted(CASES))
def test_attributes_the_reader_does_not_know_are_ignored(tmp_path, case):
    guard, data = _exported(tmp_path, *CASES[case][:2])
    assert _readings(guard, tmp_path, _unknown(data)) == _readings(guard, tmp_path, data)


# The five tools that read a graph.json answer with format_note: their MCP descriptions and their rows in the GUIDE's
# tool list say so, as they say their other fields (review of the R0 batch, finding F-L1)
READING_TOOLS = (GraphJsonCycleTool, GraphJsonVisualizationTool, GraphJsonEdgeTypeTool, SyncImportTool, SyncAutoTool)
NOTE_PHRASE = "format_note when the file is Headrace's in a format this Headrace does not read"


@pytest.mark.parametrize("tool", READING_TOOLS, ids=lambda tool: tool().get_tool_name())
def test_the_description_and_the_readme_row_name_format_note(tool):
    assert NOTE_PHRASE in tool().get_tool_schema()["description"]
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    row = next(line for line in readme.splitlines() if line.startswith(f"| `{tool().get_tool_name()}` |"))
    assert NOTE_PHRASE.replace("format_note", "`format_note`") in row, row
