"""Naming for R files (checkers/naming_r.py; design section 8, decisions 7 and 9, H1, H4, M15; tests 31-33 of
section 14, cluster C).

- 31: the R defaults (functions and top-level variables snake_case, classes PascalCase, constants unchecked, files
  snake_case or kebab-case), the dot.case style, the variables key, leading dots and underscores stripped before the
  style check, R's hook names, backtick names and class members exempt, the file stems (one leading _, the
  conventional stems, a numbered prefix);
- 32: S3 methods exempt (NAMESPACE S3method, a literal s3_register, an own, a base or a declared package's generic)
  and lintr's nolint suppressions;
- 33: infer_r_naming (functions, variables) and generate_rules(template=) keeping the inferred naming.

Each docstring names the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace
from headrace.checkers.naming import NamingChecker, STYLE_CHECKS
from headrace.config_normalize import NAMING_STYLE_KEYS, _ConfigNormalize

R_DEFAULTS = {"files": "snake_case|kebab-case", "classes": "PascalCase", "functions": "snake_case",
              "variables": "snake_case", "constants": None}


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _naming(code, path="R/clean.R", config=None, **kwargs):
    return [(v.line, v.severity, v.message, v.suggestion)
            for v in NamingChecker(config or {}, "r", **kwargs).check(code, path)]


def _messages(code, path="R/clean.R", config=None, **kwargs):
    return [message for _, _, message, _ in _naming(code, path, config, **kwargs)]


# ---------- 31. defaults, dot.case, variables, exemptions, file stems ----------

def test_the_r_defaults():
    """Mutant: a default changed, or constants checked"""
    assert NamingChecker.LANGUAGE_DEFAULTS["r"] == R_DEFAULTS
    assert NamingChecker.has_rules("r")
    assert NamingChecker.default_naming("r") == {key: value for key, value in R_DEFAULTS.items() if value}


def test_the_dot_case_style():
    """dot.case: lower-case words joined by dots (read.csv). Mutant: upper case, underscores or a leading digit
    accepted, or snake_case accepting a dot"""
    check = STYLE_CHECKS["dot.case"]
    assert check("read.csv") and check("as.data.frame2") and check("run")
    assert not check("Read.csv") and not check("read_csv") and not check("readCsv") and not check("2read")
    assert not STYLE_CHECKS["snake_case"]("read.csv")


def test_the_variables_key_is_a_naming_style_key():
    """Mutant: variables left out of the normalized keys"""
    assert "variables" in NAMING_STYLE_KEYS
    warnings = []
    assert _ConfigNormalize._normalize_naming({"variables": 5}, warnings.append) == {}
    assert warnings == ["naming.variables should be a naming style name (such as snake_case) or null, using the "
                        "default value"]


CODE = """badName <- function(x) x
good_name <- function(x) x
myVar <- read.csv("a.csv")
my_var <- read.csv("a.csv")
MAX_N <- 10
maxN <- 10
alias_Of <- dplyr::filter
.wrap_arrow <- function(x) x
.wrapArrow <- function(x) x
.hidden_Value <- f()
.onLoad <- function(lib, pkg) NULL
.onAttach <- function(lib, pkg) NULL
.Last.lib <- function(path) NULL
..data.. <- f()
`my fun` <- function(x) x
Widget <- R6::R6Class("Widget", public = list(doIt = function() 1))
setClass("bar_cls", representation(x = "numeric"))
"""


def test_functions_variables_and_classes():
    """Functions and top-level variables (kind value) snake_case; literals (constants) and aliases unchecked; leading
    dots and underscores stripped before the style check; R's hook names, ..x.. names, backtick names, class
    generators and R6 members exempt; classes PascalCase. Mutant: constants or aliases checked, the strip dropped,
    a hook reported, a member or the generator checked"""
    assert _naming(CODE) == [
        (1, "warning", "function name 'badName' does not follow the naming convention", "use snake_case naming"),
        (3, "info", "variable name 'myVar' does not follow the naming convention",
         "use snake_case naming for top-level variables"),
        (9, "warning", "function name '.wrapArrow' does not follow the naming convention", "use snake_case naming"),
        (10, "info", "variable name '.hidden_Value' does not follow the naming convention",
         "use snake_case naming for top-level variables"),
        (17, "warning", "class name 'bar_cls' does not follow the naming convention", "use PascalCase naming"),
    ]


def test_the_configured_styles_apply():
    """Mutant: the variables key not read, or dot.case unknown"""
    config = {"functions": "dot.case", "variables": "camelCase"}
    assert _messages("read.data <- function(x) x\nmyVar <- f()\nmy_var <- f()\n", config=config) == [
        "variable name 'my_var' does not follow the naming convention"]
    assert _messages("myVar <- f()\n", config={"variables": None}) == []


def test_nested_functions_and_locals_are_checked_as_functions_only():
    """A named function inside a function is a function; a local variable is no top-level variable. Mutant: locals
    checked as variables"""
    assert _messages("outer <- function() {\n  innerFun <- function() 1\n  localVar <- 2\n}\n") == [
        "function name 'innerFun' does not follow the naming convention"]


def test_file_names():
    """The stem before the first dot, one leading _ stripped, a numbered prefix stripped, README/NEWS/CONTRIBUTING/
    LICENSE/index exempt, .r accepted. Mutant: the stem taken after the last dot, every leading _ or no prefix
    stripped, a conventional stem reported"""
    for good in ("R/data-utils.R", "R/data_utils.r", "_targets.R", "_common.R", "_targets_packages.R", "README.Rmd",
                 "README.qmd", "NEWS.Rmd", "index.qmd", "analysis/02_clean.R", "analysis/02a-clean.R",
                 "R/utils.data.R", "vignettes/intro.Rmd"):
        assert _naming("", good) == [], good
    assert _naming("", "R/dataUtils.R") == [
        (0, "info", "file name 'dataUtils.R' does not follow the naming convention",
         "use snake_case or kebab-case naming (with the .R extension)")]
    assert _messages("", "__double.R") == ["file name '__double.R' does not follow the naming convention"]
    assert _messages("", "02_Clean.R") == ["file name '02_Clean.R' does not follow the naming convention"]


def test_a_document_is_read_in_its_chunks():
    """Prose is no code. Mutant: the document read as a script"""
    text = "# Title\n\nbadName <- function() 1\n\n```{r}\nanotherBad <- function() 1\n```\n"
    assert _messages(text, "vignettes/intro.Rmd") == [
        "function name 'anotherBad' does not follow the naming convention"]


def test_check_file_runs_the_r_naming(tmp_path):
    """Through the core checker. Mutant: the R branch of NamingChecker.check missing"""
    root = _write(tmp_path, {"R/clean.R": "badName <- function(x) x\n"})
    result = Headrace(str(root), language="r").check_file(str(root / "R" / "clean.R"))
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "function name 'badName' does not follow the naming convention"]
    assert not any(note.startswith("naming") for note in result.skipped_checks)


# ---------- 32. S3 methods and lintr ----------

S3_CODE = """print.my_thing <- function(x, ...) cat("x")
as.data.frame.myTable <- function(x, ...) x
format.someClass <- function(x, ...) "x"
tidy.fitModel <- function(x, ...) x
summarise.lazyFrame <- function(.data, ...) .data
filter.queryObj <- function(.data, ...) .data
describe <- function(x) UseMethod("describe")
describe.rawFrame <- function(x) x
helper.Thing <- function(x) x
"""


def test_s3_methods_of_base_own_and_package_generics_are_exempt(tmp_path):
    """<g>.<rest> is exempt where g is a base S3 generic (print, as.data.frame, format), a generic the project defines
    (describe), or a generic of a shipped package list (tidy of generics, summarise of dplyr) that the sub-project
    declares; helper is none of these. filter is dplyr's generic too, but the package does not declare dplyr there.
    Mutant: the split at the last dot only, the declared check dropped, own generics not read"""
    root = _write(tmp_path, {"DESCRIPTION": "Package: app\nImports: generics, dplyr\n", "R/a.R": S3_CODE,
                             "NAMESPACE": ""})
    checker = NamingChecker({}, "r", project_root=root)
    assert [v.message for v in checker.check(S3_CODE, "R/a.R")] == [
        "function name 'helper.Thing' does not follow the naming convention"]
    root = _write(tmp_path / "loose", {"R/a.R": S3_CODE})
    checker = NamingChecker({}, "r", project_root=root)
    assert [v.message for v in checker.check(S3_CODE, "R/a.R")] == [
        "function name 'tidy.fitModel' does not follow the naming convention",
        "function name 'summarise.lazyFrame' does not follow the naming convention",
        "function name 'filter.queryObj' does not follow the naming convention",
        "function name 'helper.Thing' does not follow the naming convention",
    ]


def test_a_loose_script_uses_the_packages_it_attaches(tmp_path):
    """A file in no sub-project counts the packages it attaches or names as declared. Mutant: a loose file reads no
    package"""
    code = "library(dplyr)\nsummarise.lazyFrame <- function(.data, ...) .data\n"
    assert _messages(code, "analysis/a.R", project_root=tmp_path) == []


def test_namespace_s3method_and_s3_register_exempt_the_method(tmp_path):
    """NAMESPACE S3method(g, cls) exempts g.cls; a literal s3_register("pkg::g", "cls") of any file of the scan
    results exempts g.cls. Mutant: the pairs not read, or the registration read from the checked file only"""
    files = {"DESCRIPTION": "Package: app\n", "NAMESPACE": "S3method(knit_print, myObj)\n",
             "R/a.R": "knit_print.myObj <- function(x, ...) x\nwidget_print.otherObj <- function(x) x\n",
             "R/zzz.R": '.onLoad <- function(...) {\n  s3_register("ext::widget_print", "otherObj")\n}\n'}
    root = _write(tmp_path, files)
    guard = Headrace(str(root), language="r")
    result = guard.check_file(str(root / "R" / "a.R"))
    assert [v.message for v in result.violations if v.type == "naming"] == []
    root = _write(tmp_path / "bare", {k: v for k, v in files.items() if k != "R/zzz.R"})
    result = Headrace(str(root), language="r").check_file(str(root / "R" / "a.R"))
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "function name 'widget_print.otherObj' does not follow the naming convention"]


def test_lintr_nolint_suppressions():
    """# nolint on the line, # nolint start ... # nolint end, and a linter list that names object_name_linter;
    a list naming other linters only suppresses nothing. Mutant: the list ignored, or the region left open"""
    code = ("aBad <- function() 1 # nolint\n"
            "# nolint start\n"
            "bBad <- function() 1\n"
            "cBad <- 2 * f()\n"
            "# nolint end\n"
            "dBad <- function() 1 # nolint: line_length_linter.\n"
            "eBad <- function() 1 # nolint: line_length_linter, object_name_linter.\n"
            "fBad <- function() 1 # nolint start: object_length_linter.\n"
            "gBad <- function() 1\n"
            'hBad <- paste("# nolint")\n')
    assert _messages(code) == [
        "function name 'dBad' does not follow the naming convention",
        "function name 'fBad' does not follow the naming convention",
        "function name 'gBad' does not follow the naming convention",
        "variable name 'hBad' does not follow the naming convention",
    ]


# ---------- 33. the inference and generate_rules(template=) ----------

def _rules(root, template=None):
    from headrace.config import ConfigManager
    manager = ConfigManager(root, language="r")
    return manager.generate_rules() if template is None else manager.generate_rules(template=template)


def _camel_project(tmp_path):
    files = {"DESCRIPTION": "Package: app\n"}
    for i in range(6):
        files[f"R/m{i}.R"] = f"renderPart{i} <- function(x) x\nappState{i} <- reactiveVal(0)\nrun <- function() 1\n"
    files["R/odd.R"] = "odd_one <- function() 1\n"
    return _write(tmp_path, files)


def test_inference_of_a_camel_case_project(tmp_path):
    """shiny's shape: camelCase functions and variables. 6 of 7 counted function names are camelCase (86 %); run
    has no case feature and counts for nothing. Mutant: the variables key not inferred, or the threshold missed"""
    naming = _rules(_camel_project(tmp_path))["naming"]
    assert naming == dict(files="snake_case|kebab-case", classes="PascalCase", functions="camelCase",
                          variables="camelCase")


def test_inference_of_dot_case_and_its_limits(tmp_path):
    """dot.case from five dotted names; S3 methods of base generics, tests and generated files count for nothing;
    fewer than five names keep the default. Mutant: S3 methods counted, tests or generated files counted"""
    files = {f"R/f{i}.R": f"read.data{i} <- function(x) x\nprint.thing{i} <- function(x) x\n" for i in range(5)}
    files.update({"tests/testthat/test-a.R": "".join(f"helperFun{i} <- function() 1\n" for i in range(9)),
                  "R/RcppExports.R": "".join(f"rcppFun{i} <- function() 1\n" for i in range(9))})
    naming = _rules(_write(tmp_path, files))["naming"]
    assert naming["functions"] == "dot.case" and naming["variables"] == "snake_case"
    few = {f"R/f{i}.R": f"readData{i} <- function(x) x\n" for i in range(4)}
    assert _rules(_write(tmp_path / "few", few))["naming"]["functions"] == "snake_case"


def test_a_key_the_rules_file_sets_is_not_inferred(tmp_path):
    """Mutant: the inference overriding an explicit key"""
    root = _camel_project(tmp_path)
    _write(root, {".headrace/rules.yaml": "naming:\n  functions: snake_case\n"})
    assert _rules(root)["naming"]["functions"] == "snake_case"
    assert _rules(root)["naming"]["variables"] == "camelCase"


def test_generate_rules_with_a_template_keeps_the_inferred_naming(tmp_path):
    """H1: the template's keys but naming are written; naming stays as inferred. The preset strict writes its three
    limits and no naming style (the designer's answer 4.5 of 2026-11-29; before it, its constants style was written
    into an R project, where constants are not checked). Mutant: the template's naming replacing the inferred one, or
    the other keys left out"""
    root = _camel_project(tmp_path)
    plain = _rules(root)
    rules = _rules(root, template="strict")
    assert rules["size"] == {"max_file_lines": 300, "max_function_lines": 30, "max_class_methods": 15}
    assert rules["layers"] == plain["layers"]
    assert rules["naming"] == plain["naming"]
    assert rules["naming"]["functions"] == "camelCase" and rules["naming"]["variables"] == "camelCase"
    assert _rules(root, template="cpp_standard")["naming"] == plain["naming"]


def test_generate_rules_rejects_an_unknown_template(tmp_path):
    """Mutant: an unknown name ignored"""
    import pytest
    with pytest.raises(ValueError, match="unknown template 'nope'"):
        _rules(_camel_project(tmp_path), template="nope")
