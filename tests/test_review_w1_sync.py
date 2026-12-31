"""W1-7 to W1-11: export target constraints, export vs. auto-sync semantics, graph.json import parsing, self-ignoring generated files, paths in messages."""
import json
import os
import shutil
import stat
import subprocess
import time

import pytest

from headrace import Headrace, __version__
from headrace.cli import cmd_sync, create_parser
from headrace.enforcement import EnforcementLayer
from headrace.sync import DataSync, SyncManager
from headrace.tools.sync_tools import SyncAutoTool, SyncExportTool, SyncImportTool

HAS_GIT = shutil.which("git") is not None
HEADRACE_GITIGNORE_LINES = {"graph.json", ".sync_marker", "cache/"}

# Nodes in the style of another graph tool: file node labels are file names, functions "f()", methods ".render()", classes without parentheses
OTHER_TOOL_GRAPH = {
    "directed": False,
    "nodes": [
        {"id": "a_py", "label": "a.py", "file_type": "code", "source_file": "pkg/a.py"},
        {"id": "a_f", "label": "f()", "file_type": "code", "source_file": "pkg/a.py"},
        {"id": "cls", "label": "Widget", "file_type": "code", "source_file": "pkg/a.py"},
        {"id": "m", "label": ".render()", "file_type": "code", "source_file": "pkg/a.py"},
        {"id": "b_py", "label": "pkg/b.py", "file_type": "code", "source_file": "pkg/b.py"},
        {"id": "doc", "label": "README", "file_type": "document", "source_file": "README.md"},
        {"id": "os", "label": "os"},
    ],
    "links": [
        {"source": "a_py", "target": "a_f", "relation": "contains"},
        {"source": "a_py", "target": "b_py", "relation": "imports_from"},
        {"source": "os", "target": "a_py", "relation": "imports"},
        {"source": "a_py", "target": "os", "relation": "imports"},
    ],
}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _umask():
    old = os.umask(0)
    os.umask(old)
    return old


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("def f():\n    pass\n", encoding="utf-8")
    return root


def _external_newer_than_marker(project, graph=OTHER_TOOL_GRAPH):
    marker = project / ".headrace" / ".sync_marker"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("old", encoding="utf-8")
    os.utime(marker, (time.time() - 100, time.time() - 100))
    external = _write(project / ".headrace" / "external-graph.json", graph)
    return external, marker


def _exported_paths(project, rel=".headrace/graph.json"):
    data = json.loads((project / rel).read_text(encoding="utf-8"))
    return {n["source_file"] for n in data["nodes"] if n.get("kind") == "file"}


# ---------- W1-7: output location of MCP sync_export ----------

class TestMcpExportTarget:
    @pytest.mark.parametrize("target", [
        "pkg/a.py", ".git/HEAD", ".headrace/external-graph.json", "out/graph.json", ".headrace/enforcement.json",
        ".headrace/ENFORCEMENT.JSON", ".headrace/cache/x.json", ".headrace/cache/files/x.json",
        ".headrace/notes.txt", ".headrace/rules.yaml", ".headrace", "graph.json",
    ])
    def test_rejected(self, project, target):
        before = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}
        result = SyncExportTool().execute_tool(Headrace(str(project)), {"output_path": target})
        assert result["success"] is False and "error" in result, result
        after = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()
                 if not p.relative_to(project).as_posix().startswith(".headrace/cache")}
        assert after == {k: v for k, v in before.items() if not k.startswith(".headrace/cache")}

    def test_inside_headrace_accepted(self, project):
        result = SyncExportTool().execute_tool(Headrace(str(project)), {"output_path": ".headrace/exports/g.json"})
        assert result["success"] is True, result
        data = json.loads((project / ".headrace" / "exports" / "g.json").read_text(encoding="utf-8"))
        assert data["graph"] == {"generator": "headrace", "version": __version__, "format": 1}

    def test_refuses_to_overwrite_foreign_json(self, project):
        foreign = _write(project / ".headrace" / "notes.json", {"mine": True})
        before = foreign.read_bytes()
        result = SyncExportTool().execute_tool(Headrace(str(project)), {"output_path": ".headrace/notes.json"})
        assert result["success"] is False and "error" in result
        assert foreign.read_bytes() == before

    def test_overwrites_previous_export(self, project):
        guard = Headrace(str(project))
        args = {"output_path": ".headrace/exports/g.json"}
        assert SyncExportTool().execute_tool(guard, args)["success"] is True
        (project / "pkg" / "b.py").write_text("def g():\n    pass\n", encoding="utf-8")
        assert SyncExportTool().execute_tool(Headrace(str(project)), args)["success"] is True
        assert _exported_paths(project, ".headrace/exports/g.json") == {"pkg/a.py", "pkg/b.py"}

    def test_symlink_inside_headrace_to_source_rejected(self, project):
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / "x.json", project / "pkg" / "a.py")
        before = (project / "pkg" / "a.py").read_bytes()
        result = SyncExportTool().execute_tool(Headrace(str(project)), {"output_path": ".headrace/x.json"})
        assert result["success"] is False
        assert (project / "pkg" / "a.py").read_bytes() == before

    def test_default_target_still_works(self, project):
        result = SyncExportTool().execute_tool(Headrace(str(project)), {})
        assert result["success"] is True
        assert _exported_paths(project) == {"pkg/a.py"}

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
    def test_export_permissions_are_normal(self, project):
        SyncExportTool().execute_tool(Headrace(str(project)), {"output_path": ".headrace/exports/g.json"})
        mode = stat.S_IMODE(os.stat(project / ".headrace" / "exports" / "g.json").st_mode)
        assert mode == 0o666 & ~_umask()

    def test_python_api_export_carries_generator(self, project):
        DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/a.py"}]})
        data = json.loads((project / ".headrace" / "graph.json").read_text(encoding="utf-8"))
        assert data["graph"]["generator"] == "headrace"


# ---------- W1-8: export always exports; auto is bidirectional (reports the external graph and exports its own) ----------

class TestExportAndAutoSemantics:
    def test_manager_export_always_exports(self, project):
        _external_newer_than_marker(project)
        _write(project / ".headrace" / "graph.json", {"graph": {"generator": "headrace"}, "nodes": [], "links": []})
        result = SyncManager(str(project)).export(Headrace(str(project)))
        assert result.success, result.message
        assert _exported_paths(project) == {"pkg/a.py"}

    def test_export_does_not_mark_external_as_seen(self, project):
        _external_newer_than_marker(project)
        manager = SyncManager(str(project))
        manager.export(Headrace(str(project)))
        assert manager.get_sync_status()["needs_sync"] is True

    def test_auto_reports_external_and_exports_ours(self, project):
        _external_newer_than_marker(project)
        manager = SyncManager(str(project))
        result = manager.auto_sync(Headrace(str(project)))
        assert result.success, result.message
        assert _exported_paths(project) == {"pkg/a.py"}
        assert result.details["external"] == {"nodes": 7, "edges": 4, "files": 2, "functions": 2, "classes": 1}
        assert ".headrace/external-graph.json" in result.message
        assert result.nodes_synced > 0
        assert manager.get_sync_status()["needs_sync"] is False

    def test_auto_without_external_exports(self, project):
        result = SyncManager(str(project)).auto_sync(Headrace(str(project)))
        assert result.success
        assert _exported_paths(project) == {"pkg/a.py"}
        assert "external" not in result.details

    def test_bad_external_graph_does_not_stop_export(self, project):
        external, _ = _external_newer_than_marker(project)
        external.write_text("{broken", encoding="utf-8")
        result = SyncManager(str(project)).auto_sync(Headrace(str(project)))
        assert _exported_paths(project) == {"pkg/a.py"}
        assert ".headrace/external-graph.json" in result.message

    def test_cli_sync_export_exports_even_when_external_is_newer(self, project, capsys):
        _external_newer_than_marker(project)
        args = create_parser().parse_args(["sync", "export", "--path", str(project)])
        assert cmd_sync(args) == 0
        assert _exported_paths(project) == {"pkg/a.py"}

    def test_guard_sync_export_exports(self, project):
        _external_newer_than_marker(project)
        result = Headrace(str(project)).sync("export")
        assert result["success"] is True
        assert _exported_paths(project) == {"pkg/a.py"}

    def test_mcp_sync_auto_reports_summary(self, project):
        _external_newer_than_marker(project)
        result = SyncAutoTool().execute_tool(Headrace(str(project)), {})
        assert result["success"] is True
        assert result["external"]["files"] == 2
        assert _exported_paths(project) == {"pkg/a.py"}

    def test_mcp_sync_import_returns_summary_and_note(self, project):
        _write(project / ".headrace" / "external-graph.json", OTHER_TOOL_GRAPH)
        before = {p.relative_to(project).as_posix() for p in project.rglob("*")}
        result = SyncImportTool().execute_tool(Headrace(str(project)), {})
        assert result["success"] is True
        assert result["summary"] == {"nodes": 7, "edges": 4, "files": 2, "functions": 2, "classes": 1}
        assert "does not change" in result["note"]
        assert {p.relative_to(project).as_posix() for p in project.rglob("*")} == before, "import is read-only"


# ---------- W1-9: graph.json import parsing ----------

class TestImportParsing:
    def _import(self, project, graph):
        _write(project / "g.json", graph)
        scan, result = DataSync(str(project)).import_graph_json("g.json")
        assert result.success, result.message
        return scan

    def test_other_tool_nodes_classified(self, project):
        scan = self._import(project, OTHER_TOOL_GRAPH)
        files = {f["path"]: f for f in scan["files"]}
        assert set(files) == {"pkg/a.py", "pkg/b.py"}
        assert sorted(scan["functions"]) == ["f", "render"]
        assert scan["functions"]["f"] == {"file": "pkg/a.py", "lines": 0}
        assert scan["classes"] == {"Widget": {"file": "pkg/a.py"}}
        a = files["pkg/a.py"]
        assert sorted(a["functions"]) == ["f", "render"]
        assert a["classes"] == ["Widget"]
        assert a["top_level_functions"] == ["f"]

    def test_links_without_source_file_are_skipped(self, project):
        scan = self._import(project, OTHER_TOOL_GRAPH)
        assert scan["imports"] == {"pkg/a.py": ["pkg/b.py"]}
        assert "os" not in {f["path"] for f in scan["files"]}

    def test_integer_ids_and_missing_source_file(self, project):
        graph = {"directed": True,
                 "nodes": [{"id": 1, "label": "a.py", "file_type": "code", "source_file": "a.py"}, {"id": 2, "label": "b"}],
                 "links": [{"source": 2, "target": 1, "relation": "imports"}]}
        scan = self._import(project, graph)
        assert scan["imports"] == {}
        assert [f["path"] for f in scan["files"]] == ["a.py"]
        assert scan["functions"] == {} and scan["classes"] == {}

    def test_kind_field_takes_precedence(self, project):
        graph = {"nodes": [
            {"id": "x.py", "label": "x.py", "kind": "file", "file_type": "code", "source_file": "x.py"},
            {"id": "x.py::Thing", "label": "Thing", "kind": "class", "file_type": "code", "source_file": "x.py"},
            {"id": "x.py::make", "label": "make", "kind": "function", "file_type": "code", "source_file": "x.py"},
        ], "links": []}
        scan = self._import(project, graph)
        assert scan["classes"] == {"Thing": {"file": "x.py"}}
        assert list(scan["functions"]) == ["make"]

    @pytest.mark.parametrize("order", [("z.py", "a.py"), ("a.py", "z.py")])
    def test_function_and_class_owner_is_deterministic(self, project, order):
        graph = {"nodes": [{"id": f"{src}:run", "label": "run()", "file_type": "code", "source_file": src}
                           for src in order]
                 + [{"id": f"{src}:K", "label": "K", "file_type": "code", "source_file": src} for src in order],
                 "links": []}
        scan = self._import(project, graph)
        assert scan["functions"]["run"]["file"] == "a.py"
        assert scan["classes"]["K"]["file"] == "a.py"

    def test_round_trip_of_own_export(self, project):
        scan = {"files": [{"path": "src/a.py"}, {"path": "src/b.py"}],
                "functions": {"run": {"file": "src/a.py", "lines": 3}},
                "imports": {"src/a.py": ["src/b.py", "os"]}}
        sync = DataSync(str(project))
        sync.export_graph_json(scan)
        back, _ = sync.import_graph_json(".headrace/graph.json")
        assert {f["path"] for f in back["files"]} == {"src/a.py", "src/b.py"}
        assert back["functions"] == {"run": {"file": "src/a.py", "lines": 0}}
        assert back["imports"] == {"src/a.py": ["src/b.py", "os"]}


# ---------- W1-10: generated files stay out of git status ----------

class TestGeneratedFilesIgnored:
    def test_export_creates_headrace_gitignore(self, project):
        DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/a.py"}]})
        lines = set((project / ".headrace" / ".gitignore").read_text(encoding="utf-8").split())
        assert HEADRACE_GITIGNORE_LINES <= lines

    def test_marker_creates_headrace_gitignore(self, project):
        _write(project / ".headrace" / "external-graph.json", OTHER_TOOL_GRAPH)
        assert DataSync(str(project)).sync_bidirectional(None).success
        assert (project / ".headrace" / ".gitignore").is_file()

    def test_user_gitignore_never_modified(self, project):
        user = project / ".headrace" / ".gitignore"
        user.parent.mkdir()
        user.write_text("# my own\n", encoding="utf-8")
        DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/a.py"}]})
        assert user.read_text(encoding="utf-8") == "# my own\n"

    def test_symlinked_gitignore_not_followed(self, project, tmp_path):
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / ".gitignore", tmp_path / "planted")
        DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/a.py"}]})
        assert not (tmp_path / "planted").exists()

    @pytest.mark.skipif(not HAS_GIT, reason="requires git")
    def test_git_status_stays_clean(self, project):
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(["git", "init", "-q", str(project)], check=True, env=env)
        _write(project / ".headrace" / "external-graph.json", OTHER_TOOL_GRAPH)
        guard = Headrace(str(project))
        SyncManager(str(project)).auto_sync(guard)
        SyncManager(str(project)).export(guard)
        assert (project / ".headrace" / "graph.json").is_file()
        assert (project / ".headrace" / ".sync_marker").is_file()
        status = subprocess.run(["git", "-C", str(project), "status", "--porcelain", "--untracked-files=all"],
                                capture_output=True, text=True, check=True, env=env).stdout
        assert [line for line in status.splitlines() if ".headrace" in line] == [], status


# ---------- W1-11: no absolute paths in messages ----------

class TestRelativeMessages:
    def test_export_message(self, project):
        result = DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/a.py"}]})
        assert str(project) not in result.message
        assert ".headrace/graph.json" in result.message

    def test_import_missing_message(self, project):
        _, result = DataSync(str(project)).import_graph_json()
        assert result.success is False
        assert str(project) not in result.message and ".headrace/external-graph.json" in result.message

    def test_mcp_export_and_import_messages(self, project):
        guard = Headrace(str(project))
        for result in (SyncExportTool().execute_tool(guard, {}),
                       SyncExportTool().execute_tool(guard, {"output_path": "pkg/a.py"}),
                       SyncImportTool().execute_tool(guard, {})):
            text = json.dumps(result, ensure_ascii=False)
            assert str(project) not in text and str(project.resolve()) not in text, text

    def test_enforcement_status_config_path_relative(self, project):
        cfg = project / ".headrace" / "enforcement.json"
        cfg.parent.mkdir()
        cfg.write_text(json.dumps({"enforcement": {"rules": []}}), encoding="utf-8")
        status = EnforcementLayer(str(project)).get_status()
        assert status["config_path"] == ".headrace/enforcement.json"
        assert status["project_path"] == str(project), "project_path identifies the guarded project and stays absolute"


@pytest.mark.parametrize("tool,key", [(SyncExportTool, "output_path"), (SyncImportTool, "graph_json_path")])
def test_non_string_path_argument_is_a_clean_error(project, tool, key):
    result = tool().execute_tool(Headrace(str(project)), {key: 123})
    assert result["success"] is False and "error" in result
