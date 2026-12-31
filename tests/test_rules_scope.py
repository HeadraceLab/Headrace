"""The top-level `scope` of the rules file.

scope is an optional list of globs, or one comma-separated string of them (the syntax of layer patterns: `*` stays
within one path component, `**` crosses any number of them). When it is set, only matching files take part in the scan
and in directory-mode checks; a check of a file outside the scope (check_file, check_new_code, check_bytes) runs no
checks and passes, with "file outside scope" in skipped_checks. Without scope nothing changes. An invalid value follows
section 1 of CONFIG.md: the key is dropped (no scope) with a warning.
"""
import json
import logging
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.config import ConfigManager

OUTSIDE = "file outside scope"
# Breaks the naming rules, so a check that runs reports a violation
BAD = "class bad_name:\n    pass\n"


def _project(root: Path, rules: str = None) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel in ("src/app/core.py", "scripts/tool.py", "src/app/deep/inner.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(BAD, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _scanned(root: Path):
    return sorted(entry["path"] for entry in Headrace(str(root)).scan_project()["files"])


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- reading the key ----------

def test_scope_list_is_kept(tmp_path):
    _project(tmp_path, "scope:\n  - 'src/**'\n  - 'lib/*.py'\n")
    assert ConfigManager(tmp_path).get_scope() == ["src/**", "lib/*.py"]


@pytest.mark.parametrize("text", ["", "scope: null\n"], ids=["omitted", "null"])
def test_no_scope_without_the_key(tmp_path, caplog, text):
    _project(tmp_path, text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert _warnings(caplog) == []


@pytest.mark.parametrize("text", ["scope: 5\n", "scope: {src: 1}\n", "scope: []\n", "scope: ['!gen/**': made]\n",
                                  "scope: ' , '\n"],
                         ids=["number", "mapping", "empty", "an-exclusion-with-a-note", "blank-string"])
def test_invalid_scope_is_dropped_with_a_warning(tmp_path, caplog, text):
    _project(tmp_path, text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("scope should be a non-empty list of glob patterns, ignored" in m for m in _warnings(caplog))


def test_a_non_string_scope_item_beside_a_glob_refuses_the_rules_file(tmp_path, caplog):
    """The designer's letter 7 (a) of 2026-12-22: the item 3 may have named files, which would fall out of the scope:
    the rules file cannot be loaded, its scope is not read, and the warning names the item's place"""
    _project(tmp_path, "scope: ['src/**', 3, '  ']\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope[2] at line 1 is 3, " in m
               for m in _warnings(caplog)), _warnings(caplog)


def test_an_empty_scope_item_beside_a_glob_refuses_the_rules_file(tmp_path, caplog):
    _project(tmp_path, "scope: ['src/**', '  ']\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope[2] at line 1 is '  ', " in m
               for m in _warnings(caplog)), _warnings(caplog)


# ---------- scan ----------

def test_scan_collects_only_files_in_scope(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    assert _scanned(tmp_path) == ["src/app/core.py", "src/app/deep/inner.py"]


def test_single_star_does_not_cross_directories(tmp_path):
    _project(tmp_path, "scope: ['src/*/*.py']\n")
    assert _scanned(tmp_path) == ["src/app/core.py"]


def test_scan_without_scope_is_unchanged(tmp_path):
    _project(tmp_path, "")
    assert _scanned(tmp_path) == ["scripts/tool.py", "src/app/core.py", "src/app/deep/inner.py"]


# ---------- single-file entry points ----------

def _assert_outside(result, rel):
    assert result.file == rel
    assert result.violations == []
    assert result.go_ahead is True
    assert result.risk_score == 0
    assert result.skipped_checks == [OUTSIDE]


def test_check_file_outside_scope_runs_no_checks(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    _assert_outside(Headrace(str(tmp_path)).check_file("scripts/tool.py"), "scripts/tool.py")


def test_check_new_code_outside_scope_runs_no_checks(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    _assert_outside(Headrace(str(tmp_path)).check_new_code("scripts/new_tool.py", BAD), "scripts/new_tool.py")


def test_check_bytes_outside_scope_runs_no_checks(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    _assert_outside(Headrace(str(tmp_path)).check_bytes("scripts/tool.py", BAD.encode()), "scripts/tool.py")


def test_skipped_checks_lists_the_scope_note(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    assert Headrace(str(tmp_path)).skipped_checks("scripts/tool.py", BAD) == [OUTSIDE]


def test_files_in_scope_are_checked_as_usual(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    result = Headrace(str(tmp_path)).check_file("src/app/core.py")
    assert any(v.type == "naming" for v in result.violations)
    assert OUTSIDE not in result.skipped_checks


def test_path_errors_still_come_first(tmp_path):
    _project(tmp_path, "scope: ['src/**']\n")
    result = Headrace(str(tmp_path)).check_new_code("../elsewhere.py", BAD)
    assert result.go_ahead is False
    assert result.violations[0].type == "path"


def test_without_scope_every_file_is_checked(tmp_path):
    _project(tmp_path, "")
    result = Headrace(str(tmp_path)).check_file("scripts/tool.py")
    assert any(v.type == "naming" for v in result.violations)
    assert OUTSIDE not in result.skipped_checks


# ---------- directory mode ----------

def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


@pytest.mark.parametrize("command", ["check", "report"])
def test_directory_mode_checks_only_files_in_scope(tmp_path, monkeypatch, capsys, command):
    _project(tmp_path, "scope: ['src/**']\n")
    _, out = _cli([command, ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    entries = json.loads(out.out)["files"]  # a file outside the scope is listed as not checked (scope-empty)
    files = sorted(f["file"] for f in entries if f["risk_level"] != "not_checked")
    assert files == ["src/app/core.py", "src/app/deep/inner.py"]
    assert [(f["file"], f["skipped_checks"]) for f in entries if f["risk_level"] == "not_checked"] == [
        ("scripts/tool.py", [OUTSIDE])]


def test_directory_mode_without_files_in_scope_says_nothing_was_checked(tmp_path, monkeypatch, capsys):
    _project(tmp_path, "scope: ['src/**']\n")
    code, out = _cli(["check", "scripts", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out.out)
    assert [f["file"] for f in data["files"]] == ["scripts/tool.py"] and data["files_checked"] == 0
    assert ("warning: every code file under scripts is outside the scope of the rules file, nothing was checked "
            "(headrace rules check tells more)") in out.err
    assert code == 0


def test_single_file_mode_outside_scope_passes_with_the_note(tmp_path, monkeypatch, capsys):
    _project(tmp_path, "scope: ['src/**']\n")
    code, out = _cli(["check", "scripts/tool.py", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out.out)
    assert data["violations"] == []
    assert data["skipped_checks"] == [OUTSIDE]
    assert code == 0


def test_parallel_scan_collects_only_files_in_scope(tmp_path):
    from headrace.scanning import ProjectScanning
    _project(tmp_path, "scope: ['src/**']\n")
    scanning = ProjectScanning(tmp_path, gitignore=None)
    scanning.scope = ["src/**"]
    files = sorted(entry["path"] for entry in scanning.scan_parallel()["files"])
    assert files == ["src/app/core.py", "src/app/deep/inner.py"]
