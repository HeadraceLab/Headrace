"""Family rules in the shared rules file (languages) as the loader reads them, and the effective rules of a language
(headrace.config_family; rulings M1 to M7, L1, L1a, L3, L3a, L3c and L3d of step D1 of rules per language)"""
from pathlib import Path

import pytest
import yaml

from headrace.cli_rules import lint_rules
from headrace.config import ConfigManager


def _project(tmp_path: Path, rules: dict, language: str = "python") -> ConfigManager:
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    manager = ConfigManager(tmp_path)
    manager.language, manager.languages, manager.gitignore = language, (language,), None
    return manager


def _messages(tmp_path: Path, level: str = "error"):
    prefix = "rules file .headrace/rules.yaml: "
    return [f["message"].removeprefix(prefix) for f in lint_rules(tmp_path) if f["level"] == level]


# ---------- Reading languages (data) ----------

def test_without_a_languages_section_the_configuration_has_no_family_rules(tmp_path):
    assert "languages" not in _project(tmp_path, {"size": {"max_file_lines": 300}}).config


def test_family_rules_are_read_under_the_internal_family_name(tmp_path):
    rules = {"languages": {"go": {"naming": {"functions": "camelCase"}, "size": {"max_function_lines": 80}},
                              "js": {"naming": {"files": "kebab-case"}}}}
    assert _project(tmp_path, rules).config["languages"] == {
        "go": {"naming": {"functions": "camelCase"}, "size": {"max_function_lines": 80}},
        "js": {"naming": {"files": "kebab-case"}}}
    assert _messages(tmp_path) == []


def test_a_language_that_is_not_its_family_s_name_is_reserved_not_read_and_its_family_is_given(tmp_path):
    """The designer's answer E1: javascript is reserved as well, and the message names the family to use"""
    rules = {"languages": {"javascript": {"naming": {"files": "kebab-case"}},
                           "typescript": {"naming": {"files": "kebab-case"}}, "kotlin": {"size": {}},
                           "java": {"size": {"max_file_lines": 9}}}}
    assert "languages" not in _project(tmp_path, rules).config
    # not read, and said: a language name that is no family is no refusal (the designer's letter 6 (b) of 2026-12-22)
    assert _messages(tmp_path) == [
        "languages.javascript is reserved, not read (JavaScript belongs to the family js = JavaScript + TypeScript; "
        "use js)",
        "languages.typescript is reserved, not read (TypeScript belongs to the family js = JavaScript + TypeScript; "
        "use js)",
        "languages.kotlin is reserved, not read (Kotlin belongs to the family jvm = Java + Kotlin; use jvm)",
        "languages.java is reserved, not read (Java belongs to the family jvm = Java + Kotlin; use jvm)"]


@pytest.mark.parametrize("rules, message", [
    ({"languages": 5}, "languages section should be a mapping, using the built-in defaults"),  # R3-12: no shared key
    ({"languages": [1]}, "languages section should be a mapping of language families, using the built-in defaults (the "
                         "project's languages are set with language)"),
    ({"languages": {"go": 5}}, "languages.go section should be a mapping, using the built-in defaults"),
    ({"languages": {"go": {"size": "big"}}}, "languages.go.size section should be a mapping, using the built-in "
                                                "defaults"),
])
def test_a_section_of_the_wrong_type_is_a_refusal(tmp_path, rules, message):
    """Each holds keys that loosen: a refusal (design K1, line A1) at the place the words of before named"""
    assert "languages" not in _project(tmp_path, rules).config
    found = _messages(tmp_path)
    assert len(found) == 1 and "a mistake in it would loosen the gate" in found[0] and \
        f"({message.split(' section ')[0]} at line " in found[0], found


def test_null_counts_as_not_written(tmp_path):
    assert "languages" not in _project(tmp_path, {"languages": {"go": None, "r": {"size": None}}}).config
    assert _messages(tmp_path) == []


def test_a_wrong_value_in_family_rules_is_reported_with_the_family_and_dropped(tmp_path):
    rules = {"languages": {"go": {"naming": {"ignore": ["a", 3]}}}}  # a key that tightens: dropped, and said
    assert _project(tmp_path, rules).config["languages"] == {"go": {"naming": {"ignore": ["a"]}}}
    assert _messages(tmp_path) == ["non-string items in languages.go.naming.ignore ignored"]
    # one that loosens is a refusal (design K1, line A1)
    rules = {"languages": {"go": {"naming": {"functions": 5}, "size": {"max_file_lines": 0},
                                     "test_presence": {"severity": "loud"}}}}
    _project(tmp_path, rules)
    assert [message.split(" (", 1)[1].split(" at line")[0] for message in _messages(tmp_path)] == [
        "languages.go.naming.functions", "languages.go.size.max_file_lines", "languages.go.test_presence.severity"]


def test_a_shared_only_key_in_family_rules_is_a_refusal_and_a_null_is_said(tmp_path):
    """A key of the shared rules written in family rules refuses the file that holds it, whatever its value, empty or
    looser than the value in force (the designer's letter 3 (b) of 2026-12-23); a null is not written, and is said"""
    rules = {"languages": {"go": {"scope": None, "size": {"max_file_lines": 9}, "duplication": {"enabled": False}}}}
    assert _project(tmp_path, rules).config["languages"] == {
        "go": {"size": {"max_file_lines": 9}, "duplication": {"enabled": False}}}
    assert _messages(tmp_path) == ["languages.go.scope is shared by every language and is read from the shared rules "
                                   "only, ignored; the level in effect is the built-in defaults"]
    rules = {"languages": {"go": {"scope": "src/**", "layers": [], "size": {"overrides": [], "max_file_lines": 9},
                                     "duplication": {"max_score": 5, "content": {}, "enabled": False}}}}
    _project(tmp_path, rules)
    found = _messages(tmp_path)
    assert [message.split(" (", 1)[1].split(" at line")[0] for message in found
            if "rules file cannot be loaded: " in message] == [
        "languages.go.scope", "languages.go.layers", "languages.go.size.overrides", "languages.go.duplication.max_score",
        "languages.go.duplication.content"], found


def test_a_family_soft_threshold_is_held_to_the_limit_of_the_level_in_effect(tmp_path):
    """L3d: as an entry of size.overrides against the top-level size"""
    rules = {"size": {"max_function_lines": 50, "warn_file_lines": 400},
             "languages": {"go": {"size": {"warn_function_lines": 60, "max_file_lines": 300}}}}
    assert _project(tmp_path, rules).config["languages"] == {"go": {"size": {"max_file_lines": 300}}}
    assert _messages(tmp_path) == [  # the shared soft threshold under Go's limit: a warning (RR3)
        "languages.go.size.warn_function_lines should be a positive integer less than max_function_lines (50), "
        "using the built-in defaults"]  # R3-12: no shared warn_function_lines; the warning for Go's files: test_rules_per_language_baseline (this project has no Go file)


def test_family_r_rules_hold_only_the_keys_written(tmp_path):
    rules = {"languages": {"r": {"r": {"closure_writes": True, "targets_file": "yes", "nope": 1}}}}
    _project(tmp_path, rules)
    # a wrong value turns its check off: a refusal (design K1, line A1); the unknown key is still a warning
    assert any("(languages.r.r.targets_file at line " in message for message in _messages(tmp_path)), _messages(tmp_path)
    assert _messages(tmp_path, "warning")[-1:] == ["languages.r.r.nope is not a key of the r section, ignored"]
    rules = {"languages": {"r": {"r": {"closure_writes": True}}}}  # a key written and valid is held
    assert _project(tmp_path, rules).config["languages"] == {"r": {"r": {"closure_writes": True}}}


# ---------- The effective rules of a language ----------

def _rules_for(tmp_path, rules, language, primary="python"):
    return _project(tmp_path, rules, primary).rules_for_language(language)


def test_without_family_rules_the_primary_family_gets_the_shared_sections(tmp_path):
    rules = {"naming": {"functions": "camelCase"}, "size": {"max_file_lines": 300}}
    effective = _rules_for(tmp_path, rules, "python")
    assert effective["naming"] == {"functions": "camelCase"} and effective["size"] == {"max_file_lines": 300}
    assert "languages" not in effective


def test_without_family_rules_another_family_gets_today_s_reduction(tmp_path):
    rules = {"naming": {"functions": "camelCase", "ignore": ["x*"], "override_bases": ["B"]},
             "size": {"max_file_lines": 300}, "test_presence": {"severity": "warning", "patterns": ["t_{stem}.go"]}}
    effective = _rules_for(tmp_path, rules, "go")
    assert effective["naming"] == {"ignore": ["x*"], "override_bases": ["B"]}
    assert effective["size"] == {"max_file_lines": 300}
    assert effective["test_presence"] == {"severity": "warning"}  # the shared patterns: primary, Python, JS/TS only
    assert _rules_for(tmp_path, rules, "typescript")["test_presence"]["patterns"] == ["t_{stem}.go"]


def test_family_rules_lie_over_the_shared_rules_key_by_key(tmp_path):
    rules = {"naming": {"functions": "camelCase", "ignore": ["x*"]}, "size": {"max_file_lines": 300},
             "forbidden_patterns": {"custom": [{"id": "a", "regex": "a1"}], "severity": "info"},
             "languages": {"go": {"naming": {"constants": "UPPER_SNAKE_CASE", "ignore": ["y*"]},
                                     "size": {"max_function_lines": 80},
                                     "forbidden_patterns": {"custom": [{"id": "b", "regex": "b1"}]}}}}
    effective = _rules_for(tmp_path, rules, "go")
    assert effective["naming"] == {"ignore": ["y*"], "constants": "UPPER_SNAKE_CASE"}  # a list replaces (M1)
    assert effective["size"] == {"max_file_lines": 300, "max_function_lines": 80}
    # custom merges by id (design 0.3, section 2.3): a new id is added to the shared entries
    assert effective["forbidden_patterns"] == {"custom": [{"id": "a", "regex": "a1"}, {"id": "b", "regex": "b1"}],
                                               "severity": "info"}
    assert _rules_for(tmp_path, rules, "python")["size"] == {"max_file_lines": 300}


def test_two_languages_of_one_family_share_its_rules(tmp_path):
    rules = {"languages": {"jvm": {"naming": {"functions": "snake_case"}}}}
    for language in ("java", "kotlin"):
        assert _rules_for(tmp_path, rules, language)["naming"] == {"functions": "snake_case"}

