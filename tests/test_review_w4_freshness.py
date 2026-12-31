"""A long-running daemon (e.g. the MCP server) never sees a stale project_map (review round 2, W4-1).

Every access to project_map checks for changes (walking directories and stat-ing files) and refreshes incrementally
when something changed; with no changes it neither re-parses nor writes to disk, and stays fast even on a 1000-file
project. The TTL only caps the time until a full revalidation.
"""
import os
import threading
import time

import pytest

from headrace import Headrace
from headrace.scanning import ProjectScanning


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg" / "__init__.py", "")
    write(root / "pkg" / "a.py", "def old_name():\n    pass\n")
    write(root / "api" / "views.py", "from pkg.a import old_name\n")
    return root


def _paths(project_map):
    return [f["path"] for f in project_map["files"]]


def _count_parses(monkeypatch, scanning):
    calls = []
    original = scanning._scanner._parse_file

    def counting(file_path, rel_path):
        calls.append(rel_path)
        return original(file_path, rel_path)

    monkeypatch.setattr(scanning._scanner, "_parse_file", counting)
    return calls


def _count_saves(monkeypatch, scanning):
    saves = []
    original = scanning._incremental._save_cache
    monkeypatch.setattr(scanning._incremental, "_save_cache", lambda: saves.append(1) or original())
    return saves


def test_long_lived_guard_sees_edits_new_and_deleted_files(project):
    guard = Headrace(str(project))
    first = guard.scan_project()
    assert "old_name" in first["functions"]
    exported_before = guard.sync("export")["nodes_synced"]

    write(project / "pkg" / "a.py", "def new_name():\n    pass\n")
    write(project / "pkg" / "b.py", "from pkg.a import new_name\n\ndef use():\n    return new_name()\n")
    (project / "api" / "views.py").unlink()

    second = guard.scan_project()
    assert "new_name" in second["functions"] and "old_name" not in second["functions"]
    assert _paths(second) == ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
    assert guard.project_map["functions"]["new_name"]["file"] == "pkg/a.py"
    assert "pkg/b.py" in guard.project_map["imports"]
    # Export uses the latest scan too: b.py and use added, views.py gone
    assert guard.sync("export")["nodes_synced"] > exported_before


def test_project_map_property_refreshes_without_explicit_scan(project):
    scanning = ProjectScanning(project, "python", gitignore=None)
    assert "pkg/a.py" in _paths(scanning.project_map)
    write(project / "pkg" / "fresh.py", "def fresh():\n    return 1\n")
    assert "fresh" in scanning.project_map["functions"]
    (project / "pkg" / "fresh.py").unlink()
    assert "fresh" not in scanning.project_map["functions"]
    assert "pkg/fresh.py" not in _paths(scanning.project_map)


def test_refresh_reparses_only_changed_files(project, monkeypatch):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    parses = _count_parses(monkeypatch, scanning)
    saves = _count_saves(monkeypatch, scanning)
    for _ in range(3):
        scanning.project_map
    assert parses == [] and saves == [], "no re-parsing and no disk writes when nothing changed"
    write(project / "pkg" / "a.py", "def renamed():\n    pass\n")
    assert "renamed" in scanning.project_map["functions"]
    assert parses == ["pkg/a.py"]
    assert len(saves) == 1


def test_touch_without_content_change_is_not_a_change(project, monkeypatch):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    future = time.time() + 5
    os.utime(project / "pkg" / "a.py", (future, future))
    assert scanning.has_changes() is False
    parses = _count_parses(monkeypatch, scanning)
    scanning.project_map
    assert parses == []


def test_has_changes_then_project_map_is_current(project):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    assert scanning.has_changes() is False
    write(project / "pkg" / "a.py", "def changed():\n    pass\n")
    assert scanning.has_changes() is True
    assert "changed" in scanning.project_map["functions"]
    assert scanning.has_changes() is False
    write(project / "pkg" / "c.py", "x = 1\n")
    assert scanning.has_changes() is True
    scanning.project_map
    (project / "pkg" / "c.py").unlink()
    assert scanning.has_changes() is True
    assert "pkg/c.py" not in _paths(scanning.project_map)
    assert scanning.has_changes() is False


def test_ttl_is_only_an_upper_bound_for_full_revalidation(project, monkeypatch):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    parses = _count_parses(monkeypatch, scanning)
    scanning._scan_cache_ttl = 0  # expired: full revalidation
    scanning.project_map
    assert sorted(parses) == ["api/views.py", "pkg/__init__.py", "pkg/a.py"]


def test_post_call_sensing_reports_changes_once(project):
    guard = Headrace(str(project))
    guard.scan_project()
    assert guard.post_call_sensing_and_sync()["changes_detected"] is False
    write(project / "pkg" / "a.py", "def sensed():\n    pass\n")
    assert guard.post_call_sensing_and_sync()["changes_detected"] is True
    assert "sensed" in guard.project_map["functions"]
    assert guard.post_call_sensing_and_sync()["changes_detected"] is False


def test_concurrent_access_while_files_change(project):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    errors = []
    stop = threading.Event()

    def reader():
        try:
            while not stop.is_set():
                pm = scanning.project_map
                assert len(pm["files"]) == len(pm["imports"])
                scanning.has_changes()
        except Exception as e:  # pragma: no cover - only reached on failure
            errors.append(e)

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    try:
        for i in range(30):
            write(project / "pkg" / f"w{i % 5}.py", f"def w{i}():\n    return {i}\n")
    finally:
        stop.set()
        for t in threads:
            t.join()
    assert errors == []
    final = scanning.project_map
    assert {f"w{i}" for i in range(25, 30)} <= set(final["functions"])
    assert not {f"w{i}" for i in range(25)} & set(final["functions"])


def test_no_change_access_is_fast_on_1000_files(tmp_path):
    root = tmp_path / "big"
    old = time.time() - 3600
    for i in range(1000):
        path = root / f"pkg{i % 20}" / f"m{i}.py"
        write(path, f"import os\n\ndef f{i}(x):\n    return x + {i}\n")
        os.utime(path, (old, old))  # a file modified long ago: the mtime fast path applies
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert len(scanning.project_map["files"]) == 1000
    timings = []
    for _ in range(3):
        start = time.perf_counter()
        scanning.project_map
        timings.append(time.perf_counter() - start)
    # Only walks directories and stats files; about 5 ms measured locally, with ample headroom so slow machines do not
    # fail spuriously; the fastest of three runs, the repository's rule for timing tests
    assert min(timings) < 0.25, timings


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs a non-root environment where read permission can be revoked")
@pytest.mark.parametrize("mode", ["project_map", "parallel"])
def test_file_that_becomes_readable_is_reparsed(tmp_path, mode):
    """Changing only permissions leaves the mtime unchanged: a failed read must not be reused forever."""
    target = tmp_path / "locked.py"
    write(target, "def unlocked():\n    return 1\n")
    old = time.time() - 3600
    os.utime(target, (old, old))
    target.chmod(0)
    try:
        first = ProjectScanning(tmp_path, "python", gitignore=None)
        before = first.project_map if mode == "project_map" else first.scan_parallel()
        assert "parse_error" in before["files"][0]
    finally:
        target.chmod(0o644)
    if mode == "project_map":
        after = first.project_map
    else:
        after = ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()  # new process: reads the on-disk cache
    assert "parse_error" not in after["files"][0]
    assert "unlocked" in after["functions"]
