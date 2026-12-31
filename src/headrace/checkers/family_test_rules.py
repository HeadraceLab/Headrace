"""The rules by which a directory or a Java, Kotlin, Rust or R file counts as a test (base.is_test_path applies them;
moved out of base with no change of behaviour by stream size-headroom, queue row SZ-1)."""
import posixpath
import re

from ..language_table import GENERIC_TEST_DIRS


# Test directories (the table of languages holds them in the order init proposes them, GENERIC_TEST_DIRS); testdata
# also holds Go test fixtures (the Go toolchain ignores it, so it may contain .go files that do not build), and for
# every language its files count as test files
TEST_DIR_NAMES = frozenset(GENERIC_TEST_DIRS)


def is_test_dir_name(name: str) -> bool:
    """Whether a directory name is a test directory (tests, test, __tests__, spec, testdata; case-insensitive)"""
    return name.lower() in TEST_DIR_NAMES


def in_jvm_test_source_set(directories) -> bool:
    """Whether a directory (its path components) lies below a JVM test source set: src/test, or src/<name> whose name
    ends in Test or test (androidTest, integrationTest, functionalTest, jvmTest), at any depth"""
    return any(directories[i] == "src" and directories[i + 1].endswith(("Test", "test"))
               for i in range(len(directories) - 1))


def jvm_main_source_set_end(directories) -> int:
    """The number of leading path components up to and including the first JVM main source set among directories:
    src/main, or src/<set>/java or src/<set>/kotlin (jvmMain, commonMain, debug; a <set> that ends in Test or test is a
    test source set, which in_jvm_test_source_set recognizes first); 0 when they lie below none"""
    for i in range(len(directories) - 1):
        if directories[i] != "src":
            continue
        if directories[i + 1] == "main":
            return i + 2
        # (a test source set, src/<name>Test, is recognized first: see _is_jvm_test_path)
        if i + 2 < len(directories) and directories[i + 2] in ("java", "kotlin"):
            return i + 3
    return 0


# The stem of a Java or Kotlin test file: <X>Test, <X>Tests, <X>Spec, <X>IT where X does not end in a capital (so
# AUDIT is no test), Test<X> where X starts with a capital, a digit or _ (so Testing is no test)
_JVM_TEST_STEM = re.compile(r".+(?:Test|Tests|Spec)|.*[^A-Z]IT|Test[A-Z0-9_].*")


def main_code_whatever_its_name(rel: str) -> bool:
    """Whether a file is main code by its family's path rule whatever its name, so that no pattern takes it for a test
    file: a Java or Kotlin file below a main source set (src/main, src/<set>/java, src/<set>/kotlin) and below no test
    source set or test directory (repair 3 of test-file-salvage; the default names refuse it already). No other family
    has such a rule: the others make a file a test by its directory or its name, never main code by its directory."""
    from ..languages import JVM_SUFFIXES
    if posixpath.splitext(rel)[1].lower() not in {suffix.lower() for suffix in JVM_SUFFIXES}:
        return False
    directories = rel.split("/")[:-1]
    return not in_jvm_test_directory(directories) and bool(jvm_main_source_set_end(directories))


def in_jvm_test_directory(directories) -> bool:
    """Whether the Java and Kotlin files of a directory (its path components) are test files whatever their names:
    it lies below a test source set (in_jvm_test_source_set), or a test directory (is_test_dir_name) lies above it
    that is not a package directory below a main source set (src/main/java/com/x/test holds main code)"""
    if in_jvm_test_source_set(directories):
        return True
    end = jvm_main_source_set_end(directories)
    return any(is_test_dir_name(part) for part in (directories[:end] if end else directories))


def _is_jvm_test_path(directories, name: str) -> bool:
    """Whether a Java or Kotlin file is a test file: it lies below a test source set; otherwise, below a main source
    set it is main code (Maven and Gradle decide what main code sees by the source set, not by the file name or by a
    package directory named test or spec), and outside one it is a test file when a directory above it is a test
    directory or its stem is named like a test (_JVM_TEST_STEM)"""
    if in_jvm_test_directory(directories):
        return True
    if jvm_main_source_set_end(directories):
        return False
    return bool(_JVM_TEST_STEM.fullmatch(name.rsplit(".", 1)[0]))


# The directories of a Rust package whose files are test files: integration tests and benchmarks (cargo's tests/ and
# benches/), and test data
RUST_TEST_DIR_NAMES = frozenset({"tests", "benches", "testdata"})


def _is_rust_test_path(directories, name: str) -> bool:
    """A Rust file is a test file when it lies below tests, benches or testdata outside any src directory (cargo's
    integration tests and benchmarks: a module directory named test or tests below src is main code), or when it is
    named <stem>_test.rs or <stem>_tests.rs"""
    for part in directories:
        if part == "src":
            break
        if part.lower() in RUST_TEST_DIR_NAMES:
            return True
    return name.endswith(("_test.rs", "_tests.rs"))


def is_r_test_path(directories, name: str) -> bool:
    """The R test rule (design 7, L2): below a directory named tests or the inst/tinytest directory, or named
    test-* or test_* (helper-* and setup-* files are test code below tests/ only)"""
    directories = list(directories)
    return "tests" in directories or any(directories[i:i + 2] == ["inst", "tinytest"]
                                         for i in range(len(directories) - 1)) or name.startswith(("test-", "test_"))
