"""The extension constants of the table of languages (stage S5): src/headrace/language_suffixes.py, and the names that
moved into the table, each still importable from where it was."""
from headrace import language_table, languages


def test_the_moved_names_stay_importable_from_where_they_were():
    from headrace import language_suffixes
    from headrace.checkers import coverage, coverage_languages, coverage_rules
    for name in (name for name in vars(language_suffixes) if name.isupper()):
        assert getattr(languages, name) is getattr(language_suffixes, name), name
    for name in ("JVM_TEST_NAMES", "JVM_TEST_EXTENSIONS", "PHP_TEST_NAMES", "CSHARP_TEST_NAMES", "SWIFT_TEST_NAMES",
                 "CPP_TEST_NAMES"):
        assert getattr(coverage_rules, name) is getattr(language_table, name)
        assert getattr(coverage, name) is getattr(language_table, name)
    assert coverage_languages.R_TEST_NAMES is language_table.R_TEST_NAMES is coverage.R_TEST_NAMES


# The module-level names that main's modules bound and that stage S5 moved or removed, generated once by comparing
# main (ed80b6c4) with the stage's tree (a name bound by an assignment on main and not on the branch), and the three
# re-imports the review of S5 found lost (finding 2). Each must still import from where it was, as the object the
# table or the registry holds
MOVED_OR_REMOVED = {
    "languages": ("CPP_HEADER_SUFFIXES", "CPP_MARKER_SUFFIXES", "CPP_MODULE_SUFFIXES", "CPP_PART_SUFFIXES",
                  "CPP_SHARED_SUFFIXES", "CPP_SOURCE_SUFFIXES", "CPP_SUFFIXES", "CSHARP_SUFFIXES", "CSPROJ_SUFFIX",
                  "GO_SUFFIXES", "JAVASCRIPT_SUFFIXES", "JS_TS_SUFFIXES", "JVM_LANGUAGE_OF_SUFFIX", "JVM_SUFFIXES",
                  "MINIFIED_JS_SUFFIXES", "PHP_SUFFIXES", "PYTHON_SUFFIXES", "RUST_SUFFIXES", "R_DOCUMENT_SUFFIXES",
                  "R_SOURCE_SUFFIXES", "R_SUFFIXES", "SWIFT_MANIFEST", "SWIFT_MANIFEST_VARIANTS", "SWIFT_SUFFIXES",
                  "TYPESCRIPT_SUFFIXES", "XCODE_PROJECT_FILE", "JS_TS_LANGUAGES", "JVM_LANGUAGES"),
    "checkers.coverage_rules": ("CPP_TEST_NAMES", "CSHARP_TEST_NAMES", "JVM_TEST_EXTENSIONS", "JVM_TEST_NAMES",
                                "PHP_TEST_NAMES", "SWIFT_TEST_NAMES"),
    "checkers.coverage_languages": ("R_TEST_NAMES",),
    "checkers.dependency": ("JVM_LANGUAGES",),
    "checkers.duplication_tables": ("JS_FAMILY", "JVM_LANGUAGES"),
}
# main's values of the three re-imports and of the two tuples the rows now derive
MAIN_VALUES = {"JVM_LANGUAGES": ("java", "kotlin"), "JS_FAMILY": ("javascript", "typescript"),
               "JS_TS_LANGUAGES": ("javascript", "typescript")}


def test_every_name_main_bound_and_the_stage_moved_still_imports_from_where_it_was():
    import importlib
    from headrace.checkers import base
    sources = (language_table, languages, base)
    for module, names in MOVED_OR_REMOVED.items():
        loaded = importlib.import_module(f"headrace.{module}")
        for name in names:
            value = getattr(loaded, name)
            assert any(getattr(source, name, None) is value for source in sources), (module, name)
            if name in MAIN_VALUES:
                assert value == MAIN_VALUES[name], (module, name)
