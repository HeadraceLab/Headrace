"""CONFIG.md sections 2 to 6 and 11 (layers, naming, generated files, function length, duplicates, the test-file
check and dangerous calls) describe the Rust support the way the code behaves (split out of tests/test_rust_docs.py,
which keeps the GUIDE parts)."""
from headrace import tree_sitter_parser
from headrace.checkers import naming
from headrace.checkers.base import is_test_path
from headrace.checkers.family_test_rules import RUST_TEST_DIR_NAMES
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import RUST_EXEMPT_NAMES, TestCoverageChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.language_table import FAMILY_ROW
from headrace.rule_ui import RuleUI
from headrace.rust_symbols import GENERATED_HEADER_LINES, allows, is_generated_rust

from _rust_docs import (CONFIG, API, OUTSIDE_NOTE, RUST_LINTS, RUST_TEST_NAMES, RUST_COMMON_NAMES, SHELL_MESSAGE,
                        UNREADABLE_NOTE, _section, _cells, _write, _unreleased)
from test_rust_docs import _line


# ---------- CONFIG.md sections 2 and 3 ----------

def test_config_layers_section_covers_rust():
    block = _section(CONFIG, "## 2. Layers (`layers`)")
    target = _line(_section(block, "### Determining the target layer"), "   - Rust `use` paths name")
    for phrase in ("`crate::`", "`self::`", "`super::`", "the longest module prefix that is a file",
                   "`src/a/b.rs` or `src/a/b/mod.rs`", "a member of its workspace", "`[workspace] members`",
                   "a `mod name;` declaration", "`#[path = \"...\"]`", "`[lib]` and `[[bin]]`",
                   "of one of its path dependencies", "is read as `self::child::Item`",
                   "the last segment or the `as` alias of any `use` of the same file that is not a glob, in whatever "
                   "order the statements come",
                   "follows the re-export to the file that defines the name, through up to 8 re-exports",
                   "a re-export of an item of another crate (`pub use serde::Serialize;`) points to no file",
                   "When the file holds a glob `use` or an item-level macro invocation",
                   # The Rust wave (F24 with M1, F26, R5): globs followed to the one module that binds the name, the
                   # paths around inline modules, members linked through the dependency tables
                   "the path follows the globs written at the file's own level to the module that binds the name",
                   "when exactly one such module remains, the path is read on from that module as any path is",
                   "`crate::Thing` points to `src/a.rs` and `crate::deep::D` to `src/a/deep.rs`",
                   "the path points to the file that holds the glob or the macro invocation",
                   "When the file is the library root of a procedural macro crate",
                   "(`mod bsd { mod poll_aio; pub use poll_aio::Aio; }`) points to that module's file",
                   "below an inline module (`mod test { mod commands; }` in `tests/integration.rs`, for "
                   "`tests/test/commands.rs`) points to the file that holds the inline module",
                   "or of a member of its workspace that its package names in a dependency table",
                   "so a member reaches the importing file through the dependency tables of its package",
                   "belongs, with its modules, to the package that declares it",
                   "`proc-macro = true`", "Otherwise the path names nothing found and points to no file",
                   "`macro_rules!` macro", "a `#[macro_export]` macro is a name of its crate root as well",
                   "An `as` alias is the name its `use` declares",
                   "`extern crate x as y;` declares `y` as the crate `x`",
                   "`pub extern crate grep_printer as printer;`",
                   "read the module tree and the `use` paths of the files from disk and follow the same rules"):
        assert phrase in target, phrase
    assert "that names no module of the crate points to no file, and its layer" not in target
    for gone in ("the names an `as` alias gives are not among them", "but not the files' `use` paths",
                 "an earlier `use`"):
        assert gone not in target, gone
    packages = _section(block, "### Forbidden packages")
    entry = _line(packages, "- Rust: ")
    for phrase in ("matched on `::` segments", "`tokio` matches `use tokio::net::TcpStream`",
                   "`std::process` matches `use std::process::Command`", "and leaves `tokio_util` to other entries"):
        assert phrase in entry, phrase
    own = packages[packages.index("in Rust, a path counts as the project's own"):]
    for phrase in ("of one of its path dependencies (a package of the project whether or not it lies in that workspace)",
                   "a child module of the importing file's module", "a type, function, constant, or module the file declares itself",
                   "the last segment or the `as` alias of any `use` of the file"):
        assert phrase in own.split(" When the project's files are unknown")[0], phrase


def test_config_defaults_table_has_the_rust_column():
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    lines = block[block.index("| Item |"):].splitlines()
    header = _cells(lines[0])
    column = header.index("Rust projects")
    rows = {}
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        rows[_cells(line)[0].strip("`")] = _cells(line)[column]
    for item, style in NamingChecker.LANGUAGE_DEFAULTS["rust"].items():
        assert rows[item].startswith(f"`{style}`"), (item, rows[item])


def test_config_naming_section_gives_the_rust_exemptions(tmp_path):
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    rules = _line(block, "- Rust names are taken from the source")
    for lint in RUST_LINTS:
        assert f"`#[allow({lint})]`" in rules, lint
    for phrase in ("`#[expect(...)]`", "`nonstandard_style`", "`warnings`", "on an enclosing item",
                   "`#![allow(...)]`", "`src/lib.rs` first, then `src/main.rs`", "members of trait impls",
                   "items in `extern` blocks", "`#[no_mangle]`", "reported as `class name '...'`"):
        assert phrase in rules, phrase
    assert allows(["warnings"], naming._RUST_FUNCTION_LINT) and allows(["nonstandard_style"], naming._RUST_CLASS_LINT)
    exempt = _line(block, "- Exempt: files whose stem is")
    assert all(f"`{stem}.rs`" in exempt for stem in FAMILY_ROW["rust"].exempt_file_stems)
    # The crate-level allow is read from the crate root
    _write(tmp_path, {"Cargo.toml": "[package]\nname = \"app\"\n", "src/lib.rs": "#![allow(non_snake_case)]\n"})
    checker = NamingChecker({}, "rust", tmp_path)
    assert checker.check("fn BadName() {}\n", "src/util.rs") == []
    assert [v.message for v in NamingChecker({}, "rust").check("fn BadName() {}\n", "src/util.rs")] == [
        "function name 'BadName' does not follow the naming convention"]


def test_config_describes_generated_rust_files():
    block = _section(CONFIG, "### Generated Rust files")
    assert (f"`// @generated` or `DO NOT EDIT` (in any case) in a comment within its first {GENERATED_HEADER_LINES} "
            "lines") in block
    for note in GENERATED_FILE_SKIPS:
        assert f'"{note}"' in block, note
    assert "layer dependencies and forbidden patterns still run" in block
    assert is_generated_rust("// This file is @generated by prost-build.\npub struct A {}\n")
    assert is_generated_rust("/* DO NOT EDIT */\nfn a() {}\n")
    assert not is_generated_rust('fn a() { let s = "DO NOT EDIT"; }\n')
    assert not is_generated_rust("\n" * GENERATED_HEADER_LINES + "// @generated\n")


def test_rust_standard_template_reads_the_defaults(tmp_path):
    entry = _line(_unreleased("Changed"), "- The `rust_standard` template")
    assert "reads the Rust naming defaults" in entry
    assert RuleUI(str(tmp_path)).get_template_config("rust_standard")["naming"] == NamingChecker.default_naming("rust")


# ---------- CONFIG.md sections 4 to 6 ----------

def test_config_size_section_covers_rust():
    block = _section(CONFIG, "## 4. Size limits (`size`)")
    lengths = _line(block, "- **Function length (lines)**:")
    for phrase in ("For Rust, the `fn` items the Rust rules recognize", "from the line of `fn` to the closing brace",
                   "attributes excluded", f'"{UNREADABLE_NOTE}"'):
        assert phrase in lengths, phrase
    containers = _line(block, "- **Container and leaf functions**:")
    assert "Every Rust function is a leaf as well" in containers


def test_config_size_section_quotes_the_rust_install_note():
    """Needs the tree-sitter work of the milestone (the Rust sentences of core.FUNCTION_LENGTH_SKIPS)"""
    from headrace.core import function_length_skip
    note = function_length_skip("Rust", tree_sitter_parser.NOT_INSTALLED)
    assert f'`{note}`' in _line(_section(CONFIG, "## 4. Size limits (`size`)"), "- **Function length (lines)**:")
    assert f'`{note}`' in _section(API, "### CheckResult")
    assert function_length_skip("Rust", tree_sitter_parser.UNREADABLE, 2).replace("2", "N") == UNREADABLE_NOTE


def test_config_duplicates_section_covers_rust():
    block = _section(CONFIG, "## 5. Duplicate detection (`duplication`)")
    rule = _line(block, "- Rust: ")
    for phrase in ("public free functions", "public types", "in files of different modules",
                   "the crates of a workspace are compared with each other", "Methods", "private items",
                   "`#[test]` functions",
                   # L10, L15: unions and type aliases take part; pub(self) and pub(in path) do not
                   "the `struct`, `enum`, `union`, and `trait` declarations and type aliases",
                   "items declared `pub(self)` or `pub(in path)` take no part",
                   # L21: one workspace at a time; a package without a library is compared within itself
                   "a package outside any workspace is a workspace of its own",
                   "separate workspaces of one repository are not compared with each other",
                   "a package without a library (binaries only) is compared within itself",
                   # M11, narrowed in R3: only mutually exclusive predicates part two sibling modules
                   "sibling modules under `#[cfg(...)]` attributes with mutually exclusive predicates",
                   # Review round 2 (M1, M4, M6): different values of one platform key
                   "two different values of one platform key (one of the single-valued keys `target_os`, "
                   "`target_family`, with `unix` and `windows` read as its values, `target_arch`, `target_env`, "
                   "`target_pointer_width`, `target_endian`, and `target_vendor`; an `any(...)` counts when each of "
                   "its alternatives does, an `all(...)` when one of its conjuncts does)",
                   "a predicate `X` and `not(X)`, features included",
                   "predicates of different keys hold together (`unix` and `target_os = \"linux\"`, `target_os` and "
                   "`target_arch`, `windows` and `target_env = \"msvc\"` all hold on one machine), so their modules "
                   "are compared",
                   "a pair where one module alone is gated, or both carry the same predicate, is compared",
                   "so is a pair under two different feature predicates, since Cargo features add up",
                   # L19, L20
                   "items under `#[cfg(doctest)]`", "`mod sealed { pub trait Sealed {} }`",
                   "a file that a `mod name;` declaration whose `#[cfg(...)]` requires `test`"):
        assert phrase in rule, phrase
    assert "the restricted forms such as `pub(crate)` included" not in rule
    assert f"for Rust: {RUST_COMMON_NAMES}" in _line(block, "| `skip_common_names` |")


def test_config_test_file_section_covers_rust(tmp_path):
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert "`.rs` for Rust" in _line(block, "- **Which files are checked**")
    exempt = _line(block, "- **Files that do not require tests**")
    for name in sorted(RUST_EXEMPT_NAMES):
        assert f"`{name}`" in exempt, name
    assert "files under `src/bin`, `examples`, or `benches`" in exempt
    test_files = _line(block, "- **What counts as a test file**")
    assert all(f"`{name}`" in test_files for name in sorted(RUST_TEST_DIR_NAMES))
    assert "before any `src` component" in test_files
    assert is_test_path("tests/api.rs") and is_test_path("src/store_test.rs") and not is_test_path("src/tests/a.rs")
    names = _line(block, "  - Rust: ")
    for name in RUST_TEST_NAMES:
        assert f"`{name}`" in names, name
    assert "a `#[test]` function or a `#[cfg(test)]` module" in names
    assert "`tests/server.rs` for `server.rs`" in _line(block, "- **Suggested test file**")
    assert TestCoverageChecker.example_test_name("server.rs") == "tests/server.rs"
    # Behaviour: inline tests, an integration test, and a file with neither
    _write(tmp_path, {"Cargo.toml": "[package]\nname = \"app\"\n",
                      "src/inline.rs": "pub fn a() {}\n\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn t() {}\n}\n",
                      "src/server.rs": "pub fn serve() {}\n", "tests/server.rs": "#[test]\nfn serves() {}\n",
                      "src/bare.rs": "pub fn b() {}\n", "src/lib.rs": "mod inline;\n"})
    checker = TestCoverageChecker(tmp_path, "rust", {"enabled": True}, gitignore=None)
    assert [rel for rel in ("src/inline.rs", "src/server.rs", "src/bare.rs", "src/lib.rs") if checker.check(rel)] == [
        "src/bare.rs"]


def test_config_patterns_section_covers_rust():
    block = _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")
    assert f'`{OUTSIDE_NOTE}`' in block
    shell = _line(block, "- a `Command::new` whose program is a shell")
    system = _line(block, "- `libc::system(...)`:")
    assert f"`{SHELL_MESSAGE}`" in block
    # The names, suggestions, shells, flags and Command types of the checker (patterns.py)
    from headrace.checkers.patterns import (_GO_SHELL_FLAGS, _GO_SHELLS, _RUST_COMMAND_TYPES, _RUST_SUGGESTIONS,
                                          ForbiddenPatternChecker)
    for line, name in ((shell, "Command with a shell"), (system, "libc::system")):
        assert f'reported as `{name}`, with the suggestion "{_RUST_SUGGESTIONS[name]}"' in line, name
    assert all(f"`{s}`" in shell for s in _GO_SHELLS) and all(f"`{f}`" in shell for f in _GO_SHELL_FLAGS)
    assert all(f"`{t}`" in shell for t in _RUST_COMMAND_TYPES)
    found = ForbiddenPatternChecker({"dangerous_calls": True}).check(
        'use std::process::Command;\nfn f(s: &str) { unsafe { libc::system(s.as_ptr()); } '
        'let mut c = Command::new("bash");\n c.args(["/C", s]); }\n', "rust")
    assert sorted((v.line, v.message, v.suggestion) for v in found) == [
        (2, SHELL_MESSAGE, _RUST_SUGGESTIONS["Command with a shell"]),
        (2, "forbidden pattern 'libc::system': dangerous call", _RUST_SUGGESTIONS["libc::system"])]
    assert "`unsafe` blocks are a language feature, not dangerous calls" in block
