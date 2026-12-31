"""rules check on the family rules of the rules file (headrace.config_lint_languages; rulings L3a to L3c of step D1 of
rules per language)"""
from test_config_family import _messages, _project

FAMILIES_SHOWN = "python, js = JavaScript + TypeScript, go, jvm = Java + Kotlin, rust, php, csharp, swift, cpp, r"  # B 1


def test_an_unknown_family_name_is_an_error_and_ignored(tmp_path):
    """Design 0.3, section 4: an unknown family name is an error reported, and ignored (ruling X3, section 11)"""
    assert "languages" not in _project(tmp_path, {"languages": {"cobol": {"size": {}}, 5: {}}}).config
    assert _messages(tmp_path) == [
        "languages.cobol is not a language family, ignored (the families: " + FAMILIES_SHOWN + ")",
        "languages.5 is not a language family, ignored (the families: " + FAMILIES_SHOWN + ")"]
    assert not [w for w in _messages(tmp_path, "warning") if "cobol" in w]


def test_rules_check_names_the_unknown_keys_of_family_rules_with_the_shared_lists(tmp_path):
    rules = {"languages": {"go": {"nmaing": {}, "size": {"max_lines": 9}, "naming": {"functions": "Camel"}}}}
    _project(tmp_path, rules)
    warnings = _messages(tmp_path, "warning")
    assert "unknown key 'nmaing' in languages.go of .headrace/rules.yaml has no effect" in warnings
    assert "unknown key 'max_lines' in the languages.go.size section of .headrace/rules.yaml has no effect" in warnings
    # AZL-21 (brief cfg of 2026-11-23, item 8): a value with no known style is the loader's error, and the level below
    # applies (here the built-in default, as the shared rules set no functions style)
    assert any("(languages.go.naming.functions at line " in e for e in _messages(tmp_path, "error"))  # a refusal (A1)


def test_rules_check_warns_about_a_key_without_effect_for_the_family(tmp_path):
    rules = {"languages": {"go": {"unused_imports": {"enabled": True}, "naming": {"macros": "snake_case"},
                                     "size": {"max_class_methods": 5}},
                              "python": {"unused_imports": {"enabled": True}}}}
    _project(tmp_path, rules)
    assert _messages(tmp_path) == []
    warnings = [w for w in _messages(tmp_path, "warning") if "no effect for" in w]
    assert warnings == ["languages.go.unused_imports has no effect for the files of the family go",
                        "languages.go.naming.macros has no effect for the files of the family go",
                        "languages.go.size.max_class_methods has no effect for the files of the family go"]


def test_family_rules_of_a_family_no_scanned_file_belongs_to_are_reported_as_unused(tmp_path):
    """Design 0.3, section 4: family rules for a family the project has no source file of are reported as unused (an
    info of rules check); the project of _project holds one Python file, go is a project language here, js is
    always checked"""
    rules = {"language": ["python", "go"], "languages": {"python": {"size": {"max_file_lines": 80}},
                                                         "go": {"naming": {"functions": "camelCase"}},
                                                         "js": {"naming": {"files": "kebab-case"}}}}
    _project(tmp_path, rules)
    # (the view per family of step D3 follows in infos as well; its lines are no findings about unused rules)
    assert [m for m in _messages(tmp_path, "info") if m.endswith("its rules are unused")] == [
        "languages.js: no scanned source file belongs to the family js = JavaScript + TypeScript, its rules are unused",
        "languages.go: no scanned source file belongs to the family go, its rules are unused"]
    assert _messages(tmp_path) == []


def test_family_rules_of_a_family_whose_files_are_not_checked_are_unused_and_the_report_says_why(tmp_path):
    """The designer's answer C8: a family that is not Python, not JS/TS and not a project language is not checked,
    also with files of it on disk, so its rules are unused, and the info says why"""
    (tmp_path / "jv").mkdir()
    (tmp_path / "jv" / "A.java").write_text("class A {}\n", encoding="utf-8")
    rules = {"languages": {"jvm": {"size": {"max_file_lines": 90}}, "go": {"naming": {"functions": "camelCase"}}}}
    _project(tmp_path, rules)
    # (the view per family of step D3 follows in infos as well; its lines are no findings about unused rules)
    assert [m for m in _messages(tmp_path, "info") if m.endswith("its rules are unused")] == [
        "languages.go: the files of the family go are not checked in this project (it is neither Python nor "
        "JavaScript/TypeScript, nor one of the project languages, python), its rules are unused",
        "languages.jvm: the files of the family jvm = Java + Kotlin are not checked in this project (it is neither "
        "Python nor JavaScript/TypeScript, nor one of the project languages, python), its rules are unused"]


def test_r_in_the_rules_of_another_family_is_not_read_and_is_an_error(tmp_path):
    """RR4 (design 0.3, section 3, row r: no other overlay): not read, logged, an error of rules check; a key allowed
    but without effect for the family (unused_imports for Go) stays a warning"""
    rules = {"languages": {"go": {"r": {"closure_writes": True}, "unused_imports": {"enabled": True}},
                           "r": {"r": {"closure_writes": True}}}}
    config = _project(tmp_path, rules).config["languages"]
    assert "r" not in config.get("go", {}) and config["r"] == {"r": {"closure_writes": True}}
    assert _messages(tmp_path) == ["languages.go.r is read in the rules of the family r only, ignored; the r section in "
                                   "effect is that of the built-in defaults"]  # R3-12: the shared file writes no r; N537
    warnings = [w for w in _messages(tmp_path, "warning") if "no effect for" in w]
    assert warnings == ["languages.go.unused_imports has no effect for the files of the family go"]
