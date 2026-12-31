"""The Rust scan entries built from the symbol recognizer (headrace.rust_symbols), with and without tree-sitter
(split out of tests/test_rust_symbols.py, whose docstring describes the recognizer)."""
from pathlib import Path

import pytest

from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning

from test_rust_symbols import _write, _old_file

import _cache_tokens


# ---------- scan entries ----------

def _scan(root: Path, use_tree_sitter: bool) -> dict:
    scanner = ProjectScanner(root, "rust", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return scanner.scan()


LIB = '''//! The crate root
#![allow(dead_code)]
use std::collections::HashMap;
pub use crate::model::{User, Group as G};
extern crate serde;

pub mod model;
#[path = "os/unix_impl.rs"]
mod sys;

pub const MAX_USERS: usize = 10;
static mut COUNT: u32 = 0;

pub struct Registry { users: HashMap<u32, User> }
pub enum Kind { A, B }
pub trait Store { fn save(&self); }

impl Registry {
    pub fn new() -> Self { Registry { users: HashMap::new() } }
}

pub fn register(name: &str) -> bool { !name.is_empty() }

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn registers() { assert!(register("a")); }
}
'''


def test_scan_entry_of_a_rust_file(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "user-registry"\n', "src/lib.rs": LIB,
                             "src/model.rs": "pub struct User;\npub struct Group;\n",
                             "src/os/unix_impl.rs": "pub fn raw() {}\n"})
    for use_tree_sitter in (False, True):
        project_map = _scan(root, use_tree_sitter)
        entries = {entry["path"]: entry for entry in project_map["files"]}
        lib = entries["src/lib.rs"]
        # Tree-sitter, when installed, measures each one-line function; without it every length is 0
        measured = int(use_tree_sitter and ProjectScanner(root, "rust", gitignore=None)._use_tree_sitter)
        assert lib == {
            "path": "src/lib.rs", "language": "rust", "lines": LIB.count("\n"),
            "module": "", "crate": "user_registry",
            "functions": ["save", "new", "register", "registers"],
            "top_level_functions": ["register", "registers"],
            "classes": ["Registry", "Kind", "Store"],
            "constants": ["MAX_USERS", "COUNT"],
            "modules": [["model", "file", ""], ["sys", "file", "os/unix_impl.rs"], ["tests", "inline", ""]],
            "has_tests": True,
            "use_aliases": [["crate::model::Group", "G"]],
            "import_scopes": [[4, "tests"]],
            "extern_crates": [["serde", "serde"]],
            "top_names": [["model", "pub"], ["sys", ""], ["MAX_USERS", "pub"], ["COUNT", ""], ["Registry", "pub"],
                          ["Kind", "pub"], ["Store", "pub"], ["register", "pub"], ["tests", ""]],
            "public_imports": [1, 2], "test_imports": [4],
            "exported_functions": [["register", "", "pub"]],
            "exported_types": [["Registry", "", "pub"], ["Kind", "", "pub"], ["Store", "", "pub"]],
            "generated": False,
            "function_lines": {"save": measured, "new": measured, "register": measured, "registers": measured},
            "nested_functions": {}, "own_function_lines": {},
        }
        # The use paths only: the mod declarations build the module tree (modules, see test_rust_crates.py) and are
        # no imports
        assert project_map["imports"]["src/lib.rs"] == [
            "std::collections::HashMap", "crate::model::User", "crate::model::Group", "serde", "self::*"]
        assert entries["src/model.rs"]["module"] == "model" and entries["src/model.rs"]["has_tests"] is False
        # #[path] names a file inside the project: that file is the module sys
        assert entries["src/os/unix_impl.rs"]["module"] == "sys"
        assert entries["src/os/unix_impl.rs"]["crate"] == "user_registry"


def test_a_path_attribute_outside_the_project_is_ignored(tmp_path):
    root = _write(tmp_path / "p", {"Cargo.toml": '[package]\nname = "p"\n',
                                   "src/lib.rs": '#[path = "../../elsewhere.rs"]\nmod far;\n#[path = "a/b.rs"]\nmod near;\n',
                                   "src/a/b.rs": ""})
    entries = {e["path"]: e for e in _scan(root, False)["files"]}
    assert entries["src/a/b.rs"]["module"] == "near"


def test_other_languages_record_no_rust_fields(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "a.py": "def f():\n    return 1\n",
                             "src/lib.rs": "pub fn f() {}\n"})
    for entry in _scan(root, False)["files"]:
        if entry["path"] == "a.py":
            for key in ("module", "crate", "constants", "modules", "has_tests"):
                assert key not in entry, key


def test_a_manifest_rename_reaches_the_cached_entries(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "before"\n'})
    _old_file(root / "src" / "lib.rs", "pub fn f() {}\n")
    assert ProjectScanning(root, "rust", gitignore=None).project_map["files"][0]["crate"] == "before"
    (root / "Cargo.toml").write_text('[package]\nname = "after"\n', encoding="utf-8")
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["crate"] == "after"


def test_scan_caches_keep_the_rust_fields(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    _old_file(root / "src" / "a" / "mod.rs", "#[cfg(test)]\nmod tests { #[test] fn t() {} }\nconst LIMIT: u8 = 1;\nmod child;\n")
    for _ in range(2):
        for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
            entry = project_map["files"][0]
            assert entry["module"] == "a" and entry["crate"] == "p" and entry["has_tests"] is True
            assert entry["constants"] == ["LIMIT"]
            assert entry["modules"] == [["tests", "inline", ""], ["child", "file", ""]]


def test_entries_of_the_earlier_rust_extraction_are_parsed_again(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    _old_file(root / "src" / "lib.rs", "use std::io::Read;\npub fn f() {}\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("module", "crate", "constants", "modules", "has_tests", "generated"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["has_tests"] is False and entry["constants"] == [] and entry["generated"] is False
        assert project_map["imports"]["src/lib.rs"] == ["std::io::Read"]


def test_a_parse_error_resets_the_rust_fields(tmp_path, monkeypatch):
    # The failure comes after the Rust fields are filled (is_generated_rust runs last), so the reset must clear them
    # The fixture fills every Rust field: an alias, a gated mod declaration, an exported macro_rules! macro, an
    # item-level macro invocation, a use inside an inline module and an extern crate statement
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n',
                             "src/lib.rs": "const LIMIT: u8 = 1;\nmod child;\n#[test]\nfn t() {}\npub fn f() {}\n"
                                           "pub struct S;\nuse std::io as stdio;\n#[cfg(unix)]\nmod sys;\n"
                                           "#[macro_export]\nmacro_rules! m { () => {} }\nm! {}\n"
                                           "mod inner { use std::fmt; }\nextern crate serde;\n"})
    fields = ("constants", "modules", "has_tests", "generated", "exported_functions", "exported_types",
              "gated_modules", "use_aliases", "import_scopes", "macros", "item_macros", "extern_crates")
    filled = ProjectScanner(root, "rust", gitignore=None).parse_path("src/lib.rs")
    assert not filled.parse_error
    for field in fields:
        # generated is False for a hand-written file: filled, but not true
        assert getattr(filled, field) is not None and (field == "generated" or getattr(filled, field)), field

    def broken(*args, **kwargs):
        raise ValueError("boom")

    monkeypatch.setattr("headrace.scan_entries.rust.is_generated_rust", broken)
    info = ProjectScanner(root, "rust", gitignore=None).parse_path("src/lib.rs")
    assert info.parse_error
    assert tuple(getattr(info, field) for field in fields) == (None,) * len(fields)
    entry = info.to_entry()
    assert entry.get("parse_error")
    for key in fields:
        assert key not in entry, key


def test_the_scanner_parser_keeps_double_colons(tmp_path):
    functions, classes, imports = ProjectScanner(tmp_path, "rust", gitignore=None)._parse_rust(
        "use std::io::{self, Read};\npub struct S;\nfn f() {}\n")
    assert (functions, classes, imports) == (["f"], ["S"], ["std::io", "std::io::Read"])
