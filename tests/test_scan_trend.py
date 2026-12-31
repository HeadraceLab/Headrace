"""Size trend snapshots: every full scan appends one line to .headrace/cache/history.jsonl (files, files per language,
the largest file and its path, files over max_file_lines, functions, functions over max_function_lines, circular
dependencies), the file keeps the newest HISTORY_LIMIT lines, unreadable lines are skipped, a failed write is only
logged, and the background refresh of HEADRACE_AUTO_SENSING merges snapshots taken within the same minute.
headrace trend and the MCP tool scan_trend show the history."""
import json
import logging
import os
import sys
import time
from pathlib import Path

import pytest

from _size_limits import FUNCTION, limit
from headrace import Headrace
from headrace import trend
from headrace.scanning import ProjectScanning

from _scan_trend import HISTORY, _write, _long_function, _entry
from _scan_trend import log_records  # noqa: F401  (a pytest fixture)
import _cache_tokens


def _lines(root: Path):
    return (root / HISTORY).read_text(encoding="utf-8").splitlines()


# ---------- the snapshot ----------

def test_build_snapshot_counts_the_scan_results():
    project_map = {
        "files": [
            {"path": "a.py", "language": "python", "lines": 12, "functions": ["f", "g"],
             "function_lines": {"f": 3, "g": 70}},
            {"path": "src/big.py", "language": "python", "lines": 640, "functions": ["h"], "function_lines": {"h": 51}},
            {"path": "web/app.js", "language": "javascript", "lines": 700, "functions": ["s"], "function_lines": {"s": 2}},
        ],
        "functions": {"f": {"file": "a.py"}, "g": {"file": "a.py"}, "h": {"file": "src/big.py"},
                      "s": {"file": "web/app.js"}},
        "languages": {"javascript": 1, "python": 2},
    }
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, cycles=3,
                                    now=1_800_000_000.0)
    assert snapshot == {
        "timestamp": "2027-01-15T08:00:00Z",
        "files": 3,
        "languages": {"javascript": 1, "python": 2},
        "largest_file_lines": 700,
        "largest_file": "web/app.js",
        "files_over_limit": 2,
        "functions": 4,
        "functions_over_limit": 2,
        "cycles": 3,
        "max_file_lines": 500,
        "max_function_lines": 50,
    }


def test_build_snapshot_of_an_empty_project():
    snapshot = trend.build_snapshot({"files": [], "functions": {}}, now=0.0)
    assert snapshot["files"] == 0 and snapshot["largest_file"] is None and snapshot["largest_file_lines"] == 0
    assert snapshot["timestamp"] == "1970-01-01T00:00:00Z" and snapshot["languages"] == {}


def test_build_snapshot_limits_are_exclusive_and_ties_go_to_the_first_path():
    project_map = {"files": [
        {"path": "b.py", "language": "python", "lines": 500, "functions": ["f"], "function_lines": {"f": 50}},
        {"path": "a.py", "language": "python", "lines": 500, "functions": ["g"], "function_lines": {"g": 51}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["largest_file"] == "a.py" and snapshot["largest_file_lines"] == 500
    assert snapshot["files_over_limit"] == 0 and snapshot["functions_over_limit"] == 1


def test_build_snapshot_counts_a_long_container_with_its_nesting_recorded():
    """The scan records the nesting of each function (nested functions and own lines); a function counts as over the
    limit when its own lines exceed max_function_lines, as the function length check judges it: a leaf by its lines,
    a container by its own lines, so a container of 80 lines with 20 of its own does not count"""
    project_map = {"files": [
        {"path": "a.py", "language": "python", "lines": 120, "functions": ["outer", "inner", "short"],
         "function_lines": {"outer": 80, "inner": 60, "short": 5},
         "nested_functions": {"outer": 1}, "own_function_lines": {"outer": 20}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


def test_build_snapshot_counts_a_container_without_own_lines_by_its_lines():
    """A container whose files entry records no own lines is judged by its lines in all"""
    project_map = {"files": [
        {"path": "a.py", "language": "python", "lines": 120, "functions": ["outer", "inner"],
         "function_lines": {"outer": 80, "inner": 10}, "nested_functions": {"outer": 1}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


def test_full_scan_counts_a_long_container_by_its_own_lines(tmp_path):
    """End to end: a Python container of more than 50 lines whose own lines stay within the limit is not counted"""
    root = tmp_path / "proj"
    _write(root, "pyproject.toml", "[project]\nname = 'demo'\n")
    _write(root, "c.py", "def outer():\n" + "".join(f"    def h{i}():\n" + "".join(f"        y{j} = {j}\n"
                                                                                       for j in range(5))
                                                    + "        return 0\n" for i in range(10)) + "    return h0\n")
    Headrace(str(root)).scan_project()
    snapshot = json.loads(_lines(root)[-1])
    assert snapshot["functions"] == 11 and snapshot["functions_over_limit"] == 0


PY = limit("python", FUNCTION)  # Python's built-in function limit (design A); the trend counts against it


def test_full_scan_counts_every_definition_over_the_limit(tmp_path):
    """End to end: every definition over the limit counts, as the function length check reports each of them, also
    when one name is defined more than once in a file. a.py defines a long run twice and a short run once, b.py one
    long run"""
    root = tmp_path / "proj"
    _write(root, "pyproject.toml", "[project]\nname = 'demo'\n")
    _write(root, "a.py", _long_function("run", PY + 10) + "\n\n" + _long_function("run", PY + 20) + "\n\n"
           + _long_function("run", 3))
    _write(root, "b.py", _long_function("run", PY + 10))
    Headrace(str(root)).scan_project()
    snapshot = json.loads(_lines(root)[-1])
    assert snapshot["functions_over_limit"] == 3


def _indented(text: str) -> str:
    return "".join("    " + line + "\n" if line else "\n" for line in text.splitlines())


def test_full_scan_counts_both_branches_of_a_name_defined_under_if_and_else(tmp_path):
    """End to end: a name defined in both branches of an if statement, each definition over the limit, counts twice;
    a container counts by its own lines in each definition"""
    root = tmp_path / "proj"
    _write(root, "pyproject.toml", "[project]\nname = 'demo'\n")
    _write(root, "a.py", "import sys\n\nif sys.platform == 'win32':\n" + _indented(_long_function("run", PY + 10))
           + "else:\n" + _indented(_long_function("run", PY + 5)))
    container = ("def run():\n" + "".join(f"    def h{i}():\n" + "".join(f"        y{j} = {j}\n" for j in range(5))
                                         + "        return 0\n" for i in range(10)) + "    return h0\n")
    _write(root, "b.py", "import sys\n\nif sys.platform == 'win32':\n" + _indented(container)
           + "else:\n" + _indented(_long_function("run", PY + 5)))
    Headrace(str(root)).scan_project()
    snapshot = json.loads(_lines(root)[-1])
    assert snapshot["functions_over_limit"] == 3


def test_build_snapshot_counts_each_recorded_definition():
    """The files entry records the lines each definition of a name defined more than once is judged by"""
    project_map = {"files": [
        {"path": "a.py", "language": "python", "lines": 200, "functions": ["run", "run", "go"],
         "function_lines": {"run": 70, "go": 60}, "function_definition_lines": {"run": [70, 60]}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 3
    assert trend.build_snapshot(project_map, max_function_lines=65, now=0.0)["functions_over_limit"] == 1


def _project_defining_run_twice(tmp_path):
    """a.py defines run twice, 62 and 72 lines; the files lie well in the past, so the scan caches are reused"""
    root = tmp_path / "proj"
    _write(root, "pyproject.toml", "[project]\nname = 'demo'\n")
    _write(root, "a.py", _long_function("run", 60) + "\n\n" + _long_function("run", 70))
    past = time.time() - 3600
    for rel in ("pyproject.toml", "a.py"):
        os.utime(root / rel, (past, past))
    return root


def _both_cache_paths(root):
    return (ProjectScanning(root, "python", gitignore=None).project_map, ProjectScanning(root, "python", gitignore=None).scan_parallel())


def test_scan_caches_keep_function_definition_lines(tmp_path):
    """Both cache paths keep the field: the second run of each is a cache hit, and the trend still counts every
    definition"""
    root = _project_defining_run_twice(tmp_path)
    for _ in range(2):
        for project_map in _both_cache_paths(root):
            assert project_map["files"][0]["function_definition_lines"] == {"run": [62, 72]}
            assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2


def test_entries_written_before_definitions_were_recorded_are_parsed_again(tmp_path):
    """Caches written under the earlier formats, whose entries carry no function_definition_lines, are not reused:
    the first scan after the upgrade parses the file again, so the trend counts every definition"""
    from headrace.scanner import FileInfo
    root = _project_defining_run_twice(tmp_path)
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("function_definition_lines", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        for project_map in _both_cache_paths(root):
            assert "function_definition_lines" not in project_map["files"][0]
    for project_map in _both_cache_paths(root):
        assert project_map["files"][0]["function_definition_lines"] == {"run": [62, 72]}
        assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2


# ---------- the history file ----------

def test_append_and_read_back(tmp_path):
    first, second = _entry(1, files=1), _entry(2, files=2)
    assert trend.append_snapshot(tmp_path, first) is True
    assert trend.append_snapshot(tmp_path, second) is True
    assert trend.read_history(tmp_path) == [first, second]
    assert [json.loads(line) for line in _lines(tmp_path)] == [first, second]
    assert (tmp_path / ".headrace" / "cache" / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_history_keeps_the_newest_lines_only(tmp_path):
    for minute in range(trend.HISTORY_LIMIT):
        trend.append_snapshot(tmp_path, _entry(minute, files=minute))
    assert len(_lines(tmp_path)) == trend.HISTORY_LIMIT == 200
    trend.append_snapshot(tmp_path, _entry(10_000, files=10_000))
    history = trend.read_history(tmp_path)
    assert len(history) == 200
    assert history[0]["files"] == 1 and history[-1]["files"] == 10_000


def test_unreadable_lines_are_skipped_and_dropped_on_the_next_write(tmp_path):
    good = [_entry(1, files=1), _entry(2, files=2)]
    bad = [b"not json", b"[1, 2]", b'{"timestamp": 5}', b'{"timestamp": "x", "files": true}', b"\xff\xfe{",
           b"", json.dumps({k: v for k, v in _entry(3).items() if k != "cycles"}).encode(),
           json.dumps(dict(_entry(3), largest_file=7)).encode(), json.dumps(dict(_entry(3), languages=[])).encode()]
    path = tmp_path / HISTORY
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\n".join([json.dumps(good[0]).encode(), *bad, json.dumps(good[1]).encode()]) + b"\n")
    assert trend.read_history(tmp_path) == good
    trend.append_snapshot(tmp_path, _entry(4, files=4))
    assert [json.loads(line)["files"] for line in _lines(tmp_path)] == [1, 2, 4]


def test_missing_history_reads_as_empty(tmp_path):
    assert trend.read_history(tmp_path) == []
    assert not (tmp_path / ".headrace").exists()


def test_oversized_history_is_not_read(tmp_path):
    path = tmp_path / HISTORY
    path.parent.mkdir(parents=True)
    line = json.dumps(_entry(1)) + "\n"
    path.write_text(line * (trend.MAX_HISTORY_BYTES // len(line) + 1), encoding="utf-8")
    assert trend.read_history(tmp_path) == []
    assert trend.append_snapshot(tmp_path, _entry(2, files=7)) is True
    assert [json.loads(line)["files"] for line in _lines(tmp_path)] == [7]


def test_same_minute_snapshots_merge_only_when_asked(tmp_path):
    trend.append_snapshot(tmp_path, trend.build_snapshot({"files": []}, now=600.0))
    later = dict(trend.build_snapshot({"files": []}, now=659.0), files=5)
    trend.append_snapshot(tmp_path, later, merge_same_minute=True)
    assert trend.read_history(tmp_path) == [later]
    next_minute = dict(trend.build_snapshot({"files": []}, now=660.0), files=6)
    trend.append_snapshot(tmp_path, next_minute, merge_same_minute=True)
    assert [s["files"] for s in trend.read_history(tmp_path)] == [5, 6]
    again = dict(trend.build_snapshot({"files": []}, now=661.0), files=7)
    trend.append_snapshot(tmp_path, again)
    assert [s["files"] for s in trend.read_history(tmp_path)] == [5, 6, 7]


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_symlinked_cache_directory_is_not_written_and_only_logged(tmp_path, log_records):  # noqa: F811  (the fixture)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    os.symlink(elsewhere, root / ".headrace" / "cache")
    assert trend.append_snapshot(root, _entry(1)) is False
    assert list(elsewhere.iterdir()) == []
    assert any(r.levelno == logging.WARNING and "history.jsonl" in r.getMessage() for r in log_records)
    assert all(str(tmp_path) not in r.getMessage() for r in log_records)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_symlinked_history_file_is_neither_followed_nor_overwritten(tmp_path):
    outside = tmp_path / "outside.jsonl"
    outside.write_text(json.dumps(_entry(1, files=99)) + "\n", encoding="utf-8")
    root = tmp_path / "proj"
    (root / HISTORY).parent.mkdir(parents=True)
    os.symlink(outside, root / HISTORY)
    assert trend.read_history(root) == []
    trend.append_snapshot(root, _entry(2, files=3))
    assert json.loads(outside.read_text(encoding="utf-8"))["files"] == 99
    assert not (root / HISTORY).is_symlink()
    assert [s["files"] for s in trend.read_history(root)] == [3]


def test_the_docstring_names_every_family_with_function_lengths():
    """functions_over_limit counts the functions of every family function_definitions_by_file covers
    (FUNCTION_LENGTH_FAMILIES), not only Python and JS/TS (low finding of 2026-11-20). Planted change: the old
    wording back"""
    doc = " ".join(trend.build_snapshot.__doc__.split())
    assert "Python, and JS/TS with tree-sitter" not in doc
    assert "of every language family whose function lengths the scan measures (FUNCTION_LENGTH_FAMILIES)" in doc
