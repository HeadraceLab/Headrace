"""Resolution through the Rust module index (headrace.rust_crates.RustModuleIndex): aliases, macro_rules!
definitions, item-level macro invocations, and the resolution rules of review round 2 (split out of
tests/test_rust_crates.py, whose docstring describes the crate model)."""
import pytest

from headrace.rust_crates import parse_manifest

from test_rust_crates import _index


# ---------- Aliases, macros and item-level macro invocations ----------

ALIASES = {
    "Cargo.toml": '[workspace]\nmembers = ["grep", "printer", "app"]\n',
    "grep/Cargo.toml": ('[package]\nname = "grep"\n\n[dependencies]\ngrep-printer = { path = "../printer" }\n'
                        'serde = "1"\n'),
    "grep/src/lib.rs": ("pub extern crate grep_printer as printer;\npub extern crate serde as ser;\nmod inner;\n"
                        "pub use inner::Thing as Renamed;\npub use inner::Other;\n"),
    "grep/src/inner.rs": "pub struct Thing;\npub struct Other;\n",
    "printer/Cargo.toml": '[package]\nname = "grep-printer"\n',
    "printer/src/lib.rs": "pub struct Standard;\n",
    "app/Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\ngrep = { path = "../grep" }\n',
    "app/src/lib.rs": "use grep::printer::Standard;\nuse grep::Renamed;\n",
}


def test_an_alias_of_a_use_declares_the_alias_name(tmp_path):
    """pub use inner::Thing as Renamed; makes Renamed a name of the file, followed to the file that defines Thing; the
    original name is not brought in"""
    _, index = _index(tmp_path, ALIASES)
    assert index.targets("grep::Renamed", "app/src/lib.rs") == ["grep/src/inner.rs"]
    assert index.targets("grep::Other", "app/src/lib.rs") == ["grep/src/inner.rs"]
    assert index.targets("grep::Thing", "app/src/lib.rs") == []


def test_an_alias_of_an_extern_crate_declares_the_alias_as_that_crate(tmp_path):
    """ripgrep's pub extern crate grep_printer as printer;: grep::printer::Standard reaches the grep-printer crate;
    the alias of an external crate reaches no file and stays internal"""
    _, index = _index(tmp_path, ALIASES)
    assert index.targets("grep::printer::Standard", "app/src/lib.rs") == ["printer/src/lib.rs"]
    assert index.targets("grep::ser::Serialize", "app/src/lib.rs") == []
    assert not index.is_external("grep::ser::Serialize", "app/src/lib.rs")


MACROS = {
    "Cargo.toml": '[package]\nname = "web"\n',
    "src/lib.rs": "mod rejection;\nmod routing;\nmod plain;\nmod user;\n",
    "src/rejection.rs": ("#[macro_export]\nmacro_rules! __define_rejection { () => {} }\n"
                         "macro_rules! local_rule { () => {} }\npub(crate) use local_rule;\n"),
    "src/routing.rs": ("macro_rules! top_level_fn { ($name:ident) => { pub fn $name() {} } }\n"
                       "top_level_fn!(get);\ntop_level_fn!(post);\n"),
    "src/plain.rs": "pub fn put() {}\n",
    "src/user.rs": ("use crate::__define_rejection;\nuse crate::rejection::local_rule;\nuse crate::routing::get;\n"
                    "use crate::plain::get;\n"),
}


def test_a_macro_rules_name_is_a_name_of_its_file_and_an_exported_one_of_the_crate_root(tmp_path):
    _, index = _index(tmp_path, MACROS)
    assert index.targets("crate::rejection::local_rule", "src/user.rs") == ["src/rejection.rs"]
    assert index.targets("crate::__define_rejection", "src/user.rs") == ["src/lib.rs"]
    assert index.targets("crate::local_rule", "src/user.rs") == []
    assert index.targets("crate::rejection::top_level_fn", "src/user.rs") == []


def test_a_file_with_an_item_level_macro_invocation_may_declare_any_name(tmp_path):
    """routing.rs generates get and post through a macro: a name it neither declares nor re-exports keeps the link at
    the file, as a glob re-export does; plain.rs invokes no macro, so a name it lacks reaches no file"""
    _, index = _index(tmp_path, MACROS)
    assert index.targets("crate::routing::get", "src/user.rs") == ["src/routing.rs"]
    assert index.targets("crate::plain::get", "src/user.rs") == []
    assert not index.is_external("crate::plain::get", "src/user.rs")


def test_a_bare_first_segment_resolves_through_any_use_of_the_file_whatever_the_order(tmp_path):
    """use sys::Thing; before use crate::sys; (rustc reads the uses of a module together, in no order), and the alias
    of a later use"""
    files = {
        "Cargo.toml": '[package]\nname = "scope"\n',
        "src/lib.rs": "pub mod sys;\npub mod error;\n",
        "src/sys.rs": "pub struct Thing;\n",
        "src/error.rs": "use sys::Thing;\nuse platform::Thing as Again;\nuse crate::sys;\nuse crate::sys as platform;\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("sys::Thing", "src/error.rs") == ["src/sys.rs"]
    assert index.targets("platform::Thing", "src/error.rs") == ["src/sys.rs"]
    assert not index.is_external("platform::Thing", "src/error.rs")


def test_a_use_inside_an_inline_module_binds_its_name_in_that_module_only(tmp_path):
    """axum-extra's response/multiple.rs: use http::{header, ...}; at the top reads the http crate, while
    mod tests { use axum::http; use http::Request; } reads http through that use; a re-export of a file's inline
    module is no name of the file"""
    files = {
        "Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nhttp = "1"\n',
        "src/lib.rs": "pub mod web;\npub mod user;\n",
        "src/web.rs": "pub struct Request;\npub struct Header;\n",
        "src/user.rs": ("use http::header;\nmod tests {\n    use crate::web as http;\n    use http::Request;\n}\n"
                        "mod inner {\n    pub use crate::web::Header;\n}\n"),
        "src/other.rs": "",
    }
    _, index = _index(tmp_path, files)
    assert index.is_external("http::header", "src/user.rs")
    assert index.targets("http::Request", "src/user.rs") == ["src/web.rs"]
    assert index.targets("crate::user::Header", "src/other.rs") == []


# ---------- Review round 2: the resolution rules each pinned by a test ----------

def test_a_use_super_glob_in_an_inline_tests_module_keeps_the_file_closed(tmp_path):
    """The idiomatic #[cfg(test)] mod tests { use super::*; } brings in no name of another module (the scan records
    it as self::*), so a path naming something the file lacks reaches no file"""
    files = {
        "Cargo.toml": '[package]\nname = "closed"\n',
        "src/lib.rs": "pub mod a;\npub mod user;\n",
        "src/a.rs": "pub struct S;\n#[cfg(test)]\nmod tests {\n    use super::*;\n}\n",
        "src/user.rs": "use crate::a::{Missing, S};\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("crate::a::Missing", "src/user.rs") == []
    assert not index.is_external("crate::a::Missing", "src/user.rs")
    assert index.targets("crate::a::S", "src/user.rs") == ["src/a.rs"]


def test_a_re_export_the_index_cannot_follow_further_stays_at_the_re_exporting_file(tmp_path):
    """lib.rs re-exports crate::m::generated, which m.rs neither declares nor re-exports: the path through the crate
    root stays at the crate root, internal"""
    files = {
        "Cargo.toml": '[package]\nname = "stay"\n',
        "src/lib.rs": "pub mod m;\npub mod user;\npub use crate::m::generated;\n",
        "src/m.rs": "pub struct S;\n",
        "src/user.rs": "use crate::generated;\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("crate::generated", "src/user.rs") == ["src/lib.rs"]
    assert not index.is_external("crate::generated", "src/user.rs")


def _chain(length: int) -> dict:
    """a0.rs re-exports Z from a1.rs, a1.rs from a2.rs, and so on: length re-exports, and a<length>.rs defines Z"""
    files = {"Cargo.toml": '[package]\nname = "chain"\n',
             "src/lib.rs": "".join(f"pub mod a{i};\n" for i in range(length + 1)) + "pub mod u;\n",
             "src/u.rs": "use crate::a0::Z;\n", f"src/a{length}.rs": "pub struct Z;\n"}
    for i in range(length):
        files[f"src/a{i}.rs"] = f"pub use crate::a{i + 1}::Z;\n"
    return files


@pytest.mark.parametrize("length, expected", [(7, "src/a7.rs"), (8, "src/a8.rs"), (9, "src/a8.rs"),
                                              (10, "src/a8.rs")])
def test_re_exports_are_followed_up_to_the_hop_limit_and_the_path_then_stays_at_the_file_reached(
        tmp_path, length, expected):
    """Up to _MAX_HOPS (8) re-exports reach the defining file; a longer chain stays at the file reached after 8"""
    from headrace.rust_crates import _MAX_HOPS
    assert _MAX_HOPS == 8
    _, index = _index(tmp_path, _chain(length))
    assert index.targets("crate::a0::Z", "src/u.rs") == [expected]


def test_a_cycle_of_re_exports_ends_at_the_file_it_starts_from(tmp_path):
    files = {"Cargo.toml": '[package]\nname = "loop"\n', "src/lib.rs": "mod a;\nmod b;\npub use a::X;\n",
             "src/a.rs": "pub use crate::b::X;\n", "src/b.rs": "pub use crate::a::X;\n", "src/c.rs": ""}
    _, index = _index(tmp_path, files)
    assert index.targets("crate::X", "src/c.rs") == ["src/a.rs"]
    assert index.targets("crate::a::X", "src/c.rs") == ["src/a.rs"]
    assert index.targets("crate::b::X", "src/c.rs") == ["src/b.rs"]


def test_a_path_from_another_crate_into_a_proc_macro_crate_is_the_projects_own(tmp_path):
    """Another crate reaches the root of a proc-macro crate, also through a module the root declares, and the path is
    the project's own; within the proc-macro crate its own paths resolve as in any crate"""
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["derive", "app"]\n',
        "derive/Cargo.toml": '[package]\nname = "derive"\n\n[lib]\nproc-macro = true\n',
        "derive/src/lib.rs": "pub mod parse;\n#[proc_macro_derive(Parser)]\npub fn parser() {}\n",
        "derive/src/parse.rs": "pub enum Kind { Parser }\n",
        "app/Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nderive = { path = "../derive" }\n',
        "app/src/lib.rs": "use derive::Parser;\nuse derive::parse::Kind;\n",
    }
    _, index = _index(tmp_path, files)
    for path in ("derive::Parser", "derive::parse::Kind"):
        assert not index.is_external(path, "app/src/lib.rs"), path
        assert index.targets(path, "app/src/lib.rs") == ["derive/src/lib.rs"], path
    assert index.targets("crate::parse::Kind", "derive/src/lib.rs") == ["derive/src/parse.rs"]


def test_a_file_the_model_does_not_hold_takes_its_place_from_the_files_the_model_holds(tmp_path):
    """A file being written below src/bin/tool, where the model holds src/bin/tool/main.rs, is the module of its
    name in the tree of that binary's root"""
    files = {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": "pub mod a;\n",
        "src/a.rs": "pub struct A;\n",
        "src/bin/tool/main.rs": "mod helper;\nfn main() {}\n",
    }
    _, index = _index(tmp_path, files)
    assert index.locations("src/bin/tool/helper.rs") == [("src/bin/tool/main.rs", ("helper",))]
    assert index.locations("src/b.rs") == [("src/lib.rs", ("b",))]


def test_the_underscore_spelling_of_the_proc_macro_key_marks_a_proc_macro_crate(tmp_path):
    assert parse_manifest('[package]\nname = "d"\n[lib]\nproc_macro = true\n')["proc_macro"] is True
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["derive", "app"]\n',
        "derive/Cargo.toml": '[package]\nname = "derive"\n\n[lib]\nproc_macro = true\n',
        "derive/src/lib.rs": "#[proc_macro_derive(Parser)]\npub fn parser() {}\n",
        "app/Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nderive = { path = "../derive" }\n',
        "app/src/lib.rs": "use derive::Parser;\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("derive::Parser", "app/src/lib.rs") == ["derive/src/lib.rs"]


SCOPED = {
    "Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nhttp = "1"\n',
    "src/lib.rs": "pub mod web;\npub mod nested;\npub mod file_level;\npub mod same;\n",
    "src/web.rs": "pub struct Request;\n",
    "src/nested.rs": "mod outer {\n    use crate::web as http;\n    mod inner {\n        use http::Request;\n    }\n}\n",
    "src/file_level.rs": "use crate::web as http;\nmod tests {\n    use http::Request;\n}\n",
    "src/same.rs": "mod tests {\n    use crate::web as http;\n    use http::Request;\n}\n",
}


def test_a_use_binds_its_name_in_its_own_module_only_not_in_the_modules_inside_it(tmp_path):
    """rustc's rule: a use is an item of its own module; a module inside it sees the outer use only through a use
    super::* of its own (which the index does not model), so http in the inner module is the http crate"""
    _, index = _index(tmp_path, SCOPED)
    assert index.is_external("http::Request", "src/nested.rs")
    assert index.targets("http::Request", "src/nested.rs") == []


def test_a_file_level_use_binds_its_name_at_file_level_only_not_in_the_file_s_inline_modules(tmp_path):
    _, index = _index(tmp_path, SCOPED)
    assert index.is_external("http::Request", "src/file_level.rs")
    assert index.targets("http::Request", "src/same.rs") == ["src/web.rs"]


PRELUDE = {
    "Cargo.toml": '[package]\nname = "p3"\n\n[dependencies]\ntokio = "1"\nother = { path = "other" }\n',
    "src/lib.rs": ("extern crate tokio as tk;\nextern crate other as renamed_other;\nextern crate self as myself;\n"
                   "pub mod views;\npub struct Root;\nmod tests {\n    use tk::sync::Mutex;\n}\n"),
    "src/views/mod.rs": "extern crate tokio as tok;\npub mod w;\n",
    "src/views/w.rs": "",
    "other/Cargo.toml": '[package]\nname = "other"\n\n[dependencies]\ntokio = "1"\n',
    "other/src/lib.rs": "pub struct Std;\n",
}


def test_a_crate_root_extern_crate_alias_names_the_crate_in_every_file_of_the_crate(tmp_path):
    """The extern prelude: extern crate tokio as tk; at the crate root makes tk the tokio crate in every module of
    the crate, written bare, after a leading ::, or through the crate root (crate::tk, p3::tk); the path then reaches
    the canonical external path tokio::..."""
    _, index = _index(tmp_path, PRELUDE)
    importer = "src/views/w.rs"
    for path, canonical in (("tk::sync::Mutex", "tokio::sync::Mutex"), ("::tk::fs", "tokio::fs"),
                            ("crate::tk::net::TcpStream", "tokio::net::TcpStream"),
                            ("p3::tk::time::sleep", "tokio::time::sleep"), ("tokio::fs", "tokio::fs")):
        assert index.external_path(path, importer) == canonical, path
        assert index.targets(path, importer) == [], path
    assert index.is_external("tk::sync::Mutex", importer)
    # The crate root's own inline module sees the prelude too
    assert index.external_path("tk::sync::Mutex", "src/lib.rs", "tests") == "tokio::sync::Mutex"
    # A project path has no external path
    assert index.external_path("crate::views::w", importer) is None


def test_a_crate_root_extern_crate_alias_of_a_project_crate_or_of_self_resolves_crate_wide(tmp_path):
    _, index = _index(tmp_path, PRELUDE)
    importer = "src/views/w.rs"
    assert index.targets("renamed_other::Std", importer) == ["other/src/lib.rs"]
    assert not index.is_external("renamed_other::Std", importer)
    assert index.external_path("renamed_other::Std", importer) is None
    for path in ("myself::Root", "::myself::Root", "crate::myself::Root"):
        assert index.targets(path, importer) == ["src/lib.rs"], path
        assert not index.is_external(path, importer), path


def test_an_extern_crate_alias_outside_the_crate_root_or_in_another_crate_stays_local(tmp_path):
    _, index = _index(tmp_path, PRELUDE)
    # A non-root extern crate binds its alias in its own file only
    assert index.external_path("tok::net::TcpStream", "src/views/w.rs") == "tok::net::TcpStream"
    assert index.external_path("tok::net::TcpStream", "src/views/mod.rs") == "tokio::net::TcpStream"
    # Another crate does not see p3's extern prelude
    assert index.external_path("tk::sync::Mutex", "other/src/lib.rs") == "tk::sync::Mutex"


def test_an_extern_crate_alias_in_an_inline_module_of_the_crate_root_stays_out_of_the_extern_prelude(tmp_path):
    files = {**PRELUDE, "src/lib.rs": "mod m {\n    extern crate tokio as tk;\n}\npub mod views;\n"}
    _, index = _index(tmp_path, files)
    importer = "src/views/w.rs"
    assert index.external_path("tk::net::TcpStream", importer) == "tk::net::TcpStream"
    assert index.external_path("crate::tk::net::TcpStream", importer) is None


def test_an_extern_crate_alias_in_a_function_body_of_the_crate_root_stays_out_of_the_extern_prelude(tmp_path):
    files = {**PRELUDE, "src/lib.rs": "pub mod views;\nfn f() {\n    extern crate tokio as tk;\n}\n"}
    _, index = _index(tmp_path, files)
    assert index.external_path("tk::net::TcpStream", "src/views/w.rs") == "tk::net::TcpStream"


OCCURRENCES = {
    "Cargo.toml": '[package]\nname = "occ"\n',
    "src/lib.rs": "pub mod a;\npub mod b;\npub mod u;\n",
    "src/a/mod.rs": "pub mod deep;\n",
    "src/a/deep.rs": "pub struct Thing;\n",
    "src/b/mod.rs": "pub mod deep;\n",
    "src/b/deep.rs": "pub struct Thing;\n",
    "src/u.rs": ("use crate::a as x;\nuse x::deep::Thing;\n#[cfg(test)]\nmod tests {\n    use crate::b as x;\n"
                 "    use x::deep::Thing;\n}\n"),
}


def test_a_path_written_at_file_level_and_in_an_inline_module_resolves_per_occurrence(tmp_path):
    """The same path text, with its first segment bound differently in the two modules: each occurrence reads the
    use of its own module, and the edges hold both targets"""
    guard, index = _index(tmp_path, OCCURRENCES)
    assert index.targets("x::deep::Thing", "src/u.rs", "") == ["src/a/deep.rs"]
    assert index.targets("x::deep::Thing", "src/u.rs", "tests") == ["src/b/deep.rs"]
    edges = {target for importer, target in guard._checker.file_import_edges(guard.project_map) if importer == "src/u.rs"}
    assert edges == {"src/a/mod.rs", "src/a/deep.rs", "src/b/mod.rs", "src/b/deep.rs"}


def test_the_graph_exports_resolve_each_occurrence_in_its_own_module(tmp_path):
    from headrace.dep_graph import build_dep_graph
    from headrace.sync import DataSync
    guard, _ = _index(tmp_path, OCCURRENCES)
    expected = {"src/a/mod.rs", "src/a/deep.rs", "src/b/mod.rs", "src/b/deep.rs"}
    graph = build_dep_graph(str(tmp_path), "rust", guard.project_map, gitignore=None)
    assert {edge.target for edge in graph.edges if edge.source == "src/u.rs"} == expected
    links = DataSync(str(tmp_path))._to_graph_json(guard.project_map)["links"]
    assert {link["target"] for link in links if link["source"] == "src/u.rs" and link["relation"] == "imports"} \
        == expected


def test_a_path_from_another_crate_into_a_proc_macro_crate_stays_at_its_root_whatever_its_modules(tmp_path):
    """A proc-macro crate exports its macros only, so a path from another crate cannot reach one of its modules, even
    a private module named like a macro (axum-macros' mod debug_handler and #[proc_macro_attribute] pub fn
    debug_handler); inside the crate its modules resolve as usual"""
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["derive", "app"]\n',
        "derive/Cargo.toml": '[package]\nname = "derive"\n\n[lib]\nproc-macro = true\n',
        "derive/src/lib.rs": ("mod parse;\nmod debug_handler;\n#[proc_macro_attribute]\npub fn debug_handler() {}\n"
                              "use crate::parse::Kind;\n"),
        "derive/src/parse.rs": "pub enum Kind { Parser }\n",
        "derive/src/debug_handler.rs": "pub fn expand() {}\n",
        "app/Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nderive = { path = "../derive" }\n',
        "app/src/lib.rs": "use derive::debug_handler;\nuse derive::parse;\n",
    }
    _, index = _index(tmp_path, files)
    for path in ("derive::debug_handler", "derive::parse", "derive::parse::Kind", "::derive::debug_handler"):
        assert index.targets(path, "app/src/lib.rs") == ["derive/src/lib.rs"], path
    assert index.targets("crate::parse::Kind", "derive/src/lib.rs") == ["derive/src/parse.rs"]
