"""Step D4 of rules per language: the lead's rulings after the build (repairs 1 to 3). (1) Every message of family
rules that names a level names the one the value really comes from (G8, D2 point 5): a key family rules may not hold
names the shared rules only when the shared file sets that key; a section, an entry or the languages section of the
wrong type names the level of its keys (the built-in defaults, the shared rules, or both with the pointer); the shared
file's own messages stay main's. (2) init's one line never names the primary family. (3) The family rules init writes
are the keys that differ from the rules already in effect for that family, and its words say so."""
import pytest
import yaml

from headrace.cli_rules import lint_rules
from test_cli_init_families import CPP, GO, PYTHON, _body, _family_files, _init, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

PREFIX = "rules file .headrace/rules.yaml: "
SHARED_LEVEL, BUILT_IN = "the level in effect is the shared rules", "the level in effect is the built-in defaults"
BOTH = "the shared rules and the built-in defaults (key by key: headrace rules check --families)"


REFUSED = "rules file cannot be loaded"  # a refusal of a wrong value, or of a key of the shared rules (letter 3 (b))


def _refused_at(errors) -> list:
    """The places the refusals among errors name (design K1, line A1)"""
    import re
    return [re.search(r"\((\S+) at line \d+ is ", error).group(1) for error in errors if error.startswith(REFUSED)]


def _errors(root, shared: dict):
    (root / "app").mkdir(parents=True, exist_ok=True)
    (root / "app" / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(shared, sort_keys=False), encoding="utf-8")
    return [f["message"].removeprefix(PREFIX) for f in lint_rules(root) if f["level"] == "error"]


# ---------- 1 (a): a key family rules may not hold ----------

@pytest.mark.parametrize("shared, entry, key, level", [
    # lists are sections, named as such (the lead's ruling on N2 of the review of tail-5)
    ({"size": {"overrides": [{"pattern": "app/**", "max_file_lines": 9}]}}, {"size": {"overrides": []}},
     "size.overrides", "the size.overrides section in effect is that of the shared rules"),
    ({}, {"size": {"overrides": []}}, "size.overrides", "the size.overrides section in effect is that of the built-in defaults"),
    ({"layers": []}, {"layers": []}, "layers", "the layers section in effect is that of the shared rules"),
    # a rules file without layers configures none (the designer's condition on letter 6 (b))
    ({}, {"layers": []}, "layers", "no layers are configured, so the layer dependency check is off"),
    # the loader always holds scan; the file does not set it (a section is named as a section: tail-5 item 5)
    ({}, {"scan": {"gitignore": False}}, "scan", "the scan section in effect is that of the built-in defaults"),
    ({"scan": {"gitignore": True}}, {"scan": {"gitignore": False}}, "scan",
     "the scan section in effect is that of the shared rules"),
    ({"duplication": {"max_score": 30}}, {"duplication": {"max_score": 5}}, "duplication.max_score", SHARED_LEVEL),
    ({}, {"duplication": {"max_score": 5}}, "duplication.max_score", BUILT_IN),
    # r written for go: r is a section (N537)
    ({"r": {"closure_writes": True}}, {"r": {"closure_writes": True}}, "r",
     "the r section in effect is that of the shared rules"),
    ({}, {"r": {"closure_writes": True}}, "r", "the r section in effect is that of the built-in defaults"),
])
def test_a_key_family_rules_may_not_hold_names_the_level_the_shared_file_really_sets(tmp_path, shared, entry, key,
                                                                                     level):
    found = _errors(tmp_path, {**shared, "languages": {"go": entry}})
    if key != "r":  # written, a refusal whatever its value (the designer's letter 3 (b) of 2026-12-23)
        assert f"languages.go.{key}" in _refused_at(found), found
        head, _, rest = key.partition(".")  # a null is not written: said, in the words of the level in effect
        entry = {head: {rest: None}} if rest else {head: None}
        found = _errors(tmp_path / "null", {**shared, "languages": {"go": entry}})
    errors = [m for m in found if m.startswith(f"languages.go.{key} ")]
    assert len(errors) == 1 and errors[0].endswith(level), errors


# ---------- 1 (b), (c): a section, an entry or the languages section of the wrong type ----------

ALL_DUPLICATION = {"duplication": {"enabled": True, "severity": "warning", "skip_common_names": True, "ignore": ["a"]}}


@pytest.mark.parametrize("shared, languages, message", [
    ({"naming": {"functions": "camelCase"}}, {"go": {"naming": 5}},  # the shared styles reach Python only
     "languages.go.naming section should be a mapping, using the built-in defaults"),
    ({"naming": {"ignore": ["x"]}}, {"go": {"naming": 5}},  # naming.ignore reaches every family, the styles do not
     f"languages.go.naming section should be a mapping, using {BOTH}"),
    (ALL_DUPLICATION, {"go": {"duplication": 5}},  # every key of the section with an effect for go is set
     "languages.go.duplication section should be a mapping, using the shared rules"),
    ({}, {"go": 5}, "languages.go section should be a mapping, using the built-in defaults"),
    ({"size": {"max_file_lines": 300}}, {"go": 5}, f"languages.go section should be a mapping, using {BOTH}"),
    ({}, 5, "languages section should be a mapping, using the built-in defaults"),
    ({"size": {"max_file_lines": 300}}, 5, f"languages section should be a mapping, using {BOTH}"),
    ({}, ["python"], "languages section should be a mapping of language families, using the built-in defaults (the "
                     "project's languages are set with language)"),
])
def test_a_section_an_entry_or_the_section_of_the_wrong_type_is_a_refusal(tmp_path, shared, languages, message):
    """Each holds keys that loosen: a refusal (design K1, line A1) at the place the words of before named"""
    assert _refused_at(_errors(tmp_path, {**shared, "languages": languages})) == [message.split(" section ")[0]]


def test_a_section_of_the_wrong_type_in_a_family_file_names_the_level_too(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.go.yaml").write_text("naming: 5\n", encoding="utf-8")
    assert _refused_at([f["message"] for f in lint_rules(tmp_path) if f["level"] == "error"]) == ["naming"]


# The messages of a shared file with wrong values and no family rules, as main 8e0761d6 prints them (run on main's
# tree, R1/scratch/d4/t4)
MAIN_SHARED = [
    "naming section should be a mapping, using the default values",
    "size.max_file_lines should be a positive integer, using the default value",
    "size.overrides should be a list of mappings with pattern, ignored",
    "duplication.severity should be error / warning / info, using the default value",
    "duplication.max_score should be an integer from 0 to 100, using the default value",
    "test_presence.patterns should be a non-empty list of strings, using the default patterns",
    "layers section should be a list, using the default values",
    "r.closure_writes should be true or false, turning it off",
    "scope should be a non-empty list of glob patterns, ignored",
]


def test_the_shared_file_s_own_messages_stay_main_s(tmp_path):
    """Main's words where the fallback checks as much (scope); every other is a refusal now (design K1, line A1), at
    the place main's words named, in main's order"""
    shared = {"size": {"max_file_lines": 0, "overrides": 5}, "naming": 5, "duplication": {"severity": "loud",
              "max_score": -1}, "layers": 5, "scope": 7, "r": {"closure_writes": 3}, "test_presence": {"patterns": 3}}
    errors = _errors(tmp_path, shared)
    assert _refused_at(errors) == [message.split(" ")[0] for message in MAIN_SHARED[:-1]]
    assert [error for error in errors if not error.startswith(REFUSED)] == MAIN_SHARED[-1:]


# ---------- 2: the one line of init never names the primary family ----------

LINE = "no family file for {families}: nothing in {their} rules differs from the rules already in effect"


def test_the_line_names_the_other_families_only(tmp_path, monkeypatch, capsys):
    out = _init(monkeypatch, capsys, _write(tmp_path / "p", PYTHON, GO)).splitlines()
    # design D: go gets its family file (its size limits), so no line names it; the line never names the primary
    from headrace.cli_init_families import nothing_differs_line
    from headrace.config_infer_families import ProjectFamilies
    assert not [line for line in out if line.startswith("no family file")]
    assert nothing_differs_line(ProjectFamilies(("python", "go"), "python", "python"), {}, False) == LINE.format(
        families="go", their="its")


def test_single_file_says_the_same_in_its_words(tmp_path, monkeypatch, capsys):
    """Since design D go gets a section, its size limits, so no line names it; a family with no section at all would be
    named in these words"""
    from headrace.cli_init_families import NOTHING_DIFFERS, nothing_differs_line
    from headrace.config_infer_families import ProjectFamilies
    out = _init(monkeypatch, capsys, _write(tmp_path / "p", PYTHON, GO), "--single-file").splitlines()
    assert not [line for line in out if line.startswith("no languages section")]
    assert list(_body(tmp_path / "p" / ".headrace" / "rules.yaml")["languages"]["go"]) == ["size"]
    assert nothing_differs_line(ProjectFamilies(("python", "go"), "python", "python"), {}, True) == NOTHING_DIFFERS[
        True].format(families="go", their="its") == ("no languages section for go: nothing in its rules differs from "
                                                      "the rules already in effect")


def test_a_project_whose_other_families_all_get_a_file_prints_no_line(tmp_path, monkeypatch, capsys):
    out = _init(monkeypatch, capsys, _write(tmp_path / "p", PYTHON, CPP)).splitlines()
    assert _family_files(tmp_path / "p") == ["rules.cpp.yaml"]
    assert not [line for line in out if line.startswith("no family file")]


# ---------- 3: what is already in effect ----------

def test_the_header_of_a_family_file_says_what_its_keys_differ_from(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    _init(monkeypatch, capsys, root)
    first = (root / ".headrace" / "rules.cpp.yaml").read_text(encoding="utf-8").splitlines()[0]
    from headrace.cli_init_families import FAMILY_FILE_HEADER  # since design D, its size limits too (ruling 3)
    assert first == FAMILY_FILE_HEADER.format(family="cpp").splitlines()[0]
    assert first.endswith("the keys whose values differ from the rules already in effect for this family")


def test_a_style_equal_to_the_value_in_effect_is_not_written(tmp_path):
    """The comparison is with the composition's value in effect for the family under the shared rules being written
    (config_infer_families.family_rules_to_write): a shared value that reaches the family counts, so a key the shared
    rules set to the inferred style is not repeated, and one of another style is"""
    from headrace.config_infer_families import in_effect_differing
    shared = {"naming": {"functions": "camelCase", "ignore": ["x"]}}
    inferred = {"functions": "snake_case", "classes": "PascalCase"}
    # cpp is not the primary (python): the shared styles do not reach it; its built-in classes style is PascalCase
    assert in_effect_differing(shared, inferred, "cpp", "python") == {"functions": "snake_case"}
    # cpp as the primary: the shared functions style reaches it, and differs
    assert in_effect_differing(shared, inferred, "cpp", "cpp") == {"functions": "snake_case"}
    assert in_effect_differing({"naming": {"functions": "snake_case"}}, inferred, "cpp", "cpp") == {}


def test_the_documents_say_what_the_repairs_made_true():
    """Repair 4: the sentences repairs 1 to 3 changed"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = " ".join((root / "CONFIG.md").read_text(encoding="utf-8").split())
    log = " ".join((root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert ("reports it as an error that names the level in effect, the shared rules when the rules file sets that key "
            "and the built-in defaults otherwise") in config
    # a refusal since design K1, line A1, as the program does
    assert ("a `languages` section, a family, or a section of a family that is not a mapping, and a wrong value of a "
            "key that loosens, make the file that holds them, the rules file or the family file, one that cannot be "
            "loaded") in config
    assert "the project language's family is never named there, since its rules are in the rules file" in config
    assert "differs from the built-in defaults" not in config and "differs from the built-in defaults" not in log
    assert "for a key family rules may not hold, the shared rules where the rules file sets it" in log
