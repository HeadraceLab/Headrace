"""The top-level overrides list in the loader and in rules check (the designer's answer 41; design-rules-forms
section 2, tests 5 to 8 and 11; rulings D4 and D5): a wrong value is an error and the entry still counts for its
group; an entry with no key of either group and the list in family rules apply to nothing and are reported; with
both lists overrides applies, with an error; size.overrides alone is read as before, with one info line."""
import pytest

from _size_limits import FUNCTION, limit, over
from headrace import Headrace
from headrace.checkers.naming import STYLE_CHECKS as STYLES
from headrace.config_overrides import NAMING as NAMING_GROUP
from headrace.cli_rules import lint_rules

SHOWN = ".headrace/rules.yaml"
# past the range above Python's function limit (design A: asked of the product): a warning
FN, LONG_LINES = limit("python", FUNCTION), over("python", FUNCTION)
LONG_FUNCTION = "def f():\n" + "    x = 1\n" * (LONG_LINES - 1)
LONG_FINDING = f"function 'f' exceeds {FN} lines ({LONG_LINES} lines)"
ALIAS_INFO = (f"rules file {SHOWN}: "  # the form of every line on a deprecated key (q32 L1, step 6 review)
              "size.overrides is read until the next tag; write the list as the top-level key overrides")
BOTH_ERROR = "size.overrides is not read: overrides is used"


def _project(tmp_path, rules, files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    for name, text in (files or {"src/a.py": "x = 1\n", "tests/test_a.py": LONG_FUNCTION}).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _about(root):
    return [(f["level"], f["message"]) for f in lint_rules(root) if "overrides" in f["message"]]


def _refused(root):
    """The places of the refusals rules check gives (design K1, line A1: a mistake that would loosen the gate), each as
    <place> at line <n>"""
    import re
    return [re.search(r"\((\S+ at line \d+) is ", f["message"]).group(1) for f in lint_rules(root)
            if f["level"] == "error" and f["message"].startswith("rules file cannot be loaded")]


def _sizes(root, path):
    return [v.message for v in Headrace(str(root)).check_file(path).violations if v.type == "size"]


# ---------- 5. A wrong value is an error, the level below applies, a later entry still does not apply ----------

def test_a_wrong_limit_is_a_refusal(tmp_path):
    """A wrong limit of an entry could loosen the gate: the rules file cannot be loaded (design K1, line A1)"""
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_function_lines: -1}\n"
                              "  - {pattern: 'tests/**', max_function_lines: 80}\n")
    assert _refused(root) == ["overrides[1].max_function_lines at line 3"]


def test_a_wrong_style_is_a_refusal(tmp_path):
    """A wrong style of an entry could let a name pass that the written style refuses (design K1, line A1)"""
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', functions: camelcase}\n"
                              "  - {pattern: 'tests/**', functions: camelCase}\n",
                    {"tests/test_a.py": "def doThing():\n    return 1\n"})
    assert _refused(root) == ["overrides[1].functions at line 3"]


def test_null_is_not_written(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_function_lines: null, functions: camelCase}\n"
                              "  - {pattern: 'tests/**', max_function_lines: 80}\n")
    assert _sizes(root, "tests/test_a.py") == []


# ---------- 6. An entry with no key of either group, and overrides in family rules ----------

def test_an_entry_with_no_key_of_either_group_is_reported_and_applies_to_nothing(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', reason: nothing}\n"
                              "  - {pattern: 'tests/**', max_function_lines: 80}\n")
    assert ("warning", "overrides 'tests/**' sets no size or naming key and has no effect") in _about(root)
    assert _sizes(root, "tests/test_a.py") == []


def test_overrides_in_family_rules_is_a_refusal(tmp_path):
    """A key of the shared rules in family rules: a refusal of the file that holds it, whatever its value (the
    designer's letter 3 (b) of 2026-12-23)"""
    root = _project(tmp_path, "languages:\n  python:\n    overrides:\n      - {pattern: 'tests/**', max_function_lines: 80}\n")
    assert _refused(root) == ["languages.python.overrides at line 4"]


def test_an_unknown_key_of_an_entry_is_a_warning(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', ignore: [x], override_bases: [y], "
                              "max_function_lines: 80}\n")
    found = _about(root)
    for key in ("ignore", "override_bases"):
        assert ("warning", f"unknown key '{key}' in overrides item 'tests/**' of {SHOWN} has no effect, and no later "
                           "entry applies to its files") in found  # ruling L1; the wording of the second look at q41


def test_each_entry_gets_an_info_line_with_its_keys_by_group(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_function_lines: 80, functions: camelCase,"
                              " max_file_lines: 900}\n  - {pattern: 'src/**', classes: snake_case}\n")
    found = _about(root)
    assert ("info", "overrides 'tests/**' sets size: max_file_lines, max_function_lines; naming: functions") in found
    assert ("info", "overrides 'src/**' sets naming: classes") in found


def test_an_entry_shadowed_in_one_group_only_is_named_for_that_group(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_function_lines: 80}\n"
                              "  - {pattern: 'tests/**', max_file_lines: 900, functions: camelCase}\n")
    found = _about(root)
    assert ("warning", "overrides 'tests/**': every file it matches is matched by an earlier override that sets a "
                       "size key, so its size keys have no effect") in found
    assert not any("so it has no effect" in message for _, message in found)


def test_an_entry_shadowed_in_every_group_it_writes_is_named_as_today(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', functions: camelCase}\n"
                              "  - {pattern: 'tests/*.py', functions: snake_case}\n")
    assert ("warning", "overrides 'tests/*.py': every file it matches is matched by an earlier override, so it has "
                       "no effect") in _about(root)


def test_an_entry_matching_no_scanned_file(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'nowhere/**', functions: camelCase}\n")
    assert ("info", "overrides[].pattern 'nowhere/**' names nothing in the project: nowhere is not in the "
                       "project") in _about(root)


# ---------- 7. Both lists written ----------

def test_with_both_lists_overrides_applies_with_an_error(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 2, bogus: 1,"
                              " warn_file_lines: -1}\n"
                              "overrides:\n  - {pattern: 'tests/**', max_function_lines: 80}\n")
    found = _about(root)
    assert ("error", BOTH_ERROR) in found
    assert not any("bogus" in message or "size.overrides '" in message for _, message in found)  # not linted
    assert not any("size.overrides item" in message for _, message in found)  # nor read: no loader warning
    assert _sizes(root, "tests/test_a.py") == []


def test_overrides_null_lets_size_overrides_apply(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80}\noverrides:\n")
    assert BOTH_ERROR not in [message for _, message in _about(root)]
    assert _sizes(root, "tests/test_a.py") == []


def test_overrides_without_a_usable_entry_is_a_refusal(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80}\n"
                              "overrides:\n  - {reason: no pattern}\n")
    assert _refused(root) == ["overrides[1].pattern at line 6"]


def test_overrides_that_is_no_list_is_a_refusal(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80}\n"
                              "overrides: tests/**\n")
    assert _refused(root) == ["overrides at line 5"]


# ---------- 8. size.overrides alone: as before, plus one info line ----------

def test_size_overrides_alone_adds_one_info_line(tmp_path, monkeypatch):
    rules = "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80, functions: camelCase}\n"
    root = _project(tmp_path, rules)
    with_entry = lint_rules(root)
    import headrace.config_deprecated as deprecated
    monkeypatch.setattr(deprecated, "DEPRECATED_KEYS", ())
    without = lint_rules(root)
    assert [f for f in with_entry if f["message"] == ALIAS_INFO] == [{"level": "info", "message": ALIAS_INFO,
                                                                     "file": SHOWN}]
    assert [f for f in with_entry if f["message"] != ALIAS_INFO] == without
    # a naming key in it stays an unknown key
    assert ("warning", f"unknown key 'functions' in size.overrides item 'tests/**' of {SHOWN} has no effect") in [
        (f["level"], f["message"]) for f in without]


def test_a_keyless_size_overrides_entry_is_described_as_it_applies(tmp_path):
    # D4: under the old name a keyless entry takes its files from the later entries, as today
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**'}\n"
                              "    - {pattern: 'tests/*.py', max_function_lines: 80}\n")
    assert _sizes(root, "tests/test_a.py") == [LONG_FINDING]
    found = _about(root)
    assert ("warning", "size.overrides 'tests/**' sets no size key: the files it matches keep the limits of size, and "
                       "no later entry applies to them") in found
    assert not any("sets no size key and has no effect" in message for _, message in found)


# ---------- 11. A key without effect for every file the entry matches ----------

def test_macros_over_python_files_alone_warns_once(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', macros: snake_case, functions: camelCase}\n")
    assert [m for _, m in _about(root) if "macros has" in m] == [
        "overrides 'tests/**': macros has no effect for any file it matches"]


# ---------- A soft threshold of an entry against a family's limit, and generate_rules ----------

def test_a_soft_threshold_of_an_entry_that_does_not_fit_a_family_names_the_entry(tmp_path):
    """As for size.overrides (design 0.3, section 2.4): ignored for that family's files, with a warning"""
    from test_rules_per_language_baseline import _rules_check
    from test_rules_per_language_sources import _guard
    rules = {"size": {"max_function_lines": 20},
             "overrides": [{"pattern": "nowhere/**", "functions": "camelCase"},
                           {"pattern": "internal/**", "warn_function_lines": 30, "max_file_lines": 99}],
             "languages": {"go": {"size": {"max_function_lines": 80}}}}
    _guard(tmp_path, rules)
    (tmp_path / "internal" / "x.py").write_text("X = 1\n", encoding="utf-8")
    assert [m for m in _rules_check(tmp_path, "warning") if "is not below" in m] == [
        "overrides item 2 ('internal/**'): warn_function_lines (30) is not below max_function_lines (20) for the "
        "family python, so it is ignored for that family's files",
        # the JS/TS files of the project are read too (the lead's ruling 6 after the fourth look: the families read)
        "overrides item 2 ('internal/**'): warn_function_lines (30) is not below max_function_lines (20) for the "
        "family js = JavaScript + TypeScript, so it is ignored for that family's files"]


def test_generate_rules_keeps_the_list_under_the_key_it_was_read_from(tmp_path):
    root = _project(tmp_path, "size:\n  max_file_lines: 300\noverrides:\n  - {pattern: 'tests/**', max_file_lines: 900, "
                              "functions: camelCase}\n")
    generated = Headrace(str(root)).generate_rules()
    assert generated["overrides"] == [{"pattern": "tests/**", "max_file_lines": 900, "functions": "camelCase"}]
    assert type(generated["overrides"][0]["pattern"]) is str
    assert generated["size"] == {"max_file_lines": 300, "range_percent": 10}  # with the range (design D)
    old = _project(tmp_path / "old", "size:\n  overrides:\n    - {pattern: 'tests/**', max_file_lines: 900}\n")
    assert "overrides" not in Headrace(str(old)).generate_rules()


# ---------- A style in an entry is linted as under naming.<key>: each alternative ----------

def test_a_misspelt_alternative_is_an_error_and_the_valid_alternative_stays(tmp_path):
    """The reviewer's case (HIGH-1): the entry constrains to snake_case, as naming.functions would"""
    root = _project(tmp_path, "naming:\n  functions: 'snake_case|camelCase'\n"
                              "overrides:\n  - {pattern: 'tests/**', functions: 'snake_case|bogus'}\n"
                              "  - {pattern: 'tests/**', functions: camelCase}\n",
                    {"tests/test_a.py": "def doWork():\n    return 1\n"})
    found = _about(root)
    assert ("error", "overrides item 1 ('tests/**'): functions: 'bogus' is not a known style and constrains nothing "
                     f"(known styles: {', '.join(STYLES)})") in found, found
    naming = [v.message for v in Headrace(str(root)).check_file("tests/test_a.py").violations if v.type == "naming"]
    assert naming == ["function name 'doWork' does not follow the naming convention; set by overrides 'tests/**'"]


TEXTS = ["snake_case", "snake_case|bogus", "bogus|nope", "camelCase|snake_case", "", " ", 5, True]


@pytest.mark.parametrize("text", TEXTS, ids=[repr(text) for text in TEXTS])
def test_an_entry_s_style_is_what_naming_makes_of_the_same_text(tmp_path, text):
    import json
    from headrace.config import ConfigManager
    roots = (_project(tmp_path / "a", "naming: " + json.dumps({"functions": text}) + "\n"),
             _project(tmp_path / "b", "overrides: " + json.dumps([{"pattern": "x/**", "functions": text}]) + "\n"))
    refused = [ConfigManager(str(root)).config is not None and ConfigManager(str(root)).loaded_from is None
               for root in roots]
    assert refused[0] == refused[1]  # a style naming drops is a refusal in both (design K1, line A1)
    if refused[0]:
        return
    shared, entry = (Headrace(str(root)).config for root in roots)
    assert ("functions" in entry["overrides"][0]) == ("functions" in (shared.get("naming") or {}))
    assert entry["overrides"][0].get("functions") == (shared.get("naming") or {}).get("functions")
    assert NAMING_GROUP in entry["overrides"][0]["pattern"].groups  # it counts for its group either way


def test_an_unknown_key_counts_the_entry_for_both_groups(tmp_path):
    """Ruling L1: a misspelt key in a strict early entry never lets a later, looser entry apply"""
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_functon_lines: 20}\n"
                              "  - {pattern: 'tests/**', max_function_lines: 80, functions: camelCase}\n",
                    {"tests/test_a.py": LONG_FUNCTION})
    assert _sizes(root, "tests/test_a.py") == [LONG_FINDING]
    assert [v for v in Headrace(str(root)).check_file("tests/test_a.py").violations if v.type == "naming"] == []
    assert ("warning", f"unknown key 'max_functon_lines' in overrides item 'tests/**' of {SHOWN} has no effect, and "
                       "no later entry applies to its files") in _about(root)


def test_a_null_unknown_key_is_not_written(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_functon_lines: null}\n"
                              "  - {pattern: 'tests/**', max_function_lines: 80}\n")
    assert _sizes(root, "tests/test_a.py") == []


def test_entries_that_set_nothing_leave_size_overrides_in_effect(tmp_path):
    """Ruling L2: a usable entry validly counts for a group"""
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80}\n"
                              "overrides:\n  - {pattern: 'tests/**', reason: nothing}\n")
    assert _sizes(root, "tests/test_a.py") == []
    found = _about(root)
    assert ("warning", "overrides 'tests/**' sets no size or naming key and has no effect") in found
    assert BOTH_ERROR not in [message for _, message in found]


def test_size_overrides_in_family_rules_beside_the_shared_list_says_what_is_true(tmp_path):
    """Ruling L3"""
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', max_function_lines: 80}\n"
                              "languages:\n  python:\n    size:\n      overrides:\n        - {pattern: 'x/**', "
                              "max_file_lines: 3}\n")
    assert _refused(root) == ["languages.python.size.overrides at line 7"]  # a key of the shared rules (letter 3 (b))


def test_overrides_in_a_family_file_is_a_refusal_of_that_file(tmp_path):
    root = _project(tmp_path, "size:\n  max_function_lines: 50\n")
    (root / ".headrace" / "rules.python.yaml").write_text("overrides:\n  - {pattern: 'tests/**', max_function_lines: 80}\n",
                                                        encoding="utf-8")
    assert _sizes(root, "tests/test_a.py") == [f"function 'f' exceeds 50 lines ({LONG_LINES} lines)"]
    assert _refused(root) == ["overrides at line 1"]  # a refusal of the family file (letter 3 (b) of 2026-12-23)


def test_known_alternatives_are_kept(tmp_path):
    root = _project(tmp_path, "overrides:\n  - {pattern: 'tests/**', functions: 'camelCase|snake_case'}\n",
                    {"tests/test_a.py": "def doThing():\n    return 1\n\n\ndef do_it():\n    return 1\n"})
    assert not [message for level, message in _about(root) if level in ("error", "warning")]
    assert [v for v in Headrace(str(root)).check_file("tests/test_a.py").violations if v.type == "naming"] == []


def test_check_warns_of_each_shared_only_list_written_in_a_family_file(tmp_path, caplog):
    """The second look at q41 found the loader's warning naming size.overrides alone; on main b8a48b57 the loader
    names each of the two lists written in a family file, as rules check does (pinned here)"""
    import logging
    root = _project(tmp_path, "layers: []\n")
    (root / ".headrace" / "rules.python.yaml").write_text(
        "overrides:\n  - {pattern: 'src/**', max_function_lines: 80}\n"
        "size:\n  overrides:\n    - {pattern: 'src/**', max_function_lines: 80}\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        Headrace(str(root)).check_new_code("src/x.py", "def f():\n    return 1\n")
    text = caplog.text
    for place in ("overrides at line 1", "size.overrides at line 4"):  # refusals (design K1, line A1)
        assert f"rules.python.yaml ({place} is " in text
