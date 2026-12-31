"""The keys of .headrace/enforcement.json in the table of keys (brief cfg of 2026-11-23, items 1 to 5): the twelve keys
with their kind, default, validation and section of CONFIG.md; a rule with one wrong key falls back for that key; a
check_type that is none of the choices leaves the rule out, and a file with no usable rule gets the default rules;
unknown keys are reported at every level; a wrong safe_write is reported. The principle: a setting that cannot be used
never stops a check and never changes more than itself; rules check names the key, the file and what applies."""
import json
from pathlib import Path

import pytest

from headrace import config_keys
from headrace.config_keys import ENFORCEMENT_FILE, RULES_FILE, REQUIRED, RULE_POSITION, SECTION, UNSET, children, row

SHOWN = ".headrace/enforcement.json"
LEAD = f"enforcement layer configuration {SHOWN}: "
ENFORCEMENT_KEYS = (
    "enforcement", "enforcement.rules", "enforcement.rules[].name", "enforcement.rules[].check_type",
    "enforcement.rules[].description", "enforcement.rules[].threshold", "enforcement.rules[].blocking",
    "enforcement.rules[].auto_fix", "enforcement.enabled", "enforcement.ignore_patterns", "safe_write",
    "safe_write.allow_extensions")


def _project(root: Path, doc, rules_yaml: str = None) -> Path:
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    if doc is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(doc), encoding="utf-8")
    if rules_yaml is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules_yaml, encoding="utf-8")
    return root


def _rules(*entries) -> dict:
    return {"enforcement": {"rules": list(entries)}}


def _findings(root: Path, level: str):
    from headrace.cli_rules import lint_rules
    return [f["message"] for f in lint_rules(root) if f["level"] == level]


def _in_effect(root: Path):
    from headrace.enforcement import EnforcementLayer
    return [(r.name, r.check_type, r.description, r.threshold, r.blocking, r.auto_fix)
            for r in EnforcementLayer(str(root)).rules]


DEFAULTS_IN_EFFECT = [("pre_write_check", "pre-write", "check code quality before writing", 60, True, False),
                      ("post_write_verify", "post-write", "verify code quality after writing", 80, False, False),
                      ("critical_violations", "pre-write", "block high-risk code", 100, True, False)]


# ---------- item 1: the twelve keys in the table ----------

def test_the_table_holds_the_twelve_keys_of_enforcement_json():
    assert tuple(key.path for key in config_keys.ROWS if ENFORCEMENT_FILE in key.files) == ENFORCEMENT_KEYS


def test_safe_write_is_a_key_of_enforcement_json_alone_and_the_rules_file_keeps_its_keys():
    assert children("", ENFORCEMENT_FILE) == ("enforcement", "safe_write")
    assert "safe_write" not in children("") and "safe_write" not in children("", RULES_FILE)
    assert row("safe_write").files == (ENFORCEMENT_FILE,)
    assert row("enforcement.rules[].threshold").files == (RULES_FILE, ENFORCEMENT_FILE)
    assert row("naming.files").files == (RULES_FILE,)


def test_the_rows_of_a_rule_and_of_safe_write():
    assert children("enforcement.rules[]") == ("name", "check_type", "description", "threshold", "blocking",
                                               "auto_fix")
    assert children("safe_write", ENFORCEMENT_FILE) == ("allow_extensions",)
    found = {path: (row(path).kind, row(path).default) for path in ENFORCEMENT_KEYS if "[]" in path or "safe" in path}
    assert found == {
        "enforcement.rules[].name": ("text", RULE_POSITION), "enforcement.rules[].check_type": ("check type", REQUIRED),
        "enforcement.rules[].description": ("string", ""), "enforcement.rules[].threshold": ("threshold", 60),
        "enforcement.rules[].blocking": ("bool", True), "enforcement.rules[].auto_fix": ("bool", False),
        "safe_write": ("mapping", SECTION), "safe_write.allow_extensions": ("extensions", UNSET)}
    assert row("enforcement.rules[].check_type").choices == ("pre-write", "post-write")
    assert row("enforcement.rules").default is config_keys.DEFAULT_ENFORCEMENT_RULES
    assert row("safe_write.allow_extensions").doc == (
        "Additional extensions `safe_write` can write (`safe_write.allow_extensions`)")
    assert row("safe_write").loader == "safe_write" and row("enforcement.rules[].name").loader == "enforcement"


def test_the_loader_and_rules_check_read_the_keys_from_the_table():
    from headrace import cli_rules, config_enforcement_keys
    assert cli_rules.ENFORCEMENT_TOP_LEVEL_KEYS == children("", ENFORCEMENT_FILE)
    assert config_enforcement_keys.RULE_KEYS == children("enforcement.rules[]")
    assert config_enforcement_keys.CHECK_TYPES == row("enforcement.rules[].check_type").choices
    assert set(config_enforcement_keys.VALIDATORS) >= {row(f"enforcement.rules[].{name}").kind
                                                       for name in config_enforcement_keys.RULE_KEYS}


def test_a_rule_with_only_its_required_keys_takes_the_table_s_defaults(tmp_path):
    root = _project(tmp_path, _rules({"name": "strict", "check_type": "pre-write"}))
    assert _in_effect(root) == [("strict", "pre-write", "", 60, True, False)]


# ---------- item 2: one wrong key falls back for that key ----------

@pytest.mark.parametrize("key, bad, words, default", [
    ("description", 3, "should be a string", "(empty)"),
    ("threshold", -1, "should be a number not less than 0", "60"),
    ("blocking", "yes", "should be true or false", "true"),
    ("auto_fix", "yes", "should be true or false", "false"),
])
def test_a_wrong_key_of_a_rule_takes_its_default_and_the_rest_of_the_rule_applies(tmp_path, key, bad, words,
                                                                                    default):
    rule = {"name": "strict", "check_type": "pre-write", "description": "mine", "threshold": 30, "blocking": False,
            "auto_fix": True, key: bad}
    root = _project(tmp_path, _rules(rule))
    if key == "threshold":  # a wrong threshold could loosen the gate: a refusal (design K1, line A1)
        assert _in_effect(root) == DEFAULTS_IN_EFFECT
        assert len(_findings(root, "error")) == 1 and "(enforcement.rules[1].threshold at line " in \
            _findings(root, "error")[0]
        return
    expected = dict(rule, **{key: row(f"enforcement.rules[].{key}").default})
    assert _in_effect(root) == [(expected["name"], expected["check_type"], expected["description"],
                                 expected["threshold"], expected["blocking"], expected["auto_fix"])]
    assert _findings(root, "error") == [f"{LEAD}rule 1 'strict': {key} {words}, using the default {default}"]


def test_the_go_ahead_threshold_reads_the_rule_with_its_default(tmp_path):
    from headrace.config import ConfigManager
    root = _project(tmp_path, _rules({"name": "a", "check_type": "pre-write", "threshold": 20, "blocking": "no"}))
    assert ConfigManager(str(root)).get_go_ahead_threshold() == 20  # blocking takes its default, true


def test_a_rule_without_a_name_is_kept_under_its_position_and_the_others_apply(tmp_path):
    """The decision of 2026-11-25: a rule with one wrong key is kept, never skipped whole"""
    root = _project(tmp_path, _rules({"check_type": "pre-write"}, {"name": "b", "check_type": "post-write"}))
    assert _in_effect(root) == [("rule_1", "pre-write", "", 60, True, False), ("b", "post-write", "", 60, True, False)]
    assert _findings(root, "error") == [f"{LEAD}rule 1: missing name (non-empty string), using the name rule_1"]


# ---------- item 3: a check_type that is none of the choices ----------

def test_a_check_type_that_is_no_choice_is_an_error_and_the_rule_is_left_out(tmp_path):
    root = _project(tmp_path, _rules({"name": "strict", "check_type": "prewrite", "threshold": 0},
                                     {"name": "b", "check_type": "pre-write", "threshold": 40}))
    # the rule would be left out: a refusal of the file (design K1, line A1), the default rules apply
    assert _in_effect(root) == DEFAULTS_IN_EFFECT
    found = _findings(root, "error")
    assert len(found) == 1 and "(enforcement.rules[1].check_type at line " in found[0] and \
        "check_type 'prewrite' is none of pre-write, post-write" in found[0], found


def test_a_file_whose_only_rule_is_unusable_is_a_refusal(tmp_path):
    from headrace.config import ConfigManager
    from headrace.enforcement import EnforcementLayer
    root = _project(tmp_path, _rules({"name": "strict", "check_type": "prewrite", "threshold": 0}))
    assert _in_effect(root) == DEFAULTS_IN_EFFECT
    found = _findings(root, "error")  # one refusal (design K1, line A1); no second line of the defaults
    assert len(found) == 1 and "(enforcement.rules[1].check_type at line " in found[0], found
    assert ConfigManager(str(root)).get_go_ahead_threshold() == 60
    written = EnforcementLayer(str(root)).safe_write("new.py", "VALUE = 2\n")
    assert written["success"] is False  # the file cannot be loaded: no write passes until it is repaired


def test_an_empty_list_of_rules_says_nothing(tmp_path):
    root = _project(tmp_path, _rules())
    assert _in_effect(root) == DEFAULTS_IN_EFFECT and _findings(root, "error") == []


def test_rules_check_exits_1_on_a_check_type_that_is_no_choice(tmp_path, capsys):
    from headrace.cli_rules import rules_check
    root = _project(tmp_path, _rules({"name": "strict", "check_type": "prewrite"}))
    assert rules_check(root) == 1
    assert "(enforcement.rules[1].check_type at line " in capsys.readouterr().out  # a refusal (design K1, line A1)


# ---------- item 5: a wrong safe_write ----------

@pytest.mark.parametrize("doc, message", [
    ({"safe_write": 5}, "safe_write should be a mapping, adding no extensions"),
    ({"safe_write": {"allow_extensions": ".md"}},
     "safe_write.allow_extensions should be a list of extensions, adding no extensions"),
    ({"safe_write": {"allow_extensions": [".md", ".tar.gz", 5, ""]}},
     "invalid safe_write.allow_extensions items ignored: '.tar.gz', 5, ''"),
])
def test_a_wrong_safe_write_is_an_error_naming_what_applies(tmp_path, doc, message):
    assert _findings(_project(tmp_path, doc), "error") == [LEAD + message]


@pytest.mark.parametrize("doc", [{"safe_write": None}, {"safe_write": {"allow_extensions": None}},
                                 {"safe_write": {}}, {"safe_write": {"allow_extensions": ["md", ".YAML"]}}])
def test_a_usable_or_empty_safe_write_says_nothing(tmp_path, doc):
    assert _findings(_project(tmp_path, doc), "error") == []


@pytest.mark.parametrize("value", [5, ".md", None, [], [".md"], ["md", ".tar.gz", 5, "", ".", "a/b", " .Yml "],
                                   {"x": 1}])
def test_the_shared_reading_of_allow_extensions_is_the_write_policy_s(tmp_path, value):
    from headrace.config_enforcement_keys import load_safe_write
    from headrace.enforcement import EnforcementLayer
    root = _project(tmp_path, {"safe_write": {"allow_extensions": value}})
    assert load_safe_write(root / ".headrace" / "enforcement.json") == EnforcementLayer(str(root))._allowed_extensions()


# ---------- review of cfg: one reading of a rule for raw entries and for a file; the words of a wrong kind ----------

UNUSABLE = [("name", value) for value in ("", 5, ["strict"], {})] + [
    ("check_type", value) for value in (5, ["pre-write"], "prewrite", "")] + [
    ("description", value) for value in (3, None, [])] + [
    ("threshold", value) for value in (-1, "60", None, True, [])] + [
    ("blocking", value) for value in ("no", "false", 0, 1, None, "", ["true"])] + [
    ("auto_fix", value) for value in ("yes", None, 1, [], "")]


@pytest.mark.parametrize("key, value", UNUSABLE, ids=repr)
def test_raw_entries_and_a_file_give_one_go_ahead_threshold(tmp_path, key, value):
    """Finding 6: go_ahead_threshold_of on raw entries reads a rule as the loader does"""
    from headrace.config import ConfigManager, go_ahead_threshold_of
    from headrace.enforcement import EnforcementLayer
    rule = {"name": "soft", "check_type": "pre-write", "threshold": 20, "blocking": True, key: value}
    root = _project(tmp_path, _rules(rule))
    found = (go_ahead_threshold_of([rule]), ConfigManager(str(root)).get_go_ahead_threshold(),
             EnforcementLayer(str(root)).go_ahead_threshold)
    assert len(set(found)) == 1, found


@pytest.mark.parametrize("rule, problem", [
    ({"name": 5, "check_type": "pre-write"}, "rule 1: name should be a non-empty string, using the name rule_1"),
    ({"check_type": "pre-write"}, "rule 1: missing name (non-empty string), using the name rule_1"),
    ({"name": "strict", "check_type": 5},
     "rule 1 'strict' is invalid (check_type should be pre-write or post-write), skipped"),
    ({"name": "strict"}, "rule 1 'strict' is invalid (missing check_type (string)), skipped"),
])
def test_a_present_value_of_the_wrong_kind_is_not_called_missing(tmp_path, rule, problem):
    """Finding 5: missing is said of an absent key; a present value of the wrong kind is told the kind it should be"""
    found = _findings(_project(tmp_path, _rules(rule)), "error")[0]
    if "is invalid (" in problem:  # a rule left out: a refusal whose reason keeps the words (design K1, line A1)
        assert problem.split(" is invalid (")[1].removesuffix("), skipped") in found, found
    else:
        assert found == f"{LEAD}{problem}"


def _section_8(title: str) -> str:
    import re
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index(f"### {title}\n")
    return text[start:start + re.search(r"\n#+ ", text[start + 4:]).start() + 4]


def test_the_pass_threshold_section_runs_as_written(tmp_path):
    """Review of cfg, finding 1: CONFIG.md section 8, "Pass threshold", with its example run: a rule whose blocking is
    of the wrong kind is blocking, the error names the default, and the pass threshold of every entry point is 20"""
    import re
    from headrace.config import ConfigManager
    from headrace.enforcement import EnforcementLayer
    from headrace.guard import Headrace
    from headrace.mcp_server import server_instructions
    section = _section_8("Pass threshold")
    example = json.loads(re.search(r"the only rule `(\{.*?\})` is blocking", section).group(1))
    message = re.search(r"`headrace rules check` reports `(.*?)`", section).group(1)
    stated = int(re.search(r"the pass threshold of every entry point is (\d+)", section).group(1))
    assert "a `blocking` that is omitted or of the wrong kind is `true`" in section
    root = _project(tmp_path, _rules(example))
    assert _findings(root, "error") == [LEAD + message]
    assert stated == ConfigManager(str(root)).get_go_ahead_threshold() == EnforcementLayer(str(root)).go_ahead_threshold
    guard = Headrace(str(root))
    assert guard.go_ahead_threshold == stated
    assert f"its risk score is below {stated}." in server_instructions(guard)
    long = "".join(f"def f{n}():\n" + "".join(f"    v{i} = {i}\n" for i in range(80)) + "    return 1\n\n\n"
                   for n in range(2))
    result = guard.check_new_code("src/new.py", long)
    assert result.risk_score == 25 and result.go_ahead is False  # passes below 60 with the default rules
