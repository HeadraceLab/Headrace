"""The R naming inference by plurality (config_infer.infer_r_naming; decisions Addendum 6, the ruling on cluster D's
gap 1): with at least 5 counted names, the leading style is written when it holds at least 60 % of them and at
least twice the names of the runner-up; otherwise the default stays. The names the naming check exempts (S3 methods
of base, declared-package, project and registered generics, load hooks, backtick names, R6 and S4 members) are not
counted. Each docstring names the mutant the test catches.
"""
from pathlib import Path

import pytest


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _functions(root: Path) -> str:
    from headrace.config import ConfigManager
    return ConfigManager(root, language="r").generate_rules()["naming"]["functions"]


def _project(tmp_path: Path, camel: int, snake: int, dotted: int = 0, extra=None) -> Path:
    files = {"DESCRIPTION": "Package: app\n"}
    files.update({f"R/c{i}.R": f"renderPart{i} <- function(x) x\n" for i in range(camel)})
    files.update({f"R/s{i}.R": f"render_part_{i} <- function(x) x\n" for i in range(snake)})
    files.update({f"R/d{i}.R": f"render.part{i} <- function(x) x\n" for i in range(dotted)})
    files.update(extra or {})
    return _write(tmp_path, files)


def test_a_clear_plurality_is_written(tmp_path):
    """shiny's shape: 7 of 10 counted function names camelCase (70 %, more than twice the 3 snake_case names).
    Mutant: the 80 % rule of C++ kept"""
    assert _functions(_project(tmp_path, camel=7, snake=3)) == "camelCase"


def test_the_bounds_of_the_rule(tmp_path):
    """60 % and twice the runner-up are both reached at 6, 3 and 1; 6 of 10 against 4 is not twice the runner-up;
    11 of 20 against 5 and 4 is under 60 %; the default (snake_case) stays in both. Mutant: a strict comparison, or
    either condition left out"""
    assert _functions(_project(tmp_path / "edge", camel=6, snake=3, dotted=1)) == "camelCase"
    assert _functions(_project(tmp_path / "close", camel=6, snake=4)) == "snake_case"
    assert _functions(_project(tmp_path / "share", camel=11, snake=5, dotted=4)) == "snake_case"


def test_the_plurality_may_be_a_later_candidate(tmp_path):
    """The leading style wins wherever it stands among the candidates: dot.case 7 against snake_case 3. Mutant: the
    first candidate tried alone"""
    files = {f"R/s{i}.R": f"render_part_{i} <- function(x) x\n" for i in range(3)}
    files.update({f"R/d{i}.R": f"render.part{i} <- function(x) x\n" for i in range(7)})
    assert _functions(_write(tmp_path, files)) == "dot.case"


GENERIC = {"R/generic.R": "describe <- function(x, ...) UseMethod('describe')\n"}
DECLARED = {"DESCRIPTION": "Package: app\nImports: dplyr\n"}
REGISTERED = {"NAMESPACE": "S3method(render, myWidget1)\nS3method(render, myWidget2)\nS3method(render, myWidget3)\n"
                           "S3method(render, myWidget4)\n"}


@pytest.mark.parametrize("extra, methods", [
    (GENERIC, [f"describe.item_{i}" for i in range(4)]),
    (DECLARED, [f"summarise.my_frame{i}" for i in range(4)]),
    (REGISTERED, [f"render.myWidget{i}" for i in range(1, 5)]),
], ids=["project generic", "declared package generic", "NAMESPACE registration"])
def test_s3_methods_the_check_exempts_are_not_counted(tmp_path, extra, methods):
    """5 camelCase functions and 4 S3 methods that match no style (55 % if they counted): the methods of a generic
    another file defines, of a generic of a declared package, and of a NAMESPACE registration are exempt, as in the
    check. Mutant: the inference reading only base R's generics and the file's own"""
    files = {f"R/methods{i}.R": f"{name} <- function(x, ...) x\n" for i, name in enumerate(methods)}
    files.update(extra)
    root = _project(tmp_path, camel=5, snake=0, extra=files)
    assert _functions(root) == "camelCase"


def test_hooks_backtick_names_and_class_members_are_not_counted(tmp_path):
    """Load hooks, backtick names and R6 and S4 members take no style in the check and count for nothing here
    (characterisation of C's exemptions under the new rule). Mutant: a member counted"""
    extra = {"R/zz.R": ".onLoad <- function(lib, pkg) NULL\n`%or_Else%` <- function(a, b) a\n"
                       "Store_Thing <- R6::R6Class('Store_Thing', public = list(get_Value = function() 1, "
                       "set_Value = function(v) v, has_Value = function() TRUE, drop_Value = function() NULL))\n"
                       "setMethod('show_It', 'Store_Thing', function(object) NULL)\n"}
    assert _functions(_project(tmp_path, camel=5, snake=0, extra=extra)) == "camelCase"
