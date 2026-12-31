"""Naming for Rust files (checkers/naming.py), with the rustc lint conventions as defaults.

Files snake_case (mod.rs, lib.rs, main.rs and build.rs exempt), classes (struct, enum, union, trait, type alias)
PascalCase, functions (methods included) snake_case, constants (const and static) UPPER_SNAKE_CASE. The lints that
rustc's own naming checks answer to turn the matching rule off: #[allow(non_snake_case)] (functions, and the file
name under a file-level #![allow]), #[allow(non_camel_case_types)] (classes), #[allow(non_upper_case_globals)]
(constants), on the item, on an enclosing item (impl, trait, mod, fn), inside an enclosing block, for the file, or
for the crate (#![allow(...)] in the crate root, src/lib.rs or src/main.rs, reaches the files of that crate); the
lint groups nonstandard_style and warnings count too, and #[expect(...)] as #[allow(...)]. As rustc does, the
members of a trait impl (whose names the trait fixes), the items of extern blocks and #[no_mangle] functions with a
foreign ABI are not checked. Messages say "class name '...'", "function name '...'", "constant name '...'" and
"file name '...'", as for the other languages. The defaults reach the rules (ConfigManager, generate_rules,
headrace init) and the rust_standard template.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI

RUST_DEFAULTS = {"files": "snake_case", "classes": "PascalCase", "functions": "snake_case",
                 "constants": "UPPER_SNAKE_CASE"}


def _naming(code: str, path: str = "src/lib.rs", config=None):
    return [(v.line, v.severity, v.message) for v in NamingChecker(config or {}, "rust").check(code, path)]


def _messages(code: str, path: str = "src/lib.rs"):
    return [message for _, _, message in _naming(code, path)]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- defaults ----------

def test_rust_defaults():
    assert NamingChecker.has_rules("rust")
    assert NamingChecker.default_naming("rust") == RUST_DEFAULTS


def test_rules_carry_the_rust_defaults(tmp_path):
    assert ConfigManager(tmp_path, language="rust").config["naming"] == RUST_DEFAULTS
    assert ConfigManager(tmp_path, language="rust").generate_rules()["naming"] == RUST_DEFAULTS


def test_generate_rules_of_a_rust_project(tmp_path):
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "pub fn f() {}\n"})
    guard = Headrace(str(tmp_path))
    assert guard.language == "rust"
    assert guard.generate_rules()["naming"] == RUST_DEFAULTS


def test_init_writes_the_rust_defaults(tmp_path, monkeypatch, capsys):
    import yaml
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "pub fn f() {}\n"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"] == RUST_DEFAULTS


def test_the_rust_template_carries_the_default_naming(tmp_path, monkeypatch):
    ui = RuleUI(str(tmp_path))
    templates = {template["name"]: template for template in ui.get_templates("language")}
    assert "rust_standard" in templates
    # The names come from the rustc naming lints (rustfmt is a formatter and does not govern names)
    assert templates["rust_standard"]["description"] == "Rust standard - follows the rustc lint conventions"
    assert ui.get_template_config("rust_standard")["naming"] == RUST_DEFAULTS
    changed = dict(NamingChecker.LANGUAGE_DEFAULTS["rust"], functions="camelCase")
    monkeypatch.setitem(NamingChecker.LANGUAGE_DEFAULTS, "rust", changed)
    assert RuleUI(str(tmp_path)).get_template_config("rust_standard")["naming"]["functions"] == "camelCase"


def test_applying_the_rust_template_keeps_the_rules_valid(tmp_path):
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    ui = RuleUI(str(tmp_path))
    assert ui.apply_template("rust_standard") is True
    assert ui.load_config()["test_presence"] == {"enabled": False}
    assert [f for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")] == []
    code = "pub const MAX_USERS: usize = 3;\npub struct UserStore;\nimpl UserStore {\n    pub fn find_user(&self) {}\n}\n"
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_new_code("src/user_store.rs", code).violations if v.type == "naming"] == []


# ---------- violations ----------

RUST = '''pub struct user_service;
pub enum mode { Fast }
pub trait event_listener {}
union raw_bits { i: u32 }
type result_alias = u8;
pub const max: u8 = 1;
static Default_Name: &str = "x";
pub const MAX_USERS: usize = 3;

pub fn DoWork() {}
fn do_work() {}
fn _private_helper() {}
fn r#match() {}

impl user_service {
    pub fn NewService() -> Self { user_service }
    const step: u8 = 1;
}

impl std::fmt::Display for user_service {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { Ok(()) }
}

impl Iterator for Counter {
    type Item = u32;
    fn next(&mut self) -> Option<u32> { None }
}

fn outer() {
    fn InnerHelper() {}
}
'''


def test_rust_violations():
    assert _naming(RUST, "src/userService.rs") == [
        (0, "info", "file name 'userService.rs' does not follow the naming convention"),
        (1, "warning", "class name 'user_service' does not follow the naming convention"),
        (2, "warning", "class name 'mode' does not follow the naming convention"),
        (3, "warning", "class name 'event_listener' does not follow the naming convention"),
        (4, "warning", "class name 'raw_bits' does not follow the naming convention"),
        (5, "warning", "class name 'result_alias' does not follow the naming convention"),
        (6, "info", "constant name 'max' does not follow the naming convention"),
        (7, "info", "constant name 'Default_Name' does not follow the naming convention"),
        (10, "warning", "function name 'DoWork' does not follow the naming convention"),
        (16, "warning", "function name 'NewService' does not follow the naming convention"),
        (17, "info", "constant name 'step' does not follow the naming convention"),
        (30, "warning", "function name 'InnerHelper' does not follow the naming convention"),
    ]


def test_rust_suggestions():
    suggestions = {v.message.split(" '")[0]: v.suggestion for v in NamingChecker({}, "rust").check(RUST, "src/a.rs")}
    assert suggestions == {"class name": "use PascalCase naming", "function name": "use snake_case naming",
                           "constant name": "use UPPER_SNAKE_CASE naming for constants (const and static items)"}


@pytest.mark.parametrize("name", ["mod.rs", "lib.rs", "main.rs", "build.rs", "user_store.rs", "v2.rs"])
def test_file_names_that_pass(name):
    assert _naming("", "src/" + name) == []


@pytest.mark.parametrize("name", ["UserStore.rs", "user-store.rs"])
def test_file_names_that_fail(name):
    assert _messages("", "src/" + name) == [f"file name '{name}' does not follow the naming convention"]


@pytest.mark.parametrize("path", ["src/bin/my-tool.rs", "src/bin/My-Tool/main.rs", "examples/hello-world.rs",
                                  "examples/git-derive/main.rs", "tests/cli-args.rs", "benches/parse-speed.rs",
                                  ])
def test_crate_root_target_files_keep_the_names_cargo_gives_their_targets(path):
    assert _naming("", path) == []


@pytest.mark.parametrize("path", ["src/bad-mod.rs", "src/bin/tool/helper-mod.rs", "tests/common/some-helper.rs",
                                  "examples/demo/extra-part.rs", "src/examples/hello-world.rs", "BadName.rs"])
def test_module_files_keep_the_snake_case_rule(path):
    name = path.rsplit("/", 1)[-1]
    assert _messages("", path) == [f"file name '{name}' does not follow the naming convention"]


def test_the_target_paths_of_the_manifest_keep_their_names(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[workspace]\nmembers = ["cli"]\n',
                             "cli/Cargo.toml": '[package]\nname = "cli"\n\n[[bin]]\nname = "my-tool"\n'
                                               'path = "tools/my-tool.rs"\n\n[[example]]\nname = "demo-run"\n'
                                               'path = "./samples/demo-run.rs"\n',
                             "cli/src/lib.rs": "", "cli/tools/my-tool.rs": "fn main() {}\n",
                             "cli/samples/demo-run.rs": "fn main() {}\n", "cli/tools/other-file.rs": ""})
    guard = Headrace(str(root))
    for rel in ("cli/tools/my-tool.rs", "cli/samples/demo-run.rs"):
        assert [v.message for v in guard.check_file(rel).violations if v.type == "naming"] == [], rel
    assert [v.message for v in guard.check_file("cli/tools/other-file.rs").violations if v.type == "naming"] == [
        "file name 'other-file.rs' does not follow the naming convention"]
    # A package's layout is read below its own manifest
    assert [v.message for v in guard.check_new_code("cli/examples/new-one.rs", "fn main() {}\n").violations
            if v.type == "naming"] == []


def test_comments_and_strings_declare_nothing():
    code = '// fn BadName() {}\n/* struct bad_type; */\nconst S: &str = "fn AlsoBad() {}";\n'
    assert _messages(code) == []


def test_trait_impl_members_extern_items_and_no_mangle_functions_are_not_checked():
    code = ('impl From<u8> for Wrapper {\n    fn from(x: u8) -> Self { Wrapper }\n    const Odd: u8 = 1;\n'
            '    fn Odd_Name() {}\n}\n'
            'extern "C" {\n    fn GetLastError() -> u32;\n    static errno_value: i32;\n}\n'
            '#[no_mangle]\npub extern "C" fn ExportedName() {}\n'
            '#[no_mangle]\npub fn RustAbiWithNoMangle() {}\n')
    assert _messages(code) == ["function name 'RustAbiWithNoMangle' does not follow the naming convention"]


@pytest.mark.parametrize("attribute", ["#[unsafe(no_mangle)]", "#[unsafe( no_mangle )]", "#[ unsafe ( no_mangle ) ]"])
def test_the_unsafe_spelling_of_no_mangle_counts_as_no_mangle(attribute):
    code = (f'{attribute}\npub extern "C" fn ExportedName() {{}}\n'
            f'{attribute}\npub fn RustAbi() {{}}\n')
    assert _messages(code) == ["function name 'RustAbi' does not follow the naming convention"]


# ---------- #[allow] ----------

@pytest.mark.parametrize("attribute", ["#[allow(non_snake_case)]", "#[allow(dead_code, non_snake_case)]",
                                       "#[expect(non_snake_case)]", "#[allow(nonstandard_style)]",
                                       "#[allow(warnings)]"])
def test_allow_on_the_function(attribute):
    assert _messages(f"{attribute}\nfn BadName() {{}}\nfn OtherBad() {{}}\n") == [
        "function name 'OtherBad' does not follow the naming convention"]


def test_each_lint_exempts_only_its_own_rule():
    code = ("#[allow(non_snake_case)]\nstruct bad_type;\n#[allow(non_camel_case_types)]\nfn BadFn() {}\n"
            "#[allow(non_snake_case)]\nconst bad_const: u8 = 1;\n"
            "#[allow(non_camel_case_types)]\nstruct ok_type;\n#[allow(non_upper_case_globals)]\nstatic ok_static: u8 = 1;\n")
    assert _messages(code) == ["class name 'bad_type' does not follow the naming convention",
                               "function name 'BadFn' does not follow the naming convention",
                               "constant name 'bad_const' does not follow the naming convention"]


def test_allow_on_an_enclosing_item_or_block():
    code = ("#[allow(non_snake_case)]\nimpl Thing {\n    fn BadMethod() {}\n}\n"
            "#[allow(non_snake_case)]\nmod ffi {\n    pub fn Exported() {}\n}\n"
            "mod inner {\n    #![allow(non_camel_case_types)]\n    struct c_type;\n}\n"
            "#[allow(non_snake_case)]\nfn outer() {\n    fn Nested() {}\n}\n"
            "#[allow(non_snake_case)]\ntrait Api {\n    fn CallIt(&self);\n}\n"
            "impl Other {\n    fn StillBad() {}\n}\n")
    assert _messages(code) == ["function name 'StillBad' does not follow the naming convention"]


def test_file_level_allow_covers_the_file():
    code = "#![allow(non_snake_case, non_camel_case_types, non_upper_case_globals)]\nfn A() {}\nstruct b;\nconst c: u8 = 1;\n"
    assert _messages(code, "src/BadFile.rs") == []


def test_allow_in_comments_or_strings_does_not_count():
    code = '// #[allow(non_snake_case)]\nfn BadName() {}\nconst S: &str = "#![allow(non_snake_case)]";\n'
    assert _messages(code) == ["function name 'BadName' does not follow the naming convention"]


def test_naming_ignore_applies():
    assert _naming("fn BadName() {}\nstruct bad_type;\n", "src/lib.rs", {"ignore": ["Bad*", "bad_*"]}) == []


@pytest.mark.parametrize("root_file", ["src/lib.rs", "src/main.rs"])
def test_crate_level_allow_reaches_the_files_of_the_crate(tmp_path, root_file):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "bindings"\n',
                             root_file: "#![allow(non_camel_case_types, non_upper_case_globals)]\nmod ffi;\n",
                             "src/ffi.rs": "pub struct c_struct;\npub const c_value: u8 = 1;\npub fn BadFn() {}\n",
                             "src/bin/tool.rs": "struct tool_type;\nfn main() {}\n"})
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_file("src/ffi.rs").violations if v.type == "naming"] == [
        "function name 'BadFn' does not follow the naming convention"]
    # src/bin/tool.rs is a crate root of its own: the library's #![allow] does not reach it
    assert [v.message for v in guard.check_file("src/bin/tool.rs").violations if v.type == "naming"] == [
        "class name 'tool_type' does not follow the naming convention"]
    assert [v.message for v in guard.check_new_code("src/ffi.rs", "pub struct other_c;\n").violations
            if v.type == "naming"] == []


def _naming_of(guard, rel):
    return [v.message for v in guard.check_file(rel).violations if v.type == "naming"]


def test_an_allow_on_a_mod_declaration_covers_the_module_file(tmp_path):
    bindings = "pub fn BindFn() {}\npub struct bind_t;\npub const bind_c: u8 = 1;\n"
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "sys"\n',
                             "src/lib.rs": "#[allow(non_snake_case, non_camel_case_types, non_upper_case_globals)]\n"
                                           "mod bindings;\nmod plain;\n",
                             "src/bindings.rs": bindings, "src/plain.rs": bindings})
    guard = Headrace(str(root))
    assert _naming_of(guard, "src/bindings.rs") == []
    assert [v.message for v in guard.check_new_code("src/bindings.rs", bindings).violations
            if v.type == "naming"] == []
    # The allow covers the module name too, which is the file name
    _write(root, {"cli/Cargo.toml": '[package]\nname = "cli"\n',
                  "cli/src/main.rs": "#[allow(non_snake_case)]\nmod BadMod;\nmod OtherMod;\nfn main() {}\n",
                  "cli/src/BadMod.rs": "", "cli/src/OtherMod.rs": ""})
    assert _naming_of(guard, "cli/src/BadMod.rs") == []
    assert _naming_of(guard, "cli/src/OtherMod.rs") == [
        "file name 'OtherMod.rs' does not follow the naming convention"]
    # A sibling module that the declaration does not name is still checked
    assert _naming_of(guard, "src/plain.rs") == [
        "function name 'BindFn' does not follow the naming convention",
        "class name 'bind_t' does not follow the naming convention",
        "constant name 'bind_c' does not follow the naming convention"]


def test_an_allow_at_the_top_of_a_parent_module_file_covers_its_child_files(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                             "src/lib.rs": "pub mod net;\npub mod other;\n",
                             "src/net/mod.rs": "#![allow(non_snake_case)]\nmod client;\nmod deep;\n",
                             "src/net/client.rs": "pub fn ClientFn() {}\n",
                             "src/net/deep.rs": "mod inner;\n",
                             "src/net/deep/inner.rs": "pub fn InnerFn() {}\n",
                             "src/other.rs": "mod client;\n",
                             "src/other/client.rs": "pub fn ClientFn() {}\n"})
    guard = Headrace(str(root))
    assert _naming_of(guard, "src/net/client.rs") == []
    assert _naming_of(guard, "src/net/deep/inner.rs") == []
    assert _naming_of(guard, "src/other/client.rs") == [
        "function name 'ClientFn' does not follow the naming convention"]


def test_an_allow_on_a_mod_declaration_inside_an_inline_module_covers_its_file(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                             "src/lib.rs": "#[allow(non_snake_case)]\nmod outer {\n    mod inner;\n}\n",
                             "src/outer/inner.rs": "pub fn InnerFn() {}\n"})
    assert _naming_of(Headrace(str(root)), "src/outer/inner.rs") == []


def test_the_crate_level_allow_reaches_a_new_file_no_mod_declares_yet(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                             "src/lib.rs": "#![allow(non_camel_case_types)]\n"})
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_new_code("src/fresh.rs", "pub struct c_type;\n").violations
            if v.type == "naming"] == []


def test_a_change_to_a_parent_module_file_is_seen(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "pub mod net;\n",
                             "src/net/mod.rs": "mod client;\n", "src/net/client.rs": "pub fn ClientFn() {}\n"})
    guard = Headrace(str(root))
    assert len(_naming_of(guard, "src/net/client.rs")) == 1
    (root / "src" / "net" / "mod.rs").write_text("#![allow(non_snake_case)]\nmod client;\n", encoding="utf-8")
    assert _naming_of(guard, "src/net/client.rs") == []


def test_a_crate_root_change_is_seen(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "b"\n', "src/lib.rs": "mod ffi;\n",
                             "src/ffi.rs": "pub struct c_struct;\n"})
    guard = Headrace(str(root))
    assert len([v for v in guard.check_file("src/ffi.rs").violations if v.type == "naming"]) == 1
    (root / "src" / "lib.rs").write_text("#![allow(non_camel_case_types)]\nmod ffi;\n", encoding="utf-8")
    assert [v for v in guard.check_file("src/ffi.rs").violations if v.type == "naming"] == []


# ---------- through the API ----------

def test_check_file_reports_rust_naming_and_lists_no_naming_skip(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                             "src/lib.rs": "pub mod store;\n", "src/store.rs": "pub fn Do_It() {}\n"})
    result = Headrace(str(root)).check_file("src/store.rs")
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "function name 'Do_It' does not follow the naming convention"]
    assert not any(note.startswith("naming") for note in result.skipped_checks), result.skipped_checks


def test_check_naming_tool_path(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n'})
    messages = [v.message for v in Headrace(str(root)).check_naming("struct bad_name;\n", "src/a.rs")]
    assert messages == ["class name 'bad_name' does not follow the naming convention"]



@pytest.mark.parametrize("path, crate_root", [
    ("src/lib.rs", ""), ("src/a.rs", "src/lib.rs"), ("src/a/b/mod.rs", "src/lib.rs"),
    ("src/bin/tool/args.rs", "src/bin/tool/main.rs"), ("src/bin/tool.rs", ""),
    ("tests/suite/cases.rs", "tests/suite/main.rs"), ("tests/common/mod.rs", ""), ("tests/it.rs", ""),
])
def test_crate_root_of_a_module(path, crate_root):
    from headrace.rust_symbols import crate_root_of
    present = {"src/lib.rs", "src/main.rs", "src/bin/tool/main.rs", "tests/suite/main.rs"}
    assert crate_root_of(path, present.__contains__) == crate_root


def test_a_binary_only_crate_uses_main_rs():
    from headrace.rust_symbols import crate_root_of
    assert crate_root_of("src/a.rs", {"src/main.rs"}.__contains__) == "src/main.rs"


# ---------- Review round 2: the crate root whose mod chain reaches the file, and #[path] ----------

def _fn(name):
    return f"function name '{name}' does not follow the naming convention"


def _class_name(name):
    return f"class name '{name}' does not follow the naming convention"


def test_a_module_only_main_rs_declares_takes_the_lints_of_main_rs_not_of_lib_rs(tmp_path):
    """A package with a library and a binary: src/main.rs's #![allow] and the lints on its mod declaration reach the
    modules it declares, and src/lib.rs's crate-level allow does not (they are another crate)"""
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": "#![allow(non_snake_case)]\npub mod shared;\n",
        "src/shared.rs": "pub fn SharedFn() {}\n",
        "src/main.rs": "#![allow(non_upper_case_globals)]\n#[allow(non_camel_case_types)]\nmod cli;\nmod other;\n"
                       "fn main() {}\n",
        "src/cli.rs": "pub struct cli_t;\npub fn CliFn() {}\npub const lower: u8 = 1;\n",
        "src/other.rs": "pub fn OtherFn() {}\npub const lower: u8 = 1;\n",
    })
    guard = Headrace(str(root))
    assert _naming_of(guard, "src/cli.rs") == [_fn("CliFn")]
    assert _naming_of(guard, "src/other.rs") == [_fn("OtherFn")]
    # A module lib.rs declares keeps lib.rs's lints
    assert _naming_of(guard, "src/shared.rs") == []


def test_a_module_both_the_library_and_main_rs_declare_takes_the_lints_of_the_library(tmp_path):
    """The library root is tried before src/main.rs: its #![allow] reaches a module both declare"""
    from headrace.rust_symbols import module_allowed_lints
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": "#![allow(non_snake_case)]\nmod shared;\n",
        "src/main.rs": "mod shared;\nfn main() {}\n",
        "src/shared.rs": "pub fn SharedFn() {}\n",
    })
    assert module_allowed_lints(root, "src/shared.rs") == ("non_snake_case",)
    assert _naming_of(Headrace(str(root)), "src/shared.rs") == []


@pytest.mark.parametrize("main_declares", [True, False])
def test_the_library_at_the_lib_path_of_the_manifest_is_the_first_root(tmp_path, main_declares):
    """[lib] path = "src/core.rs": that file is the library root, tried first, whose #![allow] reaches the modules it
    declares, whether or not src/main.rs declares them too"""
    from headrace.rust_symbols import module_allowed_lints
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n\n[lib]\npath = "src/core.rs"\n',
        "src/core.rs": "#![allow(non_snake_case)]\nmod shared;\n",
        "src/main.rs": ("mod shared;\n" if main_declares else "") + "fn main() {}\n",
        "src/shared.rs": "pub fn SharedFn() {}\n",
    })
    assert module_allowed_lints(root, "src/shared.rs") == ("non_snake_case",)
    assert _naming_of(Headrace(str(root)), "src/shared.rs") == []


def test_the_child_modules_of_a_binary_root_the_manifest_lists_take_its_lints(tmp_path):
    """A [[bin]] target with a path of its own: the modules it declares live next to it (as for every crate root
    file) and take its lints; the same layout under src/bin/x/main.rs too"""
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n\n[[bin]]\nname = "tool"\npath = "tools/tool.rs"\n',
        "src/lib.rs": "",
        "tools/tool.rs": "#![allow(non_snake_case)]\nmod helper;\nfn main() {}\n",
        "tools/helper.rs": "pub fn HelperFn() {}\n",
        "src/bin/other/main.rs": "#[allow(non_snake_case)]\nmod util;\nfn main() {}\n",
        "src/bin/other/util.rs": "pub fn UtilFn() {}\n",
    })
    guard = Headrace(str(root))
    assert _naming_of(guard, "tools/helper.rs") == []
    assert _naming_of(guard, "src/bin/other/util.rs") == []


def test_the_lints_on_a_path_declaration_reach_the_file_it_names(tmp_path):
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": ('#[path = "gen/generated_x.rs"]\n#[allow(non_snake_case)]\nmod pathchild;\n'
                       "#[allow(non_snake_case)]\nmod viapath;\nmod plain;\n"),
        "src/gen/generated_x.rs": "pub fn PathFn() {}\n",
        # #[path] in a file that is not a mod.rs is read from that file's directory (src)
        "src/viapath.rs": '#[path = "sib/elsewhere.rs"]\nmod e;\n',
        "src/sib/elsewhere.rs": "pub fn ElseFn() {}\n",
        "src/plain.rs": '#[path = "outside/x.rs"]\nmod x;\n',
        "src/outside/x.rs": "pub fn OutsideFn() {}\n",
    })
    guard = Headrace(str(root))
    assert _naming_of(guard, "src/gen/generated_x.rs") == []
    assert _naming_of(guard, "src/sib/elsewhere.rs") == []
    assert _naming_of(guard, "src/outside/x.rs") == [_fn("OutsideFn")]
