"""What the test-file check reads of a file's code, by language: one table, language_checks.TEST_FILE_READS (the
review of engine-matrix, second look, M3; the lead's ruling). Its readers: the check (checkers/coverage.py, which reads
a file's code only for the languages of the table), the matrix's remark of the test-file row, the words of the finding
(N7), and this run: a file whose code alone flips the finding exists for a language if and only if the table names it."""
import pytest

from headrace import Headrace
from headrace.language_checks import TEST_FILE_READS
from headrace.language_table import ROWS

RULES = "test_presence:\n  enabled: true\n"
# language -> (marker files, the source's path, code that needs a test, code of the same file that the check judges
# otherwise by its content alone; None for a language whose check reads no code: the variants of VARIANTS then)
SAMPLES = {
    "python": ({"pyproject.toml": "[project]\nname='a'\n"}, "src/app/b.py", "def f():\n    return 1\n", None),
    "javascript": ({"package.json": "{}"}, "src/c.js", "export function f() {\n  return 1;\n}\n", None),
    "typescript": ({"package.json": "{}", "tsconfig.json": "{}"}, "src/c.ts", "export function f() {\n  return 1;\n}\n",
                   None),
    "java": ({"pom.xml": "<project/>"}, "src/main/java/a/C.java", "package a;\nclass C {\n  int m() { return 1; }\n}\n",
             None),
    "kotlin": ({"build.gradle.kts": ""}, "src/main/kotlin/a/C.kt", "package a\nclass C {\n  fun m(): Int = 1\n}\n", None),
    "go": ({"go.mod": "module example.com/a\n\ngo 1.21\n", "pkg/store_test.go": "package pkg\n"}, "pkg/store_win.go",
           "package pkg\n\nfunc F() int { return 1 }\n", "//go:build windows\n\npackage pkg\n\nfunc F() int { return 1 }\n"),
    "rust": ({"Cargo.toml": "[package]\nname='a'\nversion='0.1.0'\n"}, "src/a.rs", "pub fn f() -> i32 { 1 }\n",
             "pub fn f() -> i32 { 1 }\n\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn t() {}\n}\n"),
    "php": ({"composer.json": "{}"}, "src/C.php", "<?php\nclass C {\n  function m() { return 1; }\n}\n",
            "<?php\nreturn ['a' => 1];\n"),
    "csharp": ({"A.csproj": "<Project/>"}, "src/C.cs", "namespace A;\npublic class C {\n  public int M() { return 1; }\n}\n",
               "namespace A;\npublic interface IC {\n  int M();\n}\n"),
    "swift": ({"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                                "let package = Package(name: \"App\", targets: [.target(name: \"App\")])\n"},
              "Sources/App/C.swift", "public func f() -> Int {\n    return 1\n}\n", "public struct C {\n    let x: Int\n}\n"),
    "cpp": ({"CMakeLists.txt": "project(a)\n"}, "src/c.cpp", "int f() {\n  return 1;\n}\n", "int f();\n"),
    "r": ({"DESCRIPTION": "Package: a\nVersion: 0.1\n"}, "R/c.R", "f <- function() {\n  1\n}\n", "x <- 1\n"),
}
# The variants of a file's code for a language whose check reads no code: what flips the finding elsewhere (inline
# tests, a build-constraint line, declarations alone, no function) changes nothing there
VARIANTS = ("", "# test\n", "//go:build windows\n", "#[cfg(test)]\nmod tests {}\n", "x = 1\n", "interface I {}\n")


def _finds(tmp_path, language: str, code: str) -> bool:
    markers, rel, _, _ = SAMPLES[language]
    for path, text in {**markers, ".headrace/rules.yaml": RULES, rel: code}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    return any(v.type == "test_presence" for v in Headrace(str(tmp_path)).check_file(rel).violations)


def test_every_language_has_a_sample():
    assert set(SAMPLES) == {row.name for row in ROWS}


@pytest.mark.parametrize("language", sorted(SAMPLES))
def test_the_code_alone_flips_the_finding_exactly_where_the_table_says_the_check_reads_it(tmp_path, language):
    """Mutant: a language left out of the table (its code no longer read by the check, or its cell without the
    remark)"""
    _, _, needs_a_test, judged_otherwise = SAMPLES[language]
    assert _finds(tmp_path / "a", language, needs_a_test)
    if language in TEST_FILE_READS:
        assert judged_otherwise is not None and not _finds(tmp_path / "b", language, judged_otherwise)
    else:
        assert judged_otherwise is None
        assert all(_finds(tmp_path / f"v{index}", language, variant) for index, variant in enumerate(VARIANTS))


@pytest.mark.parametrize("language", sorted(SAMPLES))
def test_the_matrix_and_the_finding_say_what_the_check_reads(tmp_path, language):
    """The cell of the test-file row carries the table's words where the check reads the code, and the finding says
    them (N7); elsewhere the file's name alone and "the check goes by file name". Mutant: the remark or the words of
    the finding from another source"""
    from headrace import core_language_matrix as matrix
    words = TEST_FILE_READS.get(language)
    cell = matrix.cell("test-file check", language)
    # and the predicate of test code it leaves out (TEST_CODE, the designer's answer 11e of 2026-12-07)
    test = f" (test code left out {matrix.TEST_CODE['test-file check'][language]})"
    assert cell == (f"{matrix.ENGINE_WORDS[matrix.FILE_NAME]} (and reads {words}){test}" if words
                    else matrix.ENGINE_WORDS[matrix.FILE_NAME] + test)
    markers, rel, needs_a_test, _ = SAMPLES[language]
    _finds(tmp_path, language, needs_a_test)
    message = next(v.message for v in Headrace(str(tmp_path)).check_file(rel).violations if v.type == "test_presence")
    assert message.endswith(f"(the check goes by file name and reads {words})" if words
                            else "(the check goes by file name)"), message
