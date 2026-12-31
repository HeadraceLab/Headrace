"""The criterion for an old side that holds files the scan cannot read (core_cycles.OldSide; ledger row N-439), held
against trying every set of imports that the old side may have had. Over seeded random graphs of three to five nodes with
one or two unread files, some importers and targets renamed by the change. An added import comes from an unread file, or
from another file whose import an unread one may have moved; that unread file may be no node of the graph (as a file in no
layer is none of the graph of the layers). A group of the new graph cannot be determined where at least one set puts it
into one old group and the certain graph does not; it is certainly new where none does; and the cycle named for one
that is certainly new holds an edge that no set allows.

An import that the graph as it was read holds can hang on an unread file too: then the old side may have been without it. The
certain graph lacks every such import. A group that the graph as it was read holds and the certain one does not is the one
exception to the rule that an undetermined group is one that main's test calls new: it cannot be determined either, and the
answer is marked (core_cycles.Judged.counted_old), since main counts it as old."""
import itertools
import random

import pytest

from headrace import core_cycles

GRAPHS, SEEDS = 150, 8
NAMES = "abcde"
MOST = 8  # possible imports of one graph, so at most 256 sets


def groups_of(edges):
    """The sets of two or more nodes that reach each other"""
    nodes = {node for edge in edges for node in edge}
    reach = {node: {node} for node in nodes}
    for _ in nodes:
        for source, target in edges:
            for held in reach.values():
                if source in held:
                    held |= reach[target]
    found = {frozenset(other for other in nodes if other in reach[node] and node in reach[other]) for node in nodes}
    return [group for group in found if len(group) > 1]


def adjacency(edges):
    graph = {}
    for source, target in sorted(edges):
        graph.setdefault(source, []).append(target)
        graph.setdefault(target, [])
    return graph


def _bundles(rng, nodes, unread):
    """[(importers, targets, the unread file)]: of each unread file its own imports; of one of them, or of a file that is no
    node, imports of other files that it may have moved"""
    read = [node for node in nodes if node not in unread]
    made = [({file}, {node for node in nodes if node != file and rng.random() < 0.6}, file) for file in unread]
    if read and rng.random() < 0.6:
        file = rng.choice([*unread, "outside"])
        targets = {node for node in nodes if rng.random() < 0.4} | ({file} if file in nodes else set())
        made.append((set(rng.sample(read, min(len(read), rng.choice((1, 2))))), targets, file))
    return [each for each in made if each[1]]


def single(bundles):
    """{(importer, target): the unread files} of bundles"""
    found = {}
    for sources, targets, file in bundles:
        for source, target in itertools.product(sources, targets):
            if source != target:
                found.setdefault((source, target), set()).add(file)
    return found


def cases(seed, layers=False):
    """(the edges as read, the bundles of added ones, those of the edges as read that hang on an unread file, {old name: new
    name}, the edges of the new side). In the graph of the files an edge in doubt leads into the unread file itself; in that of
    the layers (layers) it can join any two nodes, and hang on a file that is no node"""
    rng, made = random.Random(f"n439-{seed}{'-layers' if layers else ''}"), 0
    while made < GRAPHS:
        nodes = NAMES[:rng.choice((3, 4, 5))]
        unread = rng.sample(nodes, rng.choice((1, 2)))
        pairs = [(a, b) for a in nodes for b in nodes if a != b]
        # a layer that holds an unread file has the imports of its other files; an unread file has none
        known = [pair for pair in pairs if (layers or pair[0] not in unread) and rng.random() < 0.35]
        bundles = _bundles(rng, nodes, unread)
        doubt = [({a}, {b}, rng.choice([*unread, "outside"]) if layers else b) for a, b in known
                 if (layers or b in unread) and rng.random() < (0.2 if layers else 0.4)]
        if len(set(single(bundles + doubt)) - certain(known, doubt)) > MOST:
            continue
        renames = {node: node.upper() for node in nodes if rng.random() < 0.3}
        after = [renames.get(node, node) for node in nodes] + ["new"] * (rng.random() < 0.3)
        made += 1
        yield known, bundles, doubt, renames, [(a, b) for a in after for b in after if a != b and rng.random() < 0.35]


def certain(known, doubt):
    """The edges as read without those that hang on an unread file"""
    return set(known) - set(single(doubt))


def every_old_side(known, bundles, doubt, renames):
    """(the groups, the edges) of the old side for every set of the imports that it may have had, under the new names: the
    certain ones always, the added ones and those in doubt or not. The first is the certain graph itself"""
    sure = certain(known, doubt)
    allowed = sorted(set(single(bundles + doubt)) - sure)
    for size in range(len(allowed) + 1):
        for some in itertools.combinations(allowed, size):
            edges = {(renames.get(a, a), renames.get(b, b)) for a, b in (*sure, *some)}
            yield groups_of(edges), edges


def unread_of(group, known, bundles, doubt, renames):
    """The unread files of the imports that lie inside the one group of the old side with every import it may have had, and
    that the certain graph lacks"""
    sure = certain(known, doubt)
    added = {edge: files for edge, files in single(bundles + doubt).items() if edge not in sure}
    held = next(each for each in groups_of({(renames.get(a, a), renames.get(b, b)) for a, b in (*sure, *added)})
                if group <= each)
    return sorted({file for (a, b), files in added.items() for file in files
                   if renames.get(a, a) in held and renames.get(b, b) in held})


def _bundled(bundles):
    return [core_cycles.Added(frozenset(a), frozenset(b), file) for a, b, file in bundles]


def _side(known, bundles, doubt, renames):
    return core_cycles.OldSide(known, groups_of(known), lambda: _bundled(bundles), renames, lambda: _bundled(doubt))


def _marked(judged):
    """Whether the answer says that main counts the group as old. Asked so that a code without the mark answers no"""
    return getattr(judged, "counted_old", False)


@pytest.mark.parametrize("layers", [False, True], ids=["files", "layers"])
@pytest.mark.parametrize("seed", range(SEEDS))
def test_the_answer_is_that_of_trying_every_old_side(seed, layers):
    for known, bundles, doubt, renames, new in cases(seed, layers):
        side = _side(known, bundles, doubt, renames)
        olds = list(every_old_side(known, bundles, doubt, renames))
        as_certain, allowed_edges = olds[0][0], set().union(*(edges for _, edges in olds))
        as_read = groups_of({(renames.get(a, a), renames.get(b, b)) for a, b in known})
        for group in groups_of(new):
            judged = side.judged(group)
            told = (known, bundles, doubt, renames, new, sorted(group), judged)
            if any(group <= old for old in as_certain):
                due = core_cycles.OLD
            elif any(group <= old for groups, _ in olds for old in groups):
                due = core_cycles.UNDETERMINED
            else:
                due = core_cycles.CERTAINLY_NEW
            assert judged.outcome == due, told
            read, sure = (core_cycles._new_groups(held, [group]) == [] for held in (as_read, as_certain))
            assert side.in_doubt(group) == (read and not sure) and (read or not sure), told
            assert _marked(judged) == side.in_doubt(group), told
            if side.in_doubt(group):  # the one exception: main's test does not call it new
                assert layers  # of files, an import in doubt leads into a file that has none of its own
                assert due == core_cycles.UNDETERMINED, told
            else:
                assert (due == core_cycles.OLD) == read, told
            assert list(judged.unread) == (unread_of(group, known, bundles, doubt, renames)
                                           if due == core_cycles.UNDETERMINED else []), told
            assert bool(judged.unread) == (due == core_cycles.UNDETERMINED), told
            if due == core_cycles.CERTAINLY_NEW:
                start = min(group)
                cycle = core_cycles.new_cycle(start, group, adjacency(new), side.edges,
                                              core_cycles._group_of(start, side.groups), set())
                assert not set(zip(cycle, cycle[1:] + cycle[:1])) <= allowed_edges, (told, cycle)
        everyone = [renames.get(node, node) for node in NAMES] + ["new"]
        assert {(a, b) for a in everyone for b in everyone if a != b and (a, b) in side.edges} == allowed_edges
        assert side.certain_edges == olds[0][1]


@pytest.mark.parametrize("layers", [False, True], ids=["files", "layers"])
def test_the_cases_meet_every_answer(layers):
    """Over all seeds: each answer many times, and of layers many groups that only the graph as it was read holds, each marked"""
    met, in_doubt, marked = {}, 0, 0
    for seed in range(SEEDS):
        for known, bundles, doubt, renames, new in cases(seed, layers):
            side = _side(known, bundles, doubt, renames)
            for group in groups_of(new):
                judged = side.judged(group)
                met[judged.outcome] = met.get(judged.outcome, 0) + 1
                marked += _marked(judged)
                in_doubt += side.in_doubt(group)
    assert set(met) == {core_cycles.OLD, core_cycles.UNDETERMINED, core_cycles.CERTAINLY_NEW} and min(met.values()) >= 10, met
    assert in_doubt >= 10 if layers else in_doubt == 0, in_doubt
    assert marked == in_doubt, (marked, in_doubt)


@pytest.mark.parametrize("seed", range(SEEDS))
def test_for_files_the_certain_graph_holds_the_groups_of_the_one_that_was_read(seed):
    for known, bundles, doubt, renames, _ in cases(seed):
        side = _side(known, bundles, doubt, renames)
        assert {frozenset(group) for group in groups_of(side.certain_edges)} == set(side._old), (known, doubt)


def test_the_cases_hold_every_kind_of_added_import_and_renames():
    """The generated cases are not empty of what they are for (asks nothing of the product)"""
    importers = targets = moved = outside = doubted = 0
    for seed in range(SEEDS):
        for known, bundles, doubt, renames, _ in cases(seed):
            doubted += bool(doubt)
            unread = {file for sources, _, file in bundles if sources == {file}}
            assert not {source for source, _ in known} & unread
            importers += bool(set(renames) & unread)
            targets += any(set(renames) & each for _, each, _ in bundles)
            moved += any(sources != {file} for sources, _, file in bundles)
            outside += any(file == "outside" for _, _, file in bundles)
    assert min(importers, targets, moved, outside, doubted) > 100


def test_nothing_is_added_where_every_group_is_old():
    """What the unread files may have imported is asked once, and not before a group is new"""
    asked = []

    def added():
        asked.append(1)
        return [core_cycles.Added(frozenset("b"), frozenset("c"), "b")]
    side = core_cycles.OldSide([("a", "b"), ("b", "a"), ("c", "a")], [frozenset("ab")], added, {})
    assert side.judged(frozenset("ab")).outcome == core_cycles.OLD and asked == []
    assert side.judged(frozenset("abc")) == core_cycles.Judged(core_cycles.UNDETERMINED, ("b",)) and asked == [1]
    assert side.judged(frozenset("ad")).outcome == core_cycles.CERTAINLY_NEW and asked == [1]


def test_what_is_in_doubt_is_asked_once_for_a_group_that_the_graph_as_read_holds():
    """The certain graph is made once. Where nothing is in doubt, what the unread files may have imported is still not asked"""
    asked = []

    def nothing():
        asked.append(1)
        return []

    def never():
        raise AssertionError("asked")
    side = core_cycles.OldSide([("a", "b"), ("b", "a")], [frozenset("ab")], never, {}, nothing)
    assert [side.judged(frozenset("ab")) for _ in range(2)] == 2 * [core_cycles.Judged(core_cycles.OLD)]
    assert asked == [1]


def test_a_pair_that_is_no_cycle_stays_none_beside_an_added_import():
    """a and b include each other under conditions that exclude each other, so they are no group of the graph as it was
    read; an added import that starts and ends at a, or leaves the two, makes them none either"""
    for targets in ({"a"}, {"a", "c"}, {"c"}):
        side = core_cycles.OldSide([("a", "b"), ("b", "a")], [], lambda targets=targets: [
            core_cycles.Added(frozenset("a"), frozenset(targets), "u")], {})
        assert side.judged(frozenset("ab")).outcome == core_cycles.CERTAINLY_NEW and side.groups == []
