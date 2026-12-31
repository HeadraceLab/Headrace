"""Rework R1 of the R naming check (checkers/naming_r.py; review round 1 and the evaluation rulings of the R
milestone): each test was written first and seen failing (or, for a missing test, seen killing its mutant).

Each docstring names the review item or ruling and the mutant the test catches.
"""
import pytest

from headrace.checkers.naming import NamingChecker


def _messages(code, path="R/clean.R", config=None):
    return [v.message for v in NamingChecker(config or {}, "r").check(code, path)]


# ---------- F5: R's six load hooks take no style ----------

@pytest.mark.parametrize("hook", [".onLoad", ".onAttach", ".onUnload", ".onDetach", ".Last.lib", ".First.lib"])
def test_each_load_hook_is_exempt(hook):
    """Review F5. Mutant: a name dropped from R_HOOK_NAMES (M26 drops .onUnload, .onDetach and .First.lib), so the
    hook is checked with its dot stripped and reported in a snake_case package"""
    assert _messages(f"{hook} <- function(libpath) NULL\n") == []


# ---------- F6: S4 definitions take the names their generic fixes ----------

def test_s4_methods_validity_and_replacement_methods_are_exempt():
    """Review F6. Mutant: only kind method exempt (M29), so the literal names of setMethod, setValidity and
    setReplaceMethod are checked"""
    code = ('setGeneric("show_me", function(object) standardGeneric("show_me"))\n'
            'setMethod("showMe", "Cls", function(object) 1)\n'
            'setValidity("ValidCls", function(object) TRUE)\n'
            'setReplaceMethod("nameOf", "Cls", function(x, value) x)\n')
    assert _messages(code) == []


# ---------- Addendum 8 (2): Shiny's R/_disable_autoload.R ----------

def test_the_disable_autoload_stem_is_exempt():
    """Addendum 8 (2). Shiny documents the file R/_disable_autoload.R (any case). Mutant: the stem checked like any
    other"""
    config = {"files": "kebab-case"}
    for path in ("R/_disable_autoload.R", "R/_DISABLE_AUTOLOAD.R", "inst/app/R/_Disable_Autoload.r"):
        assert _messages("", path, config) == [], path
    assert _messages("", "R/disable_other.R", config) == [
        "file name 'disable_other.R' does not follow the naming convention"]


# ---------- Addendum 8 (3): is.<x> and as.<x> functions ----------

def test_predicate_and_coercion_names_are_exempt():
    """Addendum 8 (3). base R's convention for predicates and coercions (dplyr's is.tbl, as.tbl). Mutant: the
    names checked like any other function"""
    code = "is.tbl <- function(x) TRUE\nas.tbl <- function(x) x\nis.camelThing <- function(x) TRUE\n" \
           "isOther <- function(x) TRUE\nis. <- function(x) x\n"
    assert _messages(code) == ["function name 'isOther' does not follow the naming convention",
                               "function name 'is.' does not follow the naming convention"]


def test_predicate_and_coercion_names_are_not_counted_by_the_inference(tmp_path):
    """Addendum 8 (3), the inference shares the exemption: 12 is./as. names and 5 camelCase ones infer camelCase.
    Mutant: is./as. names counted as dot.case"""
    from headrace.config import ConfigManager
    (tmp_path / "R").mkdir()
    (tmp_path / "DESCRIPTION").write_text("Package: app\n", encoding="utf-8")
    code = "".join(f"is.thing{i} <- function(x) TRUE\nas.thing{i} <- function(x) x\n" for i in range(6))
    code += "".join(f"makeThing{i} <- function() 1\n" for i in range(5))
    (tmp_path / "R" / "a.R").write_text(code, encoding="utf-8")
    assert ConfigManager(tmp_path, language="r").generate_rules()["naming"]["functions"] == "camelCase"


# ---------- F32 (2)-(4), Q items whose code lies in naming_r and A's reader ----------

def test_the_file_name_suggestion_names_the_documents_own_extension():
    """Review F32 (2). Mutant: every suggestion names the .R extension"""
    from headrace.checkers.naming import NamingChecker
    found = NamingChecker({}, "r").check("", "scripts/Rmd_doc.qmd")
    assert [v.suggestion for v in found] == ["use snake_case or kebab-case naming (with the .qmd extension)"]
    found = NamingChecker({}, "r").check("", "R/dataUtils.R")
    assert [v.suggestion for v in found] == ["use snake_case or kebab-case naming (with the .R extension)"]


def test_a_name_written_in_backticks_takes_no_style():
    """Review F32 (3): CONFIG.md section 3, names written in backticks take no style, syntactic ones too. Mutant:
    the backticks dropped before the check, so `camelBacktick` is reported"""
    code = "`camelBacktick` <- function(x) x\n`otherVar` <- f()\ncamelPlain <- function(x) x\n"
    assert _messages(code) == ["function name 'camelPlain' does not follow the naming convention"]


def test_assign_of_a_literal_is_a_constant():
    """Review F32 (4): CONFIG.md section 3, a literal takes no style. Mutant: assign() always records a value"""
    from headrace.r_symbols import r_symbols
    code = "assign('camelLit', 5)\nassign('camelVal', f())\nassign('camelVec', c(1, 2))\n"
    assert [(a.name, a.value_kind) for a in r_symbols(code).assignments] == [
        ("camelLit", "literal"), ("camelVal", "value"), ("camelVec", "literal")]
    assert _messages(code) == ["variable name 'camelVal' does not follow the naming convention"]
