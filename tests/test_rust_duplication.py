"""Duplicate detection for Rust files (checkers/duplication.py).

- Public free functions (pub, pub(crate), pub(super) fn at module level, inline modules included) of the same name
  in files of different modules are reported as "function name '...'", in both directions; public types (pub
  struct, enum, trait, union and type aliases) likewise, as "class name '...'", each kind against its own kind.
- Methods (impl and trait blocks), functions inside functions, private items, pub(self) and pub(in path) items,
  #[test] functions, items inside #[cfg(test)] modules (or under #![cfg(test)]), test files and generated files take
  no part, either way.
- Files are compared by their module and crate (files[].module, files[].crate), not by their directory: two files of
  one directory are two modules, and the files of different crates of a workspace are compared too.
- While skip_common_names is on, the type names Error, Config, Builder, Options, Args, Cli and Result and the
  function names new, default, main, run and build are skipped; duplication.ignore applies.
- The scan entry of a Rust file records what takes part: exported_functions ([name, ""] for each function) and
  exported_types.
"""
import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker
from headrace.rust_symbols import rust_symbols, takes_part_in_duplicates
from headrace.scanner import ProjectScanner

from _rust_duplication import _write, _dups, _both, _function, _class


def test_rust_is_supported():
    assert DuplicationChecker.supports("rust")


# ---------- 1. What takes part ----------

@pytest.mark.parametrize("visibility", ["pub", "pub(crate)", "pub(super)"])
def test_public_free_functions_of_two_modules_are_reported_both_ways(tmp_path, visibility):
    root = _write(tmp_path, {"src/a.rs": f"{visibility} fn parse() {{}}\n",
                             "src/b.rs": f"\n{visibility} fn parse() {{}}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[(1, _function("parse", "src/b.rs"))]] * 2
    assert _both(guard, "src/b.rs") == [[(2, _function("parse", "src/a.rs"))]] * 2


@pytest.mark.parametrize("item", [
    "fn parse() {}",                                   # private
    "pub(self) fn parse() {}",
    "pub(in crate::a) fn parse() {}",
    "pub struct S;\nimpl S {\n    pub fn parse() {}\n}",           # a method
    "pub trait T {\n    fn parse() {}\n}",                          # a trait's default method
    "pub fn outer() {\n    pub fn parse() {}\n}",                   # a function inside a function
    "#[test]\npub fn parse() {}",
    "#[cfg(test)]\nmod tests {\n    pub fn parse() {}\n}",
    "#![cfg(test)]\npub fn parse() {}",
])
def test_these_functions_take_no_part(tmp_path, item):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n", "src/b.rs": item + "\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []]
    assert _both(guard, "src/b.rs") == [[], []]


def test_a_public_function_of_an_inline_module_takes_part(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n",
                             "src/b.rs": "pub mod inner {\n    pub fn parse() {}\n}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/b.rs") == [[(2, _function("parse", "src/a.rs"))]] * 2


@pytest.mark.parametrize("kind", ["struct Token;", "enum Token { A }", "trait Token {}", "union Token { a: u8 }",
                                  "type Token = u8;"])
def test_public_types_of_two_modules_are_reported_both_ways(tmp_path, kind):
    root = _write(tmp_path, {"src/a.rs": "pub struct Token;\n", "src/b.rs": f"pub {kind}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[(1, _class("Token", "src/b.rs"))]] * 2
    assert _both(guard, "src/b.rs") == [[(1, _class("Token", "src/a.rs"))]] * 2


@pytest.mark.parametrize("item", [
    "struct Token;",
    "pub(self) struct Token;",
    "pub trait T {\n    type Token;\n}",
    "#[cfg(test)]\nmod tests {\n    pub struct Token;\n}",
])
def test_these_types_take_no_part(tmp_path, item):
    root = _write(tmp_path, {"src/a.rs": "pub struct Token;\n", "src/b.rs": item + "\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []]


def test_a_type_and_a_function_of_one_name_do_not_meet(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub struct parse;\n", "src/b.rs": "pub fn parse() {}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []] and _both(guard, "src/b.rs") == [[], []]


def test_test_files_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n", "tests/parse.rs": "pub fn parse() {}\n",
                             "src/a_test.rs": "pub fn parse() {}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []]
    assert _dups(guard.check_file("tests/parse.rs")) == []


def test_generated_files_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub struct Token;\npub fn parse() {}\n",
                             "src/gen.rs": "// @generated by prost-build.\npub struct Token;\npub fn parse() {}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []]
    assert _both(guard, "src/gen.rs") == [[], []]


# ---------- 2. Modules and crates ----------

def test_files_are_compared_by_module_not_by_directory(tmp_path):
    """Two files of one directory are two modules (unlike Go, where one directory is one package)"""
    root = _write(tmp_path, {"src/net/a.rs": "pub fn parse() {}\n", "src/net/b.rs": "pub fn parse() {}\n"})
    assert _both(Headrace(str(root)), "src/net/a.rs") == [[(1, _function("parse", "src/net/b.rs"))]] * 2


def test_a_path_attribute_gives_the_module_of_its_declaration(tmp_path):
    """A file moved by #[path] is compared by the module its mod declaration names (sys), not by its directory"""
    root = _write(tmp_path, {"src/lib.rs": "#[path = \"impl/unix.rs\"]\nmod sys;\npub fn parse() {}\n",
                             "src/impl/unix.rs": "pub fn parse() {}\n"})
    entries = {e["path"]: e for e in Headrace(str(root)).scan_project()["files"]}
    assert entries["src/impl/unix.rs"]["module"] == "sys"
    assert _both(Headrace(str(root)), "src/lib.rs") == [[(3, _function("parse", "src/impl/unix.rs"))]] * 2


def test_the_crates_of_a_workspace_are_compared(tmp_path):
    root = _write(tmp_path, {
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        "crates/core/Cargo.toml": '[package]\nname = "core-lib"\n',
        "crates/core/src/lib.rs": "pub fn parse() {}\npub struct Token;\n",
        "crates/cli/Cargo.toml": '[package]\nname = "cli"\n',
        "crates/cli/src/lib.rs": "pub fn parse() {}\npub struct Token;\n",
    })
    guard = Headrace(str(root))
    assert _both(guard, "crates/core/src/lib.rs") == [[(1, _function("parse", "crates/cli/src/lib.rs")),
                                                       (2, _class("Token", "crates/cli/src/lib.rs"))]] * 2


def test_a_new_file_is_compared_by_the_module_of_its_path(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n"})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/b.rs", "pub fn parse() {}\n")) == [(1, _function("parse", "src/a.rs"))]


def test_the_crate_roots_of_one_package_share_their_module(tmp_path):
    """src/main.rs and src/lib.rs both have the module path of a crate root in the package's crate, so they are not
    compared, whether the checked file is in the scan results or new"""
    root = _write(tmp_path, {"src/main.rs": "pub fn parse() {}\nfn main() {}\n"})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/lib.rs", "pub fn parse() {}\n")) == []
    (root / "src" / "lib.rs").write_text("pub fn parse() {}\n", encoding="utf-8")
    assert _both(Headrace(str(root)), "src/lib.rs") == [[], []]


def test_without_a_project_root_a_new_file_takes_the_module_of_its_path():
    entry = {"path": "src/b.rs", "language": "rust", "module": "b", "crate": "", "functions": ["parse"],
             "exported_functions": [["parse", ""]], "exported_types": []}
    checker = DuplicationChecker("rust")
    assert checker.check("pub fn parse() {}\n", {"files": [entry]}, current_file="src/b/mod.rs") == []
    assert len(checker.check("pub fn parse() {}\n", {"files": [entry]}, current_file="src/c.rs")) == 1


def test_the_checked_content_decides_its_own_names(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n", "src/b.rs": "pub fn other() {}\n"})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/b.rs", "pub fn parse() {}\n")) == [(1, _function("parse", "src/a.rs"))]
    assert _dups(guard.check_new_code("src/a.rs", "fn parse() {}\n")) == []


def test_rust_files_meet_only_rust_files(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\n", "tools/parse.py": "def parse():\n    pass\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.rs") == [[], []]
    assert _dups(guard.check_file("tools/parse.py")) == []


# ---------- 3. Common names and ignore ----------

COMMON_TYPES = ["Error", "Config", "Builder", "Options", "Args", "Cli", "Result"]
COMMON_FUNCTIONS = ["new", "default", "main", "run", "build"]


def test_the_common_names():
    assert DuplicationChecker.RUST_COMMON_TYPE_NAMES == set(COMMON_TYPES)
    assert DuplicationChecker.RUST_COMMON_FUNCTION_NAMES == set(COMMON_FUNCTIONS)


@pytest.mark.parametrize("skip, expected", [(True, 0), (False, len(COMMON_TYPES) + len(COMMON_FUNCTIONS))])
def test_common_names_are_skipped_while_skip_common_names_is_on(tmp_path, skip, expected):
    code = "".join(f"pub struct {name};\n" for name in COMMON_TYPES) + "".join(
        f"pub fn {name}() {{}}\n" for name in COMMON_FUNCTIONS)
    rules = f"duplication:\n  skip_common_names: {str(skip).lower()}\n"
    root = _write(tmp_path, {"src/a.rs": code, "src/b.rs": code}, rules=rules)
    for found in _both(Headrace(str(root)), "src/a.rs"):
        assert len(found) == expected


def test_duplication_ignore_applies(tmp_path):
    rules = "duplication:\n  ignore: ['parse*', 'Tok*']\n"
    root = _write(tmp_path, {"src/a.rs": "pub fn parse_all() {}\npub struct Token;\npub fn keep() {}\n",
                             "src/b.rs": "pub fn parse_all() {}\npub struct Token;\npub fn keep() {}\n"}, rules=rules)
    assert _both(Headrace(str(root)), "src/a.rs") == [[(3, _function("keep", "src/b.rs"))]] * 2


# ---------- 4. Scan entries ----------

def test_one_rule_decides_what_takes_part():
    symbols = rust_symbols("pub fn a() {}\nfn b() {}\npub(crate) fn c() {}\npub struct S;\nimpl S { pub fn m() {} }\n"
                           "#[test]\npub fn t() {}\nstruct P;\npub type Alias = u8;\n")
    assert [f.name for f in symbols.functions if takes_part_in_duplicates(f)] == ["a", "c"]
    assert [t.name for t in symbols.types if takes_part_in_duplicates(t)] == ["S", "Alias"]


def test_the_scan_entry_records_what_takes_part(tmp_path):
    root = _write(tmp_path, {"src/a.rs": "pub fn parse() {}\nfn hidden() {}\npub struct Token;\nenum Private {}\n"
                                         "impl Token { pub fn new() -> Self { Token } }\n",
                             "src/gen.rs": "// @generated\npub fn parse() {}\n"})
    for use_tree_sitter in (False, True):
        scanner = ProjectScanner(root, "rust", gitignore=None)
        scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
        entries = {e["path"]: e for e in scanner.scan()["files"]}
        assert entries["src/a.rs"]["exported_functions"] == [["parse", "", "pub"]]
        assert entries["src/a.rs"]["exported_types"] == [["Token", "", "pub"]]
