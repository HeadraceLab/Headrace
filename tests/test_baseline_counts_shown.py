"""Rework B3-7 (review of batch 3, L1-7 and L1-8): the text and Markdown outputs of check say how many known findings
were not counted; report's statistics, and pre-commit's headers, count what is counted (a known error is not among
"errors"); and report's fixed count equals check's, the entries of deleted files included."""
import json
import subprocess
import sys

import pytest

from headrace import cli
from headrace.baseline import finding_entry, render
from headrace.guard import Headrace

VIEW = "from src.repositories.r import get\n\n\ndef badName():\n    return get()\n"


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    for d in ("src/views", "src/repositories"):
        (root / d).mkdir(parents=True)
    (root / "src" / "repositories" / "r.py").write_text("def get():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views" / "v.py").write_text(VIEW, encoding="utf-8")
    (root / "src" / "views" / "gone.py").write_text("def otherName():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(root), baseline=False)
    entries = [finding_entry(v, rel) for rel in ("src/views/v.py", "src/views/gone.py")
               for v in guard.check_file(rel).violations]
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-13T00:00:00Z"), encoding="utf-8")
    (root / "src" / "views" / "gone.py").unlink()
    monkeypatch.chdir(root)
    return root


def test_check_text_and_markdown_say_how_many_known_findings_were_not_counted(project, monkeypatch, capsys):
    _, text = _run(monkeypatch, capsys, "check", "src/views/v.py")
    assert "\nVerdict: ✅ pass\n3 known findings from the baseline not counted\n" in text
    _, md = _run(monkeypatch, capsys, "check", "src/views/v.py", "--format", "markdown")
    assert "**Verdict**: ✅ pass\n**Baseline**: 3 known findings from the baseline not counted\n" in md
    _, plain = _run(monkeypatch, capsys, "check", "src/views/v.py", "--no-baseline")
    assert "known finding" not in plain


def test_report_statistics_count_what_is_counted(project, monkeypatch, capsys):
    _, md = _run(monkeypatch, capsys, "report", ".")
    assert "| error | 0 |" in md and "| warning | 0 |" in md
    assert "Known findings from the baseline, not counted: 3" in md
    _, page = _run(monkeypatch, capsys, "report", ".", "--format", "html")
    assert "<p><strong>Known findings from the baseline, not counted</strong>: 3</p>" in page


def test_report_fixed_equals_check_fixed(project, monkeypatch, capsys):
    _, check = _run(monkeypatch, capsys, "check", ".", "--format", "json")
    _, report = _run(monkeypatch, capsys, "report", ".", "--format", "json")
    fixed = json.loads(check)["baseline"]["fixed"]
    assert fixed == 2 and json.loads(report)["summary"]["baseline"]["fixed"] == fixed


def test_pre_commit_headers_count_what_is_counted(project, monkeypatch, capsys):
    empty = project.parent / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "src/views/v.py"], check=True)
    code, out = _run(monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 0
    assert "\nℹ️  src/views/v.py: 1 known error from the baseline\n" in out
    assert "\nℹ️  src/views/v.py: 1 known warning from the baseline\n" in out
    assert "❌ src/views/v.py" not in out
