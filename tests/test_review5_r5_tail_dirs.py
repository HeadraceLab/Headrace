"""Review round 5, r5-tail B-2: a directory path is an error violation in the Python API and the CLI
alike, and the tool layer uses only public interfaces.

Round 4's FA-22 blocked directories only in the MCP tool layer; CoreChecker.check_new_code and
Headrace.check_new_code (which the enforcement layer also goes through) still passed paths such as "."
and "src" as "not a source file".
"""
import ast
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckDependencyTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
BROKEN = "def BadName(:\n"
FINE = "def good_name():\n    return 1\n"
DIRECTORY_PATHS = [".", "./", "src", "src/", "./src", "src/pkg", "src\\pkg", "src\\pkg\\", "SRC/../src",
                   "new_dir/", "src/./pkg/.", "src//", "src/pkg/../../src"]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "ok.py").write_text(FINE, encoding="utf-8")
    return root


def _assert_directory_error(result):
    assert result.go_ahead is False, result.summary
    assert result.risk_level == "high"
    assert result.summary.startswith("❌")
    path_errors = [v for v in result.violations if v.type == "path" and v.severity == "error"]
    assert path_errors and "directory" in path_errors[0].message, result.violations
    return path_errors[0]


@pytest.mark.parametrize("file_path", DIRECTORY_PATHS)
@pytest.mark.parametrize("code", [BROKEN, FINE])
def test_guard_check_new_code_rejects_directories(project, file_path, code):
    _assert_directory_error(Headrace(str(project)).check_new_code(file_path, code))


@pytest.mark.parametrize("file_path", DIRECTORY_PATHS)
def test_core_checker_check_new_code_rejects_directories(project, file_path):
    guard = Headrace(str(project))
    checker = guard._checker  # test CoreChecker itself (the Python API layer)
    _assert_directory_error(checker.check_new_code(file_path, FINE, guard.project_map))


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_absolute_root_subdirectory_and_directory_link(project):
    guard = Headrace(str(project))
    targets = [str(project), str(project) + os.sep, str(project / "src")]
    try:
        os.symlink(str(project / "src" / "pkg"), str(project / "alias"), target_is_directory=True)
        targets.append("alias")
    except (OSError, NotImplementedError):
        pass
    for target in targets:
        violation = _assert_directory_error(guard.check_new_code(target, FINE))
        assert not os.path.isabs(violation.file), violation.file


def test_root_is_reported_as_dot(project):
    violation = _assert_directory_error(Headrace(str(project)).check_new_code(".", FINE))
    assert violation.file == "."


def test_file_with_trailing_slash_is_a_path_error(project):
    """A trailing / denotes a directory: it cannot be written as a file"""
    _assert_directory_error(Headrace(str(project)).check_new_code("src/pkg/ok.py/", FINE))


@pytest.mark.parametrize("file_path", ["src/pkg/new.py", "src/pkg/ok.py", "new_dir/new.py", "README.md"])
def test_file_paths_are_checked_normally(project, file_path):
    result = Headrace(str(project)).check_new_code(file_path, FINE)
    assert result.go_ahead is True, result.summary
    assert not [v for v in result.violations if v.type == "path"]


def test_parse_errors_on_files_are_unchanged(project):
    result = Headrace(str(project)).check_new_code("src/pkg/new.py", BROKEN)
    assert result.go_ahead is False
    assert {v.type for v in result.violations} >= {"parse_error"}
    assert not [v for v in result.violations if v.type == "path"]


def test_violation_callback_sees_the_directory_error(project):
    guard = Headrace(str(project))
    seen = []
    guard.set_violation_callback(seen.append)
    guard.check_new_code("src", FINE)
    assert [v.type for v in seen] == ["path"]


@pytest.mark.parametrize("tool_class", [CheckNewCodeTool, PreFlightCheckTool])
def test_tools_and_api_agree_on_directories(project, tool_class):
    guard = Headrace(str(project))
    for file_path in ("src", "./", "new_dir/"):
        api = guard.check_new_code(file_path, FINE)
        tool = tool_class().execute(guard, {"file_path": file_path, "code": FINE})
        assert tool["go_ahead"] is api.go_ahead is False
        assert tool["risk_score"] == api.risk_score
        assert [v["message"] for v in tool["violations"]] == [v.message for v in api.violations]


def test_enforcement_check_blocks_a_directory_target(project):
    """The enforcement layer decides via guard.check_new_code: a directory does not pass there either"""
    result = EnforcementCheckTool().execute(Headrace(str(project)), {"file_path": "src", "content": FINE})
    assert result["passed"] is False and result["action_taken"] == "blocked"


def test_check_dependency_tool_still_works_through_public_interface(project):
    result = CheckDependencyTool().execute(Headrace(str(project)),
                                           {"source": "src/views/a.py", "target": "src/repositories/b.py"})
    assert result["source_layer"] == "views" and result["target_layer"] == "repositories"
    assert result["is_forbidden"] is True
    result = CheckDependencyTool().execute(Headrace(str(project)), {"source": "../x.py", "target": "os"})
    assert "outside the project directory" in result["error"]


# -- The tool layer does not access private attributes of the Headrace instance or checkers (CLI commands: see test_review5_r5_tail_bytes.py) --

def _private_accesses(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_") and not node.attr.startswith("__"):
            base = node.value
            if isinstance(base, ast.Name) and base.id in ("self", "cls"):
                continue
            found.append(f"{path.name}:{node.lineno} .{node.attr}")
    return found


@pytest.mark.parametrize("path", sorted((SRC / "tools").glob("*.py")), ids=lambda p: p.name)
def test_tools_do_not_access_private_attributes(path):
    assert _private_accesses(path) == []


def test_guard_exposes_the_public_helpers(project):
    guard = Headrace(str(project))
    assert guard.normalize_path("./src/pkg/ok.py") == ("src/pkg/ok.py", None)
    rel, error = guard.normalize_path("../outside.py")
    assert rel is None and error.type == "path" and error.severity == "error"
    result = guard.make_result("src/pkg/ok.py", [])
    assert result.go_ahead is True and result.risk_level == "low"
    assert guard.go_ahead_threshold == 60
    assert guard.dep_checker.layer_of("src/views/a.py") == "views"
    assert guard.dep_checker.forbidden_layers("views") == ["repositories"]


# -- CLI check: a path that is neither a directory nor a regular file is reported by the single-file check, not passed as a directory --

def _run_cli(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = cli.main()
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform does not support named pipes")
def test_cli_check_on_a_fifo_is_an_error(project, monkeypatch, capsys):
    os.mkfifo(str(project / "pipe.py"))
    monkeypatch.chdir(project)
    code, out, err = _run_cli(monkeypatch, capsys, "check", "pipe.py", "--format", "json")
    assert code == 1, (out, err)
    assert "cannot read directory" not in err
    data = json.loads(out)
    assert data["go_ahead"] is False
    assert any(v["type"] == "file" and v["severity"] == "error" for v in data["violations"]), data


@pytest.mark.parametrize("target", [".", "src", "src/"])
def test_cli_check_on_directories_still_uses_directory_mode(project, monkeypatch, capsys, target):
    monkeypatch.chdir(project)
    code, out, err = _run_cli(monkeypatch, capsys, "check", target, "--format", "json")
    assert code == 0, (out, err)
    data = json.loads(out)
    assert [r["file"] for r in data["files"]] == ["src/pkg/ok.py"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform does not support named pipes")
def test_cli_report_on_a_fifo_lists_it_as_a_failed_file(project, monkeypatch, capsys):
    """report and check treat the same path consistently: a named pipe is a file that does not pass, not an unreadable directory"""
    os.mkfifo(str(project / "pipe.py"))
    monkeypatch.chdir(project)
    code, out, err = _run_cli(monkeypatch, capsys, "report", "pipe.py", "--format", "json")
    assert code == 0, (out, err)
    assert "cannot read directory" not in err
    data = json.loads(out)
    assert [(f["file"], f["go_ahead"]) for f in data["files"]] == [("pipe.py", False)]
    assert data["summary"]["go_ahead"] is False
