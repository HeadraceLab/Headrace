"""The case tables of tests/test_rust_ancestor_cycles.py (treatment T3 of design G-tests): the Cargo layouts that
form no cycle, those that stay a cycle, the hidden and re-checked names, the holes and the mixed group, with the
assert-free builders _drift and _hidden and their constants. Moved here unchanged from that test file;
tests/test_rust_ancestor_names.py reads them too."""

MANIFEST = '[package]\nname = "demo"\n'
LIB, MAIN = "src/lib.rs", "src/main.rs"
DRIFT, COCHANGE = "src/drift.rs", "src/drift/cochange.rs"
CHILD_USES_PARENT = "use super::slope;\npub fn finish() {}\n"
EXPORTED_LOG_IT = "#[macro_export]\nmacro_rules! log_it {\n    () => {};\n}\n"


def _drift(parent: str, child: str = CHILD_USES_PARENT, parent_file: str = DRIFT) -> dict:
    return {"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n", parent_file: parent, COCHANGE: child}


C1_PARENT = "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n"
C1 = _drift(C1_PARENT)

# Each case: (files, the edge to an ancestor's file, the edge back); both edges exist and form no cycle
NO_CYCLE = {
    "c1-2018-layout": (C1, (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    "c2-2015-layout": (_drift(C1_PARENT, parent_file="src/drift/mod.rs"), (COCHANGE, "src/drift/mod.rs"),
                       ("src/drift/mod.rs", COCHANGE)),
    "c3-crate-root-lib": ({"Cargo.toml": MANIFEST,
                           LIB: "mod issuer;\npub use issuer::Issuer;\npub struct Config;\n",
                           "src/issuer.rs": "use crate::Config;\npub struct Issuer;\n"},
                          ("src/issuer.rs", LIB), (LIB, "src/issuer.rs")),
    "c3b-crate-root-main": ({"Cargo.toml": MANIFEST,
                             MAIN: "mod issuer;\nuse issuer::Issuer;\npub struct Config;\nfn main() {}\n",
                             "src/issuer.rs": "use crate::Config;\npub struct Issuer;\n"},
                            ("src/issuer.rs", MAIN), (MAIN, "src/issuer.rs")),
    "c4-grandchild": ({"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n",
                       DRIFT: "pub mod a;\npub use a::b::deep;\npub fn slope() {}\n",
                       "src/drift/a.rs": "pub mod b;\n",
                       "src/drift/a/b.rs": "use super::super::slope;\npub fn deep() {}\n"},
                      ("src/drift/a/b.rs", DRIFT), (DRIFT, "src/drift/a/b.rs")),
    "c5-full-path": (_drift(C1_PARENT, "use crate::drift::slope;\npub fn finish() {}\n"),
                     (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    "c6-glob": (_drift(C1_PARENT, "use super::*;\npub fn finish() {}\n"), (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    "c10-private-use": (_drift("mod cochange;\nuse cochange::finish;\npub fn slope() {}\n"),
                        (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    # A child that takes its parent module by name while the parent uses nothing but this child (kind b's condition)
    "module-by-name": (_drift(C1_PARENT, "use crate::drift;\npub fn finish() { drift::slope() }\n"),
                       (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    # The reporter's shape with an inline mod tests { use super::*; } in the parent
    "c1-with-inline-tests-glob": (_drift(C1_PARENT + "#[cfg(test)]\nmod tests {\n    use super::*;\n}\n"),
                                  (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    # An inline mod tests { use super::*; } reaches only the parent file itself
    "inline-tests-glob-of-itself": (_drift("mod cochange;\npub use cochange::finish;\npub struct Own;\n"
                                           "#[cfg(test)]\nmod tests {\n    use super::*;\n}\n",
                                           "use super::Own;\npub fn finish() {}\n"), (COCHANGE, DRIFT), (DRIFT, COCHANGE)),
    # A #[path] module outside its parent's directory that uses its declaring ancestor
    "path-attribute": ({"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n",
                        DRIFT: '#[path = "impls/x.rs"]\nmod x;\npub use x::X;\npub fn slope() {}\n',
                        "src/impls/x.rs": "use super::slope;\npub struct X;\n"},
                       ("src/impls/x.rs", DRIFT), (DRIFT, "src/impls/x.rs")),
    # The crate root exports the macro itself: the child's `use crate::log_it;` takes the root's own name (the pin
    # that the X1 repair is no wider than ruled)
    "macro-exported-by-the-root-itself": ({"Cargo.toml": MANIFEST,
                                           LIB: "mod util;\nuse util::helper;\n" + EXPORTED_LOG_IT,
                                           "src/util.rs": "use crate::log_it;\npub fn helper() {}\n"},
                                          ("src/util.rs", LIB), (LIB, "src/util.rs")),
}

STILL_CYCLE = {
    # The child of an inline module takes crate::drift::a::g: drift.rs holds the inline ancestor drift::a, but the
    # index does not know which names the inline module declares and which it passes on, so the edge counts
    "inline-ancestor": ({"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n",
                         DRIFT: "mod a { mod b; pub use self::b::f; pub fn g() {} }\n",
                         "src/drift/a/b.rs": "use crate::drift::a::g;\npub fn f() {}\n"},
                        [[DRIFT, "src/drift/a/b.rs"]]),
    "c7c-siblings": ({"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n", DRIFT: "pub mod cochange;\npub mod other;\n",
                      COCHANGE: "use super::other::helper;\npub fn finish() {}\n",
                      "src/drift/other.rs": "use super::cochange::finish;\npub fn helper() {}\n"},
                     [[COCHANGE, "src/drift/other.rs"]]),
    # Siblings a, b and c, and a's child deep: a -> b -> a::deep -> c -> a, no edge to an ancestor
    "siblings-through-a-grandchild": (
        {"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n", DRIFT: "pub mod a;\npub mod b;\npub mod c;\n",
         "src/drift/a.rs": "pub mod deep;\nuse super::b::B;\npub struct A;\n",
         "src/drift/b.rs": "use super::a::deep::D;\npub struct B;\n",
         "src/drift/a/deep.rs": "use crate::drift::c::C;\npub struct D;\n",
         "src/drift/c.rs": "use super::a::A;\npub struct C;\n"},
        [["src/drift/a.rs", "src/drift/b.rs", "src/drift/a/deep.rs", "src/drift/c.rs"]]),
    "different-subtrees": ({"Cargo.toml": MANIFEST, LIB: "pub mod x;\npub mod y;\n", "src/x.rs": "pub mod p;\n",
                            "src/y.rs": "pub mod q;\n", "src/x/p.rs": "use crate::y::q::Q;\npub struct P;\n",
                            "src/y/q.rs": "use crate::x::p::P;\npub struct Q;\n"},
                           [["src/x/p.rs", "src/y/q.rs"]]),
    # b.rs is a module of the binary and of the library; it names the library's a by the crate's name
    "bin-and-lib": ({"Cargo.toml": MANIFEST, LIB: "pub mod a;\npub mod b;\n", MAIN: "mod b;\nfn main() {}\n",
                     "src/a.rs": "use crate::b::B;\npub struct A;\n", "src/b.rs": "use demo::a::A;\npub struct B;\n"},
                    [["src/a.rs", "src/b.rs"]]),
}

# The review's hidden cases (review-u1.md F1): one edge reaches an ancestor's file through its glob re-export or an
# inline module's re-export, so it stands in for a dependency on a sibling; each is reported as on main
HIDDEN = {
    "super_glob": ({"Cargo.toml": MANIFEST, LIB: "mod p;\n",
                    "src/p/mod.rs": "mod a;\nmod b;\npub use a::*;\npub use b::*;\n",
                    "src/p/a.rs": "use super::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                    "src/p/b.rs": "use super::*;\npub struct B;\npub fn fb(_: A) {}\n"},
                   [["src/p/a.rs", "src/p/b.rs", "src/p/mod.rs"]]),
    "inline_parent": ({"Cargo.toml": MANIFEST,
                       LIB: "mod a;\nmod b;\npub mod m { pub use crate::a::A; pub use crate::b::B; }\n",
                       "src/a.rs": "use crate::m::B;\npub struct A;\npub fn fa(_: B) {}\n",
                       "src/b.rs": "use crate::m::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                      [["src/a.rs", LIB]]),
    # A child that globs a parent which uses a sibling: the glob may carry the sibling's names
    "glob-of-a-parent-that-uses-a-sibling": (
        _drift("mod cochange;\nmod other;\npub use cochange::finish;\nuse other::helper;\npub fn slope() {}\n",
               "use super::*;\npub fn finish() {}\n") | {"src/drift/other.rs": "pub fn helper() {}\n"},
        [[DRIFT, COCHANGE]]),
}

# A sibling cycle a <-> b behind a facade that glob-re-exports both (U1's hidden set until the Rust wave): the path
# through the facade's glob reaches the file that defines the name (ruling R3, row F24), so the cycle reported is the
# sibling cycle itself, not the loop through the facade that main reported
SIBLING_BEHIND_A_GLOB = {
    "glob_one": ({"Cargo.toml": MANIFEST, LIB: "mod a;\nmod b;\npub use a::*;\npub use b::*;\n",
                  "src/a.rs": "use crate::b::B;\npub struct A;\n", "src/b.rs": "use crate::A;\npub struct B;\n"},
                 [["src/a.rs", "src/b.rs"]]),
    "glob_both": ({"Cargo.toml": MANIFEST, LIB: "mod a;\nmod b;\npub use a::*;\npub use b::*;\n",
                   "src/a.rs": "use crate::B;\npub struct A;\npub fn fa(_: B) {}\n",
                   "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                  [["src/a.rs", "src/b.rs"]]),
    "glob_2018": ({"Cargo.toml": MANIFEST, LIB: "mod p;\n",
                   "src/p.rs": "mod a;\nmod b;\npub use self::a::*;\npub use self::b::*;\n",
                   "src/p/a.rs": "use crate::p::B;\npub struct A;\npub fn fa(_: B) {}\n",
                   "src/p/b.rs": "use crate::p::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                  [["src/p/a.rs", "src/p/b.rs"]]),
    "bin_tree": ({"Cargo.toml": MANIFEST,
                  "src/bin/tool/main.rs": "mod a;\nmod b;\npub use a::*;\npub use b::*;\nfn main() {}\n",
                  "src/bin/tool/a.rs": "use crate::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                  "src/bin/tool/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                 [["src/bin/tool/a.rs", "src/bin/tool/b.rs"]]),
}

# The recheck's cases (review-u1.md R1 to R3): each is reported as on main
P_FACADE = "mod a;\nmod b;\npub use self::a::*;\npub use self::b::*;\n"
ROOT_FACADE = "mod a;\nmod b;\npub use a::*;\npub use b::*;\n"
A_USES_B = "use crate::b::B;\npub struct A;\npub fn fa(_: B) {}\n"
RECHECK = {
    # R1: b takes the facade module by name and reaches a's A through it in its body
    "R1-module-named": ({"Cargo.toml": MANIFEST, LIB: "mod p;\n", "src/p.rs": P_FACADE,
                         "src/p/a.rs": "use crate::p::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                         "src/p/b.rs": "use crate::p;\npub struct B;\npub fn fb(_: p::A) {}\n"},
                        [["src/p.rs", "src/p/b.rs"]]),
    "R1-crate-as-root": ({"Cargo.toml": MANIFEST, LIB: ROOT_FACADE, "src/a.rs": A_USES_B,
                          "src/b.rs": "use crate as root;\npub struct B;\npub fn fb(_: root::A) {}\n"},
                         [["src/a.rs", "src/b.rs", LIB]]),
    "R1-self-as-parent": ({"Cargo.toml": MANIFEST, LIB: "mod p;\n", "src/p/mod.rs": P_FACADE,
                           "src/p/a.rs": "use super::b::B;\npub struct A;\npub fn fa(_: B) {}\n",
                           "src/p/b.rs": "use crate::p::{self as parent};\npub struct B;\npub fn fb(_: parent::A) {}\n"},
                          [["src/p/a.rs", "src/p/b.rs", "src/p/mod.rs"]]),
    # R2: A is declared only inside an inline module of lib.rs, and lib.rs passes a's A on by a glob
    "R2-name-of-an-inline-module": ({"Cargo.toml": MANIFEST,
                                     LIB: ROOT_FACADE + "#[cfg(test)]\nmod tests {\n    struct A;\n}\n",
                                     "src/a.rs": A_USES_B, "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                                    [["src/a.rs", "src/b.rs", LIB]]),
    # R3: lib.rs declares fn A and re-exports a's struct A by name
    "R3-declared-and-re-exported-by-name": (
        {"Cargo.toml": MANIFEST, LIB: "mod a;\nmod b;\npub use a::A;\npub use b::B;\n#[allow(non_snake_case)]\npub fn A() {}\n",
         "src/a.rs": "use crate::b::B;\npub struct A {}\npub fn fa(_: B) {}\n",
         "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
        [["src/a.rs", "src/b.rs", LIB]]),
    # A parent with an inline module and an item macro: the macro may define the name
    "declared-beside-an-item-macro-with-an-inline-module": (
        _drift("mod cochange;\npub use cochange::finish;\npub struct Own;\nmake_things!();\n#[cfg(test)]\nmod tests {}\n",
               "use super::Own;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    "declared-beside-an-item-macro": (
        _drift("mod cochange;\npub use cochange::finish;\npub struct Own;\nmake_things!();\n",
               "use super::Own;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    # M1: a glob of the parent that reaches nothing: what it brings in cannot be told
    "declared-beside-a-glob-that-reaches-nothing": (
        _drift("mod cochange;\npub use cochange::finish;\npub use crate::missing::*;\npub fn slope() {}\n"),
        [[DRIFT, COCHANGE]]),
    # The second recheck's H1 (an associated const of the parent), impl items, H2 (a function-local item) and the
    # same name in two namespaces: the child's name is the sibling's, passed on by the parent's glob
    "H1-impl-const": ({"Cargo.toml": MANIFEST,
                       LIB: "mod consts;\nmod user;\npub use consts::*;\npub struct Limits;\nimpl Limits { pub const MAX: u32 = 10; }\n",
                       "src/consts.rs": "use crate::user::User;\npub const MAX: u32 = 5;\npub fn check(_: &User) {}\n",
                       "src/user.rs": "use crate::MAX;\npub struct User;\npub fn cap() -> u32 { MAX }\n"},
                      [["src/consts.rs", "src/user.rs", LIB]]),
    "impl-items": ({"Cargo.toml": MANIFEST,
                    LIB: ROOT_FACADE + "pub struct Own;\nimpl Own { pub const A: u8 = 0; pub fn A() {} }\n",
                    "src/a.rs": A_USES_B, "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                   [["src/a.rs", "src/b.rs", LIB]]),
    "H2-function-local-item": ({"Cargo.toml": MANIFEST, LIB: ROOT_FACADE + "fn helper() { struct A; let _ = A; }\n",
                                "src/a.rs": A_USES_B, "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                               [["src/a.rs", "src/b.rs", LIB]]),
    "same-name-in-two-namespaces": ({"Cargo.toml": MANIFEST,
                                     LIB: ROOT_FACADE + "#[allow(non_snake_case)]\npub fn A() {}\n",
                                     "src/a.rs": "use crate::b::B;\npub struct A {}\npub fn fa(_: B) {}\n",
                                     "src/b.rs": "use crate::A;\npub struct B;\npub fn fb(_: A) {}\n"},
                                    [["src/a.rs", "src/b.rs", LIB]]),
    # R5 no-unresolved-guard: the parent holds an internal path that reaches no file, so its glob cannot be told
    "glob-of-a-parent-with-an-unresolved-path": (
        _drift("mod cochange;\npub use cochange::finish;\nuse crate::missing::X;\npub fn slope() {}\n",
               "use super::*;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    # R5 subtree-direction: the parent uses the crate root, an ancestor of the child, not one of its descendants
    "glob-of-a-parent-that-uses-the-crate-root": (
        {"Cargo.toml": MANIFEST, LIB: "pub mod drift;\npub struct Config;\n",
         DRIFT: "mod cochange;\npub use cochange::finish;\nuse crate::Config;\npub fn slope() {}\n",
         COCHANGE: "use super::*;\npub fn finish() {}\n"}, [[DRIFT, COCHANGE]]),
    # R5 modules-inline-only: a mod declaration without its file is a module of the parent, its names unknown
    "a-module-of-the-parent-without-its-file": (
        _drift("mod cochange;\nmod gone;\npub use cochange::finish;\npub fn slope() {}\n",
               "use super::gone::Y;\npub fn finish() {}\n"), [[DRIFT, COCHANGE]]),
    # X1 (third recheck): a #[macro_export] macro of another file is a name of the crate root for the resolver, but
    # it is declared in the file that defines it, so a child's `use crate::log_it;` reaches that file through the root
    "X1-macro-exported-by-a-sibling": (
        {"Cargo.toml": MANIFEST, LIB: "mod macros;\nmod util;\nuse macros::helper;\n",
         "src/macros.rs": "use crate::util::Thing;\n" + EXPORTED_LOG_IT + "pub fn helper(_: Thing) {}\n",
         "src/util.rs": "use crate::log_it;\npub struct Thing;\n"},
        [[LIB, "src/macros.rs", "src/util.rs"]]),
    "X1-macro-exported-by-a-deeper-file": (
        {"Cargo.toml": MANIFEST, LIB: "mod a;\nmod c;\nuse a::b::helper;\n", "src/a.rs": "pub mod b;\n",
         "src/a/b.rs": "use crate::c::Thing;\n" + EXPORTED_LOG_IT + "pub fn helper(_: Thing) {}\n",
         "src/c.rs": "use crate::log_it;\npub struct Thing;\n"},
        [["src/a/b.rs", "src/c.rs", LIB]]),
    # The root declares fn log_it itself while a sibling exports a macro log_it: the path may name either
    "X1-root-fn-beside-a-sibling-macro-of-the-same-name": (
        {"Cargo.toml": MANIFEST, LIB: "mod macros;\nmod util;\nuse macros::helper;\npub fn log_it() {}\n",
         "src/macros.rs": "use crate::util::Thing;\n" + EXPORTED_LOG_IT + "pub fn helper(_: Thing) {}\n",
         "src/util.rs": "use crate::log_it;\npub struct Thing;\n"},
        [[LIB, "src/macros.rs", "src/util.rs"]]),
}

# U1b's two holes of the rule (reports/U1b-design.md, "Found on main"): main reported nothing in either, the pair
# console.rs <-> mod.rs before U1. The parent's own hide_console is compiled on one platform only; on the other the
# name comes from a sibling that uses console.rs, so the edge console.rs -> mod.rs stands for a real cycle.
SYS_CONSOLE = "use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n"
SYS_SIBLING = "use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n"
SYS_PAIR = [["src/sys/console.rs", "src/sys/mod.rs"]]
SYS_HIDDEN = ('#[cfg_attr(unix, path = "unix.rs")]\n#[cfg_attr(windows, path = "windows.rs")]\nmod imp;\n'
              "mod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n")


def _hidden(parent: str = SYS_HIDDEN, console: str = SYS_CONSOLE) -> dict:
    return {"Cargo.toml": MANIFEST, LIB: "mod sys;\n", "src/sys/mod.rs": parent,
            "src/sys/unix.rs": "pub fn page_size() -> usize { 4096 }\n", "src/sys/windows.rs": SYS_SIBLING,
            "src/sys/console.rs": console}


HOLES = {
    # M1: the glob's module has no file in the index (its file is chosen by cfg_attr(path), which the scan does not
    # record), so the glob resolves to the parent itself; on windows it brings windows.rs's hide_console. The same
    # glob counts as one that reaches nothing for a child that takes the parent module itself (kind b)
    "M1-cfg-attr-path-module": (_hidden(), SYS_PAIR),
    "M1-cfg-attr-path-module-through-self": (_hidden(SYS_HIDDEN.replace("pub use imp::*;", "pub use self::imp::*;")),
                                             SYS_PAIR),
    "M1-cfg-attr-path-module-parent-globbed": (
        _hidden(console="use super::*;\npub struct Console;\npub fn start() { hide_console() }\n"), SYS_PAIR),
    "M1-cfg-attr-path-module-parent-named": (
        _hidden(console="use crate::sys;\npub struct Console;\npub fn start() { sys::hide_console() }\n"), SYS_PAIR),
    # The same module re-exported by a named use: pub use imp::hide_console; resolves to the parent itself too
    "M1-cfg-attr-path-module-named-use-parent-globbed": (
        _hidden(SYS_HIDDEN.replace("pub use imp::*;", "pub use imp::hide_console;").replace(
            "#[cfg(not(windows))]\npub fn hide_console() {}\n", ""),
            "use super::*;\npub struct Console;\npub fn start() { hide_console() }\n"), SYS_PAIR),
    "M1-cfg-attr-path-module-named-use-parent-named": (
        _hidden(SYS_HIDDEN.replace("pub use imp::*;", "pub use self::imp::hide_console;").replace(
            "#[cfg(not(windows))]\npub fn hide_console() {}\n", ""),
            "use crate::sys;\npub struct Console;\npub fn start() { sys::hide_console() }\n"), SYS_PAIR),
    # M2: `pub use unix::r#hide_console;` binds hide_console (a raw identifier is the plain name)
    "M2-raw-identifier-use": (
        {"Cargo.toml": MANIFEST, LIB: "mod sys;\n",
         "src/sys/mod.rs": "#[cfg(unix)]\nmod unix;\nmod console;\n#[cfg(unix)]\npub use unix::r#hide_console;\n"
                           "pub use unix::page_size;\npub use console::Console;\n#[cfg(not(unix))]\n"
                           "pub fn hide_console() {}\n",
         "src/sys/unix.rs": SYS_SIBLING, "src/sys/console.rs": SYS_CONSOLE}, SYS_PAIR),
    "M2-raw-identifier-alias": (
        {"Cargo.toml": MANIFEST, LIB: "mod sys;\n",
         "src/sys/mod.rs": "#[cfg(unix)]\nmod unix;\nmod console;\n#[cfg(unix)]\npub use unix::hide as r#hide_console;\n"
                           "pub use unix::page_size;\npub use console::Console;\n#[cfg(not(unix))]\n"
                           "pub fn hide_console() {}\n",
         "src/sys/unix.rs": SYS_SIBLING.replace("fn hide_console", "fn hide"), "src/sys/console.rs": SYS_CONSOLE},
        SYS_PAIR),
}


# One strongly connected group: drift.rs <-> a.rs (parent and child) and a.rs <-> b.rs (siblings)
MIXED = {"Cargo.toml": MANIFEST, LIB: "pub mod drift;\n",
         DRIFT: "mod a;\nmod b;\npub use a::fa;\npub fn slope() {}\n",
         "src/drift/a.rs": "use super::slope;\nuse super::b::fb;\npub fn fa() {}\n",
         "src/drift/b.rs": "use super::a::fa;\npub fn fb() {}\n"}
