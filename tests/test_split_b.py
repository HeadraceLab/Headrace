"""The size-debt split of cluster B (Swift and masking): the oversized modules source_masking, swift_symbols,
swift_xcode and swift_packages are split into smaller modules with no change of behaviour. Each moved name is defined
by its new module and re-exported by the old one as the very same object; each new module imports only what the
plan's import graph allows (split-plan.md, sections 2 and 3)."""
from pathlib import Path

import pytest

from _split import assert_moved, headrace_imports
from headrace import source_masking

PACKAGE = Path(source_masking.__file__).resolve().parent

# ---------- source_masking ----------

MASKING_MOVES = {
    "masking_lexicon": ("_word", "_blank", "_quote_stop", "_quoted_end", "_escaped_run", "_block_comment_end"),
    "masking_jvm_php": ("_DOLLARS", "_KOTLIN_REGULAR_STOP", "_KOTLIN_RAW_STOP", "_KOTLIN_TEMPLATE_STOP",
                        "_kotlin_template_start", "_kotlin_string_end", "_PHP_STRING_STOP", "_PHP_INTERPOLATION_STOP",
                        "_php_string_end", "_PHP_OPEN_TAG", "_PHP_HALT_CALL", "_PHP_HEREDOC"),
    "masking_csharp": ("_CS_REGULAR_STOP", "_CS_VERBATIM_STOP", "_CS_PLAIN_STOP", "_CS_VERBATIM_PLAIN_STOP",
                       "_CS_RAW_STOP", "_CS_RAW_PLAIN_STOP", "_CS_HOLE_STOP", "_CS_FORMAT_STOP", "_CS_CLOSING_BRACES",
                       "_csharp_string_end", "_CS_DIRECTIVE_NAME"),
    "masking_swift": ("_SW_SINGLE_STOP", "_SW_TRIPLE_STOP", "_SW_HOLE_STOP", "_SW_HASHES", "_SW_BARE_REGEX_STOP",
                      "_SW_OPERAND_END", "_SW_KEYWORD_BEFORE", "_swift_bare_regex_end", "_swift_literal",
                      "_merge_spans"),
    "masking_cpp": ("_CPP_PP_CHARS", "_CPP_DEAD_TOKEN", "_CPP_DIRECTIVE_STOP", "_line_comment_end",
                    "_cpp_directive_end", "_cpp_if_zero_end", "_cpp_pp_number_start", "_CPP_IF_ZERO"),
}
# The masking family imports nothing else from the package but the leaf languages: the lexical helpers are a leaf,
# each language's lexer imports only them (masking_r also languages, for the one is_r_document rule, ruling F2 of the
# self-compliance work), and source_masking imports the language modules
MASKING_IMPORTS = {
    "masking_lexicon": set(),
    "masking_jvm_php": {"masking_lexicon"},
    "masking_csharp": {"masking_lexicon"},
    "masking_swift": {"masking_lexicon"},
    "masking_cpp": {"masking_lexicon"},
    "masking_r": {"masking_lexicon", "languages"},  # The R milestone (item 25): a lexer of its own, imported by source_masking
    "masking_translation": set(),  # Repair line R-F: Java's translation before lexing, a leaf
    "source_masking": set(MASKING_MOVES) | {"masking_r", "masking_translation"},
}


@pytest.mark.parametrize("module", sorted(MASKING_MOVES))
def test_the_masking_helpers_moved_out_of_source_masking(module):
    assert_moved(source_masking, f"headrace.{module}", MASKING_MOVES[module])


@pytest.mark.parametrize("module", sorted(MASKING_IMPORTS))
def test_the_masking_modules_import_only_each_other(module):
    assert headrace_imports(PACKAGE / f"{module}.py") <= MASKING_IMPORTS[module]


# ---------- swift_symbols ----------

SWIFT_SYMBOLS_MOVES = {
    # The records and the tables the checks share sit below the walker and the reference readers, which both use them
    "swift_records": ("Gates", "SwiftType", "SwiftFunction", "SwiftConstant", "SwiftImport", "SwiftSymbols",
                      "GenericNames", "MAX_REFERENCED_NAMES", "TEST_ATTRIBUTE", "NATIVE_ATTRIBUTES",
                      "SWIFTLINT_IDENTIFIER", "SWIFTLINT_TYPE", "SWIFTLINT_ALL", "SWIFT_FORMAT_NAMING_RULE",
                      "ACCESS_LEVELS", "TYPE_KINDS", "_MODIFIERS", "_TYPE_HEADS", "_DECLARATION_IMPORT_KINDS",
                      "_ACCESSOR_WORDS", "_TAIL_WORDS", "_MAX_RUN", "MAX_IF_DEPTH", "GATES_TRUNCATED"),
    # The tokens of a masked source and the pairs of their brackets, which the walker reads
    "swift_tokens": ("_TOKEN", "_DIRECTIVES", "_CONDITION_SPACE", "_Token", "_tokens", "_pairs"),
    # The reader of the parts of a declaration head, which holds nothing of the walk
    "swift_heads": ("_GENERIC_STOP_WORDS",),
    # The declaration walker, a state machine that reads the heads through swift_heads
    "swift_walk": ("_Frame", "_BRACE_FRAMES", "_access", "_Record", "_Walk"),
    # The readers of names and members that need no recognizer run (references and reference_lines, which run
    # swift_symbols, stay with it)
    "swift_references": ("_merged", "swift_constant_entry", "_NAME", "_SKIPPED_LINE", "_uses", "own_names",
                         "generic_scopes", "_LOWER_KEYWORDS", "_IMPLICIT_AFTER_WORDS", "_IMPLICIT_AFTER",
                         "_OPERATOR_CHARACTERS", "_MEMBER_ACCESS", "_implicit_member", "_called", "_after_func",
                         "member_references", "_ACCESS_RANK", "declared_members"),
}
# The Swift recognizer imports only the masking and its own modules, so checkers.base can still ask it about
# generated files and test paths
SWIFT_SYMBOLS_IMPORTS = {
    # budgets: the limit of the row "#if depth" and the frame of a cut stack built from it (line K16 Qt, N-89); it is
    # below every module of the package
    "swift_records": {"budgets"},
    "swift_tokens": set(),
    "swift_heads": {"swift_records", "swift_tokens"},
    # budgets: the weight of the type paths the walk builds (repair line R-E)
    "swift_walk": {"swift_records", "swift_tokens", "swift_heads", "budgets"},
    "swift_references": {"swift_records"},
    # language_table: SWIFT_TEST_DIR_NAMES and SWIFT_TEST_DIR_SUFFIXES, which it re-exports (lang-guard-family C9)
    "swift_symbols": {"source_masking", "language_table"} | set(SWIFT_SYMBOLS_MOVES),
}


@pytest.mark.parametrize("module", sorted(SWIFT_SYMBOLS_MOVES))
def test_the_swift_recognizer_parts_moved_out_of_swift_symbols(module):
    from headrace import swift_symbols
    assert_moved(swift_symbols, f"headrace.{module}", SWIFT_SYMBOLS_MOVES[module])


@pytest.mark.parametrize("module", sorted(SWIFT_SYMBOLS_IMPORTS))
def test_the_swift_recognizer_modules_import_only_their_lower_parts(module):
    assert headrace_imports(PACKAGE / f"{module}.py") <= SWIFT_SYMBOLS_IMPORTS[module]


# ---------- swift_xcode ----------

# The literal reader of the property list (tokens and objects) and the tables it shares with the target resolution
PBXPROJ_MOVED = ("_MAX_PBXPROJ_OBJECTS", "_MAX_PBXPROJ_DEPTH", "_GROUP", "_FILE_REFERENCE", "_SYNCHRONIZED_GROUP",
                 "_EXCEPTION_SET", "_KEPT_KINDS", "_SCALAR_KEYS", "_LIST_KEYS", "_MODULE_NAME", "_PRODUCT_NAME",
                 "_PBX_TOKEN", "_ESCAPE", "_ESCAPED", "_SCALAR", "_PUNCTUATION", "_OPENER_OF", "_ROOT", "_OBJECTS",
                 "_OBJECT", "_LIST", "_SETTINGS", "_SKIP", "_KEY", "_EQUALS", "_VALUE", "_END", "_RESYNC",
                 "_unescape", "_string_end", "_tokens", "_objects")


def test_the_property_list_reader_moved_out_of_swift_xcode():
    assert_moved("headrace.swift_xcode", "headrace.swift_pbxproj", PBXPROJ_MOVED)


def test_the_property_list_reader_is_a_leaf_and_swift_xcode_imports_only_it():
    assert headrace_imports(PACKAGE / "swift_pbxproj.py") == set()
    # budgets: the number of the row "xcode model", asked once (repair line R-E); budgets is below every module
    # project_paths: a membership exception is made relative to its folder by the one judge of a written path (K2
    # line 3); it imports nothing from the package
    assert headrace_imports(PACKAGE / "swift_xcode.py") <= {"swift_pbxproj", "budgets", "project_paths"}


# ---------- swift_packages ----------

MANIFEST_MOVED = ("_MAX_MANIFEST_BYTES", "_MAX_NESTING", "TARGET_KINDS", "PRODUCT_KINDS", "_DEPENDENCY_CALLS",
                  "_OPENERS", "_CLOSERS", "_MANIFEST_TOKEN", "_VALUE_ENDS", "_empty_manifest", "_manifest_tokens",
                  "_bracket_pairs", "_Manifest", "read_package_manifest", "_bindings", "_target_regions")


def test_the_manifest_reader_moved_out_of_swift_packages():
    assert_moved("headrace.swift_packages", "headrace.swift_manifest", MANIFEST_MOVED)


def test_the_manifest_reader_reads_text_only():
    """It imports only the masking, budgets for the bound on what its bindings expand to (repair line R-E), and the
    table of file kinds for its read cap alone: it opens no file and writes no log"""
    # repository_files: the manifest's read cap, held in line R-C's table of file kinds (one number, one home; repair
    # line R-E after the join), a leaf of log, safe_io and result_notes
    assert headrace_imports(PACKAGE / "swift_manifest.py") <= {"source_masking", "budgets", "repository_files"}


# The reading of the files the model needs (manifests, Xcode project files with their memo), the Xcode targets, and
# the path helpers they share with the model and the module index
PACKAGE_FILES_MOVED = ("_XCODE_PROJECT_SUFFIX", "_is_swift_source", "_join", "_under", "_package_key", "_Directory",
                       "_read_manifests", "_read_manifest", "_PBXPROJ_MEMO", "_PBXPROJ_MEMO_SIZE",
                       "_PBXPROJ_MEMO_CHARACTERS", "_MODEL_OUTPUT_FACTOR", "_result_characters", "_remember_pbxproj",
                       "_over_budget_warning", "_read_pbxproj", "_in_project", "_relative_entries", "_below",
                       "_MAX_FOLDER_SETS", "_FolderOwners", "_xcode_targets", "_at_or_under_one", "_holds")


def test_the_package_file_reading_moved_out_of_swift_packages():
    assert_moved("headrace.swift_packages", "headrace.swift_package_files", PACKAGE_FILES_MOVED)


def test_the_package_file_reading_imports_only_lower_modules():
    # project_paths: the one judge of a path written in a file (K2 line 3), a leaf
    assert headrace_imports(PACKAGE / "swift_package_files.py") <= {"languages", "log", "repository_files", "swift_manifest",
                                                                     "swift_xcode", "budgets", "project_place",
                                                                     "project_paths"}


# The import directives and the links they make, below the module index that reads them
INDEX_LINKS_MOVED = ("_normalize", "_TYPE_IMPORT_KINDS", "_FUNCTION_IMPORT_KIND", "_DECLARATION_IMPORT_KINDS",
                     "_FILE_SCOPED", "SwiftImport", "parse_import", "SwiftLink", "_PUBLIC", "_PACKAGE", "_type_items",
                     "_declared_names", "_ALL", "_PUBLIC_ONLY", "_WITH_PACKAGE")
INDEX_IMPORTS = {
    "swift_index_links": {"swift_package_files"},
    "swift_index_modules": {"swift_package_files", "swift_index_links", "cycle_search"},
    "swift_index": {"swift_symbols", "swift_package_files", "swift_index_links", "swift_index_modules"},
}


def test_the_import_directives_moved_out_of_swift_packages():
    assert_moved("headrace.swift_packages", "headrace.swift_index_links", INDEX_LINKS_MOVED)


def test_the_module_index_moved_out_of_swift_packages_and_keeps_its_import_path():
    assert_moved("headrace.swift_packages", "headrace.swift_index", ("SwiftModuleIndex",))


def test_the_module_index_gets_the_methods_of_its_mixins_from_them():
    # SwiftModuleIndex keeps __init__ and the model's questions; its modules and visibility, and its entries and links,
    # are mixins (split-plan R5)
    from headrace.swift_index import SwiftModuleIndex
    from headrace.swift_index_links import _IndexLinks
    from headrace.swift_index_modules import _IndexModules
    for holder in (_IndexModules, _IndexLinks):
        assert holder in SwiftModuleIndex.__mro__, holder.__name__
        for name in [name for name in vars(holder) if not (name.startswith("__") and name.endswith("__"))]:
            assert getattr(SwiftModuleIndex, name) is vars(holder)[name], name


@pytest.mark.parametrize("module", sorted(INDEX_IMPORTS))
def test_the_module_index_modules_import_only_lower_modules(module):
    assert headrace_imports(PACKAGE / f"{module}.py") <= INDEX_IMPORTS[module]
