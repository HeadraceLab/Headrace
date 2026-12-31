"""The include cycles of the C++ project model (cpp_projects.py): the file pairs whose includes are exclusive by their
#if gates (R20) and the cycles that remain without them. Split out of cpp_projects.py unchanged; cpp_projects
re-exports every name."""

from typing import Dict, Iterable, List, Optional, Set, Tuple

from .cpp_index import is_cpp_path
from .project_paths import _rel


def exclusive_include_pairs(project_map: Optional[Dict], targets) -> Set[Tuple[str, str]]:
    """The file edges (a, b) between C++ files that form no cycle with their reverse (R20): a reaches b and b reaches a
    only through includes whose #if stacks (the gates of each entry's include_kinds) are exclusive, every include of
    a that reaches b against every include of b that reaches a (cpp_symbols.cpp_gates_exclusive, two files: spdlog's
    #ifdef SPDLOG_HEADER_ONLY forward include against the #ifndef SPDLOG_HEADER_ONLY back-include of its -inl.h part);
    an include without a stack is exclusive with none. Both directions of such a pair are returned. targets(importer,
    include) gives the files an include reaches (sync.ImportResolver.resolve_targets)"""
    from .cpp_gates import cpp_gates_all_exclusive
    project_map = project_map or {}
    imports = project_map.get("imports") or {}
    # (a, b) -> the distinct #if stacks of the includes of a that reach b (each compared once: robustness round 1,
    # finding 7); the pairs are indexed by file pair
    stacks: Dict[Tuple[str, str], Dict[tuple, None]] = {}
    for entry in project_map.get("files") or ():
        if not isinstance(entry, dict) or not isinstance(entry.get("include_kinds"), list):
            continue
        raw = str(entry.get("path", ""))
        path = _rel(raw)
        if not path or not is_cpp_path(path):
            continue
        kinds = entry["include_kinds"]
        if not any(isinstance(item, list) and len(item) > 2 and item[2] for item in kinds):
            continue  # no include of this file is gated: none of its edges can be dropped
        held = imports.get(raw, imports.get(path, entry.get("imports")))
        for number, include in enumerate(held or ()):
            item = kinds[number] if number < len(kinds) else None
            gates = item[2] if isinstance(item, list) and len(item) > 2 and isinstance(item[2], list) else []
            key = tuple(tuple(frame) if isinstance(frame, list) else frame for frame in gates)
            for target in targets(path, include):
                stacks.setdefault((path, target), {})[key] = None
    pairs: Set[Tuple[str, str]] = set()
    for (a, b), forward in stacks.items():
        back = stacks.get((b, a))
        if back and cpp_gates_all_exclusive(forward, back):
            pairs.add((a, b))
            pairs.add((b, a))
    return pairs


def cycles_without_exclusive_pairs(edges: Iterable[Tuple[str, str]],
                                   pairs: Set[Tuple[str, str]]) -> List[List[str]]:
    """The file cycles of a directed graph (graph_json.find_cycles: one per strongly connected component, detected on
    the full graph) with the cycles that hold an exclusive pair left out (Addendum 9, R2): a cycle is reported unless
    it holds both edges of a pair (both directions are in pairs; exclusive_include_pairs), and a simple cycle that
    holds both a -> b and b -> a is the two-file cycle of a and b. When the shortest cycle find_cycles gives for a
    component is such a pair, another cycle of the component is reported when it has one: the first two files that
    include each other without forming a pair; else an edge whose reverse is missing closed by the shortest path back
    (three files or more); else, every edge having its reverse, a cycle of the undirected graph (three files or
    more); each started at its smallest file. A component of exclusive pairs whose undirected graph is a tree forms no
    cycle."""
    from .cycle_search import find_cycles
    edges = list(edges)
    cycles = find_cycles(edges)
    if not pairs:
        return cycles
    held = [cycle for cycle in cycles if len(cycle) == 2 and (cycle[0], cycle[1]) in pairs]
    if not held:
        return cycles
    graph: Dict[str, List[str]] = {}
    for source, target in edges:
        graph.setdefault(source, [])
        graph.setdefault(target, [])
        graph[source].append(target)
    graph = {node: sorted(set(targets)) for node, targets in graph.items()}
    groups: Dict[int, List[str]] = {}
    for node, number in _components(graph).items():
        groups.setdefault(number, []).append(node)
    by_node = {}
    for group in groups.values():
        group.sort()
        by_node[group[0]] = group
    kept = [cycle for cycle in cycles if not (len(cycle) == 2 and (cycle[0], cycle[1]) in pairs)]
    for cycle in held:
        # find_cycles starts every cycle at the smallest file of its component
        other = _cycle_outside_pairs(by_node[cycle[0]], graph, pairs)
        if other:
            kept.append(other)
    return sorted(kept, key=lambda c: (c[0], len(c)))


def _components(graph: Dict[str, List[str]]) -> Dict[str, int]:
    """node -> the number of its strongly connected component (Tarjan, iterative)"""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    on_stack: Set[str] = set()
    stack: List[str] = []
    component: Dict[str, int] = {}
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
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component[member] = index[node]
                    if member == node:
                        break
    return component


def _rotated(cycle: List[str]) -> List[str]:
    at = cycle.index(min(cycle))
    return cycle[at:] + cycle[:at]


def _cycle_outside_pairs(members: List[str], graph: Dict[str, List[str]],
                         pairs: Set[Tuple[str, str]]) -> Optional[List[str]]:
    """A cycle of the component (members, sorted) that holds no exclusive pair, or None (see
    cycles_without_exclusive_pairs)"""
    inside = set(members)
    arcs = [(source, target) for source in members for target in graph[source] if target in inside]
    arc_set = set(arcs)
    for source, target in arcs:
        if source < target and (target, source) in arc_set and (source, target) not in pairs:
            return [source, target]
    for source, target in arcs:
        if (target, source) not in arc_set:
            path = _shortest_path(target, source, graph, inside)
            if path:
                return _rotated([source] + path[:-1])
    # Every edge has its reverse: a cycle of the undirected graph is a cycle in both directions
    parent = {node: node for node in members}

    def find(node: str) -> str:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    forest: Dict[str, List[str]] = {node: [] for node in members}
    for source, target in arcs:
        if source >= target:
            continue
        first, second = find(source), find(target)
        if first != second:
            parent[first] = second
            forest[source].append(target)
            forest[target].append(source)
            continue
        path = _shortest_path(source, target, forest, inside)
        ring = _rotated(path)
        return min(ring, _rotated(list(reversed(ring))))
    return None


def _shortest_path(start: str, goal: str, graph: Dict[str, List[str]], inside: Set[str]) -> List[str]:
    """The shortest path from start to goal within inside (breadth-first, neighbours in sorted order), both ends
    included; [] when there is none"""
    from collections import deque
    parent: Dict[str, Optional[str]] = {start: None}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            path = [node]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            return list(reversed(path))
        for nxt in sorted(graph[node]):
            if nxt in inside and nxt not in parent:
                parent[nxt] = node
                queue.append(nxt)
    return []
