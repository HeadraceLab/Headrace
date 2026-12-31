"""A single-file check of a file under a directory the scan skips by default is a not-checked result at every entry
point (ruling V4 of the follow-up round of 2026-11-13): skipped_checks lists "file under a directory the scan skips
(<directory name>)", the summary is "⏭️ not checked, under a directory the scan skips (<directory name>): <path>",
nothing blocks. The rule is the scan's own (source_walk.should_skip_dir), language-specific entries included, so a
directory the scan enters (a root-only name below the root, a skipped name that holds a project manifest) is
checked as before."""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

BAD = "def BadFunctionName(:\n    return 0\n"   # a syntax error: checked, it fails

# (path, the directory name the note gives)
SKIPPED = [
    ("node_modules/lib/mod.py", "node_modules"),
    ("pkg/node_modules/mod.py", "node_modules"),
    ("pkg/__pycache__/mod.py", "__pycache__"),
    ("build/gen.py", "build"),
    ("venv/lib/mod.py", "venv"),
    ("demo.egg-info/mod.py", "demo.egg-info"),
    ("cmake-build-debug/mod.py", "cmake-build-debug"),
    ("myenv/lib/mod.py", "myenv"),                  # holds pyvenv.cfg
    ("svc/vendor/mod.py", "vendor"),                # vendor next to a go.mod
    ("crate/target/mod.py", "target"),              # target next to a Cargo.toml
    ("app/bin/mod.py", "bin"),                      # bin next to a *.csproj
]
# The directories a FILE switches off: the directory's path, the file, what it is taken for; their answer names both
# (design K5, line L1: the summary, and a note beside the old one)
SWITCHED_OFF = {"myenv": ("myenv", "myenv/pyvenv.cfg", "a virtual environment"),
                "svc/vendor": ("svc/vendor", "svc/go.mod", "vendored dependencies"),
                "crate/target": ("crate/target", "crate/Cargo.toml", "the build output of a Rust crate"),
                "app/bin": ("app/bin", "app/App.csproj", "the build output of a C# project")}
# Directories the scan enters: checked as before
CHECKED = ["pkg/build/mod.py", "pkg/vendor/mod.py", "tools/build/mod.py", "src/app/core.py"]


def _note(name: str) -> str:
    return f"file under a directory the scan skips ({name})"


def _summary(name: str, rel: str) -> str:
    return f"⏭️ not checked, under a directory the scan skips ({name}): {rel}"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    files = {"pyproject.toml": "", "src/app/__init__.py": "", "src/app/core.py": BAD,
             "myenv/pyvenv.cfg": "home = /usr/bin\n", "svc/go.mod": "module example.com/svc\n",
             "crate/Cargo.toml": "[package]\nname = \"crate\"\n", "app/App.csproj": "<Project />\n",
             "tools/build/go.mod": "module example.com/tools\n"}
    for rel, _ in SKIPPED:
        files[rel] = BAD
    for rel in CHECKED:
        files[rel] = BAD
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("rel,name", SKIPPED)
def test_check_file_says_the_file_is_under_a_skipped_directory(project, rel, name):
    result = Headrace(str(project)).check_file(rel)
    switched = next((found for prefix, found in SWITCHED_OFF.items() if rel.startswith(prefix + "/")), None)
    if switched is None:
        assert result.skipped_checks == [_note(name)]
        assert result.summary == _summary(name, rel)
    else:
        covers, by, what = switched
        assert result.skipped_checks == [_note(name), f"{by}: marks {covers} as {what}, a directory the scan does not "
                                                      "enter; no file under it is checked"]
        assert result.summary == _summary(f"{covers}, marked by {by}", rel)
    assert result.go_ahead is True and result.risk_score == 0 and result.violations == []


def test_the_scan_leaves_the_same_files_out(project):
    """The cases follow the scan: the walk leaves out every SKIPPED file and collects every CHECKED one"""
    from headrace.source_walk import walk_source_files
    walked = set(walk_source_files(str(project), (".py",), gitignore=None))
    assert not walked & {rel for rel, _ in SKIPPED}
    assert set(CHECKED) <= walked


@pytest.mark.parametrize("rel", CHECKED)
def test_a_directory_the_scan_enters_is_checked_as_before(project, rel):
    result = Headrace(str(project)).check_file(rel)
    assert result.go_ahead is False and not any("scan skips" in note for note in result.skipped_checks)


def test_every_mcp_entry_point_says_so(project):
    guard = Headrace(str(project))
    rel, new = "node_modules/lib/mod.py", "node_modules/lib/new.py"
    checked = CheckFileTool().execute_tool(guard, {"file_path": rel})
    assert checked["summary"] == _summary("node_modules", rel) and checked["go_ahead"] is True
    for tool in (CheckNewCodeTool(), PreFlightCheckTool()):
        result = tool.execute_tool(guard, {"file_path": new, "code": BAD})
        assert result["go_ahead"] is True and result["risk_score"] == 0, result
        assert result["summary"] == _summary("node_modules", new)
        assert result["skipped_checks"] == [_note("node_modules")]
    enforced = EnforcementCheckTool().execute_tool(guard, {"file_path": new, "content": BAD})
    assert enforced["passed"] is True and enforced["action_taken"] == "not_checked"  # Part B 9 (result step 2)
    assert enforced["message"] == _summary("node_modules", new)
    assert enforced["skipped_checks"] == [_note("node_modules")]
    written = SafeWriteTool().execute_tool(guard, {"file_path": new, "content": BAD})
    assert written["action"] == "written", written
    assert written["skipped_checks"] == [_note("node_modules")]


def test_a_new_directory_is_judged_by_its_name(project):
    result = Headrace(str(project)).check_new_code("lib/node_modules/fresh/x.py", BAD)
    assert result.summary == _summary("node_modules", "lib/node_modules/fresh/x.py")


def test_the_cli_single_file_check_says_so(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "build/gen.py"])
    assert main() == 0
    out = capsys.readouterr().out
    assert f"Verdict: {_summary('build', 'build/gen.py')}" in out.splitlines()
    assert f"Skipped: {_note('build')}" in out.splitlines()


def _git(root: Path, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.mark.parametrize("staged", [True, False])
def test_the_pre_commit_hook_never_fails_on_such_a_file(project, monkeypatch, capsys, staged):
    from headrace.cli_commands import run_pre_commit
    (project / "src" / "app" / "core.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    for rel in CHECKED:
        (project / rel).write_text("def run():\n    return 1\n", encoding="utf-8")
    (project / ".gitignore").write_text("", encoding="utf-8")
    _git(project, "init", "-q")
    _git(project, "add", "-A", "-f")
    _git(project, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    (project / "pkg" / "node_modules" / "mod.py").write_text(BAD + "# changed\n", encoding="utf-8")
    if staged:
        _git(project, "add", "-f", "pkg/node_modules/mod.py")
    monkeypatch.chdir(project)
    assert run_pre_commit(staged=staged) == 0


def test_a_scope_that_names_the_directory_does_not_bring_it_back(project):
    """No key of the rules file makes the scan enter such a directory (scope filters what the walk collects), so the
    single-file check follows the scan and the file stays not checked"""
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "rules.yaml").write_text("scope: ['node_modules/**', 'src/**']\n", encoding="utf-8")
    result = Headrace(str(project)).check_file("node_modules/lib/mod.py")
    assert result.summary == _summary("node_modules", "node_modules/lib/mod.py")


def test_gitignore_comes_first_and_the_scope_before_both(project):
    (project / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    assert Headrace(str(project)).check_file("node_modules/lib/mod.py").skipped_checks == ["file ignored by .gitignore"]
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "rules.yaml").write_text("scope: ['src/**']\n", encoding="utf-8")
    assert Headrace(str(project)).check_file("build/gen.py").skipped_checks == ["file outside scope"]
