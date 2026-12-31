"""The size-debt split of cluster C (wishlist item 5; split-plan sections 2 and 7): the C#, Rust, PHP and JVM
modules and the naming and test-file checkers are split into smaller modules with no change of behaviour.

Each moved name is defined in its new module, no longer defined in the old one, and still offered by the old one as
the very same object (a re-export), so every import path stays. Each new module imports only the modules below it
(split-plan section 3). A class split by mixins keeps every method name, and its own body no longer defines the moved
methods."""
import ast
import importlib
from pathlib import Path

import pytest

from _split import assert_moved, headrace_imports

PACKAGE = Path(importlib.import_module("headrace").__file__).resolve().parent

# (old module, new module, the names moved, the package modules the new module may import)
MOVES = [
    ("csharp_symbols", "csharp_records", (
        "CsharpFunction", "CsharpType", "CsharpConstant", "CsharpUsing", "CsharpNamespace", "CsharpSymbols"), set()),
    ("csharp_symbols", "csharp_syntax", (
        "_PREDEFINED_TYPES", "_USING", "_USING_NAME", "_using_record", "TEST_ATTRIBUTES", "_GENERATED_ATTRIBUTE",
        "_IDENTIFIER", "_FUNCTION_MODIFIERS", "_LOCAL_FUNCTION_MODIFIERS", "_REJECT_WORDS", "_CONTROL_WORDS",
        "_ATTRIBUTE_NAME", "_OPERATOR", "_OPERATOR_LESS", "_OPERATOR_END", "_COMMA_SPACE",
        "_BRACKETS", "_PARENS", "_ANGLES_AND_PAREN", "_WORD", "_TUPLE_SUFFIX", "_TUPLE_FOLLOWER",
        "_STATEMENT_KEYWORDS", "_EXPRESSION_KEYWORDS", "_ASSIGNMENT_OR_BRACKET", "_ARROW_OR_PAREN", "_ANONYMOUS_METHOD",
        "_TUPLE_PREFIXES", "_bracket_pairs", "_paren_pairs", "_matching_paren", "_first_paren",
        "_strip_trailing_generic", "_name_at_end", "_arity", "_attribute_name", "has_attribute", "_is_test_attribute",
        "_tuple_return_type", "_function_head", "_opens_expression", "_lambda_body", "_arrow_after",
        # bracket_pairs: the leaf whose one function is _paren_pairs here (C#'s name for it; one source with the
        # reader of R's NAMESPACE, tests/test_bracket_pairs.py)
        "_expression_body"), {"csharp_records", "bracket_pairs"}),
    ("csharp_symbols", "csharp_suppressions", (
        "NAMING_SUPPRESSION_IDS", "_SUPPRESS_ATTRIBUTE", "_PRAGMA_WARNING", "_WARNING_ID", "_NAMING_ID",
        "_Suppressions", "_covers_naming"), {"csharp_syntax", "source_masking"}),
    ("csharp_symbols", "csharp_walk", (
        "_TYPE_MODIFIERS", "_CONSTANT_MODIFIERS", "_ATTRIBUTE_TARGETS", "_ITEM_FREE_TARGETS", "_TOKEN",
        "_ATTRIBUTE_OPEN", "_FOR_HEAD", "_ATTRIBUTE_TARGET", "_NAMESPACE", "_TYPE", "_DELEGATE", "_EXTENSION", "_CONST",
        "_CONSTANT_NAME", "_Frame", "_enum_members", "csharp_symbols", "_Offsets", "_DECLARATION_START",
        "_DECLARATION_END", "_declarations_blanked", "using_directive_texts"),
        {"csharp_syntax", "csharp_suppressions", "source_masking", "budgets"}),
    ("csharp_symbols", "csharp_references", (
        "MAX_REFERENCED_NAMES", "_REFERENCED_NAME", "_name_uses", "_aliases", "referenced_names", "reference_lines"),
        {"csharp_syntax", "csharp_walk", "source_masking"}),
    ("csharp_projects", "msbuild", (
        "_MAX_MANIFEST_BYTES", "_EVALUATED", "_GROUPS", "_OTHERWISE", "_REFUSED", "_ENDS_WITH", "MsbuildFacts",
        "_EMPTY_FACTS", "_Refused", "_condition_holds", "_read_bytes", "_read_facts"),
        {"log", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    ("csharp_projects", "csharp_resolve", (
        "_normalize", "_is_csharp", "CsharpLink", "file_namespaces", "_strip_global", "_scopes"), {"languages"}),
    ("csharp_projects", "csharp_index", (
        "PLATFORM_FOLDERS", "platform_folder", "different_platforms", "CsharpProjectIndex"),
        {"csharp_resolve", "csharp_symbols", "cycle_search", "languages", "budgets"}),
    ("rust_symbols", "rust_syntax", (
        "RustFunction", "RustType", "RustConstant", "RustImport", "RustModule", "RustMacro", "RustSymbols",
        "_SIGNATURE_TOKEN", "_signature_end", "_ANGLES", "_strip_generics", "_WHERE", "_SELF_TYPE",
        "_impl_header", "_normalize_visibility", "_modifiers", "_relative_to_file"), {"source_masking"}),
    ("rust_symbols", "rust_cfg", (
        "_PLATFORM_WORDS", "_PLATFORM_KEY", "_cfg_parts", "_cfg_call", "_platform_value", "cfg_mutually_exclusive",
        "_SCOPE_DEPTH", "_DOCTEST", "is_doctest_cfg", "_CFG_STRING", "_CFG_TOKEN", "_CFG_COMBINATORS",
        "_cfg_names_test", "cfg_requires_test"),
        {"source_masking"}),  # the one lexer of a cfg text's comments and strings (design K13, line L7; ledger 14-8)
    ("rust_symbols", "rust_attributes", (
        "_CFG_SPACE", "cfg_predicate", "_ATTRIBUTE_NAME", "_LINT_LIST", "_PATH_VALUE", "_TEST_ATTRIBUTES",
        "_attribute_info"),
        {"rust_cfg", "source_masking"}),  # and the one lexer of an attribute's comments (design K13, line L7; 14-8)
    ("rust_symbols", "rust_walk", (
        "_VISIBILITY", "_MODIFIERS", "_ITEM", "_MACRO_CALL", "_EXTERN_BLOCK", "_NAME", "_SPACE", "_TOKEN",
        "_ATTRIBUTE_START", "_STATEMENT_LIMIT", "_Frame", "_ALIAS", "_expand_use", "rust_symbols"),
        {"rust_attributes", "rust_cfg", "rust_syntax", "source_masking", "budgets"}),
    ("rust_symbols", "rust_lints", (
        "CARGO_MANIFEST", "_TARGET_DIRS", "_module_of", "_target_module", "module_path", "_TOML_SECTION", "_TOML_NAME",
        "normalize_crate_name", "cargo_package_name", "crate_root_of", "_FILE_LINTS", "_FILE_LINTS_LIMIT",
        "_LINT_WALK_LIMIT", "_file_lints", "_package_of", "_crate_of", "_TOML_TABLE", "_TOML_PATH", "_manifest_targets",
        "_candidate_roots", "_chain_lints", "module_allowed_lints", "_layout_lints", "_read_manifest",
        "rust_locations"),
        {"rust_walk", "budgets", "repository_files",  # budgets: another file's symbols asked for in the one place
        # (repair line R-E, H1); and the one reader of repository files (line R-C), a leaf of log and safe_io
         "source_decoding",  # and source_decoding, the one place source bytes become text (line R-F)
         "project_paths"}),  # and project_paths, the one judge of a path written in a file (K2 line 3)
    ("rust_crates", "cargo_toml", (
        "_MAX_NESTING", "_DISCOVERY_KEYS", "_DEPENDENCY_TABLES", "_TomlError", "_BARE_KEY", "_BARE_VALUE",
        "_INLINE_SPACE", "_SPACE", "_TomlReader", "_strings", "_text", "parse_manifest"), {"rust_symbols"}),
    ("rust_crates", "rust_module_index", (
        "empty_crate_model", "_package_finder", "_FILE", "_INTERNAL_FIRST", "_MAX_HOPS",
        "RustModuleGates", "RustModuleIndex"),
        {"rust_symbols", "rust_entries", "rust_globs",
         "project_paths"}),  # and project_paths, the one rule of a path written in a file (K2 line 3)
    # fix/bf-rust R0: the reading of the scan entries left rust_module_index (at its size limit) for a module of its
    # own; RUST_SUFFIX and _normalize went with it, rust_module_index and rust_crates re-export them
    ("rust_crates", "rust_entries", ("RUST_SUFFIX", "_normalize"), set()),
    ("rust_module_index", "rust_entries", (
        "RUST_SUFFIX", "_normalize", "_entry_names", "_aliases_and_scopes", "_index_entries",
        "_declare_exported_macros"), set()),
    ("php_symbols", "php_syntax", (
        "PhpFunction", "PhpType", "PhpConstant", "PhpImport", "PhpNamespace", "PhpSymbols", "_PHP_USE",
        "_php_use_paths", "_USE_TOKEN", "_KIND_WORDS", "use_imports",
        "_closing_brackets", "_closing_parentheses", "_after_unbraced_else", "_attribute_names",
        "_TEST_ATTRIBUTE", "_ATTRIBUTE_NAME", "_is_test_attribute", "_literal", "_SINGLE_QUOTED_ESCAPE",
        "_WINDOWS_ABSOLUTE", "_string_value", "_include_path", "_SUPPRESSION", "_TEST_DOC", "_Suppressions"),
        {"source_masking"}),
    ("php_symbols", "php_walk", (
        "_PHP_FUNCTION", "_PHP_TYPE", "_PHP_INCLUDE", "_PHP_INCLUDE_DIR", "_WALK", "_NAMESPACE", "_CLOSURE",
        "_NEW_CLASS", "_DEFINE", "_DEFINED_NAME", "_AFTER_DEFINED_NAME", "_CONSTANT_NAME", "_CASE_NAME",
        "_AFTER_KEYWORD", "_GUARD_FORMS", "_FUNCTION_MODIFIERS", "_TYPE_MODIFIERS", "_CONSTANT_MODIFIERS",
        "_TYPE_KINDS", "_STATEMENT_LIMIT", "_MARKER_HINT", "_Frame", "php_symbols"),
        {"php_guards", "php_syntax", "source_masking", "budgets"}),
    ("php_symbols", "php_guards", ("_GUARD_CONJUNCT", "_GUARD", "_IF_CONDITION", "_ALTERNATIVE_COLON"), {"php_syntax"}),
    ("php_packages", "php_composer", (
        "COMPOSER_MANIFEST", "PHP_SUFFIX", "_MAX_MANIFEST_BYTES", "AUTOLOAD_SECTIONS", "PREFIX_STANDARDS", "_VENDOR",
        "_PATH_LISTS", "_KIND_PREFIXES", "_empty_autoload", "_empty_manifest", "_paths", "_autoload", "parse_manifest",
        "_normalize", "_read_manifest", "find_composer_manifests", "empty_php_package_model", "_join",
        "build_package_model", "php_package_model", "project_php_packages", "split_import", "include_target",
        "_split_name", "_holds", "_excluded_pattern"), {"globs", "log", "repository_files",
                                                        "project_paths"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io; and the one judge of a written path (K2 line 3)
    ("jvm_symbols", "kotlin_symbols", (
        "JvmFunction", "JvmType", "JvmImport", "JvmConstant", "JvmProperty", "JvmSymbols", "_KOTLIN_IMPORT",
        "_KOTLIN_BACKTICKED", "_KOTLIN_RECEIVER_TYPE", "_KOTLIN_FUN", "_KOTLIN_KEYWORDS", "_KOTLIN_TYPE",
        "_KOTLIN_CONST", "_KOTLIN_TYPEALIAS", "_KOTLIN_PROPERTY", "_KOTLIN_PACKAGE", "_KOTLIN_ANNOTATION",
        "_KOTLIN_MODIFIERS", "_KOTLIN_AFTER_ANNOTATION", "_kotlin_symbols", "_KOTLIN_HEADER_STOP", "_closing_braces",
        "_enclosing_suppressions", "_KOTLIN_MODIFIER_WORDS", "_GENERIC_ARGUMENTS", "_kotlin_modifiers", "_is_name_char",
        "_annotation_start", "receiver_name", "_blank_spans", "_depths", "_closing_parens", "_kotlin_annotations",
        "_KOTLIN_SUPPRESS", "_KOTLIN_STRING_ARGUMENT", "_kotlin_suppressions", "_run_keyword", "_KOTLIN_FILE_JVM_NAME",
        "kotlin_jvm_name", "kotlin_file_facade"), {"source_masking"}),
    ("checkers.naming", "checkers.naming_languages", (
        "_chars_ok", "_is_snake", "_is_pascal", "_is_camel", "_is_upper_snake", "_is_kebab", "_is_mixed_caps",
        "_is_k_pascal", "STYLE_CHECKS", "STYLE_SEPARATOR", "style_members", "render_style", "NamingStyle",
        "CPP_FRAMEWORK_NAMES", "symbols_namespace_line", "_GO_TEST_PREFIXES", "_SWIFT_EXEMPT_PREFIXES",
        "_JVM_FIXED_FIELD_NAMES", "_RUST_FUNCTION_LINT", "_RUST_CLASS_LINT",
        "_RUST_CONSTANT_LINT", "_JVM_FUNCTION_NAME_SUPPRESSIONS", "_RUST_NO_MANGLE"),
        {"checkers/base", "go_symbols", "source_masking", "rust_symbols", "php_symbols", "csharp_symbols",
         "swift_symbols", "cpp_symbols", "source_walk", "jvm_symbols"}),
    ("checkers.coverage", "checkers.coverage_rules", (
        # JVM_TEST_NAMES, JVM_TEST_EXTENSIONS, PHP_TEST_NAMES, CSHARP_TEST_NAMES, SWIFT_TEST_NAMES and CPP_TEST_NAMES
        # moved on to the table of languages (stage S5), which coverage_rules re-exports (tests/test_language_table.py)
        "PYTHON_SOURCES", "JS_SOURCES", "JS_TEST_EXTENSIONS", "GO_SOURCES", "JVM_SOURCES",
        "RUST_SOURCES", "RUST_TEST_NAMES", "RUST_EXEMPT_NAMES", "PHP_SOURCES",
        "CSHARP_SOURCES", "SWIFT_SOURCES",
        "CPP_DEFAULT_TEST_NAME", "cpp_test_name_form", "GOOS", "GOARCH", "EXEMPT_NAMES",
        "_ABSENT_ERRNOS", "_ABSENT_WINERRORS", "_rust_needs_no_test", "PHP_EXEMPT_NAMES", "PHP_EXEMPT_DIRECTORIES",
        "_php_needs_no_test", "CSHARP_EXEMPT_DIRECTORY", "_CSHARP_TESTED_CONTAINERS", "_csharp_needs_no_test",
        "_SWIFT_UNTESTED_KINDS", "_SWIFT_BENCHMARKS", "_SWIFT_MAIN_ATTRIBUTES", "_swift_bases", "_SwiftTests",
        "_swift_declares_main", "_swift_declares_no_tested_code", "_is_regular_file", "PATTERN_PLACEHOLDERS",
        "_GLOB_SPECIAL", "_GLOB_START", "patterns_problem", "_glob_literal", "_fill", "_literal_ends", "_prefix_range",
        "_SortedIndex", "go_generic_stems", "go_custom_variant_stem", "_probe_error"),
        {"checkers/base", "php_symbols", "csharp_symbols", "swift_symbols",
         "language_table", "language_suffixes",  # the table of languages: test-file names, extensions (S5)
         "language_checks",  # TEST_FILE_READS, what the check reads of a file's code (engine-matrix, second look M3)
         "visible",  # class E (small-2): visible.shown_value quotes a pattern as written; visible depends on nothing
         "config_form"}),  # the append form of test_presence.patterns (stream append; check_base, below the checks)
    ("checkers.coverage", "checkers.coverage_languages", (
        "_SWIFT_AT_MAIN",),
        {"checkers/coverage_rules", "cpp_symbols", "languages", "php_packages", "csharp_projects", "swift_packages",
         "source_walk", "rust_symbols", "rust_crates", "r_packages", "r_symbols", "checkers/coverage_r",
         "safe_io", "language_table",  # safe_io's path probes (fix/python-314-315); R_TEST_NAMES (stage S5)
         "budgets",  # a C++ part's symbols asked for in the one place, too heavy a value (repair line R-E, H1)
         # a Swift module file's types asked for in the one place with Swift's walker, which coverage_rules' helper
         # called before (repair line R-E, brief w76 ruling 1: the walker is handed to the one place, not hidden in a
         # helper the guard cannot follow)
         "swift_symbols",
         "repository_files",  # and the one reader of repository files (line R-C), a leaf of log and safe_io
         "source_decoding"}),  # and source_decoding, the one place source bytes become text (line R-F)
]

# (module, class, mixin module, mixin class, the methods moved into the mixin)
MIXINS = [
    ("csharp_index", "CsharpProjectIndex", "csharp_resolve", "_CsharpResolve", (
        "_index_entries", "_note", "_entry_types", "_declared", "_enclosing", "_type_files", "links", "_resolve",
        "_uses_member", "_project_tables", "locate", "targets", "implicit_targets", "is_external", "resolve_using",
        "_alias_paths", "_scope_of", "_scoped", "_own")),
    ("checkers.naming", "NamingChecker", "checkers.naming_languages", "_NamingLanguages", (
        "_check_go", "_check_rust", "_check_php", "_csharp_class_ok", "_check_csharp", "_check_swift", "_check_cpp",
        "_check_jvm")),
    ("checkers.coverage", "TestCoverageChecker", "checkers.coverage_languages", "_CoverageLanguages", (
        "_rust_test_only", "_php_packages", "_csharp_projects", "_swift_modules", "_swift_needs_no_test",
        "_cpp_needs_no_test", "_swift_program_module", "_swift_benchmarks", "_csharp_project_test", "_php_dev_test",
        "_rust_inline_tests", "_cpp_index")),
]


def _path(module: str) -> Path:
    return PACKAGE.joinpath(*module.split(".")).with_suffix(".py")


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[f"{m[0]}->{m[1]}" for m in MOVES])
def test_the_names_moved_unchanged_and_the_old_module_reexports_them(old, new, names, allowed):
    assert_moved(f"headrace.{old}", f"headrace.{new}", names)


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[f"{m[1]}" for m in MOVES])
def test_the_new_module_imports_only_modules_below_it(old, new, names, allowed):
    assert headrace_imports(_path(new)) <= set(allowed)


@pytest.mark.parametrize("module, cls, mixin_module, mixin, methods", MIXINS, ids=[f"{m[1]}<-{m[3]}" for m in MIXINS])
def test_the_class_keeps_every_method_through_its_mixin(module, cls, mixin_module, mixin, methods):
    owner = getattr(importlib.import_module(f"headrace.{module}"), cls)
    base = getattr(importlib.import_module(f"headrace.{mixin_module}"), mixin)
    assert base in owner.__mro__
    for name in methods:
        assert hasattr(owner, name), name
        assert name in vars(base), f"{mixin} does not define {name}"
        assert name not in vars(owner), f"{cls} still defines {name}"
    tree = ast.parse(_path(module).read_text(encoding="utf-8"))
    body = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls).body
    assert not {node.name for node in body if isinstance(node, ast.FunctionDef)} & set(methods)
