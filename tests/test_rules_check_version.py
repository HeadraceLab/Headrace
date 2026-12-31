"""The version in `headrace rules check` (feature wishes of 2026-11-20, ruling A12): the first info finding names the
Headrace version and the directory of the package that runs, so a mixed setup (another install earlier on PATH) shows;
the JSON output stays a list."""
import json
import sys
from pathlib import Path

import headrace
from headrace import cli

VERSION_LINE = f"Headrace {headrace.__version__} ({Path(headrace.__file__).resolve().parent})"


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _extra_lines():
    """rules check's line without the tree-sitter extra, exactly, second after the version line (class-methods-check,
    NS4): one line without the extra, none with it"""
    from headrace.cli_rules import extra_lines
    return [f"info: {item['message']}" for item in extra_lines()]


def test_the_first_finding_of_rules_check_is_the_version(tmp_path, monkeypatch, capsys):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    code, out = run(["rules", "check"], monkeypatch, capsys, tmp_path)
    lines = out.splitlines()
    assert lines[1:1 + len(_extra_lines())] == _extra_lines()  # second without the extra (NS4)
    lines = lines[:1] + lines[1 + len(_extra_lines()):]
    assert code == 0 and lines[0] == f"info: {VERSION_LINE}"
    assert lines[1] == "info: no rules file, the built-in default rules apply (headrace init creates one)"


def test_the_json_output_stays_a_list_with_the_version_first(tmp_path, monkeypatch, capsys):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    _, out = run(["rules", "check", "--format", "json"], monkeypatch, capsys, tmp_path)
    findings = json.loads(out)
    assert isinstance(findings, list) and findings[0] == {"level": "info", "message": VERSION_LINE, "file": None}


def test_the_version_is_the_first_finding_before_an_error(tmp_path, monkeypatch, capsys):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("size: 3\n", encoding="utf-8")
    code, out = run(["rules", "check", "--format", "json"], monkeypatch, capsys, tmp_path)
    findings = json.loads(out)
    assert code == 1 and findings[0]["message"] == VERSION_LINE
    assert any(f["level"] == "error" for f in findings[1:])
