"""A given graph_json_path whose presence cannot be told stays confined (the review of is-it-there-readers, M7 and L7;
the lead's round 3, item 1): the argument's resolution hands on the state's sentence, never the unresolved path, so
no reader opens a file the resolution did not confine, even when the state changes between two looks; and no answer
tells the state of a directory outside the project: a path that leads outside is refused as main refuses it."""
import json
import os
import sys

import pytest

from conformance.entry_calls import tool
from headrace.tools import argument_resolver

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

TOOLS = ("sync_import", "graph_json_cycles", "graph_json_visualize", "graph_json_edge_types")
SECRET = {"nodes": [{"id": "SECRET-NODE"}], "links": []}


@pytest.fixture
def layout(tmp_path):
    """the reviewer's layout (laterprobe.py): a project with links that lead outside, and a directory outside at
    mode 0, a link outside that leads nowhere and a loop outside"""
    root, outside = tmp_path / "p", tmp_path / "outside"
    for place in (root / "pkg", root / "inner", outside / "locked", outside / "open"):
        place.mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for place in (outside / "locked", outside / "open", root / "inner"):
        (place / "g.json").write_text(json.dumps(SECRET), encoding="utf-8")
    os.symlink("nowhere", outside / "dead")
    os.symlink("loop", outside / "loop")
    os.symlink(outside, root / "out")
    os.symlink("../outside-nowhere", root / "deadout")
    os.chmod(outside / "locked", 0)
    yield root
    os.chmod(outside / "locked", 0o755)


# The answers of main (af4bfbdf) for the forms that lead outside: no state of a directory outside is told
OUTSIDE = {"out/locked/g.json": "path is outside the project directory: out/locked/g.json",
           "out/dead/g.json": "path is outside the project directory: out/dead/g.json",
           "out/loop/g.json": "path cannot be resolved: out/loop/g.json (symlink loop)",
           "deadout/g.json": "path is outside the project directory: deadout/g.json"}


@pytest.mark.parametrize("name", TOOLS)
@pytest.mark.parametrize("path", sorted(OUTSIDE))
def test_a_path_that_leads_outside_is_refused_as_on_main(layout, name, path):
    answer = tool(layout, name, {"graph_json_path": path})
    assert answer["error"] == OUTSIDE[path], answer
    assert "SECRET-NODE" not in json.dumps(answer)


@pytest.mark.parametrize("name", TOOLS)
def test_the_state_s_sentence_is_handed_on_and_no_reader_opens_the_path(layout, name, monkeypatch):
    """Two looks: the resolution's look says cannot tell, a second look would tell (the reviewer's race). The tool
    answers the resolution's sentence and reads nothing"""
    said = "graph.json cannot be read: inner/g.json (as if the directory were locked at this moment)"
    monkeypatch.setattr(argument_resolver, "untold_refusal", lambda project, path: said)
    answer = tool(layout, name, {"graph_json_path": "inner/g.json"})
    assert answer.get("error") == said and answer.get("success") is not True, answer
    assert "SECRET-NODE" not in json.dumps(answer) and "1 node" not in json.dumps(answer), answer
