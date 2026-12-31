"""Rework R1 of the implicit-global check (checkers/r_globals.py; review round 1 and the evaluation rulings of
the R milestone): each test was written first and seen failing (or, for a refuted finding, passing) on 05e22083.

Each docstring names the review item or ruling and the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace

GLOBALS = "r:\n  implicit_globals: {enabled: true}\n"


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _globals(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.severity, v.message) for v in result.violations if v.type == "implicit_global"]


# ---------- F3: test files and a package's R/ define nothing for the scripts ----------

def test_a_name_only_a_test_file_or_package_code_defines_is_no_finding(tmp_path):
    """Review F3 (Addendum 5: the definers exclude the test files and a package's R/). data-raw/make.R lies in the
    package's sub-project with R/b.R and the tests, so only the exclusion keeps them from being definers. Mutant:
    the definers read from every R file"""
    files = {".headrace/rules.yaml": GLOBALS, "DESCRIPTION": "Package: app\n", "R/b.R": "limit <- 3\n",
             "tests/testthat/test-a.R": "threshold <- 2\n",
             "data-raw/make.R": "x <- limit + threshold\n"}
    assert _globals(_write(tmp_path, files), "data-raw/make.R") == []


# ---------- F18: several definers ----------

def test_the_hidden_order_message_with_two_and_three_definers(tmp_path):
    """Review F18 (C's deviation 14). Mutant: the verb of the several-definers text (M28), or the a, b and c join"""
    files = {".headrace/rules.yaml": GLOBALS, "a.R": "limit <- 1\nlevel <- 1\n", "b.R": "limit <- 2\nlevel <- 2\n",
             "c.R": "level <- 3\n", "use.R": "x <- limit\ny <- level\n"}
    assert _globals(_write(tmp_path, files), "use.R") == [
        (1, "warning", "uses 'limit', which a.R and b.R define; this file sources none of them, so it works only "
                       "when one of them ran first"),
        (2, "warning", "uses 'level', which a.R, b.R and c.R define; this file sources none of them, so it works "
                       "only when one of them ran first")]


# ---------- F27: a Shiny application loads global.R, then R/, then ui.R, server.R and app.R ----------

SHINY = {".headrace/rules.yaml": GLOBALS, "app/global.R": "max_n <- 10\nbanner <- ui_title\n",
         "app/R/utils.R": "fmt <- function(x) format(x)\n", "app/ui.R": "ui_title <- 'Demo'\nn <- max_n\n",
         "app/server.R": "server <- function(input, output) fmt(max_n)\ndefault <- fmt(1)\n"}


def test_a_shiny_application_is_an_entry_file_of_its_own(tmp_path):
    """Review F27. Shiny sources global.R and the application's R/ before ui.R and server.R, so their names are
    resolved there; a top-level use in global.R of a name ui.R defines runs before it. Mutant: the Shiny application
    directories not read as entry files, so every such name is a hidden order"""
    root = _write(tmp_path, SHINY)
    assert _globals(root, "app/ui.R") == []
    assert _globals(root, "app/server.R") == []
    assert _globals(root, "app/global.R") == [
        (2, "warning", "the Shiny application in app sources this file before app/ui.R, which defines 'ui_title'")]


def test_global_r_runs_before_the_applications_r_files(tmp_path):
    """Review F27: the load order puts global.R before the files of the application's R/, so R/ may use a name
    global.R defines, and a top-level use in global.R of a name R/ defines runs before it. Mutant (round 2 G6):
    files = helpers + [at("global.R")] + ..., which reverses both findings"""
    files = {".headrace/rules.yaml": GLOBALS, "app/global.R": "cfg <- 1\nunits <- unit_names\n",
             "app/R/helper.R": "x <- cfg + 1\nunit_names <- c('a', 'b')\n",
             "app/ui.R": "ui <- x\n", "app/server.R": "server <- function(input, output) NULL\n"}
    root = _write(tmp_path, files)
    assert _globals(root, "app/R/helper.R") == []
    assert _globals(root, "app/global.R") == [
        (2, "warning", "the Shiny application in app sources this file before app/R/helper.R, which defines "
                       "'unit_names'")]


def test_a_single_file_application_with_app_r(tmp_path):
    """Review F27, the app.R form at the root. Mutant: only the ui.R/server.R form read"""
    files = {".headrace/rules.yaml": GLOBALS, "global.R": "default_n <- 5\n",
             "R/plot_helpers.R": "bins_for <- function(n) n\n",
             "app.R": "ui <- fluidPage(numericInput('n', 'n', default_n))\nb <- bins_for(default_n)\n"}
    assert _globals(_write(tmp_path, files), "app.R") == []


# ---------- Addendum 9: one load() finding per loaded file and loader file ----------

def test_repeated_loads_of_one_file_give_one_finding(tmp_path):
    """Addendum 9 (mouse_aging's 06 script loads one file three times). Mutant: a finding per load() call"""
    files = {".headrace/rules.yaml": GLOBALS,
             "scripts/01_prelim.R": "counts <- read.csv('a.csv')\nsave(counts, file = 'r_objects/prelim.rda')\n",
             "scripts/06_plot.R": "load('r_objects/prelim.rda')\nx <- 1\nload('r_objects/prelim.rda')\n"
                                  "load(file = 'r_objects/prelim.rda')\n"}
    assert _globals(_write(tmp_path, files), "scripts/06_plot.R") == [
        (1, "warning", "loads prelim.rda, which only scripts/01_prelim.R writes; this file does not source it, so it "
                       "works only when 01_prelim.R ran first")]


# ---------- Addendum 7 (3): save()/load() pairs follow the entry-file order ----------

PAIR = {".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: true}\n  entry_points: [run.R]\n",
        "scripts/01_prelim.R": "counts <- read.csv('a.csv')\nsave(counts, file = 'r_objects/prelim.rda')\n",
        "scripts/02_model.R": "load('r_objects/prelim.rda')\nfit <- model(counts)\n"}


def test_an_entry_file_that_runs_the_saver_first_resolves_the_load(tmp_path):
    """Addendum 7 (3): the saver is the definer, the loader the user. Mutant: the loads not read with the entry
    files, so the pipeline's own order is a hidden-order finding"""
    files = {**PAIR, "run.R": "source('scripts/01_prelim.R')\nsource('scripts/02_model.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/02_model.R") == []


def test_an_entry_file_that_runs_the_loader_first_is_an_order_finding(tmp_path):
    """Addendum 7 (3). Mutant: the order compared the wrong way round, or the hidden-order text kept"""
    files = {**PAIR, "run.R": "source('scripts/02_model.R')\nsource('scripts/01_prelim.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/02_model.R") == [
        (1, "warning", "run.R sources this file before scripts/01_prelim.R, which writes prelim.rda")]


def test_without_an_entry_file_that_runs_both_the_hidden_order_stands(tmp_path):
    """Addendum 7 (3). Mutant: any entry file resolving the load"""
    files = {**PAIR, "run.R": "source('scripts/02_model.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/02_model.R") == [
        (1, "warning", "loads prelim.rda, which only scripts/01_prelim.R writes; this file does not source it, so it "
                       "works only when 01_prelim.R ran first")]


def test_a_load_inside_a_function_is_resolved_by_an_entry_file_that_runs_both(tmp_path):
    """Addendum 7 (3), like a use inside a function body. Mutant: a load in a function compared by order"""
    files = {**PAIR, "scripts/02_model.R": "fit_all <- function() {\n  load('r_objects/prelim.rda')\n  counts\n}\n",
             "run.R": "source('scripts/02_model.R')\nsource('scripts/01_prelim.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/02_model.R") == []


# ---------- Wave 4 ruling P2a (row 27 (a)): data.table's [ ----------

def _free(code: str):
    from headrace.r_symbols import r_symbols
    return [name for name, _ in r_symbols(code).free_names]


def test_an_argument_name_of_a_bracket_is_no_use():
    """d[j = 2], m[1, drop = FALSE] and l[[k, exact = TRUE]]: j, drop and exact are argument names, as in f(j = 2);
    a == comparison inside [ is no argument name. Mutant: argument names read inside ( only"""
    assert _free("d[j = 2]\nm[1, drop = FALSE]\nl[[k, exact = TRUE]]\nv[a == b]\n") == ["d", "m", "l", "k", "v", "a",
                                                                                         "b"]


def test_a_bracket_with_data_table_syntax_is_data_masking():
    """A [ that holds :=, `:=`(...), by =, keyby =, on = or .SDcols = at its own level, or .(, .N, .SD, .I, .GRP,
    .BY or .EACHI anywhere inside it, is a data.table's: its names are columns. Mutant: one of the signs not read"""
    assert _free("dt[x > cutoff, y := x * 2]\n") == ["dt"]
    assert _free("dt[, `:=`(a = b, c = d)]\n") == ["dt"]
    assert _free("dt[, sum(v), by = grp]\ndt[, sum(v), keyby = grp]\n") == ["dt"]
    assert _free("a[b, on = c(id = key), val]\ndt[, lapply(.SD, f), .SDcols = cols]\n") == ["a", "dt"]
    assert _free("dt[, .(m = mean(x))]\ndt[, n / .N]\ndt[w > 1, list(.I, .GRP, .BY)]\nx[y, .EACHI]\n") == ["dt", "x"]
    assert _free("dt[, f(g(.N, z))]\n") == ["dt"]


def test_every_single_bracket_of_a_file_that_uses_data_table_is_data_masking():
    """A file that attaches or qualifies data.table, or calls setDT() or fread(), reads every [ as a data.table's
    (dt[x > 1, x]); [[ stays an ordinary extraction. Mutant: the file sign not read, or [[ masked too"""
    assert _free("library(data.table)\ndt[x > 1, x]\nl[[k]]\n") == ["library", "dt", "l", "k"]
    assert _free("d <- data.table::as.data.table(r)\nd[x > 1]\n") == ["r", "d"]
    assert _free("setDT(d)\nd[x > 1]\n") == ["setDT", "d"]
    assert _free("d <- fread(p)\nd[x > 1]\n") == ["fread", "p", "d"]


def test_a_data_table_sign_marks_its_own_bracket_only():
    """The other side of the signs (review of wave 4): .N marks the innermost [ only, so an ordinary [ around a
    data.table's keeps its names; by = of a call inside a [ is that call's argument, no sign; merge() and copy() do
    not make a file a data.table file. Mutants: .N marks every open [, by = read at any depth, merge/copy as file
    signs"""
    assert _free("v[dt[, .N] + off]\n") == ["v", "dt", "off"]
    assert _free("v[seq(1, 9, by = step)]\n") == ["v", "seq", "step"]
    assert _free("d <- merge(a, b)\nd[x > 1]\n") == ["merge", "a", "b", "d", "x"]
    assert _free("e <- copy(f)\ne[k]\n") == ["copy", "f", "e", "k"]

def test_an_ordinary_bracket_stays_a_use():
    """Without a data.table sign, v[idx], df[rows, cols] and m[i, j, drop = FALSE] keep their names free, also in
    a file that uses dplyr. Mutant: every [ masked"""
    assert _free("library(dplyr)\nv[idx]\ndf[rows, cols]\nm[i, j, drop = FALSE]\n") == [
        "library", "v", "idx", "df", "rows", "cols", "m", "i", "j"]


def test_the_columns_of_a_data_table_are_no_implicit_global(tmp_path):
    """Row 27 (a)'s smallest case: a.R defines x, cutoff and grp; b.R's data.table code names them as columns, as
    c.R's dplyr code does, and gets no finding (cutoff, a real global data.table finds in the calling scope, goes
    too: the trade dplyr's masking makes); d.R's ordinary v[cutoff] keeps its finding. Mutant: no masking of ["""
    files = {".headrace/rules.yaml": GLOBALS, "a.R": "x <- 1\ncutoff <- 2\ngrp <- 3\n",
             "b.R": "dt[x > cutoff, y := x * 2]\ndt[, .(m = mean(x)), by = grp]\n",
             "c.R": "filter(df, x > cutoff)\nsummarise(group_by(df, grp), m = mean(x))\n",
             "d.R": "v[cutoff]\n"}
    root = _write(tmp_path, files)
    assert _globals(root, "b.R") == [] and _globals(root, "c.R") == []
    assert [message.split(",")[0] for _, _, message in _globals(root, "d.R")] == ["uses 'cutoff'"]
