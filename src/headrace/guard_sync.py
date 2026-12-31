"""
Guard sync - the graph.json sync of the Headrace class: the post-call change sensing and self-healing, the sync
export and status, and automatic sync (docs/API.md, "graph.json sync")

The methods are those of Headrace (guard.py), which lists _HeadraceSync among its bases; they are moved here unchanged,
and every attribute they read is set in Headrace.__init__.
"""

from typing import Dict

from .sync import SyncManager


class _HeadraceSync:
    """The graph.json sync of Headrace (docs/API.md, "graph.json sync"): a mixin of guard.Headrace"""

    def post_call_sensing_and_sync(self) -> Dict:
        """Post-call change sensing and incremental self-healing:
        1. Check whether source files changed or were deleted, and if so trigger an incremental AST refresh;
        2. Check whether the external graph.json is newer than the last sync, and sync graph.json when needed;
        3. Return the self-healing diagnostics.
        """
        changes_detected = False
        files_updated_count = 0
        sync_result = None

        # 1. Sense source file changes incrementally
        try:
            if hasattr(self._scanner, 'has_changes') and self._scanner.has_changes():
                updated_map = self.scan_incremental()
                changes_detected = True
                files_updated_count = len(updated_map.get("files", []))
                # The background refresh records a snapshot too; one within the same minute replaces the last
                self._record_trend(updated_map, merge_same_minute=True)
        except Exception as e:
            from .utils import write_log
            write_log(f"incremental scan change detection failed: {e}", "warning")

        # 2. Sense whether graph.json needs syncing
        try:
            if self._sync_manager is None:
                self._sync_manager = SyncManager(str(self.project_path))
            
            # When the external graph.json is newer than .sync_marker, or local source files have changed
            if self._sync_manager._needs_sync() or changes_detected:
                sync_res = self._sync_manager.auto_sync(self, force=False)
                sync_result = {
                    "success": sync_res.success,
                    "message": sync_res.message,
                    "nodes_synced": sync_res.nodes_synced,
                    "edges_synced": sync_res.edges_synced,
                }
                for key in ("format_note", "path_note"):
                    if key in sync_res.details:
                        sync_result[key] = sync_res.details[key]
        except Exception as e:
            from .utils import write_log
            write_log(f"graph.json sync detection failed: {e}", "warning")

        is_healed = changes_detected or (sync_result is not None and sync_result.get("success"))
        return {
            "changes_detected": changes_detected,
            "files_updated_count": files_updated_count,
            "sync_result": sync_result,
            "status": "synced" if is_healed else "noop",
        }

    def sync(self, action: str = "status", force: bool = False) -> Dict:
        """With action "export", scan and then export .headrace/graph.json (consistent with CLI sync export and MCP
        sync_export: no external graph is read and no sync marker is written; force does not affect the export); any
        other value returns the sync status."""
        if self._sync_manager is None:
            self._sync_manager = SyncManager(str(self.project_path))
        if action == "export":
            result = self._sync_manager.export(self)
            return {"success": result.success, "message": result.message, "nodes_synced": result.nodes_synced, "edges_synced": result.edges_synced}
        return self._sync_manager.get_sync_status()

    def enable_auto_sync(self, enabled: bool = True):
        self._auto_sync_enabled = enabled
        if enabled and self._sync_manager is None:
            self._sync_manager = SyncManager(str(self.project_path))

    # Backward-compatible aliases
    def get_sync_status(self) -> Dict:
        return self.sync("status")
