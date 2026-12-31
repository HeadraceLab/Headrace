"""Guard 1 of the systemic guards: the three further rows of the grid (the lead's open point 4 of 2026-12-01), each a
state or shape over projects of conformance.states: the current directory removed (a surroundings row), a symbolic
link to each file of the project (a shape), `.headrace` that cannot be searched (a state). The rows and what their cells
assert are in conformance.state_rows; a cell holds when its list of what is wrong equals the one
conformance.state_expected names for it (empty for every cell not named there). A row that cannot be made on this
system (Windows; a root user) generates no cell: NOT_APPLICABLE names why, and a test counts them."""
from typing import Dict, List, Tuple

import pytest

from conformance import state_rows, state_ways
from conformance.state_expected import EXPECTED
from conformance.states import PROJECTS, STATES

PLAN: Dict[str, Tuple[Tuple[str, ...], List[str]]] = {
    "cwd-removed": (state_rows.CWD_PROJECTS, state_rows.cwd_entries()),
    "linked": (tuple(state.name for state in STATES), list(state_rows.LINKED_OUTPUTS)),
    "unsearchable": (("rules",), state_rows.unsearchable_entries()),
    "unlisted": (("rules",), state_rows.unsearchable_entries()),
    "dead-link": (("rules",), state_rows.unsearchable_entries()),
    "link-loop": (("rules",), state_rows.unsearchable_entries()),
    "one-answer": (("rules",), state_ways.ways_entries()),
}
CELLS = [(row, name, entry) for row, (names, entries) in PLAN.items() if not state_rows.not_applicable(row)
         for name in names for entry in entries]
NOT_APPLICABLE = [(row, name, entry, state_rows.not_applicable(row)) for row, (names, entries) in PLAN.items()
                  if state_rows.not_applicable(row) for name in names for entry in entries]


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    """(row, project) -> its answers, made the first time a cell asks"""
    made: Dict = {}
    run = {"cwd-removed": state_rows.run_cwd_removed, "linked": state_rows.run_linked,
           "unsearchable": state_rows.run_unsearchable, "unlisted": state_rows.run_unlisted,
           "dead-link": state_rows.run_dead_link, "link-loop": state_rows.run_link_loop,
           "one-answer": state_ways.run_one_answer}

    def answers(row: str, name: str) -> Dict:
        if (row, name) not in made:
            made[(row, name)] = run[row](tmp_path_factory.mktemp(f"{row}-{name}"), name)
        return made[(row, name)]
    return answers


def _wrong(row: str, entry: str, answer) -> List[str]:
    if row == "cwd-removed":
        return state_rows.cwd_removed(answer)
    if row == "linked":
        return state_rows.one_entry(entry, answer)
    if row == "unlisted":
        return state_rows.unlisted(entry, answer)
    if row in ("dead-link", "link-loop"):
        return state_rows.dead_link(entry, answer)
    if row == "one-answer":
        return state_ways.one_answer(entry, answer)
    return state_rows.unsearchable(entry, answer)


@pytest.mark.parametrize("row, name, entry", CELLS, ids=["|".join(cell) for cell in CELLS])
def test_cell(rows, row, name, entry):
    expected = list(EXPECTED[(row, name, entry)][1]) if (row, name, entry) in EXPECTED else []
    found = _wrong(row, entry, rows(row, name)[entry])
    assert found == expected, "; ".join(found) or "the cell holds, but its expected failure is gone"


def test_the_cells_that_do_not_apply_are_counted():
    assert len(CELLS) + len(NOT_APPLICABLE) == sum(len(names) * len(entries) for names, entries in PLAN.values())
    assert all(why for *_, why in NOT_APPLICABLE)


def test_each_row_reaches_every_entry_point_of_its_kind():
    """The rows take their entry points from the program's tables (core_result_fields.ENTRY_POINTS, the MCP tools):
    the current directory row every one of them, the unsearchable row every command-line one"""
    from headrace.core_result_fields import ENTRY_POINTS
    from headrace.tools import get_all_tools
    every = {f"{entry.scope}:{entry.name}" for entry in ENTRY_POINTS}
    assert every | {f"tool:{tool.get_name()}" for tool in get_all_tools()} <= set(state_rows.cwd_entries())
    assert {name for name in every if ":cli." in name} <= set(state_rows.unsearchable_entries())


def test_every_expected_failure_of_a_row_names_a_cell():
    keys = [key for key in EXPECTED if key[0] in PLAN]
    assert [key for key in keys if key[1] not in PROJECTS or key[2] not in PLAN[key[0]][1]] == []
