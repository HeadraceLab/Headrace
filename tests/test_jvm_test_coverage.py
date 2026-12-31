"""The test-file check for Java and Kotlin.

Test roots: src/test and any src/<name> whose name ends in Test or test (androidTest, integrationTest, jvmTest),
plus the generic test directories; every JVM file below them is a test file. Outside the main source sets (src/main,
and src/<set>/java or src/<set>/kotlin where <set> does not end in Test or test), a JVM file named like a test
(<X>Test, <X>Tests, Test<X>, <X>Spec, and <X>IT where X does not end in a capital letter, so AUDIT is no test) is a
test file too, as a _test.go file is for Go. Below a main source set, neither the name nor a package directory named
like a test directory (com.x.test, com.x.spec) makes a file a test file: Maven and Gradle decide what main code sees by
its source set. A source file <Stem>.java or <Stem>.kt
is tested by <Stem>Test, <Stem>Tests, <Stem>IT, Test<Stem> or <Stem>Spec with either extension, in its own directory,
in the test directories or test roots (the mirrored path under src/test/java or src/test/kotlin included).
package-info.java and module-info.java need no test; test_presence.patterns works as for the other languages.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import TestCoverageChecker

SOURCE = "package com.acme;\n\npublic class UserService {}\n"
KT_SOURCE = "package com.acme\n\nclass UserService\n"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _tests(root: Path, rel: str, config=None):
    return [(v.message, v.suggestion) for v in TestCoverageChecker(root, "java", config, gitignore=None).check(rel)]


MISSING = ("no test file named after this file was found (the check goes by file name)", "consider adding a test file (for example UserServiceTest.java), or name the project's test files in test_presence.patterns")


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_jvm_languages_have_test_patterns(language):
    assert TestCoverageChecker.has_patterns(language)


@pytest.mark.parametrize("source", ["UserService.java", "UserService.kt"])
def test_expected_test_names(source):
    assert TestCoverageChecker.expected_test_names(source) == {
        f"{name}.{ext}" for name in ("UserServiceTest", "UserServiceTests", "UserServiceIT", "TestUserService",
                                     "UserServiceSpec") for ext in ("java", "kt")}


def test_example_test_name_keeps_the_extension():
    assert TestCoverageChecker.example_test_name("UserService.java") == "UserServiceTest.java"
    assert TestCoverageChecker.example_test_name("UserService.kt") == "UserServiceTest.kt"


def test_a_source_without_a_test_is_reported(tmp_path):
    root = _write(tmp_path, {"src/main/java/com/acme/UserService.java": SOURCE})
    assert _tests(root, "src/main/java/com/acme/UserService.java") == [MISSING]


@pytest.mark.parametrize("test_file", [
    "src/test/java/com/acme/UserServiceTest.java",       # the mirrored path
    "src/test/kotlin/com/acme/UserServiceTest.kt",       # a Kotlin test of a Java source
    "src/test/java/com/acme/UserServiceTests.java",
    "src/test/java/com/acme/UserServiceIT.java",
    "src/test/java/com/acme/TestUserService.java",
    "src/test/groovy/com/acme/UserServiceSpec.kt",
    "tests/UserServiceTest.java",                        # a generic test directory
    "src/integrationTest/java/com/acme/UserServiceIT.java",
    "app/src/androidTest/kotlin/com/acme/UserServiceTest.kt",
])
def test_a_test_in_any_of_the_places_counts(tmp_path, test_file):
    root = _write(tmp_path, {"src/main/java/com/acme/UserService.java": SOURCE, test_file: "class X {}\n"})
    assert _tests(root, "src/main/java/com/acme/UserService.java") == []


@pytest.mark.parametrize("other", [
    # main code named like a test, in the same directory (Guava's CacheBuilder and CacheBuilderSpec)
    "src/main/java/com/acme/UserServiceTest.java", "src/main/java/com/acme/UserServiceSpec.java",
    # main code in a package named like a test directory
    "src/main/java/com/x/test/UserServiceTest.java", "src/main/kotlin/com/x/spec/UserServiceSpec.kt",
    "app/src/debug/java/com/x/tests/UserServiceTest.java",
])
def test_main_code_named_like_a_test_is_no_test(tmp_path, other):
    root = _write(tmp_path, {"src/main/java/com/acme/UserService.java": SOURCE, other: "class X {}\n"})
    assert _tests(root, "src/main/java/com/acme/UserService.java") == [MISSING]


def test_guava_cache_builder_spec_is_no_test_of_cache_builder(tmp_path):
    directory = "guava/src/main/java/com/google/common/cache"
    root = _write(tmp_path, {f"{directory}/CacheBuilder.java": "package com.google.common.cache;\n\n"
                                                               "public final class CacheBuilder {}\n",
                             f"{directory}/CacheBuilderSpec.java": "package com.google.common.cache;\n\n"
                                                                   "public final class CacheBuilderSpec {}\n"})
    assert _tests(root, f"{directory}/CacheBuilder.java") == [
        ("no test file named after this file was found (the check goes by file name)", "consider adding a test file (for example CacheBuilderTest.java), or name the project's test files in test_presence.patterns")]
    root = _write(tmp_path, {"guava/src/test/java/com/google/common/cache/CacheBuilderTest.java": "class X {}\n"})
    assert _tests(root, f"{directory}/CacheBuilder.java") == []


def test_a_same_directory_test_counts_outside_the_main_source_sets(tmp_path):
    # outside a source set the name rule holds
    root = _write(tmp_path, {"lib/UserService.java": SOURCE, "lib/UserServiceTest.java": "class X {}\n"})
    assert _tests(root, "lib/UserService.java") == []


def test_a_kotlin_source_takes_a_java_test(tmp_path):
    root = _write(tmp_path, {"src/main/kotlin/com/acme/UserService.kt": KT_SOURCE,
                             "src/test/java/com/acme/UserServiceTest.java": "class X {}\n"})
    assert _tests(root, "src/main/kotlin/com/acme/UserService.kt") == []


@pytest.mark.parametrize("name", ["package-info.java", "module-info.java"])
def test_info_files_need_no_test(tmp_path, name):
    root = _write(tmp_path, {f"src/main/java/com/acme/{name}": "package com.acme;\n"})
    assert _tests(root, f"src/main/java/com/acme/{name}") == []


@pytest.mark.parametrize("path, expected", [
    ("src/test/java/a/FooTest.java", True),
    ("src/test/resources/fixture/App.kt", True),
    ("src/androidTest/kotlin/a/FooTest.kt", True),
    ("app/src/integrationTest/java/a/FooIT.java", True),
    ("lib/src/jvmTest/kotlin/a/X.kt", True),
    ("src/functionaltest/java/a/X.java", True),
    ("src/main/java/a/Foo.java", False),
    ("src/main/kotlin/a/Test.kt", False),
    ("src/testFixtures/java/a/Fixture.java", False),
    # the source-set rule is a JVM convention: other languages keep their own rules
    ("src/integrationTest/helpers.py", False),
])
def test_jvm_test_roots(path, expected):
    assert is_test_path(path) is expected


@pytest.mark.parametrize("path", [
    "lib/UserServiceTests.kt", "app/UserServiceIT.java", "app/HttpIT.kt", "app/TestUserService.kt",
    "app/UserServiceSpec.kt", "UserServiceTest.java", "lib/FooTest.JAVA",
    # a plain src directory is no source set
    "src/com/acme/UserServiceTest.java",
    # a generic test directory above a main source set still holds test files
    "test/src/main/java/a/Fixture.java", "tests/app/src/main/kotlin/a/Fixture.kt",
])
def test_jvm_test_names_are_test_files_outside_the_main_source_sets(path):
    assert is_test_path(path)


@pytest.mark.parametrize("path", [
    # production classes named like tests (JavaPoet, KotlinPoet, Guava, the JUnit Platform)
    "src/main/java/com/acme/UserServiceTest.java", "src/main/java/com/squareup/javapoet/TypeSpec.java",
    "src/main/java/com/google/common/cache/CacheBuilderSpec.java", "src/main/kotlin/com/squareup/kotlinpoet/FunSpec.kt",
    "src/main/java/org/junit/platform/engine/TestEngine.java", "src/main/kotlin/a/TestData.kt",
    "src/main/java/a/UserIT.java", "lib/src/jvmMain/kotlin/a/PodSpec.kt", "src/commonMain/kotlin/a/AbTest.kt",
    # packages named like test directories
    "src/main/java/org/springframework/test/web/MockMvc.java", "src/main/java/com/x/test/Helper.java",
    "src/main/kotlin/com/x/spec/Schema.kt", "src/main/java/com/x/tests/Suite.java",
    "app/src/debug/java/com/x/test/Probe.java",
])
def test_names_and_test_named_packages_below_a_main_source_set_are_no_test_files(path):
    assert not is_test_path(path)


@pytest.mark.parametrize("path", [
    "src/main/java/a/Test.java", "src/main/java/a/Tests.kt", "src/main/java/a/IT.java", "src/main/java/a/Spec.kt",
    "src/main/java/a/Testing.java", "src/main/java/a/Contest.java", "src/main/kotlin/a/Latest.kt",
    "src/main/java/a/AUDIT.java", "src/main/java/a/Testimonial.kt", "app/AUDIT.java",
    # <X>IT counts by name only when X does not end in a capital letter: UserDAOIT is a test only in a test source set
    "app/UserDAOIT.java", "lib/HttpAPIIT.kt",
    # the name rule is a JVM convention: other languages keep their own rules
    "lib/FooTest.py", "lib/FooTest.go", "lib/FooTest.ts",
])
def test_other_names_are_not_test_files(path):
    assert not is_test_path(path)


def test_a_test_next_to_its_source_is_not_asked_for_a_test(tmp_path):
    root = _write(tmp_path, {"lib/com/acme/UserService.java": SOURCE,
                             "lib/com/acme/UserServiceTest.java": "class UserServiceTest {}\n"})
    assert _tests(root, "lib/com/acme/UserServiceTest.java") == []
    assert _tests(root, "lib/com/acme/UserService.java") == []


def test_a_main_class_named_like_a_test_is_asked_for_a_test(tmp_path):
    root = _write(tmp_path, {"src/main/java/com/squareup/javapoet/TypeSpec.java": "class TypeSpec {}\n",
                             "src/main/java/com/x/test/Helper.java": "class Helper {}\n"})
    assert _tests(root, "src/main/java/com/squareup/javapoet/TypeSpec.java") == [
        ("no test file named after this file was found (the check goes by file name)", "consider adding a test file (for example TypeSpecTest.java), or name the project's test files in test_presence.patterns")]
    assert _tests(root, "src/main/java/com/x/test/Helper.java") == [
        ("no test file named after this file was found (the check goes by file name)", "consider adding a test file (for example HelperTest.java), or name the project's test files in test_presence.patterns")]


def test_test_files_are_not_checked_for_tests(tmp_path):
    root = _write(tmp_path, {"src/integrationTest/java/a/FooIT.java": "class FooIT {}\n"})
    assert _tests(root, "src/integrationTest/java/a/FooIT.java") == []


def test_configured_patterns_replace_the_defaults(tmp_path):
    config = {"patterns": ["{stem}Check.{ext}"]}
    root = _write(tmp_path, {"src/main/java/com/acme/UserService.java": SOURCE,
                             "src/test/java/com/acme/UserServiceTest.java": "class X {}\n"})
    assert _tests(root, "src/main/java/com/acme/UserService.java", config) == [
        ("no test file matching test_presence.patterns was found", "consider adding a test file (for example UserServiceCheck.java), or adjust test_presence.patterns")]
    _write(root, {"src/test/java/com/acme/UserServiceCheck.java": "class X {}\n"})
    assert _tests(root, "src/main/java/com/acme/UserService.java", config) == []


def test_check_file_runs_the_test_file_check_for_both_extensions(tmp_path):
    root = _write(tmp_path, {"build.gradle.kts": "", "src/main/kotlin/com/acme/UserService.kt": KT_SOURCE,
                             "src/main/java/com/acme/Legacy.java": "package com.acme;\nclass Legacy {}\n",
                             "src/test/kotlin/com/acme/UserServiceTest.kt": "class UserServiceTest\n"})
    guard = Headrace(str(root))
    kt = guard.check_file("src/main/kotlin/com/acme/UserService.kt")
    java = guard.check_file("src/main/java/com/acme/Legacy.java")
    assert [v.type for v in kt.violations if v.type == "test_presence"] == []
    assert [v.suggestion for v in java.violations if v.type == "test_presence"] == [
        "consider adding a test file (for example LegacyTest.java), or name the project's test files in test_presence.patterns"]
    for result in (kt, java):
        assert not any(note.startswith("test file check") for note in result.skipped_checks), result.skipped_checks
