"""The statements that the R3 rework and the second review round of the Rust support added to the documents hold
(split out of tests/test_rust_docs.py, which keeps the GUIDE parts)."""
from headrace import Headrace
from headrace.rust_symbols import rust_symbols
from headrace.source_walk import should_skip_dir

from _rust_docs import README, CONFIG, API, _section, _write, _unreleased
from test_rust_docs import _line, _feature_row


# ---------- R3: aliases, macros, the disk fallback, test-only files ----------

def test_config_test_file_section_exempts_files_only_a_cfg_test_declaration_compiles():
    exempt = _line(_section(CONFIG, "## 6. Test-file check (`test_presence`)"), "- **Files that do not require tests**")
    assert ("a Rust file that only a `mod name;` declaration whose `#[cfg(...)]` requires `test` compiles (its own "
            "declaration or that of a module holding it, such as ripgrep's `#[cfg(test)] mod testutil;`), which is "
            "test code") in exempt


def test_changelog_resolution_entry_gives_the_alias_and_macro_rules():
    entry = _line(_unreleased("Added"), "- Rust layer dependencies and import resolution:")
    for phrase in ("an `as` alias is the name its `use` declares", "`extern crate x as y;` declares `y` as the crate `x`",
                   "a `macro_rules!` macro is a name of its file and a `#[macro_export]` one a name of its crate root",
                   "a file with an item-level macro invocation may declare any name",
                   "by its last segment or its alias and in any order",
                   "a check with a `scope` read the `use` paths from disk and follow the same rules"):
        assert phrase in entry, phrase
    scan = _line(_unreleased("Changed"), "- Rust scan entries")
    for phrase in ("`use_aliases`", "`import_scopes`", "`macros`", "`item_macros`"):
        assert phrase in scan, phrase
    layers = _line(_section(CONFIG, "## 2. Layers (`layers`)"), "   - Rust `use` paths name")
    assert "a `use` inside an inline module (`mod tests { use axum::http; }`) binds its name in that module" in layers
    modules = _line(_unreleased("Added"), "- Rust modules:")
    for phrase in ("`RustModuleGates(index, entries)`", "`rust_symbols.RustImport.alias`", "`RustSymbols.macros`",
                   "`RustSymbols.has_item_macros`", "`rust_symbols.cfg_mutually_exclusive(first, second)`"):
        assert phrase in modules, phrase


def test_api_documents_the_alias_and_macro_fields(tmp_path):
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    for phrase in ("`use_aliases` (present only when the file has one)", "`[path, alias]`",
                   "`macros` (present only when the file has one)", "`[name, exported]`",
                   "`item_macros` (present only when true)", "the original path of an aliased import",
                   "`import_scopes` (present only when the file has one)", "`[index, scope]`"):
        assert phrase in paragraph, phrase
    assert "with groups expanded to one path each, aliases dropped" not in paragraph
    index = _line(API, "`headrace.rust_crates` holds the Rust project model.")
    assert "the alias of a `use` being the name it re-exports" in index
    assert "and so may a file whose entry has `item_macros`" in index
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                      "src/lib.rs": "use std::io as stdio;\n#[macro_export]\nmacro_rules! m { () => {} }\nm! {}\n"})
    entry = Headrace(str(tmp_path)).scan_project()["files"][0]
    assert (entry["use_aliases"], entry["macros"], entry["item_macros"]) == ([["std::io", "stdio"]], [["m", True]], True)
    symbols = rust_symbols("use a::b as c;\n#[macro_export]\nmacro_rules! m { () => {} }\nm! {}\n")
    assert symbols.imports[0].alias == "c" and symbols.macros[0].exported and symbols.has_item_macros


# ---------- Review round 2 ----------

def test_the_documents_say_a_use_binds_its_name_in_its_own_module_only():
    layers = _line(_section(CONFIG, "## 2. Layers (`layers`)"), "   - Rust `use` paths name")
    assert ("a `use` inside an inline module (`mod tests { use axum::http; }`) binds its name in that module only, and "
            "a `use` at file level binds its name at file level only (a module inside sees it through a "
            "`use super::*;` of its own, which the resolution does not follow)") in layers
    assert "the modules it holds" not in layers
    entry = _line(_unreleased("Added"), "- Rust layer dependencies and import resolution:")
    assert ("a `use` inside an inline module binds its name in that module only, and a `use` at file level at file "
            "level only") in entry


PRELUDE_SENTENCE = ("An `extern crate x as y;` (or `extern crate self as y;`) at a crate root binds `y` in every file of "
                    "that crate (the extern prelude), written bare, after a leading `::`, or as `crate::y`: `y` reads "
                    "as the crate `x` (the crate itself for `self`), so after `extern crate tokio as tk;` the path "
                    "`tk::net::TcpStream` names `tokio::net::TcpStream`, and `y` points into a project crate when `x` "
                    "is one.")


def test_the_documents_give_the_extern_prelude_and_the_external_path_forbidden_packages_compare(tmp_path):
    section = _section(CONFIG, "## 2. Layers (`layers`)")
    assert PRELUDE_SENTENCE in _line(section, "3. In Python, imports whose top-level name")
    assert ("A Rust path is compared as the external path it names through the `use` that binds its first segment "
            "and the extern prelude of its crate: after `extern crate tokio as tk;` at the crate root, `tk::fs`, "
            "`::tk::fs`, and `crate::tk::fs` in any file of the crate are checked as `tokio::fs`, so the entry "
            "`tokio` matches them and the entry `tk` does not.") in section
    entry = _line(_unreleased("Added"), "- Rust layer dependencies and import resolution:")
    assert ("an `extern crate x as y;` (or `extern crate self as y;`) at a crate root binds `y` in every file of that "
            "crate, and `forbidden_packages` compares the external path a path names (`tokio::fs` for `tk::fs`)") \
        in entry
    scan = _line(_unreleased("Changed"), "- Rust scan entries")
    assert "for a file with `extern crate` statements at file level `extern_crates` (each `[crate, name]`)" in scan
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("`extern_crates` (present only when the file has one) lists the `extern crate` statements at file level, "
            "each as `[crate, name]` with `self` for `extern crate self as name;`") in paragraph
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n',
                      "src/lib.rs": "extern crate tokio as tk;\nextern crate self as app2;\n"})
    entry = Headrace(str(tmp_path)).scan_project()["files"][0]
    assert entry["extern_crates"] == [["tokio", "tk"], ["self", "app2"]]


def test_api_documents_the_scope_and_external_path_of_the_rust_index():
    index = _line(API, "`headrace.rust_crates` holds the Rust project model.")
    for phrase in ("`targets(path, importer, scope=None)`", "`is_external(path, importer, scope=None)`",
                   "`external_path(path, importer, scope=None)` gives the path outside the project a path names "
                   "(`tokio::net::TcpStream` for `tk::net::TcpStream` after `extern crate tokio as tk;` at the crate "
                   "root), or `None` for a path of the project",
                   "`scope` is the inline module the path is written in (`\"\"` at file level, from the importer's "
                   "`import_scopes`), and without it a `use` counts only when it sits in the same module as every "
                   "place the importer writes the path (for a path written in several modules, give the scope of "
                   "each occurrence)"):
        assert phrase in index, phrase


def test_config_says_a_path_from_another_crate_into_a_proc_macro_crate_points_to_its_root():
    layers = _line(_section(CONFIG, "## 2. Layers (`layers`)"), "   - Rust `use` paths name")
    assert ("A path from another crate into a procedural macro crate points to its library root, whatever modules "
            "the crate has (`axum_macros::debug_handler` points to `axum-macros/src/lib.rs`, not to its private "
            "`mod debug_handler;`), since such a crate exports its macros only.") in layers


CFG_TEST_RULE = ("A Rust `#[cfg(...)]` is read in two ways: it names `test` when a bare `test` appears through "
                 "`cfg(...)`, `all(...)`, and `any(...)` and not under `not(...)` (a feature name in a string, such "
                 "as `feature = \"test-utils\"`, names none), which decides whether a module holds tests and whether "
                 "the items of an inline module are test items; it requires `test` when it is a bare `test` or an "
                 "`all(...)` with a conjunct that requires `test`, never an `any(...)`, which decides whether a "
                 "`mod name;` declaration compiles its file in the tests only, so `#[cfg(all(test, unix))] mod gt;` "
                 "does and `#[cfg(any(test, feature = \"testing\"))] mod mocks;` is main code.")


def test_the_documents_give_the_two_readings_of_a_cfg_that_names_test():
    tests = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert CFG_TEST_RULE in _line(tests, "- **Rust test-only gates**:")
    exempt = _line(tests, "- **Files that do not require tests**")
    assert ("a Rust file that only a `mod name;` declaration whose `#[cfg(...)]` requires `test` compiles") in exempt
    duplicates = _section(CONFIG, "## 5. Duplicate detection (`duplication`)")
    assert ("neither does a file that a `mod name;` declaration whose `#[cfg(...)]` requires `test` (its own or that "
            "of a module holding it; see section 6) compiles in the tests only") in duplicates
    added = _unreleased("Added")
    assert ("A module whose `#[cfg(...)]` names `test` through `all(...)` or `any(...)` holds tests, while only a "
            "declaration whose `#[cfg(...)]` requires `test` (a bare `test`, or `all(...)` with it; never "
            "`any(...)`) compiles its file in the tests only") in _line(added, "- Rust test-file check:")
    assert ("the files a `mod name;` declaration whose `#[cfg(...)]` requires `test` puts in the tests") in \
        _line(added, "- Rust duplicate detection:")
    assert "whether it compiles in the tests only (its `#[cfg(...)]` requires `test`)" in \
        _line(_unreleased("Changed"), "- Rust scan entries")


def test_api_gives_the_test_flag_of_gated_modules_as_the_strict_reading():
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("whitespace normalized and joined by `, ` (`unix`, `feature=\"x\"`), and whether the declaration, or an "
            "inline module that holds it, has a `#[cfg(...)]` that requires `test` (section 6 of CONFIG.md)") in paragraph


def test_config_naming_section_names_the_crate_root_whose_chain_reaches_the_file_and_path_declarations():
    rules = _line(_section(CONFIG, "## 3. Naming (`naming`)"), "- Rust names are taken from the source")
    assert ("for the whole crate at the top of its crate root (the crate root whose `mod` declarations lead to the "
            "file: `src/lib.rs` first, then `src/main.rs`, then the other targets of the package, so a module that "
            "only `src/main.rs` declares takes the lints of `src/main.rs`, not those of `src/lib.rs`; a file no "
            "declaration leads to yet takes those of `src/lib.rs`, or of `src/main.rs` without a library)") in rules
    assert ("following the chain of `mod` declarations from that crate root, and a declaration with "
            "`#[path = \"...\"]` leads to the file it names (read from the declaring file's directory, inside the "
            "project), so the lints on `#[path = \"gen/x.rs\"] #[allow(non_snake_case)] mod x;` cover `gen/x.rs`") \
        in rules


def test_readme_duplicate_row_says_different_values_of_one_platform_key():
    row = _line(_section(README, "## Features"), "| Duplicate detection |")
    assert ("files whose modules are sibling modules under different values of one platform key "
            "(`#[cfg(unix)] mod unix;` and `#[cfg(windows)] mod windows;`, or two `target_os` values)") in row
    assert "under different platform predicates" not in row


def test_the_documents_say_the_modules_of_a_binary_crate_are_compared_within_that_binary_only():
    rule = _line(_section(CONFIG, "## 5. Duplicate detection (`duplication`)"), "- Rust: the check compares")
    assert ("Library and binary are told apart per crate root: the modules of a binary crate (`src/main.rs`, a file "
            "of `src/bin`, or another binary target) are compared within that binary crate only, in a package with "
            "a library as well, since no other crate can name them.") in rule
    assert "the modules of a binary crate are compared within that binary crate only" in \
        _line(_unreleased("Added"), "- Rust duplicate detection:")
    assert "across the library crates of a workspace as well (the modules of a binary crate within that binary " \
           "only," in _feature_row("Duplicate detection")[1]


def test_the_documents_say_only_plain_pub_items_are_compared_across_crates(tmp_path):
    rule = _line(_section(CONFIG, "## 5. Duplicate detection (`duplication`)"), "- Rust: the check compares")
    assert ("Across packages only the items other crates can name are compared, those declared `pub` (in inline "
            "modules that are `pub` as well); a `pub(crate)` or `pub(super)` item stays within its crate and is "
            "compared with the files of its own package only.") in rule
    assert ("across packages only `pub` items are compared (`pub(crate)` and `pub(super)` items stay within their "
            "crate)") in _line(_unreleased("Added"), "- Rust duplicate detection:")
    assert "across packages only items declared `pub`" in _feature_row("Duplicate detection")[1]
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("`exported_types` and `exported_functions` list the public types and free functions that take part in "
            "duplicate detection (section 5 of CONFIG.md; for Rust each as `[name, scope, class]` with scope the "
            "inline modules that hold the item joined by `::` and class `pub` when other crates can name the item "
            "and `crate` otherwise)") in paragraph
    assert "the duplicate-detection fields `exported_types` and `exported_functions` (for Rust each " \
           "`[name, scope, class]`, class `pub` or `crate`)" in _line(_unreleased("Changed"), "- Rust scan entries")
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "pub fn a() {}\npub(crate) struct B;\n"})
    entry = Headrace(str(tmp_path)).scan_project()["files"][0]
    assert (entry["exported_functions"], entry["exported_types"]) == ([["a", "", "pub"]], [["B", "", "crate"]])


def test_the_documents_say_an_inline_module_under_a_cfg_is_a_gate():
    rule = _line(_section(CONFIG, "## 5. Duplicate detection (`duplication`)"), "- Rust: the check compares")
    assert ("An inline module under a `#[cfg(...)]` is a gate as a `mod name;` declaration is: the items of "
            "`#[cfg(unix)] pub mod unix { ... }` are not compared with those of a `#[cfg(windows)] mod windows;` "
            "beside it, and a `mod name;` declaration inside a gated inline module carries its predicate.") in rule
    assert ("for a file with `mod name;` declarations or inline modules under `#[cfg(...)]`, `gated_modules` (each "
            "`mod name;` declaration or inline module under `#[cfg(...)]`: its name, its predicate (an attribute "
            "that requires `test` left out) with those of the gated inline modules that hold it") in _line(_unreleased("Changed"), "- Rust scan entries")
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("`gated_modules` (present only for a file with `mod name;` declarations or inline modules under "
            "`#[cfg(...)]`) lists them, each as `[name, predicate, test]` with the predicates of its "
            "`#[cfg(...)]` attributes that do not require `test`, each as written "
            "(`any(test,feature=\"x\")`; those of the gated inline modules that hold it first, combined with "
            "`all(...)`)") in paragraph


def test_config_says_a_cfg_that_names_test_without_requiring_it_gates_by_its_other_part():
    tests = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert ("For duplicate detection, a module whose `#[cfg(...)]` names `test` without requiring it is gated by "
            "its whole predicate, in which an `any(...)` with a `test` alternative holds in every test build: "
            "`#[cfg(all(unix, any(test, feature = \"x\")))] mod a;` is not compared with a "
            "`#[cfg(windows)] mod b;` beside it, and `#[cfg(any(test, unix))] mod c;` is.") in _line(tests, "- **Rust test-only gates**:")


OUTPUT_MODULE = ("a `build` directory that holds a `build.gradle` or `build.gradle.kts` of its own is a module and is "
                 "scanned, and so is a `target` directory that holds, for each build file next to it, a build file of "
                 "the same kind (a `pom.xml` in a `target` next to a `pom.xml`, a `Cargo.toml` in a `target` next to "
                 "a `Cargo.toml`)")


def test_the_scan_scope_names_the_build_file_of_each_family_that_makes_an_output_directory_a_module(tmp_path):
    assert OUTPUT_MODULE in README and "holds a build file of its own is a module" not in README
    assert ("unless the `build` directory holds a `build.gradle` or `build.gradle.kts` of its own, or the `target` "
            "directory holds, for each build file next to it, a build file of the same kind (a `pom.xml` next to a "
            "`pom.xml`, a `Cargo.toml` next to a `Cargo.toml`)") in API
    # Follow-up item 8: a project manifest of any family directly inside it makes the directory a project too
    assert ("A directory of these that is skipped only by its name (one of the names skipped at the project root "
            "level, or an output directory next to its build file) is scanned when a project manifest "
            "(`source_walk.PROJECT_MANIFESTS`) sits at the top of the directory or one level below it.") in API
    for marker, inside, skipped in (("pom.xml", "Cargo.toml", False), ("Cargo.toml", "pom.xml", False),
                                    ("Cargo.toml", "Cargo.toml", False), ("pom.xml", "pom.xml", False),
                                    ("pom.xml", "package/x/Cargo.toml", True),
                                    ("Cargo.toml", "package/x/pom.xml", True)):
        root = tmp_path / f"{marker}-{inside.replace('/', '-')}"
        (root / "m" / "target" / inside).parent.mkdir(parents=True)
        (root / "m" / marker).write_text("", encoding="utf-8")
        (root / "m" / "target" / inside).write_text("", encoding="utf-8")
        assert should_skip_dir(root / "m", "target", root, gitignore=None) is skipped, (marker, inside)


def test_readme_names_path_dependencies_and_the_places_of_item_level_macros():
    item = _line(_section(README, "## Known limitations"), "- **Recognition of dependencies between files**:")
    assert ("a path whose first segment names the library crate of the importing file's own package, of one of its "
            "path dependencies (a package of the project), or of a member of its workspace that its package names in a "
            "dependency table links into that crate in the same way") in item
    assert ("a name that file brings in through its globs links to the module that binds it when exactly one module "
            "the globs reach binds it, and to the file that holds the glob otherwise") in item
    assert ("the `[dependencies]` of `Cargo.toml` other than the path dependencies to packages of the project are "
            "external") in item
    rust = _line(_section(README, "## Known limitations"), "- **Rust recognition is approximate**:")
    assert ("at module level or inside an inline module, not inside a function, an `impl`, `trait`, or `extern` "
            "block, or any other block") in rust
    for code, expected in (("m!(x);", True), ("mod a { m!(x); }", True), ("fn f() { m!(x); }", False),
                           ("impl A { m!(x); }", False), ("trait T { m!(x); }", False),
                           ('extern "C" { m!(x); }', False), ("const X: u8 = { m!(x); 1 };", False)):
        assert rust_symbols(code).has_item_macros is expected, code


def test_changelog_naming_entry_names_the_crate_root_whose_chain_reaches_the_file():
    entry = _line(_unreleased("Added"), "- Rust naming rules:")
    assert ("or the crate (the crate root whose `mod` declarations lead to the file, `src/lib.rs` first, then "
            "`src/main.rs` and the other targets; a declaration with `#[path = \"...\"]` leads to the file it "
            "names)") in entry


def test_config_forbidden_packages_state_the_rust_disk_index_without_a_scan(tmp_path):
    """A single-file check without scan results reads the Cargo.toml files and the .rs files from disk
    (core._fallback_resolution through sync.FAMILY_INDEXES), so a path is the project's own by the rules of section 2"""
    packages = _section(_section(CONFIG, "## 2. Layers (`layers`)"), "### Forbidden packages")
    own = _line(packages, "The check covers imports that resolve outside the project")
    assert ("in Rust, `Headrace` reads the project's `Cargo.toml` files and `.rs` files from disk, so a path is the "
            "project's own by the rules above without a scan") in own
    from headrace.core import CoreChecker
    root = _write(tmp_path, {
        "Cargo.toml": "[workspace]\nmembers = [\"app\", \"util\"]\n",
        "app/Cargo.toml": "[package]\nname = \"app\"\nversion = \"0.1.0\"\n\n[dependencies]\nutil = { path = \"../util\" }\n",
        "app/src/main.rs": "fn main() {}\n",
        "util/Cargo.toml": "[package]\nname = \"util\"\nversion = \"0.1.0\"\n",
        "util/src/lib.rs": "pub mod http;\n",
        "util/src/http.rs": "pub struct Client;\n",
    })
    checker = CoreChecker(root, "rust", {"forbidden_packages": ["util", "tokio"]}, gitignore=None)
    code = "use util::http::Client;\nuse tokio::fs;\n\nfn run() {}\n"
    found = [v.message for v in checker.check_new_code("app/src/run.rs", code, None).violations
             if v.type == "dependency"]
    assert found == ["no file may import the package 'tokio' (imported as 'tokio::fs')"]


def test_changelog_rust_signature_entry_covers_impl_headers():
    """The entry on a brace inside a fn signature also states the rule for an impl header: its block is the one
    after the header, so its methods are methods of the type, not free functions"""
    entry = _line(_unreleased("Changed"), "- Rust function signatures:")
    for phrase in ("`impl` header", "`impl Foo<{ N }>`", "`impl Tr for Foo<[u8; { N }]>`", "`where` clause",
                   "methods of `Foo`, not free functions", "took part in duplicate detection as free functions"):
        assert phrase in entry, phrase
