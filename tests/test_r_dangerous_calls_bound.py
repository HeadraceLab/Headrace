"""The dangerous R calls through the binding (design K10, Line A1, row C09-21; the designer's answer 8 of 2026-12-19):
an expression that parses text is read through the parentheses around it and by its qualified name, judged once by
the one judge of a qualified name (_r_unqualified: base:: and utils:: are the bare name, any other package keeps its
name), so eval((parse(text = s))), eval(rlang::parse_expr(s)) and, in a file that attaches rlang, eval(parse_expr(s))
report; do.call() calls the function its first argument names (a string or a name, bare or qualified), judged with the
arguments of its list() as the direct call is, so do.call("system", list(cmd)) reports system, at the line of the call.
Each finding has its twin that is none, and nothing moves where the check is off.
"""
import pytest

from headrace.checkers.patterns import ForbiddenPatternChecker

ON = {"dangerous_calls": True}


def _found(code, config=None, project_map=None):
    checker = ForbiddenPatternChecker(config or ON)
    return [(v.line, v.message) for v in checker.check(code, "r", file_path="analysis/run.R", project_map=project_map)]


def _names(code, **kwargs):
    return [message[len("forbidden pattern '"):-len("': dangerous call")] for _, message in _found(code, **kwargs)]


# ---------- eval of parsed text, through parentheses and qualified names ----------

@pytest.mark.parametrize("code, name", [
    ("eval((parse(text = s)))\n", "eval(parse())"),
    ("eval(((str2lang(s))))\n", "eval(str2lang())"),
    ("eval( ( str2expression(s) ) )\n", "eval(str2expression())"),
    ("eval(base::parse(text = s))\n", "eval(parse())"),
    ("base::eval((base::str2lang(s)))\n", "eval(str2lang())"),
    ("eval(rlang::parse_expr(s))\n", "eval(rlang::parse_expr())"),
    ("eval(rlang::parse_exprs(s))\n", "eval(rlang::parse_exprs())"),
    ("eval((rlang::parse_quo(s, env)))\n", "eval(rlang::parse_quo())"),
    ("eval(rlang::parse_quos(s, env))\n", "eval(rlang::parse_quos())"),
    ("library(rlang)\neval(parse_expr(s))\n", "eval(rlang::parse_expr())"),
    ("require(rlang)\neval(parse_exprs(s))\n", "eval(rlang::parse_exprs())"),
])
def test_eval_of_parsed_text_reports_through_parentheses_and_qualified_names(code, name):
    assert _names(code) == [name]


@pytest.mark.parametrize("code", [
    "eval((quote(x)))\n",
    "eval((x))\n",
    "eval((parse(file = 'x.R')))\n",  # parse of a file reads a file, as source() does
    "eval(rlang::expr(x))\n",
    "eval(parse_expr(s))\n",  # rlang not attached: a parse_expr the check cannot name
    "eval(other::parse(text = s))\n",
    "eval(other::parse_expr(s))\n",
    "parse_expr <- function(s) s\nlibrary(rlang)\neval(parse_expr(s))\n",  # the file's own parse_expr
])
def test_the_twins_of_eval_are_none(code):
    assert _names(code) == []


def test_rm_with_a_qualified_ls_is_judged_by_the_same_judge():
    """The head of rm's list argument is judged by _r_unqualified too: base::ls and utils::ls are ls"""
    assert _names("rm(list = base::ls())\nrm(list = utils::ls())\nrm(list = other::ls())\n") == [
        "rm(list = ls())", "rm(list = ls())"]


# ---------- do.call: the function its first argument names ----------

@pytest.mark.parametrize("code, line, name", [
    ('do.call("system", list(cmd))\n', 1, "system"),
    ("do.call(system, list(cmd))\n", 1, "system"),
    ("do.call(what = 'system', args = list(cmd))\n", 1, "system"),
    ("do.call(args = list(cmd), what = system)\n", 1, "system"),
    ("x <- 1\ndo.call(base::system, list(cmd))\n", 2, "system"),
    ('base::do.call("system2", list("git", args))\n', 1, "system2"),
    ('do.call("processx::run", list("git", args))\n', 1, "processx::run"),
    ("do.call(system, args)\n", 1, "system"),  # arguments the check cannot read: the command is no literal
    ('do.call("setwd", list(dir))\n', 1, "setwd"),
    ('do.call(install.packages, list("cli"))\n', 1, "install.packages"),
    ("do.call(eval, list(parse(text = s)))\n", 1, "eval(parse())"),
    ("do.call(rm, list(list = ls()))\n", 1, "rm(list = ls())"),
    ('do.call(\n  "system",\n  list(cmd)\n)\n', 1, "system"),
])
def test_do_call_reports_the_function_it_calls_at_the_line_of_the_call(code, line, name):
    assert _found(code) == [(line, f"forbidden pattern '{name}': dangerous call")]


@pytest.mark.parametrize("code", [
    'do.call("paste", list(x, y))\n',
    "do.call(paste, list(x))\n",
    'do.call("system", list("ls -l"))\n',  # a literal command, as system("ls -l") is none
    "do.call(system2, list('git', c('status')))\n",
    "do.call(f, list(cmd))\n",  # a function the check cannot name
    "do.call(fns[[1]], list(cmd))\n",
    "do.call(eval, list(quote(x)))\n",
    "do.call(eval, args)\n",  # eval's rule needs the parsed text, which the check cannot read here
    "do.call(rm, list(x))\n",
    'do.call("obj$system", list(cmd))\n',
    'system <- function(...) NULL\ndo.call("system", list(cmd))\n',  # the project's own system
    "do.call()\n",
])
def test_the_twins_of_do_call_are_none(code):
    assert _names(code) == []


def test_ignore_names_written_for_the_called_name_matches_the_do_call_finding():
    code = 'do.call("system", list(cmd))\neval(rlang::parse_expr(s))\n'
    assert _names(code) == ["system", "eval(rlang::parse_expr())"]
    assert _names(code, config={"dangerous_calls": True, "ignore_names": ["system", "eval*"]}) == []


def test_the_own_definition_rule_of_another_file_holds_for_do_call():
    project_map = {"files": [{"path": "R/helpers.R", "top_level_functions": ["system"], "r_defines": []}]}
    assert _names('do.call("system", list(cmd))\ndo.call(base::system, list(cmd))\n', project_map=project_map) == [
        "system"]


@pytest.mark.parametrize("code", [
    "eval((parse(text = s)))\n", "eval(rlang::parse_expr(s))\n", "library(rlang)\neval(parse_expr(s))\n",
    'do.call("system", list(cmd))\n', "do.call(system, args)\n", "do.call(eval, list(parse(text = s)))\n",
])
def test_where_the_check_is_off_no_new_form_gives_a_finding(code):
    assert _found(code) != []
    assert _found(code, config={"dangerous_calls": False}) == []


def test_rm_reads_its_list_through_parentheses_as_eval_does():
    """The look's k10a1-9: the list of rm() is read through the parentheses around it (announced)"""
    assert _names("rm(list = (ls()))\nrm(list = ((x)))\n") == ["rm(list = ls())"]


def test_source_and_load_through_do_call_are_not_judged():
    """The look's k10a1-5: a stated limit (CONFIG.md): source(), sys.source() and load() are judged only where they
    are called directly"""
    assert _names('do.call("source", list(path))\ndo.call(load, list(f))\nsource(path)\n') == ["source"]
