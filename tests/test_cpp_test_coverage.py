"""The test-file check for C++ (checkers/coverage.py, design 2.7, D9, P14, R25-R27, Addendum 3 item 6).

Test code: a directory component test, tests, testing, unittest, unittests or gtest (any case) or a test stem
(is_cpp_test_path), or by content: a test head or an include of a test framework (is_cpp_test_file). Expected names:
<stem>_test, <stem>Test, <stem>_tests, <stem>Tests, test_<stem>, <stem>_unittest, <stem>-test, unit-<stem> with every
C++ source extension, next to the source, in a test location, or next to the source's pair. The pair rule: the check
flags the source of a header/source pair and never its header; a header without a pair is flagged by itself; a part
never. Needs no test: main.* or a file whose bodies are all entry points; a file without a function body (a base
header with a part holding a body has one); generated, vendored, benchmark/example/fuzz/sample directories, parts,
headers with a pair. The suggestion names tests/<stem>_test<ext> with the project's majority source extension.
"""
from pathlib import Path

import pytest

from headrace.checkers.coverage import TestCoverageChecker
from headrace.cpp_symbols import CppPairs
from _timing import fastest
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a cpp file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["cpp"])

BODY = "int f() { return 1; }\n"
DECLARATION = "int f();\n"


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _flagged(root: Path, rel: str, code=None):
    checker = TestCoverageChecker(root, "cpp", gitignore=None)
    if code is None:
        code = (root / rel).read_text(encoding="utf-8")
    return [(v.message, v.suggestion) for v in checker.check(rel, code)]


SUGGEST = "consider adding a test file (for example tests/{stem}_test{ext}), or name the project's test files in test_presence.patterns"


def test_the_patterns_and_expected_names():
    assert TestCoverageChecker.has_patterns("cpp")
    names = TestCoverageChecker.expected_test_names("foo.h")
    assert {"foo_test.cc", "foo_test.cpp", "fooTest.cxx", "foo_tests.c++", "fooTests.cp", "test_foo.cc",
            "foo_unittest.cc", "foo-test.cpp", "unit-foo.cpp"} <= names
    assert TestCoverageChecker.expected_test_names("foo.cc") == names


@pytest.mark.parametrize("test_rel", ["src/foo_test.cc", "tests/foo_test.cpp", "test/unit-foo.cpp",
                                      "Tests/FooTests.cpp".replace("Foo", "foo"), "src/foo-test.cc",
                                      "googletest/test/foo_unittest.cc"])
def test_a_test_file_is_found(tmp_path, test_rel):
    root = _write(tmp_path, {"src/foo.cc": BODY, test_rel: BODY})
    assert _flagged(root, "src/foo.cc") == []


def test_a_source_without_a_test_is_flagged(tmp_path):
    root = _write(tmp_path, {"src/foo.cc": BODY})
    assert _flagged(root, "src/foo.cc") == [(MISSING_MESSAGE, SUGGEST.format(stem="foo",
                                                                                                ext=".cc"))]


def test_the_suggestion_takes_the_majority_extension_and_the_test_stem_style(tmp_path):
    root = _write(tmp_path, {"src/a.cpp": BODY, "src/b.cpp": BODY, "src/c.cc": BODY})
    assert _flagged(root, "src/c.cc")[0][1] == SUGGEST.format(stem="c", ext=".cpp")
    tie = _write(tmp_path / "tie", {"src/a.cc": BODY, "src/b.cpp": BODY})
    assert _flagged(tie, "src/a.cc")[0][1] == SUGGEST.format(stem="a", ext=".cpp")
    camel = _write(tmp_path / "camel", {"src/a.cc": BODY, "tests/xTest.cc": BODY, "tests/yTest.cc": BODY,
                                        "tests/z_test.cc": BODY})
    assert _flagged(camel, "src/a.cc")[0][1] == "consider adding a test file (for example tests/aTest.cc), or name the project's test files in test_presence.patterns"


@pytest.mark.parametrize("tests, suggested", [
    # spdlog: tests/test_<stem>.cpp (follow-up item 29)
    (["tests/test_x.cc", "tests/test_y.cc", "tests/z_test.cc"], "tests/test_a.cc"),
    (["tests/x_tests.cc", "tests/y_tests.cc"], "tests/a_tests.cc"),
    (["tests/xTests.cc", "tests/yTests.cc", "tests/zTest.cc"], "tests/aTests.cc"),
    (["test/x_unittest.cc", "test/y_unittest.cc", "test/z_test.cc"], "tests/a_unittest.cc"),
    (["tests/x-test.cc", "tests/y-test.cc"], "tests/a-test.cc"),
    (["tests/unit-x.cc", "tests/unit-y.cc", "tests/z_test.cc"], "tests/unit-a.cc"),
    # A tie keeps _test, also between two other forms
    (["tests/test_x.cc", "tests/xTest.cc"], "tests/a_test.cc"),
    (["tests/test_x.cc", "tests/y_test.cc"], "tests/a_test.cc"),
])
def test_the_suggestion_takes_the_commonest_test_name_form(tmp_path, tests, suggested):
    """Follow-up item 29: every form of CPP_TEST_NAMES is counted over the project's C++ test files and the commonest
    is suggested; a tie keeps <stem>_test (mutant: only _test and Test counted)"""
    root = _write(tmp_path, {"src/a.cc": BODY, **{test: BODY for test in tests}})
    assert _flagged(root, "src/a.cc")[0][1] == f"consider adding a test file (for example {suggested}), or name the project's test files in test_presence.patterns"


def test_a_stem_of_two_forms_counts_as_the_first_in_order():
    """Review round 1, tdd L10: test_foo_test has the forms <stem>_test and test_<stem>; it counts as the first in
    the order of CPP_TEST_NAMES. Mutant: the last form wins"""
    from headrace.checkers.coverage import cpp_test_name_form
    assert cpp_test_name_form("test_foo_test") == "{stem}_test{ext}"
    assert cpp_test_name_form("unit-foo_tests") == "{stem}_tests{ext}"


def test_the_pair_rule_flags_the_source_never_its_header(tmp_path):
    root = _write(tmp_path, {"src/foo.h": "inline int g() { return 2; }\n", "src/foo.cc": BODY,
                             "include/lib/only.hpp": BODY})
    assert _flagged(root, "src/foo.h") == []
    assert len(_flagged(root, "src/foo.cc")) == 1
    assert len(_flagged(root, "include/lib/only.hpp")) == 1  # header-only: flagged by the header


def test_a_test_next_to_the_pair_counts_before_the_index_is_read_again(tmp_path):
    """tdd finding 3: the test index answers for a test anywhere, so the pair clause matters for a test written after
    the index was built, which the check finds next to the pair at once (as next to the source itself), while one
    written elsewhere waits for the index (INDEX_MAX_AGE). Mutant: without the clause the first check below flags"""
    root = _write(tmp_path, {"include/foo.h": DECLARATION, "src/foo.cc": BODY, "include/bar.h": DECLARATION,
                             "src/bar.cc": BODY})
    checker = TestCoverageChecker(root, "cpp", gitignore=None)
    assert len(checker.check("src/foo.cc", BODY)) == 1 and len(checker.check("src/bar.cc", BODY)) == 1
    _write(root, {"include/foo_test.cc": BODY, "zzz/deep/bar_test.cc": BODY})
    assert checker.check("src/foo.cc", BODY) == []
    assert len(checker.check("src/bar.cc", BODY)) == 1


def test_parts_are_never_flagged_and_lend_their_bodies_to_the_base(tmp_path):
    """R26: spdlog's sinks/sink.h with sinks/sink-inl.h"""
    root = _write(tmp_path, {"include/sinks/sink.h": DECLARATION, "include/sinks/sink-inl.h": BODY,
                             "include/x.ipp": BODY, "include/y.h": DECLARATION})
    assert _flagged(root, "include/sinks/sink-inl.h") == [] and _flagged(root, "include/x.ipp") == []
    assert len(_flagged(root, "include/sinks/sink.h")) == 1
    assert _flagged(root, "include/y.h") == []  # declarations only


@pytest.mark.parametrize("rel,code", [
    ("src/main.cc", BODY), ("src/app.cc", "int main(int argc, char** argv) { return 0; }\n"),
    ("src/win.cc", "int WINAPI wWinMain(HINSTANCE h) { return 0; }\n"),
    ("src/dll.cc", "BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { return TRUE; }\n"),
    ("src/version.h", "#define VERSION 3\nint f();\nstruct S { S() = default; };\n"),
    ("third_party/lib/a.cc", BODY), ("benchmark/a.cc", BODY), ("examples/x/a.cc", BODY), ("fuzz/a.cc", BODY),
    ("samples/a.cc", BODY), ("src/a.pb.cc", BODY), ("src/gen.cc", "// DO NOT EDIT\n" + BODY),
    ("src/checks.cc", "#include <gtest/gtest.h>\n" + BODY), ("src/cases.cc", 'TEST_CASE("x") {}\n' + BODY),
])
def test_files_that_need_no_test(tmp_path, rel, code):
    root = _write(tmp_path, {rel: code})
    assert _flagged(root, rel) == []


def test_a_tie_of_source_extensions_suggests_cpp(tmp_path):
    """Design 2.7 (P14): .cpp by default and on a tie (tdd finding 7). Mutant: the first extension found wins"""
    root = _write(tmp_path, {"src/a.cc": BODY, "src/b.cxx": BODY})
    assert _flagged(root, "src/a.cc") == [(MISSING_MESSAGE, SUGGEST.format(stem="a", ext=".cpp"))]
    root = _write(tmp_path / "two", {"src/a.cc": BODY, "src/b.cxx": BODY, "src/c.cxx": BODY})
    assert _flagged(root, "src/a.cc") == [(MISSING_MESSAGE, SUGGEST.format(stem="a", ext=".cxx"))]


def test_main_with_other_bodies_needs_a_test(tmp_path):
    root = _write(tmp_path, {"src/app.cc": "int helper() { return 1; }\nint main() { return helper(); }\n"})
    assert len(_flagged(root, "src/app.cc")) == 1


# ---------- the pair rule (R25) ----------

@pytest.mark.parametrize("files,header,source", [
    (["src/foo.h", "src/foo.cc"], "src/foo.h", "src/foo.cc"),
    (["include/fmt/format.h", "src/format.cc"], "include/fmt/format.h", "src/format.cc"),
    (["include/fmt/format.h", "src/fmt/format.cc"], "include/fmt/format.h", "src/fmt/format.cc"),
    (["googlemock/include/gmock/gmock-spec-builders.h", "googlemock/src/gmock-spec-builders.cc"],
     "googlemock/include/gmock/gmock-spec-builders.h", "googlemock/src/gmock-spec-builders.cc"),
    (["include/a/b.h", "lib/a/b.cpp"], "include/a/b.h", "lib/a/b.cpp"),
    (["inc/x.h", "src/deep/x.cc"], "inc/x.h", "src/deep/x.cc"),
    (["inc/x.h", "src/one/x.cc", "src/two/x.cc"], "inc/x.h", None),
    (["src/foo.h", "src/foo.cc", "src/foo.cpp"], "src/foo.h", None),
    (["src/foo.h", "other/foo.cc"], "src/foo.h", None),
    # The roots replacing include are tried in the order src, source, lib (tdd finding 5)
    (["include/x.h", "src/x.cc", "lib/x.cc"], "include/x.h", "src/x.cc"),
    (["include/x.h", "lib/x.cc", "source/x.cc"], "include/x.h", "source/x.cc"),
])
def test_pair_of(files, header, source):
    pairs = CppPairs(files)
    assert pairs.pair_of(header) == source
    if source is not None:
        assert pairs.pair_of(source) == header


def test_pair_of_is_linear():
    def best(n):
        files = [f"src/m{i}/f{i}.cc" for i in range(n)] + [f"include/m{i}/f{i}.h" for i in range(n)]

        def run():
            pairs = CppPairs(files)
            for i in range(n):
                pairs.pair_of(f"include/m{i}/f{i}.h")
        return fastest(run)
    small, large = best(2000), best(8000)
    assert large < 8 * max(small, 0.1)


def test_a_source_whose_only_body_has_a_macro_made_name_needs_a_test(tmp_path):
    """behaviour round 2, L1: a definition under a macro-made name (MACRO(x)(...) { ... }) is a function with a body
    (N2), so its file takes the test-file check like any other. Mutant: such a head records nothing and the file
    declares no body"""
    code = 'extern "C" void ABSL_INTERNAL_C_SYMBOL(AbslInternalTraceWait)(const void* object) {\n  (void)object;\n}\n'
    root = _write(tmp_path, {"src/tracing.cc": code})
    assert _flagged(root, "src/tracing.cc") == [(MISSING_MESSAGE,
                                                 SUGGEST.format(stem="tracing", ext=".cc"))]
