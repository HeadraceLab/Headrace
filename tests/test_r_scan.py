"""The R scan entry and lengths (design section 4; tests 12-14 of section 14): measured_function_report("r") and
declared_functions from Headrace's own reader, the R content tokens, and the scan entry with its R fields.

Each docstring names the mutant the test catches.
"""
import pytest

from headrace.checkers.duplication import LANGUAGE_LABELS, declared_functions, measured_function_report
from headrace.content_hash import function_hashes, normalised_tokens
from headrace.r_symbols import measured_r_functions
from headrace.scanner import FUNCTION_LENGTH_FAMILIES, FileInfo, ProjectScanner

CODE = ("helper <- function(x) {\n  y <- x + 1\n  y\n}\n"
        "Counter <- R6::R6Class(\"Counter\", public = list(\n  add = function(n) {\n    n\n  }\n))\n")


# ---------- 12. lengths ----------

def test_measured_r_functions_are_leaves_measured_from_the_name_line():
    """Mutant: the range ends at the name line, or nested functions are containers"""
    assert measured_r_functions(CODE) == [("helper", 1, 4, 0, 4), ("add", 6, 3, 0, 3)]


def test_measured_function_report_for_r_comes_from_the_reader_with_no_reason():
    """Decision 6: lengths from Headrace's own reader, never tree-sitter. Mutant: R goes to tree-sitter"""
    assert measured_function_report("R/a.R", CODE, "r") == (
        [("helper", 1, 4, 0, 4), ("add", 6, 3, 0, 3)], None, 0, frozenset())
    assert declared_functions(CODE, "r") == [("helper", 1), ("add", 6)]


def test_a_document_is_measured_in_its_chunks_only():
    """Mutant: the path is not passed, so prose reads as code"""
    code = "Prose f <- function() {\n\n```{r}\ng <- function() {\n  1\n}\n```\n"
    assert measured_function_report("a.Rmd", code, "r")[0] == [("g", 4, 3, 0, 3)]
    assert declared_functions(code, "r", "a.qmd") == [("g", 4)]


def test_r_is_a_function_length_family_with_a_label():
    """Mutant: the R family or label is missing"""
    assert "r" in FUNCTION_LENGTH_FAMILIES
    assert LANGUAGE_LABELS["r"] == "R"


# ---------- 13. content tokens ----------

def test_r_tokens_keep_keywords_members_and_named_arguments():
    """Mutant: R is tokenized as a C-family language (dotted names split, <- and %>% broken, $ members renamed)"""
    code = "clean.data <- function(df) {\n  out <- df$value %>% filter(keep = TRUE)\n  if (is.na(out)) NULL else out\n}\n"
    assert normalised_tokens(code, "r", "clean.data") == [
        "<-", "function", "(", "$1", ")", "{", "$2", "<-", "$1", "$", "value", "%>%", "filter", "(", "keep", "=",
        "TRUE", ")", "if", "(", "is.na", "(", "$2", ")", ")", "NULL", "else", "$2", "}"]


def test_a_recursive_call_and_raw_strings():
    """Mutant: the dotted own name is not $F, or a raw string is not one token"""
    code = 'walk.tree <- function(n) {\n  s <- r"(a)"\n  walk.tree(n - 1)\n}\n'
    assert normalised_tokens(code, "r", "walk.tree") == [
        "<-", "function", "(", "$1", ")", "{", "$2", "<-", 'S"a"', "$F", "(", "$1", "-", "N", ")", "}"]


def test_copies_with_renamed_locals_hash_alike_and_a_document_hashes_through_its_chunks():
    """Mutant: the document path is not used by function_hashes"""
    body = "  total <- 0\n  for (i in seq_along(xs)) total <- total + xs[[i]]\n  total / length(xs)\n"
    one = "avg <- function(xs) {\n" + body + "}\n"
    two = "mean2 <- function(values) {\n" + body.replace("xs", "values").replace("total", "acc") + "}\n"
    first = function_hashes(one, "r", [("avg", 1, 5)], min_lines=4, min_tokens=20).records
    second = function_hashes(two, "r", [("mean2", 1, 5)], min_lines=4, min_tokens=20).records
    assert first and first[0][4] == second[0][4]
    document = "`x` \"a\n\n```{r}\n" + one + "```\n"
    in_document = function_hashes(document, "r", [("avg", 4, 5)], min_lines=4, min_tokens=20, path="a.Rmd").records
    assert in_document[0][4] == first[0][4]


# ---------- 14. the scan entry ----------

def _entry(tmp_path, rel, code, language="r"):
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, language, gitignore=None)
    info = FileInfo(path=rel, language=language)
    scanner._extract_symbols(info, code)
    return info


def test_the_scan_entry_of_an_r_file(tmp_path):
    """Mutant: an R file gets the generic regex entry, or a field is not filled"""
    code = ("library(dplyr)\nsource(\"R/a.R\")\nsource(path)\nlapply(list.files(\"R\"), source)\nx <- dplyr::filter\n"
            "N <- 3\nf <- function() {\n  g <- function() 1\n  cutoff + N\n}\nsave(N, file = \"n.rda\")\n"
            "load(\"m.rda\")\nregisterS3method(\"print\", \"tbl\", f)\nM <- setRefClass(\"M\")\n")
    info = _entry(tmp_path, "scripts/run.R", code)
    assert info.functions == ["f", "g"]
    assert info.top_level_functions == ["f"]
    assert info.classes == ["M"]
    assert info.imports == ["package:dplyr", "source:R/a.R", "source:?", "source:R/", "package:dplyr::filter"]
    assert info.function_lines == {"f": 4, "g": 1}
    assert info.generated is False
    assert info.r_defines == [["x", 5, "alias"], ["N", 6, "literal"], ["f", 7, "function"], ["M", 14, "value"]]
    assert ["cutoff", 9] in info.r_free_names
    assert info.r_saves == [["save", "n.rda", ["N"], 11]]
    assert info.r_loads == [["load", "m.rda", 12]]
    assert info.r_opaque_from is None
    assert info.r_document is False
    assert info.r_test_framework is None
    assert info.r_s3_registrations == [["print", "tbl", 13]]
    entry = info.to_entry()
    assert entry["r_defines"] == info.r_defines and entry["r_document"] is False
    assert "r_opaque_from" not in entry and "r_test_framework" not in entry


def test_a_document_entry_and_the_body_hashes(tmp_path):
    """Mutant: the entry masks a document in the script form, or no range is noted for the body hashes"""
    body = "".join(f"  v{i} <- input + {i}\n" for i in range(10))
    code = "Text with `f <- function() 1`.\n\n```{r}\ncompute <- function(input) {\n" + body + "  v9\n}\n```\n"
    info = _entry(tmp_path, "report.qmd", code)
    assert info.functions == ["compute"]
    assert info.r_document is True
    assert info.content_hashes and info.content_hashes[0][:3] == ["compute", 4, 13]


def test_a_generated_file_records_no_lengths(tmp_path):
    """Mutant: a generated file is measured"""
    info = _entry(tmp_path, "R/RcppExports.R", "f <- function() {\n  1\n}\n")
    assert info.generated is True
    assert info.function_lines == {"f": 0}


def test_free_names_over_the_bound_are_none(tmp_path):
    """Mutant: the scan entry keeps the free names of a file over the 4,000-name bound"""
    info = _entry(tmp_path, "a.R", "".join(f"n{i}\n" for i in range(4001)))
    assert info.r_free_names is None


@pytest.mark.parametrize("field", ["r_defines", "r_free_names", "r_saves", "r_loads", "r_opaque_from", "r_document",
                                   "r_test_framework", "r_s3_registrations"])
def test_other_languages_record_no_r_field(tmp_path, field):
    """Mutant: an R field leaks into another language's entry"""
    info = _entry(tmp_path, "a.go", "package a\n", "go")
    assert getattr(info, field) is None and field not in info.to_entry()
