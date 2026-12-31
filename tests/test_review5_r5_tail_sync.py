"""Review round 5, r5-tail B-4 / B-5: guard.sync("export") matches the CLI and MCP; sync_auto passes
external_error through.

B-4: guard.sync("export") used to call auto_sync, which read the external graph and wrote the sync
marker; CLI sync export and MCP sync_export had already moved to SyncManager.export (export only).
"""
import json
import os

import pytest

from headrace.guard import Headrace
from headrace.sync import SyncManager
from headrace.tools.sync_tools import SyncAutoTool


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("from . import b\n\ndef f():\n    return 1\n", encoding="utf-8")
    (root / "pkg" / "b.py").write_text("def g():\n    return 2\n", encoding="utf-8")
    return root


def _break_external(project):
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "external-graph.json").write_text("{broken", encoding="utf-8")


def test_guard_sync_export_only_exports(project):
    _break_external(project)
    guard = Headrace(str(project))
    marker = SyncManager(str(project)).sync.marker_path
    result = guard.sync("export")
    assert result["success"] is True, result
    assert set(result) >= {"success", "message", "nodes_synced", "edges_synced"}
    assert result["nodes_synced"] > 0
    data = json.loads((project / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    assert data["nodes"]
    assert not os.path.lexists(marker), "an export-only run does not write the sync marker"
    assert "external" not in result["message"] and "import" not in result["message"], result["message"]


def test_guard_sync_export_uses_manager_export(project, monkeypatch):
    calls = []
    monkeypatch.setattr(SyncManager, "auto_sync", lambda self, guard, force=False: calls.append("auto_sync"))
    original = SyncManager.export

    def spy(self, guard, output_path=None):
        calls.append("export")
        return original(self, guard, output_path)

    monkeypatch.setattr(SyncManager, "export", spy)
    assert Headrace(str(project)).sync("export")["success"] is True
    assert calls == ["export"]


def test_guard_sync_export_failure_is_reported(project):
    """When the default export location holds a foreign file, overwriting is refused and guard.sync reports the failure as is"""
    (project / ".headrace").mkdir()
    foreign = project / ".headrace" / "graph.json"
    foreign.write_text('{"mine": true}', encoding="utf-8")
    result = Headrace(str(project)).sync("export")
    assert result["success"] is False
    assert foreign.read_text(encoding="utf-8") == '{"mine": true}'


def test_guard_sync_status_is_unchanged(project):
    status = Headrace(str(project)).sync("status")
    assert set(status) >= {"graph_json_exists", "sync_marker_exists", "needs_sync"}
    assert not (project / ".headrace").exists()


# -- B-5: MCP sync_auto reports a failure to read the external graph in the structured field external_error --

def test_sync_auto_success_carries_external_error(project):
    _break_external(project)
    result = SyncAutoTool().execute(Headrace(str(project)), {"force": True})
    assert result["success"] is True
    assert result["external_error"]
    assert "external" not in result and "note" not in result


def test_sync_auto_failure_still_carries_external_error(project):
    """When the export fails too, the result is an error, but the external-graph failure reason is still given in the structured field"""
    _break_external(project)
    (project / ".headrace" / "graph.json").write_text('{"mine": true}', encoding="utf-8")
    result = SyncAutoTool().execute(Headrace(str(project)), {"force": True})
    assert result["success"] is False and result["error"]
    assert result["external_error"]


def test_sync_auto_without_external_problem_has_no_external_error(project):
    result = SyncAutoTool().execute(Headrace(str(project)), {})
    assert result["success"] is True
    assert "external_error" not in result
