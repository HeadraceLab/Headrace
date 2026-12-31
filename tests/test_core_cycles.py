"""The dependency_cycle finding (design "a finding for a dependency cycle that a write newly closes", section 2): a
check of code about to be written gets one finding for each group of files depending on each other in the scan as it
would be with the file holding the code ("after") that is not contained in one group of the last scan ("before").
Each consequence of the rule, in every language family: a write that closes the first cycle, a group that grows and a
new file an existing import now resolves to get the finding; the file's own content, an edit inside a group (a new
edge between two of its files included) and a write that removes edges get none; the edge rules of visualize_cycles
hold (a Rust ancestor edge, an edge only test code makes, a C++ pair including each other under exclusive
conditions)."""
import pytest

from headrace import Headrace

from cycle_projects import FAMILIES, path, project, source, write


def _cycles(result):
    return [v for v in result.violations if v.type == "dependency_cycle"]


def _check(root, family, name, deps, extra=""):
    guard = Headrace(str(root))
    return guard.check_new_code(path(family, name), source(family, name, deps, extra))


@pytest.mark.parametrize("family", FAMILIES)
def test_a_write_that_closes_the_first_cycle_gets_the_finding(tmp_path, family):
    root = project(tmp_path, family, {"alpha": [], "beta": ["alpha"], "gamma": []})
    result = _check(root, family, "alpha", ["beta"])
    found = _cycles(result)
    level = "warning" if family in ("csharp", "swift", "jvm", "rust", "php") else "error"  # the designer's reply 5, Q1
    assert len(found) == 1 and found[0].severity == level and result.go_ahead is (level != "error")
    alpha, beta = path(family, "alpha"), path(family, "beta")
    assert found[0].file == alpha
    assert f"{alpha} -> {beta} -> {alpha}" in found[0].message
    assert found[0].message.startswith("this change closes a circular dependency")


@pytest.mark.parametrize("family", FAMILIES)
def test_the_content_the_file_already_has_gets_none_by_new_code_and_by_the_file_on_disk(tmp_path, family):
    root = project(tmp_path, family, {"alpha": ["beta"], "beta": ["alpha"]})
    guard = Headrace(str(root))
    rel = path(family, "alpha")
    assert not _cycles(guard.check_new_code(rel, (root / rel).read_text(encoding="utf-8")))
    assert not _cycles(guard.check_file(rel))
    assert not _cycles(guard.check_bytes(rel, (root / rel).read_bytes()))


@pytest.mark.parametrize("family", FAMILIES)
def test_an_edit_inside_an_existing_group_gets_none(tmp_path, family):
    root = project(tmp_path, family, {"alpha": ["beta"], "beta": ["alpha"]})
    extra = {"python": "\nOTHER = 2\n", "r": "other_value <- 2\n", "go": "\nvar Other = 2\n"}.get(family, "\n// more\n")
    if family == "php":
        extra = "\nfunction more() {}\n"
    assert not _cycles(_check(root, family, "alpha", ["beta"], extra))


@pytest.mark.parametrize("family", FAMILIES)
def test_a_new_edge_between_two_files_of_one_group_gets_none(tmp_path, family):
    root = project(tmp_path, family, {"alpha": ["beta"], "beta": ["gamma"], "gamma": ["alpha"]})
    assert not _cycles(_check(root, family, "alpha", ["beta", "gamma"]))


@pytest.mark.parametrize("family", FAMILIES)
def test_a_group_that_grows_gets_the_finding(tmp_path, family):
    root = project(tmp_path, family, {"alpha": ["beta"], "beta": ["alpha"], "gamma": ["alpha"]})
    found = _cycles(_check(root, family, "beta", ["alpha", "gamma"]))
    assert len(found) == 1
    # a cycle the project did not have: through the written file and the file that joins its group (the review's
    # finding 7), here the whole group
    beta, gamma = path(family, "beta"), path(family, "gamma")
    assert found[0].message.endswith(f": {beta} -> {gamma} -> {path(family, 'alpha')} -> {beta}")


@pytest.mark.parametrize("family", FAMILIES)
def test_a_write_that_removes_edges_gets_none(tmp_path, family):
    root = project(tmp_path, family, {"alpha": ["beta"], "beta": ["alpha"], "gamma": ["alpha"]})
    assert not _cycles(_check(root, family, "alpha", []))


@pytest.mark.parametrize("family", FAMILIES)
def test_a_new_file_that_an_existing_import_now_resolves_to_gets_the_finding(tmp_path, family):
    root = project(tmp_path, family, {"beta": ["alpha"]})
    assert not (root / path(family, "alpha")).exists()
    found = _cycles(_check(root, family, "alpha", ["beta"]))
    assert len(found) == 1


# ---------- the edge rules of visualize_cycles ----------

_MANIFEST = '[package]\nname = "demo"\n'


def test_a_rust_edge_to_an_ancestor_module_s_file_counts_for_no_cycle(tmp_path):
    files = {"Cargo.toml": _MANIFEST, "src/lib.rs": "pub mod drift;\n",
             "src/drift/cochange.rs": "use super::slope;\npub fn finish() {}\n",
             "src/drift.rs": "pub fn slope() {}\n", ".headrace/rules.yaml": "language: rust\n"}
    guard = Headrace(str(write(tmp_path, files)))
    parent = "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n"
    assert not _cycles(guard.check_new_code("src/drift.rs", parent))


def test_a_rust_edge_only_test_code_makes_counts_for_no_cycle(tmp_path):
    root = project(tmp_path, "rust", {"alpha": [], "beta": ["alpha"]})
    test_only = "#[cfg(test)]\nmod tests {\n    use crate::beta::Beta;\n}\n"
    assert not _cycles(_check(root, "rust", "alpha", [], test_only))
    assert _cycles(_check(root, "rust", "alpha", ["beta"]))


_HEADER, _PART = "include/app/logger.h", "include/app/logger-inl.h"
_GATED = {
    "CMakeLists.txt": "project(app CXX)\n", ".headrace/rules.yaml": "language: cpp\n",
    _HEADER: "#pragma once\nnamespace app {\nclass logger {\npublic:\n    void log();\n};\n}\n",
    _PART: ("#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n"
            "namespace app {\ninline void logger::log() {}\n}\n"),
}


def test_a_cpp_pair_including_each_other_under_exclusive_conditions_is_no_cycle(tmp_path):
    guard = Headrace(str(write(tmp_path, _GATED)))
    gated = _GATED[_HEADER] + '#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n#endif\n'
    assert not _cycles(guard.check_new_code(_HEADER, gated))
    plain = _GATED[_HEADER] + '#include "logger-inl.h"\n'
    found = _cycles(guard.check_new_code(_HEADER, plain))
    assert len(found) == 1 and found[0].line == 8  # the line of the include that makes the first edge


def test_a_finding_names_the_shortest_cycle_through_the_written_file_and_the_group_beyond_it(tmp_path):
    root = project(tmp_path, "python", {"alpha": ["beta"], "beta": ["gamma"], "gamma": [], "delta": ["alpha"]})
    found = _cycles(_check(root, "python", "gamma", ["alpha", "delta"]))
    assert len(found) == 1
    gamma, alpha = path("python", "gamma"), path("python", "alpha")
    assert f"{gamma} -> {alpha} -> {path('python', 'beta')} -> {gamma}" in found[0].message
    assert "(one cycle of a group of 4 files that depend on each other)" in found[0].message


def test_a_group_that_does_not_hold_the_written_file_is_named_by_its_reported_cycle(tmp_path):
    """A Rust mod declaration with #[path] changes how other files' paths resolve"""
    files = {"Cargo.toml": _MANIFEST, "src/lib.rs": "pub mod beta;\n", ".headrace/rules.yaml": "language: rust\n",
             "src/beta.rs": "use crate::gamma::Gamma;\npub struct Beta;\n",
             "src/other/g.rs": "use crate::beta::Beta;\npub struct Gamma;\n"}
    guard = Headrace(str(write(tmp_path, files)))
    found = _cycles(guard.check_new_code("src/lib.rs", 'pub mod beta;\n#[path = "other/g.rs"]\npub mod gamma;\n'))
    assert [(v.file, v.line, v.message) for v in found] == [
        ("src/lib.rs", 0, "this change closes a circular dependency: src/beta.rs -> src/other/g.rs -> src/beta.rs")]


def test_a_write_that_joins_two_groups_names_a_cycle_through_both(tmp_path):
    """The review's case py-join2: c and d, a and b depend on each other; d now imports a, and a imports c: the
    message names no cycle the project had"""
    root = project(tmp_path, "python", {"alpha": ["beta", "gamma"], "beta": ["alpha"], "gamma": ["delta"],
                                        "delta": ["gamma"]})
    found = _cycles(_check(root, "python", "delta", ["gamma", "alpha"]))
    assert len(found) == 1
    assert "app/delta.py -> app/alpha.py -> app/gamma.py -> app/delta.py (one cycle of a group of 4" in found[0].message


def test_of_the_new_cycles_the_message_prefers_one_through_a_file_outside_the_old_group(tmp_path):
    """alpha, beta and delta depend on each other; the write adds alpha -> beta (new, inside the group) and alpha ->
    gamma (gamma imports alpha): both close a cycle of two files, and the message names the one through gamma"""
    root = project(tmp_path, "python", {"alpha": ["delta"], "delta": ["beta"], "beta": ["alpha"], "gamma": ["alpha"]})
    found = _cycles(_check(root, "python", "alpha", ["beta", "delta", "gamma"]))
    assert len(found) == 1
    assert ": app/alpha.py -> app/gamma.py -> app/alpha.py (one cycle of a group of 4" in found[0].message
