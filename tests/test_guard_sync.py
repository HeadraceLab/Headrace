"""The graph.json sync of the Headrace class (guard_sync.py): the mixin _HeadraceSync holds the methods that docs/API.md
documents under "graph.json sync", moved out of guard.py unchanged, and Headrace keeps each of them through its bases
(self-compliance design E-rest, the Headrace section). The behaviour tests run on a project of two files; the sensing
log messages are pinned in tests/test_review8_r8_e1_terms.py."""
from headrace import Headrace, guard_sync
from test_guard_checks import assert_mixin

METHODS = ("post_call_sensing_and_sync", "sync", "enable_auto_sync", "get_sync_status")


def _guard(tmp_path):
    (tmp_path / "a.py").write_text("import b\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def test_the_mixin_holds_the_sync():
    """Planted change: get_sync_status renamed in the mixin"""
    assert_mixin(guard_sync._HeadraceSync, METHODS)


def test_the_sensing_scans_the_changed_files_and_exports_the_graph(tmp_path):
    """Planted change: the sync result's edge count left out"""
    guard = _guard(tmp_path)
    exported = {"success": True, "message": "exported to .headrace/graph.json", "nodes_synced": 2, "edges_synced": 1}
    assert guard.post_call_sensing_and_sync() == {"changes_detected": True, "files_updated_count": 2,
                                                  "sync_result": exported, "status": "synced"}
    assert (tmp_path / ".headrace" / "graph.json").is_file()
    (tmp_path / "c.py").write_text("y = 2\n", encoding="utf-8")
    assert guard.post_call_sensing_and_sync()["files_updated_count"] == 3


def test_sync_exports_or_reports_the_status(tmp_path):
    """Planted change: get_sync_status asks for an export"""
    guard = _guard(tmp_path)
    assert guard.get_sync_status() == guard.sync("status") == guard.sync("anything else")
    assert not guard.get_sync_status()["exported_graph_json_exists"]
    assert guard.sync("export") == {"success": True, "message": "exported to .headrace/graph.json", "nodes_synced": 2,
                                    "edges_synced": 1}
    assert guard.get_sync_status()["exported_graph_json_exists"]


def test_auto_sync_makes_its_manager_only_when_switched_on(tmp_path):
    guard = _guard(tmp_path)
    guard.enable_auto_sync(False)
    assert guard._auto_sync_enabled is False and guard._sync_manager is None
    guard.enable_auto_sync()
    assert guard._auto_sync_enabled is True and type(guard._sync_manager).__name__ == "SyncManager"
