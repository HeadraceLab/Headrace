"""The scan data of a Rust file that the glob, test-code and member rules read (ruling R2 of the Rust wave): the names
the file binds at its top level with their visibility (top_names; never the items of inline modules, impl and trait
blocks or function bodies), which of its use paths are pub (public_imports) and which are test code (test_imports:
under #[cfg(test)], or inside a function that carries a test attribute); entries cached without them are parsed again."""
import os
import time
from pathlib import Path

import pytest

from headrace.rust_symbols import rust_symbols
from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning

import _cache_tokens

MANIFEST = '[package]\nname = "p"\n'


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _old_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


TESTS = """use crate::a::A;
#[cfg(test)]
use crate::b::B;
#[cfg(test)]
mod tests {
    use crate::c::C;
}
#[test]
fn checks() {
    use crate::d::D;
    {
        use crate::e::E;
    }
    fn helper() { use crate::f::F; }
}
#[tokio::test]
async fn runs() { use crate::g::G; }
fn plain() { use crate::h::H; }
"""


def test_the_walker_marks_the_uses_that_only_test_code_compiles():
    flags = {item.path.split("::")[1]: item.test for item in rust_symbols(TESTS).imports}
    assert flags == {"a": False, "b": True, "c": True, "d": True, "e": True, "f": True, "g": True, "h": False}


def test_a_file_under_cfg_test_has_only_test_uses():
    assert [item.test for item in rust_symbols("#![cfg(test)]\nuse crate::a::A;\n").imports] == [True]


NAMES = """pub mod model;
mod sys;
pub(crate) use crate::model::User;
use crate::model::Group as G;
pub use crate::model::*;
pub const MAX: usize = 10;
static mut COUNT: u32 = 0;
pub struct Registry;
pub(crate) enum Kind { A }
pub trait Store { type Item; fn save(&self); }
impl Registry { pub const LIMIT: u8 = 1; pub fn new() -> Self { Registry } }
pub fn register() { struct Local; fn inner() {} }
fn private() {}
#[cfg(unix)]
pub fn twin() {}
#[cfg(windows)]
pub fn twin() {}
mod inline {
    pub struct Hidden;
    pub fn hidden() {}
}
#[cfg(test)]
mod tests {
    use super::*;
}
"""


def test_the_scan_entry_records_the_top_level_names_the_pub_uses_and_the_test_uses(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": MANIFEST, "src/lib.rs": NAMES, "src/model.rs": "pub struct User;\n"})
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map,
                        ProjectScanning(root, "rust", gitignore=None).scan_parallel(),
                        ProjectScanning(root, "rust", gitignore=None).project_map):
        lib = {entry["path"]: entry for entry in project_map["files"]}["src/lib.rs"]
        assert lib["top_names"] == [["model", "pub"], ["sys", ""], ["MAX", "pub"], ["COUNT", ""],
                                    ["Registry", "pub"], ["Kind", "pub(crate)"], ["Store", "pub"],
                                    ["register", "pub"], ["private", ""], ["twin", "pub"], ["inline", ""],
                                    ["tests", ""]]
        assert project_map["imports"]["src/lib.rs"] == ["crate::model::User", "crate::model::Group",
                                                        "crate::model::*", "self::*"]
        assert lib["public_imports"] == [0, 2]
        assert lib["test_imports"] == [3]


def test_a_file_without_names_records_an_empty_list_and_no_index_lists(tmp_path):
    """top_names is recorded for every Rust file (an empty list too: the readers tell a file of this scan from an
    entry of an earlier one); the index lists only when they hold an index"""
    root = _write(tmp_path, {"Cargo.toml": MANIFEST, "src/lib.rs": "use std::io;\n"})
    lib = ProjectScanner(root, "rust", gitignore=None).scan()["files"][0]
    assert lib["top_names"] == []
    assert "public_imports" not in lib and "test_imports" not in lib


def test_other_languages_record_none_of_the_fields(tmp_path):
    root = _write(tmp_path, {"a.py": "import os\n"})
    entry = ProjectScanner(root, "python", gitignore=None).scan()["files"][0]
    for key in ("top_names", "public_imports", "test_imports"):
        assert key not in entry, key


def test_an_entry_cached_by_an_earlier_program_is_parsed_again(tmp_path):
    """A cache an earlier program wrote (entries without the fields) is built again, not read as entries without names"""
    root = _write(tmp_path, {"Cargo.toml": MANIFEST})
    _old_file(root / "src" / "lib.rs", "pub fn f() {}\n#[cfg(test)]\nuse std::io;\npub use std::fmt;\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("top_names", "public_imports", "test_imports"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map,
                        ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["top_names"] == [["f", "pub"]]
        assert entry["test_imports"] == [0] and entry["public_imports"] == [1]


STRICT = """#[cfg(any(test, feature = "test-util"))]
use crate::a::A;
#[cfg(any(test, unix))]
use crate::b::B;
#[cfg(not(test))]
use crate::c::C;
#[cfg_attr(test, allow(unused))]
use crate::d::D;
#[cfg(all(test, unix))]
use crate::e::E;
#[cfg(any(test, feature = "x"))]
pub mod util {
    use crate::f::F;
}
#[cfg(all(test, feature = "x"))]
mod checks {
    use crate::g::G;
    #[cfg(any(test, unix))]
    use crate::h::H;
}
"""


def test_a_use_is_test_code_only_when_its_condition_requires_test():
    """Review lens A, W1: the strict reading of the module gates (cfg_requires_test): any(test, ...), not(test) and
    cfg_attr do not make test code, all(test, ...) does, and so does an enclosing module whose condition requires test"""
    flags = {item.path.split("::")[1]: item.test for item in rust_symbols(STRICT).imports}
    assert flags == {"a": False, "b": False, "c": False, "d": False, "e": True, "f": False, "g": True, "h": True}


def test_a_file_under_an_any_test_condition_has_no_test_uses():
    assert [item.test for item in rust_symbols("#![cfg(any(test, unix))]\nuse crate::a::A;\n").imports] == [False]


def test_a_use_deep_inside_a_cfg_test_module_is_test_code():
    code = ("#[cfg(test)]\nmod tests {\n    mod inner {\n        fn helper() {\n            use crate::a::A;\n        }\n"
            "    }\n    impl S {\n        use crate::b::B;\n    }\n}\n")
    assert [item.test for item in rust_symbols(code).imports] == [True, True]
