"""The comparisons with a language name that a fact of the table of languages says exactly now ask the table (the
designer's answer 9 of 2026-12-07, step 2, the sites where the fact already exists: stream lang-guard-1).

For each repaired site: the answer is the one main 5550086a's comparison gave, for every name of the table (and the
values outside it where the site takes them), and a row or a family row changed at run time changes the answer
(the table decides, not a literal beside the code).
"""
import pytest

from headrace import language_table
from headrace.language_table import FAMILY_ROWS, ROWS
from headrace import tree_sitter_parser

NAMES = tuple(row.name for row in ROWS)
_JS_TS = ("javascript", "typescript")


def _main_label(language):
    """too_large_warning's label on main 5550086a"""
    return "JavaScript/TypeScript" if language in _JS_TS else {row.name: row.title for row in ROWS}[language]


@pytest.mark.parametrize("language", NAMES)
def test_too_large_warning_names_the_label_main_named(language):
    label = _main_label(language)
    assert tree_sitter_parser.too_large_warning(language, True) == (
        f"function length for {label} (file larger than {tree_sitter_parser.TREE_SITTER_MAX_KB_ENV}); "
        f"duplicate bodies for {label} (file larger than {tree_sitter_parser.TREE_SITTER_MAX_KB_ENV})")


def test_too_large_warning_asks_the_rows_label(monkeypatch):
    """Mutant: the label is the title again for every language but JS/TS (a literal beside the code)"""
    monkeypatch.setitem(language_table.ROW, "go", language_table.ROW["go"]._replace(label="Go label"))
    assert "function length for Go label " in tree_sitter_parser.too_large_warning("go", False)
    with pytest.raises(KeyError):
        tree_sitter_parser.too_large_warning("cobol", False)


def test_the_families_are_the_rows():
    """Held beside the repairs: every family row's languages are the rows of the family, so a family asked of the
    table answers as the comparison of the family's name did"""
    assert all(family.languages == tuple(row.name for row in ROWS if row.family == family.name)
               for family in FAMILY_ROWS)


# The values language_family takes: the names, the families, titles, aliases, no name at all and unhashable values
# (main's `language in JS_TS_LANGUAGES` answered a list or a dict without raising)
FAMILY_VALUES = NAMES + tuple(family.name for family in FAMILY_ROWS) + tuple(row.title for row in ROWS) + (
    "", None, "jsx", "tsx", "c_sharp", "JavaScript", "cobol", 1, ("javascript",), ["java"], {})


def _main_family(language):
    """language_family on main 5550086a"""
    if language in _JS_TS:
        return "js"
    if language in ("java", "kotlin"):
        return "jvm"
    return language


@pytest.mark.parametrize("value", FAMILY_VALUES, ids=repr)
def test_language_family_answers_as_main(value):
    """Mutant: the row asked without the isinstance guard (a list or a dict raises TypeError where main answered)"""
    from headrace.languages import language_family
    assert language_family(value) == _main_family(value)


def test_language_family_asks_the_row(monkeypatch):
    """Mutant: language_family compares with the family subsets again (a literal beside the code)"""
    from headrace.languages import language_family
    monkeypatch.setitem(language_table.ROW, "go", language_table.ROW["go"]._replace(family="jvm"))
    assert language_family("go") == "jvm"


def test_the_two_family_subsets_are_the_family_rows_languages():
    """JS_TS_LANGUAGES and JVM_LANGUAGES are the family rows' languages, not a second filter of the rows by a family's
    name (mutant: either is computed again by `row.family == ...`)"""
    from headrace import languages
    assert languages.JS_TS_LANGUAGES is language_table.FAMILY_ROW["js"].languages
    assert languages.JVM_LANGUAGES is language_table.FAMILY_ROW["jvm"].languages
    assert languages.JS_TS_LANGUAGES == _JS_TS and languages.JVM_LANGUAGES == ("java", "kotlin")


@pytest.fixture
def go_project_with_python(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/x\n\ngo 1.21\n")
    (tmp_path / "main.go").write_text("package main\n\nfunc Main() {}\n")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("def f():\n    return 1\n")
    return tmp_path


def test_scanned_languages_adds_a_named_every_scan_family(go_project_with_python):
    """As main: a Go project with a Python file gains the Python family only when the template names it"""
    from headrace import Headrace
    from headrace.config_infer_families import scanned_languages
    guard = Headrace(str(go_project_with_python))
    assert scanned_languages(guard, "python_standard").languages == ("go", "python")
    assert scanned_languages(guard, "go_standard").languages == ("go",)
    assert scanned_languages(guard, None).languages == ("go",)


def test_scanned_languages_asks_the_every_scan_families(go_project_with_python, monkeypatch):
    """Mutant: the families are named by the literal ("python", "js") again, not EVERY_SCAN_FAMILIES of the table"""
    from headrace import Headrace
    from headrace.config_infer_families import scanned_languages
    monkeypatch.setattr(language_table, "EVERY_SCAN_FAMILIES", ("js",))
    assert scanned_languages(Headrace(str(go_project_with_python)), "python_standard").languages == ("go",)
