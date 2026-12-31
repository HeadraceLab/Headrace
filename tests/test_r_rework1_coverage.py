"""Rework R1 of the R test-file check (checkers/coverage_languages.py; decisions Addendum 10, rulings 1-4 on the
test_presence hand-check batch): each test was written first and seen failing on 05e22083.

Each docstring names the ruling and the mutant the test catches.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a r file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["r"])

# The test-file check is off by default for R (decisions Addendum 15 (1)); these tests turn it on
PACKAGE = {"DESCRIPTION": "Package: app\n", "NAMESPACE": "",
           ".headrace/rules.yaml": "test_presence:\n  enabled: true\n"}
MISSING = MISSING_MESSAGE


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _coverage(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [v.message for v in result.violations if v.type == "test_presence"]


# ---------- Addendum 10 (1): a stem prefix at a word boundary, both ways ----------

@pytest.mark.parametrize("source,test", [
    ("R/conditions.R", "tests/testthat/test-conditions-messages.R"),
    ("R/conditions.R", "tests/testthat/test_conditions_messages.R"),
    ("R/render-plot.R", "tests/testthat/test-render.R"),
    ("R/render_plot.R", "tests/testthat/test-render.R"),
    ("R/app-handle.R", "inst/tinytest/test_app.R"),
])
def test_a_test_file_named_by_a_stem_prefix_covers_the_file(tmp_path, source, test):
    """Addendum 10 (1). Mutant: only the exact stem pairs a test, or one direction of the prefix rule"""
    root = _write(tmp_path, {**PACKAGE, source: "f <- function() 1\n", test: "x <- 1\n"})
    assert _coverage(root, source) == []


@pytest.mark.parametrize("source,test", [
    ("R/render.R", "tests/testthat/test-rendering.R"),
    ("R/busy-indicators.R", "tests/testthat/test-busy-indication.R"),
    ("R/plot.R", "tests/testthat/test-render-plot.R"),
    ("R/rendering.R", "tests/testthat/test-render.R"),
])
def test_no_contains_a_word_rule(tmp_path, source, test):
    """Addendum 10 (1): no prefix inside a word and no word in the middle, in either direction. Mutants: a prefix
    without a word boundary (the test stem longer, or the source stem longer: stem.startswith(test), round 2 G1), or
    a word anywhere"""
    root = _write(tmp_path, {**PACKAGE, source: "f <- function() 1\n", test: "x <- 1\n"})
    assert _coverage(root, source) == [MISSING]


# ---------- Addendum 10 (2): a file of S3 methods is tested by its generic's test ----------

def test_a_file_of_s3_methods_is_tested_by_a_generics_test(tmp_path):
    """Addendum 10 (2) (dplyr's R/ts.R: filter.ts and its test-filter.R): no other function or class, and a generic
    whose name holds dots. Mutants: the generics not read, or a file with another function covered too; a file
    that defines a class covered (`if not top or symbols.classes:` -> `if not top:`, round 2 G3); only the first
    dotted prefix read as a generic (the find in the loop -> break, round 2 G3)"""
    files = {**PACKAGE, "DESCRIPTION": "Package: app\nImports: dplyr\n",
             "R/ts.R": "filter.ts <- function(.data, ...) 1\nslice.ts <- function(.data, ...) 1\n",
             "R/mixed.R": "filter.mixed <- function(.data, ...) 1\nhelper <- function() 2\n",
             "R/cls.R": "setClass('shape', representation('VIRTUAL'))\nprint.shape <- function(x, ...) 1\n",
             "R/coerce.R": "as.data.frame.tbl <- function(x, ...) 1\n",
             "tests/testthat/test-slice.R": "x <- 1\n", "tests/testthat/test-filter.R": "x <- 1\n",
             "tests/testthat/test-print.R": "x <- 1\n", "tests/testthat/test-as.data.frame.R": "x <- 1\n"}
    root = _write(tmp_path, files)
    assert _coverage(root, "R/ts.R") == []
    assert _coverage(root, "R/mixed.R") == [MISSING]
    assert _coverage(root, "R/cls.R") == [MISSING]
    assert _coverage(root, "R/coerce.R") == []


# ---------- Addendum 10 (3): vendored compatibility files ----------

@pytest.mark.parametrize("source", ["R/compat-name-repair.R", "R/import-standalone-purrr.R"])
def test_vendored_compatibility_files_need_no_test(tmp_path, source):
    """Addendum 10 (3). Mutant: the vendored names checked like any other file"""
    root = _write(tmp_path, {**PACKAGE, source: "f <- function() 1\n"})
    assert _coverage(root, source) == []


# ---------- Addendum 10 (4): a file of load hooks and constants ----------

def test_a_file_of_load_hooks_and_constants_needs_no_test(tmp_path):
    """Addendum 10 (4), like R/zzz.R: hooks and literal constants, no class. Mutants: a hook file checked, or a hook
    file with another function exempt; a computed value counted as a constant (item.value_kind == "literal" ->
    True, round 2 G2); a class ignored (symbols.classes dropped from needs_no_test, round 2 G2)"""
    files = {**PACKAGE, "R/hooks.R": ".onLoad <- function(libname, pkgname) {\n  inner <- function() 1\n}\n"
                                     ".onAttach <- function(libname, pkgname) NULL\nMAX_N <- 10\n",
             "R/onload.R": ".onLoad <- function(libname, pkgname) NULL\nhelper <- function() 1\n",
             "R/generic.R": ".onLoad <- function(libname, pkgname) NULL\n"
                            "setGeneric('area', function(shape) standardGeneric('area'))\n",
             "R/env.R": ".onLoad <- function(libname, pkgname) NULL\ncache <- new.env()\n",
             "R/class.R": ".onLoad <- function(libname, pkgname) NULL\nsetClass('Shape', representation('VIRTUAL'))\n"}
    root = _write(tmp_path, files)
    assert _coverage(root, "R/hooks.R") == []
    assert _coverage(root, "R/onload.R") == [MISSING]
    assert _coverage(root, "R/generic.R") == [MISSING]
    assert _coverage(root, "R/env.R") == [MISSING]
    assert _coverage(root, "R/class.R") == [MISSING]
