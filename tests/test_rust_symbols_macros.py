"""The Rust symbol recognizer (headrace.rust_symbols): aliases, macro_rules! definitions and item-level macro
invocations (split out of tests/test_rust_symbols.py, whose docstring describes the recognizer)."""
import pytest

from headrace.rust_symbols import rust_symbols
from headrace.scanner import FileInfo
from headrace.scanning import ProjectScanning

from test_rust_symbols import _write, _old_file
from test_rust_symbols import names  # noqa: F401  (a pytest fixture)

import _cache_tokens


# ---------- aliases, macro_rules! definitions and item-level macro invocations ----------

@pytest.mark.parametrize("statement, recorded", [
    ("use a::b as c;", [("a::b", "c")]),
    ("use a::b;", [("a::b", None)]),
    ("use std::io::{self as stdio, Read, Write as W};", [("std::io", "stdio"), ("std::io::Read", None),
                                                         ("std::io::Write", "W")]),
    ("pub use self::inner::Thing as r#Other;", [("self::inner::Thing", "Other")]),
    ("use a::b as _;", [("a::b", "_")]),
    ("use a::{b::{c as d, e}, f as g};", [("a::b::c", "d"), ("a::b::e", None), ("a::f", "g")]),
    ("extern crate serde_json as json;", [("serde_json", "json")]),
    ("pub extern crate grep_printer as printer;", [("grep_printer", "printer")]),
    ("extern crate alloc;", [("alloc", None)]),
])
def test_imports_record_the_alias_and_keep_the_original_path(statement, recorded):
    assert [(i.path, i.alias) for i in rust_symbols(statement + "\n").imports] == recorded


@pytest.mark.parametrize("code, recorded", [
    ("extern crate tokio as tk;\n", (("tokio", "tk"),)),
    ("extern crate alloc;\n", (("alloc", "alloc"),)),
    # Only a statement at file level enters the crate root's extern prelude: not one in an inline module
    ("mod m {\n    extern crate tokio as tk;\n}\n", ()),
    # nor one in a function body, a method of an impl or a trait, or a nested block
    ("fn f() {\n    extern crate rand as r;\n}\n", ()),
    ("impl X {\n    fn g() {\n        extern crate rand as r;\n    }\n}\n", ()),
    ("trait T {\n    fn g() {\n        extern crate rand as r;\n    }\n}\n", ()),
    ("fn f() {\n    {\n        extern crate rand as r;\n    }\n}\n", ()),
    ("fn f() {\n    extern crate rand as r;\n}\nextern crate tokio as tk;\n", (("tokio", "tk"),)),
])
def test_extern_crates_lists_the_extern_crate_statements_at_file_level(code, recorded):
    assert rust_symbols(code).extern_crates == recorded


def test_macro_rules_definitions_are_recorded_with_their_line_and_export():
    code = ("macro_rules! local { () => {} }\n#[macro_export]\nmacro_rules! __define_rejection {\n    () => {};\n}\n"
            "mod inner {\n    #[macro_export(local_inner_macros)] macro_rules! deep { () => {} }\n}\n"
            "// macro_rules! commented { () => {} }\n")
    assert [(m.name, m.line, m.exported) for m in rust_symbols(code).macros] == [
        ("local", 1, False), ("__define_rejection", 3, True), ("deep", 7, True)]
    assert rust_symbols("fn f() {}\n").macros == ()


@pytest.mark.parametrize("code, expected", [
    ("define_handlers! { get, post }\n", True),
    ("top_level_handler_fn!(get, GET);\n", True),
    ("thread_local!(static X: u8 = 1;);\n", True),
    ("crate::make_items![a];\n", True),
    ("mod inner {\n    generate!{}\n}\n", True),
    ("#[cfg(unix)]\ncfg_if::cfg_if! { if #[cfg(unix)] { mod a; } }\n", True),
    ("fn f() { println!(\"x\"); vec![1]; }\n", False),
    ("impl S { delegate! { fn a(&self); } }\n", False),
    ("macro_rules! m { () => {} }\n", False),
    ("const X: u8 = m!(1);\nstatic Y: u8 = n![2];\n", False),
    ("// generate! {}\nlet s = \"generate!{}\";\n", False),
    ("pub struct S;\n", False),
])
def test_item_level_macro_invocations_are_recorded(code, expected):
    assert rust_symbols(code).has_item_macros is expected


def test_scan_entries_carry_the_aliases_macros_and_item_macros(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n',
                             "src/lib.rs": ("mod a;\nuse crate::a::Thing as Other;\nextern crate serde as s;\n"
                                            "#[macro_export]\nmacro_rules! exported { () => {} }\n"
                                            "macro_rules! local { () => {} }\nmake_items! {}\n"
                                            "mod tests {\n    mod deep {\n        use crate::a::Thing;\n    }\n}\n"),
                             "src/a.rs": "pub struct Thing;\n"})
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel(),
                        ProjectScanning(root, "rust", gitignore=None).project_map):
        entries = {entry["path"]: entry for entry in project_map["files"]}
        lib = entries["src/lib.rs"]
        assert lib["use_aliases"] == [["crate::a::Thing", "Other"], ["serde", "s"]]
        assert lib["macros"] == [["exported", True], ["local", False]]
        assert lib["item_macros"] is True
        assert lib["import_scopes"] == [[2, "tests::deep"]]
        for key in ("use_aliases", "macros", "item_macros", "import_scopes"):
            assert key not in entries["src/a.rs"], key
        assert project_map["imports"]["src/lib.rs"] == ["crate::a::Thing", "serde", "crate::a::Thing"]


def test_entries_written_before_the_aliases_and_macros_were_recorded_are_parsed_again(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    _old_file(root / "src" / "lib.rs", "use std::io as stdio;\nmacro_rules! m { () => {} }\nm! {}\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("use_aliases", "macros", "item_macros"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["use_aliases"] == [["std::io", "stdio"]] and entry["macros"] == [["m", False]]
        assert entry["item_macros"] is True


@pytest.mark.parametrize("predicate, names, requires", [
    ("test", True, True),
    ("all(test, unix)", True, True),
    ('all(unix, all(test, feature = "x"))', True, True),
    ('any(test, feature = "mock")', True, False),
    ("any(test, test)", True, False),
    ("all(unix, any(windows, test))", True, False),
    ("not(test)", False, False),
    ('feature = "test"', False, False),
])
def test_a_cfg_names_test_tolerantly_and_requires_test_strictly(predicate, names, requires):  # noqa: F811  (the fixture)
    """Two readings: a module whose cfg names test (through cfg, all and any, never under not) holds tests, while only
    one whose cfg requires test (a bare test, or all(...) with a conjunct that requires test; never any(...)) is
    compiled in the tests only"""
    module = rust_symbols(f"#[cfg({predicate})]\nmod helpers;\n").modules[0]
    assert (module.cfg_test, module.requires_test) == (names, requires)


def test_only_a_declaration_that_requires_test_is_a_test_only_gate():
    from headrace.scanner import gated_rust_modules
    code = ('#[cfg(any(test, feature = "mock"))]\npub mod mock;\n#[cfg(all(test, unix))]\nmod gt;\n'
            '#[cfg(any(test, feature = "mock"))]\nmod shared {\n    mod inner;\n}\n#[cfg(test)]\nmod tested {\n'
            '    mod helper;\n}\n')
    # The modules under any(test, feature = "mock") are main code gated by that predicate
    mock = 'any(test,feature="mock")'
    assert gated_rust_modules(rust_symbols(code).modules) == [
        ["mock", mock, False], ["gt", "", True], ["shared", mock, False], ["shared::inner", mock, False],
        ["tested::helper", "", True]]


@pytest.mark.parametrize("predicate, gate", [
    # A cfg that names test without requiring it is the gate of main code as written: an any(...) with a test
    # alternative holds in every test build, so it stays whole
    ('any(test, feature = "x")', ["m", 'any(test,feature="x")', False]),
    ('all(unix, any(test, feature = "x"))', ["m", 'all(unix,any(test,feature="x"))', False]),
    ("all(unix, any(windows, test))", ["m", "all(unix,any(windows,test))", False]),
    ('any(test, feature = "x", unix)', ["m", 'any(test,feature="x",unix)', False]),
    # A cfg that requires test is a test-only gate with no predicate of its own
    ("all(test, unix)", ["m", "", True]),
    ("test", ["m", "", True]),
])
def test_a_cfg_that_names_test_without_requiring_it_is_a_gate_as_written(predicate, gate):
    from headrace.scanner import gated_rust_modules
    assert gated_rust_modules(rust_symbols(f"#[cfg({predicate})]\nmod m;\n").modules) == [gate]
    # An inline module is a gate under a predicate of its own
    inline = rust_symbols(f"#[cfg({predicate})]\nmod m {{\n    fn f() {{}}\n}}\n").modules
    assert gated_rust_modules(inline) == ([gate] if gate[1] else [])


def test_entries_written_before_the_extern_crates_and_the_visibility_were_recorded_are_parsed_again(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    _old_file(root / "src" / "lib.rs", "extern crate tokio as tk;\npub fn shown() {}\npub(crate) struct Inner;\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("extern_crates", None)
        entry["exported_functions"] = [item[:2] for item in entry.get("exported_functions") or []]
        entry["exported_types"] = [item[0] for item in entry.get("exported_types") or []]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["extern_crates"] == [["tokio", "tk"]]
        assert entry["exported_functions"] == [["shown", "", "pub"]]
        assert entry["exported_types"] == [["Inner", "", "crate"]]


def test_the_visibility_class_of_an_item_is_pub_only_when_other_crates_can_name_it():
    from headrace.rust_symbols import crate_visibility, module_verdicts
    code = ("pub fn shown() {}\npub(crate) fn helper() {}\npub(super) struct Up;\npub mod open {\n    pub fn inner() {}\n}\n"
            "pub(crate) mod closed {\n    pub fn hidden() {}\n}\n")
    symbols = rust_symbols(code)
    verdicts = module_verdicts(symbols.modules)
    classes = {item.name: crate_visibility(item, verdicts) for item in symbols.functions + symbols.types}
    assert classes == {"shown": "pub", "helper": "crate", "Up": "crate", "inner": "pub", "hidden": "crate"}


def test_inline_modules_under_a_non_test_cfg_are_gates_and_carry_their_predicate_to_the_declarations_inside():
    from headrace.scanner import gated_rust_modules
    code = ('#[cfg(unix)]\nmod sys {\n    #[cfg(target_os = "linux")]\n    mod imp;\n    mod plain;\n}\n'
            "#[cfg(test)]\nmod tests {\n    mod helper;\n}\nmod open {\n    mod inner;\n}\n")
    assert gated_rust_modules(rust_symbols(code).modules) == [
        ["sys", "unix", False], ["sys::imp", 'all(unix,target_os="linux")', False], ["sys::plain", "unix", False],
        ["tests::helper", "", True]]


@pytest.mark.parametrize("signature", [
    # A const-generic default and a const-generic argument of the return type hold braces of their own
    "fn f<const N: usize = {1 + 1}>()",
    "fn f() -> Foo<{ N + 1 }>",
    "fn f<const N: usize = { if 1 < 2 { 3 } else { 4 } }>(x: [u8; N]) -> Bar<{ N }, u8>",
    # A shift in an array length opens no angle bracket, and a block inside the parameters is no body either
    "fn f<T>(g: impl Fn(u8) -> u8) -> Vec<T> where T: Fn() -> u8",
    "fn f(x: [u8; 1 << 2], y: Foo<{ N }>)",
    "fn f(x: [u8; { N + 1 }]) -> [u8; 1 << 2]",
    # While an angle bracket is open, the > of an arrow closes it no more than a > inside parentheses does: the
    # brace of { N } is still inside the generic arguments of the return type
    "fn f() -> Foo<dyn Fn() -> u8, { N }>",
    "fn f() -> Foo<dyn Fn(Vec<u8>) -> u8, { N }>",
])
def test_a_brace_inside_the_generic_arguments_of_a_signature_is_not_the_body(signature):
    found = rust_symbols(signature + " { fn inner() {} }\nfn after() {}\n").functions
    assert [(f.name, f.container, f.owner) for f in found] == [("f", "", ""), ("inner", "fn", "f"), ("after", "", "")]


@pytest.mark.parametrize("header, container", [
    # A const-generic argument of the self type, among the generic parameters, in an array length, or in the where
    # clause holds a brace of its own: the impl block is the one after the header, so run is a method of Foo
    ("impl Foo<{ N }>", "impl"),
    ("impl<const N: usize> Foo<{ N + 1 }>", "impl"),
    ("impl Tr for Foo<{ N }>", "trait_impl"),
    ("impl Foo<[u8; { N }]>", "impl"),
    ("impl<const N: usize> Foo<N> where [(); { N + 1 }]:", "impl"),
])
def test_a_brace_inside_the_generic_arguments_of_an_impl_header_is_not_the_block(header, container):
    found = rust_symbols(header + " { fn run(&self) {} }\nfn after() {}\n").functions
    assert [(f.name, f.container, f.owner) for f in found] == [("run", container, "Foo"), ("after", "", "")]
