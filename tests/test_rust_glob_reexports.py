"""Rust names reached through a glob re-export (row F24, ruling R3 of the Rust wave): where a path stops at a file
only because that file holds a glob use (the glob fallback), it follows the file's globs to the file that defines the
name, when exactly one globbed module binds it visibly (a pub item or module at its top level, a pub use binding, an
exported macro at a crate root; nested globs through pub globs); otherwise (several, none, cfg twins, a name a macro
generates) it stays at the file that holds the glob, as before."""
from pathlib import Path

from headrace import Headrace
from headrace.rust_module_index import RustModuleIndex
from headrace.sync import ResolutionContext

LIB = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'


def _guard(root: Path, files: dict):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    guard = Headrace(str(root), language="rust")
    index = ResolutionContext.from_project_map(guard.project_map, guard.project_path).rust_crates
    return guard, index


def _targets(tmp_path, files, path="crate::Thing", importer="src/b.rs"):
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use %s;\n" % path, **files})
    return index.targets(path, importer)


FACADE = "mod a;\nmod b;\npub use a::*;\n"


def test_a_name_reached_through_a_glob_links_to_the_file_that_defines_it(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": FACADE, "src/a.rs": "pub struct Thing;\n"}) == ["src/a.rs"]


def test_a_nested_glob_is_followed_through_a_pub_glob(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": FACADE, "src/a.rs": "mod inner;\npub use self::inner::*;\n",
                               "src/a/inner.rs": "pub struct Thing;\n"}) == ["src/a/inner.rs"]


def test_a_nested_glob_that_is_not_pub_passes_nothing_on(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": FACADE, "src/a.rs": "mod inner;\nuse self::inner::*;\n",
                               "src/a/inner.rs": "pub struct Thing;\n"}) == ["src/lib.rs"]


def test_a_pub_use_binding_of_a_globbed_module_is_followed_further(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": "mod a;\nmod b;\nmod c;\npub use a::*;\n",
                               "src/a.rs": "pub use crate::c::Thing;\n", "src/c.rs": "pub struct Thing;\n"}) \
        == ["src/c.rs"]


def test_a_private_item_of_a_globbed_module_is_not_reached_through_the_glob(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": FACADE, "src/a.rs": "struct Thing;\n"}) == ["src/lib.rs"]


def test_cfg_twins_keep_the_path_at_the_file_that_holds_the_globs(tmp_path):
    lib = "#[cfg(unix)]\nmod a;\n#[cfg(windows)]\nmod c;\nmod b;\n#[cfg(unix)]\npub use a::*;\n" \
          "#[cfg(windows)]\npub use c::*;\n"
    assert _targets(tmp_path, {"src/lib.rs": lib, "src/a.rs": "pub struct Thing;\n",
                               "src/c.rs": "pub struct Thing;\n"}) == ["src/lib.rs"]


def test_the_same_item_reached_through_two_globs_is_no_ambiguity(tmp_path):
    """p.rs only re-exports a.rs's Thing: one defining file (nushell config/mod.rs and config/prelude.rs)"""
    assert _targets(tmp_path, {"src/lib.rs": "mod a;\nmod b;\nmod p;\npub use a::*;\npub use p::*;\n",
                               "src/a.rs": "pub struct Thing;\n", "src/p.rs": "pub use crate::a::Thing;\n"}) \
        == ["src/a.rs"]


def test_a_name_a_macro_may_generate_stays_at_the_file_that_holds_the_glob(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": FACADE, "src/a.rs": "make_thing!();\n"}) == ["src/lib.rs"]


def test_a_glob_of_an_external_crate_keeps_the_path_at_the_facade(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": "mod b;\npub use std::collections::*;\n"}, "crate::HashMap") \
        == ["src/lib.rs"]


def test_a_glob_written_in_an_inline_module_of_the_facade_is_not_followed(tmp_path):
    assert _targets(tmp_path, {"src/lib.rs": "mod a;\nmod b;\nmod x {\n    pub use crate::a::*;\n}\nuse x::*;\n",
                               "src/a.rs": "pub struct Thing;\n"}) == ["src/lib.rs"]


def test_the_file_edges_and_the_layer_view_follow_the_defining_file(tmp_path):
    guard, _ = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": FACADE, "src/a.rs": "pub struct Thing;\n",
                                 "src/b.rs": "use crate::Thing;\n"})
    edges = set(guard._checker.file_import_edges(guard.project_map))
    assert ("src/b.rs", "src/a.rs") in edges and ("src/b.rs", "src/lib.rs") not in edges


def test_scan_entries_without_the_names_keep_the_path_at_the_facade(tmp_path):
    """Scan results without top_names (an earlier scan, another tool) behave as before"""
    guard, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": FACADE, "src/a.rs": "pub struct Thing;\n",
                                     "src/b.rs": "use crate::Thing;\n"})
    assert index.targets("crate::Thing", "src/b.rs") == ["src/a.rs"]
    entries = [{key: value for key, value in entry.items() if key not in ("top_names", "public_imports")}
               for entry in guard.project_map["files"]]
    old = RustModuleIndex(index.model, entries, guard.project_map["imports"])
    assert old.targets("crate::Thing", "src/b.rs") == ["src/lib.rs"]


def test_a_globbed_module_without_recorded_names_keeps_the_path_at_the_facade(tmp_path):
    """What a module binds is not known when its entry records no top_names: the search cannot tell one candidate
    from two, so the path stays at the facade (here c.rs declares Thing too)"""
    files = {"Cargo.toml": LIB, "src/lib.rs": "mod a;\nmod b;\nmod c;\npub use a::*;\npub use c::*;\n",
             "src/a.rs": "pub struct Thing;\n", "src/c.rs": "pub struct Thing;\n", "src/b.rs": "use crate::Thing;\n"}
    guard, index = _guard(tmp_path, files)
    entries = [{key: value for key, value in entry.items() if not (entry["path"] == "src/c.rs" and key == "top_names")}
               for entry in guard.project_map["files"]]
    old = RustModuleIndex(index.model, entries, guard.project_map["imports"])
    assert old.targets("crate::Thing", "src/b.rs") == ["src/lib.rs"]


def test_a_followed_name_that_is_a_module_of_the_defining_file_is_resolved_into_that_module(tmp_path):
    """Review lens A, M1: lib.rs: pub use a::*; a.rs: pub mod deep;: crate::deep::D reaches a/deep.rs, as
    crate::a::deep::D does (bevy::prelude::*, clap::builder::PossibleValue)"""
    files = {"src/lib.rs": "mod a;\nmod b;\npub use a::*;\n", "src/a.rs": "pub mod deep;\n",
             "src/a/deep.rs": "pub struct D;\n"}
    assert _targets(tmp_path, files, "crate::deep::D") == ["src/a/deep.rs"]


def test_a_followed_module_name_alone_reaches_the_module_s_file(tmp_path):
    """use crate::deep; names the module: the file of the module, as crate::a::deep does"""
    files = {"src/lib.rs": "mod a;\nmod b;\npub use a::*;\n", "src/a.rs": "pub mod deep;\n",
             "src/a/deep.rs": "pub struct D;\n"}
    assert _targets(tmp_path, files, "crate::deep") == ["src/a/deep.rs"]


def test_a_private_glob_of_the_facade_is_followed_for_its_own_crate(tmp_path):
    """Review lens B, F1 (m03): the facade's own globs need not be pub: use a::*; at the crate root puts a's names
    into the root's namespace for crate::Thing (the glob a globbed module passes on must be pub, the facade's not)"""
    assert _targets(tmp_path, {"src/lib.rs": "mod a;\nmod b;\nuse a::*;\n", "src/a.rs": "pub struct Thing;\n"}) \
        == ["src/a.rs"]


def test_an_exported_macro_of_a_globbed_crate_root_is_a_candidate(tmp_path):
    """Review lens B, F1 (m12): beta's root re-exports alpha by glob, alpha's root exports macro mk: crate::mk in
    beta reaches alpha's root"""
    files = {"Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
             "a/Cargo.toml": '[package]\nname = "alpha"\n', "a/src/lib.rs": "#[macro_export]\nmacro_rules! mk { () => {} }\n",
             "b/Cargo.toml": '[package]\nname = "beta"\n\n[dependencies]\nalpha = { path = "../a" }\n',
             "b/src/lib.rs": "mod user;\npub use alpha::*;\n", "b/src/user.rs": "use crate::mk;\n"}
    _, index = _guard(tmp_path, files)
    assert index.targets("crate::mk", "b/src/user.rs") == ["a/src/lib.rs"]


DEDUPE = {"src/lib.rs": "mod a;\nmod b;\nmod p;\npub use a::*;\npub use p::*;\n",
          "src/a.rs": "pub struct Thing;\n", "src/p.rs": "pub use crate::a::Thing;\n"}


def test_the_search_leaves_the_index_object_unchanged_while_it_runs(tmp_path, monkeypatch):
    """Review lens A, L4: no attribute of the shared index changes during a search (the dedupe included), so two
    threads resolving on one index cannot see each other's state"""
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", **DEDUPE})
    before = {key: id(value) for key, value in vars(index).items()}
    changed = []
    original = RustModuleIndex._resolve

    def watch(self, *args, **kwargs):
        now = {key: id(value) for key, value in vars(index).items()}
        if now != before:
            changed.append(sorted(key for key in set(now) | set(before) if now.get(key) != before.get(key)))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(RustModuleIndex, "_resolve", watch)
    assert index.targets("crate::Thing", "src/b.rs") == ["src/a.rs"]
    assert changed == []


def test_a_second_look_up_of_the_same_facade_and_name_does_no_search(tmp_path, monkeypatch):
    """Review lens B, F3: the search keeps what it found per facade and name for the life of the index"""
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", "src/c.rs": "use crate::Thing;\n",
                                 **DEDUPE, "src/lib.rs": DEDUPE["src/lib.rs"] + "mod c;\n"})
    calls = []
    original = RustModuleIndex._candidates

    def count(self, *args, **kwargs):
        calls.append(args[:2])
        return original(self, *args, **kwargs)

    monkeypatch.setattr(RustModuleIndex, "_candidates", count)
    assert index.targets("crate::Thing", "src/b.rs") == ["src/a.rs"]
    first = len(calls)
    assert first >= 1
    assert index.targets("crate::Thing", "src/c.rs") == ["src/a.rs"]
    assert index.targets("crate::Thing", "src/b.rs") == ["src/a.rs"]
    assert len(calls) == first


def test_the_cycle_rule_s_trace_records_the_same_settles_on_a_second_look_up(tmp_path):
    """U1's settle trace keeps a memo of its own that records again the settles a search recorded, so its reading
    of a path does not depend on which path was read first"""
    from headrace.rust_cycles import _SettleTrace
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", "src/c.rs": "use crate::Thing;\n",
                                 **DEDUPE, "src/lib.rs": DEDUPE["src/lib.rs"] + "mod c;\n"})
    trace = _SettleTrace(index)
    readings = []
    for importer in ("src/b.rs", "src/c.rs"):
        trace.settled = []
        assert trace.resolve("crate::Thing", importer)[1] == ["src/a.rs"]
        readings.append(list(trace.settled))
    assert readings[0] == readings[1] and len(readings[0]) > 1


# The nushell shape: config/mod.rs globs helper and prelude, prelude re-exports helper's name through super
LOOP = {"Cargo.toml": LIB, "src/lib.rs": "mod config;\nmod user;\n",
        "src/config/mod.rs": "mod helper;\npub mod prelude;\npub use helper::*;\npub use prelude::*;\n",
        "src/config/helper.rs": "pub struct ConfigPath;\n",
        "src/config/prelude.rs": "pub use super::ConfigPath;\n",
        "src/user.rs": "use crate::config::ConfigPath;\n"}
LOOK_UPS = [("super::ConfigPath", "src/config/prelude.rs"), ("crate::config::ConfigPath", "src/user.rs")]


def test_a_re_export_loop_gives_the_memo_free_answers_in_every_order(tmp_path):
    """The memo never makes a result depend on the order of look-ups: inside the loop prelude.rs's own path is cut
    by the cycle guard and stays at config/mod.rs, user.rs's path reaches helper.rs, whichever is asked first, and
    each alone (a single-file check) gives the same"""
    guard, index = _guard(tmp_path, LOOP)
    files, imports = guard.project_map["files"], guard.project_map["imports"]

    def fresh(memo=True):
        built = RustModuleIndex(index.model, files, imports)
        if not memo:
            built._glob_memo = None
        return built

    plain = fresh(memo=False)
    expected = {look_up: plain.targets(*look_up) for look_up in LOOK_UPS}
    assert expected == {LOOK_UPS[0]: ["src/config/mod.rs"], LOOK_UPS[1]: ["src/config/helper.rs"]}
    for order in (LOOK_UPS, LOOK_UPS[::-1]):
        built = fresh()
        assert {look_up: built.targets(*look_up) for look_up in order} == expected
        assert {look_up: built.targets(*look_up) for look_up in order} == expected
    for look_up in LOOK_UPS:
        assert fresh().targets(*look_up) == expected[look_up]


# ---------- The work budget of the glob search (finding 14-1, ruling C5 of 2026-12-12) ----------

def _fan(k):
    """Finding 14-1's project: k modules, each globbing a missing module q of every other, so every glob path settles
    at a file that holds globs again and the search fans out k ways at every hop"""
    files = {"Cargo.toml": LIB, "src/lib.rs": "".join(f"pub mod m{i};\n" for i in range(k))}
    for i in range(k):
        files[f"src/m{i}.rs"] = "".join(f"pub use crate::m{j}::q::*;\n" for j in range(k) if j != i) + \
            f"pub fn f{i}() {{}}\n"
    return files


def _counted_look_up(index, monkeypatch, path="crate::m1::q", importer="src/m0.rs"):
    """(the answer of one look-up, the number of resolutions it made)"""
    calls = []
    original = RustModuleIndex._resolve

    def count(self, *args, **kwargs):
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(RustModuleIndex, "_resolve", count)
    found = index.resolve(path, importer)
    monkeypatch.setattr(RustModuleIndex, "_resolve", original)
    return found, len(calls)


def test_a_fan_of_globs_that_glob_each_other_settles_in_bounded_work(tmp_path, monkeypatch):
    """With a budget of 40 resolutions, one look-up in the fan of three makes at most the budget and the one
    resolution that starts it (today: 455, growing as k to the eighth power), stays at the file that holds the globs,
    and notes its importer"""
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 40, raising=False)
    _, index = _guard(tmp_path, _fan(3))
    found, made = _counted_look_up(index, monkeypatch)
    assert made <= 40 + 1
    assert found == (True, ["src/m1.rs"])
    assert getattr(index, "glob_search_cut", lambda importer: False)("src/m0.rs") is True


def test_under_the_budget_the_answers_are_those_of_the_search_without_one(tmp_path, monkeypatch):
    """The fans of two and three stay under the budget: the same answers as before, nothing noted, and the work of
    the search counted (4 and 455 resolutions)"""
    from headrace import rust_globs
    assert getattr(rust_globs, "GLOB_SEARCH_BUDGET", 0) >= 455
    for k, expected in ((2, 4), (3, 455)):
        _, index = _guard(tmp_path / f"k{k}", _fan(k))
        index._glob_memo = None
        assert _counted_look_up(index, monkeypatch) == ((True, ["src/m1.rs"]), expected)
        assert index.glob_search_cut("src/m0.rs") is False


def test_a_look_up_cut_at_the_budget_is_not_kept_by_the_memo(tmp_path, monkeypatch):
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 40, raising=False)
    _, index = _guard(tmp_path, _fan(3))
    assert _counted_look_up(index, monkeypatch)[0] == (True, ["src/m1.rs"])
    assert getattr(index, "_glob_memo", None) == {}
    # asked again, the search runs again and is cut again: the work of each look-up is bounded by itself
    assert 1 < _counted_look_up(index, monkeypatch)[1] <= 41


def test_a_look_up_cut_at_the_budget_is_a_note_of_its_file_s_check(tmp_path, monkeypatch):
    """The check of the importer says that a path of it stayed at the file that holds the globs because the search
    stopped at its limit; another file of the project has no such note"""
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 40, raising=False)
    rules = ("layers:\n  - name: low\n    pattern: src/m0.rs\n    forbidden_dependencies: [high]\n"
             "  - name: high\n    pattern: src/m1.rs\n    forbidden_dependencies: []\n")
    guard, _ = _guard(tmp_path, {**_fan(3), ".headrace/rules.yaml": rules})
    notes = guard.check_file("src/m0.rs").skipped_checks
    assert [note for note in notes if "glob uses" in note] == [
        "layer dependencies and forbidden packages for Rust (the search through glob uses for a name of one of this "
        "file's use paths stopped at its limit of 40 steps: the path stays at the file that holds the globs)"]
    assert not [note for note in guard.check_file("src/lib.rs").skipped_checks if "glob uses" in note]


def test_a_search_cut_only_by_the_budget_is_not_kept_by_the_memo(tmp_path, monkeypatch):
    """Six globbed modules and no cycle: with a budget of 3 the search of crate::Thing is cut by the budget alone; the
    path stays at the crate root, nothing is kept, and the importer is noted (a kept answer would serve a later look-up
    that the budget had not cut)"""
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3, raising=False)
    lib = "mod b;\n" + "".join(f"mod a{i};\npub use a{i}::*;\n" for i in range(6))
    files = {"src/lib.rs": lib, **{f"src/a{i}.rs": f"pub struct T{i};\n" for i in range(5)},
             "src/a5.rs": "pub struct Thing;\n"}
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", **files})
    assert index.targets("crate::Thing", "src/b.rs") == ["src/lib.rs"]
    assert getattr(index, "_glob_memo", None) == {}
    assert index.glob_search_cut("src/b.rs") is True
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 1000, raising=False)
    assert index.resolve("crate::Thing", "src/b.rs") == (True, ["src/a5.rs"])


# ---------- What the budget does at its edges (the independent look of 2026-12-12, M3) ----------

def _fresh_index(guard):
    """A new index of the guard's scan results: nothing looked up, nothing kept"""
    return ResolutionContext.from_project_map(guard.project_map, guard.project_path).rust_crates


def _budget(monkeypatch, value):
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", value, raising=False)


def test_a_search_cut_after_it_found_a_candidate_answers_nothing(tmp_path, monkeypatch):
    """The crate root globs six modules and the first defines Thing: with a budget of 3 the search has found a0 when
    the budget runs out. A cut search answers nothing (the path stays at the file that holds the globs), never the
    candidates it found so far, which the globs not yet followed could have joined"""
    _budget(monkeypatch, 3)
    lib = "mod b;\n" + "".join(f"mod a{i};\npub use a{i}::*;\n" for i in range(6))
    files = {"src/lib.rs": lib, "src/a0.rs": "pub struct Thing;\n", **{f"src/a{i}.rs": f"pub struct T{i};\n"
                                                                      for i in range(1, 6)}}
    _, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", **files})
    assert index.targets("crate::Thing", "src/b.rs") == ["src/lib.rs"]
    assert index.glob_search_cut("src/b.rs") is True


def test_the_budget_is_spent_up_to_its_limit_and_cut_only_past_it(tmp_path, monkeypatch):
    """The fan of two makes 4 resolutions, 3 of them in its glob search: a budget of exactly 3 is enough (no cut), a
    budget of 2 is not (cut)"""
    guard, _ = _guard(tmp_path, _fan(2))
    for budget, cut, found in ((3, False, ["src/m1.rs"]), (2, True, ["src/m1.rs"])):
        _budget(monkeypatch, budget)
        index = _fresh_index(guard)
        assert index.resolve("crate::m1::q", "src/m0.rs") == (True, found)
        assert index.glob_search_cut("src/m0.rs") is cut, budget


def test_the_uses_the_dedupe_reads_are_spent_from_the_budget(tmp_path, monkeypatch):
    """Two globbed modules bind Thing, a1 only by re-exporting a0's: the search follows 2 globs and its dedupe reads
    1 use. With a budget of 3 the answer is a0; with 2, the dedupe's read is past the budget and the search is cut"""
    lib = "mod b;\nmod a0;\nmod a1;\npub use a0::*;\npub use a1::*;\n"
    files = {"src/lib.rs": lib, "src/a0.rs": "pub struct Thing;\n", "src/a1.rs": "pub use crate::a0::Thing;\n"}
    guard, _ = _guard(tmp_path, {"Cargo.toml": LIB, "src/b.rs": "use crate::Thing;\n", **files})
    for budget, cut, found in ((3, False, ["src/a0.rs"]), (2, True, ["src/lib.rs"])):
        _budget(monkeypatch, budget)
        index = _fresh_index(guard)
        assert index.targets("crate::Thing", "src/b.rs") == found, budget
        assert index.glob_search_cut("src/b.rs") is cut, budget
