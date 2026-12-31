"""The functions that name the level of a family message (headrace.config_family_levels; the lead's rulings on D4,
repair 1); the messages themselves: tests/test_reply3_repairs.py and tests/test_rules_family_level_named.py"""
from headrace.config_family_levels import (BOTH_LEVELS, BUILT_IN_DEFAULTS, SHARED_RULES, keys_level, raw_sets,
                                         section_level)


def test_raw_sets_is_the_file_as_written():
    raw = {"size": {"overrides": [], "max_file_lines": None}, "scan": {"gitignore": True}}
    assert raw_sets(raw, "size.overrides") and raw_sets(raw, "scan")
    assert not raw_sets(raw, "size.max_file_lines") and not raw_sets(raw, "layers") and not raw_sets(None, "scan")


def test_keys_level_has_three_answers():
    config = {"size": {"max_file_lines": 300, "max_function_lines": 40}}
    assert keys_level(config, [("go", "size.max_file_lines"), ("go", "size.max_function_lines")], "python",
                      {}) == SHARED_RULES
    assert keys_level(config, [("go", "size.max_file_lines"), ("go", "size.severity")], "python", {}) == BOTH_LEVELS
    assert keys_level(config, [("go", "size.severity")], "python", {}) == BUILT_IN_DEFAULTS
    assert keys_level(config, [("go", "size.max_file_lines")], "python", None) == BUILT_IN_DEFAULTS  # no shared file


def test_a_section_s_level_takes_only_its_keys_with_an_effect_for_the_family():
    config = {"unused_imports": {"enabled": True}, "naming": {"functions": "camelCase"}}
    assert section_level(config, "python", "python", {}, ("unused_imports",)) == BOTH_LEVELS  # severity is not set
    assert section_level(config, "go", "python", {}, ("naming",)) == BUILT_IN_DEFAULTS  # the style reaches python only
