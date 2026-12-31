"""Resolution through the Rust module index (headrace.rust_crates.RustModuleIndex): use paths resolved to the
file of the longest module prefix, and the name after the prefix declared, re-exported or unresolved (split out of
tests/test_rust_crates.py, whose docstring describes the crate model)."""
from headrace.rust_crates import empty_crate_model, parse_manifest
from headrace.rust_crates import RustModuleIndex
from headrace.sync import ImportResolver, ResolutionContext

from test_rust_crates import PACKAGE, _index


# ---------- Resolution (RustModuleIndex) ----------

def test_crate_paths_resolve_to_the_file_of_the_longest_module_prefix(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("crate::b::X", "src/a.rs") == ["src/b.rs"]
    assert index.targets("crate::b", "src/a.rs") == ["src/b.rs"]
    assert index.targets("crate::b::X::new", "src/a.rs") == ["src/b.rs"]
    assert index.targets("crate::a::nested::*", "src/b.rs") == ["src/a/nested.rs"]
    assert index.targets("crate::Root", "src/a.rs") == ["src/lib.rs"]
    assert index.targets("crate::quiet", "src/a.rs") == ["src/quiet.rs"]


def test_self_and_super_resolve_relative_to_the_importer_s_module(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("super::a::Y", "src/b.rs") == ["src/a.rs"]
    assert index.targets("super::b", "src/a.rs") == ["src/b.rs"]
    assert index.targets("super::super::b::X", "src/a/nested.rs") == ["src/b.rs"]
    assert index.targets("self::nested", "src/a.rs") == ["src/a/nested.rs"]
    assert index.targets("super::*", "src/b/tests.rs") == ["src/b.rs"]
    # A path into the importer's own inline modules reaches the importer itself: no target
    assert index.targets("self::inner::Y", "src/a.rs") == []


def test_internal_paths_that_resolve_to_nothing_are_not_external(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("super::super::super::x::Gone", "src/a/nested.rs") == []
    assert not index.is_external("super::super::super::x::Gone", "src/a/nested.rs")
    for path in ("crate::b::X", "self::nested", "super::a::Y", "self::Y"):
        assert not index.is_external(path, "src/a.rs"), path


def test_a_child_module_named_first_resolves_as_a_self_path(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("a::Y", "src/lib.rs") == ["src/a.rs"]
    assert not index.is_external("a::Y", "src/lib.rs")


def test_a_binary_names_its_package_s_library_and_its_own_modules(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("my_app::a::Y", "src/main.rs") == ["src/a.rs"]
    assert index.targets("crate::cli::Opts", "src/main.rs") == ["src/cli.rs"]
    # crate:: in a binary is the binary's own root
    assert index.targets("crate::Thing", "src/main.rs") == []
    assert not index.is_external("my_app::a::Y", "src/main.rs")


def test_external_paths_reach_no_file(tmp_path):
    _, index = _index(tmp_path)
    for path in ("tokio::net::TcpStream", "std::fmt", "core::mem", "alloc::vec::Vec", "::serde::Serialize",
                 "regex", "unknown_crate::x"):
        assert index.targets(path, "src/a.rs") == [], path
        assert index.is_external(path, "src/a.rs"), path


def test_a_name_the_importer_declares_itself_is_not_external(tmp_path):
    files = {**PACKAGE, "src/a.rs": "pub enum Mode { On, Off }\nuse Mode::*;\n"}
    _, index = _index(tmp_path, files)
    assert index.targets("Mode::*", "src/a.rs") == [] and not index.is_external("Mode::*", "src/a.rs")


def test_a_file_not_yet_in_the_model_is_placed_by_the_file_layout(tmp_path):
    _, index = _index(tmp_path)
    assert index.targets("crate::b::X", "src/new.rs") == ["src/b.rs"]
    assert index.targets("super::a::Y", "src/new.rs") == ["src/a.rs"]
    assert index.targets("self::nested", "src/a/new.rs") == []
    assert index.targets("super::nested", "src/a/new.rs") == ["src/a/nested.rs"]
    assert index.is_external("tokio::net", "src/new.rs") and not index.is_external("crate::x", "src/new.rs")


WORKSPACE_IMPORTS = {
    "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
    "crates/core-types/Cargo.toml": '[package]\nname = "core-types"\n\n[dev-dependencies]\nweb-api = "0.1"\n',
    "crates/core-types/src/lib.rs": "pub mod model;\nuse web_api::Handler;\npub struct Thing;\n",
    "crates/core-types/src/model.rs": "pub struct User;\n",
    "crates/web-api/Cargo.toml": '[package]\nname = "web-api"\n\n[dependencies]\ncore-types = { path = "../core-types" }\n',
    "crates/web-api/src/lib.rs": "use core_types::model::User;\nuse ::core_types::Thing;\npub struct Handler;\n",
}


def test_workspace_members_name_each_other_s_crates(tmp_path):
    _, index = _index(tmp_path, WORKSPACE_IMPORTS)
    assert index.targets("core_types::model::User", "crates/web-api/src/lib.rs") == ["crates/core-types/src/model.rs"]
    assert index.targets("::core_types::Thing", "crates/web-api/src/lib.rs") == ["crates/core-types/src/lib.rs"]
    assert index.targets("web_api::Handler", "crates/core-types/src/lib.rs") == ["crates/web-api/src/lib.rs"]
    assert not index.is_external("web_api::Handler", "crates/core-types/src/lib.rs")


def test_the_import_resolver_resolves_rust_imports_through_the_context(tmp_path):
    guard, _ = _index(tmp_path)
    resolver = ImportResolver([entry["path"] for entry in guard.project_map["files"]],
                              context=ResolutionContext.from_project_map(guard.project_map, guard.project_path))
    assert resolver.resolve_targets("src/a.rs", "crate::b::X") == ["src/b.rs"]
    assert resolver.resolve("src/a.rs", "crate::b::X") == "src/b.rs"
    assert resolver.resolve("src/a.rs", "tokio::net::TcpStream") == "tokio::net::TcpStream"


def test_an_empty_context_holds_an_empty_module_index():
    context = ResolutionContext()
    assert isinstance(context.rust_crates, RustModuleIndex)
    assert context.rust_crates.targets("crate::a", "src/lib.rs") == []
    assert context.rust_crates.model == empty_crate_model()


def test_the_context_of_scan_results_without_a_crate_model_reads_the_manifests(tmp_path):
    guard, _ = _index(tmp_path, WORKSPACE_IMPORTS)
    without = {key: value for key, value in guard.project_map.items() if key != "rust_crates"}
    index = ResolutionContext.from_project_map(without, guard.project_path).rust_crates
    assert index.targets("core_types::model::User", "crates/web-api/src/lib.rs") == ["crates/core-types/src/model.rs"]
    # Without the root, only the file layout: no package names a crate
    index = ResolutionContext.from_project_map(without).rust_crates
    assert index.targets("core_types::model::User", "crates/web-api/src/lib.rs") == []


def test_mod_declarations_build_the_module_tree_and_are_no_imports(tmp_path):
    """A mod name; declaration is no dependency edge (design section 5): the imports are the use paths, and the module
    tree the declarations build still resolves a path to the declared module"""
    guard, index = _index(tmp_path)
    imports = guard.project_map["imports"]
    assert imports["src/lib.rs"] == ["a::Y"]
    assert imports["src/b.rs"] == ["super::a::Y"]
    assert index.targets("self::tests", "src/b.rs") == ["src/b/tests.rs"]
    # The scan entry keeps the use paths only
    entry = next(entry for entry in guard.project_map["files"] if entry["path"] == "src/lib.rs")
    assert entry.get("imports", ["a::Y"]) == ["a::Y"]


def test_a_path_dependency_outside_a_workspace_names_that_package_s_library(tmp_path):
    files = {
        "app/Cargo.toml": ('[package]\nname = "app"\n\n[dependencies]\nlib-x = { path = "../lib-x" }\n'
                           'engine = { path = "../lib-x", package = "lib-x" }\n'),
        "app/src/main.rs": "use lib_x::parse;\nuse engine::parse;\n",
        "lib-x/Cargo.toml": '[package]\nname = "lib-x"\n',
        "lib-x/src/lib.rs": "pub fn parse() {}\nuse app::Thing;\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("lib_x::parse", "app/src/main.rs") == ["lib-x/src/lib.rs"]
    assert index.targets("engine::parse", "app/src/main.rs") == ["lib-x/src/lib.rs"]
    # Not a dependency the other way, and no workspace joins them: app is no crate of lib-x
    assert index.is_external("app::Thing", "lib-x/src/lib.rs")


# ---------- The name after the module prefix: declared, re-exported, or unresolved ----------

def test_a_path_that_names_nothing_in_the_file_of_its_module_prefix_links_to_no_file(tmp_path):
    """The longest module prefix that is a file is followed by a name: when that file neither declares nor
    re-exports it (and has no glob re-export), the path is unresolved: internal, no file"""
    _, index = _index(tmp_path)
    assert index.targets("crate::Root", "src/a.rs") == ["src/lib.rs"]
    for importer, path in (("src/a.rs", "crate::missing::X"), ("src/a.rs", "crate::b::Missing"),
                           ("src/a/nested.rs", "super::nothing::Q"), ("src/b.rs", "crate::nothing_here")):
        assert index.targets(path, importer) == [], path
        assert not index.is_external(path, importer), path
    # A module the file declares (a mod declaration or an inline module) is a name of that file too
    assert index.targets("crate::a::inner::Y", "src/b.rs") == ["src/a.rs"]


FACADE = {
    "Cargo.toml": '[package]\nname = "facade"\n\n[dependencies]\nserde = "1"\n',
    "src/lib.rs": ("pub mod builder;\nmod api;\npub use api::Thing;\npub use serde::Serialize;\n"
                   "pub use builder::*;\n"),
    "src/builder/mod.rs": "mod action;\nmod range;\npub use action::ArgAction;\npub use range::ValueRange;\n",
    "src/builder/action.rs": "use crate::builder::ValueRange;\npub enum ArgAction { Set }\n",
    "src/builder/range.rs": "pub struct ValueRange;\n",
    "src/api/mod.rs": "mod inner;\npub use inner::Thing;\n",
    "src/api/inner.rs": "pub struct Thing;\nimpl Thing { pub fn new() -> Self { Thing } }\n",
    "src/user.rs": "",
}


def test_a_re_exported_name_links_to_the_file_that_defines_it(tmp_path):
    _, index = _index(tmp_path, FACADE)
    assert index.targets("crate::builder::ValueRange", "src/builder/action.rs") == ["src/builder/range.rs"]
    assert index.targets("crate::builder::ArgAction::Set", "src/user.rs") == ["src/builder/action.rs"]
    # Two hops: lib.rs re-exports api::Thing, which api/mod.rs re-exports from inner.rs
    assert index.targets("crate::Thing::new", "src/user.rs") == ["src/api/inner.rs"]
    assert index.targets("facade::Thing", "src/builder/range.rs") == ["src/api/inner.rs"]


def test_a_glob_re_export_links_through_the_glob_to_the_file_that_defines_the_name(tmp_path):
    """Until the Rust wave the path stayed at lib.rs, which holds the glob; ruling R3 (row F24) follows the glob to
    builder/mod.rs, which binds ArgAction by pub use, and on to the file that defines it"""
    _, index = _index(tmp_path, FACADE)
    assert index.targets("crate::ArgAction", "src/user.rs") == ["src/builder/action.rs"]


def test_a_re_export_of_an_item_of_another_crate_links_to_no_file(tmp_path):
    _, index = _index(tmp_path, FACADE)
    assert index.targets("crate::Serialize", "src/user.rs") == []
    assert not index.is_external("crate::Serialize", "src/user.rs")


def test_a_path_into_the_root_of_a_proc_macro_crate_stays_at_the_root(tmp_path):
    """A proc-macro crate exports its macros only and declares them through attributes (#[proc_macro_derive(Parser)]),
    which the recognizer does not read as names: a path into its root stays at the root, whatever the root imports"""
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["derive", "app"]\n',
        "derive/Cargo.toml": '[package]\nname = "derive"\n\n[lib]\nproc-macro = true\n',
        "derive/src/lib.rs": "mod parse;\nuse parse::Kind::Parser;\n#[proc_macro_derive(Parser)]\npub fn parser() {}\n",
        "derive/src/parse.rs": "pub enum Kind { Parser }\n",
        "app/Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nderive = { path = "../derive" }\n',
        "app/src/lib.rs": "use derive::Parser;\nuse crate::Missing;\n",
    }
    guard, index = _index(tmp_path, files)
    assert parse_manifest(files["derive/Cargo.toml"])["proc_macro"] is True
    assert parse_manifest(files["app/Cargo.toml"])["proc_macro"] is False
    assert index.targets("derive::Parser", "app/src/lib.rs") == ["derive/src/lib.rs"]
    assert index.targets("crate::Missing", "app/src/lib.rs") == []


def test_a_first_segment_an_earlier_use_brings_into_scope_resolves_through_that_use(tmp_path):
    """Uniform paths: use crate::sys; use sys::Thing; reads sys as the path the earlier use names, so the path is the
    project's own (or external when that use is)"""
    files = {
        "Cargo.toml": '[package]\nname = "scope"\n',
        "src/lib.rs": "pub mod sys;\npub mod error;\n",
        "src/sys.rs": "pub struct Thing;\n",
        "src/error/mod.rs": ("mod format;\npub use format::KindFormatter;\npub use KindFormatter as DefaultFormatter;\n"
                             "use crate::sys;\nuse sys::Thing;\nuse std::process;\nuse process::Command;\n"),
        "src/error/format.rs": "pub struct KindFormatter;\n",
    }
    _, index = _index(tmp_path, files)
    assert index.targets("sys::Thing", "src/error/mod.rs") == ["src/sys.rs"]
    assert index.targets("KindFormatter", "src/error/mod.rs") == ["src/error/format.rs"]
    for path in ("sys::Thing", "KindFormatter"):
        assert not index.is_external(path, "src/error/mod.rs"), path
    assert index.is_external("process::Command", "src/error/mod.rs")
    assert index.targets("process::Command", "src/error/mod.rs") == []
