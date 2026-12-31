"""The size-debt split of the pipeline (cluster D): oversized modules split into smaller ones with no change of
behaviour. For every new module: the names moved into it are the very objects its old module still offers (a
re-export) and the old module no longer defines them; at load time it reaches no module its hub does not reach (on
paths through none of the modules split out of it), but for the other modules split out of the hub and the modules
it took over, and it never imports the hub; a class split into mixins keeps every method name, and its body no
longer defines the moved ones."""
import ast
import importlib
import inspect
from pathlib import Path

import pytest

from _split import assert_moved, import_graph, outside_boundary

import headrace

PACKAGE = Path(headrace.__file__).resolve().parent

# New module -> (old module, the module-level names moved into it)
MOVED = {
    "skip_notes": ("core", (
        "FUNCTION_LENGTH_SKIPS", "JS_FUNCTION_LENGTH_SKIPS", "GO_FUNCTION_LENGTH_SKIPS", "JAVA_FUNCTION_LENGTH_SKIPS",
        "KOTLIN_FUNCTION_LENGTH_SKIPS", "RUST_FUNCTION_LENGTH_SKIPS", "PHP_FUNCTION_LENGTH_SKIPS",
        "CSHARP_FUNCTION_LENGTH_SKIPS", "SWIFT_FUNCTION_LENGTH_SKIPS", "CPP_FUNCTION_LENGTH_SKIPS",
        "FUNCTION_LENGTH_LABELS", "GRAMMAR_LOAD_FAILED_SKIP", "grammar_load_failed_note", "function_length_skip",
        "content_tree_sitter_skip", "GO_FILE_OUTSIDE_GO_PROJECT", "JVM_FILE_OUTSIDE_JVM_PROJECT",
        "RUST_FILE_OUTSIDE_RUST_PROJECT", "PHP_FILE_OUTSIDE_PHP_PROJECT", "CSHARP_FILE_OUTSIDE_CSHARP_PROJECT",
        "SWIFT_FILE_OUTSIDE_SWIFT_PROJECT", "CPP_FILE_OUTSIDE_CPP_PROJECT", "SWIFT_MANIFEST_NOTE",
        "GITIGNORED_FILE_NOTE", "GENERATED_FILE_SKIPS", "MINIFIED_FILE_SKIP")),
    "core_scope": ("core", ("MAX_NAME_CHARS",)),
    # core reached 500 lines; the points of a check result and its verdict moved on into core_score (feature wishes of
    # 2026-11-20, cluster A)
    "core_score": ("core", ("SEVERITY_SCORES", "ZERO_POINT_INFO_TYPES", "violation_points", "DUPLICATION_MAX_SCORE",
                            "risk_score_of", "SEVERITY_NAMES", "_SEVERITY_PLURALS", "severity_counts_text",
                            "block_reason", "risk_level_of", "decide")),
    # Defined next to its reader _unchecked_note: an imported name compiles differently in NAME.items() (Python 3.12)
    "core_skips": ("core", ("FILE_OUTSIDE_PROJECT_NOTES",)),
    "jvm_packages": ("sync", ("_PACKAGE", "JvmPackageIndex", "_EMPTY_INDEX")),
    "resolution": ("sync", (
        "JS_EXTENSIONS", "TS_SOURCE_FOR", "ResolutionContext", "FamilyIndex", "_files", "_jvm_of_scan", "_rust_of_scan",
        "_php_of_scan", "_swift_of_scan", "_csharp_of_scan", "_cpp_of_scan", "CPP_MANIFESTS", "FAMILY_INDEXES",
        "rust_import_scopes", "ImportResolver")),
    "sync_graph": ("sync", ("IMPORT_RELATIONS", "GENERATOR", "NODE_KINDS", "_node_kind", "_symbol_name")),
    "ts_languages": ("tree_sitter_parser", (
        "TSNode", "TSFileResult", "_TS_LANGUAGE_RULES", "_NAMED_FUNCTION_NODES", "_JS_VARIABLE_DECLARATIONS",
        "_JS_FUNCTION_VALUES", "_SPAN", "_FIRST_LINE", "_SCOPE", "_TREE_SITTER_NAMES", "_HEADRACE_NAMES",
        "_FUNCTION_BODIES", "_CPP_TRY_BODY",
        "_CPP_WRAPPERS", "_SWIFT_SUBSCRIPT_BODY", "_BRACES", "tree_sitter_language", "counts_unread_functions",
        "_brace_pairs", "_TS_CONTAINER_TYPES")),
    # The tables whose methods the visiting methods call stay with them, or are bound there by assignment
    # (_TS_CONTAINER_TYPES): Python 3.12 compiles NAME.attr(...) differently for an imported NAME
    "ts_visit": ("tree_sitter_parser", ("_TS_RECOVERY_STOPS", "_SWIFT_KEYWORD_NAMES", "_count_nested_functions")),
    # (the C++ name helpers moved on to ts_cpp_names, stream size-headroom: private, read by ts_visit alone)
    "ts_worker_io": ("ts_worker", (
        "TIMEOUT_ENV", "MEMORY_ENV", "STARTUP_TIMEOUT_ENV", "RETRY_ENV", "WORKERS_ENV", "DEFAULT_TIMEOUT",
        "DEFAULT_MEMORY_MB", "DEFAULT_STARTUP_TIMEOUT", "DEFAULT_RETRY_SECONDS", "MAX_CONSECUTIVE_FAILURES",
        "RECENT_FAILURES", "TIMED_OUT", "OVER_MEMORY", "WORKER_FAILED", "GRAMMAR_MISSING", "WORKER_DISABLED",
        "_COUNTED_FAILURES", "DISABLED_DETAIL", "_SELF_EXIT_GRACE", "_POLL_SECONDS", "TreeSitterFailure",
        "_warned", "_warned_lock", "_warn_once", "positive_setting", "timeout_seconds", "memory_limit_bytes",
        "startup_timeout_seconds", "retry_seconds", "pool_workers", "_Slot")),
    # (resident_bytes moved on into children, the one reading of a child's memory: line K8 L1; both still offer it)
    "prescreen": ("parse_isolation", (
        "_NFKC_EXPANSION", "_NAME_OK", "_NAME_HEAVY", "_NAME_LONG",
        "_IMPORT_KEYWORDS", "_AFTER_KEYWORD", "_STATEMENT_BOUNDARY", "_INLINE_SPACE", "_IMPORT_END",
        "_SCAN_CHUNK", "_SEPARATORS_AS_COMMA", "_LEX_CODE", "_LEX_LINE_END", "_LEX_STRING_END",
        "_TEMPLATE_PREFIX", "_starts_statement", "_expansion",
        "_measure_file", "_measure_statements", "_string_spans", "_measure_imports", "_scan_imports",
        "_has_long_import", "_scan_names", "_measure_names")),
    # repair line R-E (the lead's ruling 5 of 2026-12-12): the numbers of the weight of a name moved on into the one
    # table of what may be built, which every language's recognizers read; prescreen and parse_isolation offer them
    "budgets": ("prescreen", ("DOTTED_SEGMENTS", "HEAVY_NAME_BUDGET", "HEAVY_FILE_BUDGET")),
    "checkers/dependency_languages": ("checkers/dependency", ("swift_import_text",)),
    "checkers/dependency_packages": ("checkers/dependency", ("_PHP_KINDS",)),
    "checkers/dependency_classify": ("checkers/dependency", (
        "_NO_FILES", "JS_RESOLVE_EXTENSIONS", "DISK_INDEX_FAMILIES")),
    "checkers/duplication_keys": ("checkers/duplication", (
        "_php_key", "_cpp_type_key", "_cpp_function_key", "_cpp_unqualified", "_cpp_entry_records",
        "_SWIFT_VISIBLE", "_SWIFT_FILE_SCOPED", "_swift_entry_types", "_APPLE_PLATFORMS", "_absent_on", "_atom",
        "_unwrapped", "_or_terms", "_negated_os", "_and_terms", "_normalized", "_conditions_exclusive",
        "swift_gates_exclusive", "_csharp_key", "_RustCrates")),
    "checkers/duplication_content": ("checkers/duplication", (
        "_CONTENT_HASH", "_content_short_name", "_valid_content_record", "_declared_with_tests", "declared_functions")),
    "file_info": ("scanner", (
        "PARSE_ERRORS", "count_lines", "file_digest", "describe_error", "_ContentRanges",
        "_CONTENT_RANGES", "_masked_source", "_note_ranges", "repeated_definitions", "nested_copy", "FileInfo")),
    "python_scan": ("scanner", (
        "_import_from_targets", "_COMPOUND_CHILDREN", "module_level_function_nodes", "_module_level_functions",
        "PythonSymbols", "parse_python_source", "_is_type_checking", "_mark_type_checking_imports")),
    "project_map": ("scanner", (
        "scan_warnings", "functions_by_family", "function_count", "FUNCTION_LENGTH_FAMILIES", "_extension_family",
        "function_definitions_by_file", "function_lengths_by_file", "function_sizes_by_file", "build_project_map",
        "_drop_cpp_test_exports", "_drop_swift_test_exports", "_drop_csharp_test_exports", "_drop_php_test_exports",
        "_locate_rust_files", "report_parse_errors")),
    "scan_entries/go": ("scanner", (
        "_Positions", "_ordered", "_blank_nested", "_GO_FUNC", "_GO_TYPE_PARAMS", "_GO_TYPE", "_GO_TYPE_GROUP",
        "_GO_GROUP_SPEC", "_NON_BLANK_LINE", "_GO_IMPORT", "_GO_IMPORT_GROUP", "_GO_GROUP_IMPORT",
        "_go_group_specs", "_at_line_start", "_go_type_groups", "_go_struct_and_interface_types", "_go_imports",
        "parse_go_source")),
    "scan_entries/jvm": ("scanner", (
        "parse_kotlin_source",)),
    "scan_entries/rust": ("scanner", (
        "parse_rust_source", "gated_rust_modules", "_rust_classes")),
    "scan_entries/php": ("scanner", (
        "parse_php_source",)),
    "js_scan": ("scanner", (
        "_js_keyword", "_JS_IMPORT_PATTERNS", "_JS_IMPORT_CLAUSE_START", "_JS_IMPORT_CLAUSE",
        "_JS_EXPORT_BRACE_START", "_JS_EXPORT_STAR", "_JS_TYPE_ONLY_IMPORT", "_JS_TYPE_ONLY_EXPORT",
        "_js_import_matches", "extract_js_imports", "_js_type_only", "_space_before", "_js_type_only_require",
        "_js_imports_in", "parse_js_symbols")),
}

# Mixin module -> (old module, class, mixin class, the methods moved into the mixin)
MIXINS = {
    "core_scope": ("core", "CoreChecker", "_CoreScope", (
        "_source_files", "_should_ignore", "in_scope", "is_gitignored", "_not_checked", "_lies_outside_scope",
        "_warn_unmatched_layers", "normalize_path", "_unusable_target", "_directory_target")),
    "core_families": ("core", "CoreChecker", "_CoreFamilies", (
        "_cpp_disk_definitions", "_dependency_checker", "hold_disk_signature", "_disk_signature", "_family_files",
        "_with_ignored_xcode_projects", "_family_signature", "_fallback_resolution", "_family_entries")),
    "core_skips": ("core", "CoreChecker", "_CoreSkips", (
        "_unchecked_note", "_language_skips", "_measured", "_check_content", "_check_size", "_load_failure",
        "_declared_functions", "_declared_function_lengths", "skipped_checks")),
    "core_report": ("core", "CoreChecker", "_CoreReport", (
        "suggest_refactoring", "file_import_edges", "_import_resolver", "_file_import_edges", "detect_file_cycles",
        "visualize_dependencies", "visualize_cycles", "get_dependency_report")),
    "sync_graph": ("sync", "DataSync", "_SyncGraph", ("_to_graph_json", "_normalize_source", "_from_graph_json")),
    "ts_visit": ("tree_sitter_parser", "TreeSitterParser", "_TreeSitterVisit", (
        "_walk_tree", "_visit", "_visit_call", "_visit_declarations", "_function_record", "_has_body", "_name_node",
        "_function_name", "_declared_function_record", "_error_is_local", "_kotlin_first_line", "_defines_type",
        "_declared_name", "_plain_name")),
    "ts_extract": ("tree_sitter_parser", "TreeSitterParser", "_TreeSitterExtract", (
        "_go_import", "_java_import", "_extract_function", "_js_declared_functions", "_extract_class",
        "_extract_import", "_require_target", "_extract_call")),
    "ts_worker_io": ("ts_worker", "TreeSitterWorker", "_WorkerIO", (
        "pool", "_acquire", "_release", "_trim", "_handshake", "_send", "_await_answer", "_decode", "_discard")),
    "checkers/dependency_languages": ("checkers/dependency", "DependencyChecker", "_DependencyLanguages", (
        "_check_python", "_python_imports", "_check_js", "_check_go", "_check_jvm", "_check_rust", "_check_php",
        "_check_csharp", "_check_swift", "_check_cpp")),
    "checkers/dependency_packages": ("checkers/dependency", "DependencyChecker", "_DependencyPackages", (
        "_first_layer", "_package_violations", "_package_violation", "_layers_for_package", "_cpp_package_name",
        "_package_name", "_matches", "_matching_entry")),
    "checkers/dependency_classify": ("checkers/dependency", "DependencyChecker", "_DependencyClassify", (
        "_is_external", "_violations", "_context", "_fallback_go_modules", "_classify_choices", "_classify",
        "_classify_go", "_classify_jvm", "_classify_rust", "_classify_php", "_candidates", "_js_candidates")),
    "checkers/duplication_content": ("checkers/duplication", "DuplicationChecker", "_DuplicationContent", (
        "_content_takes_part", "_vendored", "_is_test_file", "_test_code", "_content_index")),
    "checkers/duplication_families": ("checkers/duplication", "DuplicationChecker", "_DuplicationFamilies", (
        "_check_jvm", "_check_rust", "_check_php", "_check_csharp", "_check_swift", "_check_cpp", "_cpp_ignored",
        "_swift_ignored", "_swift_index", "_csharp_ignored", "_csharp_index", "_php_ignored", "_php_index",
        "_php_test_file", "_rust_crates", "_skip_listed_name")),
    "checkers/duplication_tables": ("checkers/duplication", "DuplicationChecker", "_DuplicationTables", (
        "supports", "_other_files", "_is_common_function", "_content_config", "scan_thresholds", "_ignore_patterns",
        "_skip_name", "_python_top_level", "_index", "_type_index", "_tables")),
    "scan_entries/go": ("scanner", "ProjectScanner", "_GoEntries", ("_extract_go", "_parse_go")),
    "scan_entries/jvm": ("scanner", "ProjectScanner", "_JvmEntries", ("_extract_jvm", "_parse_java", "_parse_kotlin")),
    "scan_entries/rust": ("scanner", "ProjectScanner", "_RustEntries", ("_extract_rust", "_parse_rust")),
    "scan_entries/php": ("scanner", "ProjectScanner", "_PhpEntries", ("_extract_php", "_parse_php")),
    "scan_entries/csharp": ("scanner", "ProjectScanner", "_CsharpEntries", ("_extract_csharp", "_parse_csharp")),
    "scan_entries/swift": ("scanner", "ProjectScanner", "_SwiftEntries", ("_extract_swift", "_parse_swift")),
    "scan_entries/cpp": ("scanner", "ProjectScanner", "_CppEntries", ("_extract_cpp", "_parse_cpp")),
    "scan_cache": ("scanning", "ProjectScanning", "_ScanCache", (
        "_warm_start", "_info_from_cache", "_detect_changes", "_apply_changes", "_scan_incremental",
        "get_incremental_stats", "_collect_files", "scan_parallel", "get_performance_stats",
        "_read_manifest_signature", "_manifests_changed", "has_changes", "_incremental_cache_shown")),
}

NEW_MODULES = sorted(set(MOVED) | set(MIXINS))

def _dotted(module: str) -> str:
    return "headrace." + module.replace("/", ".")


def _path(module: str) -> Path:
    return PACKAGE / f"{module}.py"


def _hub(module: str) -> str:
    return (MOVED.get(module) or MIXINS[module])[0]


@pytest.mark.parametrize("module", sorted(MOVED))
def test_the_moved_names_are_the_objects_the_old_module_offers(module):
    old, names = MOVED[module]
    assert_moved(_dotted(old), _dotted(module), names)


# The modules a split-out module imports at load time that its hub does not reach on paths through none of its
# split-out modules: modules whose only reader in the old module moved with it, so that the hub reached them through
# the split-out modules alone, or that it reads for work added after the split (the comments below)
INHERITED = {
    # the C++ name helpers ts_visit moved on into a module of its own (stream size-headroom, queue row SZ-1)
    "ts_visit": {"ts_cpp_names"},
    # and the import resolution context dependency_classify moved on (the same stream)
    "checkers/dependency_classify": {"checkers/dependency_context"},
    # the one table says each budget reached: a warning and a note of the result in hand, both leaves, imported at
    # the top (repair line R-E, the lead's ruling on point 6 of the work order w69), which prescreen never needed; the
    # notes of the result in hand prescreen reaches since through Python's one lexer (design K13, line L1), whose cuts
    # are records of it
    "budgets": {"log"},
    "checkers/duplication_keys": {"swift_symbols"},
    # the table of languages (stage S5) is read where a list of the languages was, in this split module (the hub
    # checkers/duplication reads language_checks itself since queue row PD-1, so duplication_tables inherits nothing)
    "core_report": {"visualization"},
    "core_scope": {"config"},
    "core_skips": {"tree_sitter_parser"},
    # the row of budgets.TABLE that bounds the text of a record (design K8, line L3; the lead's row of 2026-12-22) is
    # asked where the walk copies a node's text; budgets is a leaf of the table (log and result_notes only)
    "ts_extract": {"budgets"},
    "jvm_packages": {"checkers/base", "jvm_builds"},
    "project_map": {"cpp_projects", "cpp_symbols", "csharp_projects", "go_modules", "jvm_builds", "language_checks",
                    "php_packages", "rust_crates", "rust_symbols", "subprojects", "swift_packages"},
    "python_scan": {"checkers/size"},
    # the one table of what may be built (budgets, repair line R-E), whose numbers prescreen reads, is reached by its hub
    # parse_isolation itself, which says the words of the table's row "names" (the lead's ruling 5 of brief w76);
    # prescreen asks Python's one lexer where the strings are (design K13, line L1, ruling 5 (a)), work added after the
    # split
    "prescreen": {"python_syntax"},
    # the JS/TS workspaces (2026-11-24): the resolution context holds their index, a model of its own beside the Go
    # modules, and the manifest signature it shares with them is in project_paths; the lookup of a Python import, moved out
    # of the resolver into a leaf of its own that the checkers ask as well (row C07-5, step 1)
    "resolution": {"cpp_projects", "csharp_projects", "go_modules", "js_workspaces", "jvm_builds", "php_packages",
                   "project_paths", "python_places", "r_packages", "rust_crates", "rust_symbols", "swift_packages"},
    "scan_entries/cpp": {"cpp_symbols"},
    "scan_entries/csharp": {"csharp_projects", "csharp_symbols"},
    "scan_entries/rust": {"rust_symbols"},
    "skip_notes": {"tree_sitter_parser"},
    "sync_graph": {"r_packages"},
}


def _hub_modules() -> dict:
    """hub -> the modules split out of it"""
    split_outs: dict = {}
    for module in NEW_MODULES:
        split_outs.setdefault(_hub(module), set()).add(module)
    return split_outs


@pytest.fixture(scope="module")
def graph():
    return import_graph(PACKAGE)


@pytest.mark.parametrize("module", NEW_MODULES)
def test_a_new_module_reaches_only_what_its_hub_reaches(module, graph):
    """At load time a new module imports only modules its hub reaches by its other imports (directly or through other
    modules, on paths through none of the modules split out of it), the modules split out of the same hub, and the
    modules it took over (INHERITED, exactly); imports inside functions moved with their functions and stay lazy. It
    never imports its hub."""
    hub = _hub(module)
    assert hub not in graph[module]
    assert outside_boundary(graph, hub, module, _hub_modules()[hub]) == INHERITED.get(module, set())


def _package(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_a_module_the_hub_does_not_reach_is_outside_the_boundary(tmp_path):
    graph = import_graph(_package(tmp_path / "pkg", {
        "__init__.py": "", "x.py": "", "y.py": "",
        "hub.py": "from . import y\nfrom .part import NAME\n",
        "part.py": "from .x import *\nNAME = 1\n",
    }))
    assert outside_boundary(graph, "hub", "part", {"part"}) == {"x"}


def test_a_module_the_hub_reaches_through_another_module_is_inside(tmp_path):
    graph = import_graph(_package(tmp_path / "pkg", {
        "__init__.py": "", "x.py": "",
        "y.py": "from . import x\n",
        "hub.py": "from . import y\nfrom .part import NAME\n",
        "part.py": "from . import x\nNAME = 1\n",
    }))
    assert outside_boundary(graph, "hub", "part", {"part"}) == set()


def test_a_module_the_hub_reaches_only_through_a_split_out_module_is_outside(tmp_path):
    graph = import_graph(_package(tmp_path / "pkg", {
        "__init__.py": "", "x.py": "",
        "hub.py": "from .part import NAME\nfrom .other import VALUE\n",
        "part.py": "from . import x\nfrom .other import VALUE\nNAME = 1\n",
        "other.py": "from . import x\nVALUE = 2\n",
    }))
    assert outside_boundary(graph, "hub", "part", {"part", "other"}) == {"x"}
    assert outside_boundary(graph, "hub", "other", {"part", "other"}) == {"x"}


def test_a_module_the_hub_reaches_only_through_a_split_out_module_via_another_module_is_outside(tmp_path):
    graph = import_graph(_package(tmp_path / "pkg", {
        "__init__.py": "", "x.py": "",
        "y.py": "from .part import NAME\n",
        "hub.py": "from . import y\nfrom .other import VALUE\n",
        "part.py": "from . import x\nNAME = 1\n",
        "other.py": "from . import x\nVALUE = 2\n",
    }))
    assert outside_boundary(graph, "hub", "other", {"part", "other"}) == {"x"}


@pytest.mark.parametrize("module", sorted(MIXINS))
def test_a_split_class_keeps_every_method_through_its_mixin(module):
    old, class_name, mixin_name, methods = MIXINS[module]
    cls = getattr(importlib.import_module(_dotted(old)), class_name)
    mixin = getattr(importlib.import_module(_dotted(module)), mixin_name)
    assert mixin in cls.__mro__
    body = next(node for node in ast.parse(_path(old).read_text(encoding="utf-8")).body
                if isinstance(node, ast.ClassDef) and node.name == class_name)
    defined = {node.name for node in body.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name in methods:
        assert name not in defined, f"{class_name} still defines {name}"
        assert name in vars(mixin), f"{mixin_name} does not define {name}"
        assert inspect.getattr_static(cls, name) is vars(mixin)[name], name
