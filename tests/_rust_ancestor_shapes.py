"""The shapes of tests/test_rust_ancestor_names.py (treatment T3 of design G-tests): the 48 shapes of the design study
with the result the simulation gave for them (OWN), the cases rule E1 moves against main (MOVED), and the names of the
shapes that stay cycles (DRAFTS, SHADOW_PREMISE). Moved here unchanged from that test file."""

CRATE = '[package]\nname = "c"\nversion = "0.1.0"\n'

# name -> (files, the file cycles E1 reports on both detection paths); a Cargo.toml is added where a case has none
OWN = {
    # #1 the 'no glob of another file' condition, dropped for a top-level name (real; everyday: a no-op fallback
    # beside a platform glob; on unix console.rs takes unix.rs's hide_console through the glob and unix.rs uses
    # console.rs)
    'cfg_fallback_glob': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod console;\n#[cfg(unix)]\npub use unix::*;\npub use console::Console;\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #2 a named use that binds the name (real; everyday; on unix as above)
    'cfg_fallback_named': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod console;\n#[cfg(unix)]\npub use unix::hide_console;\npub use console::Console;\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #3 a module declared twice with #[path]: the index holds one file (real; everyday platform idiom; on windows
    # console.rs takes windows.rs's hide_console)
    'twin_path_modules': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\n#[path = "unix.rs"]\nmod imp;\n#[cfg(windows)]\n#[path = "windows.rs"]\nmod imp;\nmod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'pub fn page_size() -> usize { 4096 }\n',
        'src/sys/windows.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #4 a module the index has no file for, globbed by the parent (real; everyday platform idiom; on windows as
    # above. MAIN REPORTS NOTHING HERE)
    'cfg_attr_path_module': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg_attr(unix, path = "unix.rs")]\n#[cfg_attr(windows, path = "windows.rs")]\nmod imp;\nmod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'pub fn page_size() -> usize { 4096 }\n',
        'src/sys/windows.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #5 a globbed module whose file varies by cfg_attr(path) with a default file: the scan records nothing of it
    # (real; unusual spelling of the platform idiom; on windows)
    'cfg_attr_path_default_file': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg_attr(windows, path = "windows.rs")]\nmod imp;\nmod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n',
        'src/sys/imp.rs': 'pub fn page_size() -> usize { 4096 }\n',
        'src/sys/windows.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #6 the same below a sys.rs (real; unusual; on windows)
    'cfg_attr_path_default_file_2018': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys.rs': '#[cfg_attr(windows, path = "sys/windows.rs")]\nmod imp;\nmod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n',
        'src/sys/imp.rs': 'pub fn page_size() -> usize { 4096 }\n',
        'src/sys/windows.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys.rs', 'src/sys/console.rs']]),
    # #7 the same, the other file outside the declaring file's directory (real; nobody writes it; on windows (a
    # guard limited to the declaring file's directory hides it))
    'cfg_attr_path_elsewhere': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg_attr(windows, path = "../win/imp.rs")]\nmod imp;\nmod console;\npub use imp::*;\npub use console::Console;\n#[cfg(not(windows))]\npub fn hide_console() {}\n',
        'src/sys/imp.rs': 'pub fn page_size() -> usize { 4096 }\n',
        'src/win/imp.rs': 'use crate::sys::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #8 a globbed child that globs its parent back (own; unusual)
    'glob_back_to_parent': ({
        'src/lib.rs': 'mod t;\nmod other;\n',
        'src/t/mod.rs': 'mod child;\nmod prelude;\npub use prelude::*;\nuse child::C;\npub struct Own;\npub fn f(_: C) {}\n',
        'src/t/prelude.rs': 'pub use super::*;\n',
        'src/other.rs': 'pub struct X;\n',
        'src/t/child.rs': 'use super::Own;\npub struct C;\npub fn g(_: Own) {}\n',
    }, [['src/t/mod.rs', 'src/t/prelude.rs']]),
    # #9 a named use written with a raw identifier (r#name) binds the name (real; nobody writes it; on unix. MAIN
    # REPORTS NOTHING HERE (its check compares r#name with name))
    'cfg_fallback_raw_ident_use': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod console;\n#[cfg(unix)]\npub use unix::r#hide_console;\npub use unix::page_size;\npub use console::Console;\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #10 a globbed module that invokes an item macro (real; plausible: a macro that declares the type by name
    # (define_handle!(Handle)) beside a fallback; on unix)
    'cfg_fallback_macro_twin': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': '#[cfg(unix)]\nmod unix;\nmod child;\n#[cfg(unix)]\npub use unix::*;\npub use child::Thing;\n#[cfg(not(unix))]\npub struct Handle;\n',
        'src/sys/unix.rs': 'use super::child::Thing;\ndefine_handle!(Handle);\npub fn open(_: Thing) {}\n',
        'src/sys/child.rs': 'use super::Handle;\npub struct Thing;\npub fn close(_: Handle) {}\n',
    }, [['src/sys/child.rs', 'src/sys/mod.rs']]),
    # #11 an item macro in the parent whose braces the scan reads (real; everyday (cfg_if); on unix)
    'cfg_fallback_in_cfg_if': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod console;\npub use console::Console;\ncfg_if::cfg_if! {\n    if #[cfg(unix)] {\n        mod unix;\n        pub use unix::*;\n    } else {\n        pub fn hide_console() {}\n    }\n}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #12 two namespaces: a function of the parent and a module of the same name through its glob (real; plausible
    # (tokio::time::timeout is both); b.rs uses module a::parse through the root)
    'fn_and_module': ({
        'src/lib.rs': 'mod a;\nmod b;\npub use a::*;\npub fn parse() {}\n',
        'src/a.rs': 'pub mod parse;\npub use parse::Thing;\n',
        'src/a/parse.rs': 'use crate::b::B;\npub struct Thing;\npub fn run(_: B) {}\n',
        'src/b.rs': 'use crate::parse;\npub struct B;\npub fn go() -> parse::Thing { parse::Thing }\n',
    }, [['src/a.rs', 'src/a/parse.rs', 'src/b.rs', 'src/lib.rs']]),
    # #13 a named use of another crate binds the name in the macro namespace (own; everyday (thiserror::Error
    # beside enum Error))
    'type_and_external_derive': ({
        'Cargo.toml': '[package]\nname = "c"\nversion = "0.1.0"\n[dependencies]\nthiserror = "1"\n',
        'src/lib.rs': 'mod client;\nuse thiserror::Error;\npub use client::Client;\n#[derive(Debug, Error)]\npub enum Error { Io }\n',
        'src/client.rs': 'use crate::Error;\npub struct Client;\npub fn run() -> Result<Client, Error> { Ok(Client) }\n',
    }, []),
    # #14 two namespaces: the parent's enum, a sibling's tuple struct constructor through the glob (real; nobody
    # writes it)
    'enum_and_tuple_struct': ({
        'src/lib.rs': 'mod m;\nmod child;\npub use m::*;\npub use child::C;\npub enum Token { A }\n',
        'src/m.rs': 'use crate::child::C;\npub struct Token(pub u8);\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::Token;\npub struct C;\npub fn g() { let _ = Token(1); }\n',
    }, [['src/child.rs', 'src/lib.rs']]),
    # #15 two namespaces: the parent's function, a sibling's macro through the glob (real; plausible (the
    # pub(crate) use macro idiom))
    'fn_and_macro_through_glob': ({
        'src/lib.rs': 'mod macros;\nmod util;\npub use macros::*;\npub fn trace() {}\n',
        'src/macros.rs': 'use crate::util::Thing;\nmacro_rules! trace { () => {}; }\npub(crate) use trace;\npub fn helper(_: Thing) {}\n',
        'src/util.rs': 'use crate::trace;\npub struct Thing;\npub fn f() { trace!(); }\n',
    }, [['src/lib.rs', 'src/macros.rs', 'src/util.rs']]),
    # #16 the 'no item macro' condition, dropped for a top-level name: the macro expands to pub use a::parse;
    # (real; nobody writes it (an opaque macro that imports a name the file also declares))
    'macro_imports_other_namespace': ({
        'src/lib.rs': 'mod a;\nmod b;\npub use a::Other;\nreexport_modules!(a::parse);\npub fn parse() {}\n',
        'src/a.rs': 'pub mod parse;\npub use parse::Thing;\npub struct Other;\n',
        'src/a/parse.rs': 'use crate::b::B;\npub struct Thing;\npub fn run(_: B) {}\n',
        'src/b.rs': 'use crate::parse;\npub struct B;\npub fn go() -> parse::Thing { parse::Thing }\n',
    }, [['src/a.rs', 'src/a/parse.rs', 'src/b.rs', 'src/lib.rs']]),
    # #17 a name the scan reads inside a macro's braces that is no top-level item (a mocked method) (real; unusual
    # (mockall in a facade))
    'macro_body_name_glob_seen': ({
        'src/lib.rs': 'mod consts;\nmod user;\npub use consts::*;\nmock! {\n    pub Limits {\n        fn cap() -> u32;\n    }\n}\n',
        'src/consts.rs': 'use crate::user::User;\npub fn cap() -> u32 { 5 }\npub fn check(_: &User) {}\n',
        'src/user.rs': 'use crate::cap;\npub struct User;\npub fn top() -> u32 { cap() }\n',
    }, [['src/consts.rs', 'src/user.rs', 'src/lib.rs']]),
    # #18 the same, the sibling's item declared by a macro (real; nobody writes it)
    'macro_body_name_supplier_unseen': ({
        'src/lib.rs': 'mod consts;\nmod user;\npub use consts::*;\nmock! {\n    pub Limits {\n        fn cap() -> u32;\n    }\n}\n',
        'src/consts.rs': 'use crate::user::User;\nmake_fn!(cap);\npub fn check(_: &User) {}\n',
        'src/user.rs': 'use crate::cap;\npub struct User;\npub fn top() -> u32 { cap() }\n',
    }, [['src/consts.rs', 'src/user.rs', 'src/lib.rs']]),
    # #19 an item macro in the parent, the name declared beside it (own; everyday (tokio's cfg_rt! blocks))
    'own_item_beside_brace_macro': ({
        'src/lib.rs': 'mod rt;\n',
        'src/rt/mod.rs': 'cfg_rt! {\n    mod worker;\n    pub use worker::Worker;\n}\npub struct Handle;\n',
        'src/rt/worker.rs': 'use super::Handle;\npub struct Worker;\npub fn spawn(_: Handle) {}\n',
    }, [['src/rt/mod.rs', 'src/rt/worker.rs']]),
    # #20 a cfg wrapper macro written with parentheses: the scan does not read the use inside (real; unusual
    # spelling of an everyday pattern; on unix)
    'paren_macro_use_unseen': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod unix;\nmod console;\npub use unix::page_size;\ncfg_unix!(pub use unix::hide_console;);\npub use console::Console;\n#[cfg(not(unix))]\npub fn hide_console() {}\n',
        'src/sys/unix.rs': 'use super::console::Console;\npub fn page_size() -> usize { 4096 }\npub fn hide_console() { let _ = Console; }\n',
        'src/sys/console.rs': 'use super::hide_console;\npub struct Console;\npub fn start() { hide_console() }\n',
    }, [['src/sys/console.rs', 'src/sys/mod.rs']]),
    # #21 the parent globs its child, the child uses the parent's trait (own; everyday (clap_complete env/shells))
    'glob_of_child_parent_trait': ({
        'src/lib.rs': 'mod env;\n',
        'src/env/mod.rs': 'mod shells;\npub use shells::*;\npub trait EnvCompleter {}\n',
        'src/env/shells.rs': 'use super::EnvCompleter;\npub struct Bash;\nimpl EnvCompleter for Bash {}\n',
    }, []),
    # #22 an associated const of the parent, the name brought by its glob of ITS parent's private import (real;
    # unusual)
    'glob_of_ancestor_private_use': ({
        'src/lib.rs': 'mod consts;\npub mod p;\n',
        'src/consts.rs': 'use crate::p::q::f::F;\npub const MAX: u32 = 5;\npub fn check(_: F) {}\n',
        'src/p.rs': 'pub mod q;\nuse crate::consts::MAX;\npub fn top() -> u32 { MAX }\n',
        'src/p/q.rs': 'use super::*;\npub mod f;\npub struct Own;\nimpl Own { pub const MAX: u32 = 1; }\n',
        'src/p/q/f.rs': 'use super::MAX;\npub struct F;\npub fn cap() -> u32 { MAX }\n',
    }, [['src/consts.rs', 'src/p/q/f.rs', 'src/p/q.rs', 'src/p.rs']]),
    # #23 the same with a cfg-gated top-level const (real; unusual)
    'glob_of_ancestor_private_use_cfg': ({
        'src/lib.rs': 'mod consts;\npub mod p;\n',
        'src/consts.rs': 'use crate::p::q::f::F;\npub const MAX: u32 = 5;\npub fn check(_: F) {}\n',
        'src/p.rs': 'pub mod q;\nuse crate::consts::MAX;\npub fn top() -> u32 { MAX }\n',
        'src/p/q.rs': 'use super::*;\npub mod f;\n#[cfg(feature = "small")]\npub const MAX: u32 = 1;\n',
        'src/p/q/f.rs': 'use super::MAX;\npub struct F;\npub fn cap() -> u32 { MAX }\n',
    }, [['src/consts.rs', 'src/p/q/f.rs', 'src/p/q.rs', 'src/p.rs']]),
    # #24 a private glob inside a globbed module passes nothing on (own; everyday)
    'glob_private_glob_not_passed_on': ({
        'src/lib.rs': 'mod t;\nmod other;\n',
        'src/t/mod.rs': 'mod m;\nmod child;\npub use m::*;\nuse child::C;\npub struct Own;\npub fn f(_: C) {}\n',
        'src/t/m.rs': 'use crate::other::*;\npub struct M;\n',
        'src/other.rs': 'pub struct Own;\n',
        'src/t/child.rs': 'use super::Own;\npub struct C;\npub fn g(_: Own) {}\n',
    }, []),
    # #25 a glob of an enum's variants (the scan records no variants) (real; unusual; without the feature)
    'glob_of_sibling_enum_variants': ({
        'src/lib.rs': 'mod kinds;\nmod child;\npub use kinds::Kind::*;\npub use child::C;\n#[cfg(feature = "plain")]\npub struct Red;\n',
        'src/kinds.rs': 'use crate::child::C;\npub enum Kind { Red, Blue }\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::Red;\npub struct C;\n',
    }, [['src/child.rs', 'src/lib.rs']]),
    # #26 a glob of an inline module of another file (real; unusual; with feature x)
    'glob_of_inline_prelude_elsewhere': ({
        'src/lib.rs': 'mod t;\nmod other;\nmod third;\n',
        'src/t/mod.rs': 'mod child;\npub use crate::other::prelude::*;\npub use child::C;\n#[cfg(not(feature = "x"))]\npub struct Thing;\n',
        'src/other.rs': 'pub mod prelude {\n    pub use crate::third::Thing;\n}\n',
        'src/third.rs': 'use crate::t::C;\npub struct Thing;\npub fn f(_: C) {}\n',
        'src/t/child.rs': 'use super::Thing;\npub struct C;\n',
    }, [['src/other.rs', 'src/third.rs', 'src/t/child.rs', 'src/t/mod.rs']]),
    # #27 a glob whose first segment the index takes for a crate (an enum brought by a glob) (real; unusual;
    # without the feature)
    'glob_first_segment_unknown': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use a::*;\npub use Kind::*;\npub use child::C;\n#[cfg(feature = "plain")]\npub struct Red;\n',
        'src/a.rs': 'use crate::child::C;\npub enum Kind { Red, Blue }\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::Red;\npub struct C;\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #28 a name in an extern block of the globbed module (not in top_names) (real; plausible (an FFI function
    # with a fallback); on unix)
    'glob_extern_block_fn': ({
        'src/lib.rs': 'mod ffi;\nmod child;\npub use ffi::*;\npub use child::C;\n#[cfg(not(unix))]\npub fn getpid() -> i32 { 0 }\n',
        'src/ffi.rs': 'use crate::child::C;\nextern "C" {\n    pub fn getpid() -> i32;\n}\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::getpid;\npub struct C;\n',
    }, [['src/child.rs', 'src/lib.rs']]),
    # #29 a pub use ... as name in the globbed module (real; plausible; on unix)
    'glob_pub_use_alias': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod m;\nmod child;\npub use m::*;\npub use child::C;\n#[cfg(not(unix))]\npub fn hide() {}\n',
        'src/sys/m.rs': 'mod imp;\npub use imp::real_hide as hide;\n',
        'src/sys/m/imp.rs': 'use crate::sys::C;\npub fn real_hide() {}\npub fn f(_: C) {}\n',
        'src/sys/child.rs': 'use super::hide;\npub struct C;\n',
    }, [['src/sys/child.rs', 'src/sys/mod.rs']]),
    # #30 a nested pub glob (real; plausible; on unix)
    'glob_nested_two_levels': ({
        'src/lib.rs': 'mod sys;\n',
        'src/sys/mod.rs': 'mod m;\nmod child;\npub use m::*;\npub use child::C;\n#[cfg(not(unix))]\npub fn hide() {}\n',
        'src/sys/m.rs': 'mod n;\npub use n::*;\n',
        'src/sys/m/n.rs': 'use crate::sys::C;\npub fn hide() {}\npub fn f(_: C) {}\n',
        'src/sys/child.rs': 'use super::hide;\npub struct C;\n',
    }, [['src/sys/child.rs', 'src/sys/mod.rs']]),
    # #31 a private glob of the parent's parent, visible to the parent (real; unusual; without feature x)
    'glob_of_ancestor_private_glob': ({
        'src/lib.rs': 'mod n;\npub mod p;\n',
        'src/n.rs': 'use crate::p::q::c::C;\npub fn hide() {}\npub fn f(_: C) {}\n',
        'src/p.rs': 'pub mod q;\nuse crate::n::*;\npub fn top() { hide() }\n',
        'src/p/q.rs': 'use super::*;\npub mod c;\n#[cfg(feature = "x")]\npub fn hide() {}\n',
        'src/p/q/c.rs': 'use super::hide;\npub struct C;\n',
    }, [['src/n.rs', 'src/p/q/c.rs', 'src/p/q.rs', 'src/p.rs']]),
    # #32 a named use whose first segment the index takes for a crate (real; unusual; without the feature)
    'named_use_first_segment_unknown': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use a::*;\nuse Kind::Red;\npub use child::C;\n#[cfg(feature = "plain")]\npub struct Red;\n',
        'src/a.rs': 'use crate::child::C;\npub enum Kind { Red, Blue }\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::Red;\npub struct C;\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #33 a use inside an inline module binds nothing at the file's top level (own; everyday (tauri lib.rs
    # Runtime))
    'inline_test_use_of_own_name': ({
        'src/lib.rs': 'mod child;\nuse child::C;\npub trait Runtime {}\npub fn f(_: C) {}\n#[cfg(test)]\nmod tests {\n    use super::Runtime;\n}\n',
        'src/child.rs': 'use crate::Runtime;\npub struct C;\nimpl Runtime for C {}\n',
    }, []),
    # #34 a re-export inside an inline module, globbed to the top level (real; unusual; without feature x)
    'inline_reexport_globbed_to_top': ({
        'src/lib.rs': 'mod a;\nmod child;\nmod inner {\n    pub use crate::a::A;\n}\npub use inner::*;\npub use child::C;\n#[cfg(feature = "x")]\npub struct A;\n',
        'src/a.rs': 'use crate::child::C;\npub struct A;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::A;\npub struct C;\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #35 a path through an inline module to its own item (own; everyday (sealed traits; axum-extra))
    'inline_path_own': ({
        'src/lib.rs': 'mod routing;\n',
        'src/routing/mod.rs': 'mod typed;\npub use typed::TypedPath;\nmod sealed {\n    pub trait Sealed {}\n}\n',
        'src/routing/typed.rs': 'use super::sealed::Sealed;\npub struct TypedPath;\nimpl Sealed for TypedPath {}\n',
    }, [['src/routing/mod.rs', 'src/routing/typed.rs']]),
    # #36 a path through an inline module to a re-export (prelude) (real; everyday (preludes))
    'inline_path_reexport': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use child::C;\npub mod prelude {\n    pub use crate::a::A;\n}\n',
        'src/a.rs': 'use crate::child::C;\npub struct A;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::prelude::A;\npub struct C;\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #37 an inline module that re-exports the file's top level with a glob (real; unusual)
    'inline_path_pub_glob_of_parent': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use child::C;\nuse a::A;\npub fn top(_: A) {}\npub mod facade {\n    pub use super::*;\n}\n',
        'src/a.rs': 'use crate::child::C;\npub struct A;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::facade::A;\npub struct C;\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #38 an inline module imported by name that re-exports a sibling (real; plausible)
    'inline_module_named': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use child::C;\nmod private {\n    pub use crate::a::A;\n}\n',
        'src/a.rs': 'use crate::child::C;\npub struct A;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::private;\npub struct C;\npub fn g(_: private::A) {}\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #39 an inline module imported by name that holds own items (own; everyday (axum-core extract::private))
    'inline_module_named_own': ({
        'src/lib.rs': 'mod extract;\n',
        'src/extract/mod.rs': 'mod option;\npub use option::Optional;\nmod private {\n    pub enum ViaParts {}\n}\npub trait FromRequest<M = private::ViaParts> {}\n',
        'src/extract/option.rs': 'use super::{private, FromRequest};\npub struct Optional;\nimpl FromRequest<private::ViaParts> for Optional {}\n',
    }, [['src/extract/mod.rs', 'src/extract/option.rs']]),
    # #40 kind (b): a private use inside an inline module of the parent is invisible to the child (own; everyday)
    'kind_b_private_use_in_inline': ({
        'src/lib.rs': 'mod t;\nmod other;\n',
        'src/t/mod.rs': 'mod child;\nuse child::C;\npub struct Own;\npub fn f(_: C) {}\nmod helpers {\n    use crate::other::Helper;\n    pub fn h() -> Helper { Helper }\n}\n',
        'src/other.rs': 'pub struct Helper;\n',
        'src/t/child.rs': 'use super::*;\npub struct C;\npub fn g(_: Own) {}\n',
    }, [['src/t/child.rs', 'src/t/mod.rs']]),
    # #41 kind (b): a pub use inside an inline module is visible (real; everyday (preludes))
    'kind_b_pub_use_in_inline': ({
        'src/lib.rs': 'mod a;\nmod child;\npub use child::C;\npub mod prelude {\n    pub use crate::a::A;\n}\n',
        'src/a.rs': 'use crate::child::C;\npub struct A;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::*;\npub struct C;\npub fn g(_: prelude::A) {}\n',
    }, [['src/a.rs', 'src/child.rs', 'src/lib.rs']]),
    # #42 one edge carries a test path and an own name (own; everyday (nushell plugins))
    'mixed_test_path_and_own_name': ({
        'src/lib.rs': 'mod cmd;\npub use cmd::Cmd;\npub struct Plugin;\n#[cfg(test)]\npub mod test {\n    pub fn helper() {}\n}\n',
        'src/cmd.rs': 'use crate::Plugin;\npub struct Cmd;\npub fn run(_: Plugin) {}\n#[cfg(test)]\nmod tests {\n    use crate::test::helper;\n    #[test]\n    fn t() { helper() }\n}\n',
    }, []),
    # #43 the only uncertain path is test code (test; everyday)
    'mixed_test_glob_of_parent': ({
        'src/lib.rs': 'mod cmd;\nmod sib;\npub use cmd::Cmd;\npub use sib::Sib;\npub struct Plugin;\n',
        'src/sib.rs': 'use crate::cmd::Cmd;\npub struct Sib;\npub fn f(_: Cmd) {}\n',
        'src/cmd.rs': 'use crate::Plugin;\npub struct Cmd;\n#[cfg(test)]\nmod tests {\n    use crate::*;\n}\n',
    }, []),
    # #44 cfg(any(test, feature)) is production code (real; everyday; with feature x util may take Sib through the
    # glob)
    'mixed_cfg_any_test_is_production': ({
        'Cargo.toml': '[package]\nname = "c"\nversion = "0.1.0"\n[features]\nx = []\n',
        'src/lib.rs': 'mod cmd;\nmod sib;\npub use cmd::Cmd;\npub use sib::Sib;\npub struct Plugin;\n',
        'src/sib.rs': 'use crate::cmd::Cmd;\npub struct Sib;\npub fn f(_: Cmd) {}\n',
        'src/cmd.rs': 'use crate::Plugin;\npub struct Cmd;\n#[cfg(any(test, feature = "x"))]\nmod util {\n    use crate::*;\n}\n',
    }, [['src/cmd.rs', 'src/lib.rs']]),
    # #45 a path through the root's glob, the root invokes an item macro (review-rust-A's L1) (real; nobody writes
    # it (the macro re-exports x::N over the glob's N))
    'facade_macro_shadows_glob': ({
        'src/lib.rs': 'mod p;\nmod x;\npub use p::*;\nreexport!(x, N);\n',
        'src/p.rs': 'pub mod child;\nuse crate::x::helper;\npub struct N;\npub fn top() { helper() }\n',
        'src/p/child.rs': 'use crate::N;\npub struct C;\n',
        'src/x.rs': 'use crate::p::child::C;\npub struct N;\npub fn helper() {}\npub fn f(_: C) {}\n',
    }, [['src/p.rs', 'src/x.rs', 'src/p/child.rs']]),
    # #46 a path through the root's glob, another globbed module declares the twin by macro (real; unusual; on
    # unix)
    'facade_other_glob_macro_twin': ({
        'src/lib.rs': 'mod p;\nmod x;\npub use p::*;\npub use x::*;\n',
        'src/p.rs': 'pub mod child;\nuse crate::x::helper;\n#[cfg(not(unix))]\npub struct N;\npub fn top() { helper() }\n',
        'src/p/child.rs': 'use crate::N;\npub struct C;\n',
        'src/x.rs': 'use crate::p::child::C;\ndefine!(N);\npub fn helper() {}\npub fn f(_: C) {}\n',
    }, [['src/p.rs', 'src/x.rs', 'src/p/child.rs']]),
    # #47 a path through the root's glob to the parent's own name (own; everyday (nushell strings))
    'facade_glob_clean': ({
        'src/lib.rs': 'mod strings;\nmod other;\npub use strings::*;\n',
        'src/strings/mod.rs': 'mod split;\nuse crate::other::X;\npub use split::Split;\npub fn flags(_: X) {}\n',
        'src/strings/split.rs': 'use crate::flags;\npub struct Split;\n',
        'src/other.rs': 'pub struct X;\n',
    }, []),
    # #48 pub(crate) use of the parent's own macro_rules (own; everyday; every rule keeps the edge (given up))
    'own_macro_path_idiom': ({
        'src/lib.rs': 'mod child;\nuse child::C;\nmacro_rules! helper { () => {}; }\npub(crate) use helper;\npub fn f(_: C) {}\n',
        'src/child.rs': 'use crate::helper;\npub struct C;\npub fn g() { helper!(); }\n',
    }, [['src/child.rs', 'src/lib.rs']]),
}

# The shapes E1 moves against main, and why only the parent's own items (or test code) close each loop
MOVED = {
    # A use of a path outside the project (thiserror is a dependency of the package) brings no project name; the
    # child's Error is the parent's enum (or the derive macro of that crate)
    "type_and_external_derive": [],
    # The parent globs its child; a glob brings only what the globbed module declares or passes on, and the child
    # neither declares nor passes on the parent's trait: the name can only be the parent's own
    "glob_of_child_parent_trait": [],
    # A glob imports only the names visible from the importing module: a private glob inside the globbed module
    # passes nothing on to the parent
    "glob_private_glob_not_passed_on": [],
    # A use binds in the module it is written in: a use inside the parent's inline module binds nothing at its top
    # level
    "inline_test_use_of_own_name": [],
    # One path is test code (skipped by the ancestor rule, as the Rust wave rules for edges of test code), the
    # other names the parent's own item
    "mixed_test_path_and_own_name": [],
    # The only path that is no certain name of the parent is test code
    "mixed_test_glob_of_parent": [],
    # The path reaches the parent through the crate root's glob: the root invokes no item macro and no other module
    # its globs reach can bring the name
    "facade_glob_clean": [],
    # A child that globs the parent back: the chain of globs comes back to the parent, which brings nothing new; the
    # group splits and the sibling loop through the prelude is reported
    "glob_back_to_parent": [["src/t/mod.rs", "src/t/prelude.rs"]],
}

# The four shapes on which the designer's own drafts of E1 fell: twin modules, cfg_attr(path) modules, a facade with
# an item macro, raw names. Each holds a real cycle in some build configuration and stays reported
DRAFTS = ["twin_path_modules", "cfg_attr_path_module", "cfg_attr_path_default_file", "cfg_attr_path_default_file_2018",
          "cfg_attr_path_elsewhere", "facade_macro_shadows_glob", "facade_other_glob_macro_twin",
          "cfg_fallback_raw_ident_use"]
# The 22 shapes that refute "an explicit item shadows a glob" (it shadows only where it is compiled, and a use
# imports every namespace): each stays a cycle
SHADOW_PREMISE = ["cfg_fallback_glob", "twin_path_modules", "cfg_attr_path_default_file",
                  "cfg_attr_path_default_file_2018", "cfg_attr_path_elsewhere", "cfg_fallback_macro_twin",
                  "cfg_fallback_in_cfg_if", "fn_and_module", "enum_and_tuple_struct", "fn_and_macro_through_glob",
                  "macro_imports_other_namespace", "macro_body_name_glob_seen", "macro_body_name_supplier_unseen",
                  "paren_macro_use_unseen", "glob_of_ancestor_private_use_cfg", "glob_of_sibling_enum_variants",
                  "glob_of_inline_prelude_elsewhere", "glob_first_segment_unknown", "glob_extern_block_fn",
                  "glob_pub_use_alias", "glob_nested_two_levels", "glob_of_ancestor_private_glob"]
