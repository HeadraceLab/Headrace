"""The reader samples of graph.json (rulings F6 and F7 (b) of brief r0-graph): each file of
docs/graph-json/samples/reader/ reads, through the reader the tools use (GraphJsonReader and
GraphJsonVisualizer.detect_cycles, and DataSync.import_graph_json for sync_import and sync_auto), as index.json says:
the number of nodes and of links, the cycles, and whether a format note is due."""
import json
from pathlib import Path

import pytest

from headrace import DataSync, GraphJsonReader, GraphJsonVisualizer
from headrace.graph_json_format import GRAPH_JSON_FORMAT

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / "docs" / "graph-json" / "samples" / "reader"
INDEX = json.loads((READER / "index.json").read_text(encoding="utf-8"))
ENTRIES = {entry["file"]: entry for entry in INDEX["files"]}
FORMS = {"edges-key.json", "byte-order-mark.json", "non-finite-number.json", "type-for-relation.json",
         "unknown-attributes.json", "headrace-newer-format.json"}


def test_the_index_names_every_file_of_the_directory_once():
    assert len(ENTRIES) == len(INDEX["files"])
    assert sorted(ENTRIES) == sorted(path.name for path in READER.glob("*.json") if path.name != "index.json")
    assert FORMS <= set(ENTRIES)


def test_the_index_states_the_readers_format():
    assert INDEX["reader_format"] == GRAPH_JSON_FORMAT


@pytest.mark.parametrize("name", sorted(ENTRIES))
def test_the_reader_reports_what_the_index_says(name):
    entry = ENTRIES[name]
    reader = GraphJsonReader(str(READER))
    assert reader.load(str(READER / name)), reader.last_error
    stats = reader.get_statistics()
    assert (stats["total_nodes"], stats["total_edges"]) == (entry["nodes"], entry["links"])
    assert GraphJsonVisualizer(reader).detect_cycles() == entry["cycles"]
    assert (reader.format_note is not None) == entry["format_note"]


@pytest.mark.parametrize("name", sorted(ENTRIES))
def test_sync_import_reports_the_same_size_and_note(name):
    entry = ENTRIES[name]
    _, result = DataSync(str(READER)).import_graph_json(name)
    assert result.success, result.message
    assert (result.details["summary"]["nodes"], result.details["summary"]["edges"]) == (entry["nodes"], entry["links"])
    assert ("format_note" in result.details) == entry["format_note"]


def test_the_byte_order_mark_and_the_non_finite_numbers_are_really_there():
    assert (READER / "byte-order-mark.json").read_bytes().startswith(b"\xef\xbb\xbf")
    text = (READER / "non-finite-number.json").read_text(encoding="utf-8")
    assert all(word in text for word in ("NaN", "Infinity", "-Infinity"))
