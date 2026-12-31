"""Baseline, design rulings 4, 5 and 7 at the command line: check (text, JSON, Markdown; file and directory; with
--severity and --no-baseline), report (Markdown, JSON, HTML) and pre-commit keep every finding, a known one tagged
[baseline], a worsened one [worsened, was N], and count only the new and worsened ones."""
import json
import subprocess
import sys

import pytest

from _size_limits import FUNCTION, limit, over
from headrace import cli
from headrace.baseline import finding_entry, render
from headrace.guard import Headrace

# one line past the end of the range above Python's function limit (design A: asked of the product), a warning
WAS, LIMIT = over("python", FUNCTION), limit("python", FUNCTION)
LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(WAS - 1)) + "\n"
BAD_NAME = "\n\ndef badName():\n    return 1\n"
LONGER = LONG.replace("    x0 = 0\n", "    x0 = 0\n" + "    y = 1\n" * 8)


def _write(root, text, name="a.py"):
    (root / name).write_text(text, encoding="utf-8")


def _snapshot(root, *names):
    guard = Headrace(str(root))
    guard._checker.baseline_enabled = False
    entries = [finding_entry(v, name) for name in names for v in guard.check_file(name).violations]
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-13T00:00:00Z"), encoding="utf-8")
    return entries


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    root.mkdir()
    _write(root, LONG + BAD_NAME)
    _snapshot(root, "a.py")
    _write(root, LONGER + BAD_NAME)  # the function grows by 8 lines: one worsened finding
    _write(root, "def otherName():\n    return 2\n", "b.py")  # a new file: new findings
    monkeypatch.chdir(root)
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_check_text_tags_known_and_worsened_findings(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", "a.py")
    assert code == 0 and "Risk score: 10/100" in out
    assert f"  ⚠️ [naming] [baseline] (line {WAS + 11}) function name 'badName'" in out
    assert f"[size] [worsened, was {WAS}] (line 1) function 'long_one' exceeds {LIMIT} lines ({WAS + 8} lines)" in out


def test_check_json_keeps_every_finding_with_its_mark_and_the_counts(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", ".", "--format", "json")
    data = json.loads(out)
    marks = [(v["file"], v["type"], v.get("baseline"), v.get("was")) for v in data["violations"]]
    assert ("a.py", "size", "worsened", WAS) in marks and ("a.py", "naming", "known", None) in marks
    assert {m for f, _, m, _ in marks if f == "b.py"} == {"new"}
    assert data["baseline"] == {"file": ".headrace/baseline.json", "known": 2, "new": 2, "worsened": 1, "fixed": 0}
    assert data["summary"] == ("✅ low risk (max 15/100): all 2 files pass; 0 errors, 2 warnings, 1 info; "
                               "2 known findings from the baseline not counted")


def test_a_severity_filter_keeps_the_marks(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", "a.py", "--severity", "warning", "--format", "json")
    data = json.loads(out)
    assert data["risk_score"] == 10 and code == 0
    assert data["baseline"] == {"file": ".headrace/baseline.json", "known": 1, "new": 0, "worsened": 1, "fixed": 0}
    assert sorted(v["baseline"] for v in data["violations"]) == ["known", "worsened"]
    assert data["summary"] == ("✅ low risk (10/100): 0 errors, 1 warning, 0 info; "
                               "1 known finding from the baseline not counted")


def test_check_markdown_tags_the_description(project, monkeypatch, capsys):
    _, out = _run(monkeypatch, capsys, "check", "a.py", "--format", "markdown")
    assert "| naming | warning | [baseline] function name 'badName'" in out
    assert f"| size | warning | [worsened, was {WAS}] function 'long_one' exceeds {LIMIT} lines ({WAS + 8} lines) |" in out


def test_no_baseline_counts_every_finding(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", "a.py", "--no-baseline", "--format", "json")
    data = json.loads(out)
    assert data["risk_score"] == 25 and "baseline" not in data
    assert all("baseline" not in v for v in data["violations"])


def test_a_known_error_alone_exits_zero(tmp_path, monkeypatch, capsys):
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "repositories").mkdir(parents=True)
    _write(tmp_path / "src" / "repositories", "def get():\n    return 1\n", "r.py")
    _write(tmp_path / "src" / "views", "from src.repositories.r import get\n", "v.py")
    _snapshot(tmp_path, "src/views/v.py")
    monkeypatch.chdir(tmp_path)
    assert _run(monkeypatch, capsys, "check", "src/views/v.py")[0] == 0
    assert _run(monkeypatch, capsys, "check", "src/views/v.py", "--no-baseline")[0] == 1


def test_report_keeps_every_finding_with_its_mark(project, monkeypatch, capsys):
    _, out = _run(monkeypatch, capsys, "report", ".", "--format", "json")
    data = json.loads(out)
    assert ("naming", "known") in [(v["type"], v.get("baseline")) for v in data["violations"]]
    assert data["summary"]["baseline"] == {"file": ".headrace/baseline.json", "known": 2, "new": 2, "worsened": 1,
                                           "fixed": 0}
    assert data["summary"]["go_ahead"] is True
    _, md = _run(monkeypatch, capsys, "report", ".")
    assert "- ⚠️ [baseline] function name 'badName'" in md and f"- ⚠️ [worsened, was {WAS}] function 'long_one'" in md
    _, page = _run(monkeypatch, capsys, "report", ".", "--format", "html")
    assert "<td>[baseline] function name &#x27;badName&#x27;" in page
    _, plain = _run(monkeypatch, capsys, "report", ".", "--format", "json", "--no-baseline")
    assert "baseline" not in json.loads(plain)["summary"]


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def test_pre_commit_lists_known_findings_tagged_and_counts_them_apart(project, git_env, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "a.py"], check=True)
    code, out = _run(monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 0
    assert "   - [baseline] function name 'badName'" in out
    assert f"   - [worsened, was {WAS}] function 'long_one' exceeds {LIMIT} lines ({WAS + 8} lines)" in out
    assert "   ℹ️ a.py: 2 known findings from the baseline not counted" in out


def test_the_entries_of_a_deleted_file_count_as_fixed_in_a_directory_check(project, monkeypatch, capsys):
    (project / "a.py").unlink()
    _, out = _run(monkeypatch, capsys, "check", ".", "--format", "json")
    assert json.loads(out)["baseline"] == {"file": ".headrace/baseline.json", "known": 0, "new": 2, "worsened": 0,
                                           "fixed": 3}
