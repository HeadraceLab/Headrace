"""A file that could not be checked and the baseline (queue row AZL-13, ruling U2 of 2026-11-20).

A result that holds a `file` or a `path` violation is judged as a file that does not parse is (rework B3-2): as
without a baseline, every finding of it counts; a baseline entry of these types matches nothing; headrace baseline
records no such finding and names the files it left out. Before, a baseline taken while a file could not be read
knew its `file` finding, and headrace check then passed the file (risk score 0) without ever reading it."""
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.baseline import render
from headrace.cli_baseline import UNCHECKED_LEFT_OUT

LOCKED = "pkg/locked.py"
READ_ERROR = "cannot read file: pkg/locked.py (Permission denied)"
ERROR_REASON = "error-level violations exist"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def locked(tmp_path, monkeypatch):
    """A project whose pkg/locked.py raises PermissionError when read (as a mode-000 file does)"""
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg" / "ok.py", "x = 2\n")
    write(root / LOCKED, "x = 1\n")
    real = os.open

    def refuse(path, *args, **kwargs):  # the open of the one reader of repository files (line R-C)
        if os.path.basename(os.fspath(path)) == "locked.py":
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **kwargs)
    monkeypatch.setattr(os, "open", refuse)
    monkeypatch.chdir(root)
    return root


def _write_baseline(root, entries):
    write(root / ".headrace" / "baseline.json", render(entries, {}, "2026-11-20T00:00:00Z"))


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


READ_ENTRY = {"file": LOCKED, "type": "file", "subject": READ_ERROR, "severity": "error"}


def test_a_known_file_finding_no_longer_passes_the_command_line_gate(locked, monkeypatch, capsys):
    """Fact 4 of the brief: the baseline headrace baseline wrote on main while the file could not be read"""
    _write_baseline(locked, [READ_ENTRY])
    code, out = _run(monkeypatch, capsys, "check", LOCKED)
    assert code == 1
    assert "Risk score: 100/100" in out.splitlines() and "Points: file 100" in out.splitlines()
    code, out = _run(monkeypatch, capsys, "check", LOCKED, "--format", "json")
    data = json.loads(out)
    assert (data["risk_score"], data["score_points"], data["go_ahead"], data["block_reason"]) == (
        100, {"file": 100}, False, ERROR_REASON)


def test_a_known_file_finding_is_new_in_the_python_api(locked):
    _write_baseline(locked, [READ_ENTRY])
    result = Headrace(str(locked)).check_file(LOCKED)
    assert (result.risk_score, result.score_points, result.go_ahead, result.block_reason) == (
        100, {"file": 100}, False, ERROR_REASON)
    assert [v.baseline for v in result.violations] == ["new"]


@pytest.mark.parametrize("kind", ["file", "path"])
def test_an_entry_of_these_types_matches_nothing(locked, kind):
    _write_baseline(locked, [{"file": "pkg/ok.py", "type": kind, "subject": "m", "severity": "error"}])
    result = Headrace(str(locked)).check_file("pkg/ok.py")
    assert result.baseline["fixed"] == 0 and result.baseline["known"] == 0


def test_a_result_with_a_path_violation_counts_every_finding(locked, monkeypatch):
    """A failed test-file probe adds a path violation to an ordinary result: its other findings count as well"""
    _write_baseline(locked, [{"file": "pkg/ok.py", "type": "naming", "severity": "info",
                              "subject": "constant name 'x' does not follow the naming convention"}])
    guard = Headrace(str(locked))
    assert [v.baseline for v in guard.check_file("pkg/ok.py").violations if v.type == "naming"] == ["known"]

    def fail(*args, **kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(guard._checker.test_checker, "_has_test", fail)
    result = guard.check_file("pkg/ok.py")
    assert sorted(v.type for v in result.violations) == ["naming", "path"]
    assert {v.baseline for v in result.violations} == {"new"}
    assert (result.risk_score, result.score_points) == (100, {"path": 100, "naming": 5})


def test_headrace_baseline_records_no_file_finding_and_says_so(locked, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "baseline")
    assert code == 0
    entries = json.loads((locked / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert entries and not any(entry["type"] in ("file", "path") for entry in entries)
    assert UNCHECKED_LEFT_OUT.format(count="1 file or path error", files=LOCKED) in out.splitlines()


def test_headrace_baseline_force_leaves_the_old_entries_of_such_a_file(locked, monkeypatch, capsys):
    """As for a parse error: the file was not fully checked, so --force keeps its old entries and says so"""
    old = {"file": LOCKED, "type": "naming", "severity": "info",
           "subject": "constant name 'x' does not follow the naming convention"}
    _write_baseline(locked, [old])
    code, out = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0
    entries = json.loads((locked / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert [entry for entry in entries if entry["file"] == LOCKED] == [old]
    assert UNCHECKED_LEFT_OUT.format(count="1 file or path error", files=LOCKED) in out.splitlines()


@pytest.mark.parametrize("mode", ["--update", "--force"])
def test_the_untouched_line_names_the_file_or_path_error(locked, monkeypatch, capsys, mode):
    """Rework RU1: the line about files not fully checked names the reason that holds for such a file"""
    _write_baseline(locked, [{"file": LOCKED, "type": "naming", "severity": "info",
                              "subject": "constant name 'x' does not follow the naming convention"}])
    code, out = _run(monkeypatch, capsys, "baseline", mode)
    assert code == 0
    assert ("left the entries of 1 file as they were: it was not fully checked in this run (a parse error, a file or "
            f"path error, or a skipped check): {LOCKED}") in out.splitlines()


def test_config_says_such_a_file_is_not_fully_checked():
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("it has no parse error, no `file` or `path` violation (the file could be read and every path its check "
            "needs could be used), and no note says") in config
