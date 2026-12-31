"""Rust paths around inline modules (row F26): a bare path written inside an inline module that names a module
declared inside that inline module, and a self::/super:: path of a file whose module sits below an inline module,
link to the file they name."""
from pathlib import Path

from headrace import Headrace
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


def _edges(guard) -> set:
    return set(guard._checker.file_import_edges(guard.project_map))


def test_a_bare_path_inside_an_inline_module_names_a_child_of_that_module(tmp_path):
    """tokio io/mod.rs: pub mod bsd { mod poll_aio; pub use poll_aio::{Aio, ...}; }: poll_aio is bsd's child"""
    guard, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": "mod a {\n    mod b;\n    pub use b::f;\n}\n",
                                     "src/a/b.rs": "pub fn f() {}\n"})
    assert index.targets("b::f", "src/lib.rs", "a") == ["src/a/b.rs"]
    assert ("src/lib.rs", "src/a/b.rs") in _edges(guard)


def test_the_child_of_an_inline_module_is_looked_up_in_that_module_only(tmp_path):
    """The same bare path at file level names no child of the inline module (rustc: b is a's child, not the
    file's); the path at file level stays as before"""
    guard, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": "mod a {\n    mod b;\n}\nuse b::f;\n",
                                     "src/a/b.rs": "pub fn f() {}\n"})
    assert index.targets("b::f", "src/lib.rs", "") == []
    assert ("src/lib.rs", "src/a/b.rs") not in _edges(guard)


def test_a_super_path_of_a_file_below_an_inline_module_names_the_file_that_holds_the_inline_module(tmp_path):
    """helix tests/test/*.rs: use super::*; below mod test { ... } of tests/integration.rs"""
    guard, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": "mod drift;\n",
                                     "src/drift.rs": "mod a {\n    pub mod b;\n    pub fn g() {}\n}\n",
                                     "src/drift/a/b.rs": "use super::g;\npub fn h() { g() }\n"})
    assert index.targets("super::g", "src/drift/a/b.rs") == ["src/drift.rs"]
    assert ("src/drift/a/b.rs", "src/drift.rs") in _edges(guard)


def test_a_super_path_below_an_inline_module_stays_at_the_file_that_holds_it_even_for_a_re_export(tmp_path):
    """The known limit: the inline module's own re-export is not followed (the scan keeps no names per inline
    module); the path settles on the file that holds the inline module"""
    guard, index = _guard(tmp_path, {"Cargo.toml": LIB, "src/lib.rs": "mod drift;\nmod other;\n",
                                     "src/other.rs": "pub fn g() {}\n",
                                     "src/drift.rs": "mod a {\n    pub mod b;\n    pub use crate::other::g;\n}\n",
                                     "src/drift/a/b.rs": "use super::g;\n"})
    assert index.targets("super::g", "src/drift/a/b.rs") == ["src/drift.rs"]
