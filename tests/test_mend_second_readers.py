"""The mends of the second look at K1 line A2 (the second readers) and one of K4's follow-up (w104, part E).

- k1a2-2: a value an API user assigns to the enforcement layer's rules or enabled is kept for the layer's life; a
  guard given later (layer.guard = ..., get_enforcement with another guard, safe_write_file after a caller's guard)
  never drops it, so a gate set in code does not loosen when the guard changes. A list read from the configuration
  and then changed in place by code is a value set in code too.
- k1a2-3: "no path" is a value that holds a NUL; any other character a file system accepts is a path, as on main.
- k1a2-1: enforcement_status states the rules and the file they come from from one source, the current guard's.
- k4fu-2: update_rule at the largest patch number refuses, said in docs/CHANGELOG.md."""
import json

import pytest

import _changelog
from headrace import Headrace
from headrace.enforcement import EnforcementRule, get_enforcement, safe_write_file

# Six naming warnings (60) and the missing-test notice (5): risk 65, over the default threshold 60
WARNINGS_65 = "".join(f"def Bad{i}():\n    pass\n\n" for i in range(6))
DISABLED = {"enforcement": {"enabled": False}}
STRICT = EnforcementRule(name="strict", description="", check_type="pre-write", threshold=20)


def _project(root, enforcement=None):
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    return root


def _change_guard(road, layer, root):
    """Give the layer another guard by one of the three roads that do it"""
    if road == "assign":
        layer.guard = Headrace(str(root))
    elif road == "get_enforcement":
        assert get_enforcement(str(root), Headrace(str(root))) is layer
    else:  # get_enforcement without a guard after a caller's guard: what safe_write_file does
        assert get_enforcement(str(root)) is layer


ROADS = ["assign", "get_enforcement", "without_a_guard"]


# ---------- k1a2-2: an assigned value is kept for the layer's life ----------

@pytest.mark.parametrize("road", ROADS)
def test_an_assigned_enabled_is_kept_when_the_guard_changes(tmp_path, road):
    root = _project(tmp_path / "p", DISABLED)
    layer = get_enforcement(str(root), Headrace(str(root)))
    assert layer.enabled is False  # the file's
    layer.enabled = True  # the person wants blocking
    _change_guard(road, layer, root)
    assert layer.enabled is True
    outcome = layer.safe_write("src/x.py", WARNINGS_65)
    assert outcome["action"] == "blocked", outcome
    assert not (root / "src" / "x.py").exists()


def test_safe_write_file_after_a_caller_s_guard_keeps_an_assigned_enabled(tmp_path):
    """The look's probe 2: main blocked the write; the line wrote it with the "layer disabled" warning"""
    root = _project(tmp_path / "p", DISABLED)
    get_enforcement(str(root), Headrace(str(root))).enabled = True
    outcome = safe_write_file("src/x.py", WARNINGS_65, str(root))
    assert outcome["action"] == "blocked", outcome
    assert not (root / "src" / "x.py").exists()


@pytest.mark.parametrize("road", ROADS)
def test_an_assigned_list_of_rules_is_kept_when_the_guard_changes(tmp_path, road):
    root = _project(tmp_path / "p", {"enforcement": {"rules": [
        {"name": "lenient", "check_type": "pre-write", "threshold": 95, "blocking": True}]}})
    layer = get_enforcement(str(root), Headrace(str(root)))
    layer.rules = [STRICT]
    _change_guard(road, layer, root)
    assert [rule.name for rule in layer.rules] == ["strict"]
    assert layer.go_ahead_threshold == 20
    assert layer.enabled is True  # not assigned: still the configuration's


@pytest.mark.parametrize("road", ROADS)
def test_a_rule_changed_in_place_is_kept_when_the_guard_changes(tmp_path, road):
    """docs/API.md: the list may be modified directly; such a change is a value set in code too"""
    root = _project(tmp_path / "p", {"enforcement": {"rules": [
        {"name": "lenient", "check_type": "pre-write", "threshold": 95, "blocking": True}]}})
    layer = get_enforcement(str(root), Headrace(str(root)))
    layer.rules[0].threshold = 20
    layer.rules.append(EnforcementRule(name="more", description="", check_type="post-write", threshold=20))
    _change_guard(road, layer, root)
    assert [(rule.name, rule.threshold) for rule in layer.rules] == [("lenient", 20), ("more", 20)]


@pytest.mark.parametrize("road", ROADS)
def test_what_was_not_set_in_code_still_follows_the_guard(tmp_path, road):
    """12-3 stands: a layer whose rules and enabled were only read takes the new guard's"""
    root = _project(tmp_path / "p")
    layer = get_enforcement(str(root), Headrace(str(root)))
    assert layer.enabled is True and "seventy" not in [rule.name for rule in layer.rules]
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"enabled": False, "rules": [
        {"name": "seventy", "check_type": "pre-write", "threshold": 70, "blocking": True}]}}), encoding="utf-8")
    _change_guard(road, layer, root)
    assert layer.enabled is False and [rule.name for rule in layer.rules] == ["seventy"]


# ---------- k1a2-3: "no path" is a value that holds a NUL ----------

def _run(monkeypatch, capsys, *argv):
    import sys
    from headrace import cli
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# U+200C and U+200D (written inside ordinary words of Persian and other scripts), U+00AD, a tab
@pytest.mark.parametrize("char", ["\u200c", "\u200d", "\u00ad", "\t"], ids=["zwnj", "zwj", "soft-hyphen", "tab"])
def test_a_baseline_under_a_name_holding_a_character_a_file_system_takes_is_used(tmp_path, monkeypatch, capsys, char):
    """As on main: headrace baseline creates the file there, and the gate marks the finding known from it"""
    from headrace.baseline import baseline_path
    rel = f"docs/a{char}b/baseline.json"
    assert baseline_path({"file": rel}) == (rel, None)
    root = _project(tmp_path / "p")
    (root / "src" / "app.py").write_text("def badName():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(f"baseline:\n  file: {json.dumps(rel)}\n", encoding="utf-8")
    monkeypatch.chdir(root)
    code, out, err = _run(monkeypatch, capsys, "baseline")
    assert code == 0, (out, err)
    assert (root / "docs" / f"a{char}b" / "baseline.json").is_file()
    result = Headrace(str(root)).check_file("src/app.py")
    naming = [v for v in result.violations if v.type == "naming"]
    assert naming and all(getattr(v, "baseline", None) == "known" for v in naming), result.violations
    assert not [note for note in result.skipped_checks if "cannot be used" in note], result.skipped_checks


def test_a_nul_gives_one_reason_on_both_roads(tmp_path, monkeypatch, capsys):
    """The row C05b-18's own case: the gate and rules check take the reason from one place (baseline_path)"""
    from headrace.baseline import NOT_A_PATH
    from headrace.cli_rules import lint_rules
    assert NOT_A_PATH == "baseline.file is not a path: it holds a NUL character (U+0000)"
    root = _project(tmp_path / "p")
    (root / ".headrace" / "rules.yaml").write_text('baseline:\n  file: "a\\0b.json"\n', encoding="utf-8")
    result = Headrace(str(root)).check_file("src/app.py")
    assert f"baseline (the rules key baseline cannot be used: {NOT_A_PATH}; every finding is counted)" in \
        result.skipped_checks, result.skipped_checks
    errors = [f["message"] for f in lint_rules(root) if f["level"] == "error"]
    assert errors == [f"the rules key baseline cannot be used: {NOT_A_PATH}"], errors
    monkeypatch.chdir(root)
    code, _, err = _run(monkeypatch, capsys, "baseline")
    assert code == 2 and err == f"error: the rules key baseline cannot be used: {NOT_A_PATH}\n", err


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid") or __import__("os").geteuid() == 0,
                    reason="a directory that cannot be searched needs a user the mode binds")
def test_a_baseline_that_cannot_be_read_has_one_reason_on_both_roads(tmp_path):
    """Whatever the cause (here a directory on its way that cannot be searched), the gate and rules check take the
    reason from one place (baseline.untold_baseline): before, the gate said "the directory locked cannot be searched
    (Permission denied)" and rules check "Permission denied" of the same file"""
    import os
    from headrace.cli_rules import lint_rules
    root = _project(tmp_path / "p")
    (root / "locked").mkdir()
    (root / "locked" / "b.json").write_text("{}", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text("baseline:\n  file: locked/b.json\n", encoding="utf-8")
    os.chmod(root / "locked", 0)
    try:
        notes = [note for note in Headrace(str(root)).check_file("src/app.py").skipped_checks if "b.json" in note]
        errors = [f["message"] for f in lint_rules(root) if "b.json" in f["message"]]
    finally:
        os.chmod(root / "locked", 0o755)
    reason = "cannot be read (the directory locked cannot be searched (Permission denied))"
    assert notes == [f"baseline (locked/b.json cannot be used: {reason}; every finding is counted)"], notes
    assert errors == [f"locked/b.json cannot be used: {reason}; every finding is counted"], errors


# ---------- k1a2-1: the rules and the file they come from, from one source ----------

RULE_70 = {"enforcement": {"rules": [{"name": "seventy", "check_type": "pre-write", "threshold": 70,
                                      "blocking": True}]}}


def test_a_layer_given_another_guard_names_the_file_its_rules_come_from(tmp_path):
    """The look's probe 1: the layer made when no file was there, then a guard that reads enforcement.json"""
    root = _project(tmp_path / "p")
    assert get_enforcement(str(root), Headrace(str(root))).get_status()["config_path"] is None
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(RULE_70), encoding="utf-8")
    status = get_enforcement(str(root), Headrace(str(root))).get_status()
    assert [rule["name"] for rule in status["rules"]] == ["seventy"]
    assert status["config_path"] == ".headrace/enforcement.json", status


def test_after_the_enforcement_file_is_gone_the_status_names_the_rules_file(tmp_path):
    """The check's MCP form, by the API: enforcement.json cannot be parsed, rules.yaml has an enforcement section; the
    enforcement file is deleted and a new guard reads rules.yaml's section: the status names rules.yaml, never the
    file that is gone"""
    root = _project(tmp_path / "p")
    (root / ".headrace" / "enforcement.json").write_text("{broken", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(
        "enforcement:\n  rules:\n    - {name: r50, check_type: pre-write, threshold: 50, blocking: true}\n",
        encoding="utf-8")
    first = get_enforcement(str(root), Headrace(str(root))).get_status()
    assert first["config_path"] == ".headrace/enforcement.json"
    (root / ".headrace" / "enforcement.json").unlink()
    status = get_enforcement(str(root), Headrace(str(root))).get_status()
    assert [rule["name"] for rule in status["rules"]] == ["r50"]
    assert status["config_path"] == ".headrace/rules.yaml", status


def test_a_named_enforcement_file_stays_the_layer_s_config_path(tmp_path):
    from headrace.enforcement import EnforcementLayer
    root = _project(tmp_path / "p", RULE_70)
    (root / "lenient.json").write_text(json.dumps({"enforcement": {"enabled": False}}), encoding="utf-8")
    layer = EnforcementLayer(str(root), config_path=str(root / "lenient.json"), guard=Headrace(str(root)))
    layer.guard = Headrace(str(root))
    assert layer.get_status()["config_path"] == "lenient.json" and layer.enabled is False


# ---------- k4fu-2: update_rule at the largest patch number, announced ----------

def test_update_rule_refusing_at_the_largest_patch_is_announced_under_changed(tmp_path, monkeypatch):
    """The first look at K4 (item 3) asked that the product never write a version the next read refuses; main wrote
    1.0.1000000000. The refusal, its warning (in the product's own words) and the False of update_rule and of
    resolve_conflict are said under Changed (docs/CHANGELOG.md's own criterion: a result for input handled as
    documented moves)"""
    from headrace import team
    from headrace.team import TeamCollaboration
    said = []
    monkeypatch.setattr(team, "write_log", lambda message, level="info", **_: said.append(message))
    from headrace.team import RULES_FILE
    assert TeamCollaboration(str(tmp_path)).create_rule("naming", "naming", {"style": "snake_case"}, author="a")
    data = json.loads((tmp_path / RULES_FILE).read_text(encoding="utf-8"))
    data["naming"]["current_version"] = data["naming"]["versions"][0]["version"] = "1.0.999999999"
    (tmp_path / RULES_FILE).write_text(json.dumps(data), encoding="utf-8")
    assert TeamCollaboration(str(tmp_path)).update_rule("naming", {"style": "camelCase"}, author="b") is False
    warning = said[-1]
    pattern = warning.replace("naming", "<name>").replace("1.0.999999999", "<current>")
    changed = _changelog.subsection("0.1.0", "Changed")
    assert f"`{pattern}`" in changed, pattern
    assert "update_rule" in changed and "resolve_conflict" in changed
