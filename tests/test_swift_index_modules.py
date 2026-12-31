"""swift_index_modules: the closure walk of the module index. _IndexModules._close walks the dependency graph from a
module (cycle_search.close_reach, Tarjan's algorithm, iterative: the walk the C# project index shares since
hygiene-1c) and stores, for every module the walk closes, what it reaches and its closure, that and the module itself
(self-compliance design B-swift, section 6). The cases of the component close as such moved to
tests/test_cycle_search.py with the function; these hold the two tables the module index stores."""
from headrace.swift_index_modules import _IndexModules


def _close(start, edges, reaches=None):
    """Walk from start; (reaches, closures) afterwards. _close reads nothing of its instance."""
    reaches, closures = dict(reaches or {}), {}
    _IndexModules._close(object(), start, edges, reaches, closures)
    return reaches, closures


def test_a_module_alone_reaches_nothing_and_closes_over_itself():
    reaches, closures = _close("A", {})
    assert reaches == {"A": frozenset()} and closures == {"A": frozenset({"A"})}


def test_a_module_that_names_itself_is_a_cycle_and_reaches_itself():
    reaches, closures = _close("A", {"A": ("A",)})
    assert reaches == {"A": frozenset({"A"})} and closures == {"A": frozenset({"A"})}


def test_the_members_of_a_cycle_share_what_the_cycle_reaches():
    reaches, closures = _close("A", {"A": ("B",), "B": ("A", "C")}, {"C": frozenset({"D"})})
    assert reaches["A"] is reaches["B"]
    assert reaches["A"] == {"A", "B", "C", "D"} and closures["B"] == {"A", "B", "C", "D"}
    assert set(closures) == {"A", "B"}


def test_a_module_takes_up_what_a_walk_closed_earlier_reaches():
    reaches, closures = _close("A", {"A": ("C", "E")}, {"C": frozenset({"D"}), "E": frozenset()})
    assert reaches["A"] == {"C", "D", "E"} and closures == {"A": frozenset({"A", "C", "D", "E"})}
    assert reaches["C"] == {"D"}
