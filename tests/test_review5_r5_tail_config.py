"""Review round 5, r5-tail B-7 / B-8: the go-ahead threshold and the enforcement layer interpret an
enforcement rule's blocking flag the same way; comma-separated layer names.

B-7: ConfigManager.get_go_ahead_threshold used to treat blocking by truthiness, while EnforcementLayer
requires a boolean. With blocking: 1 the former took this rule's threshold and the latter skipped the
rule as invalid, so pre_flight_check and safe_write reached different conclusions.
Now both agree: if blocking is given it must be true / false, otherwise both skip the rule as invalid
and warn; when omitted, both treat it as true (matching the default pre_write_check rule).
"""
import json
import logging

import pytest

from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace

# three naming warnings plus a missing-tests info: the risk score lands between 30 and 60, which tells threshold 30 apart from the default 60
MEDIUM_RISK = "def BadName():\n    return 1\n\n\ndef OtherBad():\n    return 2\n\n\ndef ThirdBad():\n    return 3\n"


def _project(root, enforcement=None, rules=None):
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "src" / "repositories" / "repo.py").write_text("def load():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    if enforcement is not None or rules is not None:
        (root / ".headrace").mkdir()
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _pre_write(threshold, **extra):
    rule = {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": threshold}
    rule.update(extra)
    return {"enforcement": {"rules": [rule]}}


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


NOT_BOOL = [1, 0, "yes", "true", "false", None, [], {}, 1.0]


@pytest.mark.parametrize("blocking", NOT_BOOL, ids=repr)
def test_non_bool_blocking_takes_its_default_in_both_places(tmp_path, caplog, blocking):
    """A wrong blocking takes its default, true, and the rest of the rule applies, in both places (brief cfg of
    2026-11-23, item 2; until then the whole rule was skipped)"""
    _project(tmp_path, enforcement=_pre_write(30, blocking=blocking))
    with caplog.at_level("WARNING", logger="headrace"):
        threshold = ConfigManager(tmp_path).get_go_ahead_threshold()
        layer = EnforcementLayer(str(tmp_path))
    assert threshold == 30, "the rule applies with blocking true"
    assert [(r.threshold, r.blocking) for r in layer.rules] == [(30, True)]
    messages = _warnings(caplog)
    assert sum("blocking" in m for m in messages) >= 2, messages


@pytest.mark.parametrize("blocking,expected", [(True, 30), (False, 60)])
def test_bool_blocking_keeps_working(tmp_path, blocking, expected):
    _project(tmp_path, enforcement=_pre_write(30, blocking=blocking))
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == expected
    layer = EnforcementLayer(str(tmp_path))
    assert [(r.threshold, r.blocking) for r in layer.rules] == [(30, blocking)]


def test_missing_blocking_means_blocking_in_both_places(tmp_path):
    """blocking omitted: the enforcement layer treats the rule as blocking (the EnforcementRule default), and the go-ahead threshold also comes from this rule"""
    _project(tmp_path, enforcement=_pre_write(30))
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == 30
    layer = EnforcementLayer(str(tmp_path))
    assert [(r.threshold, r.blocking) for r in layer.rules] == [(30, True)]


@pytest.mark.parametrize("blocking", [1, None, True], ids=repr)
def test_gates_agree_on_medium_risk_code(tmp_path, blocking):
    """Same code: go_ahead from pre_flight_check agrees with whether safe_write writes"""
    extra = {} if blocking is None else {"blocking": blocking}
    _project(tmp_path, enforcement=_pre_write(30, **extra))
    guard = Headrace(str(tmp_path), language="python")
    result = guard.check_new_code("src/views/new.py", MEDIUM_RISK)
    assert 30 <= result.risk_score < 60, result.summary
    written = EnforcementLayer(str(tmp_path), guard=guard).safe_write("src/views/new.py", MEDIUM_RISK)
    assert result.go_ahead is (written["action"] == "written"), (result.summary, written)


def test_a_wrong_blocking_takes_its_default_beside_a_later_rule(tmp_path):
    rules = {"enforcement": {"rules": [
        {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": 10, "blocking": 1},
        {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": 40, "blocking": True},
    ]}}
    _project(tmp_path, enforcement=rules)
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == 10  # the first rule applies, blocking true (cfg item 2)
    assert [r.threshold for r in EnforcementLayer(str(tmp_path)).rules] == [10, 40]


def test_enforcement_warning_names_the_bad_field(tmp_path, caplog):
    _project(tmp_path, enforcement={"enforcement": {"rules": [
        {"name": "strict", "description": "d", "check_type": "pre-write", "threshold": 10, "blocking": "yes"}]}})
    with caplog.at_level("WARNING", logger="headrace"):
        EnforcementLayer(str(tmp_path)).rules  # the rules' first read, its guard's (design K1, line A2, 12-3)
    assert any("blocking" in m and "rule 1" in m for m in _warnings(caplog)), _warnings(caplog)


# -- B-8: forbidden_dependencies given as a comma-separated string is split into layer names --

RULES_WITH_STRING_FORBIDDEN = """
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: "repositories, services"
  - name: services
    pattern: "src/services/**"
  - name: repositories
    pattern: "src/repositories/**"
"""


def test_comma_separated_forbidden_dependencies_are_split(tmp_path):
    _project(tmp_path, rules=RULES_WITH_STRING_FORBIDDEN)
    layers = ConfigManager(tmp_path).get_layers_config()
    views = next(layer for layer in layers if layer["name"] == "views")
    assert views["forbidden_dependencies"] == ["repositories", "services"]


@pytest.mark.parametrize("module,layer", [("src.repositories.repo", "repositories"),
                                          ("src.services.billing", "services")])
def test_each_comma_separated_layer_is_enforced(tmp_path, module, layer):
    _project(tmp_path, rules=RULES_WITH_STRING_FORBIDDEN)
    (tmp_path / "src" / "services").mkdir()
    (tmp_path / "src" / "services" / "billing.py").write_text("def charge():\n    return 1\n", encoding="utf-8")
    code = f"from {module} import x\n\n\ndef show():\n    return x\n"
    result = Headrace(str(tmp_path), language="python").check_new_code("src/views/page.py", code)
    dependency = [v for v in result.violations if v.type == "dependency"]
    assert dependency and layer in dependency[0].message, result.violations


@pytest.mark.parametrize("value,expected", [
    ("repositories", ["repositories"]),
    ("repositories,services", ["repositories", "services"]),
    (" repositories ,, services ,", ["repositories", "services"]),
    ("", []),
])
def test_forbidden_dependency_string_forms(tmp_path, value, expected):
    # the names are layers of the file (a forbidden name that names no layer is a refusal: design K1, line A1)
    rules = ("layers:\n  - name: views\n    pattern: \"src/views/**\"\n"
             f"    forbidden_dependencies: {json.dumps(value)}\n"
             "  - name: repositories\n    pattern: \"src/repositories/**\"\n"
             "  - name: services\n    pattern: \"src/services/**\"\n")
    _project(tmp_path, rules=rules)
    manager = ConfigManager(tmp_path)
    assert manager.get_layers_config()[0]["forbidden_dependencies"] == expected and manager.loaded_from is not None
