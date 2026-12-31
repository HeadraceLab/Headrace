"""The test-file check for Rust.

Rust tests live inline (#[cfg(test)] mod tests { #[test] fn ... }) or under tests/ (integration tests, each file a
crate). A Rust source file counts as tested when it holds tests itself (a #[test] function or a #[cfg(test)] module,
inline or declared: has_tests of rust_symbols, read from the content the check is given), when a test file named
after it exists (tests/<stem>.rs, or <stem>_test.rs / <stem>_tests.rs in its own directory or a test directory), or
when test_presence.patterns names one. lib.rs, main.rs, mod.rs and build.rs, and the files below src/bin and examples,
need no test. Files below tests/ and benches/ (outside src) and files named <stem>_test.rs or <stem>_tests.rs are
test files; a module directory named test or tests below src is main code.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a rust file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["rust"])

PLAIN = "pub fn parse(input: &str) -> u32 { input.len() as u32 }\n"
INLINE = PLAIN + "\n#[cfg(test)]\nmod tests {\n    use super::*;\n\n    #[test]\n    fn parses() { assert_eq!(parse(\"a\"), 1); }\n}\n"
MISSING = (MISSING_MESSAGE, "consider adding a test file (for example tests/parser.rs), or name the project's test files in test_presence.patterns")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _tests(root: Path, rel: str, code=None, config=None):
    if code is None and (root / rel).is_file():
        code = (root / rel).read_text(encoding="utf-8")
    return [(v.message, v.suggestion) for v in TestCoverageChecker(root, "rust", config, gitignore=None).check(rel, code)]


def test_rust_has_test_patterns():
    assert TestCoverageChecker.has_patterns("rust")


def test_expected_test_names():
    assert TestCoverageChecker.expected_test_names("parser.rs") == {"parser.rs", "parser_test.rs", "parser_tests.rs"}
    assert TestCoverageChecker.example_test_name("parser.rs") == "tests/parser.rs"


@pytest.mark.parametrize("path, expected", [
    ("tests/it.rs", True), ("tests/common/mod.rs", True), ("benches/speed.rs", True),
    ("crates/core/tests/parse.rs", True), ("crates/core/benches/b.rs", True),
    ("src/parser_test.rs", True), ("src/parser_tests.rs", True),
    ("src/parser.rs", False), ("src/test/helpers.rs", False), ("src/tests/helpers.rs", False),
    ("src/test_utils.rs", False), ("src/spec/mod.rs", False), ("examples/demo.rs", False),
])
def test_rust_test_paths(path, expected):
    assert is_test_path(path) is expected


def test_a_source_without_tests_is_reported(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": PLAIN})
    assert _tests(root, "src/parser.rs") == [MISSING]


def test_inline_tests_count(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": INLINE})
    assert _tests(root, "src/parser.rs") == []


@pytest.mark.parametrize("code", [
    "#[test]\nfn works() {}\n",
    "pub fn f() {}\n#[cfg(test)]\nmod tests;\n",
    "#![cfg(test)]\nfn helper() {}\n",
])
def test_every_kind_of_inline_test_counts(tmp_path, code):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    assert _tests(root, "src/parser.rs", code) == []


def test_the_content_given_decides_not_the_disk(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": INLINE})
    assert _tests(root, "src/parser.rs", PLAIN) == [MISSING]
    root2 = _write(tmp_path / "b", {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": PLAIN})
    assert _tests(root2, "src/parser.rs", INLINE) == []


def test_tests_in_comments_or_strings_do_not_count(tmp_path):
    code = PLAIN + '// #[cfg(test)]\nconst S: &str = "#[test]";\n'
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'})
    assert _tests(root, "src/parser.rs", code) == [MISSING]


@pytest.mark.parametrize("test_file", ["tests/parser.rs", "tests/parser_test.rs", "tests/unit/parser_tests.rs",
                                       "src/parser_test.rs", "src/parser_tests.rs"])
def test_a_test_file_named_after_the_source_counts(tmp_path, test_file):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": PLAIN, test_file: "#[test]\nfn t() {}\n"})
    assert _tests(root, "src/parser.rs") == []


def test_an_unrelated_integration_test_does_not_count(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": PLAIN,
                             "tests/cli.rs": "#[test]\nfn t() {}\n"})
    assert _tests(root, "src/parser.rs") == [MISSING]


@pytest.mark.parametrize("path", ["src/lib.rs", "src/main.rs", "src/a/mod.rs", "build.rs", "src/bin/tool.rs",
                                  "src/bin/tool/args.rs", "examples/demo.rs", "examples/big/part.rs",
                                  "benches/speed.rs", "tests/it.rs"])
def test_files_that_need_no_test(tmp_path, path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', path: PLAIN})
    assert _tests(root, path) == []


def test_configured_patterns_add_to_the_inline_tests(tmp_path):
    config = {"patterns": ["spec/{stem}_spec.rs"]}
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": PLAIN,
                             "src/inline.rs": INLINE, "tests/parser.rs": "#[test]\nfn t() {}\n"})
    assert _tests(root, "src/parser.rs", config=config) == [
        (f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['rust']})", "consider adding a test file (for example spec/parser_spec.rs), or adjust test_presence.patterns")]
    assert _tests(root, "src/inline.rs", config=config) == []
    _write(root, {"spec/parser_spec.rs": ""})
    assert _tests(root, "src/parser.rs", config=config) == []


def test_check_file_and_check_new_code(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "pub mod parser;\n",
                             "src/parser.rs": PLAIN})
    guard = Headrace(str(root))
    assert guard.language == "rust"
    result = guard.check_file("src/parser.rs")
    assert [(v.message, v.suggestion) for v in result.violations if v.type == "test_presence"] == [MISSING]
    assert not any(note.startswith("test file check") for note in result.skipped_checks)
    staged = guard.check_new_code("src/parser.rs", INLINE)
    assert [v for v in staged.violations if v.type == "test_presence"] == []


def test_without_content_the_file_is_read_from_disk(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/parser.rs": INLINE, "src/plain.rs": PLAIN})
    checker = TestCoverageChecker(root, "rust", gitignore=None)
    assert checker.check("src/parser.rs") == []
    assert len(checker.check("src/plain.rs")) == 1
    assert len(checker.check("src/missing.rs")) == 1  # an unreadable file holds no tests


# ---------- the test-file index follows the Rust test-path rule ----------

def _missing(stem):
    return [(MISSING_MESSAGE, f"consider adding a test file (for example tests/{stem}.rs), or name the project's test files in test_presence.patterns")]


def test_main_code_below_src_in_a_test_named_directory_is_no_test_file(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "mod tests;\nmod net;\n",
                             "src/tests/mod.rs": "mod only;\n", "src/tests/only.rs": PLAIN,
                             "src/testdata/fix.rs": PLAIN, "src/net/mod.rs": "mod tests;\n",
                             "src/net/tests/mod.rs": "mod foo;\n", "src/net/tests/foo.rs": PLAIN,
                             "src/foo.rs": PLAIN})
    # Neither counts as its own test, nor does src/net/tests/foo.rs count as the test of src/foo.rs
    assert _tests(root, "src/tests/only.rs") == _missing("only")
    assert _tests(root, "src/testdata/fix.rs") == _missing("fix")
    assert _tests(root, "src/net/tests/foo.rs") == _missing("foo")
    assert _tests(root, "src/foo.rs") == _missing("foo")
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_file("src/tests/only.rs").violations if v.type == "test_presence"] == [
        MISSING_MESSAGE]


def test_an_integration_test_still_credits_the_module_it_is_named_after(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "mod foo;\n",
                             "src/foo.rs": PLAIN, "tests/foo.rs": "#[test]\nfn t() {}\n",
                             "src/net/tests/bar.rs": PLAIN, "src/bar.rs": PLAIN,
                             "crates/core/tests/baz.rs": "#[test]\nfn t() {}\n", "src/baz.rs": PLAIN})
    assert _tests(root, "src/foo.rs") == []
    assert _tests(root, "src/baz.rs") == []
    assert _tests(root, "src/bar.rs") == _missing("bar")


def test_a_file_only_a_cfg_test_mod_declaration_compiles_needs_no_test_file(tmp_path):
    """ripgrep's #[cfg(test)] mod testutil;: the file (and the file of a module it declares) is compiled in the tests
    only, so it is test code and needs no test of its own; a module declared without the gate still does"""
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": "pub mod parser;\n#[cfg(test)]\nmod testutil;\n#[cfg(test)]\nmod support {\n    mod fixtures;\n}\n",
        "src/parser.rs": PLAIN,
        "src/testutil.rs": "pub fn sample() -> u32 { 1 }\nmod deep;\n",
        "src/testutil/deep.rs": "pub fn deeper() -> u32 { 2 }\n",
        "src/support/fixtures.rs": "pub fn fixture() -> u32 { 3 }\n",
    })
    guard = Headrace(str(root), language="rust")
    for rel in ("src/testutil.rs", "src/testutil/deep.rs", "src/support/fixtures.rs"):
        result = guard.check_file(rel)
        assert [v for v in result.violations if v.type == "test_presence"] == [], rel
        assert not any(note.startswith("test file check") for note in result.skipped_checks), rel
    assert [(v.message, v.suggestion) for v in guard.check_file("src/parser.rs").violations
            if v.type == "test_presence"] == [MISSING]


def test_a_file_declared_under_any_test_or_a_feature_needs_a_test_file(tmp_path):
    """#[cfg(any(test, feature = "mock"))] mod mock; compiles in a normal build with the feature too, so mock.rs is
    main code; #[cfg(all(test, unix))] mod gt; compiles in the tests only"""
    root = _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n',
        "src/lib.rs": '#[cfg(any(test, feature = "mock"))]\npub mod mock;\n#[cfg(all(test, unix))]\nmod gt;\n',
        "src/mock.rs": PLAIN, "src/gt.rs": PLAIN,
    })
    guard = Headrace(str(root), language="rust")
    assert [rel for rel in ("src/mock.rs", "src/gt.rs")
            if any(v.type == "test_presence" for v in guard.check_file(rel).violations)] == ["src/mock.rs"]
