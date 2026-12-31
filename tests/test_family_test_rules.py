"""The rules by which a directory or a Java, Kotlin, Rust or R file counts as a test (headrace.checkers.family_test_rules,
moved out of checkers.base by stream size-headroom with no change of behaviour); base.is_test_path applies them."""
from headrace.checkers.base import is_test_path
from headrace.checkers.family_test_rules import (RUST_TEST_DIR_NAMES, TEST_DIR_NAMES, in_jvm_test_directory,
                                               in_jvm_test_source_set, is_r_test_path, is_test_dir_name,
                                               jvm_main_source_set_end)


def test_the_test_directory_names_match_in_any_case():
    assert TEST_DIR_NAMES == {"tests", "test", "__tests__", "spec", "testdata"}
    assert is_test_dir_name("Tests") and not is_test_dir_name("testing")


def test_the_jvm_source_sets_decide_before_the_names():
    assert in_jvm_test_source_set(("app", "src", "androidTest", "java"))
    assert jvm_main_source_set_end(("src", "main", "java", "com")) == 2
    assert not in_jvm_test_directory(("src", "main", "java", "com", "x", "test"))
    assert in_jvm_test_directory(("test", "com"))
    assert is_test_path("src/test/java/A.java") and not is_test_path("src/main/java/test/ATest.java")
    assert is_test_path("lib/FooTest.kt") and not is_test_path("lib/Testing.kt")


def test_the_rust_and_r_rules():
    assert RUST_TEST_DIR_NAMES == {"tests", "benches", "testdata"}
    assert is_test_path("benches/b.rs") and not is_test_path("src/tests/m.rs") and is_test_path("src/m_test.rs")
    assert is_r_test_path(("inst", "tinytest"), "a.R") and is_r_test_path((), "test-a.R")
    assert not is_r_test_path(("R",), "helper-a.R")
