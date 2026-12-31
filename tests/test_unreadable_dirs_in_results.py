"""Unreadable directories in the results built on a scan (claim wo-27 of 2026-11-20): a directory that cannot be
read was reported on stderr only, so scan_project gave a smaller project with "warnings": [] and an agent saw no sign
of the files left out. The scan results now carry a warning that names the directories, which scan_project,
analyze_architecture and dependency_report give with their other warnings; stderr still reports it once.
"""
import json
import logging
import os
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools import get_all_tools

WARNING = "1 directory cannot be read; the files in it were not scanned: src/locked"

needs_posix_permissions = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="requires POSIX directory permissions (root is not restricted by permissions)")


@pytest.fixture
def locked_project(tmp_path):
    for rel, text in {"pyproject.toml": "", "src/app.py": "def run():\n    return 1\n",
                      "src/locked/hidden.py": "def hidden():\n    return 1\n"}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    locked = tmp_path / "src" / "locked"
    locked.chmod(0)
    yield tmp_path
    locked.chmod(0o755)


def _run(guard: Headrace, name: str, arguments: dict) -> dict:
    tool = next(t for t in get_all_tools() if t.get_name() == name)
    result = tool.execute_tool(guard, arguments)
    return json.loads(result) if isinstance(result, str) else result


@needs_posix_permissions
def test_scan_project_gives_the_warning(locked_project):
    result = _run(Headrace(str(locked_project)), "scan_project", {})
    assert WARNING in result["warnings"], result["warnings"]


@needs_posix_permissions
def test_the_full_scan_results_give_the_warning(locked_project):
    result = _run(Headrace(str(locked_project)), "scan_project", {"detail": "full"})
    assert WARNING in result["warnings"]


@needs_posix_permissions
@pytest.mark.parametrize("name", ["analyze_architecture", "dependency_report"])
def test_the_other_scan_based_results_give_the_warning(locked_project, name):
    result = _run(Headrace(str(locked_project)), name, {})
    assert WARNING in result["warnings"], result


@needs_posix_permissions
def test_stderr_reports_the_directory_once(locked_project, caplog):
    guard = Headrace(str(locked_project))
    with caplog.at_level("WARNING", logger="headrace"):
        guard.project_map
        guard.project_map
    messages = [record.getMessage() for record in caplog.records
                if record.levelno >= logging.WARNING and "src/locked" in record.getMessage()]
    assert len(messages) == 1, messages


def test_a_readable_project_has_no_such_warning(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    result = _run(Headrace(str(tmp_path)), "scan_project", {})
    assert not [line for line in result["warnings"] if "cannot be read" in line]


def test_the_readme_says_so():
    text = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("a directory that cannot be read gives a warning that names it and says that the files in it were not "
            "scanned, in the warnings of `scan_project`, `analyze_architecture`, and `dependency_report`") in text
