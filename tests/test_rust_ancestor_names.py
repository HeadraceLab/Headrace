"""Rule E1 of U1b (reports/U1b-design.md): a Rust file's edge to the file T of one of its own ancestor modules counts
for no file cycle when every use path that reaches T is test code or takes something certainly T's own, read name by
name: a name of T's top level that no named use, extern crate, exported macro of another file, item macro or glob
of T's file level can bring (each glob read through the glob tables, everything the scan cannot see into counted as
"may bring it"); the module itself, or a glob of an inline module of it, when every use of T at every scope stays in
the importer's own subtree; and a path another file passed on to T only when that file is as readable as T must be.
A path through an inline module of T counts as on main (the inline-module and finer kind (b) pieces of the design are
left out: ruling 4 of the design section, the review's H1).

The 48 shapes of the design study (own_cases.py), each with the result the simulation gave for E1 without those two
pieces (its rule E1c) on both detection paths; the cases E1 moves against main (each with the Rust reason); the shapes on which the designer's drafts fell
and the 22 shapes that refute the premise "an explicit item shadows a glob": they stay cycles."""
import pytest

from _rust_ancestor_cases import COCHANGE, DRIFT, LIB, _drift
from _rust_ancestor_shapes import CRATE, DRAFTS, MOVED, OWN, SHADOW_PREMISE
from test_rust_ancestor_cycles import _both_paths, _guard


def _files(name: str) -> dict:
    return {"Cargo.toml": CRATE, **OWN[name][0]}


@pytest.mark.parametrize("name", sorted(OWN))
def test_each_built_shape_gives_the_simulations_result(tmp_path, name):
    cycles = OWN[name][1]
    assert _both_paths(_guard(tmp_path, _files(name))) == (cycles, cycles)


@pytest.mark.parametrize("name", sorted(MOVED))
def test_a_loop_closed_only_by_the_parents_own_items_or_test_code_is_not_reported(tmp_path, name):
    assert OWN[name][1] == MOVED[name]
    assert _both_paths(_guard(tmp_path, _files(name))) == (MOVED[name], MOVED[name])


@pytest.mark.parametrize("name", sorted(set(DRAFTS) | set(SHADOW_PREMISE)))
def test_a_shape_with_a_real_cycle_stays_reported(tmp_path, name):
    cycles = OWN[name][1]
    assert cycles
    assert _both_paths(_guard(tmp_path, _files(name))) == (cycles, cycles)


def test_the_shadow_premise_set_has_its_22_shapes():
    assert len(set(SHADOW_PREMISE)) == 22 and set(SHADOW_PREMISE) <= set(OWN)


# The pinned expectations of test_rust_ancestor_cycles.py (its tables in _rust_ancestor_cases.py) that E1 moves, and
# the U1 review's enum_glob_own
FREED = {
    # The parent's own Own beside globs of modules that declare only Helper and the child's own finish
    "declared-beside-a-glob": _drift("mod cochange;\nmod other;\npub use cochange::*;\npub use other::*;\n"
                                     "pub struct Own;\n", "use super::Own;\npub fn finish() {}\n")
    | {"src/drift/other.rs": "pub struct Helper;\n"},
    # The same with an inline module that holds no use
    "declared-beside-a-glob-with-an-inline-module": (
        _drift("mod cochange;\nmod other;\npub use cochange::*;\npub use other::*;\npub struct Own;\n"
               "#[cfg(test)]\nmod tests {}\n", "use super::Own;\npub fn finish() {}\n")
        | {"src/drift/other.rs": "pub struct Helper;\n"}),
    # The child's super::slope is the parent's own; x::Foo reaches other.rs through sub.rs, not the parent
    "a-path-read-in-its-own-scope": (
        _drift("mod cochange;\npub mod sub;\nmod other;\npub use cochange::finish;\npub use other::*;\n"
               "pub fn slope() {}\n",
               "use super::slope;\nuse crate::drift::sub as x;\nuse x::Foo;\npub fn finish() {}\n"
               "mod t {\n    use std::fmt as x;\n    use x::Foo;\n}\n")
        | {"src/drift/other.rs": "pub struct Helper;\n", "src/drift/sub.rs": "pub use super::Helper as Foo;\n"}),
    # super::Helper reaches other.rs through the parent's glob (the glob search, row F24); the edge to the parent
    # carries only its own slope
    "own-and-passed-on": (_drift("mod cochange;\nmod other;\npub use cochange::finish;\npub use other::*;\n"
                                 "pub fn slope() {}\n", "use super::slope;\nuse super::Helper;\npub fn finish() {}\n")
                          | {"src/drift/other.rs": "pub struct Helper;\n"}),
    # b takes the variants of the root's own enum through a glob of it and does not use a: a loop through the
    # parent's own item
    "enum_glob_own": {"Cargo.toml": CRATE, LIB: "mod a;\nmod b;\npub use a::*;\npub enum E { X, Y }\n",
                      "src/a.rs": "use crate::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                      "src/b.rs": "use crate::E::*;\npub struct B;\npub fn fb() -> crate::E { X }\n"},
}


@pytest.mark.parametrize("name", sorted(FREED))
def test_a_pinned_loop_through_the_parents_own_item_is_not_reported(tmp_path, name):
    assert _both_paths(_guard(tmp_path, FREED[name])) == ([], [])


def _left_out(guard, without_top_names=()):
    """The edges rust_cycles.ancestor_edges leaves out, the entries of the files named given without top_names"""
    from headrace.rust_cycles import ancestor_edges
    pm = guard.project_map
    files = [dict(entry) for entry in pm["files"]]
    for entry in files:
        if entry["path"] in without_top_names:
            entry.pop("top_names", None)
    index = guard._checker._import_resolver(pm).context.rust_crates
    return ancestor_edges(guard._checker.file_import_edges(pm), index, dict(pm, files=files))


def test_a_target_without_top_names_is_judged_by_the_rule_before_u1b(tmp_path):
    """An entry of an earlier scan or another tool records no top_names: the target's edges get the answer of the
    rule before U1b (rust_cycles._UseReading), which needs no top_names, rather than being kept for want of them"""
    from _rust_ancestor_cases import C1
    plain = _guard(tmp_path / "c1", C1)
    assert _left_out(plain) == _left_out(plain, {DRIFT}) == {(COCHANGE, DRIFT)}
    beside = _guard(tmp_path / "glob", FREED["declared-beside-a-glob"])
    assert _left_out(beside) == {(COCHANGE, DRIFT)} and _left_out(beside, {DRIFT}) == set()


# Shapes that pin one guard each (built while the guards were taken out in turn; each result is the simulation's)
OTHER = "src/drift/other.rs"
OTHER_USES_COCHANGE = "use super::cochange::finish;\npub struct Helper;\npub fn h() { finish() }\n"
GUARDS = {
    # (a.1) a function-local item is no name of the file's module: the scan records it, but only a top-level
    # declaration counts (the path would not even compile)
    "function-local-name": ({"Cargo.toml": CRATE, LIB: "mod a;\nuse a::fa;\nfn helper() { struct B; let _ = B; }\n",
                             "src/a.rs": "use crate::B;\npub fn fa() {}\n"}, [["src/a.rs", LIB]]),
    # (a.1) the root's own exported macro_rules! is its own name
    "root-macro": ({"Cargo.toml": CRATE, LIB: "mod util;\nuse util::helper;\n" + "#[macro_export]\nmacro_rules! log_it "
                    "{\n    () => {};\n}\n", "src/util.rs": "use crate::log_it;\npub fn helper() {}\n"}, []),
    # A path through an inline module of the parent counts as on main, even where the inline module's private use
    # is invisible to the child (it binds g in the type namespace beside m's own fn g): the inline-module piece is out
    "private-use-in-an-inline-module": (
        _drift("mod cochange;\npub use cochange::finish;\npub mod m {\n    use super::cochange::Thing as g;\n"
               "    pub fn g() {}\n}\n", "use crate::drift::m::g;\npub struct Thing;\npub fn finish() { g() }\n"),
        [[DRIFT, COCHANGE]]),
    # (a.3) extern crate self as Thing binds the crate root in the type namespace beside the root's fn Thing: b
    # reaches a's A through it, and a uses b
    "extern-crate-self-alias": ({"Cargo.toml": CRATE, LIB: "extern crate self as Thing;\nmod a;\nmod b;\npub use a::A;\n"
                                 "#[allow(non_snake_case)]\npub fn Thing() {}\n",
                                 "src/a.rs": "use crate::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                                 "src/b.rs": "use crate::Thing;\npub struct B;\npub fn fb(_: Thing::A) {}\n"},
                                [["src/a.rs", "src/b.rs", LIB]]),
    # (via m) a path through two inline modules: the inner module re-exports other.rs's Helper, and other.rs uses the
    # child
    "nested-inline-modules": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\npub mod m {\n    pub mod n {\n"
               "        pub use super::super::other::Helper;\n    }\n}\n",
               "use crate::drift::m::n::Helper;\npub fn finish() { let _ = Helper; }\n") | {OTHER: OTHER_USES_COCHANGE},
        [[DRIFT, COCHANGE]]),
    # (via m) a pub(crate) re-export inside the inline module brings other.rs's Helper to the child
    "crate-visible-use-in-an-inline-module": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\npub mod m {\n    pub(crate) use super::other::Helper;\n}\n",
               "use crate::drift::m::Helper;\npub fn finish() { let _ = Helper; }\n") | {OTHER: OTHER_USES_COCHANGE},
        [[DRIFT, COCHANGE]]),
    # (b) an item macro of the parent may write a use the scan does not see, which the child's glob would carry
    "item-macro-beside-a-parent-glob": (
        _drift("mod cochange;\npub use cochange::finish;\npub fn slope() {}\nmake_things!();\n",
               "use super::*;\npub fn finish() { slope() }\n"), [[DRIFT, COCHANGE]]),
    # (a.6) a glob of an item the parent does not certainly own (ErrorKind, brought by another glob) may bring anything
    "glob-of-an-item-not-owned": (
        _drift("mod cochange;\npub use cochange::finish;\nuse std::io::*;\nuse ErrorKind::*;\npub fn slope() {}\n",
               "use super::slope;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    # (a.6) use other::Kind binds the enum beside the parent's fn Kind, so use Kind::*; brings other.rs's variants:
    # on unix the child's slope is other.rs's, and other.rs uses the child (main reports nothing here)
    "glob-of-an-item-a-use-binds": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\nuse other::Kind;\nuse Kind::*;\n"
               "#[allow(non_snake_case)]\npub fn Kind() {}\n#[cfg(not(unix))]\npub fn slope() {}\n",
               "use super::slope;\npub fn finish() {}\n")
        | {OTHER: "use super::cochange::finish;\n#[allow(non_camel_case_types)]\npub enum Kind { slope }\n"
                  "pub fn h() { finish() }\n"}, [[DRIFT, COCHANGE]]),
    # (via m) m's pub glob of its parent re-exports the parent's private use other::Helper as g (visible to the child,
    # a descendant of the parent) beside m's own fn g: the child's g carries other.rs's Helper
    "inline-glob-of-the-parents-top-level": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\nuse other::Helper as g;\npub mod m {\n"
               "    pub use super::*;\n    #[allow(non_snake_case)]\n    pub fn g() {}\n}\n",
               "use crate::drift::m::g;\npub fn finish() { g(); let _: Option<g> = None; }\n")
        | {OTHER: OTHER_USES_COCHANGE}, [[DRIFT, COCHANGE]]),
    # (a.6 vi) an extern crate of the globbed module binds the name
    "extern-crate-of-a-globbed-module": (
        _drift("mod cochange;\nmod other;\npub use cochange::*;\npub use other::*;\npub struct Own;\n",
               "use super::Own;\npub fn finish() {}\n") | {OTHER: "pub extern crate self as Own;\npub struct Helper;\n"},
        [[DRIFT, COCHANGE]]),
    # (a.6 viii) the globbed module globs its own enum's variants: on unix the child's slope is other.rs's variant
    "globbed-module-globs-its-enum": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\npub use other::*;\n#[cfg(not(unix))]\n"
               "pub fn slope() {}\n", "use super::slope;\npub fn finish() {}\n")
        | {OTHER: "use super::cochange::finish;\n#[allow(non_camel_case_types)]\npub enum Kind { slope }\n"
                  "pub use self::Kind::*;\npub fn h() { finish() }\n"}, [[DRIFT, COCHANGE]]),
    # (a.6) a glob of an item the scan records for the parent at another level (a function-local enum): only an
    # item of the parent's top level is certainly its own
    "glob-of-an-item-of-another-level": (
        _drift("mod cochange;\npub use cochange::finish;\npub fn slope() {}\nfn helper() { enum E { A } let _ = E::A; }\n"
               "use E::*;\n", "use super::slope;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    # (via m) a name the scan records nowhere in the parent (an extern crate written inside m): what it is cannot be told
    "unrecorded-name-of-an-inline-module": (
        _drift("mod cochange;\npub use cochange::finish;\npub mod m {\n    pub extern crate serde as X;\n}\n",
               "use crate::drift::m::X;\npub fn finish() {}\n")
        | {"Cargo.toml": CRATE + '\n[dependencies]\nserde = "1"\n'}, [[DRIFT, COCHANGE]]),
}


@pytest.mark.parametrize("name", sorted(GUARDS))
def test_each_guard_of_the_rule_holds_on_its_shape(tmp_path, name):
    files, cycles = GUARDS[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


def test_a_globbed_module_without_top_names_may_bring_any_name(tmp_path):
    """(a.6 iii) other.rs's entry records no top_names (an earlier scan): what it holds cannot be told"""
    guard = _guard(tmp_path, FREED["declared-beside-a-glob"])
    assert _left_out(guard) == {(COCHANGE, DRIFT)} and _left_out(guard, {"src/drift/other.rs"}) == set()


# The review of U1b (reports/review-U1b.md): shapes in which main reports a group holding a real cycle between siblings
# H1: the child takes the parent module itself (glob or name) and reaches a sibling through it in a body path; the
# parent reaches that sibling only by a private use inside an inline module (a sealed-trait mod private, a cfg'd mod
# imp). Kind (b) asks every use of the parent at every scope, as main does
REVIEW_H1 = {
    'kb_sealed_inline_use_glob_body': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod unix;\nmod console;\nmod private {\n    use super::unix::Handle;\n    pub trait Sealed {}\n    impl Sealed for Handle {}\n}\npub trait Backend: private::Sealed {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub struct Handle;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::*;\npub struct Console;\npub fn start() { unix::hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
    'kb_sealed_inline_use_named_body': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'pub mod unix;\npub mod console;\nmod private {\n    use super::unix::Handle;\n    pub trait Sealed {}\n    impl Sealed for Handle {}\n}\npub trait Backend: private::Sealed {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub struct Handle;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use crate::sys;\npub struct Console;\npub fn start() { sys::unix::hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
    'kb_sealed_inline_use_named_body_2018': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys.rs': 'pub mod unix;\npub mod console;\nmod private {\n    use super::unix::Handle;\n    pub trait Sealed {}\n    impl Sealed for Handle {}\n}\npub trait Backend: private::Sealed {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub struct Handle;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::super::sys;\npub struct Console;\npub fn start() { sys::unix::hide_console() }\n',
    }, [['src/sys.rs', 'src/sys/unix.rs', 'src/sys/console.rs']]),
    'kb_cfg_inline_imp_glob': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod unix;\nmod console;\n#[cfg(unix)]\nmod imp {\n    use super::unix::raw_init;\n    pub(super) fn init() { raw_init() }\n}\npub fn init() {\n    #[cfg(unix)]\n    imp::init();\n}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn raw_init() {}\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::*;\npub struct Console;\npub fn start() { init(); unix::hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
    'kb_cfg_inline_imp_named': ({
        'src/lib.rs': 'pub mod sys;\n',
        'src/sys.rs': 'pub mod unix;\npub mod console;\nmod imp {\n    use super::unix::raw_init;\n    pub(super) fn init() { raw_init() }\n}\npub fn init() { imp::init() }\n',
        'src/sys/unix.rs': 'use crate::sys::console::Console;\npub fn raw_init() {}\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use crate::sys;\npub struct Console;\npub fn start() { sys::init(); sys::unix::hide_console() }\n',
    }, [['src/sys.rs', 'src/sys/unix.rs', 'src/sys/console.rs']]),
    'kb_inline_named_file_module': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod console;\npub mod private {\n    pub mod helper;\n}\npub use private::helper::Thing;\n',
        'src/sys/private/helper.rs': 'use crate::sys::console::Console;\npub struct Thing;\npub fn f() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::private;\npub struct Console;\npub fn start() { private::helper::f() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs', 'src/sys/private/helper.rs']]),
}


@pytest.mark.parametrize("name", sorted(REVIEW_H1))
def test_a_sibling_reached_through_the_parent_module_keeps_the_edge(tmp_path, name):
    files, cycles = REVIEW_H1[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


# H2: a file module declared inside an inline module (mod m { pub mod console; }) sees m's private uses and globs;
# with paths through an inline module and kind (b) read as main reads them, nothing of m is filtered by visibility
REVIEW_H2 = {
    'inline_parent_private_named_use': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod m {\n    pub mod console;\n    #[cfg(unix)]\n    use super::unix::hide_console;\n    #[cfg(not(unix))]\n    pub(crate) fn hide_console() {}\n}\n',
        'src/sys/unix.rs': 'use super::m::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/m/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/m/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
    'inline_parent_private_glob': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod m {\n    pub mod console;\n    #[cfg(unix)]\n    use super::unix::*;\n    #[cfg(not(unix))]\n    pub(crate) fn hide_console() {}\n}\n',
        'src/sys/unix.rs': 'use super::m::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/m/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/m/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
    'inline_parent_private_use_childglob': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod m {\n    pub mod console;\n    #[cfg(unix)]\n    use super::unix::hide_console;\n    pub struct Own;\n}\n',
        'src/sys/unix.rs': 'use super::m::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/m/console.rs': 'use super::*;\npub struct Console;\npub fn start(_: Own) { hide_console() }\n',
    }, [['src/sys/m/console.rs', 'src/sys/mod.rs', 'src/sys/unix.rs']]),
}


@pytest.mark.parametrize("name", sorted(REVIEW_H2))
def test_a_file_module_inside_an_inline_module_sees_its_private_uses(tmp_path, name):
    files, cycles = REVIEW_H2[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


# H3: the scan records an alias with the path it imports, not with the import's place; when one path is imported plain
# (here inside an inline module) and aliased (at file level), either import may be the aliased one
REVIEW_H3 = {
    'alias_same_path_inline_first': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod console;\npub use console::Console;\n#[cfg(unix)]\nmod m {\n    use crate::sys::unix::raw;\n    pub fn f() { raw() }\n}\n#[cfg(unix)]\npub use crate::sys::unix::raw as hide_console;\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn raw() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    'alias_in_braces_with_plain': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod console;\npub use console::Console;\nmod m {\n    #[allow(unused)]\n    use crate::sys::unix::{raw};\n}\n#[cfg(unix)]\npub use crate::sys::unix::{raw as hide_console};\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn raw() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
}


@pytest.mark.parametrize("name", sorted(REVIEW_H3))
def test_an_alias_of_a_path_imported_twice_may_belong_to_either_import(tmp_path, name):
    files, cycles = REVIEW_H3[name]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


def test_a_facade_whose_alias_may_belong_to_either_import_passes_nothing_on_for_certain(tmp_path):
    """lib.rs imports crate::s::Thing plain inside mod m and as Own at file level: the index may pair the alias with
    the inline import and follow the root's glob to t's own Own, while the file-level `pub use ... as Own` binds the
    name to s.rs's Thing. Through such a facade the path is no certain name of t/mod.rs (main leaves the edge out)"""
    files = {"Cargo.toml": CRATE,
             LIB: "mod t;\nmod s;\npub use t::*;\nmod m {\n    #[allow(unused)]\n    use crate::s::Thing;\n}\n"
                  "pub use crate::s::Thing as Own;\n",
             "src/t/mod.rs": "mod child;\npub use child::C;\npub struct Own;\n",
             "src/t/child.rs": "use crate::Own;\npub struct C;\npub fn f(_: Own) {}\n",
             "src/s.rs": "use crate::t::C;\npub struct Thing;\npub fn g(_: C) {}\n"}
    cycles = [["src/t/child.rs", "src/t/mod.rs"]]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)


def test_a_facades_use_inside_an_inline_module_binds_nothing_at_its_top_level(tmp_path):
    """(g) asks the named uses at the facade's file level only: lib.rs's use crate::x::N; inside mod m binds N there
    alone, so crate::N reaches p.rs through the root's globs, and x.rs, which invokes an item macro, may bring N (on
    unix p.rs's N is compiled out and child.rs takes x.rs's, while x.rs uses child.rs)"""
    files = {"Cargo.toml": CRATE,
             LIB: "mod p;\nmod x;\npub use p::*;\npub use x::*;\nmod m {\n    #[allow(unused)]\n    use crate::x::N;\n}\n",
             "src/p.rs": "pub mod child;\nuse crate::x::helper;\n#[cfg(not(unix))]\npub struct N;\npub fn top() { helper() }\n",
             "src/p/child.rs": "use crate::N;\npub struct C;\n",
             "src/x.rs": "use crate::p::child::C;\ndefine!(N);\npub fn helper() {}\npub fn f(_: C) {}\n"}
    cycles = [["src/p.rs", "src/x.rs", "src/p/child.rs"]]
    assert _both_paths(_guard(tmp_path, files)) == (cycles, cycles)
