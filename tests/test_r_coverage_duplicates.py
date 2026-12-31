"""The test-file check and the duplicate check for R files (design sections 7 and 8; tests 34 and 35 of section 14,
cluster C).

- 34: a package's R/<n>.R is tested by tests/testthat/test-<n>.R or test_<n>.R, inst/tinytest/test_<n>.R or
  test-<n>.R, tests/<n>.R or tests/test-<n>.R; files outside a package's R/, build-ignored files, zzz.R,
  <pkg>-package.R, sysdata.R, a file defining no function and generated files need none; the R test path rule
  (below tests/ or inst/tinytest/, or named test-* or test_*; helper-* outside tests/ is no test);
- 35: duplicates by name among the top-level functions of one sub-project or of the loose set, tests, generated and
  build-ignored files out.

Each docstring names the mutant the test catches.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a r file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["r"])


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _coverage(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.message, v.suggestion) for v in result.violations if v.type == "test_presence"]


# The test-file check is off by default for R (decisions Addendum 15 (1)); these tests turn it on
ON = "test_presence:\n  enabled: true\n"
PACKAGE = {"DESCRIPTION": "Package: app\n", "NAMESPACE": "", "R/clean.R": "clean <- function(x) x\n",
           ".headrace/rules.yaml": ON}
MISSING = [(MISSING_MESSAGE, "consider adding a test file (for example tests/testthat/test-clean.R), or name the project's test files in test_presence.patterns")]


# ---------- 34. the test-file check ----------

@pytest.mark.parametrize("test", ["tests/testthat/test-clean.R", "tests/testthat/test_clean.R",
                                  "inst/tinytest/test_clean.R", "inst/tinytest/test-clean.R", "tests/clean.R",
                                  "tests/test-clean.R", "tests/testthat/test-clean.r"])
def test_a_package_file_is_tested_by_each_form(tmp_path, test):
    """Mutant: a form left out"""
    assert _coverage(_write(tmp_path, {**PACKAGE, test: "x <- 1\n"}), "R/clean.R") == []


def test_a_package_file_without_a_test_is_reported(tmp_path):
    """Mutant: R files never checked, or the suggestion naming another form"""
    assert TestCoverageChecker.has_patterns("r")
    assert _coverage(_write(tmp_path, PACKAGE), "R/clean.R") == MISSING
    assert _coverage(_write(tmp_path / "other", {**PACKAGE, "tests/testthat/test-other.R": ""}), "R/clean.R") \
        == MISSING


def test_a_nested_package_names_its_own_test_directory(tmp_path):
    """Mutant: the test looked for at the repository root"""
    files = {f"pkg/{rel}": text for rel, text in PACKAGE.items()}
    root = _write(tmp_path, {**files, ".headrace/rules.yaml": ON, "tests/testthat/test-clean.R": ""})
    assert _coverage(root, "pkg/R/clean.R") == [
        (MISSING_MESSAGE, "consider adding a test file (for example "
                                             "pkg/tests/testthat/test-clean.R), or name the project's test files in test_presence.patterns")]


@pytest.mark.parametrize("rel,text", [
    ("scripts/clean.R", "clean <- function(x) x\n"),
    ("R/zzz.R", ".onLoad <- function(...) NULL\n"),
    ("R/app-package.R", "f <- function() 1\n"),
    ("R/sysdata.R", "f <- function() 1\n"),
    ("R/data.R", "#' The data\n\"mtcars2\"\n"),
    ("R/RcppExports.R", "f <- function() 1\n"),
    ("R/dev.R", "f <- function() 1\n"),
    ("data-raw/make.R", "f <- function() 1\n"),
])
def test_files_that_need_no_test(tmp_path, rel, text):
    """Outside a package's R/, build-ignored (.Rbuildignore lists R/dev.R), zzz.R, <pkg>-package.R, sysdata.R, a
    file defining no function, a generated file. Mutant: one of these reported"""
    files = {**PACKAGE, ".Rbuildignore": "^R/dev\\.R$\n^data-raw$\n", rel: text}
    assert _coverage(_write(tmp_path, files), rel) == []


def test_a_loose_project_needs_no_tests(tmp_path):
    """A DESCRIPTION without R/ is a project, not a package. Mutant: project files reported"""
    root = _write(tmp_path, {"DESCRIPTION": "Package: book\n", "analysis/clean.R": "clean <- function(x) x\n",
                             ".headrace/rules.yaml": ON})
    assert _coverage(root, "analysis/clean.R") == []


@pytest.mark.parametrize("path,expected", [
    ("tests/testthat/test-clean.R", True), ("tests/testthat/helper-data.R", True), ("tests/testthat/setup.R", True),
    ("inst/tinytest/test_clean.R", True), ("scripts/test-run.R", True), ("analysis/test_model.R", True),
    ("R/helper-data.R", False), ("R/setup-env.R", False), ("R/clean.R", False), ("R/testing.R", False),
    ("test/clean.R", False), ("vignettes/tests.Rmd", False),
])
def test_the_r_test_path_rule(path, expected):
    """Mutant: helper-* counted outside tests/, or the generic test directories (test/) read for R"""
    assert is_test_path(path) is expected


def test_a_test_file_is_not_checked_for_a_test(tmp_path):
    """Mutant: the test file itself reported"""
    root = _write(tmp_path, {**PACKAGE, "tests/testthat/test-clean.R": "test_that('x', {})\n"})
    assert _coverage(root, "tests/testthat/test-clean.R") == []



def test_configured_patterns_replace_the_r_forms(tmp_path):
    """test_presence.patterns applies to an R project's package code. Mutant: the patterns ignored for R"""
    rules = {".headrace/rules.yaml": ON + "  patterns: ['tests/spec-{stem}.R']\n"}
    root = _write(tmp_path, {**PACKAGE, **rules, "tests/testthat/test-clean.R": ""})
    assert _coverage(root, "R/clean.R") == [
        (f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['r']})", "consider adding a test file (for example tests/spec-clean.R), or adjust test_presence.patterns")]
    assert _coverage(_write(tmp_path, {"tests/spec-clean.R": ""}), "R/clean.R") == []

# ---------- 35. duplicates by name ----------

def _duplicates(root: Path, rel: str, language="r"):
    result = Headrace(str(root), language=language).check_file(str(root / rel))
    return [(v.line, v.message) for v in result.violations if v.type == "duplication"]


def test_two_files_of_one_package_define_the_same_function(tmp_path):
    """A package's R/ is one namespace: the later definition replaces the first. Both directions. Mutant: R not
    supported, or one direction only"""
    from headrace.checkers.duplication import DuplicationChecker
    assert DuplicationChecker.supports("r")
    root = _write(tmp_path, {**PACKAGE, "R/more.R": "x <- 1\nclean <- function(y) y\n"})
    assert _duplicates(root, "R/clean.R") == [
        (1, "function name 'clean' is already defined in other files: R/more.R")]
    assert _duplicates(root, "R/more.R") == [
        (2, "function name 'clean' is already defined in other files: R/clean.R")]


def test_sub_projects_and_the_loose_set_are_separate_namespaces(tmp_path):
    """Two packages may define the same name; two loose scripts may not; a loose script and a package do not meet.
    Mutant: the sub-project not compared, or the loose set split per file"""
    files = {"a/DESCRIPTION": "Package: a\n", "a/R/f.R": "helper <- function() 1\n",
             "b/DESCRIPTION": "Package: b\n", "b/R/f.R": "helper <- function() 2\n",
             "scripts/one.R": "helper <- function() 3\nsetup <- function() 1\n",
             "scripts/two.R": "setup <- function() 2\n"}
    root = _write(tmp_path, files)
    assert _duplicates(root, "a/R/f.R") == []
    assert _duplicates(root, "scripts/one.R") == [
        (2, "function name 'setup' is already defined in other files: scripts/two.R")]


def test_tests_generated_build_ignored_members_and_nested_functions_take_no_part(tmp_path):
    """Mutant: one of them counted"""
    files = {**PACKAGE, ".Rbuildignore": "^data-raw$\n",
             "tests/testthat/test-clean.R": "clean <- function(x) x\n",
             "R/RcppExports.R": "clean <- function(x) x\n",
             "data-raw/make.R": "clean <- function(x) x\n",
             "R/widget.R": 'Widget <- R6::R6Class("Widget", public = list(clean = function() 1))\n'
                           'outer <- function() { clean <- function() 2; clean() }\n'}
    root = _write(tmp_path, files)
    assert _duplicates(root, "R/clean.R") == []
    assert _duplicates(root, "data-raw/make.R") == []
    assert _duplicates(root, "R/RcppExports.R") == []


def test_duplication_ignore_applies(tmp_path):
    """Mutant: duplication.ignore not read for R"""
    root = _write(tmp_path, {**PACKAGE, "R/more.R": "clean <- function(y) y\n",
                             ".headrace/rules.yaml": "duplication:\n  ignore: [clean]\n"})
    assert _duplicates(root, "R/clean.R") == []


def test_a_build_ignored_file_does_not_join_the_loose_set(tmp_path):
    """A build-ignored file is in no sub-project, but it takes no part either, so a loose script does not meet it.
    Mutant: build-ignored files left in the index"""
    files = {"pkg/DESCRIPTION": "Package: pkg\n", "pkg/R/a.R": "f <- function() 1\n",
             "pkg/.Rbuildignore": "^data-raw$\n", "pkg/data-raw/make.R": "clean <- function(x) x\n",
             "scripts/a.R": "clean <- function(x) x\n"}
    assert _duplicates(_write(tmp_path, files), "scripts/a.R") == []



def test_a_package_namespace_is_its_r_directory(tmp_path):
    """dplyr's vignette defines an example nest_by beside R/nest-by.R: a package's namespace is its R/, and the
    package's other files (vignettes, inst/) are compared among themselves only. Mutant: the vignette compared with
    R/"""
    files = {**PACKAGE, "R/nest-by.R": "nest_by <- function(x) x\n",
             "vignettes/rowwise.Rmd": "```{r}\nnest_by <- function(x) x\nhelper <- function() 1\n```\n",
             "inst/examples/a.R": "helper <- function() 2\n"}
    root = _write(tmp_path, files)
    assert _duplicates(root, "R/nest-by.R") == []
    assert _duplicates(root, "vignettes/rowwise.Rmd") == [
        (3, "function name 'helper' is already defined in other files: inst/examples/a.R")]
