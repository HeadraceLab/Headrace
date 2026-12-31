"""Which predicate of test code each check uses, and why, named in the table of checks (the designer's answer 11e of
2026-12-07): "The product has two predicates, path (and the project's test locations) and path plus content. Duplicate
bodies uses the second because test code duplicates on purpose, so a test file in an odd place must be recognised by
what it contains. Methods per class uses the first because a misjudged test file there is only noise, and the content
rule misreads the test frameworks' own library headers (16 classes in 13 files). Rule 3 allows the difference when the
kind explains it; the table names, for each check, which predicate it uses and why, and the framework-header
misreading is a known case in the documents".

The table is docs/LANGUAGES.md, written from language_checks.TEST_CODE (core_language_matrix): each cell of a check
that leaves test code out names the predicate. The cells are held here to what the checks do: a probe per predicate
through the checks' own functions, the two that differ (C++, a header that includes a test framework, outside every
test path) through a checked file."""
from pathlib import Path

import pytest

from headrace import core_language_matrix, tree_sitter_parser
from headrace.language_checks import BY_CONTENT, BY_PATH, CELLS, TEST_CODE

from predicate_samples import PATHS, SAMPLES, SECOND_PACKAGE

ROOT = Path(__file__).resolve().parent.parent
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree_sitter = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class records come from the tree-sitter tree")
HEADER = "#include <gtest/gtest.h>\nclass Big {\npublic:\n" + "".join(f"    void m{i}();\n" for i in range(21)) + "};\n"
WHY_CONTENT = ("test code duplicates on purpose, so a test file in an odd place must be recognised by what it "
               "contains")
WHY_PATH = ("a misjudged test file there is only noise, and the content rule misreads the test frameworks' own "
            "library headers")


def test_the_two_predicates_and_their_words():
    assert BY_PATH == "by its path" and BY_CONTENT == "by its path and its content"


CHECKS = {"duplicate bodies": "duplicate_content", "duplicate names": "duplication", "test-file check": "test_presence"}
RULES = "duplication:\n  content:\n    enabled: true\n    min_lines: 3\n    min_tokens: 5\n"


def test_methods_per_class_names_the_path_for_the_seven_and_python_reads_its_test_files():
    assert TEST_CODE["methods per class"] == {language: BY_PATH for (language, name), cell in CELLS.items()
                                              if name == "methods per class" and cell.default_off}
    assert "test code" not in core_language_matrix.cell("methods per class", "python")


# The checks that leave a whole file of test code out (the rows of answer 11e; the rows of 12 (b) are held by
# tests/test_test_code_predicate_rows.py)
FILE_CHECKS = ("duplicate bodies", "duplicate names", "test-file check", "methods per class")


@pytest.mark.parametrize("check", FILE_CHECKS)
def test_every_cell_of_a_check_that_leaves_test_code_out_names_its_language_s_predicate(check):
    running = {language for (language, name), cell in CELLS.items() if name == check and cell.engine is not None}
    if check == "methods per class":
        running.discard("python")  # Python's check reads its test files (CONFIG.md, section 4)
    assert set(TEST_CODE[check]) == running
    for language in running:
        assert core_language_matrix.cell(check, language).endswith(f"(test code left out {TEST_CODE[check][language]})")


def _probe(root, language, test_content: bool):
    """A project of language with a file of product code and a second file outside every test path that defines the
    same function; the second is test code by its content when test_content. The violation types of the second"""
    markers, extension, product, test = SAMPLES[language]
    first, second = (path + extension for path in PATHS.get(language, ("src/calc", "src/other")))
    other = test if test_content else product
    if language in SECOND_PACKAGE:
        other = other.replace(*SECOND_PACKAGE[language])
    rules = f"language: {language}\n" + RULES + ("test_presence:\n  enabled: true\n" if language == "r" else "")
    for rel, text in {".headrace/rules.yaml": rules, first: product, second: other, **markers}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    from headrace import Headrace
    return {violation.type for violation in Headrace(str(root)).check_file(second).violations}


@needs_tree_sitter
@pytest.mark.parametrize("language", sorted(SAMPLES))
def test_each_cell_says_what_the_check_does_with_a_file_that_is_test_code_by_its_content(tmp_path, language):
    """The cell is held to the behaviour: a file outside every test path whose content says it is test code is left out
    of a check exactly where the language's cell of that check says "by its path and its content"; the same file
    without that content takes part in each check (the control, so a cell is never judged on a silent check)"""
    control = _probe(tmp_path / "control", language, test_content=False)
    content = _probe(tmp_path / "content", language, test_content=True)
    for check, kind in CHECKS.items():
        assert kind in control, (language, check, sorted(control))
        assert (kind not in content) == (TEST_CODE[check][language] == BY_CONTENT), (language, check, sorted(content))


def test_the_legend_names_both_predicates_and_why():
    document = core_language_matrix.document()
    assert f"- test code left out {BY_PATH}: " in document and f"- test code left out {BY_CONTENT}: " in document
    assert WHY_CONTENT in document and WHY_PATH in document


def test_the_document_is_what_the_writer_writes():
    assert (ROOT / "docs" / "LANGUAGES.md").read_text(encoding="utf-8") == core_language_matrix.document()


def test_the_content_rule_is_the_one_of_duplicate_bodies():
    from headrace.content_hash import is_test_code
    assert is_test_code("src/big.h", "cpp", ["gtest/gtest.h"]) and not is_test_code("src/big.h", "cpp", [])
    assert is_test_code("tests/big.h", "cpp", [])


@needs_tree_sitter
def test_methods_per_class_reads_the_path_and_not_the_content(tmp_path):
    """A test framework's own header outside every test path is product code for methods per class (the known case),
    and test code for duplicate bodies"""
    from headrace import Headrace
    from class_methods_fixtures import LANGUAGES
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(LANGUAGES + "size:\n  max_class_methods: 20\n", encoding="utf-8")
    for rel in ("src/big.hpp", "tests/big.hpp"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(HEADER, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_file("src/big.hpp").violations if "method" in v.message] == [
        "class 'Big' exceeds 20 methods (21 methods)"]
    assert "methods per class (test code)" in [str(note) for note in guard.check_file("tests/big.hpp").skipped_checks]


def test_the_framework_header_misreading_is_a_known_case_of_the_readme():
    readme = " ".join((ROOT / "docs/GUIDE.md").read_text(encoding="utf-8").split())
    known = readme[readme.index("## Known limitations"):readme.index("## Project layout")]
    assert ("**Test code by path or by content: a known case**: methods per class leaves test code out by its path, "
            "where for C++ and Rust duplicate bodies, duplicate names and the test-file check read the content too "
            "(docs/LANGUAGES.md); "
            "so a C++ test framework's own library headers, which include their own framework, are product code for "
            "methods per class and test code for the others") in known
    # the figure is a measurement: the sentence names its corpus and date (no test holds the figure itself)
    assert "On the eight C++ reference copies, measured on 2026-12-07, they are " in known
