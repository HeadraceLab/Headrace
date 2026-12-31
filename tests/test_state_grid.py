"""Guard 1 of the systemic guards: the grid "state x entry point" over every state of conformance.states alone (the
pairs of the gate states: tests/test_state_grid_pairs.py). The cells and their assertions are in
conformance.state_grid; the expected failures, each with where it is tracked, in conformance.state_expected."""
from conformance.result_calls import DIRECTORY, ONE_FILE
from conformance.state_cells import define
from conformance.state_expected import EXPECTED
from conformance.state_meets import refused_alone
from conformance.states import PROJECTS, STATES, called

globals().update(define(tuple(state.name for state in STATES)))


def test_every_entry_point_of_the_program_has_its_caller():
    """The grid's entry points are the program's (core_result_fields.ENTRY_POINTS): one without a caller here would be
    a cell nobody runs (class B of the plan, closed for the grid itself)"""
    from headrace.core_result_fields import ENTRY_POINTS
    assert {(entry.scope, entry.name) for entry in ENTRY_POINTS} == \
        {("file", name) for name in ONE_FILE} | {("directory", name) for name in DIRECTORY}


def test_every_expected_failure_names_a_project_of_the_grid():
    assert [key for key in EXPECTED if key[1] not in PROJECTS] == []


def _writes_made(run, name):
    from conformance.state_grid import WRITERS
    from conformance.state_readers import written
    return [f"{entry} {rel}" for entry in WRITERS for rel in called(name) if written(run["file"].get((entry, rel)))]


def test_a_state_marked_closing_refuses_a_write_by_itself_and_one_that_makes_none_is_marked(grid):
    """The column `closes` held by the program's answers (the second look's M1): a state marked closing refuses at
    least one write that the project with the plain rules makes; a state alone that makes no write the plain project
    makes is marked closing (threshold 0 was not)"""
    plain = grid.runs["rules"]
    marked_but_open = [state.name for state in STATES if state.closes and not
                       refused_alone(grid.runs[state.name], plain, state.name)]
    closing_unmarked = [state.name for state in STATES if not state.closes and
                        refused_alone(grid.runs[state.name], plain, state.name) and not
                        set(_writes_made(grid.runs[state.name], state.name)) & set(_writes_made(plain, state.name))]
    assert (marked_but_open, closing_unmarked) == ([], [])
