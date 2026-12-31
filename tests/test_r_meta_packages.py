"""The tidyverse meta-package in the undeclared-package rule (rework Y2; decisions, Addendum 6 ruling (4)).

library(tidyverse) (or require(tidyverse)) in a file, or tidyverse declared by the file's sub-project, declares the
nine core members of the tidyverse (r_packages.TIDYVERSE_CORE) for the undeclared-package warning, and since
Addendum 8 (6) every package the tidyverse installs (r_packages.TIDYVERSE_INSTALLS, tests/test_r_package_rules.py);
no other meta-package declares anything beyond itself.

Each docstring names the mutant the test catches.
"""
import json
from pathlib import Path

from headrace import Headrace
from headrace import r_packages

DESCRIPTION = "Package: pkg\nVersion: 0.1\nImports:\n    {imports}\n"
UNDECLARED = "package '{}' is used but not declared in {}"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _undeclared(root: Path, files: dict, path: str) -> list:
    guard = Headrace(str(_write(root, files)), language="r")
    return [(v.line, v.message) for v in guard.check_file(str(root / path)).violations
            if v.type == "dependency" and "is used but not declared" in v.message]


def test_the_core_members_are_the_nine_packages_of_the_ruling():
    """Mutant: a member missing or another package added"""
    assert r_packages.TIDYVERSE_CORE == frozenset({"ggplot2", "dplyr", "tidyr", "readr", "purrr", "tibble", "stringr",
                                                   "forcats", "lubridate"})


def test_library_tidyverse_declares_its_core_members_in_the_file(tmp_path):
    """A loose script warns nothing either way; in a renv.lock project that lists neither, library(tidyverse) is
    reported once and dplyr:: and library(ggplot2) are not, while data.table still is. require() attaches too;
    requireNamespace() attaches nothing. Mutants: the attach left out (dplyr reported), every form counted
    (requireNamespace("tidyverse") declares dplyr), the members declared in other files of the project"""
    script = "library(tidyverse)\nlibrary(data.table)\nx <- dplyr::filter(d, a)\nlibrary(ggplot2)\n"
    assert _undeclared(tmp_path / "loose", {"scripts/a.R": script}, "scripts/a.R") == []
    lock = json.dumps({"Packages": {"targets": {}}})
    files = {"renv.lock": lock, "a.R": script, "b.R": "require(tidyverse)\npurrr::map(1, f)\n",
             "c.R": "requireNamespace('tidyverse')\ndplyr::filter(d)\n", "d.R": "dplyr::filter(d)\n"}
    root = _write(tmp_path / "renv", files)
    assert _undeclared(root, files, "a.R") == [(1, UNDECLARED.format("tidyverse", "renv.lock")),
                                               (2, UNDECLARED.format("data.table", "renv.lock"))]
    assert _undeclared(root, files, "b.R") == [(1, UNDECLARED.format("tidyverse", "renv.lock"))]
    assert _undeclared(root, files, "c.R") == [(1, UNDECLARED.format("tidyverse", "renv.lock")),
                                               (2, UNDECLARED.format("dplyr", "renv.lock"))]
    assert _undeclared(root, files, "d.R") == [(1, UNDECLARED.format("dplyr", "renv.lock"))]


def test_a_declared_tidyverse_declares_its_core_members(tmp_path):
    """A package importing tidyverse may use purrr::map and stringr::str_detect; glue (a Suggests of the tidyverse,
    not installed with it) still warns (Addendum 8 (6) declares readxl, see tests/test_r_package_rules.py). Mutants:
    the declared set not widened (purrr reported), every package declared (glue silent)"""
    label = "DESCRIPTION (Imports, Depends or Suggests)"
    files = {"DESCRIPTION": DESCRIPTION.format(imports="tidyverse"), "NAMESPACE": "",
             "R/a.R": "f <- function(x) purrr::map(x, g)\nh <- function(x) stringr::str_detect(x, 'a')\n"
                      "k <- function(x) glue::glue(x)\n"}
    assert _undeclared(tmp_path, files, "R/a.R") == [(3, UNDECLARED.format("glue", label))]


def test_tidymodels_declares_nothing_beyond_itself(tmp_path):
    """Declared or attached, tidymodels is no meta-package for the rule. Mutant: any meta-package (or any declared
    package's name prefix) widening the declared set"""
    label = "DESCRIPTION (Imports, Depends or Suggests)"
    files = {"DESCRIPTION": DESCRIPTION.format(imports="tidymodels"), "NAMESPACE": "",
             "R/a.R": "f <- function(d) parsnip::fit(d)\n"}
    assert _undeclared(tmp_path / "pkg", files, "R/a.R") == [(1, UNDECLARED.format("parsnip", label))]
    lock = json.dumps({"Packages": {"tidymodels": {}}})
    script = {"renv.lock": lock, "run.R": "library(tidymodels)\nrecipes::recipe(d)\ndplyr::filter(d)\n"}
    assert _undeclared(tmp_path / "renv", script, "run.R") == [(2, UNDECLARED.format("recipes", "renv.lock")),
                                                               (3, UNDECLARED.format("dplyr", "renv.lock"))]
