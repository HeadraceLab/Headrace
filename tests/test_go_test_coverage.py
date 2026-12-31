"""Test-file check for Go source files.

- A Go source file <stem>.go is tested by <stem>_test.go, looked up in the same directory first and then in the index of
  test directories (tests, test, __tests__, spec, testdata; case-insensitive), exactly like the Python and JS/TS names.
  The stem is everything before the last extension (foo.pb.go -> foo.pb_test.go).
- Test files (*_test.go and anything under a testdata directory), doc.go and main.go require no test.
- test_presence.patterns replaces the default name for Go source files as well; an invalid value falls back to the
  default name with a warning.
- With the check in place, a Go file no longer lists "test file check (not checked for go)" in skipped_checks.
"""
import logging
from pathlib import Path

import pytest

import _changelog
from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a go file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["go"])


def _touch(root, *paths):
    for rel in paths:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package pkg\n", encoding="utf-8")


def _coverage(violations):
    return [v for v in violations if v.type == "test_presence"]


# ---------- What counts as a test file ----------

@pytest.mark.parametrize("path, expected", [
    ("pkg/server_test.go", True),
    ("server_test.go", True),
    ("pkg/server.go", False),
    ("pkg/testdata/x.go", True),
    ("pkg/Testdata/x.go", True),
    ("pkg/testdata/nested/broken.go", True),
    ("pkg/testdatax/x.go", False),
    ("pkg/contest.go", False),
])
def test_go_test_paths(path, expected):
    assert is_test_path(path) is expected


def test_testdata_directory_counts_for_other_languages_too():
    assert is_test_path("testdata/fixture.py") is True
    assert is_test_path("src/testdata/sample.js") is True


# ---------- Corresponding test file names ----------

def test_expected_test_names_for_go():
    assert TestCoverageChecker.expected_test_names("server.go") == {"server_test.go"}
    assert TestCoverageChecker.expected_test_names("foo.pb.go") == {"foo.pb_test.go"}


def test_example_test_name_for_go():
    assert TestCoverageChecker.example_test_name("server.go") == "server_test.go"
    assert TestCoverageChecker.example_test_name("foo.pb.go") == "foo.pb_test.go"


def test_go_has_test_patterns():
    assert TestCoverageChecker.has_patterns("go") is True
    assert TestCoverageChecker(".", "go", gitignore=None).test_patterns == ["{stem}_test.go"]


# ---------- Checking a Go source file ----------

def test_test_in_the_same_directory(tmp_path):
    _touch(tmp_path, "pkg/server.go", "pkg/server_test.go")
    assert TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/server.go") == []


def test_missing_test_is_reported_with_the_go_name(tmp_path):
    _touch(tmp_path, "pkg/server.go")
    [violation] = _coverage(TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/server.go"))
    assert violation.file == "pkg/server.go"
    assert violation.message == MISSING_MESSAGE
    assert violation.suggestion == "consider adding a test file (for example server_test.go), or name the project's test files in test_presence.patterns"


def test_test_in_a_test_directory(tmp_path):
    _touch(tmp_path, "pkg/server.go", "tests/server_test.go")
    assert TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/server.go") == []


def test_test_in_another_package_directory_does_not_count(tmp_path):
    _touch(tmp_path, "pkg/server.go", "other/server_test.go")
    assert len(_coverage(TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/server.go"))) == 1


def test_python_style_name_does_not_count_for_go(tmp_path):
    _touch(tmp_path, "pkg/server.go", "pkg/test_server.go", "pkg/server.test.go")
    assert len(_coverage(TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/server.go"))) == 1


@pytest.mark.parametrize("rel", ["doc.go", "main.go", "cmd/app/main.go", "pkg/doc.go", "pkg/server_test.go",
                                 "pkg/testdata/x.go"])
def test_files_that_need_no_test(tmp_path, rel):
    _touch(tmp_path, rel)
    assert TestCoverageChecker(tmp_path, "go", gitignore=None).check(rel) == []


# ---------- GOOS and GOARCH suffixes ----------

@pytest.mark.parametrize("filename, expected", [
    ("foo_linux.go", {"foo_linux_test.go", "foo_test.go"}),
    ("foo_windows.go", {"foo_windows_test.go", "foo_test.go"}),
    ("foo_amd64.go", {"foo_amd64_test.go", "foo_test.go"}),
    ("foo_linux_amd64.go", {"foo_linux_amd64_test.go", "foo_linux_test.go", "foo_test.go"}),
    ("foo_amd64_linux.go", {"foo_amd64_linux_test.go", "foo_amd64_test.go"}),
    ("foo_windows.pb.go", {"foo_windows.pb_test.go", "foo.pb_test.go"}),
    ("foo_bar.go", {"foo_bar_test.go"}),
    ("linux.go", {"linux_test.go"}),
    # the part before the first underscore is the stem, never a constraint (go/build's goodOSArchFile): linux_amd64.go
    # is constrained by amd64 alone, so it is a variant of linux
    ("linux_amd64.go", {"linux_amd64_test.go", "linux_test.go"}),
    ("amd64_linux.go", {"amd64_linux_test.go", "amd64_test.go"}),
    ("linux_amd64.pb.go", {"linux_amd64.pb_test.go", "linux.pb_test.go"}),
    ("foo_Linux.go", {"foo_Linux_test.go"}),
])
def test_a_goos_or_goarch_variant_is_also_tested_by_the_generic_name(filename, expected):
    """foo_linux.go, foo_amd64.go and foo_linux_amd64.go are build-constraint variants of foo: the generic
    foo_test.go tests them as well (and foo_linux_test.go the GOOS and GOARCH variant). The suffixes are the known
    GOOS and GOARCH values, lower case, read as the Go tool reads them: the part of the name before its first
    underscore is the stem and is never a suffix, so linux.go has none and linux_amd64.go has the suffix amd64"""
    assert TestCoverageChecker.expected_test_names(filename) == expected


def test_the_suggestion_for_a_variant_keeps_its_full_stem():
    assert TestCoverageChecker.example_test_name("foo_linux.go") == "foo_linux_test.go"
    assert TestCoverageChecker.example_test_name("foo_linux_amd64.go") == "foo_linux_amd64_test.go"


def test_the_generic_test_counts_for_goos_variants(tmp_path):
    _touch(tmp_path, "pkg/foo_linux.go", "pkg/foo_darwin.go", "pkg/foo_test.go")
    checker = TestCoverageChecker(tmp_path, "go", gitignore=None)
    assert checker.check("pkg/foo_linux.go") == []
    assert checker.check("pkg/foo_darwin.go") == []


def test_the_generic_test_in_a_test_directory_counts_for_a_goarch_variant(tmp_path):
    _touch(tmp_path, "pkg/foo_amd64.go", "tests/foo_test.go")
    assert TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/foo_amd64.go") == []


def test_the_test_with_the_same_suffix_still_counts(tmp_path):
    _touch(tmp_path, "pkg/foo_linux.go", "pkg/foo_linux_test.go")
    assert TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/foo_linux.go") == []


def test_the_test_of_another_variant_does_not_count(tmp_path):
    _touch(tmp_path, "pkg/foo_linux.go", "pkg/foo_darwin_test.go")
    [violation] = _coverage(TestCoverageChecker(tmp_path, "go", gitignore=None).check("pkg/foo_linux.go"))
    assert violation.suggestion == "consider adding a test file (for example foo_linux_test.go), or name the project's test files in test_presence.patterns"


def test_check_file_accepts_the_generic_test_for_a_variant(tmp_path):
    root = _go_project(tmp_path, {"pkg/foo_linux.go": "//go:build linux\n\npackage pkg\n\nfunc Open() {}\n",
                                  "pkg/foo_test.go": "package pkg\n"})
    assert _coverage(Headrace(str(root), language="go").check_file("pkg/foo_linux.go").violations) == []


def test_with_patterns_the_stem_is_the_whole_name_before_the_extension(tmp_path):
    """test_presence.patterns replaces the default names, and {stem} is foo_linux: the project's own convention
    decides"""
    _touch(tmp_path, "pkg/foo_linux.go", "pkg/foo_test.go")
    checker = TestCoverageChecker(tmp_path, "go", {"patterns": ["{stem}_test.go"]}, gitignore=None)
    [violation] = _coverage(checker.check("pkg/foo_linux.go"))
    assert violation.suggestion == "consider adding a test file (for example foo_linux_test.go), or adjust test_presence.patterns"


# ---------- test_presence.patterns ----------

PATTERNS = ["{stem}_test.go", "**/it_{stem}_*.go"]


def test_patterns_name_the_go_tests(tmp_path):
    _touch(tmp_path, "pkg/server.go", "pkg/server_test.go", "pkg/client.go", "integration/x/it_client_login.go",
           "pkg/store.go")
    checker = TestCoverageChecker(tmp_path, "go", {"patterns": PATTERNS}, gitignore=None)
    assert checker.check("pkg/server.go") == []
    assert checker.check("pkg/client.go") == []
    [violation] = _coverage(checker.check("pkg/store.go"))
    assert violation.suggestion == "consider adding a test file (for example store_test.go), or adjust test_presence.patterns"


def test_patterns_replace_the_default_go_name(tmp_path):
    _touch(tmp_path, "pkg/server.go", "pkg/server_test.go")
    checker = TestCoverageChecker(tmp_path, "go", {"patterns": ["**/it_{stem}_*.go"]}, gitignore=None)
    [violation] = _coverage(checker.check("pkg/server.go"))
    assert violation.suggestion == "consider adding a test file (for example **/it_server_*.go), or adjust test_presence.patterns"


def test_invalid_patterns_fall_back_to_the_go_default(tmp_path, caplog):
    _touch(tmp_path, "pkg/server.go", "pkg/server_test.go", "pkg/store.go")
    with caplog.at_level("WARNING", logger="headrace"):
        checker = TestCoverageChecker(tmp_path, "go", {"patterns": ["{stem}.{bad}.go"]}, gitignore=None)
    assert checker.patterns is None
    assert any("test_presence.patterns" in r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING)
    assert checker.check("pkg/server.go") == []
    [violation] = _coverage(checker.check("pkg/store.go"))
    assert violation.suggestion == "consider adding a test file (for example store_test.go), or name the project's test files in test_presence.patterns"


# ---------- End to end ----------

def _go_project(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "go.mod").write_text("module example.com/proj\n\ngo 1.22\n", encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_check_file_reports_the_missing_go_test(tmp_path):
    root = _go_project(tmp_path, {"pkg/server.go": "package pkg\n\nfunc Serve() {}\n",
                                  "pkg/client.go": "package pkg\n\nfunc Dial() {}\n",
                                  "pkg/client_test.go": "package pkg\n"})
    guard = Headrace(str(root), language="go")
    server = guard.check_file("pkg/server.go")
    [violation] = _coverage(server.violations)
    assert violation.suggestion == "consider adding a test file (for example server_test.go), or name the project's test files in test_presence.patterns"
    assert "test file check (not checked for go)" not in server.skipped_checks
    client = guard.check_file("pkg/client.go")
    assert _coverage(client.violations) == []
    assert "test file check (not checked for go)" not in client.skipped_checks


def test_check_new_code_reports_the_missing_go_test(tmp_path):
    root = _go_project(tmp_path, {})
    result = Headrace(str(root), language="go").check_new_code("pkg/server.go", "package pkg\n")
    assert len(_coverage(result.violations)) == 1
    assert "test file check (not checked for go)" not in result.skipped_checks


def test_a_file_of_a_language_without_test_names_lists_the_test_file_check(tmp_path, fake_language):
    # The .zig stand-in of tests/conftest.py since the C++ milestone (C++ has test names)
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "lib.zig").write_text("fn a() void {}\n", encoding="utf-8")
    result = Headrace(str(root), language=fake_language).check_file("src/lib.zig")
    assert _coverage(result.violations) == []
    assert "test file check (not checked for zig)" in result.skipped_checks


# ---------- Documentation ----------

ROOT = Path(__file__).resolve().parent.parent


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _config_section_6():
    text = _read("CONFIG.md")
    start = text.index("## 6. Test-file check (`test_presence`)")
    return text[start:text.index("\n## ", start + 1)]


def _bullet(section, label):
    return next(line for line in section.splitlines() if line.startswith(f"- **{label}**"))


def test_config_documents_the_go_test_file_check():
    section = _config_section_6()
    assert "`.go` for Go" in _bullet(section, "Which files are checked")
    exempt = _bullet(section, "Files that do not require tests")
    assert "`doc.go`" in exempt and "`main.go`" in exempt
    test_files = _bullet(section, "What counts as a test file")
    assert "`testdata`" in test_files and "`*_test.go`" in test_files
    assert "  - Go: `<stem>_test.go`;" in section or "  - Go: `<stem>_test.go`." in section
    go_names = next(line for line in section.splitlines() if line.startswith("  - Go: `<stem>_test.go`"))
    assert "`GOOS`" in go_names and "`GOARCH`" in go_names
    assert "`store_linux.go`" in go_names and "`store_test.go`" in go_names and "`store_linux_amd64.go`" in go_names
    # the Go tool's rule: the part before the first underscore is never a suffix
    assert "`linux_amd64.go`" in go_names and "`linux_test.go`" in go_names and "`linux.go`" in go_names
    assert "`server_test.go` for `server.go`" in _bullet(section, "Suggested test file")


def test_readme_test_file_row_applies_to_go():
    row = next(line for line in _read("docs/GUIDE.md").splitlines() if line.startswith("| Test-file check |"))
    assert row.rstrip().endswith("| Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R |"), row


def test_docs_list_testdata_with_the_test_directories():
    for rel in ("README.md", "docs/GUIDE.md", "CONFIG.md"):
        for line in _read(rel).splitlines():
            if "`__tests__`" in line and "`spec`" in line:
                assert "`testdata`" in line, f"{rel}: {line}"


def test_changelog_unreleased_records_the_go_test_file_check():
    added = _changelog.subsection("internal 0.1.2", "Added")
    entry = next(line for line in added.splitlines() if line.startswith("- Go test-file check"))
    assert "`<stem>_test.go`" in entry and "`testdata`" in entry
    assert "`GOOS`" in entry and "`GOARCH`" in entry and "`store_linux.go`" in entry
