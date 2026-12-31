"""The R recognizer (design section 4, H2, H3, M1, M2, M7, M15; tests 4-11 of section 14): the token and statement
passes with an explicit bracket stack and the RSymbols records.

Each docstring names the mutant the test catches.
"""
import pytest

from headrace.r_symbols import is_generated_r, r_symbols, r_test_framework


def _functions(code, path=None):
    return [(f.name, f.line, f.end_line, f.kind, f.container, f.top_level) for f in r_symbols(code, path).functions]


def _top(code, path=None):
    return list(r_symbols(code, path).top_level)


# ---------- 4. statements ----------

def test_a_trailing_binary_operator_continues_the_statement():
    """Mutant: every newline at depth 0 ends a statement"""
    code = "x <- 1 +\n  2\ny <- c(1,\n  2) |>\n  sum()\nz <- 3\n"
    assert [line for line, _ in _top(code)] == [1, 3, 6]


def test_a_head_awaits_its_body_on_the_next_line():
    """Mutant: the newline after if (...) or function(...) ends the statement"""
    code = "if (a)\n  b <- 1\nf <- function(x)\n  x + 1\nrepeat\n  break\nz <- 2\n"
    assert [line for line, _ in _top(code)] == [1, 3, 5, 7]
    assert _functions(code)[0][:3] == ("f", 3, 4)


def test_else_on_a_new_line_inside_braces_continues_the_if():
    """M7. Mutant: the newline before else ends the statement inside braces"""
    code = "g <- function() {\n  h <- function(x) if (x) 1\n  else 2\n  3\n}\n"
    assert [(name, line, end) for name, line, end, *_ in _functions(code)] == [("g", 1, 5), ("h", 2, 3)]


def test_a_semicolon_ends_a_statement():
    """Mutant: ; is an ordinary operator"""
    assert [line for line, _ in _top("a <- 1; b <- 2\n")] == [1, 1]


@pytest.mark.parametrize("index", ["x[y[1]]", "x[[y[1]]]", "x[[1]][[2]]", "x[y[[1]]]"])
def test_double_brackets_close_only_a_double_bracket(index):
    """Mutant: ]] always closes the innermost bracket as one token, so the stack never empties"""
    code = f"a <- {index}\nb <- 2\n"
    assert [line for line, _ in _top(code)] == [1, 2]


def test_the_second_bracket_of_a_double_close_is_read_again_only_for_a_single_bracket():
    """Mutant: ] closes a [[ alone, so the second ] closes the outer [ and the newline ends the statement there"""
    code = "a <- m[v[[1]]\n, 2]\nb <- 1\n"
    assert [line for line, _ in _top(code)] == [1, 3]


def test_newlines_inside_parentheses_never_end_a_statement():
    """Mutant: a newline inside ( ends the statement"""
    code = "x <- f(a\n,\n b)\ny <- 2\n"
    assert [line for line, _ in _top(code)] == [1, 4]


# ---------- 5. function forms ----------

def test_the_three_definition_forms_and_a_lambda():
    """Mutant: name = function at statement start or \\(x) is no definition"""
    code = "a <- function(x) x\nb <<- function() {\n  1\n}\nc = function(y, ...) y\nd <- \\(z) z\n"
    assert [(name, line, end, kind, top) for name, line, end, kind, _, top in _functions(code)] == [
        ("a", 1, 1, "function", True), ("b", 2, 4, "function", True), ("c", 5, 5, "function", True),
        ("d", 6, 6, "function", True)]
    assert [f.parameters for f in r_symbols(code).functions] == [("x",), (), ("y", "..."), ("z",)]


def test_a_named_argument_is_never_a_definition():
    """H2. Mutant: name = function inside any call is a definition"""
    code = ("tryCatch(f(), error = function(e) NULL)\nlapply(x, FUN = function(i) i)\n"
            "shinyApp(ui = ui, server = function(input, output) {\n  x\n})\n")
    assert _functions(code) == []


def test_r6_members_are_methods_of_the_class():
    """H2. Mutant: members of public/private/active lists are anonymous"""
    code = ("Counter <- R6::R6Class(\"Counter\",\n  public = list(\n    count = 0,\n"
            "    add = function(n = 1) {\n      count <<- count + n\n    }\n  ),\n"
            "  private = list(secret = function() 1),\n  active = list(total = function(value) count)\n)\n")
    symbols = r_symbols(code)
    assert [(f.name, f.line, f.end_line, f.kind, f.container, f.top_level) for f in symbols.functions] == [
        ("add", 4, 6, "method", "Counter", False), ("secret", 8, 8, "method", "Counter", False),
        ("total", 9, 9, "method", "Counter", False)]
    assert symbols.class_fields["Counter"] == ("add", "count", "secret", "total")
    assert [(c.name, c.kind) for c in symbols.classes] == [("Counter", "R6")]


def test_reference_class_methods_and_fields():
    """H2, H3. Mutant: setRefClass methods or $methods() members are anonymous, or fields are not read"""
    code = ("Person <- setRefClass(\"Person\", fields = list(name = \"character\", age = \"numeric\"),\n"
            "  methods = list(greet = function() cat(name)))\n"
            "Person$methods(birthday = function() { age <<- age + 1 })\n"
            "Acc <- setRefClass(\"Acc\", fields = c(\"total\"))\n")
    symbols = r_symbols(code)
    assert [(f.name, f.kind, f.container) for f in symbols.functions] == [
        ("greet", "method", "Person"), ("birthday", "method", "Person")]
    assert symbols.class_fields["Person"] == ("age", "birthday", "greet", "name")
    assert symbols.class_fields["Acc"] == ("total",)
    assert symbols.global_writes == ()


def test_a_right_assignment_inside_a_body_is_no_definition_but_a_parenthesised_function_is():
    """Mutant: function(x) x -> f names the function, or (function(x) x) -> f does not"""
    assert _functions("function(x) x -> f\n") == []
    assert _functions("(function(x) x) -> f\n") == [("f", 1, 1, "function", None, True)]


def test_s4_definitions_are_named_by_their_literals_and_generics_by_their_body():
    """Mutant: the S4 calls record nothing, or UseMethod does not make a generic"""
    code = ("setGeneric(\"area\", function(shape) standardGeneric(\"area\"))\n"
            "setMethod(\"area\", \"Circle\", function(shape) {\n  pi * shape@r^2\n})\n"
            "setValidity(\"Circle\", function(object) TRUE)\n"
            "describe <- function(x, ...) UseMethod(\"describe\")\n"
            "setClass(\"Circle\", representation(r = \"numeric\"))\n")
    symbols = r_symbols(code)
    assert [(f.name, f.line, f.end_line, f.kind, f.container) for f in symbols.functions] == [
        ("area", 1, 1, "generic", None), ("area", 2, 4, "s4", "Circle"), ("Circle", 5, 5, "s4", None),
        ("describe", 6, 6, "generic", None)]
    assert [(c.name, c.kind) for c in symbols.classes] == [("Circle", "S4")]


def test_nested_named_functions_are_measured_on_their_own():
    """Mutant: a nested function's range is its holder's"""
    code = "outer <- function() {\n  inner <- function() {\n    1\n  }\n  inner()\n}\n"
    assert _functions(code) == [("outer", 1, 6, "function", None, True), ("inner", 2, 4, "function", None, False)]


def test_a_backtick_name_defines_a_function():
    """Mutant: backtick names are not definition targets"""
    assert _functions("`%+%` <- function(a, b) paste(a, b)\n")[0][:2] == ("%+%", 1)


# ---------- 6. assignments and kinds ----------

def test_top_level_assignments_and_their_value_kinds():
    """Mutant: the value kind is always value, or replacement forms bind a name"""
    code = ("f <- function() 1\nN <- 10\nM = -2.5\nK <- c(\"a\", \"b\")\nfilter <- dplyr::filter\nalias <- f\n"
            "x <- read.csv(\"a.csv\")\nnames(x) <- c(\"a\")\nx$a <- 1\nx[1] <- 2\n1 -> y\n"
            "assign(\"z\", 3)\nif (TRUE) {\n  w <- 4\n}\nlocal({\n  hidden <- 5\n})\n")
    assert [(a.name, a.line, a.value_kind) for a in r_symbols(code).assignments] == [
        ("f", 1, "function"), ("N", 2, "literal"), ("M", 3, "literal"), ("K", 4, "literal"), ("filter", 5, "alias"),
        ("alias", 6, "alias"), ("x", 7, "value"), ("y", 11, "literal"), ("z", 12, "literal"), ("w", 14, "literal")]


# ---------- 7. calls, sources, loaders, packages, saves and loads ----------

def test_calls_are_recorded_with_their_context():
    """Mutant: calls lose their name as written, their span or their function context"""
    code = "library(dplyr)\nf <- function(d) {\n  dplyr::filter(d, x > 1)\n}\nlapply(1:2, function(i) print(i))\n"
    calls = r_symbols(code).calls
    assert [(c.name, c.line, c.top_level, c.in_function, c.enclosing_function) for c in calls] == [
        ("library", 1, True, False, None), ("dplyr::filter", 3, False, True, "f"), ("lapply", 5, True, False, None),
        ("print", 5, False, False, None)]
    start, end = calls[0].args_span
    assert code[start:end] == "dplyr"


def test_source_forms_and_their_paths():
    """Mutant: the path of file.path(), here() or paste0() of literals is not evaluated"""
    code = ("source(\"R/a.R\")\nsource(file.path(\"R\", \"b.R\"))\nsource(here::here(\"R\", \"c.R\"), local = TRUE)\n"
            "source(paste0(\"R/\", \"d.R\"))\nsource(path)\nsys.source(\"e.R\", envir = env)\ntar_source()\n"
            "targets::tar_source(\"lib\")\nf <- function() source(r\"(R/g.R)\")\n")
    assert [(s.kind, s.path, s.line, s.top_level, s.envir, s.directory) for s in r_symbols(code).sources] == [
        ("source", "R/a.R", 1, True, None, False), ("source", "R/b.R", 2, True, None, False),
        ("source", "R/c.R", 3, True, "TRUE", False), ("source", "R/d.R", 4, True, None, False),
        ("source", None, 5, True, None, False), ("sys.source", "e.R", 6, True, "env", False),
        ("tar_source", "R", 7, True, None, True), ("tar_source", "lib", 8, True, None, True),
        ("source", "R/g.R", 9, False, None, False)]


@pytest.mark.parametrize("code,recursive", [
    ("lapply(list.files(\"R\", full.names = TRUE), source)\n", False),
    ("invisible(sapply(list.files(here::here(\"R\"), pattern = \"[.]R$\", full.names = TRUE), source))\n", False),
    ("purrr::walk(list.files(\"R\", full.names = TRUE, recursive = TRUE), source)\n", True),
    ("Map(source, list.files(\"R\", full.names = TRUE))\n", False),
    ("for (f in list.files(\"R\", full.names = TRUE)) source(f)\n", False),
    ("for (f in list.files(\"R\", full.names = TRUE)) {\n  message(f)\n  source(f)\n}\n", False),
])
def test_the_directory_loaders_record_a_directory_source(code, recursive):
    """M2. Mutant: a loader records nothing, or its inner source(f) is a dynamic source"""
    sources = r_symbols(code).sources
    assert [(s.path, s.directory, s.recursive, s.line) for s in sources] == [("R", True, recursive, 1)]
    assert r_symbols(code).top_level[0][1] == "source"


def test_packages_in_every_form():
    """Mutant: a form records no package"""
    code = ("library(dplyr)\nrequire(\"tidyr\")\nlibrary(pkg, character.only = TRUE)\n"
            "requireNamespace(\"rlang\", quietly = TRUE)\nloadNamespace(\"vctrs\")\nx <- purrr::map(1, f)\n"
            "y <- utils:::head\n")
    assert [(p.name, p.line, p.form, p.member) for p in r_symbols(code).packages] == [
        ("dplyr", 1, "library", None), ("tidyr", 2, "require", None), ("rlang", 4, "requireNamespace", None),
        ("vctrs", 5, "loadNamespace", None), ("purrr", 6, "::", "map"), ("utils", 7, ":::", "head")]


def test_saves_and_loads_with_literal_paths():
    """M1. Mutant: save names or literal paths are not read"""
    code = ("save(counts, \"meta\", list = c(\"a\", \"b\"), file = \"r_objects/x.rda\")\n"
            "saveRDS(obj, file = file.path(\"out\", \"o.rds\"))\nreadr::write_rds(tbl, \"t.rds\")\n"
            "load(\"r_objects/x.rda\")\ny <- readRDS(\"out/o.rds\")\nload(path)\n")
    symbols = r_symbols(code)
    assert [(s.kind, s.path, s.names, s.line) for s in symbols.saves] == [
        ("save", "r_objects/x.rda", ("counts", "meta", "a", "b"), 1), ("saveRDS", "out/o.rds", ("obj",), 2),
        ("write_rds", "t.rds", ("tbl",), 3)]
    assert [(load.kind, load.path, load.line) for load in symbols.loads] == [
        ("load", "r_objects/x.rda", 4), ("readRDS", "out/o.rds", 5), ("load", None, 6)]


def test_s3_registrations():
    """M15. Mutant: the literal registrations are not read"""
    code = ("registerS3method(\"print\", \"tbl\", print_tbl)\n.S3method(\"format\", \"tbl\")\n"
            "s3_register(\"pillar::pillar_shaft\", \"tbl\")\nvctrs::s3_register(\"dplyr::filter\", \"t\")\n")
    assert list(r_symbols(code).s3_registrations) == [
        ("print", "tbl", 1), ("format", "tbl", 2), ("pillar_shaft", "tbl", 3), ("filter", "t", 4)]


# ---------- 8. free names ----------

def test_free_names_with_their_first_line():
    """Mutant: parameters, local assignments or for variables are free"""
    code = ("f <- function(a, b = default_b) {\n  local <- a + b + cutoff\n  for (i in seq_len(n)) total <- i\n"
            "  local + total + helper(i)\n}\nprint(raw_counts)\nraw_counts\n")
    assert list(r_symbols(code).free_names) == [
        ("default_b", 1), ("cutoff", 2), ("seq_len", 3), ("n", 3), ("helper", 4), ("print", 6), ("raw_counts", 6)]


def test_the_nse_positions_are_not_free_uses():
    """9b rules 1 and 2. Mutant: names after $, ::, as argument names, in formulas or in quote() are free"""
    code = ("x$col\nobj@slot\ndplyr::filter\nf(arg = 1)\nlm(y ~ age + log(dose), data = d)\nquote(a + b)\n"
            "library(ggplot2)\nfit <- y2 ~ x2\n")
    assert [name for name, _ in r_symbols(code).free_names] == ["x", "obj", "f", "lm", "d", "quote", "library"]


def test_data_masking_calls_and_their_injection_operands():
    """9b rule 3 with the !! and {{ }} uses, and rule 4. Mutant: the masking list or the injection is ignored"""
    code = "mutate(df, y = log(x), z = !!threshold, w = {{ column }})\nsum(v)\n"
    names = r_symbols(code, masking_calls=frozenset({"mutate"}), base_calls=frozenset({"sum", "log"})).free_names
    assert [name for name, _ in names] == ["mutate", "threshold", "column", "v"]


def test_free_names_are_bounded():
    """Mutant: the bound of 4,000 names per file is not applied"""
    assert r_symbols("".join(f"n{i}\n" for i in range(4001))).free_names is None
    assert len(r_symbols("".join(f"n{i}\n" for i in range(4000))).free_names) == 4000


@pytest.mark.parametrize("line,code", [
    (2, "x <- 1\nload(path)\ny\n"), (1, "attach(df)\n"), (1, "list2env(lst, envir = globalenv())\n"),
    (2, "a\nsys.source(\"f.R\", envir = env)\n"), (1, "eval(parse(text = txt))\n"), (None, "load(\"x.rda\")\n"),
])
def test_opaque_from(line, code):
    """M1. Mutant: opaque_from is never set, or a literal load() sets it"""
    assert r_symbols(code).opaque_from == line


# ---------- 9. global writes ----------

def test_global_and_closure_writes():
    """H3. Mutant: <<- to an enclosing binding is a global write, or a top-level <<- is none"""
    code = ("counter <<- 0\nmake <- function() {\n  n <- 0\n  function() {\n    n <<- n + 1\n    seen <<- TRUE\n"
            "  }\n}\nf <- function() 1 ->> later\n")
    symbols = r_symbols(code)
    assert list(symbols.global_writes) == [("counter", 1), ("seen", 6), ("later", 9)]
    assert list(symbols.closure_writes) == [("n", 5)]


def test_the_shiny_portable_false_shape_is_silent_and_an_undeclared_field_is_reported():
    """H3. Mutant: the class-field frame is not consulted"""
    code = ("Ctx <- R6Class(\"Ctx\", portable = FALSE,\n  public = list(\n    id = NULL,\n    .vals = list(),\n"
            "    set = function(v) {\n      id <<- v\n      .vals[[\"a\"]] <<- v\n      other <<- v\n    }\n  )\n)\n")
    assert list(r_symbols(code).global_writes) == [("other", 8)]


def test_a_local_environment_is_a_frame():
    """shiny's setAutoflush shape: local() binds its own names. Mutant: local() is no frame"""
    code = ("setAutoflush <- local({\n  callbackId <- NULL\n  function(enable) {\n    callbackId <<- 1\n  }\n})\n"
            "local({\n  helper <- 1\n  helper\n})\n")
    symbols = r_symbols(code)
    assert symbols.global_writes == ()
    assert list(symbols.closure_writes) == [("callbackId", 4)]
    assert symbols.free_names == (("local", 1),)
    assert [(c.name, c.top_level) for c in symbols.calls] == [("local", True), ("local", True)]


def test_a_braced_argument_of_a_call_is_a_frame():
    """dplyr's and shiny's test_that("...", { x <- ...; f <- function() x <<- ... }) shape, a documented heuristic: a
    braced block passed to a call is evaluated in an environment of its own. Mutant: the block binds nothing"""
    code = ("test_that(\"counts\", {\n  count <- 0\n  f <- function() count <<- count + 1\n  f()\n})\n"
            "with(df, {\n  stray <<- 1\n})\n")
    symbols = r_symbols(code)
    assert list(symbols.closure_writes) == [("count", 3)]
    assert list(symbols.global_writes) == [("stray", 7)]
    assert "count" not in dict(symbols.free_names)


def test_a_write_from_an_expression_passed_to_a_call_reaches_the_function_binding():
    """shiny's observe({ x <<- }) shape, a documented heuristic: an expression argument is evaluated in a child
    environment. Mutant: the function's own binding is skipped"""
    code = ("f <- function() {\n  first <- TRUE\n  observe({\n    if (first) first <<- FALSE\n  })\n"
            "  first <<- NA\n}\n")
    symbols = r_symbols(code)
    assert list(symbols.closure_writes) == [("first", 4)]
    assert list(symbols.global_writes) == [("first", 6)]


def test_a_field_inherited_from_a_class_of_the_same_file_is_no_global_write():
    """H3. Mutant: inherit = is not followed"""
    code = ("Base <- R6Class(\"Base\", portable = FALSE, public = list(x = 1))\n"
            "Sub <- R6Class(\"Sub\", inherit = Base, portable = FALSE,\n  public = list(set = function() x <<- 2))\n")
    assert r_symbols(code).global_writes == ()


# ---------- 10. top-level kinds ----------

def test_top_level_statement_kinds():
    """M3, M15. Mutant: a kind falls back to other"""
    code = ("library(dplyr)\nsource(\"R/a.R\")\n#' @export\nNULL\n#' @export\ndplyr::filter\nf <- function() 1\n"
            "N <- 3\ng <- f\nx <- compute()\nFoo <- R6Class(\"Foo\")\nsetClass(\"Bar\")\non_load(register())\n"
            ".onLoad <- function(lib, pkg) NULL\nS7::method(show, Bar) <- function(x) x\nprint(x)\n"
            "list(\n  tar_target(a, f())\n)\nNULL\n")
    assert _top(code) == [
        (1, "library"), (2, "source"), (4, "roxygen_null"), (6, "reexport"), (7, "function"), (8, "literal_constant"),
        (9, "alias"), (10, "assignment"), (11, "definition_call"), (12, "definition_call"), (13, "registration"),
        (14, "function"), (15, "registration"), (16, "other"), (17, "target_list"), (20, "other")]


def test_document_chunks_are_statements_on_the_file_lines():
    """Mutant: chunk statements are numbered from the chunk"""
    code = "---\ntitle: x\n---\n\nText\n\n```{r}\nlibrary(dplyr)\nf <- function() 1\n```\n"
    symbols = r_symbols(code, "a.Rmd")
    assert symbols.document is True
    assert list(symbols.top_level) == [(8, "library"), (9, "function")]
    assert r_symbols(code).document is False


# ---------- 11. generated files and the test framework ----------

@pytest.mark.parametrize("path,code,generated", [
    ("R/RcppExports.R", "f <- function() 1\n", True),
    ("R/cpp11.R", "", True),
    ("R/import-standalone-purrr.R", "", True),
    ("R/a.R", "# Generated by using Rcpp::compileAttributes() -> do not edit by hand\n", True),
    ("R/b.R", "x <- 1\n\n\n\n# @generated\n", True),
    ("R/c.R", "x <- 1\n\n\n\n\n# do not edit by hand\n", False),
    ("R/d.R", "x <- \"generated by hand\"\n", False),
    ("R/e.R", "# Ordinary code\n", False),
])
def test_generated_r_files(path, code, generated):
    """Mutant: the markers are read beyond the first 5 lines or outside comments, or the names are not read"""
    assert is_generated_r(code, path) is generated


@pytest.mark.parametrize("path,code,framework", [
    ("tests/testthat/test-a.R", "x\n", "testthat"), ("inst/tinytest/test_a.R", "x\n", "tinytest"),
    ("tests/a.R", "test_that(\"x\", {})\n", "testthat"), ("tests/b.R", "library(tinytest)\n", "tinytest"),
    ("R/a.R", "f <- function() 1\n", None),
])
def test_the_test_framework(path, code, framework):
    """Mutant: the framework is not read from the path or the content"""
    assert r_test_framework(path, r_symbols(code, path)) == framework
