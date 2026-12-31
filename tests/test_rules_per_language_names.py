"""The names of the language families in family rules and the row of languages in the table of keys (rulings
M4, L3a and L3b of step D1 of rules per language)"""
import pytest
import yaml

from headrace.config_keys import FAMILIES, LANGUAGE, ROWS, SHARED, row
from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES, language_family


def test_the_family_names_are_the_program_s_own_generated_from_the_registry():
    """The designer's answer E1: the keys of languages are the family names of the language registry"""
    assert FAMILY_NAMES == tuple(dict.fromkeys(language_family(language) for language in LANGUAGE_NAMES))
    assert FAMILY_NAMES == ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")
    assert FAMILIES == FAMILY_NAMES


def test_no_mapping_to_other_names_is_left():
    import headrace.languages as languages
    assert not hasattr(languages, "FAMILY_RULE_NAMES") and not hasattr(languages, "RULE_NAME_FAMILIES")


def test_the_languages_that_are_not_their_family_s_name():
    others = {language for language in LANGUAGE_NAMES if language not in FAMILY_NAMES}
    assert others == {"javascript", "typescript", "java", "kotlin"}
    assert {language_family(language) for language in others} == {"js", "jvm"}


def test_languages_is_a_shared_only_mapping_of_the_table():
    key = row("languages")
    assert (key.kind, key.scope, key.families, key.doc) == ("family rules", SHARED, FAMILIES,
                                                          "Rules per language (`languages`)")


def test_the_keys_family_rules_may_hold_derive_from_the_table():
    from headrace.config_keys import FAMILY_SECTIONS, family_keys
    assert FAMILY_SECTIONS == ("naming", "size", "duplication", "test_presence", "unused_imports",
                               "dependency_cycles", "forbidden_patterns", "r")  # dependency_cycles: brief cycle
    assert family_keys("size") == ("max_file_lines", "max_function_lines", "max_class_methods",
                                   "max_nesting",  # answer 24
                                   "warn_file_lines", "warn_function_lines",
                                   "range_percent",  # design A
                                   "severity", "container_severity")
    assert family_keys("duplication") == ("enabled", "severity", "skip_common_names", "ignore")
    assert all(row(f"{section}.{name}").scope == LANGUAGE for section in FAMILY_SECTIONS
               for name in family_keys(section))
    assert [key.path for key in ROWS if key.scope == LANGUAGE and "." not in key.path] == list(FAMILY_SECTIONS)


def test_has_rules_names_every_language_with_naming_rules():
    """L9: the docstring of NamingChecker.has_rules named nine languages and left out C++ and R"""
    from headrace.checkers.naming import NamingChecker
    text = " ".join(NamingChecker.has_rules.__doc__.split())
    assert all(NamingChecker.has_rules(language) for language in LANGUAGE_NAMES)
    assert "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ and R" in text


# ---------- language and languages answer each other's mistake (ruling V1 of the alignment with design 0.2) ----------

def _lint(tmp_path, text: str):
    from headrace.cli_rules import lint_rules
    (tmp_path / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return [f["message"] for f in lint_rules(tmp_path) if f["level"] == "error"]


def test_languages_given_a_list_or_a_string_is_a_refusal(tmp_path):
    """The family rules hold keys that loosen, so a languages section of the wrong shape is a refusal (design K1, line
    A1), where it fell back to the built-in defaults with the words that the languages are set with language"""
    for index, value in enumerate(("[python, go]", "python")):
        root = tmp_path / str(index)
        root.mkdir()
        assert [message for message in _lint(root, f"languages: {value}\n")
                if message.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: "
                                      ".headrace/rules.yaml (languages at line 1 is ")], _lint(root, f"languages: {value}\n")


def test_language_given_a_mapping_is_a_refusal_that_says_what_the_key_takes(tmp_path):
    """The detected languages can be fewer than the written ones, so a wrong language is a refusal (design K1, line
    A1); its reason gives the value as written and what the key takes"""
    from headrace.languages import LANGUAGE_TAKES
    assert _lint(tmp_path, "language: {go: {size: {max_file_lines: 80}}}\n") == [
        "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml (language at line 1 "
        f"is {{go: {{size: {{max_file_lines: 80}}}}}}; a right value is {LANGUAGE_TAKES})"]


# ---------- Reserved names and what a family holds (ruling V2 with section 11; design 0.3, section 4) ----------

def test_the_reserved_names_are_every_language_name_that_is_not_its_family_s_generated_from_the_registry():
    from headrace.languages import RESERVED_FAMILY_NAMES
    assert RESERVED_FAMILY_NAMES == tuple(name for name in LANGUAGE_NAMES if name not in FAMILY_NAMES)
    assert RESERVED_FAMILY_NAMES == ("javascript", "typescript", "java", "kotlin")


def test_one_function_says_what_a_family_holds_in_the_design_s_form():
    from headrace.languages import family_label
    assert family_label("jvm") == "jvm = Java + Kotlin"
    assert family_label("js") == "js = JavaScript + TypeScript"
    assert family_label("go") == "go"
    assert [family_label(family) for family in FAMILIES] == [
        "python", "js = JavaScript + TypeScript", "go", "jvm = Java + Kotlin", "rust", "php", "csharp",
        "swift", "cpp", "r"]  # Part B 1: the plain name for a family of one language


# ---------- X4: a message about a bad value in family rules names the level it falls back to ----------

def test_a_bad_family_value_names_the_shared_rules_or_the_built_in_defaults(tmp_path):
    """Design 0.3, section 5: the value falls back to the next level down; a key whose fallback checks as much
    (duplication.enabled, true by default) names the shared rules where they set it and the built-in defaults where
    they do not (a key that loosens is a refusal, design K1, line A1, and every key of a narrower reach loosens)"""
    text = ("duplication: {enabled: false}\n"
            "languages:\n  go: {duplication: {enabled: 5}, dependency_cycles: {commits: 5}}\n")
    errors = [e.removeprefix("rules file .headrace/rules.yaml: ") for e in _lint(tmp_path, text)]
    assert any(e.startswith("languages.go.duplication.enabled") and e.endswith("using the value of the shared rules")
               for e in errors), errors
    assert any(e.startswith("languages.go.dependency_cycles.commits") and e.endswith("using the built-in defaults")
               for e in errors), errors


def _family_keys():
    from headrace.config_keys import FAMILY_SECTIONS, children, family_keys
    return [f"{section}.{name}" for section in FAMILY_SECTIONS
            for name in (children("r") if section == "r" else family_keys(section))]


def _family_keys_that(loosen: bool):
    from headrace.config_keys import LOOSENS, row
    return [path for path in _family_keys() if (row(path).on_wrong == LOOSENS) == loosen]


@pytest.mark.parametrize("path", _family_keys_that(loosen=True))
def test_a_wrong_family_value_of_a_key_that_loosens_is_a_refusal(tmp_path, path):
    """Design K1, line A1: generated from the table, a wrong value for each key family rules may hold whose fallback
    can check less: the rules file cannot be loaded, and the reason names the key's place under its family"""
    from headrace.config_keys import row
    section, name = path.split(".", 1)
    families = row(path).families
    family = "r" if section == "r" else "python" if "python" in families else families[0]
    simple = row(path).kind in ("bool", "level", "style", "positive int", "soft limit", "optional limit",
                                "range percent")
    bad = {"a wrong": ["type", 5]} if simple else 5
    text = yaml.safe_dump({"language": ["python", "r"], "languages": {family: {section: {name: bad}}}})
    (tmp_path / "b.R").write_text("x <- 1\n", encoding="utf-8")
    assert [m for m in _lint(tmp_path, text) if "a mistake in it would loosen the gate" in m
            and f"(languages.{family}.{path} at line " in m], _lint(tmp_path, text)


@pytest.mark.parametrize("path", _family_keys_that(loosen=False))
def test_every_message_about_a_wrong_family_value_names_the_level_it_falls_back_to(tmp_path, path):
    """RR5 (review finding 6; design 0.3, section 5): generated from the table, a wrong value for each key that family
    rules may hold and whose fallback checks as much (a key that loosens is a refusal, above)"""
    from headrace.config_keys import row
    section, name = path.split(".", 1)
    families = row(path).families  # a key without effect for a family is not read there (R3-02)
    family = "r" if section == "r" else "python" if "python" in families else families[0]
    simple = row(path).kind in ("bool", "level", "style", "positive int", "soft limit", "optional limit",
                                "range percent")
    bad = {"a wrong": ["type", 5]} if simple else 5
    text = yaml.safe_dump({"language": ["python", "r"], "languages": {family: {section: {name: bad}}}})
    (tmp_path / "b.R").write_text("x <- 1\n", encoding="utf-8")
    messages = [m for m in _lint(tmp_path, text) if f"languages.{family}.{path}" in m]
    assert messages and all(m.endswith(("using the value of the shared rules", "using the built-in defaults"))
                            for m in messages), messages


def test_a_list_of_which_no_entry_is_valid_names_the_level_it_falls_back_to(tmp_path):
    """Finding 3 of the check of round 3 (G8, B6): the four lists fall back to the shared list, and the message says
    so with the level in effect; a list with a valid entry left keeps the message of the shared level"""
    text = ("language: [python, go]\nnaming: {ignore: ['legacy_*'], override_bases: ['Q*']}\n"
            "duplication: {ignore: ['h2']}\nforbidden_patterns: {ignore_names: ['parse']}\n"
            "languages:\n  go:\n    naming: {ignore: [1, 2]}\n    duplication: {ignore: [1]}\n"
            "    forbidden_patterns: {ignore_names: [3]}\n  python:\n    naming: {ignore: [1, kept], override_bases: [7]}\n")
    messages = _lint(tmp_path, text)
    for path in ("go.naming.ignore", "go.duplication.ignore", "go.forbidden_patterns.ignore_names",
                 "python.naming.override_bases"):
        found = [m for m in messages if f"languages.{path}" in m]
        assert found and all(m.endswith("no entry is left, using the value of the shared rules") for m in found), \
            (path, found)
    kept = [m for m in messages if "languages.python.naming.ignore" in m]
    assert kept and not any("no entry is left" in m for m in kept)
