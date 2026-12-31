"""config_path_rules.rules_for_path: the one composition of the four levels for a file, the path level being the
entry whose size keys apply (of size.overrides or of overrides) and the entry of overrides whose naming styles apply
(the designer's answer 41), each named as the source of the keys it sets"""
from headrace.config_path_rules import EffectiveRules, rules_for_path
from headrace.config_overrides import normalize_overrides


def _config(entries):
    config = {"overrides": entries}
    normalize_overrides(config, lambda message: None)
    return config


def test_the_naming_entry_and_the_size_entry_are_found_per_group():
    config = _config([{"pattern": "a/**", "functions": "camelCase"}, {"pattern": "a/**", "max_file_lines": 9}])
    found = rules_for_path(config, "a/x.py", "python", "python", ".headrace/rules.yaml")
    assert isinstance(found, EffectiveRules)
    assert found.rules["naming"]["functions"] == "camelCase" and found.rules["size"]["max_file_lines"] == 9
    assert found.sources["naming.functions"] == "overrides 'a/**'"
    assert found.sources["size.max_file_lines"] == "overrides 'a/**'"


def test_without_a_path_no_entry_applies():
    config = _config([{"pattern": "**", "functions": "camelCase", "max_file_lines": 9}])
    found = rules_for_path(config, None, "python", "python", ".headrace/rules.yaml")
    assert found.rules.get("naming", {}).get("functions") != "camelCase"
    assert "naming.functions" not in found.sources or found.sources["naming.functions"] != "overrides '**'"


def test_a_file_no_entry_matches_keeps_its_rules():
    config = _config([{"pattern": "a/**", "functions": "camelCase"}])
    found = rules_for_path(config, "b/x.py", "python", "python", None)
    assert found.rules.get("naming", {}).get("functions") != "camelCase"
