"""Guard 1 of the systemic guards: the grid "state x entry point" over each pair of the gate states (unloadable rules,
enforcement off, threshold 0, a scope, an exemption, a required opinion); see tests/test_state_grid.py."""
from conformance.state_cells import define
from conformance.states import PAIRS

globals().update(define(tuple(state.name for state in PAIRS)))


# The pairs whose two states cannot reach one file, each with its reason
_RULES_MADE = ("the rules file makes the {0}, and a rules file that cannot be loaded makes none: no file is in the {0} "
               "while it cannot be loaded (CHANGELOG, a rules file that exists and cannot be loaded)")
APART = {"unloadable+scope-some": _RULES_MADE.format("scope"), "unloadable+exempt": _RULES_MADE.format("exemptions"),
         "unloadable+opinion": _RULES_MADE.format("second opinion")}


def test_the_two_states_of_every_pair_meet_in_a_file(grid):
    """Each pair project has a file both of its states reach (conformance.state_meets.reaches: read from the
    program's answers), or is named in APART with its reason (the second look's L4)"""
    from conformance.state_meets import meeting
    apart = [state.name for state in PAIRS if not meeting(grid.runs[state.name], state.name)]
    assert sorted(apart) == sorted(APART), apart
