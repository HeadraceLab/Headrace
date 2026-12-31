"""
Config lint enforcement - rules check on the keys of the enforcement layer configuration (brief cfg of 2026-11-23,
items 4 and 5): an unknown key at every level of .headrace/enforcement.json (the top level, the enforcement and
safe_write sections, a rule) or of the enforcement section of .headrace/rules.yaml when that is the source in effect,
in the words the rules file's unknown keys get, as an error (a mistake in a gate setting is an error: the decision of
the designer of 2026-11-25); and the reading of safe_write, whose warnings the loader gives.
"""

import json

from .config_keys import ENFORCEMENT_FILE, RULES_FILE, children
from .config_own_keys import unknown_key


def read_rules_and_safe_write(manager, enforcement_path) -> None:
    """Read every enforcement rule as the enforcement layer does (through the go-ahead threshold), and safe_write as
    the write policy does (config_enforcement_keys.load_safe_write), so that their warnings reach rules check's
    capture; only .headrace/enforcement.json holds safe_write"""
    manager.get_go_ahead_threshold()
    if enforcement_path is not None and enforcement_path.name == ENFORCEMENT_FILE:
        from .config_enforcement import _warn_enforcement
        from .config_enforcement_keys import load_safe_write
        from .config_not_read import judged_by
        with judged_by(manager):  # its verdicts are this read's (config_not_read)
            load_safe_write(enforcement_path, lambda message: _warn_enforcement(enforcement_path, message),
                            manager.files_in_use)


def _lint_mapping(values, known, where: str, add) -> None:
    for key in values if isinstance(values, dict) else ():
        if unknown_key(key, known):
            add("error", f"unknown key '{key}' in {where} has no effect")


def lint_enforcement_keys(enforcement_path, shown: str, read_mapping, parse_yaml, lint_top_level, add) -> None:
    """The unknown keys of the enforcement configuration in effect (enforcement_path, shown as shown): at the top
    level of enforcement.json, in its enforcement and safe_write sections, and in each rule of enforcement.rules,
    named by its name or its position; the enforcement section of rules.yaml, when that is the source, likewise. Each
    is an error (lint_top_level's words; its level for the rules file, a warning, is raised here)"""
    if enforcement_path is None:
        return
    is_json = enforcement_path.name == ENFORCEMENT_FILE
    raw = read_mapping(enforcement_path, json.loads if is_json else parse_yaml)
    if raw is None:
        return
    file = ENFORCEMENT_FILE if is_json else RULES_FILE
    if is_json:
        lint_top_level(raw, shown, children("", file), lambda level, message: add("error", message))
        _lint_mapping(raw.get("safe_write"), children("safe_write", file), f"the safe_write section of {shown}", add)
    section = raw.get("enforcement")
    if not isinstance(section, dict):
        return
    _lint_mapping(section, children("enforcement", file), f"the enforcement section of {shown}", add)
    rules = section.get("rules")
    from .config_enforcement_keys import rule_label  # a rule named as the loader names it
    for index, rule in enumerate(rules if isinstance(rules, list) else [], 1):
        _lint_mapping(rule, children("enforcement.rules[]", file), f"enforcement {rule_label(index, rule)} of {shown}",
                      add)

