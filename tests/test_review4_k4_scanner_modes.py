"""Behavioral constraints on scan modes and caches (round-4 test-quality audit FC-5…FC-9, FC-45…FC-48).

Each test covers a behavior that previously had no test, so breaking it would have gone unnoticed:
- parallel scan: a file that disappears before parsing is skipped and counted; just-written files do not enter the parallel cache; the parse-error summary does not depend on thread scheduling;
- incremental scan: suspect records compare content (on Windows the status-change time does not change with content), trusted records do not read content, records are refreshed when content is unchanged,
  files deleted after detection are removed from the results, a full rescan clears records of deleted files, corrupt entries are discarded individually, and a write failure warns only once;
- the documented behavior of the incremental cache's public methods get_cached_result / get_deleted_files;
- parallel-scan disk cache: an entry's key must match the request; the in-memory cache keeps working when the disk cannot be written.
"""
import json
import logging
import os
import time


from headrace import incremental
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def backdate(path, seconds=3600):
    old = time.time() - seconds
    os.utime(path, (old, old))


def warnings_of(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- FC-5: a file disappears before parsing during a parallel scan ----------

def test_parallel_scan_skips_a_file_that_vanishes_before_parsing(tmp_path, monkeypatch):
    write(tmp_path / "a.py", "def a():\n    return 1\n")
    write(tmp_path / "b.py", "def b():\n    return 2\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    original = scanning._scanner.parse_path

    def vanishing(rel_path):
        if rel_path == "b.py":
            (tmp_path / "b.py").unlink()
        return original(rel_path)

    monkeypatch.setattr(scanning._scanner, "parse_path", vanishing)
    result = scanning.scan_parallel()
    assert [f["path"] for f in result["files"]] == ["a.py"]
    assert "b" not in result["functions"]
    stats = scanning.get_performance_stats()["parallel"]
    assert stats["skipped_files"] == 1 and stats["scanned_files"] == 1


# ---------- FC-6: the modification-time trust window of the incremental cache ----------

class _FixedCtimeOs:
    """Simulate Windows: st_ctime is the creation time and does not change when content is rewritten"""

    def __init__(self, ctime):
        self._ctime = ctime

    def __getattr__(self, name):
        return getattr(os, name)

    def stat(self, path, *args, **kwargs):
        st = os.stat(path, *args, **kwargs)
        values = list(st)
        values[9] = self._ctime  # position of the integer-seconds st_ctime
        result = os.stat_result(values, {"st_ctime": self._ctime, "st_ctime_ns": int(self._ctime * 1e9)})
        return result


def test_suspicious_record_compares_content_even_if_ctime_never_changes(tmp_path, monkeypatch):
    target = tmp_path / "m.py"
    write(target, "def aaa():\n    return 1\n")
    monkeypatch.setattr(incremental, "os", _FixedCtimeOs(target.stat().st_ctime))
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("m.py", {"functions": ["aaa"]}, save=False)  # the file was just modified when recorded: the record is suspect
    before = target.stat()
    write(target, "def bbb():\n    return 1\n")  # same size; then restore the modification time
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert scanner.is_changed("m.py") is True


def test_trusted_record_takes_the_fast_path_without_reading(tmp_path, monkeypatch):
    target = tmp_path / "m.py"
    write(target, "def aaa():\n    return 1\n")
    backdate(target)
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("m.py", {"functions": ["aaa"]}, save=False)
    hashed = []
    monkeypatch.setattr(scanner, "_calculate_file_hash", lambda path: hashed.append(path) or "x")
    assert scanner.is_changed("m.py") is False
    assert hashed == []


# ---------- FC-46: a suspect record is refreshed into a trusted one after its content is compared ----------

def test_suspicious_record_is_refreshed_after_an_equal_hash(tmp_path, monkeypatch):
    target = tmp_path / "m.py"
    write(target, "def aaa():\n    return 1\n")
    backdate(target)
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("m.py", {"functions": ["aaa"]}, save=False)
    scanner._cache["m.py"].last_scan_time = scanner._cache["m.py"].mtime + 1  # just modified when recorded: suspect
    original = scanner._calculate_file_hash
    hashed = []
    monkeypatch.setattr(scanner, "_calculate_file_hash", lambda path: hashed.append(path) or original(path))
    assert [scanner.is_changed("m.py") for _ in range(5)] == [False] * 5
    assert hashed == ["m.py"], "content is compared only the first time; afterwards the fast path is used"


# ---------- FC-7: just-written files do not enter the parallel cache ----------

def _disk_entries(root):
    directory = root / ".headrace" / "cache" / "files"
    return sorted(p.name for p in directory.glob("*.json")) if directory.is_dir() else []


def test_recently_written_file_is_not_put_in_the_parallel_cache(tmp_path):
    write(tmp_path / "a.py", "def a():\n    return 1\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    scanning.scan_parallel()
    assert "a.py" not in scanning._cache._memory_cache
    assert _disk_entries(tmp_path) == []
    backdate(tmp_path / "a.py")
    scanning.scan_parallel()
    assert "a.py" in scanning._cache._memory_cache
    assert len(_disk_entries(tmp_path)) == 1


# ---------- FC-8: files deleted after change detection but before parsing ----------

def test_file_deleted_between_detection_and_parsing_leaves_the_project_map(tmp_path, monkeypatch):
    write(tmp_path / "a.py", "def f():\n    return 1\n")
    write(tmp_path / "b.py", "def g():\n    return 1\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    assert "g" in scanning.project_map["functions"]
    write(tmp_path / "b.py", "def g():\n    return 2\n")
    original = scanning._scanner.parse_path

    def vanishing(rel_path):
        if rel_path == "b.py":
            (tmp_path / "b.py").unlink()
        return original(rel_path)

    monkeypatch.setattr(scanning._scanner, "parse_path", vanishing)
    result = scanning.project_map
    assert [f["path"] for f in result["files"]] == ["a.py"]
    assert "g" not in result["functions"]
    assert "b.py" not in scanning._incremental._cache


# ---------- FC-9: a full rescan clears records of deleted files ----------

def test_full_rescan_drops_records_of_deleted_files(tmp_path):
    write(tmp_path / "a.py", "def a():\n    return 1\n")
    write(tmp_path / "gone.py", "def gone():\n    return 1\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    scanning.project_map
    (tmp_path / "gone.py").unlink()
    scanning._scan_cache_ttl = 0  # expired: full rescan
    scanning.project_map
    cache = json.loads((tmp_path / ".headrace" / "cache" / "scan_cache.json").read_text(encoding="utf-8"))
    assert sorted(cache) == ["a.py"]
    assert scanning.get_incremental_stats()["total_files"] == 1


def test_invalidate_without_a_path_clears_everything(tmp_path):
    write(tmp_path / "a.py", "x = 1\n")
    write(tmp_path / "b.py", "y = 2\n")
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("a.py", {}, save=False)
    scanner.update_cache("b.py", {}, save=False)
    scanner.invalidate("a.py", save=False)
    assert list(scanner._cache) == ["b.py"]
    scanner.invalidate()
    assert scanner._cache == {}
    assert json.loads((tmp_path / ".headrace" / "cache" / "scan_cache.json").read_text(encoding="utf-8")) == {}


# ---------- FC-45: the parse-error summary of a parallel scan does not depend on thread scheduling ----------

def test_parallel_parse_error_summary_is_sorted(tmp_path, monkeypatch, caplog):
    names = [f"bad{i}.py" for i in range(8)]
    for name in names:
        write(tmp_path / name, "def broken(:\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    original = scanning._scanner.parse_path

    def slow_first(rel_path):
        time.sleep(0.02 * (len(names) - names.index(rel_path)))  # files earlier in the list finish parsing last
        return original(rel_path)

    monkeypatch.setattr(scanning._scanner, "parse_path", slow_first)
    with caplog.at_level("WARNING", logger="headrace"):
        scanning.scan_parallel()
    summaries = [m for m in warnings_of(caplog) if "cannot be parsed" in m]
    assert summaries == ["8 files cannot be parsed, parse_error recorded in the scan results: " + ", ".join(names[:5]) + ", ..."]


# ---------- FC-46: corrupt entries are discarded individually; a write failure warns only once ----------

def test_one_corrupt_cache_entry_does_not_discard_the_others(tmp_path):
    write(tmp_path / "a.py", "x = 1\n")
    good = {"file_path": "a.py", "mtime": 1.0, "file_hash": "h", "scan_result": {"functions": []},
            "last_scan_time": 2.0}
    data = {"bad.py": {"file_path": "bad.py", "unexpected": 1}, "a.py": good}
    write(tmp_path / ".headrace" / "cache" / "scan_cache.json", json.dumps(data))
    assert list(IncrementalScanner(tmp_path, gitignore=None)._cache) == ["a.py"]


def test_incremental_cache_write_failure_warns_once(tmp_path, caplog):
    write(tmp_path / "a.py", "x = 1\n")
    write(tmp_path / ".headrace", "not a directory\n")  # the cache directory cannot be created
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("a.py", {"functions": []}, save=False)
    with caplog.at_level("WARNING", logger="headrace"):
        for _ in range(3):
            scanner._save_cache()
    messages = [m for m in warnings_of(caplog) if "incremental cache not written" in m]
    assert len(messages) == 1, messages


# ---------- FC-47: get_cached_result and get_deleted_files ----------

def test_cached_result_expires_after_five_minutes(tmp_path):
    write(tmp_path / "a.py", "x = 1\n")
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("a.py", {"functions": ["f"]}, save=False)
    assert scanner.get_cached_result("a.py") == {"functions": ["f"]}
    scanner._cache["a.py"].last_scan_time -= 301
    assert scanner.get_cached_result("a.py") is None


def test_cached_result_survives_an_earlier_mtime_but_not_a_later_one(tmp_path):
    # Round 5, A-4: same criteria as is_changed; returned as usual when the modification time changed but the content did not; invalidated only when the content changed
    target = tmp_path / "a.py"
    write(target, "x = 1\n")
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    scanner.update_cache("a.py", {"functions": ["f"]}, save=False)
    recorded = scanner._cache["a.py"].mtime
    os.utime(target, (recorded - 100, recorded - 100))
    assert scanner.get_cached_result("a.py") == {"functions": ["f"]}
    write(target, "x = 2\n")
    os.utime(target, (recorded + 100, recorded + 100))
    assert scanner.get_cached_result("a.py") is None


def test_deleted_files_are_filtered_by_extension(tmp_path):
    for name in ("a.py", "b.ts", "c.py"):
        write(tmp_path / name, "x = 1\n")
    scanner = IncrementalScanner(tmp_path, gitignore=None)
    for name in ("a.py", "b.ts", "c.py"):
        scanner.update_cache(name, {}, save=False)
    (tmp_path / "a.py").unlink()
    (tmp_path / "b.ts").unlink()
    assert scanner.get_deleted_files({".py"}) == ["a.py"]
    assert sorted(scanner.get_deleted_files()) == ["a.py", "b.ts"]


# ---------- FC-48: the parallel-scan disk cache ----------

def test_disk_cache_entry_with_another_key_is_ignored(tmp_path):
    directory = tmp_path / ".headrace" / "cache" / "files"
    OptimizedCache(directory).set("a.py", {"v": 1}, [1, 2])
    (entry,) = list(directory.glob("*.json"))
    stored = json.loads(entry.read_text(encoding="utf-8"))
    assert stored["key"] == "a.py"
    stored["key"] = "other.py"  # file-name collision or rewritten entry
    entry.write_text(json.dumps(stored), encoding="utf-8")
    fresh = OptimizedCache(directory)
    assert fresh.get("a.py", [1, 2]) is None
    stored["key"] = "a.py"
    entry.write_text(json.dumps(stored), encoding="utf-8")
    assert OptimizedCache(directory).get("a.py", [1, 2]) == {"v": 1}


def test_memory_cache_works_when_the_disk_cannot_be_written(tmp_path, caplog):
    write(tmp_path / ".headrace", "not a directory\n")
    cache = OptimizedCache(tmp_path / ".headrace" / "cache" / "files")
    with caplog.at_level("WARNING", logger="headrace"):
        cache.set("a.py", {"v": 1}, [1])
    assert cache.get("a.py", [1]) == {"v": 1}
    assert cache.get("a.py", [2]) is None, "a fingerprint mismatch still invalidates"
    assert len([m for m in warnings_of(caplog) if "file cache not written" in m]) == 1


def test_parallel_results_match_full_scan_after_cache_round_trip(tmp_path):
    write(tmp_path / "a.py", "def a():\n    return 1\n")
    backdate(tmp_path / "a.py")
    ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
    again = ProjectScanning(tmp_path, "python", gitignore=None)
    result = again.scan_parallel()
    assert again.get_performance_stats()["parallel"]["cache_hits"] == 1
    assert result == ProjectScanner(tmp_path, "python", gitignore=None).scan()


# ---------- Old parallel-cache entries are not reused after parse results change ----------

class _FakeTreeSitter:
    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        from headrace.tree_sitter_parser import TSFileResult
        return TSFileResult(path=path, language="go", functions=[{"name": "Plain", "line": 3, "length": 9}])


def test_parallel_cache_from_another_parser_is_not_reused(tmp_path):
    # Since the C++ milestone no language takes its symbols from tree-sitter (the generic branch is gone): tree-sitter
    # gives the line counts, so an entry written with it is not reused without it (a Go file here)
    write(tmp_path / "lib.go", "package lib\n\nfunc Plain() {\n}\n")
    backdate(tmp_path / "lib.go")
    first = ProjectScanning(tmp_path, "go", gitignore=None)
    first._scanner._ts_parser, first._scanner._use_tree_sitter = _FakeTreeSitter(), True
    assert first.scan_parallel()["functions"]["Plain"]["lines"] == 9
    second = ProjectScanning(tmp_path, "go", gitignore=None)
    second._scanner._use_tree_sitter = False
    assert second.scan_parallel()["functions"]["Plain"]["lines"] == 0


def test_parallel_cache_written_by_the_previous_version_is_not_reused(tmp_path):
    """Entries from the previous version (format 2): lines counted with splitlines, and TYPE_CHECKING imports included"""
    write(tmp_path / "m.py", "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import heavy\n\x0cx = 1\n")
    backdate(tmp_path / "m.py")
    st = (tmp_path / "m.py").stat()
    stale = {"format": 2, "lines": 5, "functions": [], "classes": [], "imports": ["typing", "heavy"],
             "top_level_functions": [], "function_lines": {}}
    OptimizedCache(tmp_path / ".headrace" / "cache" / "files").set(
        "m.py", stale, [st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns])
    result = ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
    assert result == ProjectScanner(tmp_path, "python", gitignore=None).scan()
    assert result["imports"]["m.py"] == ["typing"] and result["files"][0]["lines"] == 4
