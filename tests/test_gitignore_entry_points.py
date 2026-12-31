"""The single-file entry points with a file the repository's .gitignore files ignore (gitignore design, section 5;
tests 35-38 of section 11): every check of such a file lists "file ignored by .gitignore" with risk 0 and the
go-ahead; the pre-commit check and the hook check Git's files whatever .gitignore says; the precedence of the notes;
Headrace.is_gitignored and the API switch."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.core import GITIGNORED_FILE_NOTE
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

BAD = "def broken(:\n    pass\n"
NOTE = "file ignored by .gitignore"


def write_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _project(root: Path, rules: str = "") -> Path:
    files = {"pyproject.toml": "", ".gitignore": "gen/\n*_pb2.py\n", "gen/bad.py": BAD, "src/ok.py": "X = 1\n",
             "src/schema_pb2.py": BAD}
    if rules:
        files[".headrace/rules.yaml"] = rules
    return write_tree(root, files)


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


# ---------- 35. every single-file entry point ----------

def test_the_note_constant():
    assert GITIGNORED_FILE_NOTE == NOTE


@pytest.mark.parametrize("rel", ["gen/bad.py", "src/schema_pb2.py"])
def test_python_api_entry_points_list_the_note(tmp_path, rel):
    guard = Headrace(str(_project(tmp_path)))
    results = [guard.check_file(rel), guard.check_bytes(rel, BAD.encode()), guard.check_new_code(rel, BAD),
               guard.auto_check(rel, BAD)]
    for result in results:
        assert result.skipped_checks == [NOTE], result
        assert result.violations == [] and result.risk_score == 0 and result.go_ahead is True
        assert result.thresholds == guard.thresholds
        assert result.summary == f"⏭️ not checked, ignored by .gitignore: {rel}"
    assert guard.skipped_checks(rel, BAD) == [NOTE]


def test_the_cli_single_file_check_lists_the_note(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path)
    code, out = _cli(["check", "gen/bad.py"], monkeypatch, capsys, root)
    assert code == 0 and f"Skipped: {NOTE}" in out.out.splitlines()
    code, out = _cli(["check", "gen/bad.py", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out.out)
    assert code == 0 and data["skipped_checks"] == [NOTE] and data["go_ahead"] is True and data["thresholds"]


def test_the_mcp_tools_list_the_note_and_safe_write_writes(tmp_path):
    root = _project(tmp_path)
    guard = Headrace(str(root))
    for tool in (CheckNewCodeTool(), PreFlightCheckTool()):
        result = tool.execute_tool(guard, {"file_path": "gen/new.py", "code": BAD})
        assert result["skipped_checks"] == [NOTE] and result["go_ahead"] is True and result["thresholds"], result
    result = CheckFileTool().execute_tool(guard, {"file_path": "gen/bad.py"})
    assert result["skipped_checks"] == [NOTE] and result["go_ahead"] is True, result
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": "gen/new.py", "content": BAD})
    assert result["passed"] is True and result["risk_score"] == 0, result
    result = SafeWriteTool().execute_tool(guard, {"file_path": "gen/new.py", "content": BAD})
    assert result["action"] == "written" and result["skipped_checks"] == [NOTE], result
    assert (root / "gen" / "new.py").read_text(encoding="utf-8") == BAD


def test_a_missing_ignored_file_gets_the_file_violation(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    result = guard.check_file("gen/missing.py")
    assert [v.type for v in result.violations] == ["file"] and result.go_ahead is False


# ---------- 36. pre-commit and the hook: .gitignore does not apply ----------

def _git(root: Path, *args: str) -> None:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=root, check=True,
                   capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    if subprocess.run(["git", "--version"], capture_output=True).returncode != 0:
        pytest.skip("git is not available")
    root = _project(tmp_path)
    _git(root, "init", "-q", "--template=")
    _git(root, "add", "pyproject.toml", ".gitignore", "src/ok.py")
    _git(root, "commit", "-q", "-m", "init")
    _git(root, "add", "-f", "gen/bad.py")
    return root


def test_pre_commit_staged_blocks_a_bad_file_in_an_ignored_path(repo, monkeypatch, capsys):
    code, out = _cli(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out.out + out.err
    assert "gen/bad.py" in out.out + out.err


def test_pre_commit_working_tree_blocks_a_bad_file_in_an_ignored_path(repo, monkeypatch, capsys):
    (repo / "gen" / "bad.py").write_text(BAD + "\nx = (\n", encoding="utf-8")
    code, out = _cli(["pre-commit"], monkeypatch, capsys, repo)
    assert code == 1, out.out + out.err


def test_the_hook_script_blocks_a_bad_file_in_an_ignored_path(repo, monkeypatch, capsys):
    from headrace.cli_commands import run_pre_commit
    monkeypatch.chdir(repo)
    assert run_pre_commit(staged=True) == 1


def test_a_working_tree_gitignore_changes_nothing_for_the_staged_check(repo, monkeypatch, capsys):
    (repo / ".gitignore").write_text("*\n", encoding="utf-8")
    code, _ = _cli(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks are POSIX-only here")
def test_a_symlink_in_place_of_a_staged_directory_changes_nothing(repo, monkeypatch, capsys, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    (elsewhere / ".gitignore").write_text("*\n", encoding="utf-8")
    (repo / "gen" / "bad.py").unlink()
    (repo / "gen").rmdir()
    (repo / "gen").symlink_to(elsewhere, target_is_directory=True)
    code, _ = _cli(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1


# ---------- 37. precedence ----------

def test_outside_scope_and_ignored_gives_the_scope_note(tmp_path):
    guard = Headrace(str(_project(tmp_path, "scope: ['src/**']\n")))
    assert guard.check_file("gen/bad.py").skipped_checks == ["file outside scope"]


def test_ignored_and_exempt_gives_the_gitignore_note(tmp_path):
    guard = Headrace(str(_project(tmp_path, "exemptions:\n  - pattern: 'gen/**'\n    reason: generated\n")))
    assert guard.check_file("gen/bad.py").skipped_checks == [NOTE]


def test_ignored_and_matched_by_ignore_patterns_gives_the_gitignore_note(tmp_path):
    root = _project(tmp_path, "enforcement:\n  ignore_patterns: ['gen/*']\n")
    guard = Headrace(str(root))
    assert guard.check_file("gen/bad.py").skipped_checks == [NOTE]


# ---------- 38. is_gitignored, the API switch, check_bytes through a link ----------

def test_is_gitignored(tmp_path):
    root = _project(tmp_path)
    write_tree(root, {"gen/Makefile": "", "Makefile": ""})
    (root / ".gitignore").write_text("gen/\n*_pb2.py\nMakefile\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert guard.is_gitignored("gen/bad.py") and guard.is_gitignored("src/schema_pb2.py")
    assert not guard.is_gitignored("src/ok.py")
    # a configuration name is read whatever .gitignore says, unless a directory above it is ignored
    assert not guard.is_gitignored("Makefile") and guard.is_gitignored("gen/Makefile")
    assert Headrace(str(root), gitignore=False).is_gitignored("gen/bad.py") is False


def test_the_api_switch_beats_the_rules_file_both_ways(tmp_path):
    off = _project(tmp_path / "off", "scan:\n  gitignore: false\n")
    assert Headrace(str(off)).is_gitignored("gen/bad.py") is False
    assert Headrace(str(off), gitignore=True).is_gitignored("gen/bad.py") is True
    on = _project(tmp_path / "on", "scan:\n  gitignore: true\n")
    assert Headrace(str(on)).is_gitignored("gen/bad.py") is True
    assert Headrace(str(on), gitignore=False).is_gitignored("gen/bad.py") is False
    assert Headrace(str(on), gitignore=False).check_file("gen/bad.py").go_ahead is False


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks are POSIX-only here")
def test_check_bytes_reads_no_gitignore_through_a_link(tmp_path):
    root = _project(tmp_path / "project")
    target = write_tree(tmp_path / "target", {".gitignore": "*.py\n"})
    (root / "link").symlink_to(target, target_is_directory=True)
    guard = Headrace(str(root))
    assert guard.check_bytes("link/x.py", BAD.encode()).skipped_checks != [NOTE]
    assert guard.is_gitignored("link/x.py") is False
