"""Guard 1's grid over the second opinion's outcomes, not required (queue row SO-G; the states:
conformance.state_opinions;
the outcomes required: tests/test_state_grid_opinions.py, a module of its own so that each lane carries
half of them): every entry point of the program over a project whose second opinion is named and enabled and gives
no answer (timed out and ended as a tree, printed no JSON, failed, not found, not a program, enabled for another
project). The cells and their assertions are those of the other grid modules (conformance.state_grid); the expected
failures, each with where it is tracked, in conformance.state_expected.

The host's variables the states set (state_opinions.VARIABLES) are put back when the module ends, and every process
a stand-in started is ended by its own id; a test holds that none was left alive by Headrace itself."""
from conformance import state_opinions
from conformance.state_cells import define
from conformance.state_meets import refused_alone
from conformance.states import OPINIONS, PROJECTS, run_states

NAMES = tuple(state.name for state in OPINIONS if state_opinions.outcome_of(state.name)[1] is False)

_host = state_opinions.host_fixture()
globals().update(define(NAMES))


def test_every_outcome_is_a_state():
    assert NAMES == tuple(f"opinion-{outcome}{state_opinions.NOT_REQUIRED}" for outcome in state_opinions.NAMES)
    assert set(state_opinions.outcomes()) == set(state_opinions.NAMES)


def test_every_checked_file_carries_the_outcome_of_its_state(grid):
    """The cells hold what is said of a file the opinion gave no answer for: here every checked file is one, with
    a reason of its state (none answered, so no cell of the state is empty by an answer)"""
    from conformance.result_projects import CHECKED
    wrong = {}
    for name in NAMES:
        reasons = state_opinions.outcomes()[state_opinions.outcome_of(name)[0]].reasons
        found = [(grid.runs[name]["file"][("api.check_file", rel)].get("second_opinion") or {}) for rel in CHECKED]
        if [(field.get("state"), field.get("reason") in reasons) for field in found] != [("not_checked", True)] * 3:
            wrong[name] = found
    assert wrong == {}


def test_the_column_closes_is_held_by_the_writes(grid, tmp_path_factory):
    """As tests/test_state_grid.py holds it for the other states: an opinion that is not required refuses none of
    the writes the plain rules make"""
    plain = run_states(tmp_path_factory, ["rules"])["rules"]
    assert [name for name in NAMES if bool(refused_alone(grid.runs[name], plain, name)) != PROJECTS[name].closes] == []
    assert all(PROJECTS[name].closes is False for name in NAMES)
