"""The Rust symbol recognizer (headrace.rust_symbols) and the scan entries built from it.

One regex recognizer on the masked source serves the scan and the single-file checks, with or without tree-sitter:
functions at every level with the line of fn and the block that holds them (module level, impl, trait impl, trait,
another function, an extern block), types (struct, enum, union, trait, type aliases), constants (const and static),
imports (use paths with groups expanded, aliases recorded beside the original path, globs kept, :: kept; extern crate), module declarations
(mod name; and inline mod name { ... }), tests (#[test] functions, #[cfg(test)] modules), the lints #[allow(...)]
names on each item, its enclosing items and the file (#![allow(...)]), and the generated-file markers. Scan entries
also record the file's module path from its crate root and the crate (the package name of its nearest Cargo.toml).
"""
import ast
import os
import time
from pathlib import Path

import pytest

from headrace import rust_symbols as rs
from headrace.rust_symbols import rust_symbols
from _timing import fastest as _best


def line_of(text: str, needle: str) -> int:
    index = text.index(needle)
    return text.count("\n", 0, index) + 1


def names(records):
    return [record.name for record in records]


# The modules of the Rust recognizer: rust_symbols and the modules split out of it
RECOGNIZER_MODULES = tuple(f"rust_{name}.py" for name in ("symbols", "syntax", "cfg", "attributes", "walk", "lints"))


def test_module_imports_only_the_masking():
    """The recognizer imports only the masking from the package (checkers.base asks it whether a file is generated),
    besides the modules split out of rust_symbols, and budgets (the budget of a use tree's expansion: repair line R-E;
    CONTRIBUTING says so); rust_lints, which reads the crate's files, reads them through the one reader of repository
    files (line R-C; CONTRIBUTING says so), a leaf of log and safe_io, and decodes them through
    source_decoding, the one place source bytes become text (line R-F), and judges a path written in Cargo.toml or a
    #[path] through project_paths.join_written, the one judge of a written path (K2 line 3)"""
    family = {name[:-3] for name in RECOGNIZER_MODULES}
    for name in RECOGNIZER_MODULES:
        tree = ast.parse((Path(rs.__file__).parent / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                assert node.module in ("source_masking", "budgets") or node.module in family or \
                    (name, node.module) in (("rust_lints.py", "repository_files"), ("rust_lints.py", "source_decoding"),
                            ("rust_lints.py", "project_paths")), \
                    (name, ast.dump(node))
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("headrace"), (name, ast.dump(node))


# ---------- functions ----------

FUNCTIONS = '''//! Crate docs mention fn doc_only() {}
use std::fmt;

pub fn free() {}
pub(crate) async fn crate_async() {}
pub(super) const unsafe fn modifiers<T: Into<u8>>(x: T) -> [u8; 4] { [0; 4] }
extern "C" fn callback(x: i32) -> i32 { x }
pub unsafe extern "system" fn system_call() {}
fn r#match() {}

/// fn in_doc() {}
fn outer() {
    fn inner() {}
    let s = "fn in_string() {}";
    let f = |x: u8| { x };
}

impl Widget {
    pub fn new() -> Self { Widget }
    fn helper(&self) {}
}

impl<'a, T> fmt::Display for Wrapper<'a, T> where T: fmt::Debug {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { Ok(()) }
}

pub trait Shape {
    fn area(&self) -> f64;
    fn describe(&self) -> String { String::new() }
}

extern "C" {
    fn abs(x: i32) -> i32;
}

mod inner_mod {
    pub fn in_mod() {}
}

fn returns_impl() -> impl Iterator<Item = u8> { std::iter::empty() }
fn after_impl_return() {}
'''


def test_functions_at_every_level_in_source_order():
    symbols = rust_symbols(FUNCTIONS)
    assert names(symbols.functions) == [
        "free", "crate_async", "modifiers", "callback", "system_call", "match", "outer", "inner", "new", "helper",
        "fmt", "area", "describe", "abs", "in_mod", "returns_impl", "after_impl_return"]


def test_function_lines_are_the_line_of_fn():
    symbols = rust_symbols(FUNCTIONS)
    by_name = {f.name: f for f in symbols.functions}
    assert by_name["free"].line == line_of(FUNCTIONS, "pub fn free")
    assert by_name["inner"].line == line_of(FUNCTIONS, "fn inner")
    code = "#[inline]\n#[cfg(feature = \"x\")]\npub\nasync\nfn split() {}\n"
    assert [(f.name, f.line) for f in rust_symbols(code).functions] == [("split", 5)]
    # The line is the line of the name, where the tree-sitter record of the function is keyed
    assert [(f.name, f.line) for f in rust_symbols("pub fn\nsplit() {}\n").functions] == [("split", 2)]


def test_function_containers():
    by_name = {f.name: f for f in rust_symbols(FUNCTIONS).functions}
    assert by_name["free"].container == "" and by_name["free"].top_level
    assert by_name["in_mod"].container == "" and by_name["in_mod"].top_level and by_name["in_mod"].scope == ("inner_mod",)
    assert by_name["inner"].container == "fn" and by_name["inner"].owner == "outer" and not by_name["inner"].top_level
    assert by_name["new"].container == "impl" and by_name["new"].owner == "Widget"
    assert by_name["fmt"].container == "trait_impl" and by_name["fmt"].owner == "Wrapper"
    assert by_name["area"].container == "trait" and by_name["area"].owner == "Shape"
    assert by_name["abs"].container == "extern"
    assert by_name["returns_impl"].top_level and by_name["after_impl_return"].top_level


def test_function_visibility_and_modifiers():
    by_name = {f.name: f for f in rust_symbols(FUNCTIONS).functions}
    assert by_name["free"].visibility == "pub"
    assert by_name["crate_async"].visibility == "pub(crate)" and by_name["crate_async"].modifiers == ("async",)
    assert by_name["modifiers"].visibility == "pub(super)" and by_name["modifiers"].modifiers == ("const", "unsafe")
    assert by_name["callback"].visibility == "" and by_name["callback"].modifiers == ("extern",)
    assert by_name["system_call"].modifiers == ("unsafe", "extern")


def test_top_level_functions_are_the_free_functions():
    symbols = rust_symbols(FUNCTIONS)
    assert [f.name for f in symbols.functions if f.top_level] == [
        "free", "crate_async", "modifiers", "callback", "system_call", "match", "outer", "in_mod", "returns_impl",
        "after_impl_return"]


# ---------- types and constants ----------

TYPES = '''pub struct Unit;
pub struct Tuple(pub [u8; 3], u16);
struct Named<T> where T: Clone { field: T, other: [u8; 2] }
pub(crate) enum Mode { A = 1, B { x: u8 }, C(u8) }
union Bits { i: u32, f: f32 }
pub trait Service: Send + Sync { type Output; const LIMIT: usize; fn call(&self); }
pub type Result<T> = std::result::Result<T, Error>;
unsafe trait Marker {}
pub const MAX_SIZE: usize = 10;
pub static GLOBAL: &str = "struct Fake";
static mut COUNTER: u32 = 0;
const _: () = ();
const LOOKUP: [u8; 2] = [1, 2];
impl Iterator for Counter { type Item = u32; fn next(&mut self) -> Option<u32> { None } }
impl Counter { pub const STEP: u32 = 1; }
fn body() { struct Local; const LOCAL_MAX: u8 = 1; }
let union = 1;
'''


def test_types_of_every_kind():
    symbols = rust_symbols(TYPES)
    assert [(t.name, t.kind) for t in symbols.types] == [
        ("Unit", "struct"), ("Tuple", "struct"), ("Named", "struct"), ("Mode", "enum"), ("Bits", "union"),
        ("Service", "trait"), ("Output", "type"), ("Result", "type"), ("Marker", "trait"), ("Item", "type"),
        ("Local", "struct")]
    by_name = {t.name: t for t in symbols.types}
    assert by_name["Output"].container == "trait" and by_name["Item"].container == "trait_impl"
    assert by_name["Result"].container == "" and by_name["Mode"].visibility == "pub(crate)"
    assert by_name["Local"].container == "fn"
    assert by_name["Named"].line == 3


def test_constants_and_statics():
    symbols = rust_symbols(TYPES)
    assert [(c.name, c.kind) for c in symbols.constants] == [
        ("LIMIT", "const"), ("MAX_SIZE", "const"), ("GLOBAL", "static"), ("COUNTER", "static"), ("LOOKUP", "const"),
        ("STEP", "const"), ("LOCAL_MAX", "const")]
    by_name = {c.name: c for c in symbols.constants}
    assert by_name["STEP"].container == "impl" and by_name["LIMIT"].container == "trait"
    assert by_name["COUNTER"].line == line_of(TYPES, "static mut COUNTER")


def test_lazy_static_refs_are_constants():
    code = "lazy_static! {\n    static ref CONFIG: Config = Config::new();\n}\n"
    assert [(c.name, c.kind) for c in rust_symbols(code).constants] == [("CONFIG", "static")]


def test_closures_in_initializers_declare_nothing():
    code = "static HANDLER: Lazy<F> = Lazy::new(|| { fn hidden() {} 1 });\nfn real() {}\n"
    assert names(rust_symbols(code).functions) == ["real"]


def test_macro_rules_bodies_declare_nothing():
    code = "macro_rules! make {\n    ($n:ident) => { fn $n() {} struct Fake; };\n}\nfn real() {}\n"
    symbols = rust_symbols(code)
    assert names(symbols.functions) == ["real"] and symbols.types == []


# ---------- imports ----------

@pytest.mark.parametrize("statement, paths", [
    ("use std::collections::HashMap;", ["std::collections::HashMap"]),
    ("use std::io::{self, Read, Write as W};", ["std::io", "std::io::Read", "std::io::Write"]),
    ("use crate::a::{b::{c, d}, e};", ["crate::a::b::c", "crate::a::b::d", "crate::a::e"]),
    ("use super::*;", ["super::*"]),
    ("use self::inner::Thing as Other;", ["self::inner::Thing"]),
    ("pub use crate::model::{User, Group};", ["crate::model::User", "crate::model::Group"]),
    ("pub(crate) use foo::bar;", ["foo::bar"]),
    ("use ::std::fmt;", ["::std::fmt"]),
    ("use {alpha, beta::gamma};", ["alpha", "beta::gamma"]),
    ("use serde::{Deserialize, Serialize, de::{self, Visitor}};",
     ["serde::Deserialize", "serde::Serialize", "serde::de", "serde::de::Visitor"]),
    ("use std :: io :: Read ;", ["std::io::Read"]),
    ("use a::b as _;", ["a::b"]),
    ("extern crate alloc;", ["alloc"]),
    ("extern crate serde_json as json;", ["serde_json"]),
])
def test_use_paths(statement, paths):
    assert [i.path for i in rust_symbols(statement + "\n").imports] == paths


def test_imports_record_line_and_visibility():
    code = "use a::b;\n\npub use c::{d,\n    e};\n"
    imports = rust_symbols(code).imports
    assert [(i.path, i.line, i.public) for i in imports] == [("a::b", 1, False), ("c::d", 3, True), ("c::e", 3, True)]


def test_imports_inside_inline_modules_are_relative_to_the_file_module():
    code = ("use super::top;\nmod tests {\n    use super::*;\n    use self::helpers::h;\n    use super::super::up;\n"
            "    mod deep {\n        use super::x;\n    }\n}\n")
    imports = rust_symbols(code).imports
    assert [i.path for i in imports] == ["super::top", "self::*", "self::tests::helpers::h", "super::up",
                                         "self::tests::x"]
    assert [i.written for i in imports] == ["super::top", "super::*", "self::helpers::h", "super::super::up",
                                            "super::x"]
    assert imports[1].scope == ("tests",)


def test_commented_and_quoted_imports_are_not_imports():
    code = '// use fake::a;\n/* use fake::b; */\nlet s = "use fake::c;";\nuse real::d;\n'
    assert [i.path for i in rust_symbols(code).imports] == ["real::d"]


def test_uses_inside_functions_are_imports():
    code = "fn f() {\n    use std::io::Write;\n}\n"
    assert [i.path for i in rust_symbols(code).imports] == ["std::io::Write"]


# ---------- modules ----------

def test_module_declarations():
    code = ('mod config;\npub mod api;\n#[cfg(test)]\nmod tests;\n#[path = "platform/unix.rs"]\nmod sys;\n'
            "pub(crate) mod inline {\n    mod nested_file;\n    mod nested_inline { }\n}\n")
    modules = rust_symbols(code).modules
    assert [(m.name, m.inline) for m in modules] == [
        ("config", False), ("api", False), ("tests", False), ("sys", False), ("inline", True),
        ("inline::nested_file", False), ("inline::nested_inline", True)]
    by_name = {m.name: m for m in modules}
    assert by_name["sys"].path == "platform/unix.rs" and by_name["config"].path == ""
    assert by_name["tests"].cfg_test and not by_name["config"].cfg_test
    assert by_name["api"].visibility == "pub" and by_name["inline"].visibility == "pub(crate)"
    assert by_name["config"].line == 1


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


# ---------- linear time ----------


def _repeat(unit, size, head="", tail=""):
    return head + unit * max(1, (size - len(head) - len(tail)) // len(unit)) + tail


LARGE = {
    "functions": lambda n: _repeat("pub fn f() {}\n", n),
    "open-functions": lambda n: _repeat("fn ", n),
    "open-function-headers": lambda n: _repeat("fn f(", n),
    "nested-blocks": lambda n: _repeat("fn f() { ", n),
    "open-braces": lambda n: _repeat("{", n),
    "close-braces": lambda n: _repeat("}", n),
    "semicolons": lambda n: _repeat(";", n),
    "impls": lambda n: _repeat("impl<T> A for B<T> { fn f() {} }\n", n),
    "open-impls": lambda n: _repeat("impl<", n),
    "impl-generics": lambda n: _repeat("impl <a<b<c ", n),
    "uses": lambda n: _repeat("use a::{b, c::{d, e}};\n", n),
    "open-use-groups": lambda n: _repeat("use a::{", n),
    "nested-use-groups": lambda n: _repeat("{", n, "use a::", ";"),
    "attributes": lambda n: _repeat("#[allow(non_snake_case)] ", n, "", "fn F() {}"),
    "open-attributes": lambda n: _repeat("#[", n),
    "inner-attributes": lambda n: _repeat("#![allow(x)]\n", n),
    "visibility": lambda n: _repeat("pub(crate) ", n),
    "open-visibility": lambda n: _repeat("pub(", n),
    "modifiers": lambda n: _repeat("unsafe ", n),
    "extern-abis": lambda n: _repeat('extern "C" ', n),
    "modules": lambda n: _repeat("mod a { ", n),
    "statics": lambda n: _repeat("static ref ", n),
    "constants": lambda n: _repeat("const A: u8 = 1;\n", n),
    "open-constants": lambda n: _repeat("const ", n),
    "macro-rules": lambda n: _repeat("macro_rules! ", n),
    "parentheses": lambda n: _repeat("(", n, "fn f() { ", ""),
    "test-modules": lambda n: _repeat("#[cfg(test)] mod t { #[test] fn t() {} }\n", n),
    "item-macros": lambda n: _repeat("a::b! { }\n", n),
    "macro-paths": lambda n: _repeat("a::", n, "", "b"),
    "aliases": lambda n: _repeat("use a::b as c;\n", n),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_recognizer_is_linear(kind):
    """Four times the input takes at most eight times as long (a quadratic recognizer takes sixteen), the fastest of
    five runs each, with the baseline counted as at least 100 milliseconds"""
    make = LARGE[kind]
    small, large = _best(rust_symbols, make(1 << 16)), _best(rust_symbols, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


@pytest.mark.parametrize("unit", ["// @generated\n", "/*", "// DO NOT EDIT\n"])
def test_generated_check_is_linear(unit):
    """Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms)"""
    small, large = _best(rs.is_generated_rust, unit * (1 << 14)), _best(rs.is_generated_rust, unit * (1 << 16))
    assert large < 8 * max(small, 0.1)


def test_an_unterminated_use_records_nothing():
    assert rust_symbols("use a::{b, c\n").imports == []


def test_a_stray_closing_brace_at_the_top_level_closes_open_parentheses():
    assert names(rust_symbols("foo(\n}\nfn after() {}\n").functions) == ["after"]
    assert names(rust_symbols("fn f() { g(\n}\nfn after() {}\n").functions) == ["f", "after"]
