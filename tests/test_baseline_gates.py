"""Baseline, design rulings 4, 5, 7 and 8 at the core (CoreChecker.make_result, the one place every gate builds its
result): a known finding scores 0 and never withholds the go-ahead, a new or worsened one counts as today, the
summary says how many known findings were not counted, and a baseline that cannot be used is never used."""
import os
import sys

import pytest

from _size_limits import FUNCTION, over
from headrace.baseline import finding_entry, render
from headrace.guard import Headrace

# one line past the range of Python's function limit (design A: asked of the product), a warning
LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(over("python", FUNCTION) - 1)) + "\n"
BAD_NAME = "\n\ndef badName():\n    return 1\n"


def _write(tmp_path, text, name="a.py"):
    (tmp_path / name).write_text(text, encoding="utf-8")


# A known error that is not a parse error (a parse error is never known, rework B3-2): a forbidden layer dependency
VIEW = "from src.repositories.r import get\n\n\ndef show():\n    return get()\n"


def _layered(root):
    (root / "src" / "views").mkdir(parents=True, exist_ok=True)
    (root / "src" / "repositories").mkdir(parents=True, exist_ok=True)
    (root / "src" / "repositories" / "r.py").write_text("def get():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views" / "v.py").write_text(VIEW, encoding="utf-8")


def _snapshot(tmp_path, *names):
    """Write .headrace/baseline.json with the current findings of the files names (no baseline in effect)"""
    guard = Headrace(str(tmp_path))
    guard._checker.baseline_enabled = False
    entries = [finding_entry(v, name) for name in names for v in guard.check_file(name).violations]
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-13T00:00:00Z"), encoding="utf-8")
    return entries


def test_known_findings_score_nothing_and_are_still_reported(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    plain = Headrace(str(tmp_path)).check_file("a.py")
    entries = _snapshot(tmp_path, "a.py")
    result = Headrace(str(tmp_path)).check_file("a.py")
    assert plain.risk_score > 0 and len(result.violations) == len(plain.violations) == len(entries)
    assert {v.baseline for v in result.violations} == {"known"}
    assert (result.risk_score, result.go_ahead, result.risk_level) == (0, True, "low")
    assert result.baseline == {"file": ".headrace/baseline.json", "known": len(entries), "new": 0, "worsened": 0,
                               "fixed": 0}


def test_the_summary_counts_only_new_and_worsened_and_names_the_known(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    known = len(_snapshot(tmp_path, "a.py"))
    _write(tmp_path, "\n\n" + LONG.replace("    x0 = 0\n", "    x0 = 0\n" + "    y = 1\n" * 8) + BAD_NAME)
    result = Headrace(str(tmp_path)).check_file("a.py")
    marks = sorted(v.baseline for v in result.violations)
    assert marks == sorted(["worsened"] + ["known"] * (known - 1))
    assert result.risk_score == 10 and result.go_ahead
    assert result.summary == (f"✅ low risk (10/100): 0 errors, 1 warning, 0 info; "
                              f"{known - 1} known findings from the baseline not counted")
    worse = next(v for v in result.violations if v.baseline == "worsened")
    assert worse.was == over("python", FUNCTION) and f"{over('python', FUNCTION) + 8} lines" in worse.message


def test_a_known_error_never_withholds_the_go_ahead_and_a_new_one_does(tmp_path):
    _layered(tmp_path)
    _snapshot(tmp_path, "src/views/v.py")
    result = Headrace(str(tmp_path)).check_file("src/views/v.py")
    assert "dependency" in [v.type for v in result.violations]
    assert {v.baseline for v in result.violations} == {"known"}
    assert result.go_ahead and result.risk_score == 0
    (tmp_path / "src" / "views" / "w.py").write_text(VIEW, encoding="utf-8")
    other = Headrace(str(tmp_path)).check_file("src/views/w.py")
    assert not other.go_ahead and {v.baseline for v in other.violations} == {"new"}


def test_new_code_is_matched_against_the_entries_of_its_target_path(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    _snapshot(tmp_path, "a.py")
    guard = Headrace(str(tmp_path))
    same = guard.check_new_code("a.py", LONG + BAD_NAME + "\n\ndef otherName():\n    return 2\n")
    assert sorted(v.baseline for v in same.violations).count("new") == 1
    elsewhere = guard.check_new_code("b.py", LONG)
    assert {v.baseline for v in elsewhere.violations} == {"new"}
    staged = guard.check_bytes("a.py", (LONG + BAD_NAME).encode())
    assert {v.baseline for v in staged.violations} == {"known"} and staged.risk_score == 0


def test_without_a_baseline_nothing_is_marked_and_no_key_is_added(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    result = Headrace(str(tmp_path)).check_file("a.py")
    assert "baseline" not in result.__dict__
    assert all("baseline" not in v.__dict__ and "was" not in v.__dict__ for v in result.violations)
    assert "known finding" not in result.summary


def _unusable(tmp_path, content):
    _write(tmp_path, LONG + BAD_NAME)
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    target = tmp_path / ".headrace" / "baseline.json"
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        content(target)
    return Headrace(str(tmp_path)).check_file("a.py")


@pytest.mark.parametrize("content, reason", [
    (b"{not json", "not valid JSON"),
    (b"\xff\xfe", "not valid JSON"),
    (b"[]", "not a Headrace baseline (no headrace_baseline key)"),
    (b'{"headrace_baseline": 5, "findings": []}', "format version 5, this Headrace reads versions 2, 3 and 4"),
    (b'{"headrace_baseline": 1, "findings": []}', "format version 1, this Headrace reads versions 2, 3 and 4"),
    (b'{"headrace_baseline": true, "findings": []}', "format version true, this Headrace reads versions 2, 3 and 4"),
    (b'{"headrace_baseline": 4, "findings": [], "files": []}', "files should be an object of strings"),
    (b'{"headrace_baseline": 2, "findings": {}}', "findings should be a list"),
    (b'{"headrace_baseline": 2, "findings": [{"file": "a.py", "type": "size", "subject": "file", "severity": "x"}]}',
     "entry 1 is malformed (severity should be info, warning or error)"),
    (b'{"headrace_baseline": 2, "findings": [{"file": "a.py", "type": "size", "subject": "file", "severity": "info",'
     b' "measure": "5"}]}', "entry 1 is malformed (measure should be a whole number)"),
    (b'{"headrace_baseline": 2, "findings": [7]}', "entry 1 is malformed (not an object)"),
    (lambda target: target.mkdir(), "cannot be read (not a regular file)"),
])
def test_a_baseline_that_cannot_be_used_is_not_used(tmp_path, content, reason):
    result = _unusable(tmp_path, content)
    note = f"baseline (.headrace/baseline.json cannot be used: {reason}; every finding is counted)"
    assert result.skipped_checks[-1] == note
    assert "baseline" not in result.__dict__ and all("baseline" not in v.__dict__ for v in result.violations)
    assert result.risk_score == 25 and "known finding" not in result.summary


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_symlinked_baseline_is_not_used(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    _snapshot(tmp_path, "a.py")
    real = tmp_path / ".headrace" / "real.json"
    os.replace(tmp_path / ".headrace" / "baseline.json", real)
    os.symlink(real, tmp_path / ".headrace" / "baseline.json")
    result = Headrace(str(tmp_path)).check_file("a.py")
    assert result.risk_score == 25 and result.skipped_checks[-1].startswith(
        "baseline (.headrace/baseline.json cannot be used: cannot be read (")


def test_the_baseline_is_read_again_when_its_file_changes(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    guard = Headrace(str(tmp_path))
    assert guard.check_file("a.py").risk_score == 25
    _snapshot(tmp_path, "a.py")
    assert guard.check_file("a.py").risk_score == 0
    (tmp_path / ".headrace" / "baseline.json").write_text("{", encoding="utf-8")
    assert guard.check_file("a.py").risk_score == 25


def _rules(tmp_path, text):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def test_the_rules_key_switches_the_baseline_off_or_names_another_file(tmp_path):
    _write(tmp_path, LONG + BAD_NAME)
    _snapshot(tmp_path, "a.py")
    _rules(tmp_path, "baseline:\n  enabled: false\n")
    off = Headrace(str(tmp_path)).check_file("a.py")
    assert off.risk_score == 25 and "baseline" not in off.__dict__
    os.replace(tmp_path / ".headrace" / "baseline.json", tmp_path / "known.json")
    _rules(tmp_path, "baseline:\n  file: known.json\n")
    moved = Headrace(str(tmp_path)).check_file("a.py")
    assert moved.risk_score == 0 and moved.baseline["file"] == "known.json"


@pytest.mark.parametrize("text, reason", [
    ("baseline: yes\n", "it should be a mapping"),
    ("baseline:\n  enabled: maybe\n", "baseline.enabled should be true or false"),
    ("baseline:\n  file: ../outside.json\n", "baseline.file should be a path inside the project"),
    ("baseline:\n  file: /etc/x.json\n", "baseline.file should be a path inside the project"),
])
def test_a_rules_key_that_cannot_be_used_counts_every_finding(tmp_path, text, reason):
    _write(tmp_path, LONG + BAD_NAME)
    _snapshot(tmp_path, "a.py")
    _rules(tmp_path, text)
    result = Headrace(str(tmp_path)).check_file("a.py")
    assert result.risk_score == 25
    assert result.skipped_checks[-1] == (f"baseline (the rules key baseline cannot be used: {reason}; "
                                         "every finding is counted)")


@pytest.mark.parametrize("usable", [True, False])
def test_a_result_no_check_ran_for_stays_not_checked(tmp_path, usable):
    _write(tmp_path, LONG + BAD_NAME)
    _snapshot(tmp_path, "a.py")
    if not usable:
        (tmp_path / ".headrace" / "baseline.json").write_text("{", encoding="utf-8")
    _write(tmp_path, "# notes\n", "README.md")
    _rules(tmp_path, "ignore_patterns: []\n")
    result = Headrace(str(tmp_path)).check_file("README.md")
    assert result.risk_level == "not_checked" and result.summary.startswith("⏭️")
    assert "baseline" not in result.__dict__ and not any(n.startswith("baseline (") for n in result.skipped_checks)
