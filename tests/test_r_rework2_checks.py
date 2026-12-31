"""Rework R2 of the R checks (decisions Addendum 13 (4)-(6)): suggest_refactoring's file size of a document, the
function kind generic in the scan entry and the S3 naming exemption, and the numbered-file prefix. Each test was
written first and seen failing on 9b43ff31.

Each docstring names the item and the mutant the test catches.
"""
from pathlib import Path

from _size_limits import limit
from headrace import Headrace


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- Addendum 13 (4): suggest_refactoring counts a document's R chunks ----------

def test_suggest_refactoring_counts_the_r_chunks_of_a_document(tmp_path):
    """Addendum 13 (4), Addendum 8 (5): a chapter of prose past R's file limit and 20 lines of R gets no large_file
    suggestion, as the size check gives it no finding; a document with more chunk lines than the limit gets one with
    that count, and an R script is counted whole (R's limit asked of the product: design A). Mutant: the scan entry's
    line count used for documents"""
    prose = "Some prose.\n" * (limit("r") + 100)
    files = {
        "app.Rproj": "",
        "chapter.qmd": prose + "```{r}\n" + "x <- 1\n" * 20 + "```\n",
        "long.Rmd": "Intro.\n```{r}\n" + "y <- 2\n" * (limit("r") + 20) + "```\n",
        "script.R": "z <- 3\n" * (limit("r") + 10),
    }
    guard = Headrace(str(_write(tmp_path, files)))
    guard.scan_project()
    found = sorted((s["file"], s["lines"]) for s in guard.suggest_refactoring() if s["type"] == "large_file")
    assert found == [("long.Rmd", limit("r") + 20), ("script.R", limit("r") + 10)]
    assert [v.type for v in guard.check_file(str(tmp_path / "chapter.qmd")).violations if v.type == "size"] == []


# ---------- Addendum 13 (5), F31: the function kind generic and the S3 naming exemption ----------

GENERICS = """describe <- function(x, ...) UseMethod("describe")
tabulate_all <- function(x) {
  UseMethod("tabulate_all")
}
setGeneric("area", function(shape) standardGeneric("area"))
perimeter <- function(shape) standardGeneric("perimeter")
helper <- function(x) x
mixed <- function(x) {
  x <- prepare(x)
  UseMethod("mixed")
}
"""


def test_the_scan_entry_records_the_generics(tmp_path):
    """Addendum 13 (5), F31: r_generics names the file's top-level functions whose body is a single UseMethod(...)
    or standardGeneric(...) call, and its setGeneric() definitions; a function that calls UseMethod after other
    statements, and a plain function, are none; another language records no such field. Mutants: every function of
    the reader's kind generic recorded, or the field missing; the standardGeneric body form left out
    (("UseMethod", "standardGeneric") -> ("UseMethod",), round 2 G5)"""
    from headrace.scanner import FileInfo, ProjectScanner
    (tmp_path / "a.R").write_text(GENERICS, encoding="utf-8")
    info = FileInfo(path="a.R", language="r")
    ProjectScanner(tmp_path, "r", gitignore=None)._extract_symbols(info, GENERICS)
    assert info.r_generics == ["area", "describe", "perimeter", "tabulate_all"]
    assert info.to_entry()["r_generics"] == ["area", "describe", "perimeter", "tabulate_all"]
    go = FileInfo(path="a.go", language="go")
    assert go.r_generics is None and "r_generics" not in go.to_entry()


def test_the_scan_entry_restore_and_reset_cover_r_generics():
    """Addendum 13 (5): the cache restore and the reset after a parse error carry the new field, as
    tests/test_scan_entry_fields.py checks for every field. Mutant: r_generics left out of R_FIELDS"""
    from headrace.file_info import R_FIELDS
    from headrace.scanning import ProjectScanning
    from headrace.scanner import FileInfo
    assert "r_generics" in R_FIELDS
    info = FileInfo(path="a.R", language="r")
    info.r_generics = ["describe"]
    restored = ProjectScanning._info_from_cache("a.R", {**info.to_entry(), "imports": []})
    assert restored.r_generics == ["describe"]


S3_PROJECT = {
    "DESCRIPTION": "Package: app\n", "NAMESPACE": "S3method(fmt, thing)\n",
    "R/generics.R": GENERICS,
    "R/methods.R": ("describe.rawFrame <- function(x, ...) x\ntabulate_all.bigFrame <- function(x) x\n"
                    "area.circleShape <- function(shape) 1\nperimeter.circleShape <- function(shape) 1\n"
                    "fmt.otherThing <- function(x) x\n"
                    "helper.someThing <- function(x) x\nmixed.someThing <- function(x) x\n"),
}


def test_the_s3_exemption_needs_a_generic(tmp_path):
    """Addendum 13 (5), F31: <g>.<rest> is exempt only when g is a generic: a project function of kind generic in
    another file (describe, tabulate_all, area, perimeter), a generic of the package's NAMESPACE S3method() (fmt); a
    project function that is no generic (helper, mixed) exempts nothing, in the check and in the naming inference.
    Mutants: every top-level function of the sub-project counted as a generic; the standardGeneric body form left
    out (round 2 G5)"""
    guard = Headrace(str(_write(tmp_path, S3_PROJECT)))
    guard.scan_project()
    found = [v.message for v in guard.check_file(str(tmp_path / "R" / "methods.R")).violations if v.type == "naming"]
    assert found == ["function name 'helper.someThing' does not follow the naming convention",
                     "function name 'mixed.someThing' does not follow the naming convention"]
    from headrace.config import ConfigManager
    s3 = {rel: facts for rel, _, _, facts in ConfigManager(tmp_path)._r_files_with_s3_facts(None)}
    generics, _ = s3["R/methods.R"]
    assert "describe" in generics and "fmt" in generics and "helper" not in generics and "mixed" not in generics
    assert "perimeter" in generics


# ---------- Addendum 13 (6), F32 (5): the numbered-file prefix ----------

def test_a_numbered_prefix_needs_a_separator_after_its_digits(tmp_path):
    """Addendum 13 (6), F32 (5): 01_load.R, 2-clean.R and 02a-clean.R (a letter after a step number of two or more
    digits) carry an execution-order prefix; 2d_plot.R and 3d_hist.R (a single digit and a letter: a dimension) do
    not, nor does main.R, in the numbered_files check and in the file stem of the naming check. Mutant: the design's
    \\d+[a-z]?[_-] (2d_ read as a prefix)"""
    from headrace.checkers.naming_r import r_file_stem
    names = ["01_load.R", "2-clean.R", "02a-clean.R", "2d_plot.R", "3d_hist.R", "main.R"]
    files = {".headrace/rules.yaml": "r:\n  numbered_files: ['steps/**']\n", "app.Rproj": "",
             **{f"steps/{name}": "x <- 1\n" for name in names}}
    guard = Headrace(str(_write(tmp_path, files)))
    guard.scan_project()
    reported = [name for name in names
                if any("execution-order prefix" in v.message
                       for v in guard.check_file(str(tmp_path / "steps" / name)).violations)]
    assert reported == ["01_load.R", "2-clean.R", "02a-clean.R"]
    assert [r_file_stem(name) for name in names] == ["load", "clean", "clean", "2d_plot", "3d_hist", "main"]
