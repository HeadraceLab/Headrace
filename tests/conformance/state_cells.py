"""The tests of guard 1's grid over a group of projects (define(names) gives a test module its globals).

A cell is one assertion at one project and entry point (or the project's directory). It holds when its list of what
is wrong equals the list conformance.state_expected names for it (empty for every cell not named there): an expected
failure is exact, so a repair that lands turns the cell red until its entry goes, and a second defect in the same cell
is seen. A cell that does not apply is not generated; NOT_APPLICABLE names why, and a test counts them."""
from typing import Dict, List, Tuple

import pytest

from conformance.state_counts import one_count, others
from conformance.state_effect import claims, in_effect, shown
from conformance.state_expected import EXPECTED
from conformance.state_grid import CELLS, directory_said, directory_verdict, no_pass, one_verdict, state_said
from conformance.states import PROJECTS, run_states, said

PER_ENTRY = ("verdict", "no pass", "said")
PER_PROJECT = ("directory verdict", "count", "directory said", "in effect", "claims")


def not_applicable(assertion: str, name: str) -> str:
    """Why a cell does not apply ("" when it does)"""
    if assertion == "no pass" and not PROJECTS[name].closes:
        return "the state does not close the gate"
    if assertion == "said" and not any(said().get(part, ((),))[0] for part in PROJECTS[name].parts):
        return "no part of the state has a word"
    return ""


def cells(names) -> Tuple[List[Tuple[str, str, str]], List[Tuple[str, str, str, str]]]:
    """(the cells, the cells that do not apply with their reason)"""
    found, skipped = [], []
    for name in names:
        for assertion, entries in [(item, CELLS) for item in PER_ENTRY] + [(item, ("directory",)) for item in
                                                                          PER_PROJECT]:
            why = not_applicable(assertion, name)
            for entry in entries:
                (skipped.append((assertion, name, entry, why)) if why else found.append((assertion, name, entry)))
    return found, skipped


def _expected(cell) -> List[str]:
    return list(EXPECTED[cell][1]) if cell in EXPECTED else []


class Grid:
    """The runs of the projects and the outputs around them, made once"""

    def __init__(self, tmp_path_factory, names):
        self.runs, self.base, self.cache = run_states(tmp_path_factory, names), tmp_path_factory.mktemp("cells"), {}

    def _around(self, name, key, make):
        if (name, key) not in self.cache:
            self.cache[(name, key)] = make(self.base / f"{key}-{name.replace('+', '_')}")
        return self.cache[(name, key)]

    def check(self, assertion, name, entry) -> List[str]:
        run = self.runs[name]
        listed = [item["file"] for item in run["directory"]["cli.check.json"].get("files", [])]

        def extra():
            return self._around(name, "others", lambda base: others(base, name, listed))

        def seen():
            return self._around(name, "shown", lambda base: shown(base, name))
        return {"verdict": lambda: one_verdict(run, entry, name), "no pass": lambda: no_pass(run, entry, name),
                "said": lambda: state_said(run, entry, name), "directory verdict": lambda: directory_verdict(run, name),
                "count": lambda: one_count(run, name, extra()),
                "directory said": lambda: directory_said(run, name, extra()),
                "in effect": lambda: in_effect(run, name, seen()), "claims": lambda: claims(run, name, seen())}[
            assertion]()


def define(names) -> Dict:
    found, skipped = cells(names)

    @pytest.fixture(scope="module")
    def grid(tmp_path_factory):
        return Grid(tmp_path_factory, names)

    @pytest.mark.parametrize("assertion, name, entry", found, ids=["|".join(cell) for cell in found])
    def test_cell(grid, assertion, name, entry):
        found, expected = grid.check(assertion, name, entry), _expected((assertion, name, entry))
        assert found == expected, "; ".join(found) or "the cell holds, but its expected failure is gone"

    def test_the_cells_that_do_not_apply_are_counted():
        assert len(found) + len(skipped) == len(names) * (len(PER_ENTRY) * len(CELLS) + len(PER_PROJECT))
        assert all(why for *_, why in skipped)

    return {"grid": grid, "test_cell": test_cell,
            "test_the_cells_that_do_not_apply_are_counted": test_the_cells_that_do_not_apply_are_counted}
