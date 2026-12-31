"""Review round 8, E2-2 / E2-3 / E2-5: enabled in the enforcement configuration, where ignore_patterns
comes from and how it is written, and the wording of block reasons.

E2-2  enabled in the enforcement section used to be ignored. Now, when enabled is false, the enforcement
      layer does not block on quality: when the check does not pass (an error-level violation, or a risk
      score not below the go-ahead threshold) or a blocking rule's threshold is reached, the pre-write
      check only warns (passed is true, action_taken is warned, and the message says the enforcement
      layer is disabled), and safe_write writes as usual. The path and write-safety policies (write only
      code files inside the project, no hidden paths, no overwriting executables, no protected locations,
      no paths that literally denote a directory, content must be encodable as UTF-8) are not affected by
      enabled. Nor is go_ahead from pre_flight_check / check_new_code.
      When enabled is omitted or null it is true; a non-boolean value triggers a warning and is treated as
      true (the enforcement layer blocks as usual).
      enabled comes from the same source as the enforcement rules (enforcement.json; without it, the
      enforcement section of rules.yaml; when EnforcementLayer is given an explicit config_path, that file).
E2-3  ignore_patterns used to be read only from enforcement.json. Now it comes from the same source, in the
      same order, as the enforcement rules and the go-ahead threshold: when enforcement.json exists only it
      is read (even without ignore_patterns), otherwise the enforcement section of rules.yaml; a string is
      split on commas (as with layer patterns), and non-string items in a list are dropped.
E2-5  The block reason names the severity level in words: "error-level violations exist".
"""
import json
import logging
import os

import pytest

from headrace import config as config_module
from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

BLOCK_ALL = [{"name": "pre_write_check", "check_type": "pre-write", "threshold": 0, "blocking": True}]
GOOD = "def ok():\n    return 1\n"
BROKEN = "def broken(:\n    pass\n"


def _project(root, enforcement=None, rules_yaml=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    if enforcement is not None or rules_yaml is not None:
        (root / ".headrace").mkdir(exist_ok=True)
    if enforcement is not None:
        text = enforcement if isinstance(enforcement, str) else json.dumps(enforcement)
        (root / ".headrace" / "enforcement.json").write_text(text, encoding="utf-8")
    if rules_yaml is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules_yaml, encoding="utf-8")
    return root


def _layer(root):
    guard = Headrace(str(root), language="python")
    return EnforcementLayer(str(root), guard=guard)


# ---------- E2-2: enabled ----------

def _disabled(tmp_path, **extra):
    section = {"enabled": False, "rules": BLOCK_ALL}
    section.update(extra)
    return _project(tmp_path / "proj", {"enforcement": section})


def test_enabled_false_turns_quality_blocks_into_warnings(tmp_path):
    layer = _layer(_disabled(tmp_path))
    events = []
    layer.register_callback("on_block", lambda data: events.append(("block", data["rule"])))
    layer.register_callback("on_warn", lambda data: events.append(("warn", data["rule"])))
    result = layer.check_before_write("src/a.py", GOOD)
    assert result.passed is True and result.action_taken == "warned"
    assert result.message.startswith("enforcement layer disabled (enforcement.enabled is false), not blocking: ")
    assert "pre_write_check" in result.message
    assert events == [("warn", "pre_write_check")]


def test_enabled_false_does_not_block_error_level_violations(tmp_path):
    layer = _layer(_disabled(tmp_path))
    result = layer.check_before_write("src/a.py", BROKEN)
    assert result.passed is True and result.action_taken == "warned"
    assert "error-level violations exist" in result.message
    assert any(v["type"] == "parse_error" for v in result.violations)


def test_enabled_false_safe_write_writes(tmp_path):
    root = _disabled(tmp_path)
    layer = _layer(root)
    outcome = layer.safe_write("src/a.py", BROKEN)
    assert outcome["success"] is True and outcome["action"] == "written", outcome
    assert (root / "src" / "a.py").read_text(encoding="utf-8") == BROKEN


def test_enabled_false_through_the_mcp_tools(tmp_path):
    root = _disabled(tmp_path)
    guard = Headrace(str(root), language="python")
    checked = EnforcementCheckTool().execute_tool(guard, {"file_path": "src/b.py", "content": GOOD})
    assert checked["passed"] is True and checked["action_taken"] == "warned"
    written = SafeWriteTool().execute_tool(guard, {"file_path": "src/b.py", "content": GOOD})
    assert written["success"] is True and written["action"] == "written"
    # the conclusions of pre_flight_check / check_new_code are not affected by enabled
    assert guard.check_new_code("src/c.py", GOOD).go_ahead is False


@pytest.mark.parametrize("target,rule", [
    ("../outside.py", "path_confinement"),
    (".hidden/a.py", "hidden_path"),
    ("notes.md", "file_type"),
    (".headrace/enforcement.json", "hidden_path"),
    ("src/newdir/", "directory_path"),
])
def test_enabled_false_keeps_path_and_write_policy(tmp_path, target, rule):
    root = _disabled(tmp_path)
    layer = _layer(root)
    rules = []
    layer.register_callback("on_block", lambda data: rules.append(data["rule"]))
    before = (root / ".headrace" / "enforcement.json").read_text(encoding="utf-8")
    outcome = layer.safe_write(target, GOOD)
    assert outcome["success"] is False and outcome["action"] == "rejected", outcome
    assert rules == [rule]
    assert (root / ".headrace" / "enforcement.json").read_text(encoding="utf-8") == before
    assert not (tmp_path / "outside.py").exists()


@pytest.mark.skipif(os.name == "nt", reason="the executable bit is meaningful only on POSIX")
def test_enabled_false_still_refuses_executables(tmp_path):
    root = _disabled(tmp_path)
    script = root / "src" / "tool.py"
    script.write_text("print(1)\n", encoding="utf-8")
    script.chmod(0o755)
    outcome = _layer(root).safe_write("src/tool.py", GOOD)
    assert outcome["action"] == "rejected"
    assert script.read_text(encoding="utf-8") == "print(1)\n"


def test_enabled_false_still_refuses_unencodable_content(tmp_path):
    root = _disabled(tmp_path)
    outcome = _layer(root).safe_write("src/a.py", "x = '\udcff'\n")
    assert outcome["success"] is False and outcome["action"] == "failed"
    assert not (root / "src" / "a.py").exists()


def test_enabled_false_keeps_non_blocking_warnings_and_clean_passes(tmp_path):
    rules = [{"name": "soft", "check_type": "pre-write", "threshold": 0, "blocking": False}]
    root = _project(tmp_path / "proj", {"enforcement": {"enabled": False, "rules": rules}})
    result = _layer(root).check_before_write("src/a.py", GOOD)
    assert result.passed is True and result.action_taken == "warned"
    assert "warning threshold" in result.message


@pytest.mark.parametrize("value", [True, None])
def test_enabled_true_or_null_blocks_as_before(tmp_path, value):
    root = _project(tmp_path / "proj", {"enforcement": {"enabled": value, "rules": BLOCK_ALL}})
    layer = _layer(root)
    assert layer.enabled is True
    assert layer.get_status()["enabled"] is True
    outcome = layer.safe_write("src/a.py", GOOD)
    assert outcome["action"] == "blocked"
    assert not (root / "src" / "a.py").exists()


@pytest.mark.parametrize("value", ["false", 0, "no", [], {}])
def test_non_boolean_enabled_warns_and_keeps_blocking(tmp_path, caplog, value):
    root = _project(tmp_path / "proj", {"enforcement": {"enabled": value, "rules": BLOCK_ALL}})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layer = _layer(root)
    assert layer.enabled is True
    assert any("enabled should be true or false" in r.getMessage() for r in caplog.records)
    assert layer.safe_write("src/a.py", GOOD)["action"] == "blocked"


def test_status_reports_enabled_false(tmp_path):
    layer = _layer(_disabled(tmp_path))
    assert layer.enabled is False
    assert layer.get_status()["enabled"] is False


def test_enabled_comes_from_rules_yaml_without_enforcement_json(tmp_path):
    rules_yaml = ("enforcement:\n  enabled: false\n  rules:\n"
                  "    - {name: pre_write_check, check_type: pre-write, threshold: 0, blocking: true}\n")
    root = _project(tmp_path / "proj", rules_yaml=rules_yaml)
    layer = _layer(root)
    assert layer.enabled is False
    assert layer.safe_write("src/a.py", GOOD)["action"] == "written"


def test_enforcement_json_wins_over_rules_yaml_for_enabled(tmp_path):
    root = _project(tmp_path / "proj", {"enforcement": {"rules": BLOCK_ALL}},
                    rules_yaml="enforcement:\n  enabled: false\n")
    layer = _layer(root)
    assert layer.enabled is True
    assert layer.safe_write("src/a.py", GOOD)["action"] == "blocked"


def test_explicit_config_path_supplies_enabled(tmp_path):
    root = _project(tmp_path / "proj")
    custom = tmp_path / "custom.json"
    custom.write_text(json.dumps({"enforcement": {"enabled": False, "rules": BLOCK_ALL}}), encoding="utf-8")
    layer = EnforcementLayer(str(root), config_path=str(custom), guard=Headrace(str(root), language="python"))
    assert layer.enabled is False


# ---------- E2-3: where ignore_patterns comes from and how it is written ----------

def _ignored(guard, rel):
    return guard.check_file(rel).summary.startswith("⏭️")


def _write_sources(root, *rels):
    for rel in rels:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def BadName():\n    pass\n", encoding="utf-8")


def test_ignore_patterns_come_from_rules_yaml_without_enforcement_json(tmp_path):
    root = _project(tmp_path / "proj", rules_yaml="enforcement:\n  ignore_patterns: ['gen/**']\n")
    _write_sources(root, "gen/out.py", "src/keep.py")
    assert ConfigManager(root).get_ignore_patterns() == ["gen/**"]
    guard = Headrace(str(root), language="python")
    assert _ignored(guard, "gen/out.py")
    assert not _ignored(guard, "src/keep.py")
    assert guard.check_new_code("gen/new.py", BROKEN).go_ahead is True


def test_enforcement_json_wins_over_rules_yaml_for_ignore_patterns(tmp_path):
    root = _project(tmp_path / "proj", {"enforcement": {"rules": []}},
                    rules_yaml="enforcement:\n  ignore_patterns: ['gen/**']\n")
    _write_sources(root, "gen/out.py")
    assert ConfigManager(root).get_ignore_patterns() == []
    assert not _ignored(Headrace(str(root), language="python"), "gen/out.py")


def test_unreadable_enforcement_json_still_wins(tmp_path):
    root = _project(tmp_path / "proj", "not json", rules_yaml="enforcement:\n  ignore_patterns: ['gen/**']\n")
    assert ConfigManager(root).get_ignore_patterns() == []


@pytest.mark.parametrize("source", ["json", "yaml"])
def test_comma_separated_string_is_split(tmp_path, source):
    value = "gen/**, legacy/*.py ,, "
    if source == "json":
        root = _project(tmp_path / "proj", {"enforcement": {"ignore_patterns": value}})
    else:
        root = _project(tmp_path / "proj", rules_yaml=f"enforcement:\n  ignore_patterns: '{value}'\n")
    _write_sources(root, "gen/a.py", "legacy/b.py", "src/c.py")
    assert ConfigManager(root).get_ignore_patterns() == ["gen/**", "legacy/*.py"]
    guard = Headrace(str(root), language="python")
    assert _ignored(guard, "gen/a.py") and _ignored(guard, "legacy/b.py")
    assert not _ignored(guard, "src/c.py")


def test_list_items_are_kept_in_order_and_non_strings_dropped(tmp_path):
    root = _project(tmp_path / "proj", {"enforcement": {"ignore_patterns": ["b/**", 3, None, " a/** ", ""]}})
    assert ConfigManager(root).get_ignore_patterns() == ["b/**", "a/**"]


@pytest.mark.parametrize("value", [5, {"a": 1}, True])
def test_malformed_ignore_patterns_warn_and_are_ignored(tmp_path, caplog, value):
    root = _project(tmp_path / "proj", rules_yaml="enforcement:\n  ignore_patterns: " + json.dumps(value) + "\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(root).get_ignore_patterns() == []
    assert any("ignore_patterns should be a string or a list of strings" in r.getMessage() for r in caplog.records)


def test_enforcement_config_reports_the_same_source(tmp_path):
    root = _project(tmp_path / "proj", rules_yaml="enforcement:\n  ignore_patterns: ['gen/**']\n  enabled: false\n")
    assert ConfigManager(root).get_enforcement_config() == {"ignore_patterns": ["gen/**"], "enabled": False}
    settings = config_module.load_enforcement_config(root / ".headrace" / "rules.yaml")
    assert settings == {"rules": [], "enabled": False, "ignore_patterns": ["gen/**"]}


def test_load_enforcement_config_defaults(tmp_path):
    load = config_module.load_enforcement_config
    assert load(None) == {"rules": [], "enabled": True, "ignore_patterns": []}
    assert load(tmp_path / "missing.json") == {"rules": [], "enabled": True, "ignore_patterns": []}


# ---------- E2-5: wording ----------

def test_error_level_reason_wording(tmp_path):
    root = _project(tmp_path / "proj")
    result = _layer(root).check_before_write("src/a.py", BROKEN)
    assert result.action_taken == "blocked"
    assert result.message.startswith("check does not pass (error-level violations exist): risk ")
