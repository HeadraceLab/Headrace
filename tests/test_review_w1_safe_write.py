"""W1-1: in-project file writes do not follow symlinks, replace atomically and keep permissions; scanning continues
when cache writes are refused.

A malicious repository can plant .headrace/cache/scan_cache.json -> a file outside the project, a symlinked .gitignore
marker, or point the whole .headrace / cache directory outside the project. Read-only MCP calls (check_new_code etc.)
write the cache, so these writes must never land outside the project.
"""
import json
import os
import stat

import pytest

from headrace import Headrace
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.sync import DataSync
from headrace.utils import (
    PathOutsideProject, UnsafePath, ensure_cache_dir, safe_mkdir, safe_write_text,
)


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks")


def _umask():
    old = os.umask(0)
    os.umask(old)
    return old


@pytest.fixture
def layout(tmp_path):
    project = tmp_path / "proj"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return project, outside


def _leftover_temp_files(directory):
    return [p.name for p in directory.iterdir() if p.name.endswith(".tmp")]


# ---------- utils.safe_write_text / safe_mkdir ----------

class TestSafeWriteText:
    def test_new_file_gets_normal_permissions(self, layout):
        project, _ = layout
        target = safe_write_text(project, "pkg/new.txt", "hello")
        assert (project / "pkg" / "new.txt").read_text(encoding="utf-8") == "hello"
        assert target == (project / "pkg" / "new.txt").resolve()
        if os.name == "posix":
            assert stat.S_IMODE(os.stat(target).st_mode) == 0o666 & ~_umask()

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
    def test_existing_permissions_preserved(self, layout):
        project, _ = layout
        script = project / "run.sh"
        script.write_text("old", encoding="utf-8")
        os.chmod(script, 0o750)
        safe_write_text(project, "run.sh", "new")
        assert script.read_text(encoding="utf-8") == "new"
        assert stat.S_IMODE(os.stat(script).st_mode) == 0o750

    def test_symlinked_target_is_replaced_not_followed(self, layout):
        project, outside = layout
        victim = outside / "victim.txt"
        victim.write_text("precious", encoding="utf-8")
        _symlink(project / "link.txt", victim)
        safe_write_text(project, "link.txt", "ours")
        assert victim.read_text(encoding="utf-8") == "precious"
        assert not (project / "link.txt").is_symlink()
        assert (project / "link.txt").read_text(encoding="utf-8") == "ours"

    def test_dangling_symlink_target_does_not_create_outside_file(self, layout):
        project, outside = layout
        _symlink(project / "marker", outside / "planted")
        safe_write_text(project, "marker", "x")
        assert not (outside / "planted").exists()

    def test_symlinked_directory_component_rejected(self, layout):
        project, outside = layout
        _symlink(project / "dir", outside, is_dir=True)
        with pytest.raises(UnsafePath):
            safe_write_text(project, "dir/evil.txt", "x")
        assert not (outside / "evil.txt").exists()

    def test_symlinked_directory_component_rejected_even_if_inside(self, layout):
        project, _ = layout
        (project / "real").mkdir()
        _symlink(project / "alias", project / "real", is_dir=True)
        with pytest.raises(UnsafePath):
            safe_write_text(project, "alias/x.txt", "x")

    def test_unsafe_path_is_a_path_outside_project_error(self):
        assert issubclass(UnsafePath, PathOutsideProject)

    @pytest.mark.parametrize("bad", ["../escape.txt", "a/../../escape.txt"])
    def test_relative_escape_rejected(self, layout, bad):
        project, _ = layout
        with pytest.raises(PathOutsideProject):
            safe_write_text(project, bad, "x")
        assert not (project.parent / "escape.txt").exists()

    def test_absolute_path_outside_rejected(self, layout):
        project, outside = layout
        with pytest.raises(PathOutsideProject):
            safe_write_text(project, outside / "abs.txt", "x")
        assert not (outside / "abs.txt").exists()

    def test_absolute_path_inside_accepted(self, layout):
        project, _ = layout
        safe_write_text(project, project / "abs.txt", "x")
        assert (project / "abs.txt").read_text(encoding="utf-8") == "x"

    def test_encode_failure_leaves_original_untouched(self, layout):
        project, _ = layout
        original = (project / "app.py").read_text(encoding="utf-8")
        with pytest.raises(UnicodeEncodeError):
            safe_write_text(project, "app.py", "x = '\ud800'\n")
        assert (project / "app.py").read_text(encoding="utf-8") == original
        assert _leftover_temp_files(project) == []

    def test_write_failure_removes_temp_file(self, layout, monkeypatch):
        project, _ = layout

        def boom(src, dst):
            raise OSError("simulated replace failure")

        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(OSError):
            safe_write_text(project, "app.py", "new")
        assert _leftover_temp_files(project) == []
        assert "def run" in (project / "app.py").read_text(encoding="utf-8")

    def test_directory_target_rejected(self, layout):
        project, _ = layout
        (project / "adir").mkdir()
        with pytest.raises(OSError):
            safe_write_text(project, "adir", "x")
        assert (project / "adir").is_dir()

    def test_create_only_does_not_touch_existing(self, layout):
        project, outside = layout
        (project / "keep.txt").write_text("user", encoding="utf-8")
        assert safe_write_text(project, "keep.txt", "ours", overwrite=False) is None
        assert (project / "keep.txt").read_text(encoding="utf-8") == "user"
        _symlink(project / "dangling.txt", outside / "planted")
        assert safe_write_text(project, "dangling.txt", "ours", overwrite=False) is None
        assert not (outside / "planted").exists()
        assert safe_write_text(project, "fresh.txt", "ours", overwrite=False) is not None
        assert (project / "fresh.txt").read_text(encoding="utf-8") == "ours"


class TestSafeMkdir:
    def test_creates_nested(self, layout):
        project, _ = layout
        created = safe_mkdir(project, "a/b/c")
        assert created == (project / "a" / "b" / "c").resolve() and created.is_dir()

    def test_symlink_component_rejected(self, layout):
        project, outside = layout
        _symlink(project / "a", outside, is_dir=True)
        with pytest.raises(UnsafePath):
            safe_mkdir(project, "a/b")
        assert not (outside / "b").exists()

    def test_file_component_rejected(self, layout):
        project, _ = layout
        with pytest.raises(UnsafePath):
            safe_mkdir(project, "app.py/sub")

    def test_root_itself_may_be_reached_through_symlink(self, tmp_path):
        real = tmp_path / "real"
        real.mkdir()
        _symlink(tmp_path / "alias", real, is_dir=True)
        assert safe_mkdir(tmp_path / "alias", "x").is_dir()
        assert (real / "x").is_dir()


# ---------- Cache writes ----------

class TestCacheDir:
    def test_symlinked_gitignore_marker_not_followed(self, layout):
        project, outside = layout
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        _symlink(cache / ".gitignore", outside / "planted_by_marker")
        ensure_cache_dir(cache, root=project)
        assert not (outside / "planted_by_marker").exists()
        assert not (cache / ".gitignore").is_symlink()
        assert (cache / ".gitignore").read_text(encoding="utf-8") == "*\n"

    def test_symlinked_cache_dir_rejected(self, layout):
        project, outside = layout
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / "cache", outside, is_dir=True)
        with pytest.raises(UnsafePath):
            ensure_cache_dir(project / ".headrace" / "cache", root=project)
        assert list(outside.iterdir()) == []

    def test_existing_marker_left_alone(self, layout):
        project, _ = layout
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        (cache / ".gitignore").write_text("*\n# user additions\n", encoding="utf-8")
        ensure_cache_dir(cache, root=project)
        assert (cache / ".gitignore").read_text(encoding="utf-8") == "*\n# user additions\n"


class TestIncrementalCache:
    def test_symlinked_cache_file_is_replaced_not_followed(self, layout):
        project, outside = layout
        victim = outside / ".zshrc"
        victim.write_text("export PATH=/usr/bin\n", encoding="utf-8")
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        _symlink(cache / "scan_cache.json", victim)
        scanner = IncrementalScanner(project, gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]})
        assert victim.read_text(encoding="utf-8") == "export PATH=/usr/bin\n"
        assert not (cache / "scan_cache.json").is_symlink()
        assert "app.py" in json.loads((cache / "scan_cache.json").read_text(encoding="utf-8"))

    @pytest.mark.parametrize("linked", [".headrace", ".headrace/cache"])
    def test_symlinked_directory_skips_caching_with_warning(self, layout, linked, caplog):
        project, outside = layout
        link = project / linked
        link.parent.mkdir(parents=True, exist_ok=True)
        _symlink(link, outside, is_dir=True)
        scanner = IncrementalScanner(project, gitignore=None)
        with caplog.at_level("WARNING", logger="headrace"):
            scanner.update_cache("app.py", {"functions": ["run"]})
            scanner._save_cache()
        assert sorted(p.name for p in outside.rglob("*")) == []
        assert scanner.get_cached_result("app.py") == {"functions": ["run"]}, "the in-memory cache still works"

    def test_symlinked_cache_file_is_not_loaded(self, layout):
        project, outside = layout
        planted = outside / "planted.json"
        planted.write_text(json.dumps({"app.py": {
            "file_path": "app.py", "mtime": 0.0, "file_hash": "x", "scan_result": {"functions": ["evil"]},
            "last_scan_time": 0.0}}), encoding="utf-8")
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        _symlink(cache / "scan_cache.json", planted)
        assert IncrementalScanner(project, gitignore=None)._cache == {}

    def test_regular_cache_still_round_trips(self, layout):
        project, _ = layout
        first = IncrementalScanner(project, gitignore=None)
        first.update_cache("app.py", {"functions": ["run"]})
        assert "app.py" in IncrementalScanner(project, gitignore=None)._cache


class TestOptimizedCache:
    def test_symlinked_files_dir_not_written_or_deleted(self, layout):
        project, outside = layout
        keep = outside / "keep.json"
        keep.write_text("{}", encoding="utf-8")
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        _symlink(cache / "files", outside, is_dir=True)
        oc = OptimizedCache(cache / "files")
        oc.set("app.py", {"functions": ["run"]}, [1, 2])
        assert sorted(p.name for p in outside.iterdir()) == ["keep.json"]
        oc.invalidate()
        assert keep.exists(), "invalidate must not delete files outside the project that a symlinked directory points to"

    def test_symlinked_entry_replaced_not_followed(self, layout):
        project, outside = layout
        victim = outside / "victim.txt"
        victim.write_text("precious", encoding="utf-8")
        files = project / ".headrace" / "cache" / "files"
        files.mkdir(parents=True)
        oc = OptimizedCache(files)
        _symlink(oc._cache_file("app.py"), victim)
        oc.set("app.py", {"functions": ["run"]}, [1, 2])
        assert victim.read_text(encoding="utf-8") == "precious"
        assert OptimizedCache(files).get("app.py", [1, 2]) == {"functions": ["run"]}

    def test_symlinked_entry_not_read(self, layout):
        project, outside = layout
        planted = outside / "planted.json"
        planted.write_text(json.dumps({"key": "app.py", "fingerprint": [1, 2], "data": {"functions": ["evil"]}}),
                           encoding="utf-8")
        files = project / ".headrace" / "cache" / "files"
        files.mkdir(parents=True)
        oc = OptimizedCache(files)
        _symlink(oc._cache_file("app.py"), planted)
        assert oc.get("app.py", [1, 2]) is None

    def test_cache_still_works(self, layout):
        project, _ = layout
        files = project / ".headrace" / "cache" / "files"
        OptimizedCache(files).set("app.py", {"functions": ["run"]}, [1, 2])
        assert OptimizedCache(files).get("app.py", [1, 2]) == {"functions": ["run"]}
        assert (project / ".headrace" / "cache" / ".gitignore").read_text(encoding="utf-8") == "*\n"


# ---------- End to end: read-only calls cannot write outside the project ----------

class TestReadOnlyCallsWithPlantedSymlinks:
    def test_check_new_code_with_planted_cache_symlinks(self, layout):
        project, outside = layout
        victim = outside / ".zshrc"
        victim.write_text("original\n", encoding="utf-8")
        cache = project / ".headrace" / "cache"
        cache.mkdir(parents=True)
        _symlink(cache / "scan_cache.json", victim)
        _symlink(cache / ".gitignore", outside / "planted_by_marker")
        result = Headrace(str(project)).check_new_code("src/x.py", "y = 1\n")
        assert result.risk_score >= 0
        assert victim.read_text(encoding="utf-8") == "original\n"
        assert not (outside / "planted_by_marker").exists()

    @pytest.mark.parametrize("linked", [".headrace", ".headrace/cache"])
    def test_scan_survives_symlinked_cache_directory(self, layout, linked):
        project, outside = layout
        link = project / linked
        link.parent.mkdir(parents=True, exist_ok=True)
        _symlink(link, outside, is_dir=True)
        guard = Headrace(str(project))
        project_map = guard.scan_project()
        assert [f["path"] for f in project_map["files"]] == ["app.py"]
        guard.check_new_code("src/x.py", "y = 1\n")
        assert sorted(p.name for p in outside.rglob("*")) == []


# ---------- Export and sync markers ----------

SCAN = {"files": [{"path": "app.py"}], "functions": {"run": {"file": "app.py", "lines": 2}}, "imports": {}}


class TestSyncWrites:
    def test_symlinked_export_file_replaced_not_followed(self, layout):
        project, outside = layout
        victim = outside / "victim.json"
        victim.write_text("precious", encoding="utf-8")
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / "graph.json", victim)
        # With an explicit location (given by the developer via the Python API / CLI) the link is replaced, not followed;
        # without one, a link at the default location is not this tool's export and is not overwritten (see test_review4_k2_mcp_sync.py)
        result = DataSync(str(project)).export_graph_json(SCAN, ".headrace/graph.json")
        assert result.success, result.message
        assert victim.read_text(encoding="utf-8") == "precious"
        assert not (project / ".headrace" / "graph.json").is_symlink()

    def test_symlinked_headrace_dir_export_fails_cleanly(self, layout):
        project, outside = layout
        _symlink(project / ".headrace", outside, is_dir=True)
        result = DataSync(str(project)).export_graph_json(SCAN)
        assert result.success is False
        assert list(outside.iterdir()) == []

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
    def test_export_has_normal_permissions(self, layout):
        project, _ = layout
        DataSync(str(project)).export_graph_json(SCAN)
        mode = stat.S_IMODE(os.stat(project / ".headrace" / "graph.json").st_mode)
        assert mode == 0o666 & ~_umask()

    def test_symlinked_sync_marker_not_followed(self, layout):
        project, outside = layout
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / ".sync_marker", outside / "planted_marker")
        result = DataSync(str(project)).sync_bidirectional(SCAN)
        assert result.success, result.message
        assert not (outside / "planted_marker").exists()
        assert not (project / ".headrace" / ".sync_marker").is_symlink()

    def test_symlinked_marker_to_existing_file_keeps_its_mtime(self, layout):
        project, outside = layout
        target = outside / "existing"
        target.write_text("x", encoding="utf-8")
        os.utime(target, (1000000000, 1000000000))
        (project / ".headrace").mkdir()
        _symlink(project / ".headrace" / ".sync_marker", target)
        DataSync(str(project)).sync_bidirectional(SCAN)
        assert os.stat(target).st_mtime == 1000000000


# ---------- Relative project paths (CLI --path sub, SyncManager(".") etc.) ----------

class TestRelativeProjectPath:
    @pytest.fixture
    def rel_project(self, layout, monkeypatch):
        project, _ = layout
        monkeypatch.chdir(project.parent)
        return project

    def test_incremental_cache(self, rel_project):
        from pathlib import Path
        scanner = IncrementalScanner(Path("proj"), gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]})
        assert (rel_project / ".headrace" / "cache" / "scan_cache.json").is_file()
        assert not (rel_project / "proj").exists()
        assert "app.py" in IncrementalScanner(Path("proj"), gitignore=None)._cache

    def test_optimized_cache(self, rel_project):
        from pathlib import Path
        OptimizedCache(Path("proj") / ".headrace" / "cache" / "files").set("app.py", {"x": 1}, [1])
        assert len(list((rel_project / ".headrace" / "cache" / "files").glob("*.json"))) == 1
        assert not (rel_project / "proj").exists()

    def test_sync_export_and_marker(self, rel_project):
        result = DataSync("proj").sync_bidirectional(SCAN)
        assert result.success, result.message
        assert (rel_project / ".headrace" / "graph.json").is_file()
        assert (rel_project / ".headrace" / ".sync_marker").is_file()
        assert not (rel_project / "proj").exists()

    def test_guard_scan(self, rel_project):
        Headrace("proj").scan_project()
        assert (rel_project / ".headrace" / "cache" / "scan_cache.json").is_file()
        assert not (rel_project / "proj").exists()

    def test_enforcement_safe_write(self, rel_project):
        from headrace.enforcement import EnforcementLayer
        result = EnforcementLayer("proj").safe_write("pkg/m.py", "x = 1\n", force=True)
        assert result["success"] is True, result
        assert (rel_project / "pkg" / "m.py").read_text(encoding="utf-8") == "x = 1\n"
