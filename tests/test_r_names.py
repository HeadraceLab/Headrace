"""The bounded name lists the R checks ship (src/headrace/r_names.py; design section 11; test 42 of section 14,
cluster C): each list within its bound and written sorted, the base call allowlist pinned to its r-source commit, and
the module importing nothing from Headrace. Each docstring names the mutant the test catches.
"""
import ast
from pathlib import Path

import pytest

from headrace import r_names

SOURCE = Path(r_names.__file__).read_text(encoding="utf-8")
BOUNDS = {"BASE_S3_GENERICS": 150, "DATA_MASKING_FUNCTIONS": 200, "BASE_CALLS": 3000}


def _blocks():
    """(target name, the names of each frozenset(\"\"\"...\"\"\".split()) literal) in source order"""
    tree = ast.parse(SOURCE)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "frozenset" and node.args:
            inner = node.args[0]
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                    and isinstance(inner.func.value, ast.Constant):
                yield node.lineno, inner.func.value.value.split()


@pytest.mark.parametrize("name,bound", sorted(BOUNDS.items()))
def test_each_list_is_within_its_bound(name, bound):
    """Mutant: a list grown past its bound"""
    assert 0 < len(getattr(r_names, name)) <= bound


def test_the_package_generics_and_side_effect_lists_are_within_their_bounds():
    """Mutant: either grown past 150 or 60"""
    assert 0 < sum(len(names) for names in r_names.PACKAGE_S3_GENERICS.values()) <= 150
    assert all(0 < len(names) <= 60 for names in r_names.SIDE_EFFECT_CALLS.values())
    assert set(r_names.SIDE_EFFECT_CALLS) == {"top_level", "anywhere"}
    assert r_names.SIDE_EFFECT_CALLS["top_level"] - r_names.SIDE_EFFECT_CALLS["anywhere"] == {
        "set.seed", "options", "dev.off"}


def test_every_list_is_written_sorted_without_repeats():
    """Mutant: a name out of order or repeated"""
    blocks = list(_blocks())
    assert len(blocks) == 14
    for line, names in blocks:
        assert names == sorted(set(names)), f"line {line}"
    assert sorted(r_names.PACKAGE_S3_GENERICS) == list(r_names.PACKAGE_S3_GENERICS)


def test_the_base_calls_come_from_a_pinned_r_source_commit():
    """Mutant: the source not pinned"""
    assert r_names.BASE_SOURCE.startswith("wch/r-source ") and len(r_names.BASE_SOURCE.split()[1]) == 40
    assert {"sum", "paste0", "lapply", "read.csv", "setwd", "UseMethod", "is.na"} <= r_names.BASE_CALLS
    assert not {name for name in r_names.BASE_CALLS if name.startswith(".")}


def test_the_lists_hold_the_names_the_checks_rely_on():
    """Mutant: a list emptied of a key name"""
    assert {"print", "format", "summary", "as.data.frame"} <= r_names.BASE_S3_GENERICS
    assert {"mutate", "filter", "aes", "tar_target", "with", "subset"} <= r_names.DATA_MASKING_FUNCTIONS
    assert {"write_csv", "saveRDS", "ggsave", "setwd"} <= r_names.SIDE_EFFECT_CALLS["anywhere"]


def test_the_current_dplyr_row_verbs_mask_their_arguments():
    """Mutant: filter_out, slice, slice_sample, slice_head, slice_tail or ungroup left out of DATA_MASKING_FUNCTIONS,
    so a column named bare in their arguments reads as a free use (an implicit_global finding where filter() gives
    none)"""
    from headrace.r_symbols import r_symbols
    code = ("a <- filter(df, height > 1)\nb <- dplyr::filter_out(df, is.na(mass))\nc <- slice(df, which.max(age))\n"
            "d <- slice_sample(df, n = 2, weight_by = size)\ne <- slice_head(df, n = 1, by = grp)\n"
            "f <- slice_tail(df, n = 1, by = team)\ng <- ungroup(df, unit)\n")
    symbols = r_symbols(code, "run.R", masking_calls=r_names.DATA_MASKING_FUNCTIONS, base_calls=r_names.BASE_CALLS)
    assert not {"height", "mass", "age", "size", "grp", "team", "unit"} & {name for name, _ in symbols.free_names}


def test_a_project_function_named_like_a_verb_is_treated_as_the_verb():
    """The GUIDE's "R recognition is approximate" item says a project's own function named like one of these verbs
    is treated as the verb, and the reader does so. Mutants: the sentence dropped; the match made by definition"""
    from headrace.r_symbols import r_symbols
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    item = next(line for line in readme.splitlines() if "**R recognition is approximate**" in line)
    assert ("a project's own function named like one of these verbs (a script's own `slice()`) is treated as the "
            "verb, so the bare names in its arguments are not reported either") in item
    own = r_symbols("slice <- function(x, i) x[i]\nn2 <- slice(c(1, 2), idx)\n", "a.R",
                    masking_calls=r_names.DATA_MASKING_FUNCTIONS, base_calls=r_names.BASE_CALLS)
    assert "idx" not in {name for name, _ in own.free_names}


def test_the_module_imports_nothing_from_headrace():
    """Mutant: an import that could make a cycle"""
    tree = ast.parse(SOURCE)
    assert not [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
