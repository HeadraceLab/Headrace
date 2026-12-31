"""The checks part of the table of languages (stage S5): src/headrace/language_checks.py. Every cell says whether the
check runs for the language and with which engine, and where it does not, the fact and the note the result carries
(ruling Q10); the program reads the cells where it chooses by them."""
import pytest

from headrace import language_checks, languages
from headrace.language_checks import CELLS, CHECK_NAMES, FILE_NAME, LINE_COUNT, TREE_SITTER
from headrace.language_table import AST, OWN


@pytest.mark.parametrize("language", languages.LANGUAGE_NAMES)
def test_every_cell_says_whether_the_check_runs_and_what_the_result_says_where_it_does_not(language):
    for check in CHECK_NAMES:
        cell = CELLS[(language, check)]
        assert cell.engine in (AST, OWN, TREE_SITTER, FILE_NAME, LINE_COUNT, None)  # the reader, or what a check that
        # reads no syntax reads (READS)
        assert bool(cell.fact) == (cell.engine is None)
        assert bool(cell.without_extra) == (cell.engine == TREE_SITTER)
        assert bool(cell.not_made) == (cell.engine is None)  # the result names it (ruling Q10 (a))
    assert language_checks.checks_not_made(language) == tuple(check for check in CHECK_NAMES
                                                              if CELLS[(language, check)].engine is None)
    for shape, words in language_checks.UNMEASURED_SHAPES.get(language, {}).items():
        assert words and CELLS[(language, "function length")].engine is not None, shape


def test_the_program_reads_the_cells():
    from headrace.checkers.dependency import DependencyChecker
    from headrace.checkers.duplication import DuplicationChecker
    from headrace.checkers.patterns import PATTERN_LANGUAGES
    from headrace.project_map import FUNCTION_LENGTH_FAMILIES
    assert PATTERN_LANGUAGES == language_checks.languages_running("forbidden patterns")
    assert FUNCTION_LENGTH_FAMILIES == language_checks.families_running("function length")
    for name in languages.LANGUAGE_NAMES + ("cobol", None):
        assert DependencyChecker.supports(name) == (name in language_checks.languages_running("layer dependencies"))
        assert DuplicationChecker.supports(name) == (name in language_checks.languages_running("duplicate names"))


def test_a_reading_of_the_test_file_check_is_a_row_not_a_string():
    """A row of TEST_FILE_READS is a row of the table (CodeReading: the words and what they serve), not a str that
    carries a field through some operations and drops it through others (the review of append, CodeReading; queue
    row PD-1). Its words are given by str() and by a format, so a finding's message reads them as before"""
    import copy
    import pickle
    from headrace.language_checks import BUILT_IN_NAMES, NEEDS_A_TEST, TEST_FILE_READS, CodeReading
    assert CodeReading._fields == ("words", "serves")
    for language, reading in TEST_FILE_READS.items():
        assert not isinstance(reading, str) and isinstance(reading.words, str), language
        assert reading.serves in (BUILT_IN_NAMES, NEEDS_A_TEST)
        assert str(reading) == f"{reading}" == "{words}".format(words=reading) == reading.words
        for kept in (copy.copy(reading), copy.deepcopy(reading), pickle.loads(pickle.dumps(reading))):
            assert kept == reading and kept.serves == reading.serves
    words = TEST_FILE_READS["go"].words
    assert not CodeReading(words, BUILT_IN_NAMES) == CodeReading(words, NEEDS_A_TEST)  # == itself, not !=


def test_the_function_length_labels_are_the_languages_the_table_measures_outside_python_s_tree():
    """skip_notes.FUNCTION_LENGTH_LABELS (read by tools/scan_tools) holds the languages whose function length the
    table gives to tree-sitter or to Headrace's own reader"""
    from headrace.skip_notes import FUNCTION_LENGTH_LABELS
    assert set(FUNCTION_LENGTH_LABELS) == {language for language in languages.LANGUAGE_NAMES
                                           if CELLS[(language, "function length")].engine in (TREE_SITTER, OWN)}
