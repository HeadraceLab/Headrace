"""headrace rules check: a list item that holds a comma (a scope item, an exemption pattern, or an item of a layer's
pattern list) is one glob, and the check names it only when it matches no file, since an item such as "data,v2/**"
that matches files is a literal comma in a path; error findings show the rules file by its project-relative path, as
the warnings do."""
import re
import sys

import pytest

import _changelog
from headrace.cli import main

COMMA = "pattern contains a comma; list items are not split"
LINE = re.compile(r"^(error|warning|info): \S")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    for rel in ("src/views/page.py", "data,v2/gen.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


def _lint(root, monkeypatch, capsys, rules, *extra):
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root), *extra])
    main()
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    for line in lines:
        assert LINE.match(line), line
    return lines


def _levels(lines, level):
    return [line[len(level) + 2:] for line in lines if line.startswith(level + ": ")]


# ---------- commas in list items ----------

def test_a_scope_item_with_a_comma_that_matches_files_raises_no_warning(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'scope: ["data,v2/**", "src/**"]\n')
    assert _levels(lines, "warning") == []


def test_a_scope_item_with_a_comma_that_matches_no_file_is_named(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'scope: ["src/**", "lib/**, gen/**"]\n')
    assert _levels(lines, "warning") == [
        "scope 'lib/**, gen/**' names nothing in the project: lib is not in the project",  # the one warning (5063a93d)
        f"scope item 'lib/**, gen/**': {COMMA}"]


def test_an_exemption_with_a_comma_that_matches_files_raises_no_warning(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, 'exemptions:\n  - pattern: "data,v2/**"\n    reason: generated\n')
    assert _levels(lines, "warning") == []


def test_an_exemption_with_a_comma_that_matches_only_files_outside_scope_raises_no_comma_warning(
        project, monkeypatch, capsys):
    """As for a layer's pattern items, an exemption pattern that matches files outside scope holds a literal comma of a
    path, so the comma warning is left out"""
    rules = 'scope: ["src/**"]\nexemptions:\n  - pattern: "data,v2/**"\n    reason: generated\n'
    lines = _lint(project, monkeypatch, capsys, rules)
    assert not any(COMMA in line for line in lines), lines

def test_a_layer_pattern_item_with_a_comma_that_matches_no_file_is_named(project, monkeypatch, capsys):
    rules = 'layers:\n  - name: views\n    pattern: ["src/views/**", "src/pages/**, src/forms/**"]\n'
    lines = _lint(project, monkeypatch, capsys, rules)
    assert _levels(lines, "warning") == [f"layer 'views': pattern item 'src/pages/**, src/forms/**': {COMMA}"]
    assert ("layers[].pattern 'src/pages/**, src/forms/**' names nothing in the project: src/pages is not in the "
            "project") in _levels(lines, "info")  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


def test_a_layer_pattern_item_with_a_comma_that_matches_files_raises_no_warning(project, monkeypatch, capsys):
    rules = 'layers:\n  - name: generated\n    pattern: ["data,v2/**"]\n'
    lines = _lint(project, monkeypatch, capsys, rules)
    assert _levels(lines, "warning") == []


def test_a_single_string_layer_pattern_is_split_and_raises_no_comma_warning(project, monkeypatch, capsys):
    rules = 'layers:\n  - name: views\n    pattern: "src/views/**, src/pages/**"\n'
    lines = _lint(project, monkeypatch, capsys, rules)
    assert _levels(lines, "warning") == []  # no comma warning; src/pages names nothing (the one line, 5063a93d)
    assert ("layers[].pattern 'src/pages/**' names nothing in the project: src/pages is not in the project"
            in _levels(lines, "info"))  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


# ---------- paths in error findings ----------

def test_error_findings_show_the_rules_file_by_its_project_relative_path(project, monkeypatch, capsys):
    """The warnings of keys whose fallback checks as much, and the refusal of a mistake that would loosen the gate
    (design K1, line A1), alike"""
    lines = _lint(project, monkeypatch, capsys, "naming:\n  ignore: 5\nscope: 5\n")
    errors = _levels(lines, "error")
    assert errors == ["rules file .headrace/rules.yaml: naming.ignore should be a string or a list of strings, ignored",
                      "rules file .headrace/rules.yaml: scope should be a non-empty list of glob patterns, ignored"], errors
    assert not any(str(project) in line for line in lines), lines
    lines = _lint(project, monkeypatch, capsys, "naming: 5\nsize:\n  max_file_lines: -1\n")
    errors = _levels(lines, "error")
    assert errors and all(error.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: "
                                           ".headrace/rules.yaml (") for error in errors), errors
    assert not any(str(project) in line for line in lines), lines


def test_a_rules_file_that_cannot_be_parsed_is_shown_by_its_project_relative_path(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, "size: [\n")
    errors = [line for line in _levels(lines, "error") if line.startswith("rules file ")]
    assert len(errors) == 1 and errors[0].startswith(
        "rules file cannot be parsed, using the default rules: .headrace/rules.yaml ("), errors
    assert not any(str(project) in line for line in lines), lines


def test_a_rules_file_given_with_config_inside_the_project_is_shown_relative(project, monkeypatch, capsys):
    (project / "conf").mkdir()
    (project / "conf" / "rules.yaml").write_text("naming: 5\n", encoding="utf-8")
    lines = _lint(project, monkeypatch, capsys, "", "--config", str(project / "conf" / "rules.yaml"))
    assert _levels(lines, "error") == [  # a refusal (design K1, line A1)
        "rules file cannot be loaded, a mistake in it would loosen the gate: conf/rules.yaml (naming at line 1 is 5; a "
        "right value is a mapping of its keys)"]


def test_a_rules_file_outside_the_project_is_shown_as_given(project, tmp_path, monkeypatch, capsys):
    outside = tmp_path / "shared-rules.yaml"
    outside.write_text("naming: 5\n", encoding="utf-8")
    lines = _lint(project, monkeypatch, capsys, "", "--config", str(outside))
    assert _levels(lines, "error") == [  # a refusal (design K1, line A1)
        f"rules file cannot be loaded, a mistake in it would loosen the gate: {outside} (naming at line 1 is 5; a right "
        "value is a mapping of its keys)"]


# ---------- a layer pattern item with a comma outside scope ----------

def test_a_layer_pattern_item_with_a_comma_that_matches_only_files_outside_scope(project, monkeypatch, capsys):
    """An item that matches a file outside scope holds a literal comma of a path: the layer is only an info"""
    (project / "legacy").mkdir()
    (project / "legacy" / "a,b.py").write_text("x = 1\n", encoding="utf-8")
    rules = 'scope: ["src/**"]\nlayers:\n  - name: views\n    pattern: ["src/views/**"]\n' \
            '  - name: legacy\n    pattern: ["legacy/a,b.py"]\n'
    lines = _lint(project, monkeypatch, capsys, rules)
    assert _levels(lines, "warning") == []
    assert "layer 'legacy' lies outside scope; imports of its files still count for layer dependencies" in \
        _levels(lines, "info")
    assert not any(COMMA in line for line in lines), lines


# ---------- paths in enforcement error findings ----------

def _enforcement_errors(lines):
    return [line for line in _levels(lines, "error") if line.startswith("enforcement layer configuration")]


def test_enforcement_json_errors_show_its_project_relative_path(project, monkeypatch, capsys):
    """The warnings of keys whose fallback blocks as much, and the refusal of a mistake that would loosen the gate
    (design K1, line A1), alike"""
    (project / ".headrace" / "enforcement.json").write_text(
        '{"enforcement": {"enabled": "yes", "ignore_patterns": 5}}', encoding="utf-8")
    lines = _lint(project, monkeypatch, capsys, "")
    errors = _enforcement_errors(lines)
    assert len(errors) == 2 and all(line.startswith("enforcement layer configuration .headrace/enforcement.json: ")
                                    for line in errors), errors
    (project / ".headrace" / "enforcement.json").write_text('{"enforcement": {"rules": [{"bogus": 1}]}}',
                                                             encoding="utf-8")
    refused = [line for line in _enforcement_errors(_lint(project, monkeypatch, capsys, ""))
               if line.startswith("enforcement layer configuration cannot be loaded, a mistake in it would loosen")]
    assert len(refused) == 1 and ": .headrace/enforcement.json (enforcement.rules[1].check_type at line 1 is " in \
        refused[0], refused


def test_an_enforcement_json_that_cannot_be_parsed_is_shown_by_its_project_relative_path(project, monkeypatch,
                                                                                         capsys):
    (project / ".headrace" / "enforcement.json").write_text("{", encoding="utf-8")
    lines = _lint(project, monkeypatch, capsys, "")
    errors = _enforcement_errors(lines)
    assert len(errors) == 1 and errors[0].startswith(
        "enforcement layer configuration cannot be parsed, using the default rules and exempting no files: "
        ".headrace/enforcement.json ("), errors


def test_enforcement_section_errors_of_rules_yaml_show_its_project_relative_path(project, monkeypatch, capsys):
    # keys whose fallback blocks as much (rules that are no list is a refusal: design K1, line A1)
    lines = _lint(project, monkeypatch, capsys, "enforcement:\n  enabled: maybe\n  ignore_patterns: 5\n")
    errors = _enforcement_errors(lines)
    assert len(errors) == 2 and all(line.startswith("enforcement layer configuration .headrace/rules.yaml: ")
                                    for line in errors), errors


# ---------- the documentation ----------

ENFORCEMENT_PATH = "the enforcement layer configuration by its project-relative path as well, such as " \
                   "`.headrace/enforcement.json`"


def _repo_text(rel):
    from pathlib import Path
    return (Path(__file__).resolve().parent.parent / rel).read_text(encoding="utf-8")


def test_config_section_1_states_how_findings_name_the_enforcement_configuration():
    text = _repo_text("CONFIG.md")
    section = text[text.index("\n## 1. "):text.index("\n## 2. ")]
    assert ENFORCEMENT_PATH in section


def test_changelog_states_how_findings_name_the_enforcement_configuration():
    assert ENFORCEMENT_PATH in _changelog.section("internal 0.1.1")
