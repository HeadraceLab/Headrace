"""Full, incremental and parallel scans agree (review round 2, W4-2, W4-4, W4-5, W4-8).

- paths are always project-relative POSIX strings (also with simulated Windows separators);
- a same-named function/class belongs to the defining file with the lexicographically smallest path, identically in
  all three modes;
- every directory walk excludes virtual environments, dependencies, hidden directories etc. via should_skip_dir;
- replaying random adds, deletes, edits and renames: incremental == full, parallel == full.
"""
import os
import posixpath
import random
import time

import pytest

from headrace.incremental import IncrementalScanner
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning


def full_scan(root, language="python"):
    return ProjectScanner(root, language, gitignore=None).scan()


def comparable(project_map):
    return {key: project_map[key] for key in ("files", "functions", "classes", "imports")}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------- W4-8: directory exclusion ----------

SKIPPED = [
    ".tox/py312/lib/python3.12/site-packages/pkg/mod.py",
    ".venv312/lib/site-packages/x/y.py",
    "node_modules/lib/index.py",
    "vendor/site-packages/dep.py",
    "build/lib/copy.py",
    "dist/copy.py",
    "pkg.egg-info/meta.py",
    "pkg/__pycache__/cached.py",
    ".hidden/secret.py",
]


@pytest.fixture
def project_with_skipped_dirs(tmp_path):
    write(tmp_path / "app" / "main.py", "def main():\n    return 1\n")
    for rel in SKIPPED:
        write(tmp_path / rel, "def third_party():\n    return 1\n")
    # A directory with an ordinary name but a pyvenv.cfg is a virtual environment too
    write(tmp_path / "py312env" / "pyvenv.cfg", "home = /usr/bin\n")
    write(tmp_path / "py312env" / "lib" / "site.py", "def third_party():\n    return 1\n")
    return tmp_path


def test_every_scan_mode_skips_excluded_dirs(project_with_skipped_dirs):
    root = project_with_skipped_dirs
    expected = ["app/main.py"]
    assert IncrementalScanner(root, gitignore=None).get_changed_files({".py"}) == expected  # no cache yet: everything counts as new
    assert [f["path"] for f in full_scan(root)["files"]] == expected
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert [f["path"] for f in scanning.scan()["files"]] == expected
    assert [f["path"] for f in scanning.scan_parallel()["files"]] == expected
    assert sorted(scanning._collect_files()) == expected


def test_changes_inside_excluded_dirs_are_not_changes(project_with_skipped_dirs):
    root = project_with_skipped_dirs
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning.scan()
    assert scanning.has_changes() is False
    write(root / ".tox" / "new.py", "def other():\n    return 2\n")
    write(root / "py312env" / "lib" / "site.py", "def changed():\n    return 2\n")
    assert scanning.has_changes() is False
    result = scanning.scan(incremental=True)
    assert [f["path"] for f in result["files"]] == ["app/main.py"]
    assert "third_party" not in result["functions"] and "other" not in result["functions"]


# ---------- W4-2: POSIX paths ----------

@pytest.fixture
def nested_project(tmp_path):
    write(tmp_path / "pkg" / "__init__.py", "")
    write(tmp_path / "pkg" / "sub" / "deep.py", "from ..core import helper\n\nclass Deep:\n    pass\n\ndef deep():\n    return 1\n")
    write(tmp_path / "pkg" / "core.py", "def helper():\n    return 1\n")
    return tmp_path


def _all_paths(project_map):
    paths = [f["path"] for f in project_map["files"]]
    paths += [info["file"] for info in project_map["functions"].values()]
    paths += [info["file"] for info in project_map["classes"].values()]
    paths += list(project_map["imports"])
    return paths


def _simulate_windows_separators(monkeypatch):
    """Simulates Windows: os.sep is a backslash and os.path.relpath returns backslash-separated paths."""
    real_relpath = os.path.relpath

    def windows_relpath(path, start=os.curdir):
        return real_relpath(path, start).replace("/", "\\")

    monkeypatch.setattr(os, "sep", "\\")
    monkeypatch.setattr(os.path, "relpath", windows_relpath)


@pytest.mark.parametrize("mode", ["full", "scan", "incremental", "parallel"])
def test_paths_are_posix_even_with_windows_separators(nested_project, monkeypatch, mode):
    _simulate_windows_separators(monkeypatch)
    scanning = ProjectScanning(nested_project, "python", gitignore=None)
    if mode == "full":
        result = full_scan(nested_project)
    elif mode == "scan":
        result = scanning.scan()
    elif mode == "incremental":
        scanning.scan()
        write(nested_project / "pkg" / "sub" / "deep.py", "def deeper():\n    return 2\n")
        write(nested_project / "pkg" / "sub" / "new.py", "def fresh():\n    return 3\n")
        result = scanning.scan(incremental=True)
        assert {"deeper", "fresh"} <= set(result["functions"])
        assert all("\\" not in key for key in scanning._incremental._cache)
    else:
        old = time.time() - 3600
        for path in nested_project.rglob("*.py"):
            os.utime(path, (old, old))  # only files modified long ago are written to the parallel cache
        keys = []
        original_write = scanning._cache._write_entry
        monkeypatch.setattr(scanning._cache, "_write_entry",
                            lambda secret, key, *a: keys.append(key) or original_write(secret, key, *a))
        result = scanning.scan_parallel()
        assert keys and all("\\" not in key for key in keys), keys
    paths = _all_paths(result)
    assert "pkg/sub/deep.py" in paths or "pkg/sub/new.py" in paths
    assert all("\\" not in p and not p.startswith("/") for p in paths), paths
    assert all(posixpath.normpath(p) == p for p in paths), paths


def test_incremental_changed_files_are_posix(nested_project, monkeypatch):
    _simulate_windows_separators(monkeypatch)
    changed = IncrementalScanner(nested_project, gitignore=None).get_changed_files({".py"})
    assert changed == ["pkg/__init__.py", "pkg/core.py", "pkg/sub/deep.py"]


# ---------- W4-4: ownership of same-named symbols agrees across the three modes ----------

SHARED = "def helper():\n    return {n}\n\nclass Shared:\n    pass\n"


def test_editing_the_owner_file_keeps_shared_names(tmp_path):
    write(tmp_path / "pkg" / "a.py", SHARED.format(n=1))
    write(tmp_path / "pkg" / "b.py", SHARED.format(n=2))
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    base = scanning.scan()
    assert base["functions"]["helper"]["file"] == "pkg/a.py"
    assert base["classes"]["Shared"]["file"] == "pkg/a.py"
    write(tmp_path / "pkg" / "a.py", "def other():\n    return 3\n")
    incremental = scanning.scan(incremental=True)
    assert incremental["functions"]["helper"]["file"] == "pkg/b.py"
    assert incremental["classes"]["Shared"]["file"] == "pkg/b.py"
    assert comparable(incremental) == comparable(full_scan(tmp_path))


def test_new_smaller_path_takes_ownership_incrementally(tmp_path):
    write(tmp_path / "pkg" / "m.py", SHARED.format(n=1))
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    scanning.scan()
    write(tmp_path / "pkg" / "a.py", SHARED.format(n=2))
    incremental = scanning.scan(incremental=True)
    assert incremental["functions"]["helper"]["file"] == "pkg/a.py"
    assert comparable(incremental) == comparable(full_scan(tmp_path))


def test_parallel_owner_is_deterministic(tmp_path):
    for i in range(60):
        write(tmp_path / "pkg" / f"m{i:03}.py", "def run():\n    return %d\n" % i + "x = 1\n" * (i % 7) * 50)
    expected = full_scan(tmp_path)
    assert expected["functions"]["run"]["file"] == "pkg/m000.py"
    for _ in range(3):
        result = ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
        assert comparable(result) == comparable(expected)


def test_files_are_sorted_by_path_in_every_mode(tmp_path):
    for rel in ("b.py", "a_b.py", "a/b.py", "a.py", "z/y/x.py", "a/a.py"):
        write(tmp_path / rel, "def f():\n    return 1\n")
    expected = sorted(["b.py", "a_b.py", "a/b.py", "a.py", "z/y/x.py", "a/a.py"])
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    assert [f["path"] for f in full_scan(tmp_path)["files"]] == expected
    assert [f["path"] for f in scanning.scan()["files"]] == expected
    assert [f["path"] for f in scanning.scan_parallel()["files"]] == expected
    assert list(full_scan(tmp_path)["imports"]) == expected
    assert full_scan(tmp_path)["functions"]["f"]["file"] == "a.py"


# ---------- W4-5 / W4-3: new fields and parse_error are present in every mode ----------

@pytest.mark.parametrize("mode", ["incremental", "parallel"])
def test_entries_have_contract_fields_in_every_mode(tmp_path, mode):
    write(tmp_path / "ok.py", "def top():\n    def inner():\n        return 1\n    return inner\n")
    write(tmp_path / "broken.py", "def broken(:\n    pass\n")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    if mode == "incremental":
        scanning.scan()
        write(tmp_path / "ok.py", "def top():\n    def inner():\n        return 2\n    return inner\n")
        write(tmp_path / "broken2.py", "class (:\n")
        result = scanning.scan(incremental=True)
    else:
        result = scanning.scan_parallel()
    entries = {f["path"]: f for f in result["files"]}
    assert entries["ok.py"]["top_level_functions"] == ["top"]
    assert entries["ok.py"]["function_lines"] == {"top": 4, "inner": 2}
    assert "parse_error" in entries["broken.py"]
    if mode == "incremental":
        assert "parse_error" in entries["broken2.py"]
    assert comparable(result) == comparable(full_scan(tmp_path))


def test_parallel_cache_from_an_older_format_is_not_reused(tmp_path, monkeypatch):
    write(tmp_path / "a.py", "def a():\n    return 1\n")
    old = time.time() - 3600
    os.utime(tmp_path / "a.py", (old, old))  # a file modified long ago, so the cache-hit path applies
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    # A cache entry written by an older version: no new fields, line count from the old algorithm
    old_format = {"lines": 3, "functions": ["a"], "classes": [], "imports": [], "function_lines": {"a": 2}}
    monkeypatch.setattr(scanning._cache, "get", lambda key, fingerprint=None: dict(old_format))
    result = scanning.scan_parallel()
    assert comparable(result) == comparable(full_scan(tmp_path))


# ---------- W4-4: random replay, incremental == full, parallel == full ----------

def _random_body(rng):
    parts = [f"import {m}\n" for m in rng.sample(["os", "pkg.m0", "pkg.m1", "pkg.sub.m2"], rng.randint(0, 2))]
    if rng.random() < 0.3:
        parts.append(f"from {rng.choice(['.', '..', '.m1'])} import {rng.choice(['a', 'b'])}\n")
    for _ in range(rng.randint(0, 3)):
        parts.append(f"def {rng.choice(['a', 'b', 'c', 'd'])}():\n    return {rng.randint(0, 9)}\n")
    if rng.random() < 0.5:
        parts.append("class K%d:\n    pass\n" % rng.randint(0, 3))
    if rng.random() < 0.1:
        parts.append("def broken(:\n")
    return "".join(parts)


def _replay(root, seed, steps, backdate):
    rng = random.Random(seed)
    write(root / "pkg" / "__init__.py", "")
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning.scan()
    scanning.scan_parallel()
    clock = [time.time() - 10_000]

    def touch_old(path):
        # Simulate files modified long ago: distinct old timestamps exercise the mtime fast path
        if backdate and path.exists():
            clock[0] += 1
            os.utime(path, (clock[0], clock[0]))

    for step in range(steps):
        files = sorted(p for p in root.rglob("*.py") if ".headrace" not in p.parts)
        op = rng.choice(["add", "add_sub", "modify", "delete", "rename", "touch"])
        if op == "add" or not files:
            target = root / "pkg" / f"m{rng.randint(0, 9)}.py"
            write(target, _random_body(rng))
        elif op == "add_sub":
            target = root / "pkg" / "sub" / f"m{rng.randint(0, 3)}.py"
            write(target, _random_body(rng))
        elif op == "modify":
            target = rng.choice(files)
            write(target, _random_body(rng))
        elif op == "delete":
            target = rng.choice(files)
            target.unlink()
        elif op == "rename":
            source = rng.choice(files)
            target = source.with_name(f"r{rng.randint(0, 9)}.py")
            source.replace(target)
        else:
            target = rng.choice(files)
            os.utime(target)
        touch_old(target)
        expected = comparable(full_scan(root))
        assert comparable(scanning.scan(incremental=True)) == expected, (seed, step, op)
        assert comparable(scanning.scan_parallel()) == expected, (seed, step, op)
    return scanning


@pytest.mark.parametrize("seed,backdate", [(1, False), (2, True), (3, False), (4, True)])
def test_random_replay_incremental_and_parallel_equal_full(tmp_path, seed, backdate):
    scanning = _replay(tmp_path, seed, steps=40, backdate=backdate)
    if backdate:
        # Files with old timestamps take the cache fast path; confirms the replay really covers cache hits
        assert scanning.get_performance_stats()["parallel"]["cache_hits"] > 0
        assert scanning.get_incremental_stats()["hits"] > 0


# ---------- Cache fast path: stable files reuse the cache, and changes within timestamp granularity are not missed ----------

def _backdate(root, seconds=3600):
    old = time.time() - seconds
    for path in root.rglob("*.py"):
        os.utime(path, (old, old))


def test_parallel_disk_cache_is_reused_for_stable_files(tmp_path):
    write(tmp_path / "a" / "b.py", "def in_dir():\n    return 1\n")
    write(tmp_path / "a_b.py", "def flat():\n    return 1\n")
    _backdate(tmp_path)
    ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
    second = ProjectScanning(tmp_path, "python", gitignore=None)
    result = second.scan_parallel()
    assert second.get_performance_stats()["parallel"]["cache_hits"] == 2
    assert comparable(result) == comparable(full_scan(tmp_path))
    assert result["functions"]["in_dir"]["file"] == "a/b.py"


@pytest.mark.parametrize("mode", ["incremental", "parallel"])
def test_rewrite_with_same_size_and_timestamp_is_seen(tmp_path, mode):
    """On file systems with coarse timestamps, a second write right after the first may have the same mtime and size."""
    target = tmp_path / "m.py"
    write(target, "def aaa():\n    return 1\n")
    st = target.stat()
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    first = scanning.scan() if mode == "incremental" else scanning.scan_parallel()
    assert "aaa" in first["functions"]
    write(target, "def bbb():\n    return 1\n")
    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert target.stat().st_size == st.st_size
    second = scanning.scan(incremental=True) if mode == "incremental" else scanning.scan_parallel()
    assert "bbb" in second["functions"] and "aaa" not in second["functions"]
