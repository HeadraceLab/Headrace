"""Rework R1 of the R reader (review round 1 of the R milestone, the items of r_records, r_reader, r_frames,
r_calls, r_resolve, r_symbols and masking_r): each test was written first and seen failing on 05e22083.

Each docstring names the review item and the mutant the test catches.
"""
import pytest

from headrace import Headrace
from headrace.r_symbols import r_symbols


def _top(code, path=None):
    return list(r_symbols(code, path).top_level)


def _functions(code, path=None):
    return [(f.name, f.line, f.end_line) for f in r_symbols(code, path).functions]


# ---------- F1: a line ending in a %op% operator continues the statement ----------

def test_a_trailing_percent_operator_continues_the_statement():
    """Review F1. Mutant: only the operators of _CONTINUE continue a statement, so `%>%`, `%in%` and `%||%` at the
    end of a line end it"""
    code = ("result <- data %>%\n  filter(x > 1) %>%\n  mutate(y = 2)\nkeep <- a %in%\n  b\n"
            "opt <- x %||%\n  'default'\nz <- 3\n")
    assert _top(code) == [(1, "assignment"), (4, "assignment"), (6, "assignment"), (8, "literal_constant")]


def test_a_one_expression_body_continued_by_a_pipe_ends_on_its_last_line():
    """Review F1. Mutant: the body of `f <- function(d) d %>%` ends on its first line and the continuation lines
    are top-level calls"""
    code = "clean <- function(d) d %>%\n  filter(x > 1) %>%\n  mutate(y = 2)\nother <- function() 1\n"
    symbols = r_symbols(code)
    assert _functions(code) == [("clean", 1, 3), ("other", 4, 4)]
    assert [(call.name, call.top_level, call.enclosing_function) for call in symbols.calls] == [
        ("filter", False, "clean"), ("mutate", False, "clean")]


def test_a_package_file_of_pipe_bodied_functions_is_all_definitions(tmp_path):
    """Review F1, end to end under the r_package shape. Mutant: the continuation lines count as bare top-level
    statements and the write inside the pipe body as a top-level side effect"""
    files = {"DESCRIPTION": "Package: app\nImports: dplyr, readr\n", "NAMESPACE": "",
             ".headrace/rules.yaml": ("r:\n  top_level:\n    - {paths: ['R/**'], max_ratio: 0.0, min_statements: 1}\n"
                                    "  side_effects:\n    - {paths: ['R/**'], scope: top_level}\n"),
             "R/summarise.R": ("summarise_data <- function(d) d %>%\n  dplyr::group_by(g) %>%\n"
                               "  dplyr::summarise(n = dplyr::n())\n"
                               "save_report <- function(d, path) d %>%\n  summarise_data() %>%\n"
                               "  readr::write_csv(path)\n")}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="r").check_file(str(tmp_path / "R/summarise.R"))
    assert [v for v in result.violations if v.type in ("script_structure", "side_effect")] == []


# ---------- F4: every quoting call of design 9(b) rule 2 holds no free use ----------

@pytest.mark.parametrize("call", ["quote", "bquote", "substitute", "expression", "alist", "library", "require",
                                  "requireNamespace", "data", "vars", "aes"])
def test_each_quoting_call_holds_no_free_use(call):
    """Review F4. Mutant: a name dropped from QUOTE_CALLS (M25 drops substitute), so its argument is a free use"""
    assert [name for name, _ in r_symbols(f"{call}(some_name + other)\n").free_names] == [call]


# ---------- F8: a top-level assignment inside a brace-less if, else or loop body ----------

def _assignments(code):
    return [(a.name, a.line, a.value_kind) for a in r_symbols(code).assignments]


def test_an_assignment_in_a_brace_less_if_is_a_top_level_assignment():
    """Review F8. Mutant: only a statement that starts with its target records an assignment, so the idiom
    `if (!exists("cfg")) cfg <- list()` defines nothing"""
    code = ("if (!exists('cfg')) cfg <- list()\nif (is.null(opt)) opt <- 'default' else opt <- toupper(opt)\n"
            "while (k > 0) k <- k - 1\nf <- function() { if (a) inner <- 1 }\n")
    assert _assignments(code) == [("cfg", 1, "value"), ("opt", 2, "literal"), ("opt", 2, "value"),
                                  ("k", 3, "value"), ("f", 4, "function")]


def test_a_conditional_definition_of_the_file_itself_is_no_implicit_global(tmp_path):
    """Review F8, end to end. Mutant: the brace-less if's assignment missing from the file's own names, so a name
    another file defines too is reported"""
    files = {".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: true}\n", "R/helpers.R": "cfg <- list()\n",
             "scripts/03_cfg.R": "if (!exists('cfg')) cfg <- list(a = 1)\nprint(cfg)\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="r").check_file(str(tmp_path / "scripts/03_cfg.R"))
    assert [v for v in result.violations if v.type == "implicit_global"] == []


# ---------- F9: a top-level for variable is a binding of the file ----------

def test_a_top_level_for_variable_is_a_top_level_assignment():
    """Review F9. Mutant: the for variable bound only inside a function frame, so at top level it is nothing"""
    code = "for (f in list.files('steps')) source(f)\ng <- function() for (j in 1:3) print(j)\n"
    assert _assignments(code) == [("f", 1, "value"), ("g", 2, "function")]


def test_a_loop_variable_named_like_another_files_function_is_no_implicit_global(tmp_path):
    """Review F9, end to end. Mutant: the file's own loop variable reported as a use of R/helpers.R's f"""
    files = {".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: true}\n",
             "R/helpers.R": "f <- function(x) x\ni <- 3\n",
             "scripts/02_use.R": "for (f in list.files('steps')) print(f)\nfor (i in seq_len(3)) print(i)\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="r").check_file(str(tmp_path / "scripts/02_use.R"))
    assert [v for v in result.violations if v.type == "implicit_global"] == []


# ---------- F23: the top-level kinds of S4 and Reference-class definitions and wrapped library() ----------

def test_set_replace_method_and_methods_lists_are_definition_calls():
    """Review F23. Mutant: setReplaceMethod missing from DEFINITION_CALLS, or a Reference class generator's
    $methods(...) read as a bare call"""
    code = ('setReplaceMethod("name", "Person", function(x, value) x)\n'
            'Person <- setRefClass("Person", fields = list(name = "character"))\n'
            'Person$methods(greet = function() cat(name))\nother$methods(1)\n')
    assert _top(code) == [(1, "definition_call"), (2, "definition_call"), (3, "definition_call"), (4, "other")]


def test_a_wrapped_library_call_is_a_library_statement():
    """Review F23. Mutant: suppressPackageStartupMessages(library(x)) and suppressMessages(require(x)) read as bare
    calls"""
    code = "suppressPackageStartupMessages(library(data.table))\nsuppressMessages(require(x))\n" \
           "suppressMessages(print(x))\n"
    assert _top(code) == [(1, "library"), (2, "library"), (3, "other")]


# ---------- F24: a leading byte order mark ----------

def test_a_leading_byte_order_mark_is_no_token():
    """Review F24. Mutant: the reader reads U+FEFF as the first token, so the first statement's assignment is lost"""
    code = "﻿a <- 1\nb <- function(x) x\n"
    assert _assignments(code) == [("a", 1, "literal"), ("b", 2, "function")]
    assert _top("﻿r\"(raw)\" -> z\n") == [(1, "literal_constant")]


# ---------- F25: the generated marker of a document is read in its first R chunk ----------

def test_a_document_heading_is_no_generated_marker():
    """Review F25. Mutant: the first five lines of a document read as script comments, so a Markdown heading
    `# Generated by quarto: ...` marks the document generated"""
    from headrace.r_symbols import is_generated_r
    assert is_generated_r("---\ntitle: x\n---\n# Generated by quarto: do not edit by hand\n", "vignettes/x.Rmd") \
        is False
    chunk = "---\ntitle: x\n---\n\nText\n\n```{r}\n# Generated by make_report(): do not edit by hand\nx <- 1\n```\n"
    assert is_generated_r(chunk, "reports/x.qmd") is True


# ---------- F26: assignment records of a right arrow after a body and of a chain ----------

def test_a_body_ending_in_a_right_arrow_assigns_no_function():
    """Review F26. `function(x) x -> f` parses as function(x) (x -> f): f is assigned inside the body (design 4: no
    definition), so the file assigns nothing at top level; `(function(x) x) -> g` defines g. Mutant: the right
    arrow's target recorded as a top-level function or value"""
    code = "function(x) x -> f\n(function(x) x) -> g\n"
    assert _assignments(code) == [("g", 2, "function")]
    assert _top(code) == [(1, "other"), (2, "function")]


def test_every_target_of_a_chain_is_recorded():
    """Review F26 (fixed with F8). Mutant: only the statement's first target recorded"""
    assert _assignments("a <- b <- 1\n") == [("a", 1, "value"), ("b", 1, "literal")]


# ---------- Addendum 7 (4): %dorng% is a loop operator ----------

def test_dorng_binds_the_foreach_variables():
    """Addendum 7 (4). Mutant: %dorng% missing from LOOP_OPERATORS, so the loop variable is a free use"""
    code = "res <- foreach(i = 1:3) %dorng% {\n  i * k\n}\n"
    assert [name for name, _ in r_symbols(code).free_names] == ["foreach", "k"]


# ---------- Addendum 10 (5): a function built in local() ----------

def test_a_local_block_ending_in_a_function_assigns_a_function():
    """Addendum 10 (5) (N6). Mutant: local() read as a value, so the naming check takes the name as a variable"""
    code = ("memo <- local({\n  cache <- list()\n  function(x) cache[[x]]\n})\n"
            "state <- local({\n  n <- 0\n  n + 1\n})\n")
    assert _assignments(code) == [("memo", 1, "function"), ("state", 5, "value")]
    assert _top(code) == [(1, "function"), (5, "assignment")]


def test_the_naming_check_reads_a_local_function_as_a_function():
    """Addendum 10 (5), end to end: the function style applies, the variable style does not. Mutant: the name
    checked as a variable"""
    from headrace.checkers.naming import NamingChecker
    code = "makeMemo <- local({\n  cache <- list()\n  function(x) cache[[x]]\n})\n"
    assert [(v.line, v.message) for v in NamingChecker({}, "r").check(code, "R/memo.R")] == [
        (1, "function name 'makeMemo' does not follow the naming convention")]
    assert [f.name for f in r_symbols(code).functions if f.top_level] == ["makeMemo"]
