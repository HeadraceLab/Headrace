"""The dangerous R calls and the custom patterns for R files (design section 6; test 36 of section 14, cluster C).

Each row of the table both ways: <<- and ->> to a global (a class field and a closure variable are none; a write to a
closure variable is a separate info finding behind r.closure_writes, off by default), attach() and setwd(),
rm(list = ls()), eval(parse(text =)) and its str2lang/str2expression forms, system(), system2(), shell() and
processx::run() with a command or args that are not literal, source(), sys.source() and load() of a path that is not
literal (the directory loaders excepted), and the package installers. The own-definition rule, ignore_names, prose
chunks and the custom patterns' masking. Each docstring names the mutant the test catches.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _found(code, path="analysis/run.R", config=None, project_map=None, checker=None):
    checker = checker or ForbiddenPatternChecker(config or {"dangerous_calls": True})
    return [(v.line, v.severity, v.message) for v in checker.check(code, "r", file_path=path,
                                                                   project_map=project_map)]


def _names(code, **kwargs):
    return [message[len("forbidden pattern '"):-len("': dangerous call")] for _, _, message in _found(code, **kwargs)]


def test_r_is_a_pattern_language():
    """Mutant: r left out"""
    assert "r" in PATTERN_LANGUAGES and ForbiddenPatternChecker.supports("r")


def test_global_writes_both_ways():
    """<<- and ->> to a name no enclosing function binds; a top-level <<-; a write to an R6 field and to a closure
    variable are none. Mutant: every <<- reported, or none"""
    code = ("counter <- 0\n"
            "bump <- function() counter <<- counter + 1\n"
            "store <- function(x) x ->> last_value\n"
            "total <<- 0\n"
            "make <- function() { n <- 0; function() n <<- n + 1 }\n"
            "Acc <- R6::R6Class('Acc', portable = FALSE, public = list(n = 0, add = function() n <<- n + 1))\n")
    assert _found(code) == [(2, "warning", "forbidden pattern '<<-': dangerous call"),
                            (3, "warning", "forbidden pattern '<<-': dangerous call"),
                            (4, "warning", "forbidden pattern '<<-': dangerous call")]


def test_closure_writes_are_an_info_finding_behind_their_switch():
    """Off by default; with r.closure_writes an info finding. Mutant: on by default, or at the section's severity"""
    code = "make <- function() { n <- 0; function() n <<- n + 1 }\n"
    assert _found(code) == []
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    checker.r_closure_writes = True
    assert _found(code, checker=checker) == [
        (1, "info", "forbidden pattern '<<- to a closure variable': dangerous call")]


@pytest.mark.parametrize("code,name", [
    ("attach(mtcars)\n", "attach"),
    ("base::setwd('/tmp')\n", "setwd"),
    ("rm(list = ls())\n", "rm(list = ls())"),
    ("rm(list = ls(all.names = TRUE))\n", "rm(list = ls())"),
    ("eval(parse(text = code))\n", "eval(parse())"),
    ("eval(str2lang(text))\n", "eval(str2lang())"),
    ("eval(base::str2expression(text))\n", "eval(str2expression())"),
    ("system(paste('ls', dir))\n", "system"),
    ("system2('git', args = c('log', ref))\n", "system2"),
    ("system2(tool)\n", "system2"),
    ("shell(cmd)\n", "shell"),
    ("processx::run('git', args)\n", "processx::run"),
    ("source(file)\n", "source"),
    ("sys.source(path, envir = env)\n", "sys.source"),
    ("load(paste0(dir, '/x.rda'))\n", "load"),
    ("install.packages('dplyr')\n", "install.packages"),
    ("utils::install.packages(pkgs)\n", "install.packages"),
    ("remotes::install_github('r-lib/cli')\n", "remotes::install_github"),
    ("devtools::install()\n", "devtools::install"),
    ("devtools::install_deps()\n", "devtools::install_deps"),
    ("pak::pak('cli')\n", "pak::pak"),
    ("pak::pkg_install('cli')\n", "pak::pkg_install"),
    ("BiocManager::install('limma')\n", "BiocManager::install"),
])
def test_each_row_is_reported(code, name):
    """Mutant: a row missing"""
    assert _names(code) == [name]


@pytest.mark.parametrize("code", [
    "rm(x, y)\n", "rm(list = c('a', 'b'))\n", "eval(expr)\n", "eval(quote(x + 1))\n",
    "system('ls -l')\n", "system2('git', c('log', '--oneline'))\n", "system2('git', args = 'status')\n",
    "processx::run('git', c('status'))\n", "shell('dir')\n",
    "source('R/setup.R')\n", "source(here::here('R', 'setup.R'))\n", "sys.source(file.path('R', 'a.R'))\n",
    "load('data/x.rda')\n", "lapply(list.files('R', full.names = TRUE), source)\n",
    "for (f in list.files('R', full.names = TRUE)) source(f)\n",
    "obj$setwd('x')\n", "my_attach <- function() 1\nmy_attach()\n", "remotes::local_package_deps()\n",
    "x <- 'attach(y)'\n", "# setwd('/tmp')\n",
])
def test_the_silent_forms(code):
    """Literal commands and paths, the directory loaders, a method, a string and a comment. Mutant: a literal
    reported, or the loaders' inner source(f) reported"""
    assert _found(code) == []


def test_the_own_definition_rule(tmp_path):
    """A bare call of a name the project defines itself (a top-level function of an R file of the scan results, or
    of the checked file) is none; a qualified call still is. Mutant: the rule dropped, or applied to qualified calls"""
    project_map = {"files": [{"path": "R/helpers.R", "top_level_functions": ["setwd"], "r_defines": []}]}
    assert _names("setwd('x')\nbase::setwd('y')\n", project_map=project_map) == ["setwd"]
    assert _names("system <- function(...) NULL\nsystem(cmd)\n") == []


def test_ignore_names_apply():
    """Mutant: ignore_names not read for R"""
    config = {"dangerous_calls": True, "ignore_names": ["<<-", "install*"]}
    assert _names("f <- function() x <<- 1\ninstall.packages('a')\nremotes::install_github('a')\nattach(a)\n",
                  config=config) == ["attach"]


def test_prose_is_no_code_and_custom_patterns_read_the_chunks(tmp_path):
    """In a document only R chunks are code: install.packages() in prose is silent, in a chunk reported; a custom
    pattern is silent in prose and fires in a chunk. Mutant: the document read as a script"""
    text = ("Run install.packages('x') first.\n\n```{r}\ninstall.packages('y')\nlibrary(TODO)\n```\n\n"
            "TODO: write more\n")
    config = {"dangerous_calls": True, "custom": [{"id": "todo", "regex": "TODO"}]}
    assert _found(text, path="vignettes/intro.Rmd", config=config) == [
        (4, "warning", "forbidden pattern 'install.packages': dangerous call"),
        (5, "warning", "forbidden pattern 'todo'")]


def test_check_file_reports_the_calls_with_suggestions(tmp_path):
    """Through the core checker, with the r.closure_writes switch. Mutant: the switch not read"""
    rules = "forbidden_patterns:\n  dangerous_calls: true\nr:\n  closure_writes: true\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules,
                             "run.R": "setwd('/data')\nmake <- function() { n <- 0; function() n <<- n + 1 }\n"})
    result = Headrace(str(root), language="r").check_file(str(root / "run.R"))
    found = [(v.line, v.severity, v.message, v.suggestion) for v in result.violations if v.type == "pattern"]
    assert [item[:3] for item in found] == [
        (1, "warning", "forbidden pattern 'setwd': dangerous call"),
        (2, "info", "forbidden pattern '<<- to a closure variable': dangerous call")]
    assert all(item[3] for item in found)
