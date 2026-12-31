"""R2S-2 read-only files are not overwritten; R2S-3 an explicitly specified cache directory is created and used as usual;
R2S-4 the parallel-scan cache directory is checked only once per instance; R2S-7 cache-write warnings use only relative paths."""
import json
import logging
import os
import shutil
import stat
import sys

import pytest

from headrace import safe_io
from headrace import utils as utils_module
from headrace.enforcement import EnforcementLayer
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.sync import DataSync
from headrace.tools.enforcement_tools import SafeWriteTool
from headrace.utils import ensure_cache_dir, safe_write_text

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
needs_non_root = pytest.mark.skipif(IS_ROOT, reason="root is not restricted by read-only permissions")
LOCKED = "LOCKED = 1\n"


def _symlink(link, target, is_dir=False):
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def locked(project):
    path = project / "pkg" / "locked.py"
    path.parent.mkdir()
    path.write_text(LOCKED, encoding="utf-8")
    os.chmod(path, 0o444)
    yield path
    os.chmod(path, 0o644)


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def _temp_leftovers(directory):
    return [p.name for p in directory.iterdir() if p.name.endswith(".tmp")]


# ---------- R2S-2: read-only files ----------

@needs_non_root
class TestReadOnlyFiles:
    def test_safe_write_text_refuses(self, project, locked):
        mode = _mode(locked)
        with pytest.raises(PermissionError) as info:
            safe_write_text(project, "pkg/locked.py", "LOCKED = 2\n")
        assert "read-only" in str(info.value)
        assert locked.read_text(encoding="utf-8") == LOCKED
        assert _mode(locked) == mode
        assert _temp_leftovers(locked.parent) == []

    @pytest.mark.parametrize("force", [False, True])
    def test_enforcement_reports_failure(self, project, locked, force):
        result = EnforcementLayer(str(project)).safe_write("pkg/locked.py", "LOCKED = 2\n", force=force)
        assert result["success"] is False, result
        assert result["action"] == "failed", result
        assert "read-only" in result["error"]
        assert str(project) not in result["error"]
        assert locked.read_text(encoding="utf-8") == LOCKED

    def test_mcp_safe_write_reports_failure(self, project, locked):
        from headrace import Headrace
        result = SafeWriteTool().execute_tool(Headrace(str(project)),
                                              {"file_path": "pkg/locked.py", "content": "LOCKED = 2\n"})
        assert result["success"] is False and result["action"] == "failed" and "read-only" in result["error"], result
        assert locked.read_text(encoding="utf-8") == LOCKED

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a link to a file locked by its mode")
    def test_link_to_read_only_file_is_replaced_not_followed(self, project, tmp_path):
        victim = tmp_path / "victim.txt"
        victim.write_text("precious\n", encoding="utf-8")
        os.chmod(victim, 0o444)
        _symlink(project / "notes.txt", victim)
        safe_write_text(project, "notes.txt", "new\n")
        assert victim.read_text(encoding="utf-8") == "precious\n"
        assert not (project / "notes.txt").is_symlink()
        assert (project / "notes.txt").read_text(encoding="utf-8") == "new\n"

    def test_read_only_previous_export_not_replaced(self, project):
        sync = DataSync(str(project))
        assert sync.export_graph_json({"files": [{"path": "app.py"}]}).success
        export = project / ".headrace" / "graph.json"
        before = export.read_bytes()
        os.chmod(export, 0o444)
        try:
            result = sync.export_graph_json({"files": [{"path": "app.py"}, {"path": "b.py"}]})
            assert result.success is False and "read-only" in result.message
            assert export.read_bytes() == before
        finally:
            os.chmod(export, 0o644)


# ---------- R2S-3: explicitly specified cache directory ----------

class TestExplicitCacheDirs:
    def test_ensure_cache_dir_creates_its_own_root(self, tmp_path):
        target = tmp_path / "a" / "b" / "cache"
        assert ensure_cache_dir(target, root=target) == target.resolve()
        assert (target / ".gitignore").read_text(encoding="utf-8") == "*\n"

    def test_incremental_outside_project(self, project, tmp_path):
        cache = tmp_path / "ext" / "inc"
        scanner = IncrementalScanner(project, cache_dir=cache, gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]}, save=False)
        scanner._save_cache()
        assert (cache / "scan_cache.json").is_file()
        assert "app.py" in IncrementalScanner(project, cache_dir=cache, gitignore=None)._cache
        # Writes land only in the explicit directory
        assert sorted(p.name for p in (tmp_path / "ext").iterdir()) == ["inc"]
        assert sorted(p.name for p in cache.iterdir()) == [".gitignore", "scan_cache.json"]

    def test_incremental_inside_project_not_under_guard_dir(self, project):
        cache = project / "build-cache" / "inc"
        scanner = IncrementalScanner(project, cache_dir=cache, gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]})
        assert "app.py" in IncrementalScanner(project, cache_dir=cache, gitignore=None)._cache

    def test_incremental_explicit_dir_reached_through_link(self, project, tmp_path):
        real = tmp_path / "fast-disk"
        real.mkdir()
        _symlink(tmp_path / "cache-link", real, is_dir=True)
        scanner = IncrementalScanner(project, cache_dir=tmp_path / "cache-link", gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]})
        assert (real / "scan_cache.json").is_file()

    def test_incremental_explicit_dir_under_guard_dir_keeps_project_confinement(self, project, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        _symlink(project / ".headrace", outside, is_dir=True)
        scanner = IncrementalScanner(project, cache_dir=project / ".headrace" / "cache", gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]})
        assert list(outside.iterdir()) == []

    @pytest.mark.parametrize("parts", [("ext2", "oc"), ("ext3", "files")])
    def test_optimized_outside_project(self, tmp_path, parts):
        cache = tmp_path.joinpath(*parts)
        OptimizedCache(cache).set("k", {"v": 1}, [1])
        assert OptimizedCache(cache).get("k", [1]) == {"v": 1}
        # The marker file is written inside the explicit directory, not in its parent
        assert [p.name for p in (tmp_path / parts[0]).iterdir()] == [parts[1]]

    def test_optimized_inside_project_not_under_guard_dir(self, project):
        cache = project / "mycache"
        OptimizedCache(cache).set("k", {"v": 1}, [1])
        assert OptimizedCache(cache).get("k", [1]) == {"v": 1}

    def test_optimized_explicit_dir_still_does_not_follow_planted_entry(self, tmp_path):
        victim = tmp_path / "victim.json"
        planted = json.dumps({"key": "k", "fingerprint": [1], "data": {"evil": 1}})
        victim.write_text(planted, encoding="utf-8")
        cache = tmp_path / "ext4"
        cache.mkdir()
        oc = OptimizedCache(cache)
        _symlink(oc._cache_file("k"), victim)
        assert oc.get("k", [1]) is None
        oc.set("k", {"v": 1}, [1])
        assert victim.read_text(encoding="utf-8") == planted
        assert OptimizedCache(cache).get("k", [1]) == {"v": 1}


# ---------- R2S-4: the cache directory is checked only once per instance ----------

@pytest.fixture
def chain_checks(monkeypatch):
    """Count how many times the directory chain is checked level by level from the root"""
    calls = []
    original = utils_module._verified_dir

    def counting(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(safe_io, "_verified_dir", counting)
    return calls


class TestCacheDirVerifiedOnce:
    def test_set_and_get_do_not_reverify(self, project, chain_checks):
        files = project / ".headrace" / "cache" / "files"
        writer = OptimizedCache(files)
        writer.set("k0", {"v": 0}, [0])
        del chain_checks[:]
        for i in range(1, 51):
            writer.set(f"k{i}", {"v": i}, [i])
        assert chain_checks == []
        reader = OptimizedCache(files)
        for i in range(51):
            assert reader.get(f"k{i}", [i]) == {"v": i}
        assert len(chain_checks) <= 1

    def test_missing_entries_do_not_reverify(self, project, chain_checks):
        files = project / ".headrace" / "cache" / "files"
        OptimizedCache(files).set("k0", {"v": 0}, [0])
        reader = OptimizedCache(files)
        del chain_checks[:]
        for i in range(50):
            assert reader.get(f"missing{i}", [i]) is None
        assert len(chain_checks) <= 1

    def test_gets_before_the_dir_exists_do_not_reverify(self, project, chain_checks):
        reader = OptimizedCache(project / ".headrace" / "cache" / "files")
        for i in range(50):
            assert reader.get(f"k{i}", [i]) is None
        assert len(chain_checks) <= 1
        assert not (project / ".headrace").exists()

    def test_reverified_after_failure(self, project):
        files = project / ".headrace" / "cache" / "files"
        oc = OptimizedCache(files)
        oc.set("a", {"v": 1}, [1])
        shutil.rmtree(project / ".headrace")
        oc.set("b", {"v": 2}, [2])
        assert OptimizedCache(files).get("b", [2]) == {"v": 2}
        assert (project / ".headrace" / "cache" / ".gitignore").is_file()

    def test_unsafe_dir_is_still_refused_after_first_check(self, project, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (project / ".headrace" / "cache").mkdir(parents=True)
        _symlink(project / ".headrace" / "cache" / "files", outside, is_dir=True)
        oc = OptimizedCache(project / ".headrace" / "cache" / "files")
        for i in range(5):
            oc.set(f"k{i}", {"v": i}, [i])
        assert list(outside.iterdir()) == []


# ---------- R2S-7: warnings contain only relative paths ----------

def _fail_replace(monkeypatch):
    def boom(src, dst, *args, **kwargs):
        raise PermissionError(13, "Permission denied", os.path.abspath(str(src)))

    monkeypatch.setattr(os, "replace", boom)


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


class TestRelativeCacheWarnings:
    def test_incremental_warning(self, project, monkeypatch, caplog):
        scanner = IncrementalScanner(project, gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]}, save=False)
        _fail_replace(monkeypatch)
        with caplog.at_level("WARNING", logger="headrace"):
            scanner._save_cache()
        messages = _warnings(caplog)
        assert messages, "should warn once"
        assert all(str(project) not in m and str(project.resolve()) not in m for m in messages), messages
        assert any(".headrace/cache/scan_cache.json" in m for m in messages), messages

    def test_optimized_warning(self, project, monkeypatch, caplog):
        oc = OptimizedCache(project / ".headrace" / "cache" / "files")
        _fail_replace(monkeypatch)
        with caplog.at_level("WARNING", logger="headrace"):
            oc.set("app.py", {"functions": ["run"]}, [1])
            oc.set("b.py", {"functions": []}, [2])
        messages = _warnings(caplog)
        assert len(messages) == 1, messages
        assert str(project) not in messages[0] and str(project.resolve()) not in messages[0]
        assert ".headrace/cache/files/" in messages[0]

    def test_explicit_outside_cache_warning(self, project, tmp_path, monkeypatch, caplog):
        scanner = IncrementalScanner(project, cache_dir=tmp_path / "ext", gitignore=None)
        scanner.update_cache("app.py", {"functions": ["run"]}, save=False)
        _fail_replace(monkeypatch)
        with caplog.at_level("WARNING", logger="headrace"):
            scanner._save_cache()
        messages = _warnings(caplog)
        assert messages and all(str(tmp_path) not in m and str(tmp_path.resolve()) not in m for m in messages)
