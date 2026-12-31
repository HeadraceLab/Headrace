"""The language set of a multi-language repository (design item 24, cluster C1): naming the languages, the extensions
a scan collects for a set, and the one file-language predicate every entry point uses.

Design tests 1 (normalize_languages), 15 (language_for_path with a set and the C++ roots) and 16 (scan_extensions).
"""
import pytest

from headrace.languages import normalize_languages, scan_extensions, PYTHON_SUFFIXES, JS_TS_SUFFIXES

NAMES = ("python", "javascript", "typescript", "go", "java", "kotlin", "rust", "php", "csharp", "swift", "cpp", "r")


# ---------- 1. normalize_languages ----------

@pytest.mark.parametrize("value", [None, "", " ", [], (), " , ,"])
def test_an_empty_value_means_detect(value):
    assert normalize_languages(value) == ()


def test_a_comma_separated_string_is_stripped_and_lower_cased():
    assert normalize_languages(" TypeScript , go ") == ("typescript", "go")


def test_a_list_keeps_its_order():
    assert normalize_languages(["go", "rust", "python"]) == ("go", "rust", "python")


def test_duplicates_drop_after_the_first_occurrence():
    assert normalize_languages("go,typescript,Go,go") == ("go", "typescript")


@pytest.mark.parametrize("name", NAMES)
def test_every_language_option_name_is_valid(name):
    assert normalize_languages(name) == (name,)


def test_an_unknown_name_raises_with_the_valid_names():
    with pytest.raises(ValueError) as caught:
        normalize_languages("go,fortran")
    takes = f"a language name ({', '.join(NAMES)}) or a list of them"
    assert str(caught.value) == f"language should be {takes}, not 'fortran'"


def test_a_value_of_another_type_raises():
    with pytest.raises(ValueError):
        normalize_languages(42)


# ---------- 16. scan_extensions ----------

def test_scan_extensions_of_a_string_is_today_s_set():
    assert scan_extensions("go") == set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES) | {".go"}
    assert scan_extensions("python") == set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES)


def test_scan_extensions_of_a_set_is_the_union():
    assert scan_extensions(("typescript", "go", "rust")) == \
        set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES) | {".go", ".rs"}
    assert scan_extensions(["kotlin", "cpp"]) == scan_extensions("kotlin") | scan_extensions("cpp")


def test_scan_extensions_of_an_empty_set_is_python_and_js_ts():
    assert scan_extensions(()) == set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES)


# ---------- 15. language_for_path with a set, the C++ roots, and a string as today ----------

from headrace.checkers.base import is_code_file, language_for_path  # noqa: E402
from headrace.languages import family_language  # noqa: E402

_TODAY = [
    ("a.py", "go", "python"), ("a.ts", "go", "typescript"), ("a.jsx", "python", "javascript"),
    ("a.go", "go", "go"), ("a.go", "typescript", None), ("a.rs", "typescript", None), ("a.kt", "java", "kotlin"),
    ("a.java", "kotlin", "java"), ("a.h", "cpp", "cpp"), ("a.h", "python", None), ("Package.swift", "swift", None),
    ("a.swift", "swift", "swift"), ("README.md", "go", None), ("Makefile", "cpp", None), ("b.cs", "csharp", "csharp"),
]


@pytest.mark.parametrize("path, language, expected", _TODAY)
def test_a_string_gives_today_s_answer(path, language, expected):
    assert language_for_path(path, language) == expected
    assert is_code_file(path, language) is (expected is not None)


def test_a_suffix_of_a_family_in_the_set_gives_the_language_it_names():
    languages = ("typescript", "go", "rust", "kotlin")
    assert language_for_path("svc/main.go", languages) == "go"
    assert language_for_path("crates/a/src/lib.rs", languages) == "rust"
    assert language_for_path("app/src/main/java/A.java", languages) == "java"
    assert language_for_path("app/src/main/kotlin/A.kt", languages) == "kotlin"
    assert language_for_path("web/a.tsx", languages) == "typescript"
    assert language_for_path("tools/a.py", languages) == "python"
    assert is_code_file("svc/main.go", languages)


def test_a_suffix_of_a_family_outside_the_set_gives_none():
    languages = ("typescript", "go")
    assert language_for_path("a.rs", languages) is None
    assert language_for_path("a.php", languages) is None
    assert language_for_path("Package.swift", ("python", "swift")) is None
    assert not is_code_file("a.rs", languages)


def test_family_language_takes_a_set():
    assert family_language(".go", ("typescript", "go")) == "go"
    assert family_language(".kt", ("python", "java")) == "kotlin"
    assert family_language(".rs", ("typescript", "go")) is None
    assert family_language(".go", "go") == "go"


def test_a_header_outside_every_cpp_root_gets_none_when_cpp_is_not_the_primary():
    languages = ("typescript", "cpp")
    roots = ["native/core"]
    assert language_for_path("native/core/include/a.h", languages, roots) == "cpp"
    assert language_for_path("ios/Bridge/a.h", languages, roots) is None
    assert language_for_path("native/core-extra/a.h", languages, roots) is None
    assert language_for_path("ios/Bridge/a.hpp", languages, roots) == "cpp"
    assert language_for_path("ios/Bridge/a.cc", languages, roots) == "cpp"
    assert language_for_path("ios/Bridge/a.H", languages, roots) is None
    assert not is_code_file("ios/Bridge/a.h", languages, roots)
    assert is_code_file("native/core/a.h", languages, roots)


def test_the_root_dot_holds_every_header():
    assert language_for_path("deep/dir/a.h", ("python", "cpp"), ["."]) == "cpp"


def test_without_cpp_roots_no_header_lies_inside_a_root():
    assert language_for_path("src/a.h", ("python", "cpp")) is None
    assert language_for_path("src/a.h", ("python", "cpp"), []) is None


def test_the_header_rule_leaves_a_cpp_primary_alone():
    assert language_for_path("anywhere/a.h", ("cpp", "python"), []) == "cpp"
    assert language_for_path("anywhere/a.h", "cpp") == "cpp"
