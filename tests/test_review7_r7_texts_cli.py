"""Review round 7, T-1: the output of the command line (help, check, pre-commit, report, sync, visualize),
the rule preview page, team rule version descriptions and the post-commit hook is consistent English.

The output contains no CJK text and no full-width
punctuation, and every ASCII comma, semicolon or colon is followed by a space (except in a file:line
location). Verdict logic and exit codes are unchanged; the "error:"/"warning:" prefixes on standard error
match argparse's own error messages and are kept.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from _size_limits import over
from headrace import cli
from headrace.hooks import POST_COMMIT_SCRIPT
from headrace.rule_ui import RuleUI
from headrace.team import TeamCollaboration

from _wording import CJK, assert_fluent

SRC = Path(__file__).resolve().parent.parent / "src"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}
THREE_BAD_NAMES = "".join(f"def Bad{c}():\n    return 1\n\n\n" for c in "ABC")


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


# ---------- Help ----------

def _help_texts(parser, prefix="headrace"):
    if parser.description:
        yield f"{prefix}.description", parser.description
    for action in parser._actions:
        if isinstance(action, (argparse._HelpAction, argparse._VersionAction)):
            continue
        if isinstance(action, argparse._SubParsersAction):
            for choice in action._choices_actions:
                yield f"{prefix} {choice.dest}", choice.help
            for name, sub in action.choices.items():
                yield from _help_texts(sub, f"{prefix} {name}")
        if action.help:
            yield f"{prefix} {'/'.join(action.option_strings) or action.dest}", action.help


def test_cli_help_texts_are_english():
    texts = dict(_help_texts(cli.create_parser()))
    assert len(texts) > 25
    for where, text in texts.items():
        assert_fluent(text, where)
    assert texts["headrace.description"] == "Headrace: a lightweight code architecture checker that does not depend on Git history"
    assert texts["headrace check"] == "check a project or a file"
    assert texts["headrace check path"] == "project path or file path"
    assert texts["headrace check --config/-c"] == "rules file path"
    assert texts["headrace report"] == "generate a report"
    assert texts["headrace sync"] == "data sync"
    assert texts["headrace hooks"] == "manage Git hooks"


# ---------- sync ----------

def test_sync_status_lines(project, monkeypatch, capsys):
    code, out, _ = run(["sync", "status", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0
    lines = out.splitlines()
    assert lines[:3] == ["Exported graph.json: .headrace/graph.json does not exist",
                         "External graph.json: .headrace/external-graph.json does not exist",
                         "Sync marker: .headrace/.sync_marker does not exist"]
    assert lines[3] in ("Needs sync: yes", "Needs sync: no")
    write(project / ".headrace" / "external-graph.json", json.dumps({"nodes": [], "links": []}))
    code, out, _ = run(["sync", "status", "--path", str(project)], monkeypatch, capsys, project)
    assert out.splitlines()[1] == "External graph.json: .headrace/external-graph.json exists"
    for line in out.splitlines():
        assert_fluent(line, "sync status")


def test_sync_export_and_import_counts(project, monkeypatch, capsys):
    write(project / "pkg" / "a.py", "def one():\n    return 1\n")
    code, out, _ = run(["sync", "export", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out
    assert re.fullmatch(r"   Nodes: \d+, edges: \d+", out.splitlines()[1]), out
    graph = {"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b"}]}
    write(project / ".headrace" / "external-graph.json", json.dumps(graph))
    code, out, _ = run(["sync", "import", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out
    assert out.splitlines()[1] == "   Nodes: 2, edges: 1"
    for line in out.splitlines():
        assert_fluent(line, "sync import")


# ---------- check ----------

def test_check_text_output(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out, _ = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert code == 0, out
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert lines[0] == "Check result: pkg/__main__.py"
    assert "Verdict: ✅ pass" in lines
    assert "Found 1 violation:" in lines
    assert "Suggestion: use snake_case naming" in lines
    assert "⚠️ [naming] (line 1) function name 'BadName' does not follow the naming convention" in lines
    for line in lines:
        assert_fluent(line, "check text output")


def test_check_text_output_without_violations(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    code, out, _ = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert code == 0
    assert "✅ no violations found" in out.splitlines()
    for line in out.splitlines():
        assert_fluent(line, "check text output")


def test_check_blocked_text_output(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def broken(:\n")
    code, out, _ = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert code == 1
    assert "Verdict: ❌ does not pass" in out.splitlines() and "✅ pass" not in out


def test_check_markdown_output(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out, _ = run(["check", "pkg/__main__.py", "--format", "markdown"], monkeypatch, capsys, project)
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "# Check result: pkg/__main__.py"
    assert "**Verdict**: ✅ pass" in lines
    assert "## Violations" in lines
    assert "| Type | Severity | Description | Location | Rule |" in lines
    for line in lines:
        assert_fluent(line, "check markdown output")


@pytest.mark.parametrize("files,pattern,code", [
    ({"pkg/__main__.py": "def fine():\n    return 1\n"},
     r"✅ low risk \(max 0/100\): 1 file passes; 0 errors, 0 warnings, 0 info", 0),
    ({"pkg/__main__.py": THREE_BAD_NAMES},
     r"⚠️ medium risk \(max 30/100\): 1 file passes; 0 errors, 3 warnings, 0 info", 0),
    ({"pkg/__main__.py": "def fine():\n    return 1\n", "pkg/broken.py": "def broken(:\n"},
     r"❌ high risk \(max 35/100\): 1 of 2 files does not pass; 1 error, 0 warnings, 1 info", 1),
])
def test_directory_summary(project, monkeypatch, capsys, files, pattern, code):
    for rel, text in files.items():
        write(project / rel, text)
    result_code, out, _ = run(["check", "pkg", "--format", "json"], monkeypatch, capsys, project)
    assert result_code == code
    summary = json.loads(out)["summary"]
    assert re.fullmatch(pattern, summary), summary
    assert_fluent(summary, "directory summary")


# ---------- pre-commit ----------

def git(repo, *args):
    env = os.environ.copy()
    env.update(GIT_ENV)
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=True)


@pytest.fixture
def repo(project):
    git(project, "init", "-q")
    return project


def test_pre_commit_messages(repo, monkeypatch, capsys):
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0 and out.splitlines() == ["no files to check"], out
    write(repo / "ok.py", "def fine():\n    return 1\n")
    git(repo, "add", "ok.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0 and out.strip().splitlines()[-1] == "✅ check passed", out
    write(repo / "bad.py", "def broken(:\n")
    git(repo, "add", "bad.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert "❌ bad.py: 1 error" in lines
    assert lines[-1] == "❌ check did not pass: 1 file does not pass (bad.py); fix them and try again"
    for line in lines:
        if not line.startswith("- "):  # the violation messages themselves come from the checkers and are tested elsewhere
            assert_fluent(line, "pre-commit output")


def test_pre_commit_warning_count(repo, monkeypatch, capsys):
    write(repo / "__main__.py", THREE_BAD_NAMES)
    git(repo, "add", "__main__.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0
    assert "⚠️  __main__.py: 3 warnings" in [line.strip() for line in out.splitlines()]


def test_pre_commit_outside_git(project, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(project.parent))
    code, out, err = run(["pre-commit"], monkeypatch, capsys, project)
    assert code == 1
    assert err.strip() == "error: cannot get the changed files; make sure this runs in a Git repository"


# ---------- report and output files ----------

def _report_project(project):
    write(project / "pkg" / "__main__.py", THREE_BAD_NAMES)
    write(project / "pkg" / "broken.py", "def broken(:\n")
    write(project / "pkg" / "big.py", "x = 1\n" * over("python"))  # past Python's range (design A)


def test_markdown_report(project, monkeypatch, capsys):
    _report_project(project)
    code, out, _ = run(["report"], monkeypatch, capsys, project)
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "# Project Architecture Check Report"
    for heading in ("## Overview", "## Statistics", "## File Details", "## Refactoring Suggestions",
                    "| Severity | Count |", "| error | 1 |", "| warning | 4 |"):
        assert heading in lines, heading
    labels = [line for line in lines if line.startswith(("#", "- **", "| "))]
    assert any(line.startswith("- **Project path**: ") for line in labels)
    assert any(line == "- **Total violations**: 5" or line.startswith("- **Total violations**: ") for line in labels)
    for line in lines:
        if line.startswith("- **Project path**"):
            continue
        assert_fluent(line, "Markdown report")


def test_html_report(project, monkeypatch, capsys):
    _report_project(project)
    code, out, _ = run(["report", "--format", "html"], monkeypatch, capsys, project)
    assert code == 0
    assert "<title>Architecture Check Report</title>" in out and "<h1>Architecture Check Report</h1>" in out
    assert "<strong>Project path</strong>" in out and "<strong>Files</strong>" in out
    assert "<strong>Total violations</strong>" in out and "<h2>Violations</h2>" in out
    headers = re.findall(r"<th>(.*?)</th>", out)
    assert headers == ["Type", "Severity", "Description", "File", "Line", "Rule"]
    for text in re.findall(r"<(?:h1|h2|th|strong|title)>(.*?)</", out):
        assert_fluent(text, "HTML report")


def test_output_file_messages(project, monkeypatch, capsys):
    write(project / "pkg" / "a.py", "def fine():\n    return 1\n")
    code, out, _ = run(["report", "-o", "out/report.md"], monkeypatch, capsys, project)
    assert code == 0 and out.strip() == "report generated: " + str(Path("out/report.md")), out
    code, out, _ = run(["visualize", "-o", "out/deps.md"], monkeypatch, capsys, project)
    assert code == 0 and out.strip() == "diagram generated: " + str(Path("out/deps.md")), out


# ---------- Rule preview page, team rules, post-commit hook ----------

def test_rule_preview_page(project):
    page = RuleUI(str(project)).generate_html()
    assert '<html lang="en">' in page
    assert "<title>Headrace rule configuration</title>" in page and "<h1>Headrace rule configuration</h1>" in page
    assert "<h2>Naming rules</h2>" in page and "<h2>Size limits</h2>" in page
    for label in ("Function naming style", "Class naming style", "Constant naming style", "Max file lines"):
        assert f"<th>{label}</th>" in page
    for text in re.findall(r"<(?:h1|h2|th|td|title|p[^>]*)>(.*?)</", page):
        assert not CJK.search(text), f"rule preview page should be English: {text!r}"
    descriptions = {t["name"]: t["description"] for t in RuleUI(str(project)).get_templates()}
    from headrace.language_checks import CLASS_WALK_WORDS  # the presets' clause (class-methods-check), the one list
    seven = f"; its limit of methods per class also switches that check on for {CLASS_WALK_WORDS}"
    assert descriptions["strict"] == "strict mode - all checks enabled" + seven
    assert descriptions["relaxed"] == "relaxed mode - relaxes the size limits for files, functions, and classes" + seven
    for name, text in descriptions.items():
        assert not CJK.search(text), f"template {name} should be English: {text!r}"


def test_team_rule_version_descriptions(project):
    team = TeamCollaboration(str(project))
    assert team.create_rule("style", "naming conventions", {"naming": {"functions": "snake_case"}}, "alice")
    assert team.update_rule("style", {"naming": {"functions": "camelCase"}}, "bob", "switch to camelCase")
    assert team.resolve_conflict("style", "1.0.0", "1.0.1", "merge", "carol")
    descriptions = [v.description for v in team._rules["style"].versions]
    assert descriptions[0] == "initial version"
    assert descriptions[-1] == "resolve conflict: 1.0.0 + 1.0.1"


def test_post_commit_hook_messages(project):
    write(project / "pkg" / "a.py", "def one():\n    return 1\n")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([sys.executable, "-"], input=POST_COMMIT_SCRIPT, capture_output=True, text=True,
                            cwd=str(project), env=env, timeout=60)
    assert result.returncode == 0, result.stderr
    line = result.stdout.strip()
    assert line == "✅ exported graph.json: 2 nodes, 1 edge", result.stdout + result.stderr
    assert "⚠️ failed to export graph.json: " in POST_COMMIT_SCRIPT
    assert_fluent(line, "post-commit hook output")
