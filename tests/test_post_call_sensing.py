"""Unit tests for Headrace Post-Tool Active Sensing and Incremental Self-Healing"""

import os
import json
import time
from unittest.mock import MagicMock, patch

from headrace.guard import Headrace
from headrace.mcp_server import _handle_tool_call, _schedule_post_call_sensing


class TestHeadracePostCallSensing:
    """Active sensing and incremental self-healing after Headrace calls"""

    def test_schedule_post_call_sensing_invokes_guard(self, monkeypatch):
        """With HEADRACE_AUTO_SENSING on, the scheduler calls guard's post_call_sensing_and_sync (off by default)"""
        monkeypatch.setenv("HEADRACE_AUTO_SENSING", "true")
        mock_guard = MagicMock()
        mock_guard.post_call_sensing_and_sync.return_value = {
            "status": "synced",
            "changes_detected": True,
            "sync_result": {"success": True},
        }

        # Run synchronously
        _schedule_post_call_sensing(mock_guard, sync=True)
        mock_guard.post_call_sensing_and_sync.assert_called_once()

    def test_handle_tool_call_triggers_background_sensing(self):
        """Asynchronous self-healing is scheduled automatically after a tool runs"""
        mock_guard = MagicMock()
        mock_tool = MagicMock()
        mock_tool.execute.return_value = {"status": "ok"}
        tools_registry = {"test_tool": mock_tool}

        with patch("headrace.mcp_server._schedule_post_call_sensing") as mock_schedule:
            _handle_tool_call(1, {"name": "test_tool", "arguments": {}}, mock_guard, tools_registry)
            mock_schedule.assert_called_once_with(mock_guard)

    def test_disabled_by_env_var(self):
        """The environment variable disables self-healing sensing"""
        mock_guard = MagicMock()
        with patch.dict("os.environ", {"HEADRACE_AUTO_SENSING": "false"}):
            _schedule_post_call_sensing(mock_guard, sync=True)
            mock_guard.post_call_sensing_and_sync.assert_not_called()

    def test_incremental_ast_update_on_file_change(self, tmp_path):
        """After a source file changes, active sensing incrementally refreshes project_map (functions, classes, imports, files)"""
        src_file = tmp_path / "mod_a.py"
        src_file.write_text(
            "def foo():\n    pass\n\nclass ClassA:\n    pass\n",
            encoding="utf-8"
        )

        guard = Headrace(str(tmp_path), language="python")
        init_map = guard.scan_project()

        assert "foo" in init_map["functions"]
        assert "ClassA" in init_map["classes"]
        assert "bar" not in init_map["functions"]

        # Modify the file: add a bar function and import sys
        time.sleep(0.05)
        src_file.write_text(
            "import sys\n\ndef foo():\n    pass\n\ndef bar():\n    return 42\n\nclass ClassA:\n    pass\n",
            encoding="utf-8"
        )

        # Trigger self-healing sensing
        res = guard.post_call_sensing_and_sync()
        assert res["changes_detected"] is True
        assert res["status"] == "synced"

        # Verify project_map has been refreshed incrementally
        current_map = guard.project_map
        assert "bar" in current_map["functions"]
        assert "sys" in current_map["imports"]["mod_a.py"]

    def test_incremental_cleanup_on_file_deletion(self, tmp_path):
        """After a source file is deleted, self-healing sensing cleans up orphaned nodes and the function dictionary"""
        f1 = tmp_path / "keep.py"
        f1.write_text("def keep_func():\n    pass\n", encoding="utf-8")
        f2 = tmp_path / "to_delete.py"
        f2.write_text("def del_func():\n    pass\n\nclass DelClass:\n    pass\n", encoding="utf-8")

        guard = Headrace(str(tmp_path), language="python")
        init_map = guard.scan_project()

        assert "del_func" in init_map["functions"]
        assert "DelClass" in init_map["classes"]

        # Delete f2
        os.remove(f2)

        # Trigger self-healing sensing
        res = guard.post_call_sensing_and_sync()
        assert res["changes_detected"] is True

        # Verify project_map no longer has del_func and DelClass
        current_map = guard.project_map
        assert "del_func" not in current_map["functions"]
        assert "DelClass" not in current_map["classes"]
        assert "keep_func" in current_map["functions"]
        paths = [f["path"] for f in current_map["files"]]
        assert "to_delete.py" not in paths
        assert "keep.py" in paths

    def test_external_graph_json_mtime_triggers_sync(self, tmp_path):
        """An external update to .headrace/external-graph.json triggers automatic bidirectional sync"""
        external_dir = tmp_path / ".headrace"
        external_dir.mkdir(parents=True, exist_ok=True)
        graph_json = external_dir / "external-graph.json"

        graph_data = {
            "nodes": [
                {"id": "node_1", "label": "node_1", "file_type": "code", "source_file": "node_1.py"}
            ],
            "links": []
        }
        graph_json.write_text(json.dumps(graph_data), encoding="utf-8")

        # Mark the sync point
        marker = tmp_path / ".headrace" / ".sync_marker"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("synced", encoding="utf-8")

        # Simulate an external tool updating graph.json
        future_time = time.time() + 10
        os.utime(graph_json, (future_time, future_time))

        guard = Headrace(str(tmp_path), language="python")
        res = guard.post_call_sensing_and_sync()

        assert res["sync_result"] is not None
        assert res["sync_result"]["success"] is True
        assert res["status"] == "synced"

    def test_sensing_noop_when_no_changes(self, tmp_path):
        """When the project has no changes, active sensing returns noop quickly"""
        f = tmp_path / "stable.py"
        f.write_text("def stable():\n    pass\n", encoding="utf-8")

        guard = Headrace(str(tmp_path), language="python")
        guard.scan_project()

        guard.post_call_sensing_and_sync()

        res = guard.post_call_sensing_and_sync()
        assert res["changes_detected"] is False
        assert res["status"] == "noop"
