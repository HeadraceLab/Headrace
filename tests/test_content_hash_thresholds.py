"""The scan hashes only the functions that meet duplication.content.min_lines and min_tokens, and both thresholds are
part of the key of a cached entry (decisions, Addendum 6: rework R2)

The rules file's thresholds reach the scan (Headrace sets them on its ProjectScanning); a function below either takes no
part and gets no record. The key carries ":ch:<min_lines>:<min_tokens>" (":ch:off" when the
body check is off, and the scan then hashes nothing), so an entry cached under other thresholds is read and hashed
again by itself.
"""
import os
import time

import pytest

from headrace import content_hash, scanning
from headrace.content_hash import function_hashes
from headrace import Headrace


def _function(name, statements):
    body = "".join(f"    value_{i} = source.items[{i}] + other.count * {i}\n" for i in range(statements))
    return f"def {name}(source, other):\n" + body + "    return value_0\n"


SHORT = _function("short", 4)      # 6 lines, 4 + 6 * 13 tokens
MEDIUM = _function("medium", 8)    # 10 lines


def _old(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def _names(project_map):
    return sorted(record[0] for entry in project_map["files"] for record in entry.get("content_hashes") or [])


# ---------- function_hashes ----------

def test_function_hashes_leaves_out_what_misses_a_threshold_without_normalising_it(monkeypatch):
    code = SHORT + MEDIUM
    ranges = [("short", 1, 6), ("medium", 7, 10)]
    calls = []
    real = content_hash._normalise
    monkeypatch.setattr(content_hash, "_normalise", lambda *args: calls.append(args[2]) or real(*args))
    assert [record[0] for record in function_hashes(code, "python", ranges, min_lines=8).records] == ["medium"]
    assert calls == ["medium"]
    tokens = function_hashes(code, "python", ranges).records[1][3]
    assert function_hashes(code, "python", ranges, min_tokens=tokens + 1).records == []
    assert [record[0] for record in function_hashes(code, "python", ranges).records] == ["short", "medium"]


def test_thresholds_below_the_floors_count_as_the_floors():
    code = "def tiny(a):\n    b = a\n    return b\n"
    assert function_hashes(code, "python", [("tiny", 1, 3)], min_lines=1, min_tokens=1).records == []


# ---------- the scan and the key ----------

def test_the_scan_records_only_the_eligible_functions(tmp_path):
    _old(tmp_path / "a.py", SHORT + MEDIUM)
    scan = scanning.ProjectScanning(tmp_path, "python", gitignore=None)
    assert scan.content_thresholds == (8, 40)
    assert _names(scan.project_map) == ["medium"]
    lowered = scanning.ProjectScanning(tmp_path / "x", "python", gitignore=None)
    _old(tmp_path / "x" / "a.py", SHORT + MEDIUM)
    lowered.content_thresholds = (4, 20)
    assert _names(lowered.project_map) == ["medium", "short"]


def test_the_key_changes_with_the_thresholds(tmp_path):
    scan = scanning.ProjectScanning(tmp_path, "python", gitignore=None)
    seen = set()
    for thresholds in ((8, 40), (5, 40), (8, 25), None):
        scan.content_thresholds = thresholds
        seen.add(scan._entry_key())
    assert len(seen) == 4
    scan.content_thresholds = (8, 40)
    assert ":ch:8:40" in scan._entry_key()
    scan.content_thresholds = None
    assert ":ch:off" in scan._entry_key()


def test_a_threshold_change_after_a_read_makes_the_next_read_start_over(tmp_path):
    _old(tmp_path / "a.py", SHORT + MEDIUM)
    scan = scanning.ProjectScanning(tmp_path, "python", gitignore=None)
    assert _names(scan.project_map) == ["medium"]
    scan.content_thresholds = (4, 20)
    assert _names(scan.project_map) == ["medium", "short"]
    scan.content_thresholds = (8, 40)
    assert _names(scan.project_map) == ["medium"]

@pytest.mark.parametrize("parallel", [False, True])
def test_an_entry_cached_under_other_thresholds_is_read_and_hashed_again(tmp_path, parallel):
    _old(tmp_path / "a.py", SHORT + MEDIUM)

    def scan(thresholds):
        scanner = scanning.ProjectScanning(tmp_path, "python", gitignore=None)
        scanner.content_thresholds = thresholds
        return scanner.scan_parallel() if parallel else scanner.project_map

    assert _names(scan((8, 40))) == ["medium"]
    assert _names(scan((4, 20))) == ["medium", "short"]
    assert _names(scan(None)) == []
    assert _names(scan((8, 40))) == ["medium"]


# ---------- the rules file ----------

def _project(tmp_path, content):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n" + content, encoding="utf-8")
    _old(tmp_path / "src" / "a.py", SHORT + MEDIUM)
    return Headrace(str(tmp_path))


def test_the_rules_file_thresholds_reach_the_scan(tmp_path):
    guard = _project(tmp_path, "    min_lines: 5\n    min_tokens: 30\n")
    assert _names(guard.project_map) == ["medium", "short"]


def test_the_body_check_off_hashes_nothing(tmp_path):
    guard = _project(tmp_path, "    enabled: false\n")
    entries = guard.project_map["files"]
    assert entries and all("content_hashes" not in entry and "test_code" not in entry for entry in entries)
