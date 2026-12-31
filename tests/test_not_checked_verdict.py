"""A result for which no check ran says so in the verdict (decision D8 of the designer's round of 2026-11-12): one
skipped_checks sentence "all checks (<reason>)", the summary "⏭️ not checked, <reason>: <path>", go_ahead true and
risk 0, on every entry point that goes through the shared check (check_file, check_new_code, pre_flight_check,
enforcement_check, safe_write's list, the CLI's single-file mode)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

LONG = "def BadFunctionName():\n" + "".join(f"    x{i} = {i}\n" for i in range(102)) + "    return 0\n"

NO_EXTENSION = "all checks (Headrace has no checks for a file without an extension)"
H_OUTSIDE_CPP = "all checks (a .h file is checked as C++ only in a C++ project)"

# (path, the one skipped_checks sentence) in a Python project
NEW_REASONS = [
    ("native/big.c", "all checks (Headrace has no checks for .c files)"),
    ("native/big.pyx", "all checks (Headrace has no checks for .pyx files)"),
    ("native/big.f", "all checks (Headrace has no checks for .f files)"),
    ("docs/notes.md", "all checks (Headrace has no checks for .md files)"),
    ("data/config.json", "all checks (Headrace has no checks for .json files)"),
    ("notes.txt", "all checks (Headrace has no checks for .txt files)"),
    ("Makefile", NO_EXTENSION),
    ("BIGFILE", NO_EXTENSION),
    ("include/api.h", H_OUTSIDE_CPP),
]
# The existing reasons keep their text and gain the not-checked summary
EXISTING_REASONS = [
    ("extra/x.go", "all checks (the project language is python; set --language go to check Go files)"),
    ("ios/Package.swift", "all checks (Package.swift is a Swift package manifest, not a source file)"),
    ("public/lib.min.js", "all checks (generated file: minified JavaScript)"),
]


def _summary(note: str, path: str) -> str:
    return f"⏭️ not checked, {note[len('all checks ('):-1]}: {path}"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    for rel in ("src/app/__init__.py", "src/app/core.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel, _ in NEW_REASONS + EXISTING_REASONS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(LONG, encoding="utf-8")
    return root


@pytest.mark.parametrize("rel,note", NEW_REASONS + EXISTING_REASONS)
def test_check_file_says_nothing_was_checked(project, rel, note):
    result = Headrace(str(project)).check_file(rel)
    assert (result.violations, result.risk_score, result.go_ahead, result.risk_level) == ([], 0, True, "not_checked")
    assert result.skipped_checks == [note]
    assert result.summary == _summary(note, rel)


@pytest.mark.parametrize("rel,note", NEW_REASONS + EXISTING_REASONS)
def test_new_code_and_the_listing_of_safe_write_say_the_same(project, rel, note):
    guard = Headrace(str(project))
    result = guard.check_new_code("new/" + rel, LONG)
    assert result.skipped_checks == [note] and result.summary == _summary(note, "new/" + rel)
    assert (result.risk_score, result.go_ahead) == (0, True)
    assert guard.skipped_checks("new/" + rel, LONG) == [note]


def test_the_extension_is_spelled_as_in_the_file_name(project):
    """Rework RN7 (Addendum 11): the extension of the sentence is the file name's own, not its lower-case form"""
    (project / "README.MD").write_text("# x\n", encoding="utf-8")
    result = Headrace(str(project)).check_file("README.MD")
    assert result.skipped_checks == ["all checks (Headrace has no checks for .MD files)"]
    assert result.summary == "⏭️ not checked, Headrace has no checks for .MD files: README.MD"


def test_a_dot_file_has_no_extension(project):
    result = Headrace(str(project)).check_new_code(".editorconfig", "root = true\n")
    assert result.skipped_checks == [NO_EXTENSION]


def test_a_checked_file_keeps_its_verdict(project):
    (project / "native" / "big.py").write_text(LONG, encoding="utf-8")
    result = Headrace(str(project)).check_file("native/big.py")
    assert result.risk_score > 0 and result.violations
    assert not result.summary.startswith("⏭️")


def test_the_mcp_check_tools_carry_the_verdict(project):
    guard = Headrace(str(project))
    note = "all checks (Headrace has no checks for .c files)"
    checked = CheckFileTool().execute_tool(guard, {"file_path": "native/big.c"})
    assert checked["summary"] == _summary(note, "native/big.c") and checked["skipped_checks"] == [note]
    for tool in (CheckNewCodeTool(), PreFlightCheckTool()):
        result = tool.execute_tool(guard, {"file_path": "native/new.c", "code": LONG})
        assert result["summary"] == _summary(note, "native/new.c") and result["skipped_checks"] == [note]
        assert result["go_ahead"] is True and result["risk_score"] == 0


def test_enforcement_check_lists_the_skips_and_says_nothing_was_checked(project):
    guard = Headrace(str(project))
    note = "all checks (Headrace has no checks for .c files)"
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": "native/new.c", "content": LONG})
    # Part B 9 (step 2 of the result design): the status says not_checked; passed stays true
    assert result["passed"] is True and result["action_taken"] == "not_checked" and result["risk_score"] == 0
    assert result["skipped_checks"] == [note]
    assert result["message"] == _summary(note, "native/new.c")


def test_enforcement_check_of_a_checked_file_lists_what_check_file_lists(project):
    guard = Headrace(str(project))
    code = "def run():\n    return 2\n"
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": "src/app/extra.py", "content": code})
    assert result["message"].startswith("code quality passes: risk ")
    assert result["skipped_checks"] == guard.check_new_code("src/app/extra.py", code).skipped_checks
    # The existing keys stay; ruling V2 of 2026-11-13 adds the verdict of check_file after them, step 2 of the
    # result design file and thresholds, and step 5b the analysis mode
    assert list(result) == ["passed", "message", "risk_score", "violations", "action_taken", "skipped_checks",
                            "skipped_checks_count", "skips", "skips_count", "go_ahead", "summary", "risk_level", "score_points", "file",
                            "thresholds", "analysis_mode"]


def test_enforcement_check_of_a_gitignored_file_says_it_was_not_checked(project):
    (project / ".gitignore").write_text("gen/\n", encoding="utf-8")
    guard = Headrace(str(project))
    result = EnforcementCheckTool().execute_tool(guard, {"file_path": "gen/x.py", "content": LONG})
    assert result["skipped_checks"] == ["file ignored by .gitignore"]
    assert result["message"] == "⏭️ not checked, ignored by .gitignore: gen/x.py"


def test_safe_write_to_an_allowed_extension_lists_the_note(project):
    (project / ".headrace").mkdir()
    (project / ".headrace" / "enforcement.json").write_text(
        json.dumps({"safe_write": {"allow_extensions": [".c"]}}), encoding="utf-8")
    guard = Headrace(str(project))
    result = SafeWriteTool().execute_tool(guard, {"file_path": "native/new.c", "content": LONG})
    assert result["action"] == "written"
    assert result["skipped_checks"] == ["all checks (Headrace has no checks for .c files)"]


def test_cli_single_file_prints_the_skip_like_a_gitignored_file(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "native/big.c"])
    assert main() == 0
    assert "Skipped: all checks (Headrace has no checks for .c files)" in capsys.readouterr().out


def test_directory_mode_still_leaves_such_files_out_and_passes(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert sorted(entry["file"] for entry in report["files"]) == ["src/app/__init__.py", "src/app/core.py"]


def _git(root: Path, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.mark.parametrize("staged", [True, False])
def test_pre_commit_never_fails_on_a_not_checked_file(project, monkeypatch, capsys, staged):
    from headrace.cli_commands import run_pre_commit
    _git(project, "init", "-q")
    _git(project, "add", "-A")
    _git(project, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    for rel, _ in NEW_REASONS:
        (project / rel).write_text(LONG + "# changed\n", encoding="utf-8")
    if staged:
        _git(project, "add", "-A")
    monkeypatch.chdir(project)
    assert run_pre_commit(staged=staged) == 0
