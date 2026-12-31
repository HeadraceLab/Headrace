"""The cycle search over a directed graph of files: one shortest cycle per strongly connected component. Split out of
graph_json.py unchanged (graph_json re-exports find_cycles), so that the C++ pair rule (cpp_cycles) and the graph.json
reader, which applies that rule to the marked links, import it without importing each other. close_reach walks the
same components to store what each node reaches: the closure walk of the C# project index and the Swift module
index."""
from collections import deque
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional, Set, Tuple


def find_cycles(edges: Iterable[Tuple[str, str]]) -> List[List[str]]:
    """Circular dependencies in a directed graph: for each strongly connected component (more than one node, or
    a self-loop), give the shortest cycle through its smallest node.

    Iterative implementation (Tarjan), not limited by recursion depth; the result is sorted by the first node of
    each cycle, so it is deterministic and reproducible.
    """
    return [cycle for cycle, _ in find_cycles_with_sizes(edges)]


def find_cycles_with_sizes(edges: Iterable[Tuple[str, str]]) -> List[Tuple[List[str], int]]:
    """The cycles of find_cycles, in its order, each with the number of nodes of the strongly connected component it
    was taken from (the group of nodes that depend on each other; ruling R5 of 2026-11-20)"""
    graph, seen_edges = _adjacency(edges)
    components = _strong_components(graph, seen_edges)
    found = [(_shortest_cycle(min(c), set(c), graph), len(c)) for c in components]
    return sorted(found, key=lambda item: (item[0][0], len(item[0])))


def group_sizes(edges: Iterable[Tuple[str, str]]) -> Dict[str, int]:
    """Each node of a strongly connected component that holds a cycle (more than one node, or a self-loop), with the
    number of nodes of that component: the group size of any cycle through the node within the graph of edges"""
    graph, seen_edges = _adjacency(edges)
    return {node: len(component) for component in _strong_components(graph, seen_edges) for node in component}


def strong_groups(edges: Iterable[Tuple[str, str]]) -> Tuple[Dict[str, List[str]], List[FrozenSet[str]]]:
    """(the graph of edges, each node's targets sorted; the strongly connected components that hold a cycle, each as
    a set of its nodes, in the order _strong_components finds them): the groups of nodes that depend on each other"""
    graph, seen_edges = _adjacency(edges)
    return graph, [frozenset(component) for component in _strong_components(graph, seen_edges)]


def shortest_cycle(start: str, members, graph: Dict[str, List[str]]) -> List[str]:
    """The shortest cycle through start within members (a group of strong_groups that holds start), starting at it"""
    return _shortest_cycle(start, set(members), graph)


def shortest_path(start: str, goal: str, members, graph: Dict[str, List[str]]) -> List[str]:
    """The shortest path from start to goal within members (breadth-first, targets in sorted order), both ends
    included; [] when there is none"""
    parent: Dict[str, Optional[str]] = {start: None}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            path = [node]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            return list(reversed(path))
        for nxt in graph.get(node, ()):
            if nxt in members and nxt not in parent:
                parent[nxt] = node
                queue.append(nxt)
    return []


def _adjacency(edges: Iterable[Tuple[str, str]]) -> Tuple[Dict[str, List[str]], set]:
    """The graph of edges (each node's targets once, sorted; every node a key) and the set of distinct edges"""
    graph: Dict[str, List[str]] = {}
    seen_edges = set()
    for source, target in edges:
        graph.setdefault(source, [])
        graph.setdefault(target, [])
        if (source, target) not in seen_edges:
            seen_edges.add((source, target))
            graph[source].append(target)
    for targets in graph.values():
        targets.sort()
    return graph, seen_edges


def _strong_components(graph: Dict[str, List[str]], seen_edges: set) -> List[List[str]]:
    """Tarjan's algorithm, iterative (no recursion limit): the strongly connected components that hold a cycle (more
    than one node, or a self-loop), each in the order its members leave the stack, roots tried in sorted order"""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    on_stack = set()
    stack: List[str] = []
    components: List[List[str]] = []
    counter = 0
    for root in sorted(graph):
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(graph[root]))]
        while work:
            node, neighbors = work[-1]
            descended = False
            for nxt in neighbors:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(graph[nxt])))
                    descended = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1 or (node, node) in seen_edges:
                    components.append(component)
    return components


def _shortest_cycle(start: str, members: set, graph: Dict[str, List[str]]) -> List[str]:
    """Shortest cycle through start within the component (breadth-first)"""
    if start in graph[start]:
        return [start]
    parent: Dict[str, Optional[str]] = {start: None}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in graph[node]:
            if nxt not in members:
                continue
            if nxt == start:
                path = [node]
                while parent[path[-1]] is not None:
                    path.append(parent[path[-1]])
                return list(reversed(path))
            if nxt not in parent:
                parent[nxt] = node
                queue.append(nxt)
    return [start]


def close_reach(start: str, edges: Mapping[str, Iterable[str]], reach: Dict[str, FrozenSet[str]]) -> List[str]:
    """Store in reach, for start and every node the walk from it closes, the nodes it reaches over edges (itself too
    when it lies on a cycle), and return those nodes in the order they were closed. A node reach already holds is not
    walked again: what it reaches is taken up as stored. Tarjan's algorithm, iterative: the reach is stored per
    strongly connected component in reverse topological order, so a chain of n nodes costs one walk in all, and the
    members of a cycle share one reach."""
    order: Dict[str, int] = {}
    low: Dict[str, int] = {}
    stack: List[str] = []
    held: Set[str] = set()
    work = []
    closed: List[str] = []

    def enter(place: str) -> None:
        order[place] = low[place] = len(order)
        stack.append(place)
        held.add(place)
        work.append((place, iter(edges.get(place, ()))))

    enter(start)
    while work:
        place, children = work[-1]
        for child in children:
            if child in reach:
                continue
            if child not in order:
                enter(child)
                break
            if child in held:
                low[place] = min(low[place], order[child])
        else:
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[place])
            if low[place] == order[place]:
                closed += _close_component(place, stack, held, edges, reach)
    return closed


def _close_component(head: str, stack: List[str], held: Set[str], edges: Mapping[str, Iterable[str]],
                     reach: Dict[str, FrozenSet[str]]) -> List[str]:
    """Pop the strongly connected component whose first node is head (on top of stack) and store what it reaches:
    what its members reach outside it, with their reach, and the members themselves when it holds a cycle; returns
    the members"""
    members: List[str] = []
    while True:
        place = stack.pop()
        held.discard(place)
        members.append(place)
        if place == head:
            break
    inside = set(members)
    cyclic = len(members) > 1
    found: Set[str] = set()
    for member in members:
        for child in edges.get(member, ()):
            if child in inside:
                cyclic = True
            elif child not in found:
                found.add(child)
                found |= reach[child]
    if cyclic:
        found |= inside
    shared = frozenset(found)
    for member in members:
        reach[member] = shared
    return members
