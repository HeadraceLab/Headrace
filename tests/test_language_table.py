"""The table of languages (stage S5 of the structure plan): src/headrace/language_table.py, language_checks.py and
language_suffixes.py. Each language and each family is written once there; these tests hold that the program's other
tables read it (or, where they keep a table of their own keyed by language, agree with it), that every cell of the
checks says whether the check runs and, where it does not, the fact, and that the public names stay importable from
where they were. tests/test_conformance_languages.py holds that no other place writes a list of the languages."""
from pathlib import Path

import pytest

from headrace import language_table, languages
from headrace.language_table import FAMILY_ROWS, ROW, ROWS

ROOT = Path(__file__).resolve().parent.parent


def test_one_row_per_language_and_per_family_in_the_registry_s_order():
    assert tuple(row.name for row in ROWS) == languages.LANGUAGE_NAMES
    assert tuple(row.name for row in FAMILY_ROWS) == languages.FAMILY_NAMES
    for row in ROWS:
        assert row.family == languages.language_family(row.name)
        assert languages.EXTENSION_MAP[row.name] == set(row.extensions)
        assert languages.LANGUAGE_TITLES[row.name] == row.title
    for family in FAMILY_ROWS:
        assert family.languages == tuple(name for name in languages.LANGUAGE_NAMES
                                         if languages.language_family(name) == family.name)


def test_the_checkers_read_the_rows():
    from headrace.checkers.coverage import TestCoverageChecker
    from headrace.checkers.duplication import LANGUAGE_LABELS
    from headrace.checkers.naming import NamingChecker
    for row in ROWS:
        assert NamingChecker.LANGUAGE_DEFAULTS[row.name] == row.naming
        assert NamingChecker.LANGUAGE_DEFAULTS[row.name] is not row.naming  # a copy, as each checker had its own
        assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS[row.name] == list(row.test_patterns)
        assert LANGUAGE_LABELS[row.name] == row.label


def test_the_standard_templates_are_the_families_templates():
    from headrace.rule_ui import RuleUI, template_family
    standard = [template for template in RuleUI.TEMPLATES if template.category == "language"]
    assert {template.name for template in standard} == set(language_table.TEMPLATE_FAMILIES)
    for template in standard:
        assert template_family(template.name) == language_table.TEMPLATE_FAMILIES[template.name]
        if template.naming_language:
            assert ROW[template.naming_language].family == template_family(template.name)
    assert template_family("strict") is None and template_family("django") is None and template_family(None) is None


def test_the_readers_of_the_rows_agree_with_their_own_tables():
    """Each family or language column agrees with the table of the reader that uses it"""
    from headrace.source_masking import _LEXICONS
    from headrace.tree_sitter_parser import TS_LANGUAGE_PACKS
    from headrace.ts_languages import tree_sitter_language
    assert set(TS_LANGUAGE_PACKS) == set(language_table.GRAMMARS)
    assert tuple(language_table.GRAMMAR_ROW) == language_table.GRAMMARS  # one grammar row per grammar (cluster C7)
    for row in ROWS:
        assert (tree_sitter_language(row.name) in row.grammars) == bool(row.grammars)
    assert set(_LEXICONS) == set(language_table.LEXICON_LANGUAGES)
    assert language_table.CHAR_LITERAL_FAMILIES == {languages.language_family(name) for name, lexicon in
                                                    _LEXICONS.items() if lexicon.get("char")}
    from headrace import core_baseline  # records_method_classes: the languages whose reader of owners exists
    assert all(hasattr(core_baseline, f"_owners_{row.name}") == (row.reader == language_table.OWN and
                                                                 row.records_method_classes) for row in ROWS)
    from headrace.checkers import project_tests  # declared_test_locations: the families whose reader of them exists
    assert all(hasattr(project_tests, f"_in_{row.name}_test_location") == row.declared_test_locations
               for row in language_table.FAMILY_ROWS)
    from headrace import content_hash  # test_code_by_content: the families whose rule and reader of test facts exist
    from headrace.checkers import duplication_content
    assert all(hasattr(content_hash, f"_test_code_by_content_{row.name}") == row.test_code_by_content ==
               hasattr(duplication_content, f"_test_facts_{row.name}") for row in language_table.FAMILY_ROWS)
    # generated_rule, root_only_suffixes, module_from_layout: the families whose reader of each exists (cluster C5)
    from headrace import project_map
    from headrace.checkers import base
    for family in FAMILY_ROWS:
        assert hasattr(base, f"_generated_{family.name}") == family.generated_rule, family.name
        assert hasattr(project_map, f"_suffix_roots_{family.name}") == bool(family.root_only_suffixes), family.name
        assert hasattr(project_map, f"_locate_{family.name}_files") == family.module_from_layout, family.name


def test_the_named_subsets_follow_their_rules():
    """Each subset by the program's own facts (no list of names here: the rehearsal of a new language showed that a
    list in a test is one more place to edit)"""
    from headrace.resolution import FAMILY_INDEXES
    every_scan = languages.scan_extensions(())
    assert language_table.OWN_PROJECT_FAMILIES == tuple(
        family for family in languages.FAMILY_NAMES if not languages.family_suffixes(family) <= every_scan)
    assert set(language_table.DISK_INDEX_FAMILIES) == set(FAMILY_INDEXES)
    # the families with sub-projects are those subprojects has roots for, every family with a project of its own
    # among them; the manifest-index families with the disk-index ones are those the resolution context is built from
    from headrace.resolution import MANIFEST_INDEXES, RESOLUTION_INDEXES
    from headrace import subprojects
    assert language_table.SUBPROJECT_FAMILIES == tuple(
        family for family in languages.FAMILY_NAMES if hasattr(subprojects, f"_{family}_roots"))
    assert set(language_table.OWN_PROJECT_FAMILIES) < set(language_table.SUBPROJECT_FAMILIES)
    assert set(language_table.MANIFEST_INDEX_FAMILIES) == set(MANIFEST_INDEXES)
    assert set(language_table.MANIFEST_INDEX_FAMILIES) | set(language_table.DISK_INDEX_FAMILIES) == set(
        RESOLUTION_INDEXES)
    assert not set(language_table.MANIFEST_INDEX_FAMILIES) & set(language_table.DISK_INDEX_FAMILIES)
    assert language_table.GRAMMAR_LANGUAGES == tuple(row.name for row in ROWS if row.grammars)


def _generated_section(title: str) -> str:
    lines = (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
    start = lines.index(f"### Generated {title} files")
    return "\n".join(lines[start + 1:next(i for i in range(start + 1, len(lines)) if lines[i].startswith("#"))])


def test_the_generated_file_rule_of_duplicates_is_the_one_config_md_states():
    """CONFIG.md's section "Generated <language> files" says of each family whether a generated file takes part in
    duplicate detection: GENERATED_OUT_OF_DUPLICATES holds the families whose section says it takes no part"""
    for family in language_table.OWN_PROJECT_FAMILIES:
        section = _generated_section(" and ".join(ROW[name].title for name in language_table.FAMILY_ROW[family].languages))
        out = "takes no part in duplicate detection" in section or "take no part in duplicate detection" in section
        assert out == (family in language_table.GENERATED_OUT_OF_DUPLICATES), family


def test_the_family_subsets_are_read_where_they_select():
    from headrace.checkers.dependency_classify import DISK_INDEX_FAMILIES
    from headrace.content_hash import _CHAR_FAMILIES
    from headrace.subprojects import SUBPROJECT_FAMILIES
    assert DISK_INDEX_FAMILIES is language_table.DISK_INDEX_FAMILIES
    assert _CHAR_FAMILIES is language_table.CHAR_LITERAL_FAMILIES
    assert SUBPROJECT_FAMILIES is language_table.SUBPROJECT_FAMILIES


def test_each_family_with_a_project_of_its_own_has_what_the_dispatch_calls():
    """The scan entry and the family checks are chosen by the table (ProjectScanner._extract_language_symbols,
    DependencyChecker.check, NamingChecker.check call _extract_<family> and _check_<family>): each family of
    OWN_PROJECT_FAMILIES has them, so a new row is pointed here instead of failing at run time (also js's naming)"""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.checkers.naming import NamingChecker
    from headrace.scanner import ProjectScanner
    for family in language_table.OWN_PROJECT_FAMILIES:
        assert callable(getattr(ProjectScanner, f"_extract_{family}", None)), family
        assert callable(getattr(DependencyChecker, f"_check_{family}", None)), family
        assert callable(getattr(NamingChecker, f"_check_{family}", None)), family


def test_how_each_language_is_read():
    assert language_table.read_with("python") == "ast"
    assert language_table.read_with("r") == "Headrace's own reader"
    assert {language_table.read_with(name) for name in languages.LANGUAGE_NAMES if name not in ("python", "r")} == {
        "Headrace's own reader and tree-sitter"}


# main's (ed80b6c4) literal values, held here so that a changed row shows (the review of S5, findings 1 and 6)
MAIN_EXTENSION_ORDER = ["python", "javascript", "typescript", "rust", "go", "java", "swift", "kotlin", "csharp", "cpp",
                        "php", "r"]
MAIN_TITLES = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript", "go": "Go", "java": "Java",
               "kotlin": "Kotlin", "rust": "Rust", "php": "PHP", "csharp": "C#", "swift": "Swift", "cpp": "C++",
               "r": "R"}
MAIN_LABELS = {**MAIN_TITLES, "javascript": "JavaScript/TypeScript", "typescript": "JavaScript/TypeScript"}


def test_the_extension_map_keeps_main_s_order_in_every_dict_built_from_it():
    from headrace.scanner import ProjectScanner
    from headrace.scanning import SUPPORTED_LANGUAGES
    assert sorted(language_table.EXTENSION_ORDER) == sorted(languages.LANGUAGE_NAMES)
    assert list(languages.EXTENSION_MAP) == MAIN_EXTENSION_ORDER
    assert list(SUPPORTED_LANGUAGES) == MAIN_EXTENSION_ORDER
    assert list(ProjectScanner.EXTENSION_MAP) == MAIN_EXTENSION_ORDER


def test_every_title_and_label_is_main_s():
    from headrace.checkers.duplication import LANGUAGE_LABELS
    assert {row.name: row.title for row in ROWS} == MAIN_TITLES == languages.LANGUAGE_TITLES
    assert {row.name: row.label for row in ROWS} == MAIN_LABELS == LANGUAGE_LABELS


_JAVA = "package a;\nclass bad_name { void Bad_Method() {} }\n"


@pytest.mark.parametrize("name", ["jvm", "js", "Java", "cobol"])
def test_a_family_name_or_another_word_given_as_a_language_runs_no_family_code(name):
    """As on main: the naming check and the scan entry are chosen by a language, so a family name ("jvm"), a title or
    an unknown word reaches no family's code (the review of S5, finding 3); the dependency check, which chose by the
    family on main, answers as on main (no layer, no finding)"""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.checkers.naming import NamingChecker
    from headrace.file_info import FileInfo
    from headrace.scanner import ProjectScanner
    assert NamingChecker({}, name).check(_JAVA, "A.java") == []
    scanner = ProjectScanner.__new__(ProjectScanner)
    info = FileInfo(path="A.java", language=name)
    ProjectScanner._extract_language_symbols(scanner, info, _JAVA)
    assert not info.classes and not info.functions
    assert DependencyChecker([{"name": "a", "pattern": "**"}], name).check("A.java", _JAVA, {"files": []}) == []


def test_a_language_of_a_family_runs_its_family_s_code():
    from headrace.checkers.naming import NamingChecker
    assert len(NamingChecker({}, "java").check(_JAVA, "A.java")) == 2
