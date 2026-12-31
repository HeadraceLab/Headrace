"""A file name that holds a backslash on macOS or Linux is checked under its real name (rulings V5 and V5b of the
follow-up round of 2026-11-13): on the way from the scan's file list to the check (headrace check .) and in the
single-file entry of an existing file (check_file, check_bytes, headrace check <file>), a path
names the file of exactly that name when such a file exists; otherwise a backslash is read as a separator, as
before, and it always is where the platform's separator is the backslash. check_new_code keeps reading a backslash
as a separator, as safe_write does, so the file checked is the file written; every MCP tool argument reads it as a
separator (Q6 row c, ruling 4 of 2026-11-25)."""
import json
import os
import sys

import pytest

from headrace import Headrace
from headrace.checkers import path_globs
from headrace.cli import main

posix_only = pytest.mark.skipif(os.sep == "\\", reason="a backslash cannot be part of a file name on Windows")

NAME = "src/caf\\xe9.py"
CODE = "def run_cafe():\n    return 1\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "mod.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def named(project):
    (project / NAME).write_text(CODE, encoding="utf-8")
    return project


def _cli(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    code = main()
    return code, capsys.readouterr().out


@posix_only
def test_the_directory_check_checks_the_file_under_its_real_name(named, monkeypatch, capsys):
    code, out = _cli(named, monkeypatch, capsys, ".", "--format", "json")
    report = json.loads(out)
    assert code == 0, out
    assert NAME in [entry["file"] for entry in report["files"]]
    assert not any(v["type"] == "file" for v in report["violations"]), report["violations"]


@posix_only
def test_the_single_file_check_reads_the_real_name(named, monkeypatch, capsys):
    code, out = _cli(named, monkeypatch, capsys, NAME)
    assert code == 0, out
    assert out.splitlines()[1] == f"Check result: {NAME}"
    assert "file does not exist" not in out


@posix_only
def test_check_file_and_check_bytes_keep_the_backslash(named):
    guard = Headrace(str(named))
    result = guard.check_file(NAME)
    assert result.file == NAME and result.go_ahead is True
    assert not any(v.type == "file" for v in result.violations), result.violations
    assert guard.check_bytes(NAME, CODE.encode()).file == NAME


def test_without_a_file_of_that_name_a_backslash_separates_as_before(project):
    guard = Headrace(str(project))
    result = guard.check_file("src\\pkg\\mod.py")
    assert result.file == "src/pkg/mod.py" and result.go_ahead is True
    assert guard.check_bytes(".\\src\\pkg\\mod.py", b"x = 1\n").file == "src/pkg/mod.py"


@posix_only
def test_a_file_of_exactly_that_name_wins(project):
    (project / "src\\pkg\\mod.py").write_text("def BadName():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(project))
    assert guard.check_file("src\\pkg\\mod.py").file == "src\\pkg\\mod.py"
    assert guard.check_file("src/pkg/mod.py").file == "src/pkg/mod.py"


@posix_only
def test_the_mcp_check_file_tool_reads_a_backslash_as_a_separator(named):
    """Q6 row c reaches the tool arguments only (ruling 4 of 2026-11-25): the tool reads a backslash as a separator,
    as every path argument does, so NAME names src/caf/xe9.py, which does not exist; the directory check, the API and
    the command line find the file under its real name (the tests above)"""
    from headrace.tools.check_tools import CheckFileTool
    guard = Headrace(str(named))
    result = CheckFileTool().execute_tool(guard, {"file_path": NAME})
    assert result["file"] == "src/caf/xe9.py" and result["go_ahead"] is False, result
    assert [v["type"] for v in result["violations"]] == ["file"], result
    assert guard.check_file(NAME).file == NAME and guard.check_file(NAME).go_ahead is True
    other = CheckFileTool().execute_tool(guard, {"file_path": "src\\pkg\\mod.py"})
    assert other["file"] == "src/pkg/mod.py", other


def test_where_the_backslash_separates_it_is_read_as_a_slash(named, monkeypatch):
    """On Windows a backslash separates whatever file exists (here a file of that name exists on POSIX)"""
    project = named
    if os.sep == "/":
        (project / "src\\pkg\\mod.py").write_text("x = 2\n", encoding="utf-8")
    monkeypatch.setattr(path_globs, "BACKSLASH_SEPARATES", True)
    guard = Headrace(str(project))
    assert guard.check_bytes(".\\src\\pkg\\mod.py", b"x = 1\n").file == "src/pkg/mod.py"
    result = guard.check_file("src\\pkg\\mod.py")
    assert result.file == "src/pkg/mod.py" and result.go_ahead is True


def test_check_new_code_still_reads_a_backslash_as_a_separator(project):
    result = Headrace(str(project)).check_new_code("src\\pkg\\new.py", "def run():\n    return 1\n")
    assert result.file == "src/pkg/new.py"


def test_the_platform_rule():
    assert path_globs.BACKSLASH_SEPARATES is (os.sep == "\\")
