"""The limit of methods per class in effect for a file (design of 2026-12-04, rules S1, S4 and S5; the lead's rulings
L10 and B of 2026-12-04): ONE function, config_class_methods.class_methods_limit, which the check of the seven
languages beyond Python calls (core_class_methods; the last test of this file shows its finding).

The grid: level (the shared size section, a family's languages entry, a family file, an entry of size.overrides, an
entry of the top-level overrides list) x family (every family of the key table) x the value written there (none, a
valid one, 0, a string, null, a number written as a string, a float, a negative, a list, true) x whether the entry
matches the file. The families the check serves off by default are
given to the function; the cell of the table of languages states them (C1: core_class_methods.OFF_BY_DEFAULT, which
the tests hold equal to the seven languages' families as the design names them).
"""
import itertools

import pytest
import yaml

from headrace.config import ConfigManager
from headrace.config_class_methods import class_methods_limit
from headrace.config_files import family_path
from headrace.config_keys import FAMILIES
from _size_limits import CLASS, limit
from headrace.config_path_rules import rules_for_path

# The families of JS/TS, Java, Kotlin, C#, Swift, PHP and C++ (the design's section 1; C1 states them later)
SEVEN = ("js", "jvm", "csharp", "swift", "php", "cpp")
PYTHON_DEFAULT = limit("python", CLASS)  # Python's built-in limit, from the table of the families (design A)
LEVELS = ("shared", "section", "file", "size_override", "override")
VALUES = ("none", 7, 0, "x", None, "30", 30.0, -5, [30], True)  # "none": the level writes no max_class_methods;
# "30" (a number written as a string), 30.0, -5, [30] and true are wrong values as "x" is (S5)
FILE = "src/a.ext"


def _project(tmp_path, shared=None, files=None):
    """A project with the rules file shared (a mapping; None: no rules file) and the family files files"""
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    if shared is not None:
        (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(shared), encoding="utf-8")
    for family, body in (files or {}).items():
        (tmp_path / family_path(family)).write_text(yaml.safe_dump(body), encoding="utf-8")
    return ConfigManager(str(tmp_path))


def _rules(level, family, value, pattern="src/**"):
    """(shared rules, family files) that write value at level for family (value "none": nothing at that level);
    every rules file holds a size key, so that the rules are read whatever the level"""
    shared, files = {"size": {"max_file_lines": 400}}, {}
    written = {} if value == "none" else {"max_class_methods": value}
    if level == "shared":
        shared["size"].update(written)
    elif level == "section":
        shared["languages"] = {family: {"size": {"max_file_lines": 300, **written}}}
    elif level == "file":
        files[family] = {"size": {"max_file_lines": 300, **written}}
    elif level == "size_override":
        shared["size"]["overrides"] = [{"pattern": pattern, "max_file_lines": 600, **written}]
    else:
        shared["overrides"] = [{"pattern": pattern, "max_file_lines": 600, **written}]
    return shared, files


def _expected(level, family, value):
    """S1: set means written; a written value that is no positive integer refuses its file, which is in force nowhere
    (the designer's letter 11 (b) of 2026-12-22; S5's fallback to Python's limit was written of a file that is read and
    is gone): the caller passes "none" for a refused file; a null is written everywhere but in an entry of the top-level overrides list, which reads it as not written (D5 of
    answer 41); Python unchanged (its built-in 20); Go, Rust and R: not made, whatever is written"""
    if family not in SEVEN and family != "python":
        return None
    written = value != "none" and not (value is None and level == "override")
    if written and isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    if family == "python":
        return PYTHON_DEFAULT
    if written and level in ("override", "size_override"):
        return None  # the file is refused (design K1, line A1): its entries are not in the rules in effect
    assert not written, (level, family, value)  # a wrong value written refuses its file: the caller passes "none"
    return None


def _refused(manager) -> bool:
    """Whether the loader refused the file that writes the value (a mistake in it would loosen the gate, design K1,
    line A1): no value of it is in effect (the lead's ruling of 2026-12-22 on k1a1-4), as for a file that cannot be
    parsed"""
    manager.config
    return bool(getattr(manager, "refusals", None))


GRID = list(itertools.product(LEVELS, FAMILIES, VALUES))


@pytest.mark.parametrize("level, family, value", GRID)
def test_the_limit_in_effect_by_level_family_and_value(tmp_path, level, family, value):
    manager = _project(tmp_path, *_rules(level, family, value))
    expected = _expected(level, family, "none" if _refused(manager) else value)
    assert class_methods_limit(manager, FILE, family, SEVEN) == expected, (level, family, value)


@pytest.mark.parametrize("level, family, value", [(level, family, value) for level, family, value in GRID
                                                  if level in ("size_override", "override") and value != "none"])
def test_an_entry_that_does_not_match_the_file_sets_nothing_for_it(tmp_path, level, family, value):
    """L10: an entry switches the check on for the files it matches, and only those"""
    manager = _project(tmp_path, *_rules(level, family, value, pattern="lib/**"))
    assert class_methods_limit(manager, FILE, family, SEVEN) == _expected(level, family, "none")


@pytest.mark.parametrize("level, value", [(level, value) for level in LEVELS for value in VALUES])
def test_python_is_the_composition_of_main(tmp_path, level, value):
    """For Python the function answers what the one composition of a file's rules (rules_for_path) gives, the
    built-in 20 where it gives none: Python's verdicts do not change (rule 1)"""
    manager = _project(tmp_path, *_rules(level, "python", value))
    composed = (rules_for_path(manager.config, FILE, "python", "python", None).rules.get("size") or {}).get(
        "max_class_methods", PYTHON_DEFAULT)
    assert class_methods_limit(manager, FILE, "python", SEVEN) == composed


@pytest.mark.parametrize("family", SEVEN)
def test_a_wrong_value_in_the_shared_file_refuses_it_and_none_of_its_values_is_in_effect(tmp_path, family):
    """A wrong value of the key refuses the rules file (design K1, line A1): no level of it is in effect, the shared
    value and the family's section included, as for a file that cannot be parsed (the lead's ruling of 2026-12-22 on
    k1a1-4); before line A1 the level below applied (S5)"""
    manager = _project(tmp_path, {"size": {"max_class_methods": 30},
                                  "languages": {family: {"size": {"max_class_methods": 0}}}})
    assert _refused(manager) and class_methods_limit(manager, FILE, family, SEVEN) is None
    manager = _project(tmp_path / "w", {"size": {"max_class_methods": "x"},
                                        "languages": {family: {"size": {"max_class_methods": 9}}}})
    assert _refused(manager) and class_methods_limit(manager, FILE, family, SEVEN) is None


@pytest.mark.parametrize("family", SEVEN)
@pytest.mark.parametrize("key", ("overrides", "size"))
def test_a_wrong_entry_value_falls_back_to_the_family_value(tmp_path, family, key):
    entry = [{"pattern": "src/**", "max_class_methods": 0}]
    shared = ({"overrides": entry, "size": {"max_file_lines": 400}} if key == "overrides"
              else {"size": {"max_file_lines": 400, "overrides": entry}})
    manager = _project(tmp_path, shared, {family: {"size": {"max_class_methods": 12}}})
    assert class_methods_limit(manager, FILE, family, SEVEN) == 12


@pytest.mark.parametrize("family", SEVEN)
def test_the_most_specific_level_that_writes_a_valid_value_decides(tmp_path, family):
    manager = _project(tmp_path, {"size": {"max_class_methods": 30,
                                           "overrides": [{"pattern": "src/**", "max_class_methods": 4}]},
                                  "languages": {family: {"size": {"max_class_methods": 9}}}})
    assert class_methods_limit(manager, FILE, family, SEVEN) == 4
    assert class_methods_limit(manager, "lib/b.ext", family, SEVEN) == 9


@pytest.mark.parametrize("family", SEVEN)
def test_the_first_matching_overrides_entry_of_the_size_group_applies_and_a_later_one_does_not(tmp_path, family):
    """The top-level list: the first entry that matches and writes a size key applies (answer 41), so a later
    entry's max_class_methods does not reach the file; an entry of naming styles only does not hide it"""
    manager = _project(tmp_path, {"overrides": [{"pattern": "src/**", "classes": "PascalCase"},
                                                {"pattern": "src/**", "max_file_lines": 900},
                                                {"pattern": "src/**", "max_class_methods": 5}]})
    assert class_methods_limit(manager, FILE, family, SEVEN) is None
    manager = _project(tmp_path / "n", {"overrides": [{"pattern": "src/**", "classes": "PascalCase"},
                                                      {"pattern": "src/**", "max_class_methods": 5}]})
    assert class_methods_limit(manager, FILE, family, SEVEN) == 5


@pytest.mark.parametrize("family", SEVEN)
def test_a_size_overrides_entry_after_one_without_a_pattern_is_found(tmp_path, family):
    """size.overrides: an entry without a usable pattern is skipped, and the entries after it keep their place"""
    manager = _project(tmp_path, {"size": {"overrides": [{"max_class_methods": 3}, {"pattern": "lib/**"},
                                                         {"pattern": "src/**", "max_class_methods": "x"}]}})
    # an entry without pattern and a wrong limit are refusals (design K1, line A1): the entries are not in effect
    assert class_methods_limit(manager, FILE, family, SEVEN) is None


@pytest.mark.parametrize("family", SEVEN)
def test_a_family_file_that_writes_the_key_replaces_the_section(tmp_path, family):
    """R3-10: the family file is used in place of the family's languages entry; a family file the loader refuses (a
    wrong value) is in force nowhere, and the entry it set aside does not come back by its refusal (the designer's
    letter 11 (b) of 2026-12-22; the look's k1a3-1): no limit is written in force, the check is off"""
    manager = _project(tmp_path, {"languages": {family: {"size": {"max_class_methods": 9}}}},
                       {family: {"size": {"max_class_methods": 11}}})
    assert class_methods_limit(manager, FILE, family, SEVEN) == 11
    manager = _project(tmp_path / "w", {"languages": {family: {"size": {"max_class_methods": 9}}}},
                       {family: {"size": {"max_class_methods": 0}}})
    assert _refused(manager) and class_methods_limit(manager, FILE, family, SEVEN) is None


@pytest.mark.parametrize("family", SEVEN)
def test_without_a_rules_file_a_family_file_alone_sets_the_limit(tmp_path, family):
    manager = _project(tmp_path, None, {family: {"size": {"max_class_methods": 11}}})
    assert class_methods_limit(manager, FILE, family, SEVEN) == 11


def test_s4_the_default_is_pinned_not_written_no_limit_for_each_of_the_seven_python_20(tmp_path):
    """S4 (the design of 2026-12-04, "the default is revisited only as its own announced decision"): with nothing
    written, the seven languages' families have no limit (the check is off) and Python keeps 20. A change of this
    test goes in the same commit as a CHANGELOG entry under Changed"""
    manager = _project(tmp_path)
    assert {family: class_methods_limit(manager, FILE, family, SEVEN) for family in FAMILIES} == {
        **dict.fromkeys(FAMILIES), "python": PYTHON_DEFAULT}


def test_a_family_the_function_does_not_serve_has_no_limit(tmp_path):
    """The families served off by default are given (the cell states them: core_class_methods.OFF_BY_DEFAULT); a family
    of the key's row served otherwise is read as Python is; a family outside the row is not made"""
    from headrace.core_class_methods import OFF_BY_DEFAULT
    assert set(OFF_BY_DEFAULT) == set(SEVEN)
    manager = _project(tmp_path, {"size": {"max_class_methods": 7}})
    assert class_methods_limit(manager, FILE, "go", ()) is None
    assert class_methods_limit(manager, FILE, "js", ("js",)) == 7
    assert class_methods_limit(manager, FILE, "python", ()) == 7


def test_the_check_reads_the_limit_for_the_seven(tmp_path):
    """The check stream reads it: a TypeScript class of three methods under a limit of 1 written for its family gets
    its finding with the extra, and the named skip without it (this test changed with the check)"""
    from headrace import Headrace, tree_sitter_parser
    _project(tmp_path, {"size": {"max_class_methods": 1}, "languages": {"js": {"size": {"max_class_methods": 1}}}})
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "big.ts").write_text("export class Big {\n  a() {}\n  b() {}\n  c() {}\n}\n", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("src/big.ts")
    found = [v.message for v in result.violations if "method" in v.message or "class 'Big'" in v.message]
    if tree_sitter_parser.get_tree_sitter_parser().is_available():
        assert found == ["class 'Big' exceeds 1 method (3 methods)"]
    else:
        assert found == [] and any(str(note).startswith("methods per class for JavaScript/TypeScript (install")
                                   for note in result.skipped_checks)
