"""Path confinement: paths for writes and for MCP tool path arguments must stay inside the project directory (symbolic links resolved).

safe_write enforces this at the Python API level; export, import, graph.json and check_file enforce it at the MCP tool level,
because MCP callers are the guarded AI agents, whereas callers of the Python API / CLI are the developers themselves.
"""
import sys
import json

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer
from headrace.tools.enforcement_tools import SafeWriteTool
from headrace.tools.sync_tools import SyncExportTool
from headrace.tools.visualization_tools import GraphJsonVisualizationTool
from headrace.utils import PathOutsideProject, resolve_in_project


@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    return proj


class TestResolveInProject:
    def test_relative_inside(self, project):
        assert resolve_in_project(project, "a/b.py") == (project / "a" / "b.py").resolve()

    def test_absolute_inside(self, project):
        assert resolve_in_project(project, str(project / "x.py")) == (project / "x.py").resolve()

    @pytest.mark.parametrize("bad", ["../x.py", "a/../../x.py", "/etc/passwd"])
    def test_outside_rejected(self, project, bad):
        with pytest.raises(PathOutsideProject):
            resolve_in_project(project, bad)

    @pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
    def test_symlink_escape_rejected(self, project, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (project / "link").symlink_to(outside, target_is_directory=True)
        with pytest.raises(PathOutsideProject):
            resolve_in_project(project, "link/evil.py")

    @pytest.mark.parametrize("bad", ["", None])
    def test_empty_rejected(self, project, bad):
        with pytest.raises(PathOutsideProject):
            resolve_in_project(project, bad)


class TestSafeWrite:
    @pytest.mark.parametrize("target", ["../escape.py", "{outside}/abs.py", "sub/../../escape.py"])
    @pytest.mark.parametrize("force", [False, True])
    def test_rejects_paths_outside_project(self, project, target, force):
        target = target.format(outside=project.parent)
        result = EnforcementLayer(str(project)).safe_write(target, "x = 1\n", force=force)
        assert result["success"] is False
        assert result["action"] == "rejected"
        assert not (project.parent / "escape.py").exists()
        assert not (project.parent / "abs.py").exists()

    @pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
    def test_rejects_symlink_escape(self, project, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (project / "link").symlink_to(outside, target_is_directory=True)
        result = EnforcementLayer(str(project)).safe_write("link/evil.py", "x = 1\n")
        assert result["success"] is False
        assert not (outside / "evil.py").exists()

    def test_writes_inside_project(self, project):
        code = "def good_name():\n    return 1\n"
        result = EnforcementLayer(str(project)).safe_write("pkg/good_module.py", code)
        assert result["success"] is True, result
        assert (project / "pkg" / "good_module.py").read_text(encoding="utf-8") == code

    def test_mcp_tool_has_no_force_switch(self, project):
        props = SafeWriteTool().get_schema()["inputSchema"]["properties"]
        assert "force" not in props

    def test_mcp_tool_ignores_force_argument(self, project):
        cfg = project / ".headrace" / "enforcement.json"
        cfg.parent.mkdir()
        cfg.write_text(json.dumps({"enforcement": {"rules": [
            {"name": "block_all", "description": "block everything", "check_type": "pre-write",
             "threshold": 0, "blocking": True}]}}), encoding="utf-8")
        guard = Headrace(str(project))
        result = SafeWriteTool().execute_tool(guard, {"file_path": "m.py", "content": "x = 1\n", "force": True})
        assert result["success"] is False
        assert not (project / "m.py").exists()


class TestMcpPathArguments:
    def _outside_json(self, project):
        path = project.parent / "outside.json"
        path.write_text(json.dumps({"nodes": [{"id": "n"}], "links": []}), encoding="utf-8")
        return str(path)

    def test_sync_export_output_confined(self, project):
        guard = Headrace(str(project))
        target = project.parent / "out.json"
        result = SyncExportTool().execute_tool(guard, {"output_path": str(target)})
        assert result["success"] is False
        assert not target.exists()

    # Retired in stage S3, each case replaced by a generated case of tests/test_conformance_tool_arguments.py
    # (test_every_path_argument_is_confined_in_the_same_way, which demands the exact tool error):
    # test_sync_import_path_confined by [sync_import.graph_json_path-outside, absolute]; test_graph_json_tools_confined
    # by [graph_json_visualize|graph_json_cycles|graph_json_edge_types.graph_json_path-outside, absolute];
    # test_check_file_confined by [check_file.file_path-outside, absolute] and [check_file.file_path-outside, relative]

    def test_inside_paths_still_work(self, project):
        (project / "g.json").write_text(json.dumps({"nodes": [{"id": "a"}, {"id": "b"}],
                                                    "links": [{"source": "a", "target": "b"}]}), encoding="utf-8")
        guard = Headrace(str(project))
        assert "mermaid" in GraphJsonVisualizationTool().execute_tool(guard, {"graph_json_path": "g.json"})
        # MCP export locations must be under .headrace/ (second round, W1-7)
        assert SyncExportTool().execute_tool(guard, {"output_path": ".headrace/out/graph.json"})["success"] is True
        assert (project / ".headrace" / "out" / "graph.json").is_file()
