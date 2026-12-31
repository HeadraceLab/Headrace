"""A hard link at the external graph's default place (item 4 of stream tail-5, from the second look at followups-1130,
ruled: say it in docs/GRAPH_JSON.md, build nothing): the readers compare by the identity of the file, and an export
written anew replaces the file, so a hard link made to Headrace's own export is refused until the next export and is
then a file of its own, read as the external graph. The test holds the sentence and the fact it states."""
import os
from pathlib import Path

import pytest

from headrace import DataSync, Headrace

DOC = Path(__file__).resolve().parent.parent / "docs" / "GRAPH_JSON.md"
SENTENCE = ("The readers compare by the identity of the file: a hard link at the default place is refused while it is "
            "Headrace's own export, and once the export is written anew (each export replaces the file) it is a file of "
            "its own and is read as the external graph, a copy of the earlier export.")


def test_the_document_says_it():
    assert SENTENCE in " ".join(DOC.read_text(encoding="utf-8").split())


def test_a_hard_link_is_refused_until_the_export_is_written_anew(tmp_path):
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    assert DataSync(str(root)).export_graph_json(Headrace(str(root)).scan_project()).success
    try:
        os.link(root / ".headrace" / "graph.json", root / ".headrace" / "external-graph.json")
    except OSError:
        pytest.skip("hard links cannot be made here")
    assert DataSync(str(root)).import_graph_json()[1].success is False
    assert DataSync(str(root)).export_graph_json(Headrace(str(root)).scan_project()).success
    assert not os.path.samefile(root / ".headrace" / "graph.json", root / ".headrace" / "external-graph.json")
    assert DataSync(str(root)).import_graph_json()[1].success is True
