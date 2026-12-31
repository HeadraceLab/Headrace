"""The oracle of the dependency_cycle finding (design section 2): the finding is made exactly when writing the file for
real, scanning again and comparing the groups of the two scans says so (one finding for each group of the second scan
that is not contained in one group of the first). Over generated cases in every language family (a seeded random graph
between four files, some of them not yet written, and a random write of one of them) and the cases of the edge rules,
check_new_code's findings are compared with what the two real scans give."""
import random
import shutil

import pytest

from headrace import Headrace
from headrace.cpp_projects import cycles_without_exclusive_pairs
from headrace.cycle_search import _adjacency, _strong_components

from cycle_projects import FAMILIES, NAMES, path, project, source, write

CASES_PER_FAMILY = 10


def groups(guard):
    """The groups of the scan: the strongly connected components of the cycle search's edges that hold a cycle it
    reports"""
    edges, pairs = guard._checker._cycle_edges(guard.project_map)
    graph, seen = _adjacency(edges)
    components = [frozenset(component) for component in _strong_components(graph, seen)]
    reported = {cycle[0] for cycle in cycles_without_exclusive_pairs(edges, pairs)}
    return [component for component in components if component & reported]


def new_groups(before, after):
    return [group for group in after if not any(group <= old for old in before)]


def named_cycle(message):
    """The files of the cycle a message names, as edges"""
    files = message.split(": ", 1)[1].split(" (one cycle")[0].split(" -> ")
    return set(zip(files, files[1:]))


def oracle(root, rel, text):
    """(the findings check_new_code makes, the number of new groups the real write and scan give); and each finding
    names a cycle the graph before did not have (one of its edges is new: the lead's ruling on the review, finding 7)"""
    made = [v for v in Headrace(str(root)).check_new_code(rel, text).violations if v.type == "dependency_cycle"]
    copy = root.parent / (root.name + "-written")
    shutil.copytree(root, copy)
    guard = Headrace(str(copy))
    before, old_edges = groups(guard), set(guard._checker._cycle_edges(guard.project_map)[0])
    for finding in made:
        assert not named_cycle(finding.message) <= old_edges, finding.message
    write(copy, {rel: text})
    return made, len(new_groups(before, groups(Headrace(str(copy)))))


def _generated(family):
    rng = random.Random(f"cycle-oracle-{family}")
    for number in range(CASES_PER_FAMILY):
        present = [name for name in NAMES if rng.random() < 0.8] or [NAMES[0]]
        graph = {name: [dep for dep in NAMES if dep != name and rng.random() < 0.35] for name in present}
        target = rng.choice(NAMES)
        deps = [dep for dep in NAMES if dep != target and rng.random() < 0.45]
        yield pytest.param(family, graph, target, deps, id=f"{family}-{number}")


@pytest.mark.parametrize("family,graph,target,deps", [case for family in FAMILIES for case in _generated(family)])
def test_check_new_code_agrees_with_writing_and_scanning_again(tmp_path, family, graph, target, deps):
    root = project(tmp_path / "project", family, graph)
    made, expected = oracle(root, path(family, target), source(family, target, deps))
    assert len(made) == expected


_PATH_ATTRIBUTE = {"Cargo.toml": '[package]\nname = "demo"\n', "src/lib.rs": "pub mod beta;\n",
                   ".headrace/rules.yaml": "language: rust\n", "src/beta.rs": "use crate::gamma::Gamma;\npub struct Beta;\n",
                   "src/other/g.rs": "use crate::beta::Beta;\npub struct Gamma;\n"}
_GATED_HEADER = "#pragma once\nnamespace app {\nclass logger {\npublic:\n    void log();\n};\n}\n"
_EDGE_CASES = {
    "cpp-exclusive": ({"CMakeLists.txt": "project(app CXX)\n", ".headrace/rules.yaml": "language: cpp\n",
                       "include/app/logger.h": _GATED_HEADER,
                       "include/app/logger-inl.h": ("#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n"
                                                    "#endif\n")},
                      "include/app/logger.h",
                      _GATED_HEADER + '#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n#endif\n'),
    "rust-ancestor": ({"Cargo.toml": '[package]\nname = "demo"\n', "src/lib.rs": "pub mod drift;\n",
                       ".headrace/rules.yaml": "language: rust\n", "src/drift.rs": "pub fn slope() {}\n",
                       "src/drift/cochange.rs": "use super::slope;\npub fn finish() {}\n"},
                      "src/drift.rs", "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n"),
    "rust-test-code": ({"Cargo.toml": '[package]\nname = "demo"\n', "src/lib.rs": "pub mod alpha;\npub mod beta;\n",
                        ".headrace/rules.yaml": "language: rust\n", "src/alpha.rs": "pub struct Alpha;\n",
                        "src/beta.rs": "use crate::alpha::Alpha;\npub struct Beta;\n"},
                       "src/alpha.rs", "pub struct Alpha;\n#[cfg(test)]\nmod tests {\n    use crate::beta::Beta;\n}\n"),
    # a mod declaration changes how other files' paths resolve: the new group need not hold the written file
    "rust-mod-declaration": (_PATH_ATTRIBUTE, "src/lib.rs", 'pub mod beta;\n#[path = "other/g.rs"]\npub mod gamma;\n'),
}


@pytest.mark.parametrize("name", sorted(_EDGE_CASES))
def test_the_edge_rules_agree_with_writing_and_scanning_again(tmp_path, name):
    files, rel, text = _EDGE_CASES[name]
    made, expected = oracle(write(tmp_path / "project", files), rel, text)
    assert len(made) == expected
