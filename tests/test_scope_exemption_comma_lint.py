"""Commas in list items of scope and exemptions: headrace rules check names them, and a pattern of only commas is invalid.

A scope list item and an exemption pattern are one glob each and are not split on commas (CONFIG.md, section 10), so
"src/**, legacy/**" written there is one glob that most likely matches nothing. rules check gives a warning for every
such item that matches no file ("pattern contains a comma; list items are not split"), next to the existing warning
for a scope or an exemption that matches no file, so a mistyped list cannot quietly leave every file unchecked; an
item that matches files holds a literal comma of a path and gets no warning. A scope written as one
string is split on commas and gets no such warning. An exemption pattern made only of commas and blanks holds no glob
and is skipped like a missing pattern, as such a scope item is.
"""
import logging
import re
import sys
from pathlib import Path

import pytest

import _changelog
from headrace.cli import main
from headrace.config import ConfigManager

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^(error|warning|info): \S")
COMMA = "pattern contains a comma; list items are not split"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    for rel in ("src/views/page.py", "data,v2/gen.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


def _lint(root, monkeypatch, capsys, rules):
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    main()
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    for line in lines:
        assert LINE.match(line), line
    return lines


def _levels(lines, level):
    return [line[len(level) + 2:] for line in lines if line.startswith(level + ": ")]


@pytest.mark.parametrize("item", ["src/**, legacy/**", "src/**,legacy/**"], ids=["comma-and-space", "comma"])
def test_a_scope_item_with_a_comma_is_a_warning(project, monkeypatch, capsys, item):
    lines = _lint(project, monkeypatch, capsys, f'scope: ["{item}"]\n')
    assert _levels(lines, "warning") == [f"scope item '{item}': {COMMA}"]
    assert [line.startswith(f"scope '{item}' matches no source file of the project")  # an error since scope-empty
            for line in _levels(lines, "error")] == [True], lines


def test_the_comma_warning_names_each_item(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'scope: ["src/views/**", "lib/**,gen/**"]\n')
    assert _levels(lines, "warning") == ["scope 'lib/**,gen/**' names nothing in the project: lib is not in the "
                                         "project",
                                         f"scope item 'lib/**,gen/**': {COMMA}"]


def test_a_literal_comma_in_a_scope_item_that_matches_files_raises_no_warning(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'scope: ["data,v2/**"]\n')
    assert _levels(lines, "warning") == []


def test_a_single_scope_string_with_commas_raises_no_warning(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'scope: "src/views/**, lib/**"\n')
    assert _levels(lines, "warning") == ["scope 'lib/**' names nothing in the project: lib is not in the project"]


@pytest.mark.parametrize("pattern", ["src/views/**, gen/**", "src/views/**,gen/**"], ids=["comma-and-space", "comma"])
def test_an_exemption_pattern_with_a_comma_is_a_warning(project, monkeypatch, capsys, pattern):
    lines = _lint(project, monkeypatch, capsys, f'exemptions:\n  - pattern: "{pattern}"\n    reason: generated\n')
    assert _levels(lines, "warning") == [f"exemption '{pattern}': {COMMA}",
                                         f"exemption '{pattern}' matches no scanned file"]  # src/views is there


def test_an_exemption_pattern_without_a_comma_raises_no_comma_warning(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'exemptions:\n  - pattern: "src/views/**"\n    reason: generated\n')
    assert _levels(lines, "warning") == []


@pytest.mark.parametrize("pattern", [" , ", ",", ",,"])
def test_an_exemption_pattern_of_only_commas_and_blanks_is_skipped(project, caplog, pattern):
    (project / ".headrace" / "rules.yaml").write_text(
        f'exemptions:\n  - pattern: "{pattern}"\n    reason: generated\n  - pattern: gen/**\n    reason: generated\n',
        encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(project).get_exemptions() == [{"pattern": "gen/**", "reason": "generated"}]
    assert any("exemptions item 1 is missing pattern (string), skipped" in r.getMessage() for r in caplog.records)


def test_rules_check_reports_an_exemption_pattern_of_only_commas_as_an_error(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'exemptions:\n  - pattern: ","\n    reason: generated\n')
    assert any("exemptions item 1 is missing pattern (string), skipped" in m for m in _levels(lines, "error"))


# ---------- documentation ----------

def test_config_lists_the_comma_warning():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    section_1 = text.split("\n## 1. ", 1)[1].split("\n## ", 1)[0]
    assert "a `scope` list item or an `exemptions` pattern that contains a comma" in section_1
    section_10 = text.split("\n## 10. ", 1)[1].split("\n## ", 1)[0]
    assert COMMA in section_10


def test_changelog_lists_the_comma_warning():
    section = _changelog.section("internal 0.1.1")
    assert "`scope` list items and `exemptions` patterns that contain a comma" in section
