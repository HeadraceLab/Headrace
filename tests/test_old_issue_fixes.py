"""A few old issues, present since the baseline, listed in the 0.1.0 review: failing tests first, then code changes (choosing the smallest change in behavior).

- naming.ignore called fnmatch directly to match names: Python 3.9's fnmatch raises re.error on reversed ranges ([z-a], [a--c]),
  so the naming check reported an internal error; it now shares checkers.base.name_matches with the file-name branch of ignore_patterns, with the
  same verdict as fnmatch from 3.10 on: [z-a]* exempts no name, and [a--c]* equals [c]*. Since 0.1.1 name_matches does not call the interpreter's
  fnmatch at all; separate tests still replace fnmatch with 3.9's erroring behavior and show that naming.ignore and the file-name branch of
  ignore_patterns are unaffected;
- RuleUI.load_config used yaml.safe_load and turned only yaml.YAMLError into RuleConfigError: a nonexistent date in the rules file
  (ValueError), !!int abc (ValueError), !!bool maybe (KeyError) or extremely deep nesting (RecursionError) raised the original exception,
  and update_config, apply_template and reset_config raised along with it. It now reads the same rules.yaml with the same loader as ConfigManager
  (config.RulesYamlLoader: date-like values stay strings), any other exception during parsing becomes RuleConfigError
  (the message includes the exception type name), and these methods return False with the file unchanged. The write-back side is pinned down too: when rules.yaml can be read but, after merging, is nested
  too deeply to be written as YAML, update_config, apply_template and reset_config return False; when the caller passes extremely deeply nested values,
  save_config and update_config return False; when import_config reads JSON nested too deeply (it cannot be written as YAML, or json.load itself
  raises RecursionError), it returns False; in all these cases the file is unchanged;
- check_bytes let a path through when it normalized to the project root itself (forms like x/..); it now returns an error-level
  path violation with risk score 100, just like an empty path; forms like a/../b.py that normalize to a file are unchanged. Entry-point path normalization (normalize_path) normalizes x/.. and
  "." alike to ".", and check_file and check_new_code both reject it as "a directory, not a file"; this is pinned down here as well;
- With extremely deep nesting in enforcement.json, reading safe_write.allow_extensions let json.loads's RecursionError escape from safe_write;
  it is now treated as "cannot be read or malformed": no extensions are added and safe_write reaches a verdict as usual. The two places in config.py that read
  enforcement.json and rules.yaml already caught every exception; they are pinned down here as well.
"""

import fnmatch
import json
import re
import time

import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.config import ConfigManager, load_enforcement_config
from headrace.enforcement import EnforcementLayer
from headrace.rule_ui import RuleConfigError, RuleUI

# json.loads only raises RecursionError on excessive nesting (it does not crash the interpreter), so a moderate depth is enough
JSON_DEPTH = 50000
# PyYAML's composition is pure Python recursion, so a few hundred levels exceed the default recursion limit (1500 levels leave plenty of margin; about 3 seconds on 3.9)
YAML_DEPTH = 1500


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


# ---------- 1. Reversed ranges in naming.ignore ----------

NAMING_CODE = "def aBad():\n    pass\n\n\ndef cBad():\n    pass\n\n\ndef zBad():\n    pass\n"
REVERSE_RANGES = [("[z-a]*", set()), ("[a--c]*", {"cBad"})]


def _flagged(pattern):
    violations = NamingChecker({"ignore": [pattern]}, "python").check(NAMING_CODE, "src/mod.py")
    return {name for name in ("aBad", "cBad", "zBad") if any(name in v.message for v in violations)}


@pytest.mark.parametrize("pattern, exempt", REVERSE_RANGES, ids=["z-a", "a--c"])
def test_naming_ignore_with_reverse_range_follows_fnmatch_of_310(pattern, exempt):
    """The verdict on the current interpreter: on 3.9 this used to raise re.error; from 3.10 on, fnmatch itself gives this verdict"""
    assert _flagged(pattern) == {"aBad", "cBad", "zBad"} - exempt


def _fnmatch_like_39(monkeypatch, patterns):
    """Replace fnmatch.fnmatchcase with 3.9's behavior: these patterns with reversed ranges raise re.error"""
    original = fnmatch.fnmatchcase

    def like_39(name, pat):
        if pat in patterns:
            raise re.error("bad character range")
        return original(name, pat)

    monkeypatch.setattr(fnmatch, "fnmatchcase", like_39)


@pytest.mark.parametrize("pattern, exempt", REVERSE_RANGES, ids=["z-a", "a--c"])
def test_naming_ignore_falls_back_when_fnmatch_raises_like_39(monkeypatch, pattern, exempt):
    """Replace fnmatch.fnmatchcase with 3.9's behavior (reversed ranges raise re.error): name_matches does not call it, so on every version
    the verdict is still the same as fnmatch from 3.10 on, and nothing is raised"""
    _fnmatch_like_39(monkeypatch, ("[z-a]*", "[a--c]*"))
    assert _flagged(pattern) == {"aBad", "cBad", "zBad"} - exempt


@pytest.mark.parametrize("pattern, rel, exempt", [
    ("[z-a]*.py", "pkg/zoo.py", False), ("[a--c]*.py", "pkg/cat.py", True), ("[a--c]*.py", "pkg/bat.py", False),
], ids=["z-a", "a--c-cat", "a--c-bat"])
def test_ignore_patterns_fall_back_when_fnmatch_raises_like_39(project, monkeypatch, pattern, rel, exempt):
    """The file-name branch of ignore_patterns also shares name_matches: when fnmatch errors the way 3.9's does, every version still
    exempts according to fnmatch from 3.10 on, and check_file and check_bytes reach a verdict as usual"""
    (project / ".headrace").mkdir()
    (project / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": [pattern]}}), encoding="utf-8")
    (project / rel).parent.mkdir()
    (project / rel).write_text("x = 1\n", encoding="utf-8")
    _fnmatch_like_39(monkeypatch, ("[z-a]*.py", "[a--c]*.py"))
    guard = Headrace(str(project))
    results = [guard.check_file(rel), guard.check_bytes(rel, b"x = 1\n")]
    assert [("exempted from checks by ignore_patterns" in r.summary) for r in results] == [exempt] * 2, [r.summary for r in results]


def test_naming_ignore_with_many_stars_stays_fast():
    """naming.ignore matches without regular expressions: a pattern with several * against a long name takes under 1 ms
    (the same requirement as for the file-name branch of ignore_patterns; see test_glob_matcher_linear)"""
    checker = NamingChecker({"ignore": ["*a*a*a*a*a*b"]}, "python")
    start = time.perf_counter()
    assert checker._ignored("a" * 120) is False
    assert time.perf_counter() - start < 0.5


# ---------- 2. Parse exceptions in RuleUI.load_config ----------

def _write_rules(project, text):
    rules = project / ".headrace" / "rules.yaml"
    rules.parent.mkdir()
    rules.write_text(text, encoding="utf-8")
    return rules


@pytest.mark.parametrize("text, error_name", [
    ("flag: !!int abc\n", "ValueError"),
    ("flag: !!bool maybe\n", "KeyError"),
    ("a: " + "[" * YAML_DEPTH + "]" * YAML_DEPTH + "\n", "RecursionError"),
], ids=["bad-int", "bad-bool", "too-deep"])
def test_rule_ui_turns_construct_errors_into_rule_config_error(project, text, error_name):
    rules = _write_rules(project, text)
    ui = RuleUI(str(project))
    with pytest.raises(RuleConfigError) as info:
        ui.load_config()
    assert error_name in str(info.value)
    assert ui.update_config({"naming": {"functions": "camelCase"}}) is False
    assert ui.apply_template("relaxed") is False
    assert ui.reset_config() is False
    assert rules.read_text(encoding="utf-8") == text


def test_rule_ui_still_reports_invalid_yaml(project):
    rules = _write_rules(project, "a: [\n")
    ui = RuleUI(str(project))
    with pytest.raises(RuleConfigError, match="is not valid YAML"):
        ui.load_config()
    assert ui.update_config({"naming": {"functions": "camelCase"}}) is False
    assert rules.read_text(encoding="utf-8") == "a: [\n"


def test_rule_ui_reads_date_like_values_as_strings_like_config_manager(project):
    """Date-like values (including nonexistent dates and values tagged !!timestamp) stay strings, matching what ConfigManager reads from the same file"""
    rules = _write_rules(project, "released: 2020-02-28\nbad: 2020-02-30\nat: !!timestamp 2020-02-28\n")
    ui = RuleUI(str(project))
    expected = {"released": "2020-02-28", "bad": "2020-02-30", "at": "2020-02-28"}
    assert ui.load_config() == expected
    assert ConfigManager(project)._load_yaml(str(rules)) == expected
    assert ui.update_config({"naming": {"functions": "camelCase"}}) is True
    assert ui.load_config() == {**expected, "naming": {"functions": "camelCase"}}



# A depth that can be read but not written: PyYAML's output (the representer) uses more stack frames per level than reading does,
# so under the default recursion limit a rules.yaml of roughly 330-490 levels can be read but not written (consistent from 3.9 to 3.13)
SAVE_DEPTH = 400


def test_rule_ui_returns_false_when_rules_yaml_is_too_deep_to_write_back(project):
    """load_config can read it, but writing back after the merge makes yaml.safe_dump raise RecursionError: treated as "cannot be written as YAML",
    so update_config, apply_template and reset_config return False and the file is unchanged"""
    text = "a: " + "[" * SAVE_DEPTH + "]" * SAVE_DEPTH + "\n"
    rules = _write_rules(project, text)
    ui = RuleUI(str(project))
    assert isinstance(ui.load_config(), dict)  # precondition: this depth can be read
    assert ui.update_config({"naming": {"functions": "camelCase"}}) is False
    assert ui.apply_template("relaxed") is False
    assert ui.reset_config() is False
    assert rules.read_text(encoding="utf-8") == text


def test_rule_ui_returns_false_for_values_too_deep_to_write(project):
    """The caller passes extremely deeply nested values directly: save_config and update_config return False and the file is unchanged"""
    deep = []
    for _ in range(5000):
        deep = [deep]
    rules = _write_rules(project, "x: 1\n")
    ui = RuleUI(str(project))
    assert ui.save_config({"x": deep}) is False
    assert ui.update_config({"x": deep}) is False
    assert rules.read_text(encoding="utf-8") == "x: 1\n"


@pytest.mark.parametrize("depth", [600, 50000], ids=["write-too-deep", "read-too-deep"])
def test_rule_ui_import_config_returns_false_for_too_deep_json(project, tmp_path, depth):
    """import_config reads JSON nested too deeply: 600 levels can be read but not written as YAML; at tens of thousands of levels json.load itself raises
    RecursionError (only an exception; it does not crash the interpreter). Both are treated as "cannot be read": it returns False and rules.yaml is unchanged"""
    source = tmp_path / "in.json"
    source.write_text('{"x": ' + "[" * depth + "]" * depth + "}", encoding="utf-8")
    rules = _write_rules(project, "x: 1\n")
    assert RuleUI(str(project)).import_config(str(source)) is False
    assert rules.read_text(encoding="utf-8") == "x: 1\n"


# ---------- 3. check_bytes paths that normalize to the project root ----------

def _path_errors(result):
    return [(v.type, v.severity) for v in result.violations]


@pytest.mark.parametrize("path", ["x/..", "x/../", "./x/..", "x/./..", "x\\..", "a/b/../..", ".", "./", ""])
def test_check_bytes_rejects_the_project_root_like_an_empty_path(project, path):
    result = Headrace(str(project)).check_bytes(path, b"x = 1\n")
    assert _path_errors(result) == [("path", "error")] and result.risk_score == 100, result
    assert result.go_ahead is False


def test_check_bytes_keeps_paths_that_normalize_to_a_file(project):
    result = Headrace(str(project)).check_bytes("a/../b.py", b"x = 1\n")
    assert result.file == "b.py" and not any(v.type == "path" for v in result.violations), result


@pytest.mark.parametrize("path", ["x/..", "x/../", "a/b/../.."])
def test_entry_points_reject_the_project_root(project, path):
    """Entry-point path normalization turns these forms into "." (the same as "." itself), and check_file and check_new_code both reject them as directories"""
    guard = Headrace(str(project))
    assert guard.normalize_path(path) == (".", None)
    checked = guard.check_file(path)
    assert checked.go_ahead is False and checked.risk_score == 100, checked
    new = guard.check_new_code(path, "x = 1\n")
    assert new.go_ahead is False and ("path", "error") in _path_errors(new), new


# ---------- 4. Extremely deep nesting in enforcement.json ----------

def _deep_json():
    return "[" * JSON_DEPTH + "]" * JSON_DEPTH


def test_safe_write_gives_a_verdict_when_enforcement_json_is_too_deep(project):
    path = project / ".headrace" / "enforcement.json"
    path.parent.mkdir()
    path.write_text(_deep_json(), encoding="utf-8")
    outcome = EnforcementLayer(str(project)).safe_write("notes.md", "# notes\n")
    assert outcome["success"] is False and outcome["action"] == "rejected", outcome
    assert "only code files can be written" in outcome["error"]
    assert not (project / "notes.md").exists()


def test_enforcement_config_uses_defaults_when_enforcement_json_is_too_deep(project):
    path = project / ".headrace" / "enforcement.json"
    path.parent.mkdir()
    path.write_text(_deep_json(), encoding="utf-8")
    assert load_enforcement_config(path) == {"rules": [], "enabled": True, "ignore_patterns": []}


def test_rules_yaml_too_deep_falls_back_to_defaults(project):
    rules = _write_rules(project, "enforcement: " + "[" * YAML_DEPTH + "]" * YAML_DEPTH + "\n")
    assert load_enforcement_config(rules) == {"rules": [], "enabled": True, "ignore_patterns": []}
    manager = ConfigManager(project)
    assert manager.config == manager._default_config() and manager.loaded_from is None
