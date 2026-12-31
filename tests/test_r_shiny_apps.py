"""Standalone Shiny applications as duplicate namespaces (decisions Addendum 6, ruling (2) on cluster C's gap 4): a
directory that holds app.R, or both server.R and ui.R, is a standalone Shiny application and its own namespace of the
duplicate check, together with its subdirectories that hold no such marker; a package's R/ stays its own namespace
and the package's other files another (Addendum 5). Each docstring names the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _duplicates(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.message) for v in result.violations if v.type == "duplication"]


APP = "ui <- fluidPage()\nserver <- function(input, output) {}\nshinyApp(ui, server)\n"


def test_each_application_directory_is_a_namespace_of_its_own(tmp_path):
    """shiny's inst/ examples: two applications (app.R each) both define server, and a third one is split into
    server.R and ui.R: no duplicate. Inside one application its subdirectory joins it: R/plot.R and app.R define
    make_plot, a duplicate. Mutant: the markers not read, or a subdirectory made a namespace of its own"""
    files = {"DESCRIPTION": "Package: demo\n", "R/run.R": "run_example <- function(name) name\n",
             "inst/examples/01_hello/app.R": APP + "make_plot <- function(d) d\n",
             "inst/examples/01_hello/R/plot.R": "make_plot <- function(d) d\n",
             "inst/examples/02_text/app.R": APP,
             "inst/examples/03_split/server.R": "server <- function(input, output) {}\n",
             "inst/examples/03_split/ui.R": "ui <- fluidPage()\n"}
    root = _write(tmp_path, files)
    assert _duplicates(root, "inst/examples/02_text/app.R") == []
    assert _duplicates(root, "inst/examples/03_split/server.R") == []
    assert _duplicates(root, "inst/examples/01_hello/R/plot.R") == [
        (1, "function name 'make_plot' is already defined in other files: inst/examples/01_hello/app.R")]


def test_server_r_alone_is_no_application(tmp_path):
    """A directory with server.R but no ui.R is no application: two such loose scripts defining server are
    duplicates. Mutant: either file taken as a marker alone"""
    files = {"a/server.R": "server <- function(input, output) {}\n",
             "b/server.R": "server <- function(input, output) {}\n"}
    assert _duplicates(_write(tmp_path, files), "a/server.R") == [
        (1, "function name 'server' is already defined in other files: b/server.R")]
    files = {"a/ui.R": "server <- function(input, output) {}\n",
             "b/ui.R": "server <- function(input, output) {}\n"}
    assert _duplicates(_write(tmp_path / "ui", files), "a/ui.R") == [
        (1, "function name 'server' is already defined in other files: b/ui.R")]


def test_a_nested_application_is_its_own_namespace(tmp_path):
    """An application below another one, and a script outside every application: the nearest marker decides, and
    a loose script meets no application's names. Mutant: the outermost marker taken"""
    files = {"apps/app.R": APP, "apps/admin/app.R": APP, "apps/admin/helpers.R": "make_table <- function() 1\n",
             "apps/tables.R": "make_table <- function() 2\n", "tools/server.R": "server <- function() 0\n"}
    root = _write(tmp_path, files)
    assert _duplicates(root, "apps/admin/app.R") == []
    assert _duplicates(root, "apps/tables.R") == []
    assert _duplicates(root, "tools/server.R") == []


def test_the_package_rules_stand(tmp_path):
    """A package's R/ files remain one namespace and its other files outside applications another; an application
    under inst/ is a third. Mutant: the package code flag dropped from the namespace"""
    files = {"DESCRIPTION": "Package: demo\n", "R/a.R": "shared <- function() 1\n",
             "R/b.R": "shared <- function() 2\ntool <- function() 4\n",
             "inst/tools/x.R": "tool <- function() 1\n", "vignettes/y.R": "tool <- function() 2\n",
             "inst/app/app.R": APP + "tool <- function() 3\n"}
    root = _write(tmp_path, files)
    assert _duplicates(root, "R/a.R") == [(1, "function name 'shared' is already defined in other files: R/b.R")]
    assert _duplicates(root, "inst/tools/x.R") == [
        (1, "function name 'tool' is already defined in other files: vignettes/y.R")]
    assert _duplicates(root, "inst/app/app.R") == []
