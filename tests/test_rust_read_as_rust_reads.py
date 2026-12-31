"""Rust read as Rust reads it (design K13, line L7; ledger 14-8, 14-9, 14-14, 14-18 and N-196): the tests of
the line beside its rows of the conformance table (tests/conformance/recognized_forms_rust.py).

- 14-8: a comment inside an attribute is whitespace, as rustc's lexer reads it: it allows no lint, names no cfg word,
  and two modules are exclusive only by what their predicates say outside comments; a cfg string is read by its
  decoded value (the lead's ruling of 2026-12-23 on line L7, item 9).
- 14-9: a visibility pub(...) is read to the ) that closes it, across lines and at any length.
- 14-10, not in this version: the initializer of a const or static item is passed whole; the row stays open.
- 14-14: an inner #![allow(...)] in a plain brace block stays in that block.
- 14-18: a TOML basic string of Cargo.toml is decoded by TOML's escapes (a fact of the manifest, not of a source
  file: a test of its own on the manifest's reader, the lead's ruling, item 3).
- N-196: the value of #[path = "..."] is decoded by the one decoder of Rust string literals.

Every test that says "no finding" or "not recorded" has a twin that says it is found or recorded."""
import re
from pathlib import Path

import pytest

from conformance import lexical_forms  # noqa: F401  (the frame module first: it gathers the family files)
from conformance import recognized_forms

from headrace import Headrace
from headrace.cargo_toml import _TomlReader, parse_manifest
from headrace.rust_attributes import _attribute_info, cfg_predicate
from headrace.rust_cfg import _cfg_names_test, cfg_mutually_exclusive, cfg_requires_test
from headrace.rust_symbols import rust_symbols

from _rust_duplication import _both, _function, _write

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
LINE_IDS = ("14-8", "14-9", "14-14", "14-18", "N-196")  # 14-10 stays open: its rows are known exceptions


# ---------- the frame: no row of the line is left a known exception ----------

def test_no_row_of_the_line_is_left_a_known_exception():
    """Design K13, "New work, known exceptions": in the same change as its mend, the family's known-exception rows
    flip to the language's reading and their notes go"""
    left = [row.name for row in recognized_forms.family_module("rust").ROWS if "known exception" in row.note
            and any(re.search(rf"\b{re.escape(id_)}\b", row.note) for id_ in LINE_IDS)]
    assert left == []


# ---------- 14-8: comments inside attributes ----------

def test_a_lint_inside_a_comment_of_an_allow_is_no_lint():
    assert _attribute_info("allow(dead_code /*, non_snake_case, */)")[1] == ["dead_code"]
    assert _attribute_info("allow(dead_code, // non_snake_case\n)")[1] == ["dead_code"]
    # the twin: written outside a comment, the lint is allowed
    assert _attribute_info("allow(dead_code, non_snake_case)")[1] == ["dead_code", "non_snake_case"]


def test_the_reason_of_an_allow_is_no_lint_whatever_its_string_holds():
    """Check k13l7-4: the list of an allow or expect is read from the masked text (design K13 :319-320, "attribute
    structure read from the masked text"), so a parenthesis in the string of its reason does not end the list, and
    reason = "..." is no lint name"""
    assert _attribute_info('allow(non_snake_case, reason = "see (1)")')[1] == ["non_snake_case"]
    assert _attribute_info('expect(non_snake_case, reason = "a, b")')[1] == ["non_snake_case"]
    # the twin: a reason with no parenthesis, and no reason
    assert _attribute_info('allow(non_snake_case, reason = "plain")')[1] == ["non_snake_case"]
    assert _attribute_info("allow(non_snake_case)")[1] == ["non_snake_case"]


def test_a_cfg_word_inside_a_comment_is_no_part_of_the_predicate():
    assert cfg_predicate(['cfg(unix /*, not(feature = "x"), */)']) == "unix"
    assert cfg_predicate(["cfg(/* a /* nested */ comment */ windows)"]) == "windows"
    # the twin: written outside a comment, the words are the predicate
    assert cfg_predicate(['cfg(all(unix, not(feature = "x")))']) == 'all(unix,not(feature="x"))'


def test_test_inside_a_comment_of_a_cfg_names_no_test():
    assert _cfg_names_test("cfg(unix /* test */)") is False
    assert cfg_requires_test("cfg(all(unix /*, test */))") is False
    assert _attribute_info("cfg(unix /* test */)")[2] is False
    # the twin: a test written outside a comment
    assert _cfg_names_test("cfg(any(unix, test))") is True
    assert cfg_requires_test("cfg(all(unix, test))") is True


def test_an_allow_in_a_comment_does_not_silence_naming_and_its_twin_does(tmp_path):
    files = {"src/lib.rs": "mod a;\nmod b;\n",
             "src/a.rs": "#[allow(dead_code /*, non_snake_case, */)]\npub fn BadName() {}\n",
             "src/b.rs": "#[allow(dead_code, non_snake_case)]\npub fn OtherName() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert [v.message for v in guard.check_file("src/a.rs").violations if v.type == "naming"] == [
        "function name 'BadName' does not follow the naming convention"]
    assert [v.message for v in guard.check_file("src/b.rs").violations if v.type == "naming"] == []


def test_a_cfg_word_in_a_comment_does_not_make_two_modules_exclusive(tmp_path):
    """The ledger's form: #[cfg(unix /*, not(feature = "x"), */)] beside #[cfg(feature = "x")] can hold together
    (unix and the feature), so the same function in both modules is a duplicate (the lead's ruling, item 14)"""
    files = {"src/lib.rs": '#[cfg(unix /*, not(feature = "x"), */)]\nmod a;\n#[cfg(feature = "x")]\nmod b;\n',
             "src/a.rs": "pub fn parse() {}\n", "src/b.rs": "pub fn parse() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/a.rs") == [[(1, _function("parse", "src/b.rs"))]] * 2


def test_two_modules_whose_predicates_exclude_each_other_outside_comments_are_not_compared(tmp_path):
    """The twin of the test above: written outside a comment, not(feature = "x") excludes feature = "x\""""
    files = {"src/lib.rs": '#[cfg(all(unix, not(feature = "x")))]\nmod a;\n#[cfg(feature = "x")]\nmod b;\n',
             "src/a.rs": "pub fn parse() {}\n", "src/b.rs": "pub fn parse() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/a.rs") == [[], []]


def test_a_cfg_string_is_read_by_its_decoded_value():
    """Item 9 of the lead's ruling: the cfg string values ask the one decoder, so "li\\x6eux" is "linux\""""
    escaped = cfg_predicate(['cfg(target_os = "li\\x6eux")'])
    assert escaped == 'target_os="linux"'
    assert cfg_mutually_exclusive(escaped, cfg_predicate(['cfg(target_os = "linux")'])) is False
    assert cfg_mutually_exclusive(escaped, cfg_predicate(['cfg(target_os = "windows")'])) is True
    assert cfg_predicate(['cfg(feature = r"x")']) == 'feature="x"'


def test_two_modules_under_one_platform_value_written_two_ways_are_compared(tmp_path):
    files = {"src/lib.rs": '#[cfg(target_os = "li\\x6eux")]\nmod a;\n#[cfg(target_os = "linux")]\nmod b;\n'
                           '#[cfg(target_os = "\\u{77}indows")]\nmod c;\n',
             "src/a.rs": "pub fn parse() {}\n", "src/b.rs": "pub fn parse() {}\n", "src/c.rs": "pub fn load() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/a.rs") == [[(1, _function("parse", "src/b.rs"))]] * 2
    entry = next(e for e in guard.project_map["files"] if e["path"] == "src/lib.rs")
    assert entry["gated_modules"] == [["a", 'target_os="linux"', False], ["b", 'target_os="linux"', False],
                                      ["c", 'target_os="windows"', False]]


def test_the_attribute_texts_stay_as_written():
    """Item 8 of the lead's ruling: only the facts read from an attribute change; its text is kept as written"""
    function = rust_symbols("#[allow(dead_code /*, non_snake_case, */)]\nfn BadName() {}\n").functions[0]
    assert function.attributes == ("allow(dead_code /*, non_snake_case, */)",)
    assert "non_snake_case" not in function.allowed


# ---------- 14-9: a visibility across lines, at any length ----------

def test_a_visibility_across_lines_is_read():
    symbols = rust_symbols("pub(\n    crate\n) fn BadNameE() {}\n")
    assert [(f.name, f.visibility) for f in symbols.functions] == [("BadNameE", "pub(crate)")]


def test_a_visibility_longer_than_two_hundred_characters_is_read():
    path = "::".join(["segment"] * 40)
    symbols = rust_symbols(f"pub(in crate::{path}) struct Long;\npub(crate) fn short() {{}}\n")
    assert [t.name for t in symbols.types] == ["Long"]
    assert symbols.types[0].visibility == f"pub(in crate::{path})"
    # the twin: a visibility on one short line, read as before
    assert [(f.name, f.visibility) for f in symbols.functions] == [("short", "pub(crate)")]


def test_no_window_is_left_in_the_visibility():
    from headrace import rust_walk
    assert "{1,200}" not in rust_walk._VISIBILITY


# The spellings of one visibility, each over three lines so that no line number tells them apart: on one line, and across
# lines; and one longer than 200 characters, on one line and across lines
_LONG = "in crate::" + "::".join(["segment"] * 40)
SPELLINGS = {"across-lines": ("\n\npub(crate) ", "pub(\n    crate\n) "),
             "long": (f"\n\npub({_LONG}) ", f"pub(\n    {_LONG}\n) ")}
# An item with that visibility put before it -> (what stands before its visibility, the item, the names its naming
# findings name): what the item holds is read as the item holds it (j5o-1, j5o-x1, j5o-2)
SPELLED = {
    "const": ("", "const badConst: () = { use tokio::T; fn BadName() {} };\n", ["badConst"]),
    "static": ("", "static badStatic: () = { use tokio::T; fn BadName() {} };\n", ["badStatic"]),
    "enum": ("", "enum bad_enum { A = { use tokio::T; fn BadName() {} 0 } }\n", ["bad_enum"]),
    "type-alias": ("", "type bad_alias = [u8; { use tokio::T; fn BadName() {} 1 }];\n", ["bad_alias"]),
    "fn": ("", "fn BadOuter() { fn BadName() {} }\n", ["BadOuter", "BadName"]),
    "fn-under-an-allow": ("#[allow(non_snake_case)]\n", "fn BadOuter() { fn BadName() {} }\n", [])}


@pytest.mark.parametrize("one_line, across", SPELLINGS.values(), ids=SPELLINGS)
@pytest.mark.parametrize("before, item, named", SPELLED.values(), ids=SPELLED)
def test_an_item_is_read_the_same_however_its_visibility_is_spelled(tmp_path, before, item, named, one_line, across):
    """The walker's records, the scan entry's lists and the findings of an item whose visibility spans lines equal those
    of the same item on one line; the names say what the findings are"""
    def read(name, visibility):
        code = before + visibility + item + "fn after() {}\n"
        guard = Headrace(str(_write(tmp_path / name, {"src/lib.rs": code}, "forbidden_packages: [tokio]\n")))
        entry = next(entry for entry in guard.project_map["files"] if entry["path"] == "src/lib.rs")
        lists = {key: entry.get(key) for key in ("functions", "classes", "constants", "modules", "exported_functions",
                                                 "exported_types", "top_names")}
        findings = [(v.type, v.severity, v.line, v.message) for v in guard.check_file("src/lib.rs").violations]
        return rust_symbols(code), lists, findings
    spelled, plain = read("across", across), read("one-line", one_line)
    assert spelled == plain
    assert [message.split("'")[1] for kind, _, _, message in plain[2] if kind == "naming"] == named
    assert [kind for kind, _, _, _ in plain[2] if kind != "naming"] == []


# ---------- 14-10, not in this version: the initializer of a const or static item is passed whole ----------

def test_the_items_of_an_initializer_s_block_are_not_recorded():
    """14-10, not in this version: the methods of const _: () = { impl F { pub fn f() {} } }; are not recorded, nor is
    any other item of an initializer's block (a pin of the reading the row leaves; the row stays open until a block has
    a scope of its own); the constant is, and so is the item after it"""
    code = ("const _: () = {\n    impl F {\n        pub fn f() {}\n    }\n};\n"
            "static S: () = {\n    fn in_static() {}\n    use a::b;\n    extern crate c;\n    struct T;\n"
            "    macro_rules! made { () => {} }\n    const INNER: u8 = 1;\n    #[cfg(test)]\n    mod local { fn deep() {} }\n"
            "    #[path = \"x.rs\"]\n    mod file;\n};\n"
            "const N: usize = {\n    fn helper() -> usize { 1 }\n    helper()\n};\n"
            "mod after { fn last() {} }\n")
    symbols = rust_symbols(code)
    assert [(f.name, f.scope) for f in symbols.functions] == [("last", ("after",))]
    assert [c.name for c in symbols.constants] == ["S", "N"]
    assert [m.name for m in symbols.modules] == ["after"]
    assert (symbols.types, symbols.imports, symbols.macros, symbols.extern_crates) == ([], [], (), ())
    assert symbols.has_tests is False


def test_a_const_without_a_block_still_ends_at_its_semicolon():
    """The twin: an initializer with brackets and no block records nothing but the constant, and the item after it"""
    symbols = rust_symbols("const A: [u8; 4] = [0; 4];\nconst B: (u8, u8) = (1, 2);\nfn after() {}\n")
    assert [c.name for c in symbols.constants] == ["A", "B"]
    assert [f.name for f in symbols.functions] == ["after"]


@pytest.mark.parametrize("code", [
    # macro input: a const with no ; before the next item, whose own ; ends what is passed
    "m! { const A: T = { 1 } use x::y; pub mod foo { pub mod bar { pub fn far() {} } } }\n",
    # the file level, the ; of the const missing (rustc refuses the file)
    "const A: T = T { a: 1 }\nuse x::y;\npub mod foo { pub mod bar { pub fn far() {} } }\n"],
    ids=["macro-input", "file-level"])
def test_a_module_after_a_const_without_its_semicolon_is_recorded(code):
    """j5n-1: the const's initializer was taken for open to the end of the block around it, and the module inside a
    later module was passed whole with its items"""
    symbols = rust_symbols(code)
    assert [m.name for m in symbols.modules] == ["foo", "foo::bar"]
    assert [(f.name, f.scope) for f in symbols.functions] == [("far", ("foo", "bar"))]


def test_a_use_of_a_local_module_in_an_initializer_s_block_is_no_forbidden_package(tmp_path):
    """j5n-2: the tokio of the block is a module local to it, and was reported as the package of that name"""
    files = {"src/lib.rs": "const _: () = { mod tokio { pub struct T; } use tokio::T; };\n",
             "src/real.rs": "use tokio::T;\n"}
    guard = Headrace(str(_write(tmp_path, files, "forbidden_packages: [tokio]\n")))

    def named(rel):
        return [v.line for v in guard.check_file(rel).violations if "tokio" in v.message]
    assert named("src/lib.rs") == []
    # the twin: the package itself, used at file level
    assert named("src/real.rs") == [1]


def test_a_use_in_an_initializer_s_block_binds_no_name_for_the_file(tmp_path):
    """j5n-x1: crate::T is the T of other, which the file's glob re-exports; the T that a use in the block binds is local
    to the block, and took the edge away"""
    lib = "mod other;\nmod user;\npub use other::*;\n"
    files = {"src/other.rs": "pub struct T;\n", "src/user.rs": "use crate::T;\n"}
    for name, local in (("with", "const _: () = { mod p { pub struct T; } use p::T; };\n"), ("without", "")):
        guard = Headrace(str(_write(tmp_path / name, {**files, "src/lib.rs": lib + local})))
        edges = set(guard._checker.file_import_edges(guard.project_map))
        assert {to for source, to in edges if source == "src/user.rs"} == {"src/other.rs"}, name


# ---------- a mod inside the block of an initializer decides for no module of the file (j5m-1, j5m-x1) ----------

WIDE = "pub mod wide { pub fn far() {} }\n"
# A private module of the same name, local to a block of an initializer: no path outside the block names it
LOCAL = {"const": "const _: () = { mod wide {} };\n",
         "static": "static S: () = { mod wide {} };\n",
         "nested-block": "const _: () = { { mod wide {} } };\n",
         "block-in-parentheses": "const _: u8 = id({ mod wide {} 1 });\n",
         "fn-in-the-block": "const _: () = { fn g() { mod wide {} } };\n",
         "const-in-the-block": "const _: () = { const N: () = { mod wide {} }; mod wide {} };\n"}


def _exported(guard, rel):
    return next(entry for entry in guard.project_map["files"] if entry["path"] == rel)["exported_functions"]


def _two_crates(tmp_path, code, rules=""):
    """A workspace of two library crates: a declares wide::far, and b is code"""
    files = {"Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
             "a/Cargo.toml": '[package]\nname = "a"\n', "a/src/lib.rs": WIDE,
             "b/Cargo.toml": '[package]\nname = "b"\n', "b/src/lib.rs": code}
    return Headrace(str(_write(tmp_path, files, rules)))


@pytest.mark.parametrize("level", ["", "error"], ids=["the-default-level", "error"])
@pytest.mark.parametrize("local", LOCAL.values(), ids=LOCAL)
def test_a_mod_in_an_initializer_s_block_takes_no_duplicate_finding_away(tmp_path, local, level):
    """j5m-1: the private wide of the block decided for the pub wide of the file, so far left the duplicate check"""
    guard = _two_crates(tmp_path, WIDE + local, f"duplication:\n  severity: {level}\n" if level else "")
    for rel, other in (("a/src/lib.rs", "b/src/lib.rs"), ("b/src/lib.rs", "a/src/lib.rs")):
        assert _both(guard, rel) == [[(1, _function("far", other))]] * 2
        assert [v.severity for v in guard.check_file(rel).violations if v.type == "duplication"] == [level or "warning"]
    assert _exported(guard, "b/src/lib.rs") == [["far", "wide", "pub"]]


def test_the_twin_a_private_module_of_the_file_itself_still_takes_its_items_out(tmp_path):
    guard = _two_crates(tmp_path, "mod wide { pub fn far() {} }\nconst _: () = { pub mod wide {} };\n")
    assert _exported(guard, "b/src/lib.rs") == []
    assert _both(guard, "a/src/lib.rs") == _both(guard, "b/src/lib.rs") == [[], []]


@pytest.mark.parametrize("kind", ["const _", "static S"])
def test_a_mod_in_an_initializer_s_block_leaves_a_test_only_file_test_only(tmp_path, kind):
    """j5m-x1: the m of the block, under no cfg, took the test gate off the children of the file's #[cfg(test)] m"""
    local = f"{kind}: () = {{ mod m {{}} }};\n"
    files = {"src/lib.rs": "#[cfg(test)]\nmod m { mod n; }\nmod other;\n" + local,
             "src/m/n.rs": "pub fn parse() {}\n", "src/other.rs": "pub fn parse() {}\n"}
    guard = Headrace(str(_write(tmp_path / "gated", files)))
    entry = next(entry for entry in guard.project_map["files"] if entry["path"] == "src/lib.rs")
    assert entry.get("gated_modules") == [["m::n", "", True]]
    assert _both(guard, "src/m/n.rs") == _both(guard, "src/other.rs") == [[], []]
    # the twin: without the cfg the file is product code, and the finding is there
    files["src/lib.rs"] = "mod m { mod n; }\nmod other;\n" + local
    guard = Headrace(str(_write(tmp_path / "ungated", files)))
    assert _both(guard, "src/m/n.rs") == [[(1, _function("parse", "src/other.rs"))]] * 2


def test_a_mod_in_a_function_s_body_is_recorded_as_before(tmp_path):
    """A pin (green on main by intent), not a rule: the walker has no reading of local modules yet, so a mod in a
    function's body still decides for the module of its name in the file (fault N-255, kept)"""
    code = WIDE + "fn g() { mod wide {} }\n"
    assert [m.name for m in rust_symbols(code).modules] == ["wide", "wide"]
    guard = _two_crates(tmp_path, code)
    assert _exported(guard, "b/src/lib.rs") == []
    assert _both(guard, "b/src/lib.rs") == [[], []]


# ---------- 14-14: an inner allow stays in its block ----------

def test_an_inner_allow_in_a_macro_s_braces_does_not_reach_the_file():
    symbols = rust_symbols("m! {\n    #![allow(non_snake_case)]\n}\n\nfn BadName() {}\n")
    assert symbols.file_allowed == ()
    assert [f.allowed for f in symbols.functions] == [()]


def test_an_inner_allow_in_a_block_holds_in_that_block_only():
    code = ("fn outer() {\n    {\n        #![allow(non_snake_case)]\n        fn Inner() {}\n    }\n"
            "    fn Later() {}\n}\n")
    symbols = rust_symbols(code)
    assert {f.name: f.allowed for f in symbols.functions} == {
        "outer": (), "Inner": ("non_snake_case",), "Later": ()}


def test_an_inner_allow_at_the_top_of_the_file_holds_for_the_file():
    """The twin: an inner attribute of the file itself applies to the whole file"""
    symbols = rust_symbols("#![allow(non_snake_case)]\n\nfn BadName() {}\n")
    assert symbols.file_allowed == ("non_snake_case",)


# ---------- N-196: the #[path] value decoded ----------

def test_the_path_value_is_decoded():
    """The ledger's example: #[path = "a\\"b.rs"] names a"b.rs, not a\\"""
    assert _attribute_info('path = "a\\"b.rs"')[3] == 'a"b.rs'
    assert _attribute_info('path = "gen\\x2fx.rs"')[3] == "gen/x.rs"
    assert _attribute_info('path = "\\u{67}en/x.rs"')[3] == "gen/x.rs"
    assert _attribute_info('path = "dir\\\\x.rs"')[3] == "dir\\x.rs"
    assert _attribute_info('path = r#"a"b.rs"#')[3] == 'a"b.rs'
    assert _attribute_info('path = "long\\\n      name.rs"')[3] == "longname.rs"
    # the twin: a value with no escape is read as written
    assert _attribute_info('path = "plain.rs"')[3] == "plain.rs"


def test_an_escape_rustc_refuses_is_kept_as_written():
    """A pin (green on main by intent): rustc refuses such a file; the reader neither drops nor invents a character"""
    assert _attribute_info('path = "a\\qb.rs"')[3] == "a\\qb.rs"
    assert _attribute_info('path = "a\\x80.rs"')[3] == "a\\x80.rs"


def test_a_decoded_path_inside_the_project_is_followed_and_one_that_leaves_it_is_not(tmp_path):
    """The designer's "Rust #[path] outside the project not read", holds for the decoded value: the lints of the
    declaration reach the file a decoded path names inside the project, and not a file a path names by leaving it"""
    files = {"src/lib.rs": ('#[path = "\\x67en/x.rs"]\n#[allow(non_snake_case)]\nmod x;\n'
                            '#[path = "\\x2e\\x2e/\\x2e\\x2e/proj/src/far/y.rs"]\n#[allow(non_snake_case)]\nmod y;\n'),
             "src/gen/x.rs": "pub fn PathFn() {}\n",
             "src/far/y.rs": "pub fn FarFn() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))

    def naming(rel):
        return [v.message for v in guard.check_file(rel).violations if v.type == "naming"]
    assert naming("src/gen/x.rs") == []
    assert naming("src/far/y.rs") == ["function name 'FarFn' does not follow the naming convention"]


# ---------- item 10: the sites that read a Rust string literal's value ----------

def _family_modules():
    return sorted([*SRC.glob("rust_*.py"), SRC / "scan_entries" / "rust.py",
                   SRC / "checkers" / "dangerous_calls" / "rust.py"])


def test_every_site_that_reads_a_rust_string_value_asks_the_one_decoder():
    from conformance.lexical_forms_rust import VALUE_SITES
    for module, functions in VALUE_SITES.items():
        text = (SRC / module).read_text(encoding="utf-8")
        for name in functions:
            found = re.search(rf"^def {name}\(.*?(?=^\S)", text, re.M | re.S)
            assert found is not None and "rust_string_value(" in found.group(), (module, name)


def test_the_lines_that_spell_a_string_s_contents_are_listed():
    """A pin (green on main by intent; a list that only shrinks): a line of the Rust family that reads the contents of a string literal by a class of its own ([^") is listed
    with why it reads no value the decoder should give (rust_lints.py reads TOML, not Rust, and is not counted here)"""
    from conformance.lexical_forms_rust import NOT_VALUES
    found = {}
    for path in _family_modules():
        if path.name == "rust_lints.py":
            continue
        count = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if '[^"' in line)
        if count:
            found[path.relative_to(SRC).as_posix()] = count
    assert found == NOT_VALUES


def test_the_refusal_takes_no_value_from_a_literal_with_an_escape():
    """A pin (green on main by intent): design K13 1.1, "the three refusals stay refusals\""""
    from headrace.checkers.dangerous_calls.rust import _rust_literal
    assert _rust_literal('"a\\x41"') is None
    assert _rust_literal('"plain"') == "plain"


# ---------- 14-18: Cargo.toml strings, as TOML reads them ----------

def _values(text):
    return {key: value for _, _, items in _TomlReader(text).tables() for key, value in items.items()}


def test_a_toml_basic_string_s_escapes_are_decoded():
    values = _values('a = "x\\ny"\nb = "tab\\there"\nc = "\\u0062"\nd = "\\U0001F600"\ne = "q\\"uote"\nf = "b\\\\s"\n')
    assert values == {("a",): "x\ny", ("b",): "tab\there", ("c",): "b", ("d",): "\U0001F600", ("e",): 'q"uote',
                      ("f",): "b\\s"}


def test_the_package_name_is_its_decoded_value():
    assert parse_manifest('[package]\nname = "my\\u002dcrate"\n')["name"] == "my_crate"
    # the twin: a name with no escape, read as written
    assert parse_manifest('[package]\nname = "my-crate"\n')["name"] == "my_crate"


def test_a_multi_line_basic_string_is_decoded_and_a_literal_string_is_not():
    values = _values('a = """\nline\\none"""\nb = """joined \\\n    here"""\nc = \'raw\\n\'\nd = \'\'\'\nraw\\n\'\'\'\n'
                     'e = """two ""quotes"""""\n')
    assert values == {("a",): "line\none", ("b",): "joined here", ("c",): "raw\\n", ("d",): "raw\\n",
                      ("e",): 'two ""quotes""'}


def test_an_escape_toml_does_not_have_makes_the_line_unreadable():
    """TOML 1.0 has no \\q: the line is one the reader cannot read and is skipped, as any such line is; the next
    line is read"""
    assert _values('a = "x\\qy"\nb = "ok"\n') == {("b",): "ok"}


def test_name_workspace_true_gives_no_package_name():
    """A pin (green on main by intent): name.workspace = true is no valid Cargo (cargo metadata: "invalid type: map, expected a string"; the keys a
    package inherits from its workspace do not include name): nothing is mended for it, and the package has no name"""
    assert parse_manifest('[package]\nname.workspace = true\n')["name"] == ""
