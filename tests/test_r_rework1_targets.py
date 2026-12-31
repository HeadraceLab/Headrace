"""Rework R1 of the _targets.R rule (r.targets_file; design 9(a); review round 1 and the evaluation rulings of the
R milestone): each test was written first and seen failing (or, for a missing test, seen killing its mutant).

Each docstring names the review item or ruling and the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace
from headrace.r_symbols import r_symbols

MESSAGE = "_targets.R should hold target definitions only; move this into a function under R/"


def _targets(tmp_path: Path, code: str):
    for rel, text in {".headrace/rules.yaml": "r:\n  targets_file: true\n", "_targets.R": code}.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="r").check_file(str(tmp_path / "_targets.R"))
    return [(v.line, v.message) for v in result.violations if v.type == "script_structure"]


# ---------- F7: tar_plan(...) is the final list of targets ----------

def test_tar_plan_is_a_target_list():
    """Review F7. Mutant: tar_plan dropped from the target-list calls (M32), so it is a statement of kind other"""
    assert list(r_symbols("tar_plan(\n  tar_target(a, f()),\n  b = g(a)\n)\n").top_level) == [(1, "target_list")]


def test_a_targets_file_ending_in_tar_plan_holds_only_target_definitions(tmp_path):
    """Review F7, end to end. Mutant: M32, which reports the tarchetypes pipeline's final tar_plan(...)"""
    code = "library(targets)\nlibrary(tarchetypes)\ntar_source()\ntar_plan(\n  tar_target(raw, load_raw()),\n" \
           "  model = fit(raw)\n)\n"
    assert _targets(tmp_path, code) == []


# ---------- F17: a bare crew controller call is set-up ----------

def test_a_bare_crew_controller_call_is_allowed(tmp_path):
    """Review F17. Mutant: the crew_controller_ branch dropped (M20b), so a bare controller call is reported"""
    code = "library(targets)\ncrew_controller_local(workers = 2)\ncrew::crew_controller_group(a, b)\n" \
           "print('x')\nlist(tar_target(a, f()))\n"
    assert _targets(tmp_path, code) == [(4, MESSAGE)]


# ---------- Addendum 9: Sys.setenv() is session configuration like options() ----------

def test_sys_setenv_is_allowed_in_the_targets_file(tmp_path):
    """Addendum 9. Mutant: Sys.setenv missing from the allowed bare calls"""
    code = "library(targets)\nSys.setenv(TAR_PROJECT = 'main')\nbase::Sys.setenv(A = '1')\nlist(tar_target(a, f()))\n"
    assert _targets(tmp_path, code) == []


# ---------- F33: the session set-up of real _targets.R files ----------

def test_the_session_set_up_of_real_targets_files(tmp_path):
    """Review F33. A wrapped library() (F23), tar_config_set() and future's plan() configure the session like
    options(); set.seed() (targets seeds each target itself) and a dir.create() guard stay reported. Mutant: the
    set-up calls reported"""
    code = ("suppressPackageStartupMessages(library(targets))\nfuture::plan(future::multisession)\n"
            "plan(multisession)\ntar_config_set(store = '_targets_store')\nset.seed(1)\n"
            "if (!dir.exists('output')) dir.create('output')\nlist(tar_target(a, f()))\n")
    assert _targets(tmp_path, code) == [(5, MESSAGE), (6, MESSAGE)]


# ---------- Addendum 8 (4): _targets.R reads no data at definition time ----------

READS = "_targets.R reads data at definition time; make it a target"


def test_an_assignment_that_reads_data_is_reported(tmp_path):
    """Addendum 8 (4). Mutant: every value assignment allowed (the rule absent), or a read inside a target's
    command, a function body or a plain value reported"""
    code = ("library(targets)\nraw <- read.csv('data/raw.csv')\ncfg <- yaml::read_yaml('config.yml')\n"
            "tbl <- readr::read_csv(\n  'data/b.csv'\n)\nobj <- readRDS('x.rds')\nx <- load('a.rda')\n"
            "dt <- data.table::fread('c.csv')\nj <- jsonlite::fromJSON('d.json')\nxl <- readxl::read_excel('e.xlsx')\n"
            "pq <- arrow::read_parquet('f.parquet')\nt2 <- read.table('g.txt')\n"
            "values <- tibble::tibble(file = c('a', 'b'))\nn <- nrow(values)\n"
            "targets <- list(tar_target(raw2, read.csv('data/raw.csv')))\nreader <- function(p) read.csv(p)\n"
            "targets\n")
    found = _targets(tmp_path, code)
    assert [line for line, message in found if message == READS] == [2, 3, 4, 7, 8, 9, 10, 11, 12, 13]
    assert [(line, message) for line, message in found if message != READS] == [(17, MESSAGE), (18, MESSAGE)]


def test_a_reader_name_qualified_by_another_package_reads_no_data(tmp_path):
    """Addendum 8 (4): the reader names count bare or under base, utils, data.table and jsonlite, and read_*() bare
    or under readr, readxl, arrow and yaml; the same names under another package are no reader. Mutants (round 2
    G4): the package condition of the reader names dropped (`package in (None, 'base', ...)` -> True), or the one
    of read_*() dropped (`package is None or package in TARGETS_READER_PACKAGES` -> True)"""
    code = ("library(targets)\nmeta <- mypkg::load(cfg)\ndoc <- xml2::read_xml(f)\nobj <- base::readRDS('x.rds')\n"
            "raw <- utils::read.csv('a.csv')\nlist(tar_target(a, f()))\n")
    assert [line for line, message in _targets(tmp_path, code) if message == READS] == [4, 5]
