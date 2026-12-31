"""The fallback of a bad value in a gate setting (.headrace/enforcement.json; S0 B-12 and group 5, the decision of the
designer of 2026-11-25): a mistake in a gate setting never loosens the gate. Generated from the rows of the table of
keys whose files column holds enforcement.json (tests/conformance/enforcement_keys.py): for every key, a wrong value
falls back as the decision says and is reported as an error by rules check, the place errors of this file are
reported; an unknown key at any level is ignored and reported as an error; a rule with one wrong key is kept; a write
that violates a blocking rule whose switch is mistyped is still blocked, through the API and the MCP tool; a valid
file gives the output of main.

The categories come from the table: a blocking switch (its blocking_switch column) falls back to blocking; a key with
choices (check_type) leaves the rule out, and the default rules apply when no valid rule is left; the name of a rule
falls back to its position (rule_<n>); a key of the safe_write section falls back to the default, which allows the
fewest writes (no extension added); every other key falls back to its default in the table."""
import json
from pathlib import Path

import pytest

from conformance import enforcement_keys as listed
from conformance.key_samples import NOT_A_CHOICE, bad, good, set_key, unknown_name
from headrace.config_keys import ENFORCEMENT_FILE, RULE_POSITION, SECTION, UNSET

SHOWN = ".headrace/enforcement.json"
# Code whose risk is above 0: a rule with threshold 0 that blocks refuses it
FLAWED = "def BadName():\n    return 1\n"


def _project(root: Path, doc: dict) -> Path:
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(doc), encoding="utf-8")
    return root


def _findings(root: Path, level: str):
    from headrace.cli_rules import lint_rules
    return [f["message"] for f in lint_rules(root) if f["level"] == level]


def _strict(**keys) -> dict:
    """A blocking pre-write rule that refuses any risk above 0, with keys laid over it"""
    return dict({"name": "strict", "check_type": "pre-write", "threshold": 0, "blocking": True}, **keys)


def _doc_with_bad(path: str) -> dict:
    """A file whose one mistake is a wrong value of path, beside the one rule _strict gives (for a key of a rule, in
    it; for a blocking switch, so that the switch has a rule to block with)"""
    doc: dict = {}
    if path.startswith("enforcement.rules[].") or listed.BY_PATH[path].blocking_switch:
        doc = {"enforcement": {"rules": [_strict()]}}
    set_key(doc, path, bad(path))
    return doc


def _layer(root: Path):
    from headrace.enforcement import EnforcementLayer
    return EnforcementLayer(str(root))


def _category(key) -> str:
    if key.blocking_switch:
        return "blocking"
    if key.choices:
        return "skipped"
    if key.default is RULE_POSITION:
        return "position"
    if key.files == (ENFORCEMENT_FILE,):
        return "fewest writes"
    return "default"


DEFAULT_RULES = [("pre_write_check", "pre-write", 60, True), ("post_write_verify", "post-write", 80, False),
                 ("critical_violations", "pre-write", 100, True)]


def _rules(layer):
    return [(r.name, r.check_type, r.threshold, r.blocking) for r in layer.rules]


def _falls_back(root: Path, key) -> bool:
    """Whether the setting of key is at the fallback the decision names for its category"""
    layer, category = _layer(root), _category(key)
    if category == "blocking":
        written = layer.safe_write("src/new_mod.py", FLAWED)
        return written["action"] == "blocked" and layer.enabled is True and all(r.blocking for r in layer.rules)
    if category == "skipped":
        return _rules(layer) == DEFAULT_RULES
    if category == "position":
        return _rules(layer) == [("rule_1", "pre-write", 0, True)]
    if category == "fewest writes":
        return layer._allowed_extensions() == frozenset() and layer.safe_write("notes.md", "# x\n")["success"] is False
    if key.path.startswith("enforcement.rules[]."):
        return len(layer.rules) == 1 and getattr(layer.rules[0], listed.leaf(key.path)) == key.default
    if key.default is listed.DEFAULT_RULES or key.default is SECTION:
        return _rules(layer) == DEFAULT_RULES
    from headrace.config import load_enforcement_config
    value = load_enforcement_config(root / ".headrace" / "enforcement.json")[listed.leaf(key.path)]
    return (UNSET if value == [] else value) == key.default


@pytest.mark.parametrize("path", [key.path for key in listed.ROWS])
def test_a_wrong_value_falls_back_as_decided_and_is_an_error(path, tmp_path):
    root = _project(tmp_path, _doc_with_bad(path))
    name = listed.leaf(path).removesuffix("[]")
    from headrace.config_keys import LOOSENS, row
    if row(path).on_wrong == LOOSENS:  # a refusal (design K1, line A1): the file cannot be loaded, the defaults apply
        assert [m for m in _findings(root, "error") if "would loosen the gate" in m and name in m], \
            _findings(root, "error")
        return
    assert [m for m in _findings(root, "error") if name in m], _findings(root, "warning")
    assert not [m for m in _findings(root, "warning") if name in m and "matches no scanned file" not in m]
    assert _falls_back(root, listed.BY_PATH[path])


@pytest.mark.parametrize("path", [key.path for key in listed.ROWS if key.choices])
def test_a_value_none_of_the_choices_leaves_the_rule_out_and_the_defaults_apply(path, tmp_path):
    doc = {"enforcement": {"rules": [_strict()]}}
    set_key(doc, path, NOT_A_CHOICE)
    root = _project(tmp_path, doc)
    assert [m for m in _findings(root, "error") if f"'{NOT_A_CHOICE}'" in m]
    assert _rules(_layer(root)) == DEFAULT_RULES


def test_a_rule_whose_check_type_cannot_be_used_is_a_refusal_of_the_file(tmp_path):
    """The rule would be left out, so the file could loosen the gate: it cannot be loaded (design K1, line A1), and
    the default rules apply, not the valid rule beside it"""
    root = _project(tmp_path, {"enforcement": {"rules": [_strict(check_type=NOT_A_CHOICE),
                                                         _strict(name="b", threshold=40)]}})
    assert _rules(_layer(root)) == DEFAULT_RULES


# ---------- a rule with one wrong key is kept ----------

@pytest.mark.parametrize("name", [listed.leaf(key.path) for key in listed.ROWS
                                  if key.path.startswith("enforcement.rules[].") and not key.choices])
def test_a_rule_with_one_wrong_key_is_kept(name, tmp_path):
    """Beside a looser valid rule, the strict rule with one wrong key still applies: the write is blocked"""
    root = _project(tmp_path, {"enforcement": {"rules": [_strict(**{name: bad(f"enforcement.rules[].{name}")}),
                                                         _strict(name="loose", threshold=90)]}})
    layer = _layer(root)
    if name == "threshold":  # a wrong threshold could loosen the gate: a refusal, the default rules (design K1, A1)
        assert _rules(layer) == DEFAULT_RULES
        return
    assert len(layer.rules) == 2 and layer.go_ahead_threshold == 0
    assert layer.safe_write("src/new_mod.py", FLAWED)["action"] == "blocked"


@pytest.mark.parametrize("rule, message", [
    ({"name": 5}, "rule 1: name should be a non-empty string, using the name rule_1"),
    ({"name": ""}, "rule 1: name should be a non-empty string, using the name rule_1"),
    ({"name": None}, "rule 1: missing name (non-empty string), using the name rule_1"),
])
def test_a_rule_whose_name_cannot_be_used_is_kept_under_its_position(rule, message, tmp_path):
    entry = {key: value for key, value in _strict(**rule).items() if value is not None}
    root = _project(tmp_path, {"enforcement": {"rules": [entry]}})
    assert _findings(root, "error") == [f"enforcement layer configuration {SHOWN}: {message}"]
    assert _rules(_layer(root)) == [("rule_1", "pre-write", 0, True)]


# ---------- a blocking switch that is mistyped still blocks ----------

@pytest.mark.parametrize("path", [key.path for key in listed.ROWS if key.blocking_switch])
@pytest.mark.parametrize("value", ["no", "false", 0, None, ""])
def test_a_mistyped_blocking_switch_still_blocks_through_the_mcp_tool(path, value, tmp_path):
    from conformance.tool_calls import call
    from headrace import enforcement
    from headrace.guard import Headrace
    doc = {"enforcement": {"rules": [_strict()]}}
    set_key(doc, path, value)
    root = _project(tmp_path, doc)
    saved = enforcement._global_enforcement
    try:
        enforcement._global_enforcement = None
        response, _ = call(Headrace(str(root)), "safe_write", {"file_path": "src/new_mod.py", "content": FLAWED})
    finally:
        enforcement._global_enforcement = saved
    assert json.loads(response["result"]["content"][0]["text"])["action"] == "blocked"
    assert not (root / "src" / "new_mod.py").exists()


# ---------- unknown keys at every level ----------

def _every_key() -> dict:
    doc: dict = {}
    for key in listed.ROWS:
        set_key(doc, key.path, good(key.path))
    for entry in doc["enforcement"]["rules"]:
        for name, value in listed.RULE.items():
            entry.setdefault(name, value)
    return doc


@pytest.mark.parametrize("level", listed.LEVELS)
def test_an_unknown_key_is_ignored_and_an_error_at_every_level(level, tmp_path):
    doc = _every_key()
    set_key(doc, f"{level}.{unknown_name(level)}" if level else unknown_name(level), False)
    root = _project(tmp_path, doc)
    assert [m for m in _findings(root, "error") if f"'{unknown_name(level)}'" in m]
    assert not [m for m in _findings(root, "warning") if f"'{unknown_name(level)}'" in m]
    assert _rules(_layer(root)) == [("name", "pre-write", 50, True)]


def test_an_unknown_key_is_reported_through_the_mcp_path(tmp_path, capsys):
    """enforcement_status's rules_problems carries rules check's error (the designer's answer 11)"""
    from conformance.tool_calls import call
    from headrace import enforcement
    from headrace.guard import Headrace
    doc = _every_key()
    doc["enforcement"]["rules"][0]["zz_rule"] = 1
    root = _project(tmp_path, doc)
    saved = enforcement._global_enforcement
    try:
        enforcement._global_enforcement = None
        response, _ = call(Headrace(str(root)), "enforcement_status", {})
    finally:
        enforcement._global_enforcement = saved
    assert "zz_rule" in json.dumps(response) + capsys.readouterr().err


# ---------- a valid file gives the output of main ----------

def test_a_valid_file_gives_the_output_of_main(tmp_path):
    """Every key with a valid value (main edf61710 gave these lines, this status and these extensions)"""
    from headrace.cli_rules import lint_rules
    root = _project(tmp_path, _every_key())
    assert [(f["level"], f["message"]) for f in lint_rules(root)] == [
        ("info", "no rules file, the built-in default rules apply (headrace init creates one)"),
        ("info", "enforcement configuration: .headrace/enforcement.json"),
        ("info", "enforcement.ignore_patterns 'src/**' names nothing in the project: src is not in the project")]
    layer = _layer(root)
    status = layer.get_status()
    status.pop("project_path")
    assert status == {"enabled": True, "rules_count": 1, "rules": [{"name": "name", "type": "pre-write",
                                                                     "threshold": 50, "blocking": True}],
                      "config_path": ".headrace/enforcement.json"}
    assert layer._allowed_extensions() == frozenset({".md"}) and layer.go_ahead_threshold == 50


def test_the_file_init_writes_gives_the_default_rules(tmp_path):
    from headrace.cli_init import _init_enforcement_text
    root = _project(tmp_path, json.loads(_init_enforcement_text()))
    assert _rules(_layer(root)) == DEFAULT_RULES
    assert not _findings(root, "error") and not [m for m in _findings(root, "warning") if "enforcement" in m]


# ---------- the blocking switches: the column holds them, and the fallback follows the column (review M1, L6) ----------

def test_the_blocking_switches_of_the_table_are_the_decision_s():
    """The decision's blocking switches, so the column can neither lose one nor be empty (then the MCP test above
    would run no case)"""
    from headrace.config_keys import ROWS
    # (and the rules file's own: a second opinion's required, read as true when wrong; tests/test_config_second_opinion.py)
    assert {key.path for key in ROWS if key.blocking_switch} == {"enforcement.rules[].blocking", "enforcement.enabled",
                                                                 "second_opinion.required"}


@pytest.mark.parametrize("path", ["enforcement.rules[].blocking", "enforcement.enabled"])
def test_the_fallback_of_a_blocking_switch_follows_the_column_not_the_default(path, tmp_path, monkeypatch):
    """With the row's default set to false, a wrong value of the switch is still read as blocking, and a write the
    rule refuses is still blocked"""
    from headrace import config_keys
    from headrace.config_enforcement_keys import fallback_of
    monkeypatch.setitem(config_keys._BY_PATH, path, config_keys._BY_PATH[path]._replace(default=False))
    assert config_keys.row(path).default is False and fallback_of(path) is True
    doc = {"enforcement": {"rules": [_strict()]}}
    set_key(doc, path, "no")
    root = _project(tmp_path, doc)
    if path == "enforcement.rules[].blocking":  # the loader writes the blocking value, not the row's default
        from headrace.config import load_enforcement_config
        assert load_enforcement_config(root / ".headrace" / "enforcement.json")["rules"][0].get("blocking") is True
    layer = _layer(root)
    assert layer.enabled is True and all(rule.blocking for rule in layer.rules)
    assert layer.safe_write("src/new_mod.py", FLAWED)["action"] == "blocked"


@pytest.mark.parametrize("entry, problem", [
    ({"check_type": "pre-write"}, "missing name (non-empty string)"),
    ({"name": 5, "check_type": "pre-write"}, "name should be a non-empty string"),
])
def test_rule_problem_names_a_name_that_cannot_be_used(entry, problem):
    """The public rule_problem (docs/API.md) judges a rule as written: a nameless one is not valid there, though the
    loader keeps it under its position"""
    from headrace.config import rule_problem
    assert rule_problem(entry) == problem
