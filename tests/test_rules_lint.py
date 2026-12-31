"""headrace rules check: reads the rules file and the enforcement layer configuration in effect and reports one
"<level>: <message>" line per finding; any error makes the exit code 1, warnings leave it at 0."""
import json
import re
import sys
from pathlib import Path

import pytest

import _changelog
from headrace.config_keys import largest_size_default, size_default
from headrace import cli_commands
from headrace.cli import create_parser, main

LINE = re.compile(r"^(error|warning|info): \S")


def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return main()


def _lines(capsys):
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.strip()]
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


def _enforcement(root, data):
    text = data if isinstance(data, str) else json.dumps(data)
    (root / ".headrace" / "enforcement.json").write_text(text, encoding="utf-8")


GOOD_LAYERS = """\
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
"""


# ---------- command line ----------

def test_parser_accepts_rules_check():
    args = create_parser().parse_args(["rules", "check"])
    assert args.command == "rules" and args.action == "check" and args.path == "."
    assert args.format == "text" and args.config is None
    args = create_parser().parse_args(["rules", "check", "proj", "--config", "r.yaml", "--format", "json"])
    assert args.path == "proj" and args.config == "r.yaml" and args.format == "json"


def test_missing_path_is_a_usage_error(tmp_path, monkeypatch, capsys):
    assert _run(monkeypatch, "rules", "check", str(tmp_path / "missing")) == 2
    assert "error: path does not exist" in capsys.readouterr().err


# ---------- the files in effect ----------

def test_no_rules_file_reports_the_defaults_and_exits_0(project, monkeypatch, capsys):
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert "no rules file, the built-in default rules apply (headrace init creates one)" in _levels(lines, "info")
    assert "no enforcement configuration, the built-in enforcement rules apply" in _levels(lines, "info")
    assert not _levels(lines, "error") and not _levels(lines, "warning")


def test_clean_rules_file_names_the_files_in_effect(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS)
    _enforcement(project, {"enforcement": {"enabled": True}})
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    infos = _levels(lines, "info")
    assert "rules file: .headrace/rules.yaml" in infos
    assert "enforcement configuration: .headrace/enforcement.json" in infos
    assert not _levels(lines, "error") and not _levels(lines, "warning")


def test_enforcement_section_of_rules_yaml_is_named_when_it_is_the_source(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + "enforcement:\n  enabled: true\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert "enforcement configuration: the enforcement section of .headrace/rules.yaml" in _levels(_lines(capsys), "info")


def test_init_output_passes_the_lint(project, monkeypatch, capsys):
    assert _run(monkeypatch, "init", str(project)) == 0
    capsys.readouterr()
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert not _levels(lines, "error") and not _levels(lines, "warning")


def test_config_option_names_the_rules_file(project, tmp_path, monkeypatch, capsys):
    other = tmp_path / "other.yaml"
    other.write_text(GOOD_LAYERS, encoding="utf-8")
    assert _run(monkeypatch, "rules", "check", str(project), "--config", str(other)) == 0
    assert f"rules file: {other}" in _levels(_lines(capsys), "info")


def test_config_option_naming_a_missing_file_is_an_error(project, tmp_path, monkeypatch, capsys):
    assert _run(monkeypatch, "rules", "check", str(project), "--config", str(tmp_path / "nope.yaml")) == 1
    errors = _levels(_lines(capsys), "error")
    assert any("specified rules file does not exist" in e for e in errors), errors


# ---------- whole-file problems ----------

def test_unparsable_rules_file_is_an_error(project, monkeypatch, capsys):
    _rules(project, "layers: [\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert any("rules file cannot be parsed" in e for e in errors), errors


def test_rules_file_whose_top_level_is_not_a_mapping_is_an_error(project, monkeypatch, capsys):
    _rules(project, "- a\n- b\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert any("top level should be a mapping" in e for e in errors), errors


def test_section_of_the_wrong_type_is_an_error(project, monkeypatch, capsys):
    """A refusal (design K1, line A1): the section holds limits, which its fallback could loosen"""
    _rules(project, "size: 500\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert errors == ["rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
                      "(size at line 1 is 500; a right value is a mapping of its keys)"], errors


@pytest.mark.parametrize("rules, words", [
    ("naming:\n  ignore: 5\n", "naming.ignore should be a string or a list of strings"),
    ("size:\n  max_file_lines: -3\n", "(size.max_file_lines at line 2 is -3; "),  # a refusal (design K1, line A1)
], ids=["a warning", "a refusal"])
def test_loader_warnings_are_reported_once_and_not_logged_to_stderr(project, monkeypatch, capsys, rules, words):
    _rules(project, rules)
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    captured = capsys.readouterr()
    assert "WARNING" not in captured.err
    errors = [line for line in captured.out.splitlines() if words in line]
    assert len(errors) == 1 and errors[0].startswith("error: ")


# ---------- layers ----------

def test_layer_pattern_that_matches_no_scanned_file_is_a_warning(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + '  - name: models\n    pattern: "src/modles/**"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert _levels(lines, "warning") == []
    assert ("layers[].pattern 'src/modles/**' names nothing in the project: src/modles is not in the project"
            in _levels(lines, "info"))  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


def test_layer_whose_files_all_belong_to_an_earlier_layer_is_a_warning(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + '  - name: pages\n    pattern: "src/views"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    warnings = _levels(_lines(capsys), "warning")
    assert warnings == ["layer 'pages': every file its pattern matches belongs to an earlier layer"]


def test_layer_patterns_given_as_a_list_are_shown_joined(project, monkeypatch, capsys):
    _rules(project, 'layers:\n  - name: api\n    pattern: ["src/api/**", "src/rest/**"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert _levels(lines, "warning") == []
    assert [line for line in _levels(lines, "info") if "names nothing" in line] == [
        "layers[].pattern 'src/api/**' names nothing in the project: src/api is not in the project",
        "layers[].pattern 'src/rest/**' names nothing in the project: src/rest is not in the project"]  # an info since the lead's ruling of 2026-12-02 03:10: it loosens nothing


def test_layer_patterns_are_compared_with_the_files_in_scope(project, monkeypatch, capsys):
    # check scans only the files in scope; a layer whose files all lie outside it is reported as an info, since its
    # pattern still classifies the files that imports reach
    _rules(project, GOOD_LAYERS + 'scope: ["src/views/**"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert not _levels(lines, "warning")
    assert "layer 'services' lies outside scope; imports of its files still count for layer dependencies" in \
        _levels(lines, "info")


def test_built_in_default_layers_are_not_compared(project, monkeypatch, capsys):
    _rules(project, "size:\n  max_file_lines: 400\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert not _levels(_lines(capsys), "warning")


# ---------- size: warn_* below max_* (the rules loader discards such a value and warns; the lint reports it once) ----------

def _one_error(lines, text):
    errors = _levels(lines, "error")
    assert sum(text in e for e in errors) == 1 and len(errors) == 1, errors


def test_warn_file_lines_not_below_max_file_lines_is_an_error(project, monkeypatch, capsys):
    _rules(project, "size:\n  max_file_lines: 500\n  warn_file_lines: 600\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "size.warn_file_lines should be a positive integer less than max_file_lines (500), ignored")


def test_warn_function_lines_is_compared_with_the_default_max(project, monkeypatch, capsys):
    # design A: the limit in effect of the project's family, Python's built-in one (asked of the product)
    python = size_default("max_function_lines", "python")
    _rules(project, f"size:\n  warn_function_lines: {python}\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "size.warn_function_lines should be a positive integer less than max_function_lines "
                               f"({python}), ignored")


def test_warn_threshold_below_max_passes(project, monkeypatch, capsys):
    _rules(project, "size:\n  max_file_lines: 500\n  warn_file_lines: 400\n  warn_function_lines: 40\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert not _levels(_lines(capsys), "error")


@pytest.mark.parametrize("value", ["0", "-1", "'many'", "true", "1.5"])
def test_warn_threshold_that_is_not_a_positive_integer_is_an_error(project, monkeypatch, capsys, value):
    _rules(project, f"size:\n  warn_file_lines: {value}\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert sum("size.warn_file_lines" in e for e in errors) == 1, errors


# ---------- test_presence.patterns ----------

def test_unknown_placeholder_in_test_coverage_patterns_is_an_error(project, monkeypatch, capsys):
    """A refusal (design K1, line A1): a pattern that names no test file could leave files untested"""
    _rules(project, 'test_presence:\n  patterns: ["tests/test_{module}.py"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert any(e.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
                            "(test_presence.patterns at line 2 is ['tests/test_{module}.py']") for e in errors), errors


def test_valid_test_coverage_patterns_pass(project, monkeypatch, capsys):
    _rules(project, 'test_presence:\n  patterns: ["tests/test_{stem}.py", "{stem}.test.{ext}"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert not _levels(_lines(capsys), "error")


# ---------- naming.ignore and duplication.ignore ----------

@pytest.mark.parametrize("section", ["naming", "duplication"])
def test_ignore_pattern_with_a_slash_never_matches_a_name(project, monkeypatch, capsys, section):
    _rules(project, f'{section}:\n  ignore: ["handle_*", "src/legacy/*"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert _levels(_lines(capsys), "warning") == [
        f"{section}.ignore pattern 'src/legacy/*' contains '/' and never matches a name"]


@pytest.mark.parametrize("section", ["naming", "duplication"])
def test_empty_ignore_pattern_is_a_warning(project, monkeypatch, capsys, section):
    _rules(project, f'{section}:\n  ignore: "  "\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert _levels(_lines(capsys), "warning") == [f"{section}.ignore has an empty pattern, which matches no name"]


@pytest.mark.parametrize("section", ["naming", "duplication"])
def test_ignore_patterns_with_unusual_character_sets_are_not_errors(project, monkeypatch, capsys, section):
    """The name matcher reads every pattern (an unclosed [ is a literal, a reversed range matches nothing), so no
    ignore pattern is an error"""
    _rules(project, f'{section}:\n  ignore: [ok, "bad[", "[z-a]*", "[a--c]*", "[]"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert _levels(lines, "error") == [] and _levels(lines, "warning") == [], lines


# ---------- exemptions (each entry needs a reason; the rules loader skips a bad entry and warns) ----------

def test_exemption_without_a_reason_is_an_error(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - pattern: "gen/**"\n    reason: "generated code"\n  - pattern: "legacy/**"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "exemption legacy/** has no reason, skipped")


def test_exemption_with_a_blank_reason_is_an_error(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - pattern: "gen/**"\n    reason: "  "\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "exemption gen/** has no reason, skipped")


def test_exemption_without_a_pattern_is_an_error(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - reason: "generated code"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "exemptions item 1 is missing pattern (string), skipped")


def test_exemption_that_is_not_a_mapping_is_an_error(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - "gen/**"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "exemptions item 1 should be a mapping with pattern and reason, skipped")


def test_exemptions_that_are_not_a_list_are_an_error(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  pattern: "gen/**"\n  reason: "generated"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    _one_error(_lines(capsys), "exemptions section should be a list, using the default values")


def test_exemptions_with_reasons_pass(project, monkeypatch, capsys):
    _rules(project, 'exemptions:\n  - pattern: "src/views/**"\n    reason: "generated code"\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert not _levels(lines, "error") and not _levels(lines, "warning")


# ---------- unknown top-level keys ----------

def test_unknown_top_level_key_is_a_warning(project, monkeypatch, capsys):
    _rules(project, "sise:\n  max_file_lines: 300\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert _levels(_lines(capsys), "warning") == ["unknown top-level key 'sise' in .headrace/rules.yaml has no effect"]


def test_safe_write_in_rules_yaml_points_to_enforcement_json(project, monkeypatch, capsys):
    _rules(project, "safe_write:\n  allow_extensions: [.md]\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert _levels(_lines(capsys), "warning") == [
        "unknown top-level key 'safe_write' in .headrace/rules.yaml has no effect "
        "(safe_write is read from .headrace/enforcement.json)"]


def test_unknown_top_level_key_in_enforcement_json_is_an_error(project, monkeypatch, capsys):
    """A mistake in a gate setting is an error (the decision of the designer of 2026-11-25)"""
    _enforcement(project, {"enforcement": {"enabled": True}, "safe_write": {}, "enforcment": {}})
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    assert _levels(_lines(capsys), "error") == [
        "unknown top-level key 'enforcment' in .headrace/enforcement.json has no effect"]


def test_known_top_level_keys_raise_no_warning(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + "naming: {}\nsize: {}\nduplication: {}\ntest_presence: {}\n"
                    "enforcement: {}\nexemptions: []\n")
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert not _levels(_lines(capsys), "warning")


def test_scope_is_a_known_top_level_key(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + 'scope: ["src/**"]\n')
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    lines = _lines(capsys)
    assert not _levels(lines, "warning") and not _levels(lines, "error"), lines


# ---------- enforcement configuration ----------

def test_invalid_enforcement_rule_is_an_error(project, monkeypatch, capsys):
    _enforcement(project, {"enforcement": {"rules": [
        {"name": "pre_write_check", "check_type": "pre-write", "threshold": 60},
        {"name": "strict", "threshold": 40}]}})
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    # a refusal of the enforcement file (design K1, line A1): a rule left out could block less
    assert len(errors) == 1 and errors[0].startswith(
        "enforcement layer configuration cannot be loaded, a mistake in it would loosen the gate, using the default "
        "rules and exempting no files: .headrace/enforcement.json (enforcement.rules[2].check_type at line "), errors


def test_unparsable_enforcement_json_is_an_error(project, monkeypatch, capsys):
    _enforcement(project, "{not json")
    assert _run(monkeypatch, "rules", "check", str(project)) == 1
    errors = _levels(_lines(capsys), "error")
    assert any("enforcement layer configuration cannot be parsed" in e for e in errors), errors


def test_enforcement_section_of_rules_yaml_shadowed_by_enforcement_json_is_a_warning(project, monkeypatch, capsys):
    _rules(project, "enforcement:\n  enabled: false\n")
    _enforcement(project, {"enforcement": {"enabled": True}})
    assert _run(monkeypatch, "rules", "check", str(project)) == 0
    assert _levels(_lines(capsys), "warning") == [
        "the enforcement section of .headrace/rules.yaml has no effect, because .headrace/enforcement.json exists"]


def test_enforcement_section_of_a_config_file_is_a_warning(project, tmp_path, monkeypatch, capsys):
    other = tmp_path / "other.yaml"
    other.write_text("enforcement:\n  enabled: false\n", encoding="utf-8")
    assert _run(monkeypatch, "rules", "check", str(project), "--config", str(other)) == 0
    assert _levels(_lines(capsys), "warning") == [
        f"the enforcement section of {other} has no effect; enforcement settings are read from "
        ".headrace/enforcement.json or .headrace/rules.yaml"]


# ---------- output formats ----------

def test_json_format_gives_a_list_of_findings(project, monkeypatch, capsys):
    largest = largest_size_default("max_file_lines")  # design A: above the largest built-in file limit of all
    python = size_default("max_file_lines", "python")  # named: the limit of the project's one family (ruling 1)
    _rules(project, f"sise: 1\nsize:\n  warn_file_lines: {largest + 100}\n")
    assert _run(monkeypatch, "rules", "check", str(project), "--format", "json") == 1
    findings = json.loads(capsys.readouterr().out)
    assert isinstance(findings, list)
    assert all(list(f) == ["level", "message", "file"] for f in findings)
    assert {"level": "warning", "message": "unknown top-level key 'sise' in .headrace/rules.yaml has no effect",
            "file": ".headrace/rules.yaml"} in findings
    errors = [f["message"] for f in findings if f["level"] == "error"]
    assert len(errors) == 1 and errors[0].endswith(
        f"size.warn_file_lines should be a positive integer less than max_file_lines ({python}), ignored (judged "
        f"against {python} from built-in defaults of python)"), errors  # design D: the limit and its source


def test_lint_rules_returns_the_findings(project):
    _rules(project, "sise: 1\n")
    findings = cli_commands.lint_rules(project)
    assert {"level": "warning", "message": "unknown top-level key 'sise' in .headrace/rules.yaml has no effect",
            "file": ".headrace/rules.yaml"} in findings


def test_messages_follow_the_message_style(project, monkeypatch, capsys):
    _rules(project, GOOD_LAYERS + '  - name: models\n    pattern: "src/modles/**"\n'
                    'sise: 1\nsize:\n  warn_file_lines: 900\nexemptions:\n  - pattern: "x/**"\n'
                    'naming:\n  ignore: ["a/b", ""]\n')
    _run(monkeypatch, "rules", "check", str(project))
    version, *lines = _lines(capsys)
    assert version.startswith("info: Headrace ")  # the version line names the product (ruling A12 of 2026-11-20)
    for line in lines:
        message = line.split(": ", 1)[1]
        assert message[0].islower() or message[0] in ".'", line
        assert not message.endswith("."), line
        assert line.isascii(), line


# ---------- documentation ----------

ROOT = Path(__file__).resolve().parents[1]


def _section(doc: str, heading: str) -> str:
    text = (ROOT / doc).read_text(encoding="utf-8")
    return text.split(heading + "\n", 1)[1].split("\n## ", 1)[0]


def test_readme_command_line_lists_rules_check():
    section = _section("docs/GUIDE.md", "## Command line")
    assert "| `rules check [path]` |" in section
    assert "\nheadrace rules check " in section


def test_readme_exit_codes_cover_rules_check():
    section = _section("docs/GUIDE.md", "## Command line").split("### Exit codes", 1)[1]
    row = next(line for line in section.splitlines() if line.startswith("| 1 |"))
    assert "`rules check`" in row


def test_readme_features_list_rules_check():
    rows = _section("docs/GUIDE.md", "## Features").splitlines()
    assert any(line.startswith("| Rules check |") and "`headrace rules check`" in line for line in rows)


def test_config_section_1_mentions_the_lint():
    section = _section("CONFIG.md", "## 1. Rules file loading and fallback")
    assert "`headrace rules check`" in section


def test_changelog_adds_rules_check():
    added = _changelog.subsection("internal 0.1.1", "Added")
    assert "`headrace rules check`" in added
