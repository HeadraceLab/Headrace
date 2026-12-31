"""rules check on the keys of the enforcement configuration (headrace.config_lint_enforcement; brief cfg of 2026-11-23,
item 4): an unknown key is reported at every level of .headrace/enforcement.json, and of the enforcement section of
.headrace/rules.yaml when that section is the source, in the words the rules file's unknown keys get, as an error (a
mistake in a gate setting: the decision of the designer of 2026-11-25)."""
from test_config_enforcement_keys import SHOWN, _findings, _project


# ---------- item 4: unknown keys at every level ----------

def test_an_unknown_key_is_an_error_at_every_level_of_enforcement_json(tmp_path):
    doc = {"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "zz_rule": 1},
                                     {"check_type": "pre-write", "name": "", "zz_second": 1}],
                           "zz_section": 1},
           "safe_write": {"allow_extensions": [".md"], "zz_safe": 1}, "zz_top": 1}
    errors = _findings(_project(tmp_path, doc), "error")
    for message in (f"unknown top-level key 'zz_top' in {SHOWN} has no effect",
                    f"unknown key 'zz_section' in the enforcement section of {SHOWN} has no effect",
                    f"unknown key 'zz_safe' in the safe_write section of {SHOWN} has no effect",
                    f"unknown key 'zz_rule' in enforcement rule 1 'strict' of {SHOWN} has no effect",
                    f"unknown key 'zz_second' in enforcement rule 2 of {SHOWN} has no effect"):
        assert message in errors, (message, errors)


def test_an_unknown_key_of_the_enforcement_section_of_rules_yaml_is_an_error(tmp_path):
    text = "enforcement:\n  zz_section: 1\n  rules:\n    - name: strict\n      check_type: pre-write\n      zz_rule: 1\n"
    errors = _findings(_project(tmp_path, None, text), "error")
    assert "unknown key 'zz_section' in the enforcement section of .headrace/rules.yaml has no effect" in errors
    assert "unknown key 'zz_rule' in enforcement rule 1 'strict' of .headrace/rules.yaml has no effect" in errors


def test_the_section_of_rules_yaml_that_has_no_effect_is_not_linted_key_by_key(tmp_path):
    root = _project(tmp_path, {}, "enforcement:\n  zz_section: 1\n")
    warnings = _findings(root, "warning")
    assert not [m for m in warnings if "zz_section" in m]
    assert any("has no effect, because .headrace/enforcement.json exists" in m for m in warnings)


def test_every_message_names_a_rule_the_same_way(tmp_path):
    """Review of cfg, finding 4: a rule named only with spaces is a usable name, and the loader's error and the
    unknown-key error both name it rule 2 ' ' (position and name)"""
    doc = {"enforcement": {"rules": [{"name": "a", "check_type": "pre-write"},
                                     {"name": " ", "check_type": "pre-write", "threshold": -1, "extra": 1}]}}
    root = _project(tmp_path, doc)
    found = _findings(root, "error")  # the wrong threshold is a refusal (design K1, line A1)
    assert len(found) == 2 and "(enforcement.rules[2].threshold at line " in found[0], found
    assert found[1] == f"unknown key 'extra' in enforcement rule 2 ' ' of {SHOWN} has no effect"
