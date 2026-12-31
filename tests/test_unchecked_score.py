"""The score of a file that could not be checked (queue row AZL-13, rulings U1 and U3 of 2026-11-20).

A `file` violation (the file is missing, not a regular file, cannot be read, or its staged content cannot be read)
and a `path` violation (a path the check needs cannot be used) each count 100 points, so every result that holds one
has risk score 100, `score_points` with that one type at 100, the reason "error-level violations exist" and no
go-ahead, whichever entry point built it: the sum of score_points, capped at 100, is the risk score of every result.
The unreadable file is reached without a real unreadable file: the open of the one reader of repository files
raises PermissionError for it."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.base import Violation
from headrace.core import risk_score_of, score_points, violation_points
from headrace.tools import get_all_tools

ERROR_REASON = "error-level violations exist"
LOCKED = "pkg/locked.py"
OUTSIDE = "../x.py"


def tool(name):
    return next(t for t in get_all_tools() if t.get_tool_name() == name)


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "pkg" / "ok.py", "x = 2\n")
    return root


@pytest.fixture
def locked(project, monkeypatch):
    """pkg/locked.py exists, and reading it raises PermissionError (as a mode-000 file does)"""
    write(project / LOCKED, "x = 1\n")
    real = os.open

    def refuse(path, *args, **kwargs):  # the open of the one reader of repository files (line R-C)
        if os.path.basename(os.fspath(path)) == "locked.py":
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **kwargs)
    monkeypatch.setattr(os, "open", refuse)
    return project


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def assert_unchecked(result, kind):
    """The one result of a file that could not be checked (ruling U3), from a CheckResult or an answer's dict"""
    data = result if isinstance(result, dict) else result.__dict__
    assert (data["risk_score"], data["score_points"], data["block_reason"], data["go_ahead"]) == (
        100, {kind: 100}, ERROR_REASON, False), data


# ---------- U1: the points ----------

@pytest.mark.parametrize("kind", ["file", "path"])
def test_a_file_or_path_violation_counts_100_points(kind):
    violation = Violation(type=kind, severity="error", message=f"{kind} error")
    assert violation_points(violation) == 100
    assert score_points([violation]) == {kind: 100}
    assert risk_score_of([violation]) == 100


def test_the_other_types_keep_their_weights():
    assert violation_points(Violation(type="size", severity="error", message="m")) == 30
    assert violation_points(Violation(type="parse_error", severity="error", message="m")) == 30


# ---------- U3: the Python API ----------

def test_check_file_of_a_missing_file(project):
    assert_unchecked(Headrace(str(project)).check_file("pkg/missing.py"), "file")


def test_check_file_of_a_directory(project):
    assert_unchecked(Headrace(str(project)).check_file("pkg"), "file")


def test_check_file_of_an_unreadable_file(locked):
    assert_unchecked(Headrace(str(locked)).check_file(LOCKED), "file")


def test_check_file_of_a_path_outside_the_project(project):
    assert_unchecked(Headrace(str(project)).check_file(OUTSIDE), "path")


def test_check_bytes_of_an_invalid_path(project):
    assert_unchecked(Headrace(str(project)).check_bytes(OUTSIDE, b"x = 1\n"), "path")


@pytest.mark.parametrize("target", [OUTSIDE, "pkg"])
def test_check_new_code_of_a_path_error(project, target):
    assert_unchecked(Headrace(str(project)).check_new_code(target, "x = 1\n"), "path")


def test_a_failed_test_file_probe_counts_100(project, monkeypatch):
    guard = Headrace(str(project))

    def fail(*args, **kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(guard._checker.test_checker, "_has_test", fail)
    result = guard.check_new_code("pkg/mod.py", "def fine():\n    return 1\n")
    assert [v.type for v in result.violations] == ["path"]
    assert_unchecked(result, "path")


# ---------- U3: the MCP tools ----------

@pytest.mark.parametrize("target", ["pkg/missing.py", "pkg", LOCKED])
def test_check_file_over_mcp(locked, target):
    assert_unchecked(tool("check_file").execute(Headrace(str(locked)), {"file_path": target}), "file")


# safe_write answers a path outside the project and a directory with a refusal of its own (no check runs); a path
# whose parent is a file reaches the check
UNDER_A_FILE = "pkg/ok.py/x.py"


@pytest.mark.parametrize("name, args", [
    ("check_new_code", {"file_path": OUTSIDE, "code": "x = 1\n"}),
    ("pre_flight_check", {"file_path": OUTSIDE, "code": "x = 1\n"}),
    ("enforcement_check", {"file_path": OUTSIDE, "content": "x = 1\n"}),
    ("check_new_code", {"file_path": "pkg", "code": "x = 1\n"}),
    ("pre_flight_check", {"file_path": "pkg", "code": "x = 1\n"}),
    ("enforcement_check", {"file_path": "pkg", "content": "x = 1\n"}),
    ("check_new_code", {"file_path": UNDER_A_FILE, "code": "x = 1\n"}),
    ("pre_flight_check", {"file_path": UNDER_A_FILE, "code": "x = 1\n"}),
    ("enforcement_check", {"file_path": UNDER_A_FILE, "content": "x = 1\n"}),
    ("safe_write", {"file_path": UNDER_A_FILE, "content": "x = 1\n"}),
])
def test_the_mcp_tools_that_check_code_at_a_path_error(project, name, args):
    answer = tool(name).execute(Headrace(str(project)), args)
    assert (answer["risk_score"], answer["score_points"], answer["block_reason"]) == (100, {"path": 100}, ERROR_REASON)
    assert not answer.get("go_ahead", answer.get("passed")), answer


# ---------- U3: the command line ----------

@pytest.mark.parametrize("severity", [None, "error", "warning", "info"])
def test_check_of_one_unreadable_file(locked, monkeypatch, capsys, severity):
    extra = ["--severity", severity] if severity else []
    code, out = run(["check", LOCKED, *extra], monkeypatch, capsys, locked)
    assert code == 1
    assert "Risk score: 100/100" in out.splitlines() and "Points: file 100" in out.splitlines()
    code, out = run(["check", LOCKED, "--format", "json", *extra], monkeypatch, capsys, locked)
    assert code == 1
    assert_unchecked(json.loads(out), "file")
    code, out = run(["check", LOCKED, "--format", "markdown", *extra], monkeypatch, capsys, locked)
    assert code == 1 and "**Risk score**: 100/100" in out.splitlines()


@pytest.mark.parametrize("severity", [None, "error", "warning", "info"])
def test_check_of_a_directory_that_holds_an_unreadable_file(locked, monkeypatch, capsys, severity):
    extra = ["--severity", severity] if severity else []
    code, out = run(["check", "pkg", "--format", "json", *extra], monkeypatch, capsys, locked)
    data = json.loads(out)
    assert code == 1 and data["risk_score"] == 100 and "(max 100/100)" in data["summary"]
    entry = next(entry for entry in data["files"] if entry["file"] == LOCKED)
    assert_unchecked(entry, "file")
    code, out = run(["check", "pkg", *extra], monkeypatch, capsys, locked)
    assert code == 1 and "Risk score: 100/100" in out.splitlines()
    code, out = run(["check", "pkg", "--format", "markdown", *extra], monkeypatch, capsys, locked)
    lines = out.splitlines()
    assert code == 1 and "**Risk score**: 100/100" in lines and f"- {LOCKED} (100/100)" in lines


def test_report_of_a_directory_that_holds_an_unreadable_file(locked, monkeypatch, capsys):
    _, out = run(["report", "--format", "json"], monkeypatch, capsys, locked)
    data = json.loads(out)
    entry = next(entry for entry in data["files"] if entry["file"] == LOCKED)
    assert (entry["risk_score"], entry["go_ahead"], data["summary"]["max_risk_score"]) == (100, False, 100)


def _git(project, *args):
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(project / "empty.gitconfig")}
    subprocess.run(["git", "-C", str(project), *args], env=env, check=True)


@pytest.fixture
def repository(locked, monkeypatch):
    write(locked / "empty.gitconfig", "")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(locked / "empty.gitconfig"))
    _git(locked, "init", "-q")
    return locked


def test_pre_commit_of_an_unreadable_changed_file(repository, monkeypatch, capsys):
    _git(repository, "add", "pkg/ok.py")
    import headrace.cli_commands as commands
    monkeypatch.setattr(commands, "_get_git_changed_files", lambda staged: [LOCKED])
    code, out = run(["pre-commit"], monkeypatch, capsys, repository)
    assert code == 1
    assert f"   ⛔ {LOCKED} does not pass (100/100, {ERROR_REASON}): 1 error, 0 warnings, 0 info" in out.splitlines()


def test_pre_commit_of_staged_content_that_cannot_be_read(repository, monkeypatch, capsys):
    import headrace.cli_commands as commands
    monkeypatch.setattr(commands, "_get_git_changed_files", lambda staged: ["pkg/ok.py"])
    monkeypatch.setattr(commands, "_read_staged_blobs", lambda root, paths: {})
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repository)
    assert code == 1
    assert f"   ⛔ pkg/ok.py does not pass (100/100, {ERROR_REASON}): 1 error, 0 warnings, 0 info" in out.splitlines()


# ---------- U4: the documents state the one rule ----------

ROOT = Path(__file__).resolve().parents[1]


def _flat(name):
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_the_documents_state_the_100_points():
    assert ("and a `file` or `path` violation (the file, or a path its check needs, cannot be used), which counts 100 "
            "points, so a file that could not be checked scores 100 at every entry point;") in _flat("docs/GUIDE.md")
    config = _flat("CONFIG.md")
    assert ("and a `file` or `path` violation, which counts 100 points: the file, or a path its check needs, cannot be "
            "used)") in config
    assert "or cannot be read | error; 100 points |" in config and "or cannot be accessed | error; 100 points |" in config
    assert "records a risk score of 100 directly" not in config and "`file 30`" not in _flat("docs/API.md")


# ---------- Rework RU2 (queue row AZL-14): safe_write refuses a path the file system cannot use ----------

def test_safe_write_rejects_a_path_with_a_nul_character(project):
    answer = tool("safe_write").execute(Headrace(str(project)), {"file_path": "pkg/a\x00b.py", "content": "x = 1\n"})
    assert answer["action"] == "rejected" and answer["success"] is False
    assert answer["message"].startswith("invalid path: ") and answer["error"] == answer["message"]
    assert str(project) not in answer["message"]
    assert sorted(p.name for p in (project / "pkg").iterdir()) == ["ok.py"]


def test_the_refusal_names_the_path_confinement_rule(project):
    from headrace.enforcement import EnforcementLayer
    events = []
    layer = EnforcementLayer(str(project))
    layer._emit = lambda kind, data: events.append((kind, data["rule"]))
    assert layer.safe_write("pkg/a\x00b.py", "x = 1\n")["action"] == "rejected"
    assert events == [("on_block", "path_confinement")]


def test_the_readme_lists_the_refusal():
    assert ("or it is likewise rejected, and so is a path the file system cannot use, such as one that holds a NUL "
            "character (`invalid path: <reason>`, rule `path_confinement`).") in _flat("docs/GUIDE.md")
