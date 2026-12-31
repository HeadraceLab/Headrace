"""Family files read through the code that reads the languages section (step D2 of rules per language, rulings F2,
F3, F4, M7; the designer's answers C1 and C3; design 0.3, sections 4 and 5)"""
from pathlib import Path

import pytest
import yaml

from headrace.cli_rules import lint_rules
from headrace.config import ConfigManager, without_rules_file

# R3-12 (the lead's ruling 1a): the shared files of these tests set none of the keys, so the built-in defaults
SHARED_ONLY = ("is shared by every language and is read from the shared rules only, ignored; the level in effect is "
               "the built-in defaults")
# The level of a family file that cannot be read where a shared value reaches its family (R3-12, the lead's reading 3)
BOTH = "the shared rules and the built-in defaults (key by key: headrace rules check --families)"
# Wrong values whose fallback checks as much (one that loosens is a refusal of its file: design K1, line A1, below)
BAD = {"naming": {"ignore": ["a", 3]}, "size": {"warn_function_lines": 99}, "duplication": {"enabled": "maybe"},
       "scope": None, "r": {"closure_writes": True}}  # a null scope is not written: said, not refused (letter 3 (b))
LOOSENING = {"size": {"max_file_lines": 0}, "test_presence": {"severity": "loud"}}


def _files(tmp_path: Path, shared=None, **family) -> Path:
    headrace = tmp_path / ".headrace"
    headrace.mkdir(parents=True, exist_ok=True)
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    if shared is not None:
        (headrace / "rules.yaml").write_text(yaml.safe_dump(shared, sort_keys=False), encoding="utf-8")
    for name, content in family.items():
        text = content if isinstance(content, (str, bytes)) else yaml.safe_dump(content, sort_keys=False)
        path = headrace / f"rules.{name}.yaml"
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding="utf-8")
    return tmp_path


def _manager(tmp_path: Path, language: str = "python") -> ConfigManager:
    manager = ConfigManager(tmp_path)
    manager.language, manager.languages, manager.gitignore = language, (language,), None
    return manager


def _findings(tmp_path: Path, level: str):
    return [f["message"] for f in lint_rules(tmp_path) if f["level"] == level]


def test_a_family_file_gives_the_rules_the_same_content_gives_in_the_section(tmp_path):
    rules = {"naming": {"functions": "camelCase"}, "size": {"max_function_lines": 80},
             "forbidden_patterns": {"custom": [{"id": "b", "regex": "b1"}]}}
    section = _manager(_files(tmp_path / "a", {"languages": {"go": rules}})).config
    files = _manager(_files(tmp_path / "b", {}, go=rules)).config
    assert files == section
    assert files["languages"]["go"].written == section["languages"]["go"].written == ("max_function_lines",)


def test_a_family_file_s_problems_are_those_of_the_section_naming_the_file_as_the_file(tmp_path):
    """F2: validated as languages.<family> is, through the same code, logged in the forms of the shared file"""
    shared = {"size": {"max_function_lines": 50}, "forbidden_patterns": {"custom": [{"id": "a", "regex": "a"}]}}
    section_root = _files(tmp_path / "a", {**shared, "languages": {"go": BAD}})
    file_root = _files(tmp_path / "b", shared, go=BAD)
    assert _manager(section_root).config == _manager(file_root).config
    expected = [message.replace("rules file .headrace/rules.yaml: ", "rules file .headrace/rules.go.yaml: ")
                .replace("languages.go.", "") for message in _findings(section_root, "error")]
    assert all(m.startswith("rules file .headrace/rules.go.yaml: ") for m in expected) and len(expected) == 5
    assert _findings(file_root, "error") == expected
    assert "rules file .headrace/rules.go.yaml: r is read in the rules of the family r only, ignored; the r section " \
           "in effect is that of the built-in defaults" in expected  # r is a section (N537)
    assert f"rules file .headrace/rules.go.yaml: scope {SHARED_ONLY}" in expected
    # a value that loosens is a refusal of the file that holds it, at the same place but for the lead
    section_root = _files(tmp_path / "c", {**shared, "languages": {"go": LOOSENING}})
    file_root = _files(tmp_path / "d", shared, go=LOOSENING)
    places = [[m.split(" (", 1)[1].split(" at line")[0] for m in _findings(root, "error")]
              for root in (section_root, file_root)]
    assert places == [["languages.go.size.max_file_lines", "languages.go.test_presence.severity"],
                      ["size.max_file_lines", "test_presence.severity"]], places


def test_a_shared_only_key_at_a_family_file_s_top_level_is_a_refusal_and_a_null_is_said(tmp_path):
    """A null is not written: said; anything written refuses the family file, whatever its value (the designer's letter
    3 (b) of 2026-12-23), each key named"""
    root = _files(tmp_path, {}, go={"scope": None, "size": {"max_file_lines": 9}})
    assert _manager(root).config["languages"] == {"go": {"size": {"max_file_lines": 9}}}
    assert _findings(root, "error") == [f"rules file .headrace/rules.go.yaml: scope {SHARED_ONLY}"]
    root = _files(tmp_path / "l", {}, go={"scope": ["src/**"], "layers": [], "languages": {"go": {}},
                                          "size": {"max_file_lines": 9}})
    assert [m.split(" (", 1)[1].split(" at line")[0] for m in _findings(root, "error")
            if "rules file cannot be loaded: " in m] == ["scope", "layers", "languages"]


@pytest.mark.parametrize("content, message", [
    ("a: [\n", f"rules file cannot be parsed, using {BOTH}: .headrace/rules.go.yaml (while parsing"),
    ("- 1\n", f"rules file top level should be a mapping, using {BOTH}: .headrace/rules.go.yaml"),
    (b"size: {max_file_lines: 9}\n\xff\n", f"rules file cannot be read, using {BOTH}: .headrace/rules.go.yaml ("),
    ("#" * (1024 * 1024 + 1), f"rules file cannot be read, using {BOTH}: .headrace/rules.go.yaml ("),
])
def test_a_family_file_that_cannot_be_read_gives_its_family_the_shared_rules_and_is_reported(tmp_path, content,
                                                                                              message):
    """M7, C3: the level below, reported in the shared file's forms; nothing else is affected"""
    root = _files(tmp_path, {"size": {"max_file_lines": 300}}, go=content, js={"size": {"max_file_lines": 200}})
    manager = _manager(root)
    assert manager.config["languages"] == {"js": {"size": {"max_file_lines": 200}}}
    assert manager.rules_for_language("go")["size"] == {"max_file_lines": 300}
    assert [m[:len(message)] for m in _findings(root, "error")] == [message]


def test_a_directory_named_as_a_family_file_cannot_be_read_and_is_reported(tmp_path):
    root = _files(tmp_path, {})
    (root / ".headrace" / "rules.go.yaml").mkdir()
    assert "languages" not in _manager(root).config
    assert [m.split(" (")[0] for m in _findings(root, "error")] == [
        "rules file cannot be read, using the built-in defaults: .headrace/rules.go.yaml"]  # R3-12, reading 3


def test_an_unreadable_shared_file_does_not_stop_the_family_files(tmp_path):
    root = _files(tmp_path, None, go={"size": {"max_file_lines": 9}})
    (root / ".headrace" / "rules.yaml").write_text("a: [\n", encoding="utf-8")
    manager = _manager(root)
    manager.config
    assert manager.loaded_from is None and manager.unreadable_from is not None
    assert manager.config["languages"] == {"go": {"size": {"max_file_lines": 9}}}
    assert manager.rules_for_language("go")["size"]["max_file_lines"] == 9


def test_without_a_shared_file_the_family_files_are_read_over_the_built_in_rules(tmp_path):
    root = _files(tmp_path, None, go={"size": {"max_file_lines": 9}})
    manager = _manager(root)
    manager.config
    assert manager.loaded_from is None and manager.unreadable_from is None
    assert manager.config["languages"] == {"go": {"size": {"max_file_lines": 9}}}
    with_none = _manager(_files(tmp_path / "none", None)).config
    assert {key: value for key, value in manager.config.items() if key != "languages"} == with_none


def test_a_file_and_a_section_for_one_family_the_file_is_used_and_it_is_an_error(tmp_path):
    """F3, design 0.3 section 4: the file is used, the section is not read and not linted (R3-13: the message of the
    designer's third reply, D2 point 6)"""
    root = _files(tmp_path, {"languages": {"go": {"size": {"max_file_lines": 1, "nope": 2}},
                                           "js": {"size": {"max_file_lines": 7}}}},
                  go={"size": {"max_function_lines": 80}})
    assert _manager(root).config["languages"] == {"go": {"size": {"max_function_lines": 80}},
                                                  "js": {"size": {"max_file_lines": 7}}}
    assert _findings(root, "error") == ["rules file .headrace/rules.yaml: languages.go is not read: rules.go.yaml is used"]
    assert not [m for m in _findings(root, "warning") if "languages.go" in m]  # 'nope' is not linted


def test_a_reserved_file_name_is_an_error_and_an_unknown_one_a_warning_and_neither_is_read(tmp_path):
    """F4 and the designer's answer C1"""
    root = _files(tmp_path, {}, java={"size": {"max_file_lines": 1}}, javascript={}, old={"size": {}},
                  **{"go.bak": {}})
    assert "languages" not in _manager(root).config
    assert _findings(root, "error") == [
        "rules file .headrace/rules.java.yaml is reserved, not read (Java belongs to the family jvm = Java + Kotlin; "
        "use rules.jvm.yaml)",
        "rules file .headrace/rules.javascript.yaml is reserved, not read (JavaScript belongs to the family js = "
        "JavaScript + TypeScript; use rules.js.yaml)"]
    families = "python, js = JavaScript + TypeScript, go, jvm = Java + Kotlin, rust, php, csharp, swift, cpp, r"  # B 1
    assert [m for m in _findings(root, "warning") if "named for" in m] == [
        f"rules file .headrace/rules.go.bak.yaml is not named for a language family, ignored (the families: {families})",
        f"rules file .headrace/rules.old.yaml is not named for a language family, ignored (the families: {families})"]


def test_an_empty_family_file_sets_nothing(tmp_path):
    root = _files(tmp_path, {}, go="", js="# nothing\n")
    assert "languages" not in _manager(root).config
    assert _findings(root, "error") == []


def test_without_the_rules_file_no_family_file_is_read_either(tmp_path):
    """init --force infers the rules from the project alone (without_rules_file)"""
    root = _files(tmp_path, {"size": {"max_file_lines": 300}}, go={"size": {"max_file_lines": 9}})
    with without_rules_file():
        manager = _manager(root)
    assert "languages" not in manager.config


def test_the_family_files_have_their_own_record_and_the_shared_file_s_stay_what_they_are(tmp_path):
    root = _files(tmp_path, {"size": {"max_file_lines": 300}}, go={"size": {}}, js="a: [\n", java={}, old={})
    manager = _manager(root)
    manager.config
    headrace = root / ".headrace"
    assert manager.loaded_from == str(headrace / "rules.yaml") and manager.unreadable_from is None
    assert manager.rules_source == ".headrace/rules.yaml" and manager.defaulted_sections == set()
    record = manager.family_files
    assert record.loaded == {"go": str(headrace / "rules.go.yaml")}
    assert record.unreadable == {"js": str(headrace / "rules.js.yaml")}
    assert record.found.reserved == {"java": str(headrace / "rules.java.yaml")}
    assert record.found.unknown == {"old": str(headrace / "rules.old.yaml")}
    assert record.shown("go") == ".headrace/rules.go.yaml"


def test_a_family_file_beside_a_shared_file_outside_the_project_is_read_and_named_as_given(tmp_path):
    root = _files(tmp_path / "project", None)
    alt = tmp_path / "alt"
    alt.mkdir()
    (alt / "team.yaml").write_text("size: {max_file_lines: 300}\n", encoding="utf-8")
    (alt / "rules.go.yaml").write_text("size: {max_file_lines: 9}\n", encoding="utf-8")
    manager = ConfigManager(root, str(alt / "team.yaml"))
    manager.language, manager.languages, manager.gitignore = "python", ("python",), None
    assert manager.config["languages"] == {"go": {"size": {"max_file_lines": 9}}}
    assert manager.family_files.shown("go") == str(alt / "rules.go.yaml")


def test_an_override_s_soft_threshold_meets_the_limit_a_family_file_sets_when_the_rules_are_read(tmp_path):
    """RW1 and the design's 2.4 with a family file as the source: an entry's soft threshold that lies below a limit
    of the family file is kept at load; without the family file it fits no level and is dropped (an error)"""
    shared = {"size": {"max_function_lines": 50, "overrides": [{"pattern": "svc/**", "warn_function_lines": 60}]}}
    root = _files(tmp_path / "a", shared, go={"size": {"max_function_lines": 80}})
    assert _manager(root).config["size"]["overrides"][0].get("warn_function_lines") == 60
    assert not [m for m in _findings(root, "error") if "warn_function_lines" in m]
    alone = _files(tmp_path / "b", shared)
    assert "warn_function_lines" not in _manager(alone).config["size"]["overrides"][0]
    assert [m for m in _findings(alone, "error") if "warn_function_lines" in m]


@pytest.mark.parametrize("family", ["python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r"])
def test_each_of_the_ten_family_files_is_read_for_its_family(tmp_path, family):
    """T-36, the ten names (the registry's, answer E1), each read directly: rules.<family>.yaml gives that family,
    and the files of each of its languages, its rules"""
    from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES, language_family
    assert family in FAMILY_NAMES and len(FAMILY_NAMES) == 10
    manager = _manager(_files(tmp_path, {}, **{family: {"size": {"max_file_lines": 7}}}))
    assert manager.config["languages"] == {family: {"size": {"max_file_lines": 7}}}
    assert manager.family_files.shown(family) == f".headrace/rules.{family}.yaml"
    for language in (name for name in LANGUAGE_NAMES if language_family(name) == family):
        assert manager.rules_for_language(language)["size"]["max_file_lines"] == 7
