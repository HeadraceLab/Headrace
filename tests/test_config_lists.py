"""The list modes of family rules (design 0.3, section 2.3 and test 5; ruling V4 with X7 as section 11 keeps it): an
ordinary list of a family replaces the shared one; forbidden_patterns.custom merges by id (enabled switches an entry
off or on, at every level); the suppressing lists of the per-language sections take {append: [...]} as well, and
rules check warns when a family's list replaces a shared one and drops entries. The column list mode of the table of
keys holds which list is which."""
from pathlib import Path

import yaml

from headrace import Headrace
from headrace.config_keys import APPEND, LANGUAGE, MERGE_BY_ID, REPLACE, ROWS, SUPPRESSING_LISTS
from test_config_family import _messages

GO = "package svc\n\nfunc Legacy_one() int {\n\taamarker, bbmarker, ccmarker := 1, 2, 3\n\treturn aamarker + bbmarker + ccmarker\n}\n"
PY = "def legacy_One():\n    aamarker = bbmarker = ccmarker = 1\n    return aamarker\n"


def _guard(tmp_path, rules: dict) -> Headrace:
    (tmp_path / "svc").mkdir(exist_ok=True)
    (tmp_path / "svc" / "a.go").write_text(GO, encoding="utf-8")
    (tmp_path / "b.py").write_text(PY, encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return Headrace(str(tmp_path), language="python,go", baseline=False)


def _ids(guard, rel: str):
    return sorted({v.message.split("'")[1] for v in guard.check_file(rel).violations if v.type == "pattern"})


def test_the_list_mode_column():
    lists = {key.path: key.list_mode for key in ROWS if key.list_mode is not None}
    assert SUPPRESSING_LISTS == ("naming.ignore", "duplication.ignore", "forbidden_patterns.ignore_names")
    assert {path for path, mode in lists.items() if mode == APPEND} == set(SUPPRESSING_LISTS)
    assert {path for path, mode in lists.items() if mode == MERGE_BY_ID} == {"forbidden_patterns.custom"}
    assert {path for path, mode in lists.items() if mode == REPLACE} == {
        "naming.override_bases", "r.top_level", "r.side_effects", "r.read_only",
        "r.numbered_files", "r.entry_points"}
    # test_presence.patterns takes the append form at every level (answer 4.2; tests/test_patterns_append_readers.py)
    assert lists["test_presence.patterns"] not in (REPLACE, APPEND, MERGE_BY_ID)
    # every list of a per-language section has a mode; duplication.content.ignore is shared only and has none
    assert all(key.scope == LANGUAGE for key in ROWS if key.list_mode is not None)
    assert next(key for key in ROWS if key.path == "duplication.content.ignore").list_mode is None


def test_an_ordinary_list_of_a_family_replaces_the_shared_one(tmp_path):
    rules = {"test_presence": {"patterns": ["tests/test_{stem}.{ext}"]},
             "languages": {"python": {"test_presence": {"patterns": ["spec/{stem}_spec.{ext}"]}}}}
    assert _guard(tmp_path, rules).rules_for_language("python")["test_presence"]["patterns"] == ["spec/{stem}_spec.{ext}"]


def test_the_append_form_keeps_the_shared_entries_and_adds_its_own(tmp_path):
    rules = {"naming": {"ignore": ["legacy_*"]}, "duplication": {"ignore": ["main"]},
             "forbidden_patterns": {"ignore_names": ["eval"]},
             "languages": {"go": {"naming": {"ignore": {"append": ["Legacy_*"]}},
                                  "duplication": {"ignore": {"append": ["init"]}},
                                  "forbidden_patterns": {"ignore_names": {"append": ["exec"]}}}}}
    guard = _guard(tmp_path, rules)
    go, python = guard.rules_for_language("go"), guard.rules_for_language("python")
    assert go["naming"]["ignore"] == ["legacy_*", "Legacy_*"]
    assert go["duplication"]["ignore"] == ["main", "init"]
    assert go["forbidden_patterns"]["ignore_names"] == ["eval", "exec"]
    assert python["naming"]["ignore"] == ["legacy_*"]
    assert not [v for v in guard.check_file("svc/a.go").violations if v.type == "naming"]
    assert _messages(tmp_path) == []


def test_the_append_form_is_read_by_the_lists_whose_mode_takes_it(tmp_path):
    """A suppressing list refuses a mapping of another shape; test_presence.patterns takes the form since the
    designer's answer 4.2 (it was refused before, which this test held; every list: tests/test_patterns_append_readers.py)"""
    rules = {"languages": {"go": {"test_presence": {"patterns": {"append": ["x/{stem}.{ext}"]}},
                                  "naming": {"ignore": {"append": ["a"], "extra": 1}}}}}
    _guard(tmp_path, rules)
    errors = _messages(tmp_path)
    assert not any(e.startswith("languages.go.test_presence.patterns") for e in errors)
    assert ("languages.go.naming.ignore should be a list of strings or {append: [...]}, using the built-in "
            "defaults") in errors  # R3-12: the shared rules write no naming.ignore


def test_custom_patterns_merge_by_id(tmp_path):
    shared = [{"id": "aa", "regex": "aamarker"}, {"id": "bb", "regex": "bbmarker", "enabled": False},
              {"id": "kept", "regex": "ccmarker"}]
    rules = {"forbidden_patterns": {"custom": shared},
             "languages": {"go": {"forbidden_patterns": {"custom": [
                 {"id": "aa", "enabled": False}, {"id": "bb", "enabled": True},
                 {"id": "new", "regex": "Legacy_one", "message": "use the logger"}]}}}}
    guard = _guard(tmp_path, rules)
    assert _ids(guard, "svc/a.go") == ["bb", "kept", "new"]
    assert _ids(guard, "b.py") == ["aa", "kept"]  # enabled: false in the shared file switches bb off there
    assert _messages(tmp_path) == []
    assert not [m for m in _messages(tmp_path, "warning") if "enabled" in m]


def test_a_custom_entry_with_the_same_id_and_a_regex_replaces_the_shared_one(tmp_path):
    rules = {"forbidden_patterns": {"custom": [{"id": "aa", "regex": "aamarker", "message": "shared"}]},
             "languages": {"go": {"forbidden_patterns": {"custom": [{"id": "aa", "regex": "bbmarker"}]}}}}
    guard = _guard(tmp_path, rules)
    assert guard.rules_for_language("go")["forbidden_patterns"]["custom"] == [{"id": "aa", "regex": "bbmarker"}]


def test_a_new_id_must_be_a_whole_entry(tmp_path):
    rules = {"forbidden_patterns": {"custom": [{"id": "aa", "regex": "aamarker"}]},
             "languages": {"go": {"forbidden_patterns": {"custom": [{"id": "zz", "enabled": False}]}}}}
    guard = _guard(tmp_path, rules)
    assert _ids(guard, "svc/a.go") == ["aa"]
    assert ("languages.go.forbidden_patterns.custom item 'zz' switches no pattern of the shared rules (a new id "
            "needs a whole entry with regex), skipped") in _messages(tmp_path)


def test_enabled_of_a_custom_entry_must_be_true_or_false(tmp_path):
    rules = {"forbidden_patterns": {"custom": [{"id": "aa", "regex": "aamarker", "enabled": "no"}]}}
    guard = _guard(tmp_path, rules)
    assert _ids(guard, "b.py") == ["aa"]
    assert ("forbidden_patterns.custom item 'aa': enabled should be true or false, the pattern stays switched on"
            in _messages(tmp_path))


def test_rules_check_warns_when_a_family_s_list_drops_shared_entries(tmp_path):
    rules = {"naming": {"ignore": ["legacy_*", "old_*"]}, "duplication": {"ignore": ["main"]},
             "languages": {"go": {"naming": {"ignore": ["old_*", "Test*"]}, "duplication": {"ignore": []}},
                           "python": {"naming": {"ignore": {"append": ["x"]}}}}}
    _guard(tmp_path, rules)
    assert [m for m in _messages(tmp_path, "warning") if "drops" in m] == [
        "languages.go.naming.ignore replaces the shared list and drops 'legacy_*' for the family go (write "
        "{append: [...]} to keep the shared entries)",
        "languages.go.duplication.ignore replaces the shared list and drops 'main' for the family go (write "
        "{append: [...]} to keep the shared entries)"]


def test_an_append_of_which_no_entry_is_valid_falls_back_to_the_shared_list(tmp_path):
    rules = {"naming": {"ignore": ["legacy_*"]}, "languages": {"go": {"naming": {"ignore": {"append": [5]}}}}}
    guard = _guard(tmp_path, rules)
    assert guard.rules_for_language("go")["naming"]["ignore"] == ["legacy_*"]
    assert any("languages.go.naming.ignore" in e for e in _messages(tmp_path))


def test_the_append_form_takes_what_the_key_takes_a_string_is_one_entry(tmp_path):
    """RR1 (review finding 1): {append: "Test*"} adds one entry, never its characters; a value of another type is
    reported and the shared list applies"""
    rules = {"naming": {"ignore": ["legacy_*"]}, "duplication": {"ignore": ["main"]},
             "languages": {"go": {"naming": {"ignore": {"append": "Legacy_*"}},
                                  "duplication": {"ignore": {"append": "init*"}}},
                           "python": {"naming": {"ignore": {"append": 5}}}}}
    guard = _guard(tmp_path, rules)
    assert guard.rules_for_language("go")["naming"]["ignore"] == ["legacy_*", "Legacy_*"]
    assert guard.rules_for_language("go")["duplication"]["ignore"] == ["main", "init*"]
    assert guard.rules_for_language("python")["naming"]["ignore"] == ["legacy_*"]
    assert any(e.startswith("languages.python.naming.ignore should be") for e in _messages(tmp_path))


def test_an_empty_list_in_family_rules_does_what_config_md_says_for_its_kind(tmp_path):
    """RR6 (review finding 11): a setting that clears for the suppressing lists and override_bases; reported and
    falling back for test_presence.patterns; nothing for custom, which merges by id"""
    rules = {"naming": {"ignore": ["legacy_*"], "override_bases": ["Base*"]}, "duplication": {"ignore": ["main"]},
             "forbidden_patterns": {"ignore_names": ["eval"], "custom": [{"id": "aa", "regex": "aamarker"}]},
             "test_presence": {"patterns": ["t/{stem}.{ext}"]},
             "languages": {"python": {"naming": {"ignore": [], "override_bases": []}, "duplication": {"ignore": []},
                                      "forbidden_patterns": {"ignore_names": [], "custom": []}}}}
    python = _guard(tmp_path, rules).rules_for_language("python")
    assert (python["naming"]["ignore"], python["naming"]["override_bases"], python["duplication"]["ignore"],
            python["forbidden_patterns"]["ignore_names"]) == ([], [], [], [])
    assert python["forbidden_patterns"]["custom"] == [{"id": "aa", "regex": "aamarker"}]
    assert python["test_presence"]["patterns"] == ["t/{stem}.{ext}"]
    # an empty test_presence.patterns is a refusal (design K1, line A1: the built-in names could take a file for a test)
    (tmp_path / "p").mkdir()
    _guard(tmp_path / "p", {"languages": {"python": {"test_presence": {"patterns": []}}}})
    assert any("(languages.python.test_presence.patterns at line " in e for e in _messages(tmp_path / "p"))
    text = " ".join((Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8").split())
    assert ("for `naming.ignore`, `duplication.ignore`, `forbidden_patterns.ignore_names` and `naming.override_bases` "
            "it is a setting and clears the shared list for the family; `test_presence.patterns` takes no empty list"
            in text and "an empty `forbidden_patterns.custom` changes nothing" in text)
