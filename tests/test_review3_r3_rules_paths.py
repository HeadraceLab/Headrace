"""Round-3 leftover fix R3R-3: for paths where file-system probing fails (file name too long, directory without permissions, etc.), check_new_code,
pre_flight_check and the CLI all return an error-level violation or an error exit code instead of raising, and the message contains no absolute path."""
import json
import os
import sys

import pytest

from headrace import Headrace, cli, cli_commands
from headrace.checkers.coverage import TestCoverageChecker as CoverageChecker
from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool

LONG_NAME = "x" * 300 + ".py"
# A single path component longer than 255 characters: too long on every common file system
# CJK fixture: a component of 256 multi-byte (three-byte UTF-8) characters must be rejected as well
BAD_PATHS = [LONG_NAME, "a" * 300 + "/b.py", "pkg/" + "y" * 300 + ".js", "pkg/" + "中" * 256 + ".py"]
# No component is too long, but the whole path exceeds the POSIX limit (4096 bytes on Linux, 1024 on macOS)
DEEP_PATH = "/".join(["d" * 200] * 25) + "/m.py"
needs_posix_permissions = pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="requires POSIX permission bits and a non-root user")


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def locked(project):
    """A directory with no permissions at all (restored after the test so the temporary directory can be removed)"""
    path = project / "locked"
    path.mkdir()
    (path / "a.py").write_text("x = 1\n", encoding="utf-8")
    path.chmod(0)
    yield path
    path.chmod(0o755)


def _assert_error_result(result, root):
    assert result.go_ahead is False and result.risk_level == "high"
    errors = [v for v in result.violations if v.severity == "error"]
    assert errors, result.violations
    for v in result.violations:
        assert str(root) not in v.message and str(root) not in v.suggestion, v


# ---------- check_new_code and the tools ----------

@pytest.mark.parametrize("path", BAD_PATHS)
def test_check_new_code_with_an_overlong_path_returns_an_error(project, path):
    result = Headrace(str(project)).check_new_code(path, "x = 1\n")
    _assert_error_result(result, project)


@pytest.mark.skipif(os.name == "nt", reason="Windows has no uniform whole-path limit")
def test_check_new_code_with_an_overlong_deep_path_returns_an_error(project):
    _assert_error_result(Headrace(str(project)).check_new_code(DEEP_PATH, "x = 1\n"), project)


@pytest.mark.parametrize("path", BAD_PATHS)
def test_overlong_names_are_rejected_even_if_the_os_reports_them_as_missing(project, monkeypatch, path):
    # Some platforms report an over-long file name as "does not exist" (Windows with long-path support off): component length is checked separately, so the result does not depend on the platform
    from headrace import core

    def missing(target, *args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(core.os, "lstat", missing)
    result = Headrace(str(project)).check_new_code(path, "x = 1\n")
    _assert_error_result(result, project)
    assert [v.type for v in result.violations] == ["path"]


def test_a_component_of_exactly_255_characters_is_not_rejected_by_length(project, monkeypatch):
    from headrace import core

    def missing(target, *args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(core.os, "lstat", missing)
    result = Headrace(str(project)).check_new_code("pkg/" + "x" * 252 + ".py", "def run():\n    return 1\n")
    assert "path" not in [v.type for v in result.violations]


@pytest.mark.parametrize("tool", [PreFlightCheckTool, CheckNewCodeTool])
def test_tools_with_an_overlong_path_return_a_blocking_result(project, tool):
    result = tool().execute_tool(Headrace(str(project)), {"file_path": LONG_NAME, "code": "x = 1\n"})
    assert result["go_ahead"] is False
    assert "error" in [v["severity"] for v in result["violations"]]


def test_check_new_code_does_not_depend_on_the_coverage_checker(project):
    # An unusable path is caught at the entry point, regardless of whether the test-coverage check is enabled
    (project / ".headrace").mkdir()
    (project / ".headrace" / "rules.yaml").write_text("test_presence:\n  enabled: false\n", encoding="utf-8")
    guard = Headrace(str(project))
    assert guard._checker.test_checker.enabled is False
    for path in BAD_PATHS + ["a" * 300 + "/__init__.py"]:
        result = guard.check_new_code(path, "x = 1\n")
        _assert_error_result(result, project)
        assert [v.type for v in result.violations] == ["path"]


@needs_posix_permissions
def test_check_new_code_in_an_unreadable_directory_returns_an_error(project, locked):
    result = Headrace(str(project)).check_new_code("locked/b.py", "x = 1\n")
    _assert_error_result(result, project)


@needs_posix_permissions
def test_coverage_checker_reports_a_failed_probe_as_an_error(project, locked):
    violations = CoverageChecker(project, "python", gitignore=None).check("locked/b.py")
    assert [(v.type, v.severity) for v in violations] == [("path", "error")]
    assert violations[0].file == "locked/b.py"
    assert str(project) not in violations[0].message


def test_a_test_name_that_would_be_too_long_counts_as_missing(project):
    # The source file itself is valid (a 253-character file name); only test_<name>.py exceeds the file-name limit. Such a test cannot exist,
    # so it is treated as "no test" (info) and must not block an otherwise normal file
    name = "pkg/" + "z" * 250 + ".py"
    try:
        (project / name).write_text("def run():\n    return 1\n", encoding="utf-8")
    except OSError:
        pytest.skip("the path limit on this platform cannot fit a 253-character file name")
    assert [(v.type, v.severity) for v in CoverageChecker(project, "python", gitignore=None).check(name)] == [("test_presence", "info")]
    result = Headrace(str(project)).check_file(name)
    assert [v.type for v in result.violations] == ["test_presence"]
    assert result.go_ahead is True


def test_a_symlink_loop_named_like_a_test_counts_as_missing(project):
    loop = project / "pkg" / "test_loop.py"
    try:
        os.symlink(loop.name, loop)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links")
    result = Headrace(str(project)).check_new_code("pkg/loop.py", "def run():\n    return 1\n")
    assert [v.type for v in result.violations] == ["test_presence"]
    assert result.go_ahead is True


def test_existing_tests_are_still_found(project):
    (project / "pkg" / "test_ok.py").write_text("def test_ok():\n    pass\n", encoding="utf-8")
    assert CoverageChecker(project, "python", gitignore=None).check("pkg/ok.py") == []


# ---------- CLI ----------

@pytest.mark.parametrize("command", ["check", "report"])
def test_cli_with_an_overlong_path_exits_with_an_error(project, monkeypatch, capsys, command):
    code, out = run([command, LONG_NAME], monkeypatch, capsys, project)
    assert code == 2, out
    assert "error" in out and "Traceback" not in out
    assert str(project) not in out


@needs_posix_permissions
@pytest.mark.parametrize("command", ["check", "report"])
@pytest.mark.parametrize("target", ["locked/a.py", "locked"])
def test_cli_with_an_unreadable_path_exits_with_an_error(project, locked, monkeypatch, capsys, command, target):
    code, out = run([command, target], monkeypatch, capsys, project)
    assert code == 2, out
    assert "error" in out


def test_cli_report_to_an_unwritable_output_exits_with_an_error(project, monkeypatch, capsys):
    code, out = run(["report", ".", "--format", "json", "--output", "pyproject.toml/report.json"],
                    monkeypatch, capsys, project)
    assert code == 2, out
    assert "error" in out


def test_cli_report_to_a_writable_output_still_works(project, monkeypatch, capsys):
    code, out = run(["report", ".", "--format", "json", "--output", "out/report.json"], monkeypatch, capsys, project)
    assert code == 0, out
    assert json.loads((project / "out" / "report.json").read_text(encoding="utf-8"))["files"]


@pytest.mark.parametrize("changed", [
    pytest.param([LONG_NAME], marks=pytest.mark.skipif(
        os.name == "nt", reason="on Windows an over-long file name probes as missing (git cannot list such files either)")),
    pytest.param(["locked/a.py"], marks=pytest.mark.skipif(
        os.name == "nt", reason="requires POSIX permission bits (WM-3: the case's own mark)"))])
def test_pre_commit_blocks_a_file_that_cannot_be_probed(project, monkeypatch, capsys, request, changed):
    if changed == ["locked/a.py"]:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            pytest.skip("requires a non-root user")
        request.getfixturevalue("locked")
    monkeypatch.setattr(cli_commands, "_get_git_changed_files", lambda staged: list(changed))
    monkeypatch.setattr(cli_commands, "_git_toplevel", lambda: project)
    monkeypatch.setattr(cli_commands, "_read_staged_blobs", lambda root, paths: {})  # as of a content git does not hold
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, project)
    assert code == 1, out
    assert changed[0] in out
