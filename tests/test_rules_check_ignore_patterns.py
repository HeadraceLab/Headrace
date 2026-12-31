"""enforcement.ignore_patterns in headrace rules check: an item that matches no scanned file, and one with a comma.

Each item of an ignore_patterns list is one glob and is not split on commas (CONFIG.md, section 8), so
"gen/**, vendor/**" written there is one glob that most likely matches nothing, and an item that matches no scanned
file exempts nothing. rules check names both, as it does for exemptions: a warning for an item that contains a comma
and matches no source file, in scope or not ("pattern contains a comma; list items are not split"; an item that
matches files holds a literal comma of a path), and a warning for an item that matches no scanned file (no source file
in scope), whatever the comma. An item matches the way ignore_patterns do at every entry point: on the
project-relative path, and, for a pattern without "/", on the file name in any directory. The findings come from the
ignore_patterns in effect (.headrace/enforcement.json first, otherwise the enforcement section of .headrace/rules.yaml),
so a single string is split on commas and each piece is linted on its own.
"""
import json
import re
import sys
from pathlib import Path

import pytest

import _changelog
from headrace.cli import main

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^(error|warning|info): \S")
COMMA = "pattern contains a comma; list items are not split"
ENFORCEMENT = ".headrace/enforcement.json"  # the file of its findings (answer 11)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    for rel in ("src/app/main.py", "data,v2/gen.py", "proto/user_pb2.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


def _enforcement(root, patterns):
    (root / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": patterns}}), encoding="utf-8")


def _run(root, monkeypatch, capsys, *options):
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root), *options])
    code = main()
    return code, capsys.readouterr().out


def _lint(root, monkeypatch, capsys):
    code, out = _run(root, monkeypatch, capsys)
    assert code == 0, out
    lines = [line for line in out.splitlines() if line.strip()]
    for line in lines:
        assert LINE.match(line), line
    assert _levels(lines, "error") == [], lines
    return lines


def _levels(lines, level):
    return [line[len(level) + 2:] for line in lines if line.startswith(level + ": ")]


def _named_nothing(lines):
    """The lines on an item that names nothing: an info, since it exempts nothing (the lead's ruling of 2026-12-02
    03:10, the level follows the consequence)"""
    return [line for line in _levels(lines, "info") if " names nothing in the project: " in line]


@pytest.mark.parametrize("item", ["gen/**, vendor/**", "gen/**,vendor/**"], ids=["comma-and-space", "comma"])
def test_each_item_gets_the_findings_of_an_exemption_pattern(project, monkeypatch, capsys, item):
    _enforcement(project, [item, "data,v2/**", "vendor/**", "src/app/**"])
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == [f"ignore_patterns '{item}': {COMMA}"]
    assert _named_nothing(lines) == [
        f"enforcement.ignore_patterns '{item}' names nothing in the project: gen is not in the project",
        "enforcement.ignore_patterns 'vendor/**' names nothing in the project: vendor is not in the project"]


def test_an_item_with_a_comma_that_matches_files_raises_no_warning(project, monkeypatch, capsys):
    _enforcement(project, ["data,v2/**"])
    assert _levels(_lint(project, monkeypatch, capsys), "warning") == []


def test_an_item_without_a_comma_that_matches_no_file_gets_only_the_matches_no_file_warning(project, monkeypatch,
                                                                                            capsys):
    _enforcement(project, ["vendor/**"])
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == []
    assert _named_nothing(lines) == [
        "enforcement.ignore_patterns 'vendor/**' names nothing in the project: vendor is not in the project"]


def test_items_that_match_files_raise_no_warning(project, monkeypatch, capsys):
    _enforcement(project, ["src/app/**", "src/app/main.py"])
    assert _levels(_lint(project, monkeypatch, capsys), "warning") == []


def test_a_pattern_without_a_slash_matches_file_names_in_any_directory(project, monkeypatch, capsys):
    """*_pb2.py exempts proto/user_pb2.py at every entry point, so it matches a scanned file"""
    _enforcement(project, ["*_pb2.py", "*_grpc.py"])
    assert _levels(_lint(project, monkeypatch, capsys), "warning") == [
        "ignore_patterns '*_grpc.py' matches no scanned file"]


def test_a_single_string_is_split_on_commas_and_each_piece_is_linted(project, monkeypatch, capsys):
    _enforcement(project, "src/app/**, vendor/**")
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == []
    assert _named_nothing(lines) == [
        "enforcement.ignore_patterns 'vendor/**' names nothing in the project: vendor is not in the project"]


def test_an_item_that_matches_only_files_outside_scope_matches_no_scanned_file(project, monkeypatch, capsys):
    """As for an exemption: outside scope no check runs, so the item exempts nothing; its comma is a literal comma of a
    path, so there is no comma warning"""
    (project / ".headrace" / "rules.yaml").write_text('scope: ["src/**"]\n', encoding="utf-8")
    _enforcement(project, ["data,v2/**"])
    assert _levels(_lint(project, monkeypatch, capsys), "warning") == [
        "ignore_patterns 'data,v2/**' matches no scanned file"]


def test_the_enforcement_section_of_the_rules_file_is_linted_without_enforcement_json(project, monkeypatch, capsys):
    (project / ".headrace" / "rules.yaml").write_text(
        'enforcement:\n  ignore_patterns: ["gen/**, vendor/**", "src/app/**"]\n', encoding="utf-8")
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == [f"ignore_patterns 'gen/**, vendor/**': {COMMA}"]
    assert _named_nothing(lines) == [
        "enforcement.ignore_patterns 'gen/**, vendor/**' names nothing in the project: gen is not in the project"]


def test_the_json_output_carries_the_findings(project, monkeypatch, capsys):
    _enforcement(project, ["gen/**, vendor/**", "data,v2/**", "vendor/**", "src/app/**"])
    code, out = _run(project, monkeypatch, capsys, "--format", "json")
    assert code == 0, out
    findings = json.loads(out)
    assert [finding for finding in findings if finding["level"] != "info"] == [
        {"level": "warning", "message": f"ignore_patterns 'gen/**, vendor/**': {COMMA}", "file": ENFORCEMENT},
    ]
    assert [finding for finding in findings if "names nothing" in finding["message"]] == [
        {"level": "info", "file": ENFORCEMENT, "message": "enforcement.ignore_patterns 'gen/**, vendor/**' "
                                                          "names nothing in the project: gen is not in the project"},
        {"level": "info", "file": ENFORCEMENT, "message": "enforcement.ignore_patterns 'vendor/**' names nothing in "
                                                          "the project: vendor is not in the project"}]


# ---------- documentation ----------

def _config_section(number):
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text.split(f"\n## {number}. ", 1)[1].split("\n## ", 1)[0]


def test_config_section_1_lists_the_ignore_patterns_findings():
    section = _config_section(1)
    assert ("likewise an item of `enforcement.ignore_patterns` (`ignore_patterns '<item>' matches no scanned file`)"
            in section)
    assert "an item of a layer's `pattern` list or of `enforcement.ignore_patterns`" in section


def test_config_section_8_shows_both_findings_as_rules_check_prints_them():
    """The examples are the messages of test_each_item_gets_the_findings_of_an_exemption_pattern"""
    section = _config_section(8)
    assert "`ignore_patterns 'vendor/**' matches no scanned file`" in section
    assert f"`ignore_patterns 'gen/**, vendor/**': {COMMA}`" in section


def test_changelog_lists_the_ignore_patterns_findings_under_unreleased():
    added = _changelog.subsection("internal 0.1.2", "Added")
    assert "`headrace rules check` lints `enforcement.ignore_patterns` as it lints `exemptions`" in added
    assert "`ignore_patterns '<item>' matches no scanned file`" in added
