"""The rework of step D1 of rules per language after the independent review (rulings RW1 to RW9)"""
import pytest

from headrace import Headrace
from test_config_family import _messages, _project
from test_core_languages import _project as _checked_project


# ---------- RW1: an override entry's soft threshold is judged against the limit it will meet ----------

OVERRIDE = {"size": {"max_function_lines": 20, "overrides": [{"pattern": "svc/**", "warn_function_lines": 30}]},
            "languages": {"go": {"size": {"max_function_lines": 80}}}}


def test_an_entry_soft_threshold_valid_under_a_family_limit_is_kept(tmp_path):
    manager = _project(tmp_path, OVERRIDE)
    assert manager.config["size"]["overrides"] == [{"pattern": "svc/**", "warn_function_lines": 30}]
    assert _messages(tmp_path) == []


def test_an_entry_soft_threshold_not_below_any_level_is_dropped_as_before(tmp_path):
    rules = {**OVERRIDE, "size": {**OVERRIDE["size"], "overrides": [{"pattern": "svc/**", "warn_function_lines": 90}]}}
    assert "warn_function_lines" not in _project(tmp_path, rules).config["size"]["overrides"][0]
    assert _messages(tmp_path) == ["size.overrides item 1 ('svc/**'): warn_function_lines should be a positive "
                                   "integer less than max_function_lines (20) or than a family's max_function_lines (80), "
                                   "using the value of size"]


def test_the_soft_threshold_is_used_only_where_it_is_below_the_limit_in_effect(tmp_path):
    guard = _checked_project(tmp_path, OVERRIDE)
    assert guard.check_file("svc/calc.go").thresholds["warn_function_lines"] == 30
    (tmp_path / "svc" / "x.py").write_text("X = 1\n", encoding="utf-8")
    assert guard.check_file("svc/x.py").thresholds["warn_function_lines"] is None


# ---------- RW2 as decision 13: sources exactly when the family's rules set a limit ----------

def test_an_unknown_size_key_in_family_rules_sets_no_size_key(tmp_path):
    guard = _checked_project(tmp_path, {"languages": {"go": {"size": {"foo": 1}}}})
    assert "sources" not in guard.check_file("svc/calc.go").thresholds
    assert "languages" not in guard.config


# ---------- RW4: the mapping-valued keys of r merge key by key ----------

def test_the_mapping_keys_of_r_merge_key_by_key(tmp_path):
    rules = {"r": {"implicit_globals": {"enabled": True, "severity": "error"},
                   "artifacts": {"allowed": ["data/**"], "suffixes": [".csv"]},
                   "require": {"renv_lock": True, "gitignored": ["output/"]}},
             "languages": {"r": {"r": {"implicit_globals": {"nse_functions": ["my_mask"]},
                                          "artifacts": {"suffixes": [".rds"]}, "require": {"gitignored": ["tmp/"]}}}}}
    effective = _project(tmp_path, rules).rules_for_language("r")["r"]
    assert effective["implicit_globals"] == {"enabled": True, "severity": "error", "nse_functions": ["my_mask"]}
    assert effective["artifacts"] == {"allowed": ["data/**"], "suffixes": [".rds"]}
    assert effective["require"] == {"renv_lock": True, "gitignored": ["tmp/"]}


def test_a_size_severity_mapping_merges_key_by_key(tmp_path):
    """Ruling V5 (design 0.3, section 2.3: mappings merge key by key): the family's kinds over the shared ones, a
    single level standing for all three kinds and expanded first; a kind written nowhere keeps its default"""
    rules = {"size": {"severity": {"file": "error", "function": "info"}},
             "languages": {"go": {"size": {"severity": {"class": "error"}}},
                           "python": {"size": {"severity": "info"}}}}
    manager = _project(tmp_path, rules)
    assert manager.rules_for_language("go")["size"]["severity"] == {"file": "error", "function": "info", "class": "error"}
    assert manager.rules_for_language("python")["size"]["severity"] == "info"
    single = {"size": {"severity": "error"}, "languages": {"go": {"size": {"severity": {"function": "info"}}}}}
    assert _project(tmp_path, single).rules_for_language("go")["size"]["severity"] == {"file": "error", "function": "info",
                                                                             "class": "error", "nesting": "error"}
    unset = {"languages": {"go": {"size": {"severity": {"function": "info"}}}}}
    assert _project(tmp_path, unset).rules_for_language("go")["size"]["severity"] == {"function": "info"}


# ---------- RW7: a list with no valid entry falls back; an empty list is a setting ----------

def test_a_list_of_invalid_entries_falls_back_to_the_shared_list(tmp_path):
    # (a custom list of wrong entries is a refusal, design K1, line A1: go writes none)
    rules = {"naming": {"ignore": ["legacy_*"]}, "forbidden_patterns": {"custom": [{"id": "s", "regex": "s1"}]},
             "languages": {"go": {"naming": {"ignore": [1]}},
                              "js": {"naming": {"ignore": []}, "forbidden_patterns": {"custom": []}}}}
    manager = _project(tmp_path, rules)
    go, js = manager.rules_for_language("go"), manager.rules_for_language("javascript")
    assert go["naming"]["ignore"] == ["legacy_*"] and go["forbidden_patterns"]["custom"] == [{"id": "s", "regex": "s1"}]
    # an empty list replaces a list that replaces; custom merges by id, so an empty custom mentions no entry and
    # the shared entries stay (design 0.3, section 2.3)
    assert js["naming"]["ignore"] == [] and js["forbidden_patterns"]["custom"] == [{"id": "s", "regex": "s1"}]


# ---------- RW9: rules_for_language gives what is in effect, for a language ----------

@pytest.mark.parametrize("name", ["klingon", "js", None, 5, "go,python"])
def test_rules_for_answers_an_unknown_language_as_the_api_does(tmp_path, name):
    guard = _checked_project(tmp_path, {})
    with pytest.raises(ValueError):
        guard.rules_for_language(name)


def test_rules_for_holds_no_soft_threshold_that_is_not_in_effect(tmp_path):
    guard = _checked_project(tmp_path, {"size": {"max_function_lines": 50, "warn_function_lines": 40},
                                        "languages": {"go": {"size": {"max_function_lines": 30}}}})
    assert "warn_function_lines" not in guard.rules_for_language("go")["size"]
    assert guard.rules_for_language("python")["size"]["warn_function_lines"] == 40
    assert guard.rules_for_language("GO") == guard.rules_for_language("go")


# ---------- RW5: a message about family rules says what applies ----------

from headrace.config_keys import LOOSENS, ROWS, SHARED, largest_size_default, row, size_default  # noqa: E402
from test_config_keys_conformance import _bad, _good  # noqa: E402

FAMILY_FALLBACK = "using the value of the shared rules"
# The words with which a message of the shared file says that the default applies or that a check is turned off
DEFAULT_WORDS = ("using the default value", "using the default patterns", "turning it off",
                 "no shared nesting limit is set",  # size.max_nesting: no number stands in (answer 24)
                 f"using {size_default('max_class_methods', 'python')}, Python's built-in limit")  # NS10


def _family_keys():
    return [key.path for key in ROWS if "." in key.path and key.scope != SHARED and "[]" not in key.path
            and key.kind not in ("mapping",) or key.path in ("r.implicit_globals", "r.artifacts", "r.require")]


def _nested(path, value):
    section, name = path.split(".", 1)
    return {section: {name: value}}


@pytest.mark.parametrize("path", [path for path in _family_keys() if row(path).on_wrong != LOOSENS])
def test_a_wrong_value_in_family_rules_falls_back_to_the_shared_value_and_says_so(tmp_path, path):
    """A key whose fallback checks as much (a key that loosens is a refusal: design K1, line A1,
    tests/test_rules_per_language_names.py)"""
    shared_value = {"naming.files": "kebab-case", "size.warn_file_lines": 400, "size.warn_function_lines": 40,
                    "r.artifacts": {"allowed": ["data/**"]}}.get(path, _good(path))
    # a family the key has an effect for (a key without effect is not read, R3-02), primary so the shared value reaches
    family = "r" if path.startswith("r.") else "python" if "python" in row(path).families else row(path).families[0]
    shared_root, family_root = tmp_path / "shared", tmp_path / "family"
    shared_root.mkdir(), family_root.mkdir()
    primary = {} if family == "python" else {"language": [family]}  # rules check takes the primary from the key
    _project(shared_root, {**primary, **_nested(path, _bad(path))}, language=family)
    shared_messages = [m for m in _messages(shared_root) if path in m]
    manager = _project(family_root, {**primary, **_nested(path, shared_value),
                                     "languages": {family: _nested(path, _bad(path))}}, language=family)
    section, name = path.split(".", 1)
    assert manager.rules_for_language(family)[section][name] == manager.config[section][name]  # the shared value applies
    assert name not in (manager.config.get("languages") or {}).get(family, {}).get(section, {})
    messages = [m for m in _messages(family_root) if f"languages.{family}.{path}" in m]
    assert messages, _messages(family_root)
    if path in ("size.warn_file_lines", "size.warn_function_lines"):  # the limit in effect: the shared level reads the
        limit_key = "max_" + name.removeprefix("warn_")  # largest built-in, the family its own (design A)
        shared_messages = [m.replace(f"({largest_size_default(limit_key)})", f"({size_default(limit_key, family)})")
                           for m in shared_messages]
    for shared, ours in zip(shared_messages, messages):
        if any(words in shared for words in DEFAULT_WORDS):
            assert ours.endswith(FAMILY_FALLBACK) and not any(words in ours for words in DEFAULT_WORDS), ours
        elif shared.endswith(", ignored"):  # names the level as well (RR5)
            assert ours == shared.replace(path, f"languages.{family}.{path}", 1)[:-len("ignored")] + FAMILY_FALLBACK
        else:
            assert ours == shared.replace(path, f"languages.{family}.{path}", 1)


# ---------- RW3: rules check lints family rules through the code that lints the shared sections ----------

import re  # noqa: E402

from headrace.config_keys import FAMILY_SECTIONS  # noqa: E402

# Settings of the per-language sections that draw a lint finding of rules check in the shared rules
LINTED_SETTINGS = [
    {"naming": {"colour": 1}}, {"size": {"depth": 1}}, {"duplication": {"colour": 1}},
    {"test_presence": {"extra": 1}}, {"unused_imports": {"extra": 1}}, {"forbidden_patterns": {"extra": 1}},
    {"forbidden_patterns": {"custom": [{"id": "k", "regex": "kk", "colour": 1}]}},
    {"naming": {"functions": "snake_case|snakecase"}},  # a value with no known style is the loader's (AZL-21)
    {"naming": {"ignore": ["a/b", " "]}}, {"duplication": {"ignore": ["c/d"]}},
    {"naming": {"override_bases": ["x/y", ""]}},
]
_LEAD = re.compile(r"(?<![\w.])(" + "|".join(FAMILY_SECTIONS) + r")(?=[. ])")


def _lints(root):
    from headrace.cli_rules import lint_rules
    return {f["message"] for f in lint_rules(root) if f["level"] == "warning" and "baseline" not in f["message"]}


@pytest.mark.parametrize("setting", LINTED_SETTINGS, ids=lambda setting: str(setting)[:40])
def test_a_setting_draws_the_same_lint_in_family_rules_as_in_the_shared_rules(tmp_path, setting):
    shared_root, family_root = tmp_path / "shared", tmp_path / "family"
    shared_root.mkdir(), family_root.mkdir()
    _project(shared_root, setting)
    _project(family_root, {"languages": {"python": setting}})
    shared = _lints(shared_root)
    assert shared, setting
    expected = {_LEAD.sub(lambda match: f"languages.python.{match.group(1)}", message, count=1)
                for message in shared}
    assert _lints(family_root) == expected


# ---------- RW6: family rules never change the body check ----------

BODY = "".join(f"    total = total + values[{i}] * {i} - offset\n" for i in range(9))


def _duplicates(tmp_path, rules):
    import yaml
    files = {"pyproject.toml": "", "src/a/one.py": f"def compute(values, offset):\n    total = 0\n{BODY}    return total\n",
             "src/b/two.py": f"def compute(values, offset):\n    return 1\n\n\ndef reckon(values, offset):\n"
                             f"    total = 0\n{BODY}    return total\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python", baseline=False)
    kinds = [v.type for v in guard.check_file("src/b/two.py").violations]
    return kinds.count("duplication"), kinds.count("duplicate_content")


@pytest.mark.parametrize("shared, family, expected", [
    ({}, {}, (1, 1)),
    ({}, {"enabled": False}, (0, 1)),
    ({"enabled": False}, {"enabled": True}, (1, 0)),
    ({"enabled": False}, {}, (0, 0)),
])
def test_a_family_s_duplication_enabled_concerns_duplicate_names_alone(tmp_path, shared, family, expected):
    rules = {"duplication": shared, "languages": {"python": {"duplication": family}}} if family else \
        {"duplication": shared}
    assert _duplicates(tmp_path, rules) == expected


# ---------- RW8: a result for more than one file names the families with limits of their own ----------

def _check_dir(tmp_path, rules, capsys, monkeypatch, *args):
    import json
    import sys
    from headrace.cli import main
    _checked_project(tmp_path, rules)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--no-baseline", *args])
    try:
        main()
    except SystemExit:
        pass
    out = capsys.readouterr().out
    # the Analysis line of step 5b follows the Thresholds lines where a file is read without tree-sitter (tests/test_core_analysis_mode.py)
    return json.loads(out) if "json" in args else "".join(line for line in out.splitlines(True)
                                                          if not line.startswith("Analysis:"))


def test_check_of_a_directory_names_the_families_with_size_limits_of_their_own(tmp_path, capsys, monkeypatch):
    rules = {"size": {"max_file_lines": 90}, "languages": {"go": {"size": {"max_file_lines": 30}},
                                                            "js": {"naming": {"files": "kebab-case"}}}}
    thresholds = _check_dir(tmp_path, rules, capsys, monkeypatch, "--format", "json")["thresholds"]
    assert thresholds["max_file_lines"] == 90
    assert thresholds["by_family"]["go"]["sources"] == {  # every value its source (answer G2)
        "max_file_lines": ".headrace/rules.yaml: languages.go", "max_function_lines": "built-in defaults",
        "warn_file_lines": "built-in defaults", "warn_function_lines": "built-in defaults",
        "range_percent": "built-in defaults"}
    text = _check_dir(tmp_path, rules, capsys, monkeypatch)
    assert text.splitlines()[-1].startswith("Thresholds of go: file 30 lines")


def test_without_family_size_limits_the_directory_s_thresholds_are_as_before(tmp_path, capsys, monkeypatch):
    """With the shared rules writing every limit, no family's limits differ from the project's (design A: a family's
    own built-in limits would give it an entry)"""
    rules = {"size": {"max_file_lines": 90, "max_function_lines": 40, "max_class_methods": 9},
             "languages": {"js": {"naming": {"files": "kebab-case"}}}}
    assert "by_family" not in _check_dir(tmp_path, rules, capsys, monkeypatch, "--format", "json")["thresholds"]
