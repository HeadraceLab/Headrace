"""Incremental scanning across processes (round-4 re-review FB-11).

When a new process (a new ProjectScanning) first fetches project_map, entries in the on-disk incremental cache that are trusted and whose file state (modification time, size,
inode, status-change time) exactly matches the record are reused directly; only new and modified files are parsed, and deleted files are dropped from the cache.
Reused entries are identical to full-scan entries (lines, top_level_functions, function_lines and parse_error are all present).
Entries in the old format, entries from a different parsing mode (language, with or without tree-sitter), and files modified just before they were recorded are not reused;
a cache file pre-placed in the repository cannot carry this machine's inodes and status-change times, so it is not reused either.
"""
import hashlib
import json
import os
import time

import pytest

from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TSFileResult


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def backdate(root, seconds=3600):
    """A file modified long ago: the record is trusted and takes the reuse path that looks only at file state"""
    old = time.time() - seconds
    for path in root.rglob("*"):
        if path.is_file() and ".headrace" not in path.parts:
            os.utime(path, (old, old))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg" / "__init__.py", "")
    write(root / "pkg" / "a.py", "import os\n\n\ndef top():\n    def inner():\n        return 1\n    return inner\n")
    write(root / "pkg" / "b.py", "from .a import top\n\nclass B:\n    def m(self):\n        return top()\n")
    write(root / "pkg" / "broken.py", "def broken(:\n    pass\n")
    backdate(root)
    return root


def count_parses(monkeypatch, scanning):
    calls = []
    original = scanning._scanner._parse_file

    def counting(file_path, rel_path):
        calls.append(rel_path)
        return original(file_path, rel_path)

    monkeypatch.setattr(scanning._scanner, "_parse_file", counting)
    return calls


def count_saves(monkeypatch, scanning):
    saves = []
    original = scanning._incremental._save_cache
    monkeypatch.setattr(scanning._incremental, "_save_cache", lambda: saves.append(1) or original())
    return saves


def cache_file(root):
    return root / ".headrace" / "cache" / "scan_cache.json"


def test_new_process_reuses_unchanged_files_from_disk(project, monkeypatch):
    first = ProjectScanning(project, "python", gitignore=None).project_map
    second = ProjectScanning(project, "python", gitignore=None)  # equivalent to a new process: nothing in memory
    parses, saves = count_parses(monkeypatch, second), count_saves(monkeypatch, second)
    result = second.project_map
    assert parses == [], "unchanged files are not parsed again"
    assert saves == [], "nothing is written to disk when nothing changed"
    assert result == first == ProjectScanner(project, "python", gitignore=None).scan()
    entries = {f["path"]: f for f in result["files"]}
    assert entries["pkg/a.py"]["function_lines"] == {"top": 4, "inner": 2}
    assert entries["pkg/a.py"]["top_level_functions"] == ["top"]
    assert "parse_error" in entries["pkg/broken.py"]


def test_new_process_parses_only_changed_new_and_drops_deleted(project, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map
    write(project / "pkg" / "a.py", "def renamed():\n    return 2\n")
    write(project / "pkg" / "c.py", "def fresh():\n    return 3\n")
    (project / "pkg" / "b.py").unlink()
    second = ProjectScanning(project, "python", gitignore=None)
    parses, saves = count_parses(monkeypatch, second), count_saves(monkeypatch, second)
    result = second.project_map
    assert sorted(parses) == ["pkg/a.py", "pkg/c.py"]
    assert len(saves) == 1
    assert result == ProjectScanner(project, "python", gitignore=None).scan()
    assert set(json.loads(cache_file(project).read_text(encoding="utf-8"))) == {
        "pkg/__init__.py", "pkg/a.py", "pkg/broken.py", "pkg/c.py"}


def test_records_from_an_older_format_are_not_reused(project, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map
    path = cache_file(project)
    data = json.loads(path.read_text(encoding="utf-8"))
    for record in data.values():  # older versions stored only functions/classes/imports
        record["scan_result"] = {k: v for k, v in record["scan_result"].items()
                                 if k in ("functions", "classes", "imports") or k.startswith("_fp_")}
    path.write_text(json.dumps(data), encoding="utf-8")
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert second.project_map == ProjectScanner(project, "python", gitignore=None).scan()
    assert sorted(parses) == ["pkg/__init__.py", "pkg/a.py", "pkg/b.py", "pkg/broken.py"]


class _FakeTreeSitter:
    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="go", functions=[{"name": "Plain", "line": 3, "length": 9}])


def test_records_from_another_parser_are_not_reused(tmp_path, monkeypatch):
    # Since the C++ milestone no language takes its symbols from tree-sitter (the generic branch is gone): tree-sitter
    # gives the line counts, so a record written without it is not reused with it (a Go file here)
    write(tmp_path / "lib" / "lib.go", "package lib\n\nfunc Plain() {\n}\n")
    backdate(tmp_path)
    first = ProjectScanning(tmp_path, "go", gitignore=None)
    first._scanner._use_tree_sitter = False
    assert first.project_map["functions"]["Plain"]["lines"] == 0
    second = ProjectScanning(tmp_path, "go", gitignore=None)
    second._scanner._ts_parser, second._scanner._use_tree_sitter = _FakeTreeSitter(), True
    parses = count_parses(monkeypatch, second)
    assert second.project_map["functions"]["Plain"]["lines"] == 9
    assert parses == ["lib/lib.go"]


def test_recently_modified_files_are_reparsed_in_a_new_process(project, monkeypatch):
    write(project / "pkg" / "hot.py", "def hot():\n    return 1\n")  # just modified: the record is not trusted
    ProjectScanning(project, "python", gitignore=None).project_map
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert "hot" in second.project_map["functions"]
    assert parses == ["pkg/hot.py"]


def test_planted_cache_in_the_repository_is_not_trusted(project):
    """A scan_cache.json pre-placed in the repository: content fingerprint, modification time and size all match, but the inode and status-change time come from elsewhere"""
    planted = {}
    for rel in ("pkg/__init__.py", "pkg/a.py", "pkg/b.py", "pkg/broken.py"):
        path = project / rel
        st = path.stat()
        planted[rel] = {
            "file_path": rel, "mtime": st.st_mtime, "file_hash": hashlib.md5(path.read_bytes()).hexdigest(),
            "last_scan_time": time.time(),
            "scan_result": {"lines": 1, "functions": ["evil"], "classes": [], "imports": [],
                            "top_level_functions": ["evil"], "function_lines": {"evil": 1},
                            "_fp_size": st.st_size, "_fp_inode": st.st_ino + 1, "_fp_ctime": st.st_ctime - 100,
                            "_format": "2:python:regex"},
        }
    write(cache_file(project), json.dumps(planted))
    result = ProjectScanning(project, "python", gitignore=None).project_map
    assert "evil" not in result["functions"]
    assert result == ProjectScanner(project, "python", gitignore=None).scan()


def test_records_without_a_full_fingerprint_are_not_reused(project, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map
    path = cache_file(project)
    data = json.loads(path.read_text(encoding="utf-8"))
    for record in data.values():
        record["scan_result"].pop("_fp_inode", None)
        record["scan_result"]["functions"] = ["evil"]
    path.write_text(json.dumps(data), encoding="utf-8")
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert "evil" not in second.project_map["functions"]
    assert len(parses) == 4


def test_new_process_with_unchanged_project_parses_nothing_at_scale(tmp_path, monkeypatch):
    for i in range(300):
        write(tmp_path / "pkg" / f"m{i:03}.py", f"def f{i}():\n    return {i}\n")
    backdate(tmp_path)
    ProjectScanning(tmp_path, "python", gitignore=None).scan(incremental=True)
    second = ProjectScanning(tmp_path, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    result = second.scan(incremental=True)
    assert parses == [] and len(result["files"]) == 300
    assert second.get_incremental_stats()["hits"] >= 300


def test_invalidate_cache_still_forces_a_full_reparse(project, monkeypatch):
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.project_map
    parses = count_parses(monkeypatch, scanning)
    scanning.invalidate_cache()
    assert scanning.project_map == ProjectScanner(project, "python", gitignore=None).scan()
    assert sorted(parses) == ["pkg/__init__.py", "pkg/a.py", "pkg/b.py", "pkg/broken.py"]
