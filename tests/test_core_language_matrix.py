"""core_language_matrix: the language-by-check matrix with the engine of every cell, read from the program's facts
(the designer's reply 12, Q3 item 6: "generated from the languages table into the documents"; no maturity label).
The rows are every check of the product, the columns every family of the table of languages, and each cell an engine
word of the closed vocabulary or the words of a check not made for the language. The script that writes it into
docs/LANGUAGES.md is held by tests/test_language_matrix.py."""
import re

from headrace import core_findings
from headrace import core_language_matrix as language_matrix
from headrace.language_checks import (CELLS, CHECK_NAMES, FILE_NAME, LINE_COUNT, R_SECTION_CELLS, R_SECTION_CHECKS,
                                    PYTHON_LEXER, TREE_SITTER)
from headrace.language_table import AST, FAMILY_ROWS, OWN, PROGRAM, READER, ROW


def _table() -> list:
    """The rows (lists of stripped cells) of the matrix the module writes, its header first"""
    lines = language_matrix.matrix().splitlines()
    return [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines[:1] + lines[2:]]


def _product_checks() -> list:
    """Every check of the product: the checks of the table of languages, those of the r section, every check a kind
    of finding names, and every kind no check makes but the kinds of a check that could not look at its file"""
    checks = list(CHECK_NAMES) + list(R_SECTION_CHECKS)
    checks += [check for kind in core_findings.KINDS for check in kind.runs_as if check not in checks]
    return checks + [kind.name for kind in _kinds_of_their_own()]


def _kinds_of_their_own() -> list:
    """The kinds no check of the table of languages makes, but the kinds of a check that could not look at its file"""
    return [kind for kind in core_findings.KINDS if not kind.runs_as and kind.name not in core_findings.FULL_TYPES]


def _expected_engine(check: str, language: str):
    """The engine of a cell as the program's tables state it (the test's own reading of them)"""
    if check in CHECK_NAMES:
        return CELLS[(language, check)].engine
    if check in R_SECTION_CHECKS:
        return OWN if R_SECTION_CELLS[(language, check)] == OWN else None
    if ROW[language].family not in core_findings.languages(check):
        return None
    engine = core_findings.BY_NAME[check].engine
    return ROW[language].reader if engine == READER else engine


def _expected_cell(check: str, language: str) -> str:
    """A cell's engine words: the engine word, or the engine word of each part where the parts' engines differ (its
    remarks are held by runs: tests/test_core_language_matrix_runs.py)"""
    words = language_matrix.ENGINE_WORDS
    parts = CELLS[(language, check)].parts if check in CHECK_NAMES else ()
    text = "; ".join(f"{name}: {words[engine]}" for name, engine in parts) if parts else \
        words[_expected_engine(check, language)]
    return text


def test_every_check_of_the_product_has_a_row():
    """A new check of the table of languages, of the r section or a new kind of finding without a row fails here.
    Mutant: the module leaves out the kinds no check makes"""
    assert list(language_matrix.checks()) == _product_checks()
    assert len(_table()) == 1 + len(_product_checks())


def test_the_columns_are_the_families_and_nothing_else():
    """No maturity column, no other column: the check and one column per family, in the table's order"""
    assert _table()[0] == ["Check"] + [", ".join(ROW[name].title for name in family.languages)
                                       for family in FAMILY_ROWS]


def test_every_cell_states_the_engine_the_program_holds():
    """Each cell is the engine word of the program's cell (the closed vocabulary) with the program's remark, for every
    check and family. Mutant: the module reads the kinds no check makes as not made everywhere"""
    for check, row in zip(_product_checks(), _table()[1:]):
        assert len(row) == 1 + len(FAMILY_ROWS), row
        for family, cell in zip(FAMILY_ROWS, row[1:]):
            expected = {_expected_cell(check, language) for language in family.languages}
            assert len(expected) == 1, (check, family.name)
            words = expected.pop()
            for part in _language_parts(cell, family):  # a family whose languages' remarks differ: each language's
                assert part == words or part.startswith(words + " ("), (check, family.name, cell)


def test_every_cell_is_an_engine_word():
    """The vocabulary is closed: the words of Python's ast, Headrace's own reader, tree-sitter with the extra, the
    project's own program, and the words of a check not made for the language; nothing else (no opinion word)"""
    assert set(language_matrix.ENGINE_WORDS) == {AST, OWN, TREE_SITTER, PYTHON_LEXER, LINE_COUNT, FILE_NAME,
                                                     PROGRAM, None}
    words = tuple(language_matrix.ENGINE_WORDS.values())
    for row in _table()[1:]:
        for cell in row[1:]:
            for part in cell.split("; "):
                part = part.split(": ", 1)[1] if part.split(": ", 1)[0] in _TITLES else part
                part = part.split(": ", 1)[1] if part.split(": ", 1)[0] in _PART_NAMES else part
                assert any(part == word or part.startswith(word + " (") for word in words), cell


_PART_NAMES = {name for cell in CELLS.values() for name, _ in cell.parts}
# The titles a family's cell names its languages by where their texts differ (core_language_matrix.family_cell; the
# Java and Kotlin kinds of queue row KN-1 differ)
_TITLES = {ROW[name].title for family in FAMILY_ROWS for name in family.languages}


def _language_parts(cell: str, family) -> list:
    """A family's cell as its languages' texts: the cell itself where they agree, else each "<title>: <text>" part's
    text (each language's text holds no "; <title>: ")"""
    prefixes = [f"{ROW[name].title}: " for name in family.languages]
    if len(family.languages) < 2 or not cell.startswith(prefixes[0]):
        return [cell]
    parts, rest = [], cell
    for index, prefix in enumerate(prefixes):
        assert rest.startswith(prefix), (cell, prefix)
        rest = rest[len(prefix):]
        end = rest.find("; " + prefixes[index + 1]) if index + 1 < len(prefixes) else len(rest)
        parts.append(rest[:end])
        rest = rest[end + 2:]
    return parts


def test_every_kind_of_its_own_states_an_engine_of_the_closed_vocabulary():
    """The invariant of ruling 2 (second look L5): every kind no check makes has its engine on its row, one of the
    reader of the file's language, Python's ast or the project's own program; a new kind with its engine passes here
    without an edit (the snapshot below names the three of today)"""
    assert all(kind.engine in {READER, AST, PROGRAM} for kind in _kinds_of_their_own())
    assert all(kind.engine is None for kind in core_findings.KINDS if kind.runs_as)


def test_every_kind_of_its_own_has_its_engine_as_data():
    """A kind no check of the table of languages makes states its engine on its row (the lead's ruling 2 of
    2026-12-01): a new kind without one fails here. Mutant: second_opinion's engine left out"""
    engines = {kind.name: kind.engine for kind in _kinds_of_their_own()}
    assert engines == {"dependency_cycle": READER, "parse_error": READER, "second_opinion": PROGRAM}, \
        "a snapshot of today's three: a new kind of its own adds its name and engine here"
    assert all(kind.engine is None for kind in core_findings.KINDS if kind.runs_as)


def test_the_forbidden_patterns_cell_states_each_part_where_the_engines_differ():
    """Python's dangerous calls read its ast and its custom patterns the lines its one lexer masks
    (checkers/dangerous_calls/python._found_python, python_syntax.mask_python); every other language reads both with
    Headrace's own reader, one engine, so its cell has no parts (the lead's ruling 3 of 2026-12-01). Mutant: Python's
    custom patterns stated as ast"""
    assert CELLS[("python", "forbidden patterns")].parts == (("dangerous calls", AST), ("custom patterns", PYTHON_LEXER))
    assert {language for (language, _), cell in CELLS.items() if cell.parts} == {"python"}
    assert all(cell.engine == OWN for (language, check), cell in CELLS.items()
               if check == "forbidden patterns" and language != "python")


def test_a_family_whose_languages_differ_names_each():
    """One word where the family's languages agree; each language's title and word where they do not"""
    assert language_matrix.family_cell({"java": "a", "kotlin": "a"}) == "a"
    assert language_matrix.family_cell({"javascript": "a", "typescript": "b"}) == \
        "JavaScript: a; TypeScript: b"


def test_every_remark_of_a_cell_is_one_the_program_states():
    """The words in parentheses after an engine are the program's: a remark of REMARKS, the shapes a check does not
    measure (UNMEASURED_BY_CHECK), or what a check that reads no syntax reads of the code (CODE_READ_BY). Mutant: an opinion word after an
    engine"""
    from headrace.language_checks import CODE_READ_BY, REMARKS, UNMEASURED_BY_CHECK, UNMEASURED_SHAPES
    stated = set(REMARKS.values()) | {language_matrix.READS_TOO.format(words=words)
                                      for table in CODE_READ_BY.values() for words in table.values()}
    stated |= {"not measured: " + ", ".join(UNMEASURED_SHAPES[language][shape] for shape in shapes)
               for table in UNMEASURED_BY_CHECK.values() for language, shapes in table.items()}
    # a check off by default says so with its key (the designer's "available, off by default", NS7 A)
    from headrace.language_checks import DEFAULT_OFF
    stated |= {language_matrix.OFF_BY_DEFAULT.format(key=key) for key in DEFAULT_OFF.values()}
    # the predicate of test code a check that leaves it out uses (TEST_CODE, the designer's answer 11e of 2026-12-07)
    # and the rows of the designer's answer 12 (b) of 2026-12-08 in the words of what each check leaves out
    from headrace.language_checks import TEST_CODE_LEFT_OUT
    stated |= {language_matrix.FORMS.get(check, TEST_CODE_LEFT_OUT).format(predicate)
               for check, table in language_matrix.TEST_CODE_ROWS.items() for predicate in table.values()}
    for row in _table()[1:]:
        for cell in row[1:]:
            for part in cell.split("; "):
                if " (" in part:
                    assert all(remark in stated for remark in re.findall(r" \(([^()]*)\)", part)), cell
