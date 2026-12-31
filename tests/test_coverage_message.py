"""The wording of the test-file check's finding (W14a, rulings C1 and C2 of 2026-11-20): one message per family, R
included, that says the check goes by file name and, for a language whose code the check reads as well, what it reads
(language_checks.TEST_FILE_READS; the review of engine-matrix, N7), with no file-specific part; the suggestion keeps
today's example and names test_presence.patterns."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

MESSAGE = "no test file named after this file was found (the check goes by file name)"


def _message(language: str) -> str:
    """The finding's message for a file of the language"""
    words = TEST_FILE_READS.get(language)
    return NO_TEST_FILE_READING_MESSAGE.format(words=words) if words else MESSAGE


def _suggestion(example: str) -> str:
    return (f"consider adding a test file (for example {example}), or name the project's test files in "
            "test_presence.patterns")


def _touch(root: Path, rel: str, text: str = "") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# (language, source file, its content, the example today's suggestion names)
CASES = [
    ("python", "app/views.py", "def f():\n    return 1\n", "test_views.py"),
    ("javascript", "src/routes.js", "export function f() { return 1 }\n", "routes.test.js"),
    ("typescript", "src/routes.ts", "export function f() { return 1 }\n", "routes.test.ts"),
    ("go", "pkg/server.go", "package pkg\n\nfunc F() int { return 1 }\n", "server_test.go"),
    ("java", "src/main/java/a/Cart.java", "package a;\nclass Cart { int f() { return 1; } }\n", "CartTest.java"),
    ("kotlin", "src/main/kotlin/a/Cart.kt", "package a\nclass Cart { fun f() = 1 }\n", "CartTest.kt"),
    ("rust", "src/cart.rs", "pub fn f() -> i32 { 1 }\n", "tests/cart.rs"),
    ("php", "src/Cart.php", "<?php\nclass Cart { function f() { return 1; } }\n", "tests/CartTest.php"),
    ("csharp", "src/Cart.cs", "class Cart { int F() { return 1; } }\n", "tests/CartTests.cs"),
    ("swift", "Sources/Cart.swift", "func f() -> Int { return 1 }\n", "Tests/CartTests.swift"),
    ("cpp", "src/cart.cpp", "int f() { return 1; }\n", "tests/cart_test.cpp"),
]


@pytest.mark.parametrize("language, rel, code, example", CASES, ids=[case[0] for case in CASES])
def test_every_family_reports_its_message_and_today_s_example(tmp_path, language, rel, code, example):
    _touch(tmp_path, rel, code)
    [violation] = TestCoverageChecker(tmp_path, language, gitignore=None).check(rel, code)
    assert (violation.type, violation.severity) == ("test_presence", "info")
    assert violation.message == _message(language)
    assert violation.suggestion == _suggestion(example)


def test_r_reports_the_same_message(tmp_path):
    for rel, text in {"DESCRIPTION": "Package: app\n", "NAMESPACE": "",
                      ".headrace/rules.yaml": "test_presence:\n  enabled: true\n",
                      "R/model.R": "fit <- function(x) {\n  x + 1\n}\n"}.items():
        _touch(tmp_path, rel, text)
    result = Headrace(str(tmp_path)).check_file("R/model.R")
    [violation] = [v for v in result.violations if v.type == "test_presence"]
    assert violation.message == _message("r")
    assert violation.suggestion == _suggestion("tests/testthat/test-model.R")


PATTERNS_MESSAGE = "no test file matching test_presence.patterns was found"


def _patterns_suggestion(example: str) -> str:
    return f"consider adding a test file (for example {example}), or adjust test_presence.patterns"


def test_with_patterns_the_finding_names_the_patterns(tmp_path):
    """RW7: with a pattern list in effect for the file, the finding says the patterns were looked for"""
    _touch(tmp_path, "app/views.py", "def f():\n    return 1\n")
    checker = TestCoverageChecker(tmp_path, "python", {"patterns": ["check_{stem}_*.py"]}, gitignore=None)
    [violation] = checker.check("app/views.py")
    assert violation.message == PATTERNS_MESSAGE
    assert violation.suggestion == _patterns_suggestion("check_views_*.py")


def test_a_dir_pattern_finding_does_not_say_it_goes_by_file_name(tmp_path):
    """RW7 (review L-4): {dir}/tests/test_*.py looks by directory, so the finding names the patterns"""
    _touch(tmp_path, "blog/models.py", "def f():\n    return 1\n")
    checker = TestCoverageChecker(tmp_path, "python", {"patterns": ["{dir}/tests/test_*.py"]}, gitignore=None)
    [violation] = checker.check("blog/models.py")
    assert (violation.message, violation.suggestion) == (PATTERNS_MESSAGE, _patterns_suggestion("blog/tests/test_*.py"))


def test_a_family_the_patterns_do_not_cover_keeps_the_name_texts(tmp_path):
    """RW7: a Go file of a Python project keeps its default names, so its finding keeps the texts of C1"""
    _touch(tmp_path, "pkg/server.go", "package pkg\n")
    checker = TestCoverageChecker(tmp_path, "python", {"patterns": ["check_{stem}_*.py"]}, gitignore=None)
    [violation] = checker.check("pkg/server.go")
    assert (violation.message, violation.suggestion) == (_message("go"), _suggestion("server_test.go"))


def test_r_with_patterns_names_the_patterns(tmp_path):
    for rel, text in {"DESCRIPTION": "Package: app\n", "NAMESPACE": "",
                      ".headrace/rules.yaml": "test_presence:\n  enabled: true\n  patterns: [\"tests/spec-{stem}.R\"]\n",
                      "R/model.R": "fit <- function(x) {\n  x + 1\n}\n"}.items():
        _touch(tmp_path, rel, text)
    result = Headrace(str(tmp_path), language="r").check_file("R/model.R")
    [violation] = [v for v in result.violations if v.type == "test_presence"]
    # under a list the reading that decides whether the file needs a test is named (the stream append, round 2)
    assert (violation.message, violation.suggestion) == (f"{PATTERNS_MESSAGE} (the check reads {TEST_FILE_READS['r']})",
                                                         _patterns_suggestion("tests/spec-model.R"))


def test_the_message_holds_no_part_of_the_file(tmp_path):
    """C2: the baseline identifies a finding of this check by its message, so two files give the same message"""
    _touch(tmp_path, "a/alpha.py", "x = 1\n")
    _touch(tmp_path, "b/beta.js", "export const y = 2\n")
    first = TestCoverageChecker(tmp_path, "python", gitignore=None).check("a/alpha.py")[0]
    second = TestCoverageChecker(tmp_path, "javascript", gitignore=None).check("b/beta.js")[0]
    assert first.message == second.message == MESSAGE
    assert "alpha" not in first.message and "beta" not in second.message
