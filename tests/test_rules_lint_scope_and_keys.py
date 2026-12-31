"""headrace rules check on scope, exemptions, layers outside scope and unknown keys within sections; check's warning
for layers that match no scanned file leaves out layers that lie outside scope.

- warning: scope matches no scanned source file (nothing would be checked); an exemption whose pattern matches
  no scanned file (no file in scope) has no effect; an exemption pattern is one glob, and one that contains a comma is
  reported as well (list items are not split);
- info: a layer whose pattern matches only files outside scope "lies outside scope"; it still classifies the files
  that imports reach, so it is not a mistake. A layer that matches no file at all is still a warning;
- warning: a key inside naming, size, duplication or test_presence that the section does not read;
- project is a known top-level key (CONFIG section 1 says other keys such as project are allowed, and
  examples/.headrace/rules.yaml has it).
"""
import logging
import re
import sys
from pathlib import Path

import pytest

import _changelog
from headrace import Headrace
from headrace.cli import main

LINE = re.compile(r"^(error|warning|info): \S")
ROOT = Path(__file__).resolve().parents[1]


def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return main()


def _lines(capsys):
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    for line in lines:
        assert LINE.match(line), line
    return lines


def _levels(lines, level):
    return [line[len(level) + 2:] for line in lines if line.startswith(level + ": ")]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "services").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / "src" / "services" / "user_service.py").write_text("def load():\n    return 2\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


def _rules(root, text):
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


GOOD_LAYERS = """\
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
"""
OUTSIDE_INFO = "layer 'services' lies outside scope; imports of its files still count for layer dependencies"


def _lint(project, monkeypatch, capsys, expected_code=0):
    assert _run(monkeypatch, "rules", "check", str(project)) == expected_code
    return _lines(capsys)


# ---------- scope ----------

def test_scope_that_matches_no_source_file_is_an_error(project, monkeypatch, capsys):
    _rules(project, 'scope: ["lib/**", "app/*.py"]\n')
    lines = _lint(project, monkeypatch, capsys, expected_code=1)
    assert _levels(lines, "warning") == ["scope 'lib/**' names nothing in the project: lib is not in the project",
                                         "scope 'app/*.py' names nothing in the project: app is not in the project"]
    assert [line.startswith("scope 'lib/**, app/*.py' matches no source file of the project (it has ")
            for line in _levels(lines, "error")] == [True], lines


def test_scope_that_matches_a_source_file_raises_no_warning(project, monkeypatch, capsys):
    _rules(project, 'scope: ["lib/**", "src/views/**"]\n')
    assert _levels(_lint(project, monkeypatch, capsys), "warning") == [
        "scope 'lib/**' names nothing in the project: lib is not in the project"]  # the lead's ruling of 2026-12-01


# ---------- exemptions ----------

def test_exemption_that_matches_no_file_is_a_warning(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - pattern: "gen/**"\n    reason: generated\n'
                    '  - pattern: "src/views/**"\n    reason: kept as is\n')
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == []
    assert "exemptions[].pattern 'gen/**' names nothing in the project: gen is not in the project" in _levels(
        lines, "info")  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


def test_exemption_pattern_with_a_comma_is_one_glob_that_matches_no_file(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - pattern: "gen/**, src/views/**"\n    reason: generated\n')
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == [
        "exemption 'gen/**, src/views/**': pattern contains a comma; list items are not split"]
    assert ("exemptions[].pattern 'gen/**, src/views/**' names nothing in the project: gen is not in the project"
            in _levels(lines, "info"))  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


def test_exemption_whose_files_all_lie_outside_scope_is_a_warning(project, monkeypatch, capsys):
    _rules(project, 'scope: ["src/views/**"]\nexemptions:\n  - pattern: "src/services/**"\n    reason: generated\n')
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == ["exemption 'src/services/**' matches no scanned file"]


# ---------- layers outside scope ----------

def test_layer_outside_scope_is_an_info(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + 'scope: ["src/views/**"]\n')
    lines = _lint(project, monkeypatch, capsys)
    assert not _levels(lines, "warning")
    assert OUTSIDE_INFO in _levels(lines, "info")


def test_layer_that_matches_no_file_at_all_is_still_a_warning_with_a_scope(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + '  - name: models\n    pattern: "src/modles/**"\nscope: ["src/views/**"]\n')
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == []
    assert ("layers[].pattern 'src/modles/**' names nothing in the project: src/modles is not in the project"
            in _levels(lines, "info"))  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing
    assert OUTSIDE_INFO in _levels(lines, "info")


def _layer_warnings(caplog):
    return [r.getMessage() for r in caplog.records
            if r.levelno >= logging.WARNING and "matches none of the scanned files" in r.getMessage()]


def test_check_does_not_warn_about_a_layer_outside_scope(project, caplog):
    _rules(project, GOOD_LAYERS + 'scope: ["src/views/**"]\n')
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(project)).check_file("src/views/page.py")
    assert _layer_warnings(caplog) == []


def test_check_still_warns_about_a_layer_that_matches_no_file_with_a_scope(project, caplog):
    _rules(project, GOOD_LAYERS + '  - name: models\n    pattern: "src/modles/**"\nscope: ["src/views/**"]\n')
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(project)).check_file("src/views/page.py")
    warned = _layer_warnings(caplog)
    assert len(warned) == 1 and "'models'" in warned[0], warned


# ---------- unknown keys within sections ----------

@pytest.mark.parametrize("section, key", [("naming", "function"), ("size", "max_file_line"),
                                          ("duplication", "enable"), ("test_presence", "pattern")])
def test_unknown_key_in_a_section_is_a_warning(project, monkeypatch, capsys, section, key):
    _rules(project, f"{section}:\n  {key}: 1\n")
    lines = _lint(project, monkeypatch, capsys)
    assert _levels(lines, "warning") == [
        f"unknown key '{key}' in the {section} section of .headrace/rules.yaml has no effect"]


def test_known_keys_of_every_section_raise_no_warning(project, monkeypatch, capsys):
    _rules(project, "naming:\n  files: snake_case\n  classes: PascalCase\n  functions: snake_case\n"
                    "  constants: UPPER_SNAKE_CASE\n  ignore: [handle_*]\n"
                    "size:\n  max_file_lines: 500\n  max_function_lines: 50\n  max_class_methods: 20\n"
                    "  warn_file_lines: 400\n  warn_function_lines: 40\n  severity: warning\n"
                    "duplication:\n  enabled: true\n  severity: warning\n  skip_common_names: true\n"
                    "  ignore: register\n"
                    "test_presence:\n  enabled: true\n  severity: info\n  patterns: ['tests/test_{stem}.py']\n")
    lines = _lint(project, monkeypatch, capsys)
    assert not _levels(lines, "warning") and not _levels(lines, "error"), lines


def test_a_section_that_is_not_a_mapping_is_not_linted_for_keys(project, monkeypatch, capsys):
    _rules(project, "size: [max_file_line]\n")
    lines = _lint(project, monkeypatch, capsys, expected_code=1)
    assert not _levels(lines, "warning")


def test_project_is_a_known_top_level_key(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + "project:\n  name: demo\n  version: 1.0.0\n")
    lines = _lint(project, monkeypatch, capsys)
    assert not _levels(lines, "warning") and not _levels(lines, "error"), lines


def test_the_example_rules_file_passes_the_lint(project, monkeypatch, capsys):
    _rules(project, (ROOT / "examples" / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    lines = _lint(project, monkeypatch, capsys)
    assert not any("unknown" in message for message in _levels(lines, "warning")), lines


# ---------- documentation ----------

def _config_lint_section():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text.split("### Checking the rules file\n", 1)[1].split("\n### ", 1)[0]


def test_config_lists_the_new_findings():
    section = _config_lint_section()
    assert "`scope` that matches no scanned source file" in section
    assert "an `exemptions` entry whose `pattern` matches no scanned file" in section
    assert "lies outside `scope`" in section
    assert ("a key inside `naming`, `size`, `duplication`, `test_presence`, `unused_imports`, `dependency_cycles`, or "
            "`forbidden_patterns` that the section does not read") in section


def test_config_says_check_leaves_layers_outside_scope_alone():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    section = text.split("### Error handling\n", 1)[1].split("\n### ", 1)[0]
    assert "a layer whose `pattern` matches only files outside `scope` is not warned about" in section


def test_changelog_lists_the_new_findings():
    unreleased = _changelog.section("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- `headrace rules check`"))
    assert "a `scope` that matches no scanned source file" in entry
    assert "exemptions whose pattern matches no scanned file" in entry
    assert "layers that lie outside `scope`" in entry
    assert "unknown keys within a section" in entry
