"""Core stated cycles - the entries of `import_roots` and `installed_names` that took an import of a cycle which a change
would close without them (ledger row C07-5; the lead's ruling of 2026-12-29 on M3 of the second look). A new cycle is judged
at a commit, by check --base and before a write alone, and the import that an entry took can lie in a file that the change
leaves alone: so the two sides of the change are compared a second time, as if nothing were stated, and each entry that took
an import of a cycle new there has its line. No verdict rests on it.

This module imports nothing of core_cycles: the step calls it, so an import the other way would close a circular dependency
of the two (the product's own hook named it, 2026-12-29). Each caller hands in what it needs: the checker (core), whose
methods give the graphs and the old sides, the sides compared, the scan entries, and whether the layers are judged."""
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .checkers.stated_imports import records, uses_of_edges, without_entries
from .cycle_search import strong_groups
from .resolution import edge_cut
from .result_notes import Cut

Edges = Set[Tuple[str, str]]


def cuts_of_write(core, rel: str, maps: Tuple, layers: bool) -> List[Cut]:
    """The records for content about to be written to rel, whose own imports its check names; maps: core_cycles._cycle_maps;
    layers: whether the cycles of the layers are judged"""
    before, after, unread, in_conflict = maps

    def side(as_layers: bool, group: FrozenSet[str]):
        marked = in_conflict if in_conflict and not as_layers and group & in_conflict.files else None
        old, unknown = (marked.before, marked.unread) if marked else (before, unread)
        return _old_side(core, old, unknown, {}, as_layers)
    return _cuts(core, (before, after, {}), side, layers,
                 lambda: {path: info for path, info in core.held_infos().items() if path != rel})


def cuts_of_commit(core, sides: Optional[Tuple], infos: Dict, layers: bool) -> List[Cut]:
    """The records for a commit or the changes since a revision; sides: what core_cycles.commit_cycles compares, None for two
    equal graphs; infos: the scan entries of the new side; layers: whether the cycles of the layers are judged"""
    if sides is None or not core._checks_commits("python"):
        return []
    before, after, change, unread = sides
    return _cuts(core, (before, after, change.renames), lambda as_layers, group: _old_side(core, before, unread, change.renames, as_layers),
                 layers, lambda: infos)


def _old_side(core, before: Dict, unread: Dict, renames: Dict[str, str], as_layers: bool):
    """The old side with nothing stated (core_cycles.OldSide)"""
    plain = without_entries(core.dep_checker, before)
    return core.old_layers(plain, unread) if as_layers else core.old_files(plain, unread, renames)


def _cuts(core, sides: Tuple[Dict, Dict, Dict[str, str]], side: Callable, layers: bool,
          infos: Callable[[], Dict]) -> List[Cut]:
    """The records of the stated entries, after that of a cut of the edges compared (resolution.edge_cut: a Rust glob search
    that stopped at its limit): a cycle can be missing where edges are. The step itself names the same record, and a result
    holds a record once. sides: the scan results before and after, and the files the change renamed"""
    before, after, renames = sides
    checker = core.dep_checker
    if not checker._context(after).python_places.stated:
        return []
    plain = without_entries(checker, after)
    graph, groups = core._cycle_graph(plain)[:2]
    files = _taken(_pairs(graph), groups, _pairs(core._cycle_graph(after)[0]), lambda group: side(False, group))
    pairs: Edges = set()
    if layers and checker.layers:
        edges = set(checker.layer_edges(plain))
        pairs = _taken(edges, strong_groups(edges)[1], set(checker.layer_edges(after)), lambda group: side(True, group))
    short = edge_cut(after, core.project_path, also=before, renames=renames)
    stated = records(uses_of_edges(core, after, infos(), files, pairs)) if files or pairs else []
    return ([short] if short is not None else []) + stated


def _pairs(graph: Dict[str, List[str]]) -> Edges:
    return {(source, target) for source, targets in graph.items() for target in targets}


def _taken(plain: Edges, groups: Iterable[FrozenSet[str]], stated: Edges, side: Callable) -> Edges:
    """The edges of the graph with nothing stated that the stated one lacks, within the groups that the change closes there"""
    found: Edges = set()
    for group in groups:
        gone = {edge for edge in plain if group.issuperset(edge)} - stated
        if gone and not side(group).judged(group).is_old:  # new, or not to be told: refused either way at a commit
            found |= gone
    return found
