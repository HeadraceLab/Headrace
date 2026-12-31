"""The designer's answer F2: rules_for(path) is the one composition and the checkers are built once per language from
the rules of its family; a test generated from the key table holds that both give the same value: for every
per-language key (outside a list entry) and every family, with the key set in that family's rules, the value the
file's checker uses equals the value rules_for(path) gives."""
import copy

import pytest
import yaml

from _family_samples import LANGUAGES, SAMPLES
from headrace import Headrace
from headrace.config_keys import FAMILIES, LANGUAGE, ROWS, row
from test_config_family_model import CASES

KEYS = [key.path for key in ROWS if key.scope == LANGUAGE and "[]" not in key.path and "." in key.path]


def _checker_value(core, section: str, key: str, language: str, rel: str):
    """The value of section.key that the checker of the file at rel uses"""
    if section == "naming":
        return core._checkers_for(language)[0].config.get(key)
    if section == "duplication":
        return core._checkers_for(language)[2].config.get(key)
    if section == "size":
        return core.size_checker_of(rel)._config.get(key)
    if section == "test_presence":
        return core.checker_of(language, "test").config.get(key)
    if section == "unused_imports":
        return getattr(core.checker_of(language, "unused"), key)
    if section == "forbidden_patterns":
        checker = core.checker_of(language, "pattern")
        if key == "custom":
            return [(entry[0], entry[1].pattern) for entry in checker.custom]
        return list(checker.ignore_names) if key == "ignore_names" else getattr(checker, key)
    if section == "dependency_cycles":  # the step of the engine reads the file's effective rules (core_cycles)
        return (core.rules_for_language(language).get(section) or {}).get(key)
    return core.checker_of(language, "r").settings  # r: the settings r_settings gives


def _rules_value(rules: dict, section: str, key: str):
    """The same value as rules_for(path) gives it, in the form the checker keeps"""
    value = (rules.get(section) or {}).get(key)
    if section == "unused_imports" and key == "enabled":
        return value is True
    if section == "forbidden_patterns" and key == "custom":
        return [(entry["id"], entry["regex"]) for entry in value or [] if entry.get("enabled") is not False]
    if section == "r":
        from headrace.config_r import r_settings
        return r_settings(rules)
    return value


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("agreement")
    for _language, rel, text in SAMPLES.values():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


@pytest.mark.parametrize("path", KEYS)
def test_the_checker_of_a_file_uses_the_value_rules_for_gives(project, path):
    section, key = path.split(".", 1)
    start, values = CASES[path]
    # the families the key has an effect for: a key without effect is not read into a family's rules (R3-02)
    families = ("r",) if section == "r" else tuple(family for family in FAMILIES if family in row(path).families)
    for family in families:
        language, rel, _text = SAMPLES[family]
        rules = {**copy.deepcopy(start), "languages": {family: {section: {key: values[0]}}}}
        (project / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
        guard = Headrace(str(project), language=LANGUAGES, baseline=False)
        core = guard._checker
        given = guard.rules_for(rel).rules
        assert key in (given.get(section) or {}), (path, family)
        assert _checker_value(core, section, key, core.language_of(rel), rel) == _rules_value(given, section, key), \
            (path, family)
