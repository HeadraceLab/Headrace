"""Rust uses that only test builds compile count for no file cycle (row F23, ruling R4 of the Rust wave): a file edge
is left out of the file-cycle search, in both detection paths, when every use path of the importer that reaches the
target is test code (a use under #[cfg(test)] or inside a function with a test attribute, or any use of a file of a
test target or of a file a #[cfg(test)] mod declaration puts in the tests). The edge stays a dependency everywhere
else: the file edges, the dependency graph and graph.json."""
import json
from pathlib import Path

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace import rust_cycles
from headrace.sync import ResolutionContext, SyncManager

LIB = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
A_USES_B = "use crate::b::x;\npub fn y() { x() }\n"


def _guard(root: Path, files: dict) -> Headrace:
    for rel, text in {"Cargo.toml": LIB, **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root), language="rust")


def _cycles(guard: Headrace):
    """(the file cycles of the core, the cycles of the dependency graph)"""
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    return guard._checker.detect_file_cycles(guard.project_map), graph.detect_cycles()


def test_a_use_in_a_cfg_test_module_closes_no_cycle_and_stays_an_edge(tmp_path):
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n    use crate::a::y;\n}\n"})
    assert ("src/b.rs", "src/a.rs") in set(guard._checker.file_import_edges(guard.project_map))
    assert _cycles(guard) == ([], [])
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert ("src/b.rs", "src/a.rs") in {(edge.source, edge.target) for edge in graph.edges}
    assert SyncManager(str(tmp_path)).export(guard).success
    links = json.loads((tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))["links"]
    assert any(link["source"] == "src/b.rs" and link["target"] == "src/a.rs" for link in links)


def test_a_use_inside_a_test_function_closes_no_cycle(tmp_path):
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "pub fn x() {}\n#[test]\nfn t() {\n    use crate::a::y;\n    y()\n}\n"})
    assert _cycles(guard) == ([], [])


def test_an_edge_with_one_use_outside_the_tests_keeps_its_cycle(tmp_path):
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "use crate::a::y as z;\npub fn x() {}\n#[cfg(test)]\nmod tests {\n"
                                          "    use crate::a::y;\n}\n"})
    assert _cycles(guard) == ([["src/a.rs", "src/b.rs"]], [["src/a.rs", "src/b.rs"]])


def test_every_use_of_a_file_only_test_builds_compile_is_test_code(tmp_path):
    """b.rs is declared under #[cfg(test)]: its plain use of a is test code"""
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\n#[cfg(test)]\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "use crate::a::y;\npub fn x() {}\n"})
    assert _cycles(guard) == ([], [])


def test_scan_entries_without_the_test_flags_keep_every_edge_in_the_search(tmp_path):
    """Scan results of an earlier scan (no top_names, no test_imports) cannot tell a test use: nothing is left out"""
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n    use crate::a::y;\n}\n"})
    project_map = dict(guard.project_map)
    project_map["files"] = [{key: value for key, value in entry.items() if key not in ("top_names", "test_imports")}
                            for entry in project_map["files"]]
    index = ResolutionContext.from_project_map(project_map, guard.project_path).rust_crates
    edges = guard._checker.file_import_edges(project_map)
    assert rust_cycles.edges_of_test_code(edges, index, project_map) == set()
    assert rust_cycles.edges_of_test_code(edges, index, guard.project_map) == {("src/b.rs", "src/a.rs")}


def test_scan_entries_without_the_names_keep_the_edges_of_a_test_file_in_the_search(tmp_path):
    """The file-level reason needs no new field, but scan results of an earlier scan keep today's behaviour for every
    rule: nothing is left out"""
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\n#[cfg(test)]\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "use crate::a::y;\npub fn x() {}\n"})
    project_map = dict(guard.project_map)
    project_map["files"] = [{key: value for key, value in entry.items() if key != "top_names"}
                            for entry in project_map["files"]]
    index = ResolutionContext.from_project_map(project_map, guard.project_path).rust_crates
    edges = guard._checker.file_import_edges(project_map)
    assert rust_cycles.edges_of_test_code(edges, index, project_map) == set()
    assert guard._checker.detect_file_cycles(project_map) == [["src/a.rs", "src/b.rs"]]


def test_a_use_under_any_test_and_a_feature_keeps_its_cycle(tmp_path):
    """Review lens A, W1: production builds compile a use under #[cfg(any(test, feature = "..."))] when the feature
    is on, so its edge stays in the cycle search (main reported the cycle)"""
    for number, condition in enumerate(('any(test, feature = "test-util")', "any(test, unix)", "not(test)")):
        guard = _guard(tmp_path / str(number), {
            "src/lib.rs": "mod a;\nmod b;\n",
            "src/a.rs": "#[cfg(%s)]\nuse crate::b::helper;\npub struct A;\n" % condition,
            "src/b.rs": "use crate::a::A;\npub fn helper(_: A) {}\n"})
        assert _cycles(guard) == ([["src/a.rs", "src/b.rs"]], [["src/a.rs", "src/b.rs"]]), condition


def test_a_use_in_a_module_under_any_test_keeps_its_cycle(tmp_path):
    guard = _guard(tmp_path, {
        "src/lib.rs": "mod a;\nmod b;\n",
        "src/a.rs": '#[cfg(any(test, feature = "x"))]\npub mod util {\n    use crate::b::helper;\n}\npub struct A;\n',
        "src/b.rs": "use crate::a::A;\npub fn helper(_: A) {}\n"})
    assert _cycles(guard) == ([["src/a.rs", "src/b.rs"]], [["src/a.rs", "src/b.rs"]])


def test_a_use_under_all_test_and_a_feature_closes_no_cycle(tmp_path):
    guard = _guard(tmp_path, {
        "src/lib.rs": "mod a;\nmod b;\n",
        "src/a.rs": '#[cfg(all(test, feature = "x"))]\nuse crate::b::helper;\npub struct A;\n',
        "src/b.rs": "use crate::a::A;\npub fn helper(_: A) {}\n"})
    assert _cycles(guard) == ([], [])


def test_the_test_code_edges_reuse_the_resolutions_of_the_file_edges(tmp_path, monkeypatch):
    """Lens B, F3: after the file edges, reading the test-code edges resolves no path again"""
    from headrace.rust_module_index import RustModuleIndex
    guard = _guard(tmp_path, {"src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B,
                              "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n    use crate::a::y;\n}\n"})
    resolver = guard._checker._import_resolver(guard.project_map)
    edges = guard._checker._file_import_edges(guard.project_map, resolver)
    calls = []
    original = RustModuleIndex._resolve

    def count(self, *args, **kwargs):
        calls.append(args[:2])
        return original(self, *args, **kwargs)

    monkeypatch.setattr(RustModuleIndex, "_resolve", count)
    assert rust_cycles.edges_of_test_code(edges, resolver.context.rust_crates, guard.project_map) == \
        {("src/b.rs", "src/a.rs")}
    assert calls == []
