"""The format number of the exported graph.json (rulings F1 and F4 of brief r0-graph): the export writes
"format": GRAPH_JSON_FORMAT beside generator and version; the reader reads a file of Headrace's generator with no format
or a format from 1 up to its own as today (cycle marks honoured), and a file of Headrace's generator with a newer format,
or one that is no positive whole number, as a file of any other tool (every link counts), with a note in every answer
built from it. A file of another generator is read as before, whatever format it carries."""
import json
from pathlib import Path


from headrace import Headrace
from headrace import graph_json, sync_graph
from headrace.graph_json_format import GRAPH_JSON_FORMAT
from headrace.sync import SyncManager

PYTHON = {"pkg/__init__.py": "", "pkg/a.py": "import pkg.b\n\n\ndef run_a():\n    return 1\n",
          "pkg/b.py": "from pkg.a import run_a\n"}


def _project(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _export(root: Path) -> dict:
    assert SyncManager(str(root)).export(Headrace(str(_project(root, PYTHON)), language="python")).success
    return json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def test_the_format_number_is_one():
    assert GRAPH_JSON_FORMAT == 1


def test_the_export_writes_the_format_beside_generator_and_version(tmp_path):
    from headrace._version import __version__
    graph = _export(tmp_path)["graph"]
    assert graph == {"generator": "headrace", "version": __version__, "format": GRAPH_JSON_FORMAT}
    assert list(graph) == ["generator", "version", "format"]


def test_writer_and_reader_share_the_one_constant():
    assert sync_graph.GRAPH_JSON_FORMAT is GRAPH_JSON_FORMAT
    assert graph_json.GRAPH_JSON_FORMAT is GRAPH_JSON_FORMAT
