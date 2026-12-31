"""The loop variables of foreach (decisions Addendum 6, ruling (1) on cluster C's gap 2): the named arguments of
foreach(...) on the left of %do%, %dopar% or %:% bind those names for the right operand, so they are no free use
there (r_symbols' free names, which check (b), implicit globals, reads). Each docstring names the mutant the test
catches.
"""
from pathlib import Path

from headrace import Headrace
from headrace.r_symbols import r_symbols


def _free(code: str):
    return [name for name, _ in r_symbols(code).free_names]


def test_the_named_arguments_bind_in_the_braced_body():
    """foreach(x = xs, .combine = c) %dopar% { f(x) + y }: x is bound in the body; xs, f, y and the value of
    .combine stay free. Mutant: the operator not read"""
    assert _free("res <- foreach(x = xs, .combine = c) %dopar% {\n  f(x) + y\n}\n") == ["foreach", "xs", "c", "f", "y"]


def test_an_unbraced_body_and_the_qualified_call():
    """%do% with a call as its body, and foreach::foreach. Mutant: only a braced body read, or the name compared
    with its package"""
    assert _free("s <- foreach(i = 1:3) %do% sqrt(i)\n") == ["foreach", "sqrt"]
    assert _free("s <- foreach::foreach(i = 1:3) %do% sqrt(i)\n") == ["sqrt"]


def test_nested_loops_bind_through_the_chain():
    """foreach(a = ...) %:% foreach(b = ...) %dopar% { a + b }: both names are bound in the final body. Mutant: the
    scope of the first loop ending at the second foreach() call"""
    assert _free("m <- foreach(a = 1:2) %:% foreach(b = 1:3) %dopar% {\n  a + b\n}\n") == ["foreach"]


def test_a_name_outside_the_body_stays_free():
    """The name is bound in the body only: a use after the loop and one inside another call are free, and a call
    other than foreach binds nothing. Mutant: the name bound for the rest of the file, or for any call"""
    code = "r <- foreach(x = xs) %do% x\nprint(x)\n"
    assert dict(r_symbols(code).free_names)["x"] == 2
    assert "x" in _free("r <- bar(x = 1) %do% x\n")


def test_two_loops_bind_their_own_bodies():
    """Two loops over i, nested ones merged, and a use between two separate loops that stays free. Mutant: the
    ranges of a name merged into one"""
    code = ("a <- foreach(i = 1:2) %do% {\n  foreach(i = 1:3) %do% i\n  i\n}\nprint(i)\n"
            "b <- foreach(i = 2:3) %do% i\n")
    assert dict(r_symbols(code).free_names)["i"] == 5


def test_inside_a_function():
    """A loop in a function body binds its variable there. Mutant: loops inside functions skipped"""
    assert _free("f <- function() foreach(z = 1:3) %do% g(z)\n") == ["foreach", "g"]


def test_the_implicit_global_check_reports_only_the_truly_free_name(tmp_path):
    """mouse_aging's shape: a.R defines x and k at top level; b.R's loop over x reads k, which is free. Mutant: the
    loop variable reported"""
    files = {".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: true}\n", "a.R": "x <- 1\nk <- 2\n",
             "b.R": "res <- foreach(x = 1:3) %dopar% {\n  x * k\n}\n"}
    for rel, text in files.items():
        path = Path(tmp_path, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="r").check_file(str(tmp_path / "b.R"))
    assert [v.message.split(",")[0] for v in result.violations if v.type == "implicit_global"] == ["uses 'k'"]
