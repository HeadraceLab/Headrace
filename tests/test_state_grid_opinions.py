"""Guard 1's grid over the second opinion's outcomes, required (queue row SO-G; the states: conformance.state_opinions;
the outcomes not required: tests/test_state_grid_opinions_not_required.py, a module of its own so that each lane carries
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

NAMES = tuple(state.name for state in OPINIONS if state_opinions.outcome_of(state.name)[1] is True)

_host = state_opinions.host_fixture()
globals().update(define(NAMES))


def test_every_outcome_is_a_state():
    assert NAMES == tuple(f"opinion-{outcome}" for outcome in state_opinions.NAMES)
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


def test_at_the_time_limit_no_process_of_the_stand_in_is_left(tmp_path):
    """The timed-out state's stand-in starts a child and sleeps: at the time limit Headrace ends both (the tree), and
    neither is alive right after the check (the stand-ins bound themselves at 30 seconds, so a later look proves
    nothing)"""
    from _second_opinion_provider import gone
    from conformance.states import build_state
    from headrace import Headrace
    before = len(state_opinions.MADE)
    root = build_state(tmp_path, "opinion-timed-out")
    assert Headrace(str(root)).check_file("src/fine.py").second_opinion["reason"] == "timed_out"
    pids = list(state_opinions.started(state_opinions.MADE[before:]))
    assert len(pids) == 2 and [pid for pid in pids if not gone(pid, within=2.0)] == []


def test_the_column_closes_is_held_by_the_writes(grid, tmp_path_factory):
    """As tests/test_state_grid.py holds it for the other states: a required opinion that gave no answer refuses the
    writes the plain rules make"""
    plain = run_states(tmp_path_factory, ["rules"])["rules"]
    assert [name for name in NAMES if bool(refused_alone(grid.runs[name], plain, name)) != PROJECTS[name].closes] == []
    assert all(PROJECTS[name].closes is True for name in NAMES)
