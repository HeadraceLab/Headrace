"""The output of check (headrace.cli_check_output): the lines of the feature wishes of 2026-11-20, cluster A.

W2 (A3, A4): the text output of check for one file prints a Points line after the risk score, the points each
violation type adds (highest first, then by name), when there are any; with --severity they are those of the shown
result."""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli

SIX_BAD_NAMES = "".join(f"def Bad{c}():\n    return 1\n\n\n" for c in "ABCDEF")


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


# ---------- A3 and A4: the text output and --severity ----------

def test_the_text_output_prints_the_points_after_the_risk_score(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    _, out = run(["check", "pkg/mod.py"], monkeypatch, capsys, project)
    lines = out.splitlines()
    at = lines.index("Risk score: 65/100")
    assert lines[at + 1] == "Points: naming 60, test_presence 5"


def test_the_text_output_prints_no_points_line_without_points(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    _, out = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert "Points:" not in out


def test_with_severity_the_points_are_those_of_the_shown_result(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    _, out = run(["check", "pkg/mod.py", "--severity", "warning", "--format", "json"], monkeypatch, capsys, project)
    data = json.loads(out)
    assert data["score_points"] == {"naming": 60} and data["risk_score"] == 60


# ---------- W1 (A8): the reason after the verdict line ----------

def test_the_text_output_prints_the_reason_after_the_verdict(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    code, out = run(["check", "pkg/mod.py"], monkeypatch, capsys, project)
    lines = out.splitlines()
    at = lines.index("Verdict: ❌ does not pass")
    assert code == 1 and lines[at + 1] == "Reason: risk score reached threshold 60: naming 60 + test_presence 5 = 65"


def test_a_file_that_passes_prints_no_reason(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    _, out = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert "Reason:" not in out


def test_an_error_prints_its_reason(project, monkeypatch, capsys):
    write(project / "pkg" / "bad.py", "def f(:\n")
    _, out = run(["check", "pkg/bad.py"], monkeypatch, capsys, project)
    assert "Reason: error-level violations exist" in out.splitlines()
