"""Review round 7, L-2: the go-ahead threshold (go_ahead from pre_flight_check / check_new_code) agrees
with what the enforcement layer (safe_write) blocks.

After round 6, three configurations still let pre_flight_check pass code that safe_write blocked:
(a) two valid blocking pre_write_check rules (80 first, 40 second): the go-ahead threshold took the
    first one's 80, while the enforcement layer blocked at 40;
(b) another blocking pre-write rule with a different name (such as strict, threshold 50), or the name
    'pre_write_check ' with a trailing space: the go-ahead threshold recognized only rules named exactly
    pre_write_check, while the enforcement layer blocks on every blocking pre-write rule;
(c) without enforcement.json, the enforcement layer read the enforcement section of .headrace/rules.yaml,
    and ConfigManager did not.

Now: go-ahead threshold = the lowest threshold among all valid blocking pre-write rules (the default 60
when there are none); ConfigManager and EnforcementLayer read the same source in the same order
(enforcement.json first, then the enforcement section of rules.yaml) and compute the threshold with
the same function. Rule names are not stripped before comparison: "pre_write_check " is not
pre_write_check, but it is a blocking pre-write rule and also takes part in finding the lowest threshold.
"""
import json

import pytest

from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool

BASE = {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": 80, "blocking": True}


def rule(**changes):
    entry = dict(BASE)
    entry.update(changes)
    return entry


def project(root, enforcement=None, rules_yaml=None):
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    if enforcement is not None or rules_yaml is not None:
        (root / ".headrace").mkdir()
    if enforcement is not None:
        text = enforcement if isinstance(enforcement, str) else json.dumps({"enforcement": {"rules": enforcement}})
        (root / ".headrace" / "enforcement.json").write_text(text, encoding="utf-8")
    if rules_yaml is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules_yaml, encoding="utf-8")
    return root


def yaml_rules(*entries):
    """The enforcement section of rules.yaml (each rule written as a YAML mapping)"""
    lines = ["enforcement:", "  rules:"]
    for entry in entries:
        first = True
        for key, value in entry.items():
            lines.append(("    - " if first else "      ") + f"{key}: {json.dumps(value)}")
            first = False
    return "\n".join(lines) + "\n"


def layer_minimum(layer):
    """The lowest threshold among the rules the enforcement layer actually blocks on by threshold (blocking pre-write rules); the default 60 when there are none (blocked through the check verdict go_ahead)"""
    thresholds = [r.threshold for r in layer.rules if r.check_type == "pre-write" and r.blocking]
    return min(thresholds) if thresholds else 60


def bad_code(count):
    """Functions with `count` naming warnings (risk grows with count); with count 0, a single line of clean code"""
    return "\n\n".join(f"def Bad{i}Name():\n    return {i}\n" for i in range(count)) or "x = 1\n"


def sweep(root):
    """Compare go_ahead from pre_flight_check with whether safe_write writes, risk level by risk level; returns (risk scores seen, mismatches)"""
    guard = Headrace(str(root), language="python")
    layer = EnforcementLayer(str(root), guard=guard)
    risks, mismatches = set(), []
    for count in range(16):
        name, code = f"src/new{count}.py", bad_code(count)
        result = guard.check_new_code(name, code)
        flight = PreFlightCheckTool().execute_tool(guard, {"file_path": name, "code": code})
        written = layer.safe_write(name, code)
        risks.add(result.risk_score)
        assert flight["go_ahead"] is result.go_ahead, (flight, result.summary)
        if result.go_ahead is not (written["action"] == "written"):
            mismatches.append((result.risk_score, result.go_ahead, written["action"]))
        assert (root / name).exists() is (written["action"] == "written")
    return risks, mismatches


# each item: (enforcement.json rules or text, rules.yaml text, expected go-ahead threshold, risk range that must be covered [low, high))
CASES = {
    # (a) two valid blocking pre_write_check rules: the lowest threshold wins, regardless of order
    "a-two-pre_write_check-80-then-40": ([rule(threshold=80), rule(threshold=40)], None, 40, (40, 80)),
    "a-two-pre_write_check-40-then-80": ([rule(threshold=40), rule(threshold=80)], None, 40, (40, 80)),
    # (b) blocking pre-write rules with other names take part too
    "b-strict-50-after-pre_write_check-80": ([rule(threshold=80), rule(name="strict", threshold=50)], None, 50, (50, 80)),
    "b-strict-50-only": ([rule(name="strict", threshold=50)], None, 50, (50, 60)),
    "b-strict-without-blocking-key": ([{"name": "strict", "check_type": "pre-write", "threshold": 45}], None, 45, (45, 60)),
    "b-trailing-space-name-40": ([rule(name="pre_write_check ", threshold=40)], None, 40, (40, 60)),
    "b-trailing-space-40-and-pre_write_check-80": ([rule(threshold=80), rule(name="pre_write_check ", threshold=40)],
                                                   None, 40, (40, 80)),
    "b-leading-space-name-45": ([rule(name=" pre_write_check", threshold=45)], None, 45, (45, 60)),
    # non-blocking rules and rules that are not pre-write do not take part (check_type is compared as is too, not stripped)
    "b-non-blocking-strict-30": ([rule(threshold=80), rule(name="soft", threshold=30, blocking=False)], None, 80,
                                 (60, 80)),
    # a check_type that cannot be used could block less: the enforcement file cannot be loaded, the threshold of the
    # defaults, and every result carries the finding of the enforcement file (risk 100; design K1, line A1)
    "b-check_type-with-space": ([rule(check_type="pre-write ", threshold=40)], None, 60, (100, 101)),
    "b-check_type-periodic": ([rule(check_type="periodic", threshold=40)], None, 60, (100, 101)),
    "b-post-write-pre_write_check": ([rule(check_type="post-write", threshold=40)], None, 60, (40, 60)),
    # a wrong key that is not required takes its default, and the rest of the rule applies (brief cfg, item 2)
    "b-invalid-strict-then-valid": ([rule(name="strict", threshold=30, auto_fix="no"), rule(threshold=70)], None, 30,
                                    (30, 70)),
    # (c) without enforcement.json, the enforcement section of rules.yaml is read
    "c-rules-yaml-30": (None, yaml_rules(rule(threshold=30)), 30, (30, 60)),
    "c-rules-yaml-two-rules": (None, yaml_rules(rule(threshold=75), rule(name="strict", threshold=45)), 45, (45, 75)),
    "c-rules-yaml-with-layers": (None, "layers: []\n" + yaml_rules(rule(threshold=30)), 30, (30, 60)),
    "c-rules-yaml-invalid-rule": (None, yaml_rules(rule(threshold=30, blocking="yes")), 30, (30, 60)),
    # when enforcement.json exists it takes precedence over rules.yaml (even without valid rules)
    "c-json-wins-over-yaml": ([rule(threshold=70)], yaml_rules(rule(threshold=30)), 70, (30, 70)),
    # an enforcement.json that cannot be read: the threshold of the defaults, and every result carries the finding of
    # the enforcement file (risk 100; the designer's answer Q3 of 2026-11-30), on which both agree
    "c-unreadable-json-wins-over-yaml": ("not json", yaml_rules(rule(threshold=30)), 60, (100, 101)),
    "c-json-without-rules-wins-over-yaml": ('{"enforcement": {"ignore_patterns": []}}', yaml_rules(rule(threshold=30)),
                                            60, (30, 60)),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_threshold_is_the_lowest_blocking_pre_write_threshold(tmp_path, case):
    enforcement, rules_yaml, expected, _ = CASES[case]
    root = project(tmp_path / "proj", enforcement, rules_yaml)
    assert ConfigManager(root).get_go_ahead_threshold() == expected
    assert Headrace(str(root), language="python").go_ahead_threshold == expected
    assert layer_minimum(EnforcementLayer(str(root))) == expected


@pytest.mark.parametrize("case", sorted(CASES))
def test_enforcement_layer_reports_the_same_threshold(tmp_path, case):
    """The enforcement layer and ConfigManager compute the go-ahead threshold with the same function from the same rules"""
    enforcement, rules_yaml, expected, _ = CASES[case]
    root = project(tmp_path / "proj", enforcement, rules_yaml)
    assert EnforcementLayer(str(root)).go_ahead_threshold == expected


@pytest.mark.parametrize("case", sorted(CASES))
def test_pre_flight_and_safe_write_agree_at_every_risk_level(tmp_path, case):
    enforcement, rules_yaml, _, (low, high) = CASES[case]
    root = project(tmp_path / "proj", enforcement, rules_yaml)
    risks, mismatches = sweep(root)
    assert any(low <= risk < high for risk in risks), f"the case does not cover the risk range [{low}, {high}): {sorted(risks)}"
    assert mismatches == [], mismatches


def test_without_any_enforcement_config_the_default_applies(tmp_path):
    root = project(tmp_path / "proj")
    assert ConfigManager(root).get_go_ahead_threshold() == 60
    assert EnforcementLayer(str(root)).go_ahead_threshold == 60
    assert sweep(root)[1] == []


def test_rules_yaml_enforcement_does_not_change_the_rules_config(tmp_path):
    """The enforcement section in rules.yaml decides only the enforcement rules and the go-ahead threshold; it does not affect reading layers or other rules"""
    root = project(tmp_path / "proj", rules_yaml="naming:\n  functions: snake_case\n" + yaml_rules(rule(threshold=30)))
    manager = ConfigManager(root)
    assert manager.get_go_ahead_threshold() == 30
    assert manager.get_naming_config()["functions"] == "snake_case"
    assert manager.loaded_from is not None
