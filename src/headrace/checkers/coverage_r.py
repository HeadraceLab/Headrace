"""
Test files for R - the rules of the R test-file check (coverage_languages._CoverageLanguages._r_check) that read a
file's content and its package's test directories (decisions Addendum 10)

- a vendored compatibility file (R/compat-*.R, R/import-standalone-*.R) and a file of load hooks and constants (like
  R/zzz.R) need no test;
- a file is tested by a test file of tests/testthat/ or inst/tinytest/ whose stem (after test- or test_) is its own
  stem, or a prefix of it, or has it as a prefix, at a word boundary (- or _): test-render.R covers render-plot.R and
  test-conditions-messages.R covers conditions.R;
- a file whose definitions are only S3 methods (<generic>.<class>) of known generics (the ones the naming check
  reads: naming_r.file_s3_facts, decisions Addendum 13 (5)) is tested by test-<generic>.R of any of them.
"""
import os
import re
from typing import Dict, FrozenSet, Optional, Set

from .naming_r import _RProjectFacts as RProjectFacts, file_s3_facts  # noqa: F401  (for coverage_languages)

# The load hooks a file may hold with constants and still need no test
R_HOOK_FUNCTIONS = frozenset({".onLoad", ".onAttach", ".onUnload", ".onDetach"})
# Vendored compatibility files, by name (the usethis and rlang conventions)
R_VENDORED_NAME = re.compile(r"(?:compat|import-standalone)-.*\.[Rr]")
# The test directories of a package whose files pair by stem prefix, and the test file name pattern there
R_PREFIX_TEST_DIRS = ("tests/testthat", "inst/tinytest")
_TEST_FILE = re.compile(r"test[-_](.+)\.[Rr]")


def needs_no_test(name: str, symbols) -> bool:
    """Whether an R file of a package's R/ needs no test: a vendored compatibility file, or one that defines a load
    hook and nothing but hooks and literal constants"""
    if R_VENDORED_NAME.fullmatch(name):
        return True
    top = [function for function in symbols.functions if function.top_level]
    if not top or symbols.classes or any(function.name not in R_HOOK_FUNCTIONS for function in top):
        return False
    return all(item.name in R_HOOK_FUNCTIONS or item.value_kind == "literal" for item in symbols.assignments)


def s3_generics(symbols, known, pairs) -> Optional[FrozenSet[str]]:
    """The generics a file of S3 methods only may be tested by: each prefix before a dot of each top-level function's
    name that is a known generic (in known) or the generic of a registered (generic, class) pair (in pairs), so
    as.data.frame.tbl gives as.data.frame; None when a top-level function has no such prefix or the file defines a
    class"""
    generics: Set[str] = set()
    top = [function for function in symbols.functions if function.top_level]
    if not top or symbols.classes:
        return None
    for function in top:
        name = function.name
        found = False
        position = name.find(".", 1)
        while position != -1:
            head, rest = name[:position], name[position + 1:]
            if rest and (head in known or (head, rest) in pairs):
                generics.add(head)
                found = True
            position = name.find(".", position + 1)
        if not found:
            return None
    return frozenset(generics)


def prefix_paired(stem: str, tests: FrozenSet[str]) -> bool:
    """Whether a test stem is the stem, or one of the two a prefix of the other at a - or _ boundary"""
    if stem in tests:
        return True
    for test in tests:
        if stem.startswith((test + "-", test + "_")) or test.startswith((stem + "-", stem + "_")):
            return True
    return False


def test_stems(base, cache: Dict[str, FrozenSet[str]], ignored=lambda rel: False) -> FrozenSet[str]:
    """The stems of the test files (test-<stem>.R, test_<stem>.R, either suffix) of a package directory's
    R_PREFIX_TEST_DIRS, read once per directory into cache; ignored(<test directory>/<name>, relative to the package)
    is True for a file .gitignore names, which is no test file (repair 1 of test-file-salvage)"""
    key = str(base)
    found = cache.get(key)
    if found is None:
        stems: Set[str] = set()
        for directory in R_PREFIX_TEST_DIRS:
            try:
                names = os.listdir(os.path.join(key, directory))
            except OSError:
                continue
            for name in names:
                match = _TEST_FILE.fullmatch(name)
                if match and os.path.isfile(os.path.join(key, directory, name)) and not ignored(f"{directory}/{name}"):
                    stems.add(match.group(1))
        found = cache[key] = frozenset(stems)
    return found
