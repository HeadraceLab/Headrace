"""The R package rules after the evaluation (decisions Addenda 8 and 9) and review round 1: the attach warning in a
package's R/, the packages the tidyverse installs, the documents under man/, and the manifest readers.

Each docstring names the mutants run against the implementation (each killed, then restored byte for byte).
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

ATTACH = "library() in package code attaches"
UNDECLARED = "is used but not declared"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _dependency(root: Path, files: dict, path: str, needle: str) -> list:
    guard = Headrace(str(_write(root, files)), language="r")
    return [(v.line, v.message) for v in guard.check_file(str(root / path)).violations
            if v.type == "dependency" and needle in v.message]


def test_the_attach_warning_exempts_the_packages_own_name(tmp_path):
    """require(shiny) inside shiny's own R/ (an example runner attaching the package for the user's app) is not
    reported: a package cannot declare itself in its own Imports (Addendum 8 (1)); library() of another package in R/
    still is. Mutant: the own-name test left out of the attach warning"""
    files = {"DESCRIPTION": "Package: shiny\nVersion: 1.0\nImports:\n    htmltools\n",
             "R/runapp.R": "run_example <- function() {\n  require(shiny)\n  library(htmltools)\n}\n"}
    found = _dependency(tmp_path, files, "R/runapp.R", ATTACH)
    assert [line for line, _ in found] == [3], found
    assert "'htmltools'" in found[0][1]


# The Imports of tidyverse 2.0.0's DESCRIPTION (tag v2.0.0, commit ce4a7ba7), read from a clone of
# https://github.com/tidyverse/tidyverse: the packages installing the tidyverse installs (Addendum 8 (6))
TIDYVERSE_2_0_0_IMPORTS = {"broom", "conflicted", "cli", "dbplyr", "dplyr", "dtplyr", "forcats", "ggplot2",
                           "googledrive", "googlesheets4", "haven", "hms", "httr", "jsonlite", "lubridate", "magrittr",
                           "modelr", "pillar", "purrr", "ragg", "readr", "readxl", "reprex", "rlang", "rstudioapi",
                           "rvest", "stringr", "tibble", "tidyr", "xml2"}


def test_the_tidyverse_installs_the_imports_of_its_pinned_description():
    """The shipped constant is the Imports of the pinned tidyverse release, thirty names holding the nine core
    members, and the pin names that release. Mutants: a name missing or added; the core members left out; the pin
    changed"""
    from headrace import r_packages
    assert r_packages.TIDYVERSE_INSTALLS == frozenset(TIDYVERSE_2_0_0_IMPORTS)
    assert len(r_packages.TIDYVERSE_INSTALLS) == 30
    assert r_packages.TIDYVERSE_CORE < r_packages.TIDYVERSE_INSTALLS
    assert r_packages.TIDYVERSE_PIN == ("2.0.0", "ce4a7ba700c62bc306e601271076fcfea399c094")


def test_every_package_the_tidyverse_installs_counts_as_declared(tmp_path):
    """With tidyverse declared, or attached by the file, readxl, dbplyr and modelr (installed with the tidyverse, not
    attached by it) count as declared; glue (a Suggests of tidyverse) and data.table still warn. Mutants: the core
    members alone (readxl reported); the installed set applied without tidyverse (a file attaching nothing silent on
    readxl)"""
    label = "DESCRIPTION (Imports, Depends or Suggests)"
    body = ("f <- function(p) readxl::read_excel(p)\ng <- function(d) dbplyr::sql(d)\n"
            "h <- function(m) modelr::add_predictions(m)\nk <- function(x) glue::glue(x)\n"
            "l <- function(d) data.table::setDT(d)\n")
    declared = {"DESCRIPTION": "Package: pkg\nVersion: 0.1\nImports:\n    tidyverse\n", "NAMESPACE": "", "R/a.R": body}
    assert _dependency(tmp_path / "pkg", declared, "R/a.R", UNDECLARED) == [
        (4, f"package 'glue' is used but not declared in {label}"),
        (5, f"package 'data.table' is used but not declared in {label}")]
    import json
    lock = json.dumps({"Packages": {"targets": {}}})
    attached = {"renv.lock": lock, "a.R": "library(tidyverse)\n" + body, "b.R": "readxl::read_excel(p)\n"}
    assert [message for _, message in _dependency(tmp_path / "renv", attached, "a.R", UNDECLARED)] == [
        "package 'tidyverse' is used but not declared in renv.lock",
        "package 'glue' is used but not declared in renv.lock",
        "package 'data.table' is used but not declared in renv.lock"]
    assert _dependency(tmp_path / "renv", attached, "b.R", UNDECLARED) == [
        (1, "package 'readxl' is used but not declared in renv.lock")]


def test_a_document_under_man_is_outside_the_undeclared_package_rule(tmp_path):
    """A roxygen child document under the package's man/ (man/rmd/select.Rmd, evaluated only by the maintainer's
    document()) gets no undeclared-package warning, while the same chunk in vignettes/ and an R script under man/
    still do (decisions Addendum 9). Mutants: the man/ test left out; every file under man/ excluded (the script
    silent); man/ matched at any depth of another directory (inst/man/ silent)"""
    chunk = "```{r}\nlibrary(tidyverse)\nx <- glue::glue('a')\n```\n"
    files = {"DESCRIPTION": "Package: pkg\nVersion: 0.1\n", "NAMESPACE": "", "R/a.R": "f <- function() 1\n",
             "man/rmd/select.Rmd": chunk, "vignettes/intro.Rmd": chunk, "man/macros/make.R": "glue::glue('a')\n",
             "inst/man/notes.Rmd": chunk}
    assert _dependency(tmp_path, files, "man/rmd/select.Rmd", UNDECLARED) == []
    assert [line for line, _ in _dependency(tmp_path, files, "vignettes/intro.Rmd", UNDECLARED)] == [2, 3]
    assert [line for line, _ in _dependency(tmp_path, files, "man/macros/make.R", UNDECLARED)] == [1]
    assert [line for line, _ in _dependency(tmp_path, files, "inst/man/notes.Rmd", UNDECLARED)] == [2, 3]


def test_a_document_under_the_man_of_a_nested_package_is_outside_the_rule(tmp_path):
    """The man/ directory is the sub-project's own: r/man/rmd/a.Rmd of a package in r/ is excluded. Mutant: man/
    matched at the repository root only"""
    chunk = "```{r}\nx <- glue::glue('a')\n```\n"
    files = {"r/DESCRIPTION": "Package: pkg\nVersion: 0.1\n", "r/NAMESPACE": "", "r/R/a.R": "f <- function() 1\n",
             "r/man/rmd/a.Rmd": chunk}
    assert _dependency(tmp_path, files, "r/man/rmd/a.Rmd", UNDECLARED) == []


# ---------- the manifest readers: unreadable manifests (design 5; review F51) ----------

def test_an_invalid_renv_lock_gives_no_package_and_one_warning(tmp_path):
    """A renv.lock that is no JSON gives an empty set and one warning naming it; a valid one without Packages gives an
    empty set silently, and an oversized one warns once, not twice. Mutants: the JSON error silent; the oversized
    file also warned as invalid"""
    import json
    from headrace.r_manifests import RENV_LOCK_LIMIT, read_renv_lock
    _write(tmp_path, {"bad/renv.lock": "{\"Packages\": {\"x\": \n", "empty/renv.lock": "{}\n",
                      "big/renv.lock": json.dumps({"Packages": {"x": {}}}) + " " * RENV_LOCK_LIMIT})
    warnings: list = []
    assert read_renv_lock(tmp_path, "bad", warnings) == []
    assert warnings == ["bad/renv.lock is not valid JSON; its packages are not known"]
    warnings.clear()
    assert read_renv_lock(tmp_path, "empty", warnings) == [] and warnings == []
    assert read_renv_lock(tmp_path, "big", warnings) == [] and len(warnings) == 1 and "larger than" in warnings[0]


@POSIX_MODES
def test_an_unreadable_manifest_gives_an_empty_set_and_a_warning(tmp_path):
    """A DESCRIPTION and a NAMESPACE that cannot be opened (no read permission) give an empty set and one warning
    each; a directory of a manifest's name is refused as every other kind is (the lead's ruling on L2 of the look of
    line R-C, 2026-12-12): an empty set and one warning each. Mutant: the OSError branch returning None without a
    warning"""
    import os
    import pytest
    from headrace.r_manifests import read_description, read_namespace
    _write(tmp_path, {"locked/DESCRIPTION": "Package: p\nImports: x\n", "locked/NAMESPACE": "export(a)\n"})
    (tmp_path / "dir" / "DESCRIPTION").mkdir(parents=True)
    (tmp_path / "dir" / "NAMESPACE").mkdir()
    os.chmod(tmp_path / "locked" / "DESCRIPTION", 0)
    os.chmod(tmp_path / "locked" / "NAMESPACE", 0)
    try:
        if os.access(tmp_path / "locked" / "DESCRIPTION", os.R_OK):
            pytest.skip("the permission bits do not stop this user from reading")
        warnings: list = []
        assert read_description(tmp_path, "locked", warnings)["fields"] == {}
        assert read_namespace(tmp_path, "locked", warnings)["exports"] == []
        assert [warning.split(":")[0] for warning in warnings] == ["cannot read locked/DESCRIPTION",
                                                                   "cannot read locked/NAMESPACE"]
    finally:
        os.chmod(tmp_path / "locked" / "DESCRIPTION", 0o644)
        os.chmod(tmp_path / "locked" / "NAMESPACE", 0o644)
    warnings = []
    assert read_description(tmp_path, "dir", warnings)["fields"] == {}
    assert read_namespace(tmp_path, "dir", warnings)["exports"] == []
    assert warnings == ["cannot read dir/DESCRIPTION: not a regular file; its declared packages are not known",
                        "cannot read dir/NAMESPACE: not a regular file; its exports are not known"]
