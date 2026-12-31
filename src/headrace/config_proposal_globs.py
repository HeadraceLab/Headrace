"""
Config proposal globs - the forms init's path proposals name marked files with (design-init-proposals.md, section
3, step 1 of the cover rule; the refresh's wiring list, "Languages")

Per language: the test-name and test-directory globs derived from the test-file rule (checkers.base.is_test_path and the rules of each
family it calls) and the row's test_patterns; the test directories are the family row's test_dir_names, which the
table of languages holds beside the constants those rules read. Each glob matches a path only where the rule calls it a test (held by
tests/test_config_proposal_globs.py): a name glob from a test pattern whose name alone makes no test (Rust's
tests/{stem}.rs; a Java or Kotlin name, which is no test below a main source set) is left out, and so is a directory
of a rule that depends on where it lies (Rust's tests outside src, Java's test source sets).
"""
from typing import Tuple

from .checkers.base import is_test_path
from .language_table import ROW, family_row

# The directories holding a name glob's sample files: no test directory of any rule, and a main source set
_NEUTRAL = ("src/app/", "src/main/java/app/")
# The names of a test file that the rule holds beside the row's test_patterns: Python's conftest.py and PHP's
# <name>.test.php
_RULE_NAMES = {"python": ("conftest.py",), "php": ("*.test.php",)}


def _name_globs(pattern: str, extensions) -> Tuple[str, ...]:
    """The globs of one test pattern's file name: {stem} as *, {ext} as each extension of the row"""
    name = pattern.rsplit("/", 1)[-1].replace("{stem}", "*")
    names = tuple(name.replace("{ext}", ext.lstrip(".")) for ext in extensions) if "{ext}" in name else (name,)
    return tuple("**/" + item for item in names)


def name_globs_of_tests(language: str) -> Tuple[str, ...]:
    """The test-name globs of language: those of its test_patterns, then the names the rule holds beside them, each
    kept only when a file of that name in a directory of no test rule is a test file, without repeats"""
    row = ROW.get(language)
    if row is None:
        return ()
    found = []
    for pattern in row.test_patterns + _RULE_NAMES.get(language, ()):
        for glob in _name_globs(pattern, row.extensions):
            if glob not in found and all(is_test_path(lead + glob[3:].replace("*", "x")) for lead in _NEUTRAL):
                found.append(glob)
    return tuple(found)


def _family_directories(family: str) -> Tuple[str, ...]:
    """The names (and name forms) of test directories of family's rule that make a test file wherever they lie: the
    family row's test_dir_names (none for a value outside the table)"""
    row = family_row(family)
    return row.test_dir_names if row is not None else ()


def directory_globs_of_tests(language: str) -> Tuple[str, ...]:
    """The test-directory globs of language (**/<name>/**), from its family's rule"""
    row = ROW.get(language)
    return tuple(f"**/{name}/**" for name in _family_directories(row.family)) if row is not None else ()
