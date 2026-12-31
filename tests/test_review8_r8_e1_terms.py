"""Review round 8, E1-3: consistent terminology and punctuation.

- The verdict summary names the reason with the same terms as the counts: "error-level violations exist"
  (as in "1 error, 0 warnings").
- The pre-commit line for each blocked file used to embed the whole high-risk summary, so "blocked"
  appeared twice, with two colons; it is now one line: the file, "does not pass", the risk score and the
  reason in parentheses, then the count per severity.
- Punctuation in the output is consistently ASCII, each comma, semicolon or colon followed by a space: the
  text and Markdown output of check (risk score, blocked files, verdict, location), the fields of the
  Markdown and HTML reports, and "cannot read the staged content". Lists of files, hooks and the like are
  separated by ", ".
- The two sensing log messages in guard.py are plain sentences.
- The comment in the mermaid cycle graph matches the graph.json visualization; both say "Circular dependency edges".
"""
import html
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli, cli_commands
from headrace.tools.check_tools import PreFlightCheckTool

# full-width punctuation, or an ASCII comma, semicolon or colon not followed by a space (a colon before a digit,
# as in file:line, or before a slash is allowed)
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
TIGHT = re.compile(r"[,;](?=\S)|:(?=[^\s\d/])")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}
SIX_BAD_NAMES = "".join(f"def Bad{c}():\n    return 1\n\n\n" for c in "ABCDEF")


def bad_punctuation(line):
    return FULL_WIDTH.search(line) or TIGHT.search(line)


def assert_ascii_punctuation(text, where):
    for line in text.splitlines():
        assert not bad_punctuation(line), f"{where} uses full-width punctuation or no space after it: {line!r}"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture
def project(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def git(repo, *args):
    env = os.environ.copy()
    env.update(GIT_ENV)
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=True)


@pytest.fixture
def repo(project):
    git(project, "init", "-q")
    return project


# full-width punctuation (written as escapes) and ASCII punctuation without a following space, which the detector must catch
@pytest.mark.parametrize("text", ["Risk score\uff1a 60/100", "Files that do not pass \uff082\uff09: a.py", "a.py\u3001b.py",
                                  "Language: python\u3002", "Verdict:pass", "Files that do not pass (2): a.py,b.py", "a; b;c"])
def test_punctuation_detector_flags_bad_punctuation(text):
    assert bad_punctuation(text), text


@pytest.mark.parametrize("text", ["Risk score: 60/100", "❌ [parse_error] (pkg/a.py:1) cannot parse", "graph.json: exists",
                                  "Suggestion: use snake_case", "| Type | Severity |", "a, b; c"])
def test_punctuation_detector_accepts_plain_punctuation(text):
    assert not bad_punctuation(text), text


# ---------- Terminology: error-level violations ----------

def test_summary_names_the_error_level(project):
    guard = Headrace(str(project))
    result = guard.check_new_code("pkg/broken.py", "def broken(:\n")
    assert not result.go_ahead
    assert re.fullmatch(r"❌ high risk \(\d+/100, error-level violations exist, does not pass\): 1 error, 0 warnings, \d+ info",
                        result.summary), result.summary


def test_threshold_reason_unchanged(project):
    result = Headrace(str(project)).check_new_code("pkg/__main__.py", SIX_BAD_NAMES)
    # The sum of the points follows the threshold (feature wish W1, ruling A5 of 2026-11-20)
    assert result.summary == ("❌ high risk (60/100, risk score reached threshold 60: naming 60, does not pass): 0 errors, "
                              "6 warnings, 0 info")


def test_pre_flight_check_summary_names_the_error_level(project):
    guard = Headrace(str(project))
    gate = PreFlightCheckTool().execute(guard, {"file_path": "pkg/broken.py", "code": "def broken(:\n"})
    assert gate["go_ahead"] is False
    assert "error-level violations exist" in gate["summary"]


# ---------- pre-commit: one line per file ----------

def _blocked_lines(out):
    return [line.strip() for line in out.splitlines() if line.strip().startswith("⛔")]


def test_pre_commit_blocked_line_for_error(repo, monkeypatch, capsys):
    write(repo / "bad.py", "def broken(:\n")
    git(repo, "add", "bad.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1
    [line] = _blocked_lines(out)
    assert re.fullmatch(r"⛔ bad\.py does not pass \(\d+/100, error-level violations exist\): 1 error, 0 warnings, \d+ info",
                        line), line
    assert line.count("does not pass") == 1 and "❌" not in line
    assert_ascii_punctuation(out.split("\n- ")[0], "pre-commit output")


def test_pre_commit_blocked_line_for_threshold(repo, monkeypatch, capsys):
    write(repo / "__main__.py", SIX_BAD_NAMES)
    git(repo, "add", "__main__.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1
    assert _blocked_lines(out) == ["⛔ __main__.py does not pass (60/100, risk score reached threshold 60: naming 60): "
                                   "0 errors, 6 warnings, 0 info"]


def test_pre_commit_unreadable_staged_content_uses_ascii_punctuation(repo, monkeypatch, capsys):
    write(repo / "a.py", "def fine():\n    return 1\n")
    write(repo / "b.py", "def fine():\n    return 1\n")
    git(repo, "add", "a.py", "b.py")
    monkeypatch.setattr(cli_commands, "_read_staged_blobs", lambda root, paths: {})
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert "- cannot read the staged content: a.py" in lines, out
    assert "⛔ a.py does not pass (100/100, error-level violations exist): 1 error, 0 warnings, 0 info" in lines, out
    # the file list is separated by ", "
    assert lines[-1] == "❌ check did not pass: 2 files do not pass (a.py, b.py); fix them and try again"
    assert_ascii_punctuation(out, "pre-commit output")


# ---------- check text and Markdown output ----------

def test_check_text_output_punctuation(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out, _ = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert code == 0
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert "Risk score: 10/100" in lines, out
    assert "⚠️ [naming] (line 1) function name 'BadName' does not follow the naming convention" in lines, out
    assert_ascii_punctuation(out, "check text output")


def test_check_text_output_blocked_files(project, monkeypatch, capsys):
    write(project / "pkg" / "a.py", "def broken(:\n")
    write(project / "pkg" / "b.py", "def broken(:\n")
    write(project / "pkg" / "c.py", "def fine():\n    return 1\n")
    code, out, _ = run(["check", "pkg"], monkeypatch, capsys, project)
    assert code == 1
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert "Files that do not pass (2): pkg/a.py, pkg/b.py" in lines, out
    assert any(line.startswith("❌ [parse_error] (pkg/a.py:1) ") for line in lines), out
    assert_ascii_punctuation(out, "check text output")


def test_check_markdown_output_punctuation(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out, _ = run(["check", "pkg/__main__.py", "--format", "markdown"], monkeypatch, capsys, project)
    assert code == 0
    lines = out.splitlines()
    assert "**Risk score**: 10/100" in lines and "**Verdict**: ✅ pass" in lines, out
    assert_ascii_punctuation(out, "check Markdown output")


def test_check_json_summary_unchanged_shape(project, monkeypatch, capsys):
    write(project / "pkg" / "broken.py", "def broken(:\n")
    code, out, _ = run(["check", "pkg/broken.py", "--format", "json"], monkeypatch, capsys, project)
    assert code == 1
    data = json.loads(out)
    assert "error-level violations exist" in data["summary"] and data["go_ahead"] is False


# ---------- Reports ----------

def _report_project(project):
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    write(project / "pkg" / "broken.py", "def broken(:\n")
    write(project / "pkg" / "alpha.py", "from pkg.beta import b\n")
    write(project / "pkg" / "beta.py", "from pkg.alpha import a\n")


def test_markdown_report_punctuation(project, monkeypatch, capsys):
    _report_project(project)
    code, out, _ = run(["report"], monkeypatch, capsys, project)
    assert code == 0
    lines = out.splitlines()
    assert any(line.startswith("- **Project path**: ") for line in lines), out
    assert "- **Language**: python" in lines and "- **Verdict**: ❌ 1 file does not pass: pkg/broken.py" in lines, out
    assert any(re.fullmatch(r"### pkg/broken\.py \(risk score \d+/100, ❌ does not pass\)", line) for line in lines), out
    assert any(line.startswith("- **circular_dependency**: file-level circular dependency detected") for line in lines), out
    assert_ascii_punctuation(out, "Markdown report")


def test_html_report_punctuation(project, monkeypatch, capsys):
    _report_project(project)
    code, out, _ = run(["report", "--format", "html"], monkeypatch, capsys, project)
    assert code == 0
    for label in ("Project path", "Language", "Files", "Total violations", "Verdict"):
        assert f"<strong>{label}</strong>: " in out, label
    assert_ascii_punctuation(html.unescape(out), "HTML report")  # character references such as &#x27; end in ";"


# ---------- Sensing logs in guard.py ----------

def test_sensing_logs_are_plain_sentences(project, caplog):
    guard = Headrace(str(project))

    def boom():
        raise RuntimeError("went wrong")

    class BrokenSync:
        def _needs_sync(self):
            boom()

    guard._scanner.has_changes = boom
    guard._sync_manager = BrokenSync()
    with caplog.at_level(logging.INFO, logger="headrace"):
        result = guard.post_call_sensing_and_sync()
    assert result["status"] == "noop"
    messages = [(r.levelname, r.getMessage()) for r in caplog.records if r.name == "headrace"]
    assert ("WARNING", "incremental scan change detection failed: went wrong") in messages, messages
    assert ("WARNING", "graph.json sync detection failed: went wrong") in messages, messages


# ---------- mermaid comments ----------

def test_cycle_mermaid_comment_matches_graph_json(project):
    from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
    write(project / "pkg" / "alpha.py", "from pkg.beta import b\n")
    write(project / "pkg" / "beta.py", "from pkg.alpha import a\n")
    guard = Headrace(str(project))
    ours = guard.visualize("cycles")
    graph = {"directed": True, "nodes": [{"id": "a"}, {"id": "b"}],
             "links": [{"source": "a", "target": "b", "relation": "imports"},
                       {"source": "b", "target": "a", "relation": "imports"}]}
    write(project / ".headrace" / "external-graph.json", json.dumps(graph))
    reader = GraphJsonReader(str(project))
    assert reader.load()
    theirs = GraphJsonVisualizer(reader).generate_circular_mermaid()

    def comments(mermaid):
        return [line.strip()[2:].strip() for line in mermaid.splitlines() if line.strip().startswith("%%")]
    assert "Circular dependency edges" in comments(theirs)
    assert "Circular dependency edges" in comments(ours)
