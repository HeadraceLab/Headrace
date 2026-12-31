"""Review round 6, F3: the go-ahead threshold and the enforcement layer agree on whether a rule as a
whole is valid.

Round 5 aligned only the blocking field: when a pre_write_check rule had a valid blocking flag but
auto_fix was "yes", description was not a string, or check_type was missing, ConfigManager still took
its threshold, while the enforcement layer judged it invalid and fell back to the default rule
(threshold 60). Code with a risk score of 60-79 was therefore passed by pre_flight_check and blocked by
safe_write. Now ConfigManager.get_go_ahead_threshold reuses the enforcement layer's whole-rule
validation: an invalid rule is skipped in both places, and the same configuration yields the same
threshold in both. Since brief cfg of 2026-11-23 (item 2) a wrong key that is not required takes its default in both
places and the rest of the rule applies; only a rule whose name or check_type cannot be used is left out.
"""
import json
import logging

import pytest

from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace

VALID = {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": 80, "blocking": True}
MISSING = object()

# each item: blocking is valid, but the rule as a whole is not
INVALID_RULES = {
    "auto_fix-string": {"auto_fix": "yes"},
    "auto_fix-int": {"auto_fix": 1},
    "description-number": {"description": 5},
    "description-null": {"description": None},
    "check_type-missing": {"check_type": MISSING},
    "check_type-null": {"check_type": None},
    "check_type-number": {"check_type": 1},
    "threshold-string": {"threshold": "80"},
}


def _rule(**changes):
    rule = dict(VALID)
    for key, value in changes.items():
        if value is MISSING:
            rule.pop(key, None)
        else:
            rule[key] = value
    return rule


def _project(root, rules):
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": rules}}),
                                                           encoding="utf-8")
    return root


def _layer_threshold(layer):
    """The go-ahead threshold the enforcement layer actually applies: the lowest threshold among the blocking
    pre-write rules in effect (whatever their names), or the default 60 when there are none
    (round 7, L-2: the enforcement layer blocks on every blocking pre-write rule, so looking only at the
    first pre_write_check would disagree with it)"""
    thresholds = [r.threshold for r in layer.rules if r.check_type == "pre-write" and r.blocking]
    return min(thresholds) if thresholds else 60


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# The threshold each variant leaves in effect (brief cfg of 2026-11-23, item 2): a wrong key that is not required takes
# its default and the rest of the rule applies (80); a rule whose check_type cannot be used, or a wrong threshold, could
# block less: the enforcement file cannot be loaded, and the default rules apply (60; design K1, line A1)
KEPT = {"auto_fix-string": 80, "auto_fix-int": 80, "description-number": 80, "description-null": 80}
REFUSED = sorted(set(INVALID_RULES) - set(KEPT))


@pytest.mark.parametrize("variant", sorted(KEPT))
def test_a_wrong_key_falls_back_alike_in_both_places(tmp_path, caplog, variant):
    _project(tmp_path, [_rule(**INVALID_RULES[variant])])
    with caplog.at_level("WARNING", logger="headrace"):
        threshold = ConfigManager(tmp_path).get_go_ahead_threshold()
        layer = EnforcementLayer(str(tmp_path))
    assert threshold == KEPT[variant]
    assert _layer_threshold(layer) == threshold
    config_warnings = [m for m in _warnings(caplog) if "enforcement.json" in m and "pre_write_check" in m]
    assert config_warnings, _warnings(caplog)


@pytest.mark.parametrize("variant", REFUSED)
def test_a_wrong_key_that_would_loosen_the_gate_is_a_refusal_alike_in_both_places(tmp_path, caplog, variant):
    """Design K1, line A1: the enforcement file cannot be loaded, and both places take the default threshold 60"""
    _project(tmp_path, [_rule(**INVALID_RULES[variant])])
    with caplog.at_level("WARNING", logger="headrace"):
        threshold = ConfigManager(tmp_path).get_go_ahead_threshold()
        layer = EnforcementLayer(str(tmp_path))
    assert threshold == 60 == _layer_threshold(layer)
    key = variant.split("-")[0]
    refused = [m for m in _warnings(caplog) if m.startswith(
        "enforcement layer configuration cannot be loaded, a mistake in it would loosen the gate, using the default "
        "rules and exempting no files: enforcement.json (") and f"(enforcement.rules[1].{key} at line 1 is " in m]
    assert refused, _warnings(caplog)


CONFIGS = {
    "valid": [_rule()],
    "valid-without-description": [_rule(description=MISSING)],
    "invalid-then-valid": [_rule(auto_fix="yes", threshold=10), _rule(threshold=40)],
    "bad-threshold-then-valid": [_rule(threshold="high"), _rule(threshold=40)],
    "negative-threshold-then-valid": [_rule(threshold=-1), _rule(threshold=35)],
    "non-blocking-then-valid": [_rule(blocking=False, threshold=10), _rule(threshold=45)],
    "only-invalid": [_rule(description=["x"]), _rule(check_type=MISSING, threshold=10)],
    "other-rule-only": [dict(_rule(threshold=10), name="strict")],
    "not-a-mapping-then-valid": ["pre_write_check", _rule(threshold=50)],
    "post-write-pre_write_check": [_rule(check_type="post-write", threshold=70)],
}


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_both_layers_derive_the_same_threshold(tmp_path, name):
    _project(tmp_path, CONFIGS[name])
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == _layer_threshold(EnforcementLayer(str(tmp_path)))


def test_an_invalid_threshold_before_a_valid_rule_is_a_refusal(tmp_path):
    """A rule with an invalid threshold could block less: the enforcement file cannot be loaded and the default rules
    apply in both places (design K1, line A1), where it took the default 60 and a later valid pre_write_check took
    effect (brief cfg, item 2)"""
    _project(tmp_path, CONFIGS["bad-threshold-then-valid"])
    (tmp_path / "none").mkdir()
    defaults = [(r.name, r.threshold) for r in EnforcementLayer(str(tmp_path / "none")).rules]
    assert len(defaults) > 1 and defaults[0] == ("pre_write_check", 60), defaults
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == 60
    assert [(r.name, r.threshold) for r in EnforcementLayer(str(tmp_path)).rules] == defaults


def _code(bad_names):
    return "\n\n".join(f"def Bad{i}Name():\n    return {i}\n" for i in range(bad_names))


@pytest.mark.parametrize("variant", ["auto_fix-string", "description-number", "check_type-missing"])
def test_pre_flight_and_safe_write_agree(tmp_path, variant):
    """Reproduction: for code with a risk score of 60-79, go_ahead from pre_flight_check agrees with whether safe_write writes"""
    _project(tmp_path, [_rule(**INVALID_RULES[variant])])
    guard = Headrace(str(tmp_path), language="python")
    if variant not in KEPT:
        # a refusal (design K1, line A1): the file that cannot be loaded fails every check, and both places block
        result = guard.check_new_code("src/new.py", "def ok():\n    return 1\n")
        written = EnforcementLayer(str(tmp_path), guard=guard).safe_write("src/new.py", "def ok():\n    return 1\n")
        assert (result.go_ahead, written["action"], (tmp_path / "src" / "new.py").exists()) == (False, "blocked", False)
        return
    code = next(c for c in (_code(n) for n in range(3, 15))
                if 60 <= guard.check_new_code("src/new.py", c).risk_score < 80)
    result = guard.check_new_code("src/new.py", code)
    written = EnforcementLayer(str(tmp_path), guard=guard).safe_write("src/new.py", code)
    assert result.go_ahead is (written["action"] == "written"), (result.summary, written)
    # a wrong key that is not required keeps the rule's threshold 80, and both places let the code through (brief cfg,
    # item 2)
    assert result.go_ahead is True
    assert (tmp_path / "src" / "new.py").exists() is True
