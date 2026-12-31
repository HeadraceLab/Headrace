"""The documents' language tables say the same as the list of languages, cell by cell (stage S0, brief b; the plan's conformance suite,
"for each language ... the documents' table says the same"), generated from tests/conformance/languages.py.

The tables: the GUIDE's table of supported languages (extensions, detection basis, checks) and its feature table
("Applies to"); CONFIG.md's and docs/API.md's tables of languages and families; CONFIG.md's size table ("Applies to")
and its naming defaults (the table of eight families and the sentences of C++ and R). A cell names a language by its
title (JS/TS for JavaScript and TypeScript); "with the `tree-sitter` extra" qualifies the languages named after the
languages whose engine is Python's ast or Headrace's own reader. Where a document says otherwise today, the case is a
named exception (EXCEPTIONS) with the fact; no document is changed in S0."""
import re
from pathlib import Path

import pytest

from conformance import languages as listed
from headrace.language_checks import README_UNNAMED_CHECKS, engine
from headrace.languages import LANGUAGE_NAMES

ROOT = Path(__file__).resolve().parent.parent
TREE_SITTER_WORDS = "with the `tree-sitter` extra"
_TITLE = {row.title: row.name for row in listed.ROWS}
_NAMED = re.compile(r"(?<![\w+#/])(JS/TS|C\+\+|C#|JavaScript|TypeScript|Python|Kotlin|Swift|Java|Rust|PHP|Go|R)"
                    r"(?![\w+#/])")

# One reason in one column is one test with one strict xfail (the lead's ruling; review finding 15)
# EXCEPTIONS derives its strict expected failures from README_UNNAMED_CHECKS of src/headrace/language_checks.py; an entry
# is added only by the lead, with a reason, seen by an independent look (L2), and is written there.
EXCEPTIONS = {key: reason for key, reason in ((("readme-" + check.replace(" ", "-"),), reason)
                                      for check, reason in README_UNNAMED_CHECKS.items())}


def _case(key, *values):
    marks = [pytest.mark.xfail(strict=True, reason=EXCEPTIONS[key])] if key in EXCEPTIONS else []
    return pytest.param(*values, id="-".join(map(str, values)), marks=marks)


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _table(text: str, header: str) -> list:
    """The rows (lists of stripped cells) of the Markdown table whose header line starts with header"""
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith(header))
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def _languages_named(text: str) -> list:
    """The languages a cell names, in order (JS/TS as JavaScript and TypeScript)"""
    found = []
    for title in _NAMED.findall(text):
        found += ["javascript", "typescript"] if title == "JS/TS" else [_TITLE[title]]
    return found


def _runs(check: str) -> set:
    return {row.name for row in listed.ROWS if engine(row.name, check) is not None}


def _says_the_list(cell: str, check: str) -> None:
    """The languages a cell names are those the check runs for, and the tree-sitter ones come after the others,
    behind the qualifier"""
    named = _languages_named(cell)
    assert set(named) == _runs(check), cell
    tree_sitter = [name for name in named if engine(name, check) == listed.TREE_SITTER]
    if tree_sitter:
        assert TREE_SITTER_WORDS in cell, cell
        first = named.index(tree_sitter[0])
        assert all(engine(name, check) == listed.TREE_SITTER for name in named[first:]), cell
    else:
        assert TREE_SITTER_WORDS not in cell, cell


# ---------- The GUIDE's table of supported languages ----------

def _readme_rows() -> dict:
    rows = _table(_text("docs/GUIDE.md"), "| Language | Extensions | Detection basis | Checks |")
    return {_TITLE[cells[0]]: cells for cells in rows}


def test_the_readme_table_has_a_row_per_language():
    assert list(_readme_rows()) == list(LANGUAGE_NAMES)


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_the_readme_table_states_the_extensions_and_markers(language):
    _, extensions, detection, _ = _readme_rows()[language]
    row = listed.BY_NAME[language]
    assert set(re.findall(r"`(\.[^`]+)`", extensions)) == set(row.extensions)
    # the markers: the backticked names outside parentheses (which say where a marker comes in the order, naming
    # other languages' markers), extensions left out
    outside = re.sub(r"\([^()]*\)", "", detection)
    assert {token for token in re.findall(r"`([^`]+)`", outside) if not token.startswith(".")} == set(row.markers)


# The phrase of the GUIDE's Checks cells that names each check of the list
README_CHECK_WORDS = {"layer dependencies": "layer dependencies", "naming": "naming",
                      "duplicate names": "duplicate detection", "duplicate bodies": "duplicate bodies",
                      "file length": "file length", "function length": "function length",
                      "methods per class": "methods per class", "test-file check": "test-file check",
                      "forbidden patterns": "forbidden patterns", "unused imports": "unused imports",
                      "nesting depth": "nesting depth"}


@pytest.mark.parametrize("language,check", [_case(("readme-checks", language, check), language, check)
                                            for language in LANGUAGE_NAMES for check in listed.CHECK_NAMES])
def test_the_readme_table_names_each_check_that_runs_and_no_other(language, check):
    """Duplicate bodies included (S0 B-2)"""
    cell = _readme_rows()[language][3].lower()
    assert (README_CHECK_WORDS[check] in cell) == (engine(language, check) is not None)


# The words of the GUIDE's Checks cell that follow a check measured per function, by the engine of its cell in the
# table of languages (S0 B-2: duplicate bodies taken from the table, as function length is)
ENGINE_WORDS = {listed.AST: "", listed.TREE_SITTER: " " + TREE_SITTER_WORDS, listed.OWN: " from Headrace's own reader"}
FUNCTION_CHECK_WORDS = {"function length": "function length (lines)", "duplicate bodies": "duplicate bodies",
                        "nesting depth": "nesting depth"}


@pytest.mark.parametrize("language,check", [(language, check) for language in LANGUAGE_NAMES
                                            for check in FUNCTION_CHECK_WORDS])
def test_the_readme_table_says_how_each_function_check_is_made(language, check):
    """Mutant: R's duplicate bodies without the words of its engine"""
    cell = _readme_rows()[language][3]
    words = FUNCTION_CHECK_WORDS[check]
    start = cell.lower().index(words) + len(words)
    remark = listed.CELLS[(language, check)].remark  # the cell's own words beside its engine (R's braces, N4)
    expected = ENGINE_WORDS[engine(language, check)] + (f" ({remark})" if remark else "")
    assert cell[start:].split(",")[0].rstrip() == expected, cell


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_the_engine_words_occur_in_the_readme_cell_only_after_the_checks_they_qualify(language):
    """Each engine's words occur in the whole cell as often as the function checks measured with that engine (main's
    check of the whole cell, kept beside the one above: review finding 4). Mutant: a stray engine phrase after
    another check"""
    cell = _readme_rows()[language][3]
    # methods per class of the seven languages of the class walk is made with tree-sitter too (class-methods-check)
    qualified = (*FUNCTION_CHECK_WORDS, "methods per class")
    for used, words in ((listed.TREE_SITTER, TREE_SITTER_WORDS), (listed.OWN, "Headrace's own reader")):
        assert cell.count(words) == sum(engine(language, check) == used for check in qualified), cell


# ---------- The GUIDE's feature table, "Applies to" ----------

# The feature row of each check, and the clause of the row's cell when one cell holds several checks
FEATURE_OF = {"layer dependencies": ("Layer dependencies", None), "naming": ("Naming", None),
              "duplicate names": ("Duplicate detection", None), "duplicate bodies": ("Duplicate bodies", None),
              "file length": ("Size limits", "File length (lines):"),
              "function length": ("Size limits", "function length (lines):"),
              "methods per class": ("Size limits", "methods per class:"),
              "nesting depth": ("Size limits", "nesting depth:"),
              "test-file check": ("Test-file check", None), "forbidden patterns": ("Forbidden patterns", None),
              "unused imports": ("Unused imports", None)}


def _clause(cell: str, start) -> str:
    if start is None:
        return cell
    return cell.split(start, 1)[1].split(";")[0] if start != "function length (lines):" else \
        cell.split(start, 1)[1].split("; methods per class")[0]


@pytest.mark.parametrize("check", [_case(("feature", check), check) for check in listed.CHECK_NAMES])
def test_the_readme_feature_table_applies_each_check_to_the_languages_it_runs_for(check):
    rows = {cells[0]: cells[-1] for cells in _table(_text("docs/GUIDE.md"), "| Feature | Description | Applies to |")}
    feature, start = FEATURE_OF[check]
    _says_the_list(_clause(rows[feature], start), check)


# ---------- The tables of languages and families ----------

@pytest.mark.parametrize("document", ["CONFIG.md", "docs/API.md"])
def test_the_family_tables_give_each_language_its_family(document):
    rows = _table(_text(document), "| Languages | Family |")
    found = {_TITLE[title.strip()]: family.strip("`") for titles, family in rows for title in titles.split(",")}
    assert found == {row.name: row.family for row in listed.ROWS}


# ---------- CONFIG.md's size table ----------

SIZE_KEYS = {"file length": "`max_file_lines`", "function length": "`max_function_lines`",
             "methods per class": "`max_class_methods`", "nesting depth": "`max_nesting`"}


@pytest.mark.parametrize("check", [_case(("size", check), check) for check in SIZE_KEYS])
def test_the_size_table_applies_each_limit_to_the_languages_it_runs_for(check):
    rows = {cells[0]: cells[-1] for cells in _table(_text("CONFIG.md"), "| Field | Default | Applies to |")}
    _says_the_list(rows[SIZE_KEYS[check]], check)
    # the cell's own words beside its engine, from the table of languages (R's braces only for the nesting depth, N4)
    for language in LANGUAGE_NAMES:
        remark = listed.CELLS[(language, check)].remark
        assert not remark or remark in rows[SIZE_KEYS[check]], (language, check)


# ---------- CONFIG.md's naming defaults ----------

def _naming_table() -> dict:
    """(language, key) -> the style a cell of the naming defaults table states (None: not checked; absent: —)"""
    text = _text("CONFIG.md")
    header = next(line for line in text.splitlines() if line.startswith("| Item | Python projects |"))
    columns = [cell.strip().removesuffix(" projects") for cell in header.strip("|").split("|")][1:]
    found = {}
    for cells in _table(text, "| Item | Python projects |"):
        key = cells[0].strip("`")
        for column, cell in zip(columns, cells[1:]):
            for language in _languages_named(column):
                if cell != "—":
                    found[(language, key)] = None if cell.startswith("Not checked") else \
                        re.match(r"`([^`]+)`", cell).group(1)
    return found


def _naming_sentences(language: str) -> dict:
    """key -> the style the sentence of C++ or R defaults states (None: not checked)"""
    start = {"cpp": "C++ projects have defaults", "r": "R projects have defaults"}[language]
    text = next(line for line in _text("CONFIG.md").splitlines() if line.startswith(start))
    found = {}
    for key, value in re.findall(r"`(\w+)`(?: \([^)]*\))? is (not checked|`[^`]+`)", text):
        found[key] = None if value == "not checked" else value.strip("`")
    for first, second, value in re.findall(r"`(\w+)` and `(\w+)` are `([^`]+)`", text):
        found[first] = found[second] = value
    for key, value in re.findall(r"`(\w+)`, whose default is `([^`]+)`", text):
        found[key] = value
    return found


def _naming_cases():
    for row in listed.ROWS:
        for key in sorted(row.naming):
            yield _case(("naming", row.name, key), row.name, key)


@pytest.mark.parametrize("language,key", list(_naming_cases()))
def test_the_naming_defaults_state_each_language_s_default(language, key):
    stated = _naming_sentences(language) if language in ("cpp", "r") else _naming_table()
    stated = stated if language in ("cpp", "r") else {k: v for (lang, k), v in stated.items() if lang == language}
    assert key in stated
    assert stated[key] == listed.BY_NAME[language].naming[key]


def test_the_naming_defaults_state_no_key_a_language_lacks():
    for (language, key) in _naming_table():
        assert key in listed.BY_NAME[language].naming, (language, key)
    for language in ("cpp", "r"):
        assert set(_naming_sentences(language)) == set(listed.BY_NAME[language].naming), language


# ---------- The checks of the r section: R only, and the documents say so ----------

def _config_section_14() -> str:
    lines = _text("CONFIG.md").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("## 14. R structure (`r`)"))
    end = next(i for i, line in enumerate(lines) if i > start and line.startswith("## "))
    return "\n".join(lines[start:end])


@pytest.mark.parametrize("language,check", [_case(("r-only", language, check), language, check)
                                            for language in LANGUAGE_NAMES if language != "r"
                                            for check in listed.R_SECTION_CHECKS])
def test_the_documents_say_each_r_section_check_is_r_only(language, check):
    """The cell reads R only, and the documents say so: CONFIG.md's section 14 names the check among the R structure
    checks, the GUIDE's paragraph on the r section names it, and its table of languages names the R structure checks
    in the R row alone"""
    assert listed.R_SECTION_CELLS[(language, check)] == listed.R_ONLY
    assert listed.R_SECTION_CELLS[("r", check)] == listed.OWN
    section = _config_section_14()
    assert "holds the R structure checks" in section and f"`{check}`" in section
    paragraph = next(line for line in _text("docs/GUIDE.md").splitlines()
                     if line.startswith("The `r` section of the rules file adds the R structure checks"))
    assert f"`{check}`" in paragraph
    rows = _readme_rows()
    assert "R structure checks" in rows["r"][3] and "R structure" not in rows[language][3]
