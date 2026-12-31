"""
Sync Tools - data synchronization

MCP tools that export scan results to, and import them from, a node-link graph.json.
"""

import os
from typing import Dict, Any
from .scan_tools import with_not_read_notes
from ..guard import Headrace
from ..graph_json import RefusedDefault, default_in_project, graph_place
from ..sync import (IMPORT_NOTE, DataSync, SyncManager, default_graph_json, format_details, own_export_refusal,
                    refuse_foreign_message)
from ..unsearchable import PRESENT
from .argument_resolver import (Arguments, ProjectFile, Unusable, failed as _failed, input_schema, refusal,
                                takes_arguments)
from .base import MCPTool


def graph_json_target(guard: Headrace, arguments: Arguments):
    """(the graph.json a tool reads, {"path_note": ...} or {}): graph_json_path as given, else the default by the
    project (graph_json.default_graph_json) with its path_note, both confined by the row; a default that resolves to
    Headrace's own export is refused (graph_json.own_export_refusal). A default with nothing to read there, or one that
    cannot be told (graph_json.graph_place), is ProjectFile(None, <the default>): the tool's reader reads it without a
    path, by the one function the command line reads it with (IT-3 round 3, H-b), never as a path a person gave"""
    if arguments.given("graph_json_path"):
        return arguments["graph_json_path"], {}
    default, note = default_graph_json(guard.project_path)
    noted = {"path_note": note} if note else {}
    if graph_place(guard.project_path, default) != PRESENT:
        return ProjectFile(None, default.as_posix()), noted
    try:
        try:  # the one judge of every graph road, the one reader's look (the lead's ruling 5 of w74)
            found = ProjectFile(default_in_project(guard.project_path, default), default.as_posix())
        except RefusedDefault as refused:
            raise Unusable(refusal(arguments.tool, str(refused)))
        sentence = own_export_refusal(guard.project_path, found.absolute, default.as_posix())  # review G3
        if sentence:
            raise Unusable(refusal(arguments.tool, sentence))
        return found, noted
    except Unusable as unusable:  # refused (outside the project, say): the note comes with it (review F2)
        unusable.answer.update(noted)
        raise


def _path_note(details: Dict) -> Dict:
    """The path_note of a failed reading without a path (graph_json.default_graph_json) as a dict to merge"""
    return {key: details[key] for key in ("path_note",) if key in details}


class SyncExportTool(MCPTool):
    """Exports graph.json."""
    
    def get_tool_name(self) -> str:
        return "sync_export"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Exports the scan results as a node-link graph.json, written to .headrace/graph.json by default "
                           "or to another .json file under .headrace/; refuses to overwrite an existing target that "
                           "this tool did not export (including symlinks)",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # Confined to the project and to an export location under .headrace/ by its row
        target = arguments["output_path"]
        output_path = target.relative if target is not None else None
        if target is not None and os.path.lexists(target.absolute) and not DataSync.is_previous_export(target.absolute):
            return _failed(refuse_foreign_message(output_path))
        # Without output_path, DataSync applies the same checks to the default location (the CLI and the
        # background auto-sync go through there too)
        
        result = SyncManager(str(guard.project_path)).export(guard, output_path or None)
        if not result.success:
            return _failed(result.message)
        # the graph exported is built from the scan's map: the notes, as the other results give them (w73 ruling 4)
        return with_not_read_notes(guard, {
            "success": True,
            "message": result.message,
            "nodes_synced": result.nodes_synced,
            "edges_synced": result.edges_synced,
        })


class SyncImportTool(MCPTool):
    """Imports graph.json."""
    
    def get_tool_name(self) -> str:
        return "sync_import"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Reads a node-link graph.json (default .headrace/external-graph.json) and reports its size; "
                           "read-only, does not change this tool's analysis results; the answer carries "
                           "format_note when the file is Headrace's in a format this Headrace does not read",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        target, noted = graph_json_target(guard, arguments)
        
        manager = SyncManager(str(guard.project_path))
        scan_result, result = manager.sync.import_graph_json(None if target.absolute is None else str(target.absolute))
        if not result.success:
            return _failed(result.message, has_data=False, **noted)
        
        output = {
            "success": True,
            "message": result.message,
            "nodes_synced": result.nodes_synced,
            "edges_synced": result.edges_synced,
            "has_data": scan_result is not None,
            "summary": result.details["summary"],
            "note": IMPORT_NOTE,
        }
        output.update({**format_details(result.details), **noted})
        return output


class SyncStatusTool(MCPTool):
    """Reports the sync status."""
    
    def get_tool_name(self) -> str:
        return "sync_status"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Shows the graph.json sync status: whether the exported .headrace/graph.json, the external "
                           ".headrace/external-graph.json and the sync marker exist, with their paths and times",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        manager = SyncManager(str(guard.project_path))
        status = manager.get_sync_status()
        
        # The keys of earlier versions first; graph_json_* is the external graph.json, exported_graph_json_* the
        # file sync_export writes, each with its project-relative path
        keys = ("graph_json_exists", "sync_marker_exists", "needs_sync", "graph_json_time", "sync_time",
                "graph_json_path", "exported_graph_json_exists", "exported_graph_json_time", "exported_graph_json_path",
                "sync_marker_path")
        return {key: status[key] for key in keys + ("path_note", "graph_json_error", "exported_graph_json_error")
                if key in status}


class SyncAutoTool(MCPTool):
    """Syncs automatically."""
    
    def get_tool_name(self) -> str:
        return "sync_auto"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Exports the latest scan results to .headrace/graph.json; when the external graph.json "
                           "has been updated, also reads it and reports its size (read-only, does not change this "
                           "tool's analysis results); the answer carries format_note when the file is Headrace's "
                           "in a format this Headrace does not read",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        force = arguments["force"] is True
        
        manager = SyncManager(str(guard.project_path))
        result = manager.auto_sync(guard, force=force)
        # The external graph's size (when it was read) or the reason reading it failed, both returned as
        # structured fields
        external = {key: result.details[key] for key in ("external", "external_error") if key in result.details}
        if not result.success:
            return _failed(result.message, **external, **_path_note(result.details))
        
        output = {
            "success": True,
            "message": result.message,
            "nodes_synced": result.nodes_synced,
            "edges_synced": result.edges_synced,
        }
        output.update(external)
        if "external" in external:
            output["note"] = IMPORT_NOTE
        output.update(format_details(result.details))
        return with_not_read_notes(guard, output)  # the graph synced is built from the scan's map (w73 ruling 4)


def get_sync_tools() -> list:
    """Return all sync tools."""
    return [
        SyncExportTool(),
        SyncImportTool(),
        SyncStatusTool(),
        SyncAutoTool(),
    ]
