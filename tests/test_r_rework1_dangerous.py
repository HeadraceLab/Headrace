"""Rework R1 of the dangerous R calls and the side-effect writes (checkers/dangerous_calls/r.py and
checkers/r_structure.py; review round 1 of the R milestone): each test was written first and seen failing on
05e22083.

Each docstring names the review item and the mutant the test catches.
"""
from headrace.checkers.patterns import ForbiddenPatternChecker


def _names(code, path="analysis/run.R", project_map=None):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [v.message[len("forbidden pattern '"):-len("': dangerous call")]
            for v in checker.check(code, "r", file_path=path, project_map=project_map)]


# ---------- F11: only a function the project defines shadows a dangerous call ----------

def test_a_value_named_like_a_dangerous_call_shadows_nothing():
    """Review F11. R's function lookup skips values, so `source <- "survey"` leaves source() as it was. Mutant: every
    top-level assignment of the file or of the scan results counts as an own definition"""
    project_map = {"files": [{"path": "analysis/energy.R", "top_level_functions": [],
                              "r_defines": [["load", 1, "value"], ["system", 2, "literal"]]}]}
    code = "source <- 'survey'\nsource(file)\nload(path)\nsystem(cmd)\n"
    assert _names(code, project_map=project_map) == ["source", "load", "system"]


def test_a_function_a_test_file_defines_shadows_nothing():
    """Review F11. A test helper is not loaded by the scripts. Mutant: the test files' definitions count"""
    project_map = {"files": [{"path": "tests/testthat/helper-mocks.R", "top_level_functions": ["setwd"],
                              "r_defines": [["setwd", 1, "function"]]}]}
    assert _names("setwd(dir)\n", project_map=project_map) == ["setwd"]


def test_a_function_the_project_defines_still_shadows_the_call():
    """Review F11, the rule kept. Mutant: the own definitions ignored"""
    project_map = {"files": [{"path": "R/utils.R", "top_level_functions": ["setwd"],
                              "r_defines": [["setwd", 1, "function"]]}]}
    assert _names("setwd(dir)\nsystem <- function(x) x\nsystem(cmd)\n", project_map=project_map) == []


# ---------- F30: eval(parse()) only with text ----------

def test_eval_of_parse_is_reported_only_for_text():
    """Review F30. parse(file = "x.R") reads code from a file like source(). Mutant: every eval(parse(...))
    reported"""
    code = ("eval(parse(file = 'x.R'))\neval(parse(text = txt))\neval(parse('x.R'))\n"
            "eval(parse(text = txt, keep.source = FALSE))\neval(parse(f, n = -1, txt))\neval(str2lang(s))\n")
    assert _names(code) == ["eval(parse())", "eval(parse())", "eval(parse())", "eval(str2lang())"]
