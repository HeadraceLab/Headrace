"""Design test B-8: the duplication.content block, its normalisation and its lint (design section 6)"""
import pytest

from headrace.checkers.duplication import DuplicationChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager

DEFAULTS = {"enabled": True, "severity": "info", "min_lines": 8, "min_tokens": 40, "max_findings": 10,
            "include_tests": False, "ignore": []}


def _normalised(content):
    warnings = []
    section = ConfigManager._normalize_switches("duplication", {"content": content}, warnings.append)
    return section.get("content"), warnings


def test_the_checker_defaults():
    assert DuplicationChecker("python").content == DEFAULTS
    assert DuplicationChecker.CONTENT_DEFAULTS == {key: value for key, value in DEFAULTS.items() if key != "enabled"}


def test_a_valid_block_is_kept_as_written():
    block = {"enabled": False, "severity": "warning", "min_lines": 12, "min_tokens": 60, "max_findings": 3,
             "include_tests": True, "ignore": ["draw", "app::*"]}
    assert _normalised(block) == (block, [])


@pytest.mark.parametrize("value", [["a"], "on", 3, True])
def test_a_block_that_is_no_mapping_falls_back_to_the_defaults(value):
    content, warnings = _normalised(value)
    assert content is None
    assert warnings == ["duplication.content should be a mapping, using the default values"]


def test_null_counts_as_not_written():
    assert _normalised(None) == (None, [])


@pytest.mark.parametrize("key", ["enabled", "include_tests"])
def test_switches_are_booleans(key):
    content, warnings = _normalised({key: "yes"})
    assert content == {}
    assert warnings == [f"duplication.content.{key} should be true or false, using the default value"]


def test_the_severity_is_one_of_the_three_levels():
    content, warnings = _normalised({"severity": "fatal"})
    assert content == {}
    assert warnings == ["duplication.content.severity should be error / warning / info, using the default value"]


@pytest.mark.parametrize("key", ["min_lines", "min_tokens", "max_findings"])
@pytest.mark.parametrize("value", [0, -3, "8", 2.5, True, None])
def test_integers_are_positive(key, value):
    content, warnings = _normalised({key: value})
    assert content == {}
    assert warnings == [f"duplication.content.{key} should be a positive integer, using the default value"]


@pytest.mark.parametrize("key, value, floor", [("min_lines", 3, 4), ("min_lines", 1, 4), ("min_tokens", 19, 20),
                                               ("min_tokens", 5, 20)])
def test_values_below_the_floor_are_raised(key, value, floor):
    content, warnings = _normalised({key: value})
    assert content == {key: floor}
    assert warnings == [f"duplication.content.{key} below {floor} is raised to {floor}"]


def test_the_floor_itself_is_kept():
    assert _normalised({"min_lines": 4, "min_tokens": 20, "max_findings": 1}) == (
        {"min_lines": 4, "min_tokens": 20, "max_findings": 1}, [])


def test_ignore_is_a_string_or_a_list_of_strings():
    assert _normalised({"ignore": "draw"}) == ({"ignore": "draw"}, [])
    content, warnings = _normalised({"ignore": ["draw", 3]})
    assert content == {"ignore": ["draw"]} and warnings == ["non-string items in duplication.content.ignore ignored"]
    content, warnings = _normalised({"ignore": 3})
    assert content == {} and warnings == [
        "duplication.content.ignore should be a string or a list of strings, ignored"]
    assert _normalised({"ignore": None}) == ({}, [])


def test_the_section_level_keys_are_untouched():
    warnings = []
    section = ConfigManager._normalize_switches(
        "duplication", {"enabled": False, "ignore": ["x"], "content": {"min_lines": 9}}, warnings.append)
    assert section == {"enabled": False, "ignore": ["x"], "content": {"min_lines": 9}} and warnings == []


# ---------- D12: content.enabled follows duplication.enabled, an explicit value wins ----------

@pytest.mark.parametrize("section, expected", [
    ({}, True),
    ({"enabled": False}, False),
    ({"enabled": True}, True),
    ({"enabled": False, "content": {"enabled": True}}, True),
    ({"enabled": True, "content": {"enabled": False}}, False),
    ({"content": {"enabled": False}}, False),
])
def test_content_enabled_follows_the_section(section, expected):
    assert DuplicationChecker("python", section).content["enabled"] is expected


def test_the_section_level_ignore_and_severity_do_not_reach_the_body_check():
    checker = DuplicationChecker("python", {"severity": "error", "ignore": ["draw"]})
    assert checker.content["severity"] == "info" and checker.content["ignore"] == []


def test_a_string_ignore_is_one_pattern():
    assert DuplicationChecker("python", {"content": {"ignore": "draw"}}).content["ignore"] == ["draw"]


def test_the_loaded_rules_carry_the_normalised_block(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "duplication:\n  content:\n    min_lines: 2\n    severity: warning\n", encoding="utf-8")
    config = ConfigManager(tmp_path).config
    assert config["duplication"]["content"] == {"min_lines": 4, "severity": "warning"}


# ---------- rules check ----------

def _lint(tmp_path, text):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return [(f["level"], f["message"]) for f in lint_rules(tmp_path)]


def test_rules_check_knows_the_content_key(tmp_path):
    findings = _lint(tmp_path, "duplication:\n  content:\n    min_lines: 10\n")
    assert not [message for level, message in findings if level in ("warning", "error")]


def test_rules_check_names_an_unknown_key_of_the_content_block(tmp_path):
    findings = _lint(tmp_path, "duplication:\n  content:\n    min_line: 10\n    enabled: true\n")
    assert ("warning", "unknown key 'min_line' in the duplication.content section of .headrace/rules.yaml has no "
                       "effect") in findings
    assert not [message for _, message in findings if "'enabled'" in message]


def test_rules_check_reports_the_raised_floor(tmp_path):
    findings = _lint(tmp_path, "duplication:\n  content:\n    min_tokens: 5\n")
    assert ("error", "rules file .headrace/rules.yaml: duplication.content.min_tokens below 20 is raised to 20") in findings


@pytest.mark.parametrize("pattern, message", [
    ("''", "duplication.content.ignore has an empty pattern, which matches no name"),
    ("'a/b'", "duplication.content.ignore pattern 'a/b' contains '/' and never matches a name"),
])
def test_rules_check_lints_the_content_ignore_patterns(tmp_path, pattern, message):
    findings = _lint(tmp_path, f"duplication:\n  content:\n    ignore: [{pattern}, 'app::Widget::draw']\n")
    assert ("warning", message) in findings
    assert not [m for _, m in findings if "app::Widget::draw" in m]
