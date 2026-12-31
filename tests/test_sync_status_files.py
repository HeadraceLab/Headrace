"""headrace sync status and the MCP sync_status name the files they report on, and report on both graph.json files: the
one this tool exports (.headrace/graph.json, written by sync export, sync_export and the post-commit hook) and the
external one sync import reads (.headrace/external-graph.json), so an agent that calls sync_export and then sync_status no
longer reads graph_json_exists false without a path (end-to-end campaign 1, P-006). The existing keys stay as they
were.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys

from headrace import Headrace, cli
from headrace.sync import SyncManager

import _changelog

EXISTING_KEYS = ["graph_json_exists", "sync_marker_exists", "needs_sync", "graph_json_time", "sync_time"]
NEW_KEYS = ["graph_json_path", "exported_graph_json_exists", "exported_graph_json_time", "exported_graph_json_path",
            "sync_marker_path"]


def _project(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    return root


def test_the_status_names_both_files_and_keeps_the_existing_keys(tmp_path):
    """get_sync_status (and Headrace.sync("status")) keeps graph_json_exists and graph_json_time for the external file
    and adds its path, the exported file's existence, time and path, and the marker's path. Mutant: the exported
    file's keys left out"""
    root = _project(tmp_path)
    status = SyncManager(str(root)).get_sync_status()
    assert set(EXISTING_KEYS) <= set(status) and set(NEW_KEYS) <= set(status)
    assert status["graph_json_path"] == ".headrace/external-graph.json"
    assert status["exported_graph_json_path"] == ".headrace/graph.json"
    assert status["sync_marker_path"] == ".headrace/.sync_marker"
    assert status["exported_graph_json_exists"] is False and status["exported_graph_json_time"] == 0.0
    assert Headrace(str(root)).sync("status") == status


def test_after_an_export_the_exported_file_exists(tmp_path):
    """After the export, the exported file exists and has a time, while the external one still does not. Mutant: the
    exported keys read from the external path"""
    root = _project(tmp_path)
    manager = SyncManager(str(root))
    assert manager.export(Headrace(str(root))).success
    status = manager.get_sync_status()
    assert status["exported_graph_json_exists"] is True and status["exported_graph_json_time"] > 0
    assert status["graph_json_exists"] is False and status["graph_json_time"] == 0.0


def test_sync_export_then_sync_status_through_the_mcp_tools(tmp_path):
    """The MCP path of P-006: sync_export, then sync_status gives the existing five keys first, in their order, then
    the paths and the exported file. Mutant: the tool returning the five keys only (as before)"""
    from headrace.tools.sync_tools import SyncExportTool, SyncStatusTool
    root = _project(tmp_path)
    guard = Headrace(str(root))
    assert SyncExportTool().execute(guard, {})["success"] is True
    status = SyncStatusTool().execute(guard, {})
    assert list(status) == EXISTING_KEYS + NEW_KEYS
    assert status["exported_graph_json_exists"] is True and status["exported_graph_json_path"] == ".headrace/graph.json"
    assert status["graph_json_exists"] is False and status["graph_json_path"] == ".headrace/external-graph.json"
    json.dumps(status)


def test_the_cli_names_each_file(tmp_path, monkeypatch, capsys):
    """headrace sync status after headrace sync export: one line per file, each naming its path. Mutant: the earlier
    "graph.json: does not exist" line, without the path"""
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "sync", "export"])
    assert cli.main() == 0
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["headrace", "sync", "status"])
    assert cli.main() == 0
    assert capsys.readouterr().out.splitlines() == [
        "Exported graph.json: .headrace/graph.json exists",
        "External graph.json: .headrace/external-graph.json does not exist",
        "Sync marker: .headrace/.sync_marker does not exist",
        "Needs sync: no",
    ]


def test_the_documents_name_both_files():
    """The GUIDE's tool rows and graph.json section, docs/API.md and the CHANGELOG describe the status of both files
    by path, with the CLI lines as the code prints them. Mutant: the earlier "Status of graph.json and the sync
    marker" row kept"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    cli_source = (root / "src" / "headrace" / "cli.py").read_text(encoding="utf-8")
    assert "| `sync_status` | Status of graph.json and the sync marker |" not in readme
    assert "| `sync_status` | Status of the exported `.headrace/graph.json` (`exported_graph_json_exists`, " \
           "`exported_graph_json_time`, `exported_graph_json_path`), the external `.headrace/external-graph.json` " \
           "(`graph_json_exists`, `graph_json_time`, `graph_json_path`), and the sync marker (`sync_marker_exists`, " \
           "`sync_time`, `sync_marker_path`), and `needs_sync`, whether the external graph.json is newer than the " \
           "last sync, with `path_note`" in readme
    assert "`sync_status` reports, each by its path, whether the exported `.headrace/graph.json`, the external " \
           "`.headrace/external-graph.json`, and the sync marker `.headrace/.sync_marker` exist" in readme
    assert "`headrace sync status` prints one line per file, such as `Exported graph.json: .headrace/graph.json exists` " \
           "and `External graph.json: .headrace/external-graph.json does not exist`, then `Needs sync: no`" in readme
    assert '("Exported graph.json", "exported_graph_json"), ("External graph.json", "graph_json")' in cli_source
    assert "`exported_graph_json_exists`, `exported_graph_json_time`, and `exported_graph_json_path` (the graph.json " \
           "this tool exports, `.headrace/graph.json`)" in api
    unreleased = _changelog.since("internal 0.1.1")
    assert "- `headrace sync status` and the MCP tool `sync_status` name the file each line or key reports on" \
        in unreleased
