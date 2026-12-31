"""init's path proposals, test 14 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; the wiring list, section 3, "Languages"): the test-directory and test-name globs derived from the test-file rule and test_patterns, held to
is_test_path (a glob matches a path only where the rule calls it a test). The column of generated names is not built:
generated code has no proposal (the designer's answer 4.3 of reply 10). Each test names the mutant it kills."""
import pytest

from headrace.checkers.base import is_test_path
from headrace.checkers.path_globs import glob_match
from headrace.config_proposal_globs import directory_globs_of_tests, name_globs_of_tests
from headrace.language_table import ROWS


# ---------- the test globs ----------

@pytest.mark.parametrize("language,glob", [(row.name, glob) for row in ROWS for glob in name_globs_of_tests(row.name)])
def test_a_file_a_test_name_glob_matches_is_a_test_file(language, glob):
    """Mutant: a name glob from a test pattern whose name alone does not make a test (Rust's tests/{stem}.rs gives
    *.rs, a Java test name below a main source set)"""
    for directory in ("src/main/java/shop/", "src/app/", "lib/"):
        path = directory + glob.replace("**/", "").replace("*", "x")
        assert glob_match(glob, path)
        assert is_test_path(path), path


@pytest.mark.parametrize("language,glob", [(row.name, glob) for row in ROWS
                                           for glob in directory_globs_of_tests(row.name)])
def test_a_file_a_test_directory_glob_matches_is_a_test_file(language, glob):
    """Mutant: a directory glob the rule does not hold (a Rust tests directory below src, a Java test directory
    below a main source set)"""
    row = next(row for row in ROWS if row.name == language)
    for lead in ("", "src/app/"):
        path = lead + glob.replace("**/", "").replace("/**", "").replace("*", "X") + "/inner/x" + row.extensions[0]
        assert glob_match(glob, path)
        assert is_test_path(path), path


@pytest.mark.parametrize("language,expected", [
    ("go", ("**/*_test.go",)),
    ("python", ("**/test_*.py", "**/*_test.py", "**/conftest.py")),
    ("swift", ("**/*Tests.swift", "**/*Test.swift", "**/*Spec.swift", "**/*Specs.swift")),
    ("rust", ("**/*_test.rs", "**/*_tests.rs")),
    ("java", ()),
    ("php", ("**/*Test.php", "**/*.test.php")),
])
def test_the_name_globs_of_tests_of_some_languages(language, expected):
    """Mutant: the globs not derived from test_patterns and the rule's names"""
    assert name_globs_of_tests(language) == expected


@pytest.mark.parametrize("language,expected", [
    ("go", ("**/tests/**", "**/test/**", "**/__tests__/**", "**/spec/**", "**/testdata/**")),
    ("swift", ("**/Tests/**", "**/Test/**", "**/UITests/**", "**/tests/**", "**/test/**", "**/*Tests/**",
               "**/*Test/**", "**/*Specs/**")),
    ("rust", ()),
    ("java", ()),
])
def test_the_directory_globs_of_tests_of_some_languages(language, expected):
    assert directory_globs_of_tests(language) == expected
