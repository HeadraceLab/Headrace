"""The Rust symbol recognizer (headrace.rust_symbols): tests and attributes, generated files, module paths and
crates (split out of tests/test_rust_symbols.py, whose docstring describes the recognizer)."""
import pytest

from headrace import rust_symbols as rs
from headrace.rust_symbols import rust_symbols

from test_rust_symbols import names, _write


# ---------- tests and attributes ----------

TESTS = '''pub fn add(a: u8, b: u8) -> u8 { a + b }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn adds() { assert_eq!(add(1, 2), 3); }

    #[tokio::test]
    async fn adds_async() {}

    fn helper() {}
}
'''


def test_test_functions_and_test_modules():
    symbols = rust_symbols(TESTS)
    by_name = {f.name: f for f in symbols.functions}
    assert by_name["adds"].test and by_name["adds_async"].test
    assert not by_name["helper"].test and by_name["helper"].in_test_module
    assert not by_name["add"].test and not by_name["add"].in_test_module
    assert symbols.has_tests


@pytest.mark.parametrize("code, expected", [
    ("pub fn f() {}\n", False),
    ("#[test]\nfn t() {}\n", True),
    ("#[cfg(test)]\nmod tests;\n", True),
    ("#![cfg(test)]\nfn helper() {}\n", True),
    ("#[cfg(not(test))]\nmod real {}\n", False),
    ('// #[test]\nfn f() {}\nconst S: &str = "#[test]";\n', False),
    ("#[bench]\nfn b() {}\n", False),
])
def test_has_tests(code, expected):
    assert rust_symbols(code).has_tests is expected


@pytest.mark.parametrize("predicate, expected", [
    ("test", True),
    ('feature = "test-utils"', False),
    ('all(test, feature = "annotations")', True),
    ("all(test, not(miri))", True),
    ("any(test, doc)", True),
    ("not(any(test, x))", False),
    ("not(test)", False),
    ('feature = "test"', False),
    ("all(unix, any(windows, test))", True),
    # A test inside a feature name is no test, whatever word comes before it
    ('feature = "integration-test"', False),
    ('all(feature = "mock-test", unix)', False),
    ('feature = "a test"', False),
])
def test_the_cfg_predicate_names_test_through_cfg_all_and_any_but_not_under_not(predicate, expected):
    code = f"#[cfg({predicate})]\nmod helpers {{ pub fn h() {{}} }}\n"
    symbols = rust_symbols(code)
    assert symbols.modules[0].cfg_test is expected
    assert symbols.has_tests is expected
    assert symbols.functions[0].in_test_module is expected
    assert rust_symbols(f"#![cfg({predicate})]\nfn f() {{}}\n").file_test is expected


def test_a_shared_helper_of_a_test_module_under_a_compound_cfg_is_no_duplicate(tmp_path):
    from headrace import Headrace
    module = ('#[cfg(all(test, feature = "annotations"))]\n'
              'mod tests {\n    pub fn shared_helper() {}\n    #[test]\n    fn t() {}\n}\n')
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "pub mod a;\npub mod b;\n",
                             "src/a.rs": module, "src/b.rs": module,
                             ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    guard = Headrace(str(root))
    for rel in ("src/a.rs", "src/b.rs"):
        assert [v.message for v in guard.check_file(rel).violations if v.type == "duplication"] == []


@pytest.mark.parametrize("condition", ["test", 'feature = "x"', "not(test)"])
def test_an_allow_inside_cfg_attr_is_conditional_and_allows_nothing(condition):
    code = (f"#![cfg_attr({condition}, allow(non_upper_case_globals))]\n"
            f"#[cfg_attr({condition}, allow(non_snake_case))]\nfn Conditional() {{}}\n"
            f"#[allow(non_snake_case)]\nfn Plain() {{}}\n")
    symbols = rust_symbols(code)
    assert symbols.file_allowed == ()
    functions = {f.name: f for f in symbols.functions}
    assert "non_snake_case" not in functions["Conditional"].allowed
    assert "non_snake_case" in functions["Plain"].allowed


def test_a_leading_byte_order_mark_hides_no_item_or_inner_attribute():
    symbols = rust_symbols("\ufeff#![allow(non_snake_case)]\nfn a() {}\nfn b() {}\n")
    assert [(f.name, f.line) for f in symbols.functions] == [("a", 2), ("b", 3)]
    assert symbols.file_allowed == ("non_snake_case",)
    assert names(rust_symbols("\ufefffn a() {}\n").functions) == ["a"]


def test_check_new_code_with_a_byte_order_mark_sees_the_first_item(tmp_path):
    from headrace import Headrace
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "pub mod n;\n"})
    guard = Headrace(str(root))
    found = [v.message for v in guard.check_new_code("src/n.rs", "\ufefffn BadName() {}\nfn Second() {}\n").violations
             if v.type == "naming"]
    assert any("'BadName'" in message for message in found) and any("'Second'" in message for message in found)
    allowed = guard.check_new_code("src/n.rs", "\ufeff#![allow(non_snake_case)]\nfn BadName() {}\n").violations
    assert [v.message for v in allowed if v.type == "naming"] == []


def test_allowed_lints_cover_the_item_its_enclosing_items_and_the_file():
    code = ('#![allow(non_upper_case_globals)]\n'
            '#[allow(non_snake_case)]\nfn Own() {}\n'
            '#[allow(non_camel_case_types, dead_code)]\nstruct my_type;\n'
            '#[allow(non_snake_case)]\nimpl Thing {\n    fn Method() {}\n}\n'
            'mod m {\n    #![allow(non_camel_case_types)]\n    struct inner_type;\n}\n'
            '#[expect(non_snake_case)]\nfn Expected() {}\n'
            'fn Plain() {}\n')
    symbols = rust_symbols(code)
    assert symbols.file_allowed == ("non_upper_case_globals",)
    functions = {f.name: f for f in symbols.functions}
    types = {t.name: t for t in symbols.types}
    assert "non_snake_case" in functions["Own"].allowed
    assert "non_snake_case" in functions["Method"].allowed
    assert "non_snake_case" in functions["Expected"].allowed
    assert "non_snake_case" not in functions["Plain"].allowed
    assert "non_upper_case_globals" in functions["Plain"].allowed  # the file-level lints reach every item
    assert {"non_camel_case_types", "dead_code"} <= set(types["my_type"].allowed)
    assert "non_camel_case_types" in types["inner_type"].allowed


def test_attributes_are_recorded_on_items():
    code = '#[derive(Debug, Clone)]\n#[serde(rename = "x")]\npub struct S;\n#[no_mangle]\npub extern "C" fn exported() {}\n'
    symbols = rust_symbols(code)
    assert symbols.types[0].attributes == ("derive(Debug, Clone)", 'serde(rename = "x")')
    assert symbols.functions[0].attributes == ("no_mangle",)


def test_allows_helper_reads_lint_groups():
    assert rs.allows(("non_snake_case",), "non_snake_case")
    assert rs.allows(("nonstandard_style",), "non_camel_case_types")
    assert rs.allows(("warnings",), "non_upper_case_globals")
    assert not rs.allows(("dead_code",), "non_snake_case")


# ---------- generated files ----------

@pytest.mark.parametrize("code, expected", [
    ("// @generated\npub fn f() {}\n", True),
    ("// This file is @generated by prost-build.\npub struct Msg {}\n", True),
    ("// Code generated by bindgen. DO NOT EDIT.\npub fn f() {}\n", True),
    ("/* Automatically generated: do not edit */\nfn f() {}\n", True),
    ("//! do not edit by hand\nfn f() {}\n", True),
    ("\n" * 25 + "// @generated\nfn f() {}\n", False),
    ('const S: &str = "@generated";\nfn f() {}\n', False),
    ("// hand-written\nfn f() {}\n", False),
])
def test_generated_markers(code, expected):
    assert rs.is_generated_rust(code) is expected


# ---------- module paths and crates ----------

@pytest.mark.parametrize("path, module", [
    ("src/lib.rs", ""), ("src/main.rs", ""), ("build.rs", ""),
    ("src/a.rs", "a"), ("src/a/b.rs", "a::b"), ("src/a/b/mod.rs", "a::b"), ("src/a/mod.rs", "a"),
    ("src/bin/tool.rs", ""), ("src/bin/tool/main.rs", ""), ("src/bin/tool/args.rs", "args"),
    ("tests/integration.rs", ""), ("tests/common/mod.rs", "common"), ("tests/common/fixtures.rs", "common::fixtures"),
    ("tests/suite/main.rs", ""), ("tests/suite/cases.rs", "cases"),
    ("examples/demo.rs", ""), ("benches/speed.rs", ""), ("examples/big/main.rs", ""), ("examples/big/part.rs", "part"),
])
def test_module_path_by_file_layout(path, module):
    present = {"src/bin/tool/main.rs", "tests/suite/main.rs", "examples/big/main.rs"}
    assert rs.module_path(path, present.__contains__) == module


@pytest.mark.parametrize("manifest, name", [
    ('[package]\nname = "my-crate"\nversion = "0.1.0"\n', "my_crate"),
    ("[package]\nname='single'\n", "single"),
    ('[dependencies]\nname = "not-this"\n[package]\nversion = "1"\nname = "late_name"\n', "late_name"),
    ('[workspace]\nmembers = ["a"]\n', ""),
    ('[package]\n# name = "commented"\nname = "real" # trailing\n', "real"),
])
def test_cargo_package_name(manifest, name):
    assert rs.cargo_package_name(manifest) == name


def test_rust_locations_use_the_nearest_manifest(tmp_path):
    root = _write(tmp_path, {
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        "crates/core-lib/Cargo.toml": '[package]\nname = "core-lib"\n',
        "crates/core-lib/src/lib.rs": "", "crates/core-lib/src/parse/mod.rs": "",
        "crates/cli/Cargo.toml": '[package]\nname = "cli"\n', "crates/cli/src/main.rs": "",
        "crates/cli/src/bin/extra.rs": "", "loose/x.rs": "",
    })
    paths = ["crates/core-lib/src/lib.rs", "crates/core-lib/src/parse/mod.rs", "crates/cli/src/main.rs",
             "crates/cli/src/bin/extra.rs", "loose/x.rs"]
    assert rs.rust_locations(root, paths) == {
        "crates/core-lib/src/lib.rs": ("core_lib", ""),
        "crates/core-lib/src/parse/mod.rs": ("core_lib", "parse"),
        "crates/cli/src/main.rs": ("cli", ""),
        "crates/cli/src/bin/extra.rs": ("cli", ""),
        "loose/x.rs": ("", "loose::x"),
    }
