"""A red cell of guard 1's grid names what is wrong in it (the second look at d70c56cf, M2): the cells are asserted
inside conformance.state_cells, which pytest rewrites (registered in the conformance package), so that a failing cell
prints its items, each naming its assertion, and mutate.py's kill line carries them."""
import pytest

from conformance import state_cells

WRONG = "assertion 1 (one verdict): src/fine.py: False, expected True"


class _Grid:
    """A grid whose one cell finds one thing wrong, on purpose"""

    def check(self, assertion, name, entry):
        return [WRONG]


def test_a_red_cell_names_its_assertion_and_its_item():
    test_cell = state_cells.define(("rules",))["test_cell"]
    with pytest.raises(AssertionError) as raised:
        test_cell(_Grid(), "verdict", "rules", "api.check_file")
    assert WRONG in str(raised.value)
