"""The text output of a single-file check for a result for which no check ran (ruling V1 of the follow-up round of
2026-11-13): the line "Verdict: <the result's summary>" replaces "Verdict: ✅ pass", the lines "Risk score: 0/100"
and "✅ no violations found" are not printed, the "Skipped:" lines stay, the exit code is unchanged. Every other
result prints as before."""
import json
import sys

import pytest

from _size_limits import thresholds_line
from headrace.cli import main

LONG = "def BadFunctionName():\n" + "".join(f"    x{i} = {i}\n" for i in range(60)) + "    return 0\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "core.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "native").mkdir()
    (root / "native" / "big.c").write_text(LONG, encoding="utf-8")
    (root / "gen").mkdir()
    (root / "gen" / "x.py").write_text(LONG, encoding="utf-8")
    (root / ".gitignore").write_text("gen/\n", encoding="utf-8")
    (root / "legacy").mkdir()
    (root / "legacy" / "old.py").write_text(LONG, encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": ["legacy/*"]}}), encoding="utf-8")
    return root


def _run(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    code = main()
    return code, capsys.readouterr().out


CASES = [
    ("native/big.c", "⏭️ not checked, Headrace has no checks for .c files: native/big.c",
     "Skipped: all checks (Headrace has no checks for .c files)"),
    ("gen/x.py", "⏭️ not checked, ignored by .gitignore: gen/x.py", "Skipped: file ignored by .gitignore"),
    ("legacy/old.py", "⏭️ exempted from checks by ignore_patterns: legacy/old.py",
     "Skipped: file exempted by ignore_patterns"),
]


@pytest.mark.parametrize("rel,summary,skipped", CASES)
def test_the_verdict_is_the_summary_of_a_not_checked_result(project, monkeypatch, capsys, rel, summary, skipped):
    code, out = _run(project, monkeypatch, capsys, rel)
    assert code == 0
    lines = out.splitlines()
    assert f"Verdict: {summary}" in lines
    assert "Verdict: ✅ pass" not in lines
    assert not any(line.startswith("Risk score:") for line in lines), out
    assert "✅ no violations found" not in out
    assert skipped in lines


def test_the_whole_text_of_a_not_checked_result(project, monkeypatch, capsys):
    code, out = _run(project, monkeypatch, capsys, "native/big.c")
    assert code == 0
    assert out == ("\nCheck result: native/big.c\n"
                   "Verdict: ⏭️ not checked, Headrace has no checks for .c files: native/big.c\n"
                   "\nSkipped: all checks (Headrace has no checks for .c files)\n"
                   + thresholds_line("built-in defaults") + "\n")


def test_outside_the_scope_and_exempt_read_their_summary(project, monkeypatch, capsys):
    (project / ".headrace" / "rules.yaml").write_text(
        "scope: ['src/**', 'legacy/**']\nexemptions:\n  - pattern: 'src/app/core.py'\n    reason: kept as is\n",
        encoding="utf-8")
    (project / "other").mkdir()
    (project / "other" / "y.py").write_text(LONG, encoding="utf-8")
    code, out = _run(project, monkeypatch, capsys, "other/y.py")
    assert code == 0 and "Verdict: ⏭️ not checked, outside the scope of the rules file: other/y.py" in out
    assert "Risk score:" not in out
    code, out = _run(project, monkeypatch, capsys, "src/app/core.py")
    assert code == 0 and "Verdict: ⏭️ exempt from checks: src/app/core.py (kept as is)" in out
    assert "Risk score:" not in out and "✅ no violations found" not in out


def test_a_checked_file_prints_as_before(project, monkeypatch, capsys):
    code, out = _run(project, monkeypatch, capsys, "src/app/core.py")
    assert code == 0
    lines = out.splitlines()
    assert lines[1] == "Check result: src/app/core.py"
    # The Points line follows the risk score (feature wish W2, ruling A3 of 2026-11-20)
    assert lines[2].startswith("Risk score: ") and lines[3].startswith("Points: ") and lines[4] == "Verdict: ✅ pass", out


def test_a_failing_file_prints_as_before(project, monkeypatch, capsys):
    (project / "src" / "app" / "bad.py").write_text("def f(:\n", encoding="utf-8")
    code, out = _run(project, monkeypatch, capsys, "src/app/bad.py")
    assert code == 1
    assert "Verdict: ❌ does not pass" in out.splitlines() and "Risk score: " in out


def test_directory_mode_prints_as_before(project, monkeypatch, capsys):
    code, out = _run(project, monkeypatch, capsys, ".")
    assert code == 0
    lines = out.splitlines()
    assert lines[2].startswith("Risk score: ") and lines[3] == "Verdict: ✅ pass", out


def test_json_is_unchanged(project, monkeypatch, capsys):
    code, out = _run(project, monkeypatch, capsys, "native/big.c", "--format", "json")
    report = json.loads(out)
    assert code == 0 and report["risk_score"] == 0 and report["go_ahead"] is True


@pytest.mark.parametrize("rel,summary,skipped", CASES)
def test_markdown_follows_the_text_output(project, monkeypatch, capsys, rel, summary, skipped):
    """Ruling V1b: the verdict line carries the summary and the score line is left out"""
    code, out = _run(project, monkeypatch, capsys, rel, "--format", "markdown")
    assert code == 0
    lines = out.splitlines()
    assert f"**Verdict**: {summary}" in lines
    assert not any(line.startswith("**Risk score**") for line in lines), out
    assert "✅ no violations found" not in out
    assert f"- {skipped[len('Skipped: '):]}" in lines


def test_markdown_of_a_checked_file_is_unchanged(project, monkeypatch, capsys):
    code, out = _run(project, monkeypatch, capsys, "src/app/core.py", "--format", "markdown")
    assert code == 0 and "**Verdict**: ✅ pass" in out.splitlines()
    assert any(line.startswith("**Risk score**: ") for line in out.splitlines())
