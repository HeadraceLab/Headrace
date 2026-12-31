"""Places where the code did not match the documentation, found in the 0.1.0 review of the docs: failing tests first, then code changes (choosing the smallest change in behavior).

- When enforcement.json had a UTF-8 BOM, safe_write.allow_extensions was silently dropped, while the enforcement rules in the same file were read as usual;
  allow_extensions now accepts a BOM like every other field;
- With no rules configured, EnforcementLayer.rules was the class attribute DEFAULT_RULES itself, so modifying one instance's rules in place affected
  instances created later in the same process; each instance now gets its own copy, and the class attribute and other instances are unaffected;
- When TeamCollaboration was read-only (load_error set), every write operation returned False except export_rules, which still wrote the target file and returned True
  (with a broken rules file, it overwrote a previously good export with empty rules); export_rules now returns False too and neither creates nor rewrites the target file;
- When enforcement.rules was not a list (for example, a mapping), it was treated as absent and the default rules were used, without a warning; it still falls back,
  and now also logs a warning; when rules is null or omitted there is still no warning;
- A date-like value in the rules file (for example a nonexistent date under some other key, released: 2020-02-30) raised ValueError during YAML construction,
  was filed under "rules file cannot be read", and the whole file fell back to the default rules; scalars in the rules file are now not constructed as date/time objects (they stay strings),
  an error still raised during construction is reported as "cannot be parsed", and only an error reading the file itself is reported as "cannot be read";
- When the enforcement layer configuration could not be read or was malformed, the same warning was printed two or three times in one check (the go-ahead threshold, exempt files and the enforcement layer each read the configuration);
  now, within one checking instance (one Headrace; or one enforcement layer together with the Headrace it creates) each warning is logged only once, and an error after the file changes
  is reported as usual; another instance warns as usual (see test_review5_r5_tail_config: both the go-ahead threshold and the enforcement layer must warn).

Rework after the 2026-10-30 review (again with failing tests first):
- Constructing values from the rules file raises more than ValueError: !!bool maybe and !!bool raise KeyError, !!int '' and !!float '' raise IndexError,
  and an untagged long sexagesimal float raises OverflowError; these used to propagate, so Headrace construction, check, pre-commit and the MCP server all failed;
  now any exception during parsing is treated as "rules file cannot be parsed" (the reason includes the exception type name), and the whole file falls back to the default rules;
- The enforcement layer configuration likewise separates reading from parsing: JSON and YAML syntax errors and construction errors are reported as "enforcement layer configuration cannot be parsed", and only errors reading the file itself
  (unreadable, over the size limit, not a regular file, not UTF-8) are reported as "cannot be read";
- safe_write.allow_extensions uses the same reading path as the main read (read_config_text): when enforcement.json contains non-UTF-8 bytes,
  the main read warns and refuses the file, and allow_extensions no longer opens up extensions through lenient decoding;
- Stronger tests for warning deduplication: in the same enforcement layer, a change in content with the same file size (mtime moved forward) warns again as usual; rules written as {}, "", false
  and similar falsy values warn too.
"""
import copy
import json
import logging
import os
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.config import ConfigManager, load_enforcement_config
from headrace.enforcement import EnforcementLayer, EnforcementRule
from headrace.team import TeamCollaboration

BOM = b"\xef\xbb\xbf"


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def warnings_with(caplog, fragment):
    """Warnings logged by headrace in caplog that contain fragment"""
    return [r.getMessage() for r in caplog.records
            if r.name == "headrace" and r.levelno >= logging.WARNING and fragment in r.getMessage()]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml")
    return root


def default_rule_names():
    return [rule.name for rule in EnforcementLayer.DEFAULT_RULES]


# ---------- 1. safe_write.allow_extensions when enforcement.json has a BOM ----------

@pytest.mark.parametrize("bom", [False, True], ids=["plain", "bom"])
def test_allow_extensions_accepts_bom(project, bom):
    path = project / ".headrace" / "enforcement.json"
    path.parent.mkdir()
    path.write_bytes((BOM if bom else b"") + json.dumps({"safe_write": {"allow_extensions": [".md"]}}).encode("utf-8"))
    outcome = EnforcementLayer(str(project)).safe_write("README.md", "# notes\n")
    assert outcome["success"] is True and outcome["action"] == "written", outcome
    assert (project / "README.md").read_text(encoding="utf-8") == "# notes\n"


def test_allow_extensions_ignores_a_file_that_is_not_utf8(project):
    """With non-UTF-8 bytes, the main read warns and refuses the file (default rules are used, no files are exempt), and allow_extensions is not trusted either: .md is not opened up
    (it used to be opened up through lenient decoding)"""
    path = project / ".headrace" / "enforcement.json"
    path.parent.mkdir()
    path.write_bytes(b'{"note": "\xff", "safe_write": {"allow_extensions": [".md"]}}')
    outcome = EnforcementLayer(str(project)).safe_write("README.md", "# notes\n")
    assert outcome["success"] is False and outcome["action"] == "rejected", outcome
    assert "only code files can be written" in outcome["message"], outcome
    assert not (project / "README.md").exists()


# ---------- 2. Default enforcement rules: one copy per instance ----------

def _rule_values(rules):
    return [(r.name, r.description, r.check_type, r.threshold, r.blocking, r.auto_fix) for r in rules]


def test_default_rules_are_copied_per_instance(project, monkeypatch):
    # Before the fix, in-place changes modified the class attribute: swap in a copy first; monkeypatch restores it at the end so other tests are unaffected
    monkeypatch.setattr(EnforcementLayer, "DEFAULT_RULES", copy.deepcopy(EnforcementLayer.DEFAULT_RULES))
    expected = _rule_values(EnforcementLayer.DEFAULT_RULES)
    first = EnforcementLayer(str(project))
    other = EnforcementLayer(str(project))
    assert _rule_values(first.rules) == expected

    first.rules[0].threshold = 1
    first.rules.append(EnforcementRule(name="extra", description="", check_type="pre-write", threshold=0))

    assert _rule_values(EnforcementLayer.DEFAULT_RULES) == expected
    assert _rule_values(other.rules) == expected
    later = EnforcementLayer(str(project))
    assert _rule_values(later.rules) == expected
    assert later.go_ahead_threshold == 60


# ---------- 3. No export when team rules are read-only ----------

@pytest.fixture
def team_root(tmp_path):
    root = tmp_path / "team"
    root.mkdir()
    assert TeamCollaboration(str(root)).create_rule("naming", "d", {"functions": "snake_case"}, author="a")
    return root


@pytest.mark.parametrize("broken", ["team_rules.json", "rule_history.json"])
def test_read_only_team_does_not_export(team_root, tmp_path, broken):
    (team_root / ".headrace" / broken).write_text("{broken", encoding="utf-8")
    team = TeamCollaboration(str(team_root))
    assert team.load_error
    fresh = tmp_path / "fresh-export.json"
    assert team.export_rules(str(fresh)) is False
    assert not fresh.exists()
    earlier = tmp_path / "earlier-export.json"
    earlier.write_text('{"rules": {"naming": {}}}', encoding="utf-8")
    assert team.export_rules(str(earlier)) is False
    assert earlier.read_text(encoding="utf-8") == '{"rules": {"naming": {}}}'


# ---------- 4. enforcement.rules is not a list ----------

NOT_A_LIST = {
    "mapping": {"name": "solo", "check_type": "pre-write", "threshold": 20},
    # Falsy values are not lists either: the check must not look only at truthiness
    "empty_mapping": {},
    "empty_string": "",
    "false": False,
}


def _enforcement_text(source, section):
    data = {"enforcement": section}
    return json.dumps(data) if source == "enforcement.json" else yaml.safe_dump(data)


@pytest.mark.parametrize("source", ["enforcement.json", "rules.yaml"])
@pytest.mark.parametrize("value", sorted(NOT_A_LIST))
def test_rules_that_are_not_a_list_warn_and_fall_back(project, caplog, source, value):
    path = project / ".headrace" / source
    write(path, _enforcement_text(source, {"rules": NOT_A_LIST[value]}))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        settings = load_enforcement_config(path)
    assert settings["rules"] == []
    # a refusal (design K1, line A1): the default rules apply, and the file's one warning says why
    assert len(warnings_with(caplog, f"would loosen the gate, using the default rules and exempting no files: {source} "
                                     "(enforcement.rules at line ")) == 1, caplog.text
    assert [rule.name for rule in EnforcementLayer(str(project)).rules] == default_rule_names()
    assert ConfigManager(project).get_go_ahead_threshold() == 60


# With rules omitted, the section has enabled instead: an empty mapping makes the read return early, before the type check on rules
@pytest.mark.parametrize("section", [{"rules": None}, {"enabled": True}, {"rules": []}],
                         ids=["null", "omitted", "empty_list"])
def test_rules_null_or_omitted_do_not_warn(project, caplog, section):
    write(project / ".headrace" / "enforcement.json", json.dumps({"enforcement": section}))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layer = EnforcementLayer(str(project))
        threshold = ConfigManager(project).get_go_ahead_threshold()
    assert [rule.name for rule in layer.rules] == default_rule_names()
    assert threshold == 60
    assert not warnings_with(caplog, "enforcement layer configuration"), caplog.text


# ---------- 5a. Date-like values in the rules file stay strings ----------

DATE_LIKE = {
    "invalid_date": ("2020-02-30", "2020-02-30"),           # nonexistent date: used to raise ValueError during construction, so the whole file fell back
    "date": ("2020-01-01", "2020-01-01"),                   # used to be constructed as datetime.date
    "datetime": ("2020-01-01 10:00:00", "2020-01-01 10:00:00"),  # used to be constructed as datetime.datetime
    "explicit_tag": ("!!timestamp 2020-02-30", "2020-02-30"),    # an explicit !!timestamp also stays a string
}


@pytest.mark.parametrize("case", sorted(DATE_LIKE))
def test_date_like_values_stay_strings(project, caplog, case):
    value, kept = DATE_LIKE[case]
    path = project / ".headrace" / "rules.yaml"
    write(path, f"released: {value}\nsize:\n  max_file_lines: 123\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(project)
        config = manager.config
    assert manager.loaded_from == str(path)
    assert isinstance(config["released"], str) and config["released"] == kept, config["released"]
    assert config["size"]["max_file_lines"] == 123
    assert not warnings_with(caplog, "rules file"), caplog.text


def test_date_like_value_does_not_reset_the_enforcement_section(project, caplog):
    write(project / ".headrace" / "rules.yaml",
          "released: 2020-02-30\nenforcement:\n  enabled: false\n  ignore_patterns: [gen_*.py]\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layer = EnforcementLayer(str(project))
        patterns = ConfigManager(project).get_ignore_patterns()
    assert layer.enabled is False
    assert patterns == ["gen_*.py"]
    assert not warnings_with(caplog, "enforcement layer configuration"), caplog.text


# ---------- 5b. Rules file: separate warnings for cannot parse and cannot read ----------

def test_value_error_while_constructing_yaml_is_a_parse_failure(project, caplog):
    write(project / ".headrace" / "rules.yaml", "size:\n  max_file_lines: !!int abc\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(project)
        config = manager.config
    assert manager.loaded_from is None
    assert config["size"] == ConfigManager.DEFAULT_CONFIG["size"]
    assert len(warnings_with(caplog, "rules file cannot be parsed, using the default rules")) == 1, caplog.text
    assert not warnings_with(caplog, "rules file cannot be read"), caplog.text


# Constructing values raises more than ValueError (PyYAML's constructor): KeyError for an unrecognized !!bool value, IndexError for an empty !!int or !!float value,
# and OverflowError for an untagged sexagesimal float with too many segments (175 segments: the power of 60 exceeds the float range; 174 segments are fine)
CONSTRUCT_ERRORS = {
    "bool_maybe": ("x: !!bool maybe", "KeyError"),
    "bool_empty": ("x: !!bool", "KeyError"),
    "int_empty": ("x: !!int ''", "IndexError"),
    "float_empty": ("x: !!float ''", "IndexError"),
    "sexagesimal": ("x: 1" + ":0" * 174 + ".5", "OverflowError"),
}


@pytest.mark.parametrize("case", sorted(CONSTRUCT_ERRORS))
def test_any_error_while_constructing_yaml_is_a_parse_failure(project, caplog, case):
    """No exception; the whole file falls back to the built-in default rules (even the valid size in the same file is not used), with exactly one "cannot be parsed" whose reason includes the exception type name"""
    line, error_name = CONSTRUCT_ERRORS[case]
    write(project / ".headrace" / "rules.yaml", f"{line}\nsize:\n  max_file_lines: 123\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(project)
        config = manager.config
    assert manager.loaded_from is None
    assert config == ConfigManager.DEFAULT_CONFIG
    parsed = warnings_with(caplog, "rules file cannot be parsed, using the default rules")
    assert len(parsed) == 1 and f" ({error_name}: " in parsed[0], caplog.text
    assert not warnings_with(caplog, "rules file cannot be read"), caplog.text


def test_construction_error_does_not_stop_the_command_line_check(project, monkeypatch, capsys):
    """The CLI check proceeds as usual (it used to report "internal error (KeyError)" with exit code 2; pre-commit and the MCP server failed the same way)"""
    write(project / ".headrace" / "rules.yaml", "x: !!bool maybe\n")
    write(project / "a.py", "x = 1\n")
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "a.py"])
    code = cli.main()
    err = capsys.readouterr().err
    assert "internal error" not in err, err
    assert code in (cli.EXIT_OK, cli.EXIT_FAILED)


def test_undecodable_rules_file_is_still_unreadable(project, caplog):
    path = project / ".headrace" / "rules.yaml"
    path.parent.mkdir()
    path.write_bytes(b"size:\n  max_file_lines: \xff\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(project)
        manager.config
    assert manager.loaded_from is None
    assert len(warnings_with(caplog, "rules file cannot be read, using the default rules")) == 1, caplog.text
    assert not warnings_with(caplog, "rules file cannot be parsed"), caplog.text


# ---------- 5c. Enforcement layer configuration: separate warnings for cannot parse and cannot read as well ----------

ENFORCEMENT_PARSE_ERRORS = {
    "json_syntax": ("enforcement.json", "{broken"),
    "yaml_syntax": ("rules.yaml", "enforcement: [unclosed\n"),
    "yaml_value_error": ("rules.yaml", "enforcement:\n  enabled: !!int abc\n"),
    "yaml_key_error": ("rules.yaml", "enforcement:\n  enabled: !!bool maybe\n"),
}
DEFAULT_SETTINGS = {"rules": [], "enabled": True, "ignore_patterns": []}


@pytest.mark.parametrize("case", sorted(ENFORCEMENT_PARSE_ERRORS))
def test_enforcement_config_that_cannot_be_parsed_says_so(project, caplog, case):
    name, text = ENFORCEMENT_PARSE_ERRORS[case]
    path = project / ".headrace" / name
    write(path, text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        settings = load_enforcement_config(path)
    assert settings == DEFAULT_SETTINGS
    parsed = warnings_with(caplog, f"enforcement layer configuration cannot be parsed, using the default rules and exempting no files: {name} (")
    assert len(parsed) == 1, caplog.text
    assert not warnings_with(caplog, "enforcement layer configuration cannot be read"), caplog.text


@pytest.mark.parametrize("case", ["not_utf8", "too_large", "directory"])
def test_enforcement_config_that_cannot_be_read_still_says_unreadable(project, caplog, case):
    path = project / ".headrace" / "enforcement.json"
    if case == "directory":
        path.mkdir(parents=True)
    else:
        path.parent.mkdir(parents=True)
        path.write_bytes(b'{"enforcement": {"note": "\xff"}}' if case == "not_utf8" else b" " * (1024 * 1024 + 1))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        settings = load_enforcement_config(path)
    assert settings == DEFAULT_SETTINGS
    unreadable = warnings_with(caplog, "enforcement layer configuration cannot be read, using the default rules and exempting no files: enforcement.json (")
    assert len(unreadable) == 1, caplog.text
    assert not warnings_with(caplog, "enforcement layer configuration cannot be parsed"), caplog.text


def test_one_broken_rules_yaml_gives_matching_warnings(project, caplog):
    """The same broken rules.yaml (the rules file, which is also a source of enforcement layer configuration): both warnings say "cannot be parsed" with the reason worded the same way
    (the enforcement layer side used to say "cannot be read")"""
    write(project / ".headrace" / "rules.yaml", "size:\n  max_file_lines: !!int abc\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(project))
    rules = warnings_with(caplog, "rules file cannot be parsed")
    enforcement = warnings_with(caplog, "enforcement layer configuration cannot be parsed")
    assert len(rules) == 1 and len(enforcement) == 1, caplog.text
    assert rules[0].rsplit(" (", 1)[1] == enforcement[0].rsplit(" (", 1)[1], (rules, enforcement)
    assert not warnings_with(caplog, "cannot be read"), caplog.text


# ---------- 5d. Enforcement layer configuration warnings: logged once per instance, again as usual after the file changes ----------

BROKEN_ENFORCEMENT = {
    "syntax": ("{broken", "enforcement layer configuration cannot be parsed"),
    "top_level": ("[1, 2]", "enforcement layer configuration enforcement.json: top level should be a mapping"),
    # a refusal (design K1, line A1)
    "section": ('{"enforcement": 5}', "enforcement.json (enforcement at line 1 is 5; "),
}


@pytest.mark.parametrize("kind", sorted(BROKEN_ENFORCEMENT))
def test_broken_enforcement_config_warns_once_per_check_file(project, caplog, kind):
    text, fragment = BROKEN_ENFORCEMENT[kind]
    write(project / ".headrace" / "enforcement.json", text)
    write(project / "a.py", "x = 1\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(project)).check_file("a.py")
    assert len(warnings_with(caplog, fragment)) == 1, caplog.text


@pytest.mark.parametrize("kind", sorted(BROKEN_ENFORCEMENT))
def test_broken_enforcement_config_warns_once_per_write_check(project, caplog, kind):
    text, fragment = BROKEN_ENFORCEMENT[kind]
    write(project / ".headrace" / "enforcement.json", text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        EnforcementLayer(str(project)).check_before_write("b.py", "y = 2\n")
    assert len(warnings_with(caplog, fragment)) == 1, caplog.text


def test_each_format_problem_warns_once_per_write_check(project, caplog):
    section = {"enabled": "yes", "ignore_patterns": 5,
               "rules": [{"name": "bad", "check_type": "pre-write", "threshold": -1}]}
    write(project / ".headrace" / "enforcement.json", json.dumps({"enforcement": section}))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        EnforcementLayer(str(project)).check_before_write("b.py", "y = 2\n")
    messages = warnings_with(caplog, "enforcement layer configuration")
    assert len(messages) == 3 and len(set(messages)) == 3, messages
    assert sum("would loosen the gate" in message for message in messages) == 1, messages  # the threshold (A1)


def test_changed_enforcement_config_warns_again(project, caplog):
    path = project / ".headrace" / "enforcement.json"
    write(path, "{broken")
    write(project / "a.py", "x = 1\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(project)).check_file("a.py")
        first = warnings_with(caplog, "enforcement layer configuration cannot be parsed")
        caplog.clear()
        # The two checks are two Headrace instances, each with its own warning record: a change warns as usual, but this test would pass without file state too;
        # for changes recognized through file state within the same instance, see the next two tests
        write(path, "{still broken")
        Headrace(str(project)).check_file("a.py")
        second = warnings_with(caplog, "enforcement layer configuration cannot be parsed")
    assert len(first) == 1 and second == first, (first, second)


def test_config_changed_before_the_layer_creates_its_guard_warns_again(project, caplog):
    """The file changed (size changed) before the enforcement layer's first check: the layer reads nothing of its own
    when constructed (its rules and enabled are those of its guard's configuration, one read with the go-ahead threshold:
    design K1, line A2, 12-3), so the first check, which creates Headrace, reads the changed file and warns once"""
    path = project / ".headrace" / "enforcement.json"
    write(path, "{broken")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layer = EnforcementLayer(str(project))
        first = warnings_with(caplog, "enforcement layer configuration cannot be parsed")
        caplog.clear()
        write(path, "{still broken")  # the message is identical to the one before the change; only file state can reveal the change
        layer.check_before_write("b.py", "y = 2\n")
        second = warnings_with(caplog, "enforcement layer configuration cannot be parsed")
    assert first == [] and len(second) == 1, (first, second)


def test_same_size_change_in_the_same_layer_warns_again(project, caplog):
    """The file content changed before the layer's first check but its size did not (mtime moved forward): the one
    read, at the first check, warns once (as above)"""
    path = project / ".headrace" / "enforcement.json"
    write(path, "[1, 2]")
    fragment = "enforcement layer configuration enforcement.json: top level should be a mapping"
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layer = EnforcementLayer(str(project))
        first = warnings_with(caplog, fragment)
        caplog.clear()
        before = os.stat(path)
        write(path, "[3, 4]")  # same length; the message is identical to the one before the change
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 10 ** 10))
        after = os.stat(path)
        assert (after.st_size, after.st_ino) == (before.st_size, before.st_ino)
        layer.check_before_write("b.py", "y = 2\n")
        second = warnings_with(caplog, fragment)
    assert first == [] and len(second) == 1, (first, second)


def test_separate_checks_each_warn_once(project, caplog):
    """With the file unchanged, another instance warns once as usual: deduplication applies only within one instance and does not suppress warnings across instances"""
    write(project / ".headrace" / "enforcement.json", "{broken")
    write(project / "a.py", "x = 1\n")
    counts = []
    with caplog.at_level(logging.WARNING, logger="headrace"):
        for _ in range(2):
            caplog.clear()
            Headrace(str(project)).check_file("a.py")
            counts.append(len(warnings_with(caplog, "enforcement layer configuration cannot be parsed")))
        caplog.clear()
        EnforcementLayer(str(project)).check_before_write("b.py", "y = 2\n")
        counts.append(len(warnings_with(caplog, "enforcement layer configuration cannot be parsed")))
    assert counts == [1, 1, 1], counts
