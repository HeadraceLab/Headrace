"""Step D4 of rules per language (the designer's third reply; rows R3-00, R3-02 and R3-22): a family file or a
languages entry is a source of family rules when it can be read and sets at least one key that is allowed in family
rules and has an effect for that family (the key table's columns), valid or not. One function answers it
(config_family.source_keys); a key without effect for the family is not read into its effective rules at all and
stays a warning of rules check; every asker ("does this family have rules") goes by the same answer."""
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.config import ConfigManager
from headrace.config_family import has_family_rules, is_source, sets_a_limit, source_keys
from headrace.mcp_sections import languages_sentence

GO = "package svc\n\nfunc Make() int {\n\treturn 1\n}\n"


def _project(root: Path, shared=None, **family) -> Path:
    for rel, text in {"app/main.py": "def run():\n    return 1\n", "svc/go.mod": "module x/svc\n\ngo 1.21\n",
                      "svc/main.go": GO}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    if shared is not None:
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(shared, sort_keys=False), encoding="utf-8")
    for name, rules in family.items():
        (root / ".headrace" / f"rules.{name}.yaml").write_text(yaml.safe_dump(rules, sort_keys=False),
                                                             encoding="utf-8")
    return root


def _manager(root: Path) -> ConfigManager:
    manager = ConfigManager(root)
    manager.language, manager.languages, manager.gitignore = "python", ("python", "go"), None
    return manager


@pytest.mark.parametrize("family, rules, keys", [
    ("go", None, ()),
    ("go", {}, ()),
    ("go", 5, ()),
    ("go", {"naming": None, "size": {}}, ()),
    ("go", {"naming": 5}, ()),  # a section of the wrong type sets no key
    ("go", {"size": {"max_class_methods": 30}}, ()),  # allowed, no effect for Go
    ("go", {"unused_imports": {"enabled": True}}, ()),  # a section without effect for Go
    ("go", {"size": {"overrides": []}, "layers": []}, ()),  # not allowed in family rules
    ("go", {"size": {"nope": 1}, "extra": 1}, ()),  # unknown keys
    ("go", {"r": {"closure_writes": True}}, ()),  # r is R's alone
    ("go", {"naming": {"functions": 5}}, ("naming.functions",)),  # invalid, but allowed and with an effect
    ("go", {"size": {"max_file_lines": None}}, ("size.max_file_lines",)),  # the key is present
    ("go", {"size": {"max_class_methods": 30, "max_file_lines": 0}}, ("size.max_file_lines",)),
    ("python", {"size": {"max_class_methods": 30}}, ("size.max_class_methods",)),
    ("r", {"r": {"closure_writes": True}}, ("r.closure_writes",)),
    ("cpp", {"naming": {"macros": "UPPER_SNAKE_CASE", "enum_cases": "PascalCase"}}, ("naming.macros",)),
])
def test_one_function_says_which_keys_make_a_file_or_entry_a_source(family, rules, keys):
    assert source_keys(family, rules) == keys
    assert is_source(family, rules) is bool(keys)


NOT_SOURCES = [{"size": {"max_class_methods": 30}}, {"unused_imports": {"enabled": True}},
               {"naming": {"macros": "snake_case", "override_bases": ["Base"]}}, {}]
# an invalid value of a key whose fallback checks as much makes a source; one of a key that loosens is a refusal of the
# file that holds it (design K1, line A1: below)
SOURCES = [{"duplication": {"enabled": "maybe"}}, {"size": {"max_file_lines": 300}}, {"duplication": {"enabled": False}}]
REFUSED_SOURCES = [{"naming": {"functions": "bogus"}}, {"size": {"max_file_lines": 0}}]


@pytest.mark.parametrize("where", ["section", "file"])
@pytest.mark.parametrize("rules", NOT_SOURCES + SOURCES)
def test_every_asker_goes_by_the_one_rule(tmp_path, where, rules):
    """config["languages"] (the composition), has_family_rules (the default lines of rules check, the directory's
    entries), sets_a_limit (thresholds.sources, by_family), the instructions' sentence: one answer"""
    shared = {"size": {"max_file_lines": 400}}
    root = (_project(tmp_path, {**shared, "languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, shared, go=rules))
    config = _manager(root).config
    expected = is_source("go", rules)
    assert ("go" in (config.get("languages") or {})) is expected
    assert has_family_rules(config) is expected
    assert bool(languages_sentence(config)) is expected
    assert sets_a_limit(config, "go") is (expected and "size" in rules)


@pytest.mark.parametrize("where", ["section", "file"])
@pytest.mark.parametrize("rules", REFUSED_SOURCES)
def test_a_source_whose_value_would_loosen_the_gate_is_a_refusal(tmp_path, where, rules):
    """Design K1, line A1: the file that holds it cannot be loaded, the shared file for a languages entry and the family
    file for a family file, and rules check names the key's place in that file"""
    shared = {"size": {"max_file_lines": 400}}
    root = (_project(tmp_path, {**shared, "languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, shared, go=rules))
    section, key = next(iter(rules.items()))
    place = f"{section}.{next(iter(key))}"
    expected = (f".headrace/rules.yaml (languages.go.{place} at line " if where == "section"
                else f".headrace/rules.go.yaml ({place} at line ")
    errors = [f["message"] for f in lint_rules(root) if f["level"] == "error"]
    assert [m for m in errors if m.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: "
                                              + expected)], errors


@pytest.mark.parametrize("where", ["section", "file"])
def test_a_key_without_effect_is_not_read_into_the_family_s_rules(tmp_path, where):
    """R3-02: a Go file whose family rules write max_class_methods: 30 prints the project's 20, has no
    thresholds.sources and no by_family entry on account of that key"""
    rules = {"size": {"max_class_methods": 30}, "unused_imports": {"enabled": True}}
    root = (_project(tmp_path, {"languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, {}, go=rules))
    guard = Headrace(str(root), language="python,go", baseline=False)
    assert "languages" not in guard.config
    effective = guard.rules_for("svc/main.go").rules
    assert effective.get("size", {}).get("max_class_methods") != 30 and "unused_imports" not in effective
    result = guard.check_file("svc/main.go")
    assert result.thresholds["max_class_methods"] == 20 and "sources" not in result.thresholds
    # Go's entry (its built-in limits differ from the project's, design A) holds no max_class_methods and no source
    # of the family's rules
    entry = (guard.directory_thresholds().get("by_family") or {}).get("go", {})
    assert "max_class_methods" not in entry and set((entry.get("sources") or {}).values()) <= {"built-in defaults"}


@pytest.mark.parametrize("where", ["section", "file"])
def test_beside_a_limit_with_effect_the_one_without_is_still_not_read(tmp_path, where):
    rules = {"size": {"max_class_methods": 30, "max_file_lines": 300}}
    root = (_project(tmp_path, {"languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, {}, go=rules))
    guard = Headrace(str(root), language="python,go", baseline=False)
    assert guard.config["languages"]["go"] == {"size": {"max_file_lines": 300}}
    assert guard.config["languages"]["go"].written == ("max_file_lines",)
    thresholds = guard.check_file("svc/main.go").thresholds
    assert (thresholds["max_file_lines"], thresholds["max_class_methods"]) == (300, 20)
    assert thresholds["sources"]["max_class_methods"] != thresholds["sources"]["max_file_lines"]
    entry = guard.directory_thresholds()["by_family"]["go"]
    assert entry["max_file_lines"] == 300 and "max_class_methods" not in entry


@pytest.mark.parametrize("where", ["section", "file"])
def test_an_invalid_value_of_a_limit_with_effect_is_a_refusal(tmp_path, where):
    """decision 15, G5 (the trigger is a property of the key and the family, not of the value) met an invalid limit,
    which could check less: a refusal (design K1, line A1) of the file that holds it; a Go file's check carries the
    finding of that file, and a Python file's only when it is the shared file"""
    rules = {"size": {"max_file_lines": 0}}
    root = (_project(tmp_path, {"languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, {}, go=rules))
    guard = Headrace(str(root), language="python,go", baseline=False)
    named = ".headrace/rules.yaml" if where == "section" else ".headrace/rules.go.yaml"
    found = [v.message for v in guard.check_file("svc/main.go").violations if v.type == "rules_file"]
    assert len(found) == 1 and found[0].startswith(f"the rules file {named} cannot be loaded ("), found
    python = [v for v in guard.check_file("app/main.py").violations if v.type == "rules_file"]
    assert bool(python) is (where == "section"), python


@pytest.mark.parametrize("where", ["section", "file"])
@pytest.mark.parametrize("rules", NOT_SOURCES[:3] + [{"unused_imports": 5}])
def test_keys_without_effect_give_no_family_line_by_default_and_stay_a_warning(tmp_path, where, rules):
    """R3-22: an entry or file with only keys without effect for the family gives no line of rules check by default;
    each key is still the warning of rules check (B10), and no loader message is made of it"""
    root = (_project(tmp_path, {"languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, {}, go=rules))
    findings = lint_rules(root)
    messages = [f["message"] for f in findings]
    assert not any(m.startswith("family ") for m in messages)
    assert not [f for f in findings if f["level"] == "error"]
    warnings = [f["message"] for f in findings if f["level"] == "warning"]
    assert warnings and all("has no effect for the files of the family go" in m for m in warnings)


@pytest.mark.parametrize("where", ["section", "file"])
def test_an_invalid_value_of_a_key_with_effect_makes_a_source(tmp_path, where):
    # a key whose fallback checks as much (an invalid style is a refusal: design K1, line A1)
    rules = {"duplication": {"enabled": "maybe"}}
    root = (_project(tmp_path, {"languages": {"go": rules}}) if where == "section"
            else _project(tmp_path, {}, go=rules))
    assert any(f["message"].startswith("family go") for f in lint_rules(root))
