"""The cycle search over a directed graph of files (cycle_search.py): find_cycles builds the graph (_adjacency), finds
the strongly connected components that hold a cycle (_strong_components, Tarjan's algorithm moved whole), and takes a
shortest cycle of each (self-compliance design E-rest, section 4). The names are read through the module, so each test
fails on its own."""
from headrace import cycle_search


def test_the_adjacency_lists_each_target_once_sorted_with_every_node_a_key():
    """Planted change: the targets left in the order of the edges"""
    graph, seen_edges = cycle_search._adjacency([("b", "c"), ("b", "a"), ("b", "c"), ("d", "d")])
    assert graph == {"b": ["a", "c"], "c": [], "a": [], "d": ["d"]}
    assert list(graph) == ["b", "c", "a", "d"]
    assert seen_edges == {("b", "c"), ("b", "a"), ("d", "d")}


def test_the_adjacency_of_no_edges_is_empty():
    assert cycle_search._adjacency(iter(())) == ({}, set())


def test_the_strong_components_are_those_that_hold_a_cycle_in_the_order_they_leave_the_stack():
    """Planted change: a component of one node kept without a self-loop"""
    graph, seen_edges = cycle_search._adjacency([("b", "a"), ("a", "b"), ("c", "c"), ("d", "a"), ("e", "f")])
    assert cycle_search._strong_components(graph, seen_edges) == [["b", "a"], ["c"]]


def test_a_self_loop_is_read_from_the_set_of_edges():
    """Planted change: the self-loop test reads the graph instead of the set of edges"""
    assert cycle_search._strong_components({"c": ["c"]}, set()) == []
    assert cycle_search._strong_components({"c": ["c"]}, {("c", "c")}) == [["c"]]


def test_the_roots_are_tried_in_sorted_order():
    """Planted change: the roots tried in the order of the graph's keys"""
    graph = {"z": ["y"], "y": ["z"], "b": ["a"], "a": ["b"]}
    assert cycle_search._strong_components(graph, set()) == [["b", "a"], ["z", "y"]]


def test_find_cycles_takes_a_shortest_cycle_through_the_smallest_node_of_each_component():
    edges = [("c", "a"), ("a", "b"), ("b", "c"), ("b", "a"), ("q", "q")]
    assert cycle_search.find_cycles(edges) == [["a", "b"], ["q"]]


def test_close_reach_stores_what_each_node_of_a_chain_reaches_and_returns_them_as_they_close():
    """close_reach, the one closure walk of the C# project index and the Swift module index (hygiene-1c)"""
    reach = {}
    assert cycle_search.close_reach("a", {"a": ("b",), "b": ("c",)}, reach) == ["c", "b", "a"]
    assert reach == {"c": frozenset(), "b": frozenset({"c"}), "a": frozenset({"b", "c"})}


def test_close_reach_gives_the_members_of_a_cycle_one_reach_that_holds_them():
    reach = {}
    assert cycle_search.close_reach("a", {"a": ("b",), "b": ("a", "c")}, reach) == ["c", "b", "a"]
    assert reach["a"] is reach["b"] and reach["a"] == {"a", "b", "c"} and reach["c"] == frozenset()
    reach = {}
    cycle_search.close_reach("a", {"a": ("a",)}, reach)
    assert reach == {"a": frozenset({"a"})}


def test_close_reach_takes_up_what_an_earlier_walk_closed_without_walking_it_again():
    reach = {"c": frozenset({"d"})}
    assert cycle_search.close_reach("a", {"a": ("c", "e"), "c": ("x",)}, reach) == ["e", "a"]
    assert reach["a"] == {"c", "d", "e"} and reach["c"] == {"d"} and "x" not in reach


def _close(head, stack, edges, reach=None):
    """Close the component of head on stack; (stack, held, reach, members) afterwards"""
    held, reach = set(stack), dict(reach or {})
    members = cycle_search._close_component(head, stack, held, edges, reach)
    return stack, held, reach, members


def test_a_node_alone_reaches_nothing():
    """The cases of the component close, moved from tests/test_swift_index_modules.py with the function (hygiene-1c)"""
    stack, held, reach, members = _close("A", ["B", "A"], {})
    assert (stack, held, members) == (["B"], {"B"}, ["A"])
    assert reach == {"A": frozenset()}


def test_a_node_that_names_itself_is_a_cycle_and_reaches_itself():
    _, _, reach, _ = _close("A", ["A"], {"A": ("A",)})
    assert reach == {"A": frozenset({"A"})}


def test_the_members_of_a_cycle_share_what_the_cycle_reaches():
    edges = {"A": ("B",), "B": ("A", "C")}
    stack, held, reach, members = _close("A", ["X", "A", "B"], edges, {"C": frozenset({"D"})})
    assert (stack, held, members) == (["X"], {"X"}, ["B", "A"])
    assert reach["A"] is reach["B"]
    assert reach["A"] == {"A", "B", "C", "D"}


def test_a_component_takes_up_what_a_component_closed_earlier_reaches():
    _, _, reach, _ = _close("A", ["A"], {"A": ("C", "E")}, {"C": frozenset({"D"}), "E": frozenset()})
    assert reach["A"] == {"C", "D", "E"}
    assert reach["C"] == {"D"}
