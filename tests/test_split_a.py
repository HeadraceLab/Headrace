"""Cluster A of the size-debt split (wishlist item 5): the C++ recognizer (cpp_symbols.py), the C++ project model
(cpp_projects.py) and the dangerous-call checker (checkers/patterns.py) are split into smaller modules with no change
of behaviour. Every moved name is defined by its new module only, and the old module still offers the very same object
under the same name; each new module imports only the package modules below it (split plan, sections 1-3 and 7)."""
import ast
import importlib
import inspect
from pathlib import Path

import pytest

import headrace
from _split import assert_moved, headrace_imports

PACKAGE = Path(headrace.__file__).resolve().parent

# The recognizer's family: the modules split out of cpp_symbols.py
CPP_RECORDS = ("Gates", "CppType", "CppFunction", "CppConstant", "CppInclude", "CppDirective", "CppSymbols", "_Token")
CPP_GATES = ("_SPACES", "_DEFINED", "_CONDITION_SPACE", "_condition", "GATES_TRUNCATED", "_PLATFORM_ATOMS",
             "_WINDOWS_ATOMS", "_normal", "_matches", "_strip_outer", "_ATOM", "_is_atom", "_split_top", "_negation_of",
             "_GateFacts", "_facts", "_negations_exclusive", "_platforms_exclusive", "cpp_gates_exclusive")
CPP_DECLARATORS = ("_join", "_declarator_is_constant", "_glued", "_angle_start", "_RAW_LITERAL", "_ESCAPED",
                   "_literal_text", "_NOLINT", "_NAMING_CHECK", "_list_applies", "_code_lines", "_suppressed_lines")
CPP_MEASURE = ("_ALL_CAPS", "_MACRO_CALL", "is_macro_call_name", "macro_name_text", "measured_functions",
               "later_head_name", "_MACRO_LINE", "_MACRO_WORD", "_SAL", "_TAIL_RUN", "_TAIL_KEYWORD", "_WIN32_WORDS",
               "_decode", "_encode", "_blank_spans", "_NOT_PARAMETERS", "_closes_parameters", "_tail_runs",
               "blank_macro_words")
# (CPP_TEST_DIRS moved on into the table of languages: tests/test_init_family_facts_ask_the_table.py)
CPP_FILES = ("CPP_ENTRY_POINTS", "CPP_TEST_STEMS", "_CPP_TEST_STEM", "CPP_UNTESTED_DIRS",
             "CPP_TEST_INCLUDE_PREFIXES", "CPP_TEST_INCLUDE_NAMES", "_parts", "_stem", "is_cpp_test_path",
             "is_cpp_untested_path", "includes_test_framework", "is_cpp_test_file", "_DUPLICATE_TYPE_KINDS",
             "takes_part_in_duplicates", "_vendored", "GENERATED_HEADER_LINES", "GENERATED_ANY_CASE_LINES",
             "_GENERATED_ANY_CASE", "_GENERATED_CAPITALS", "_GENERATED_AT_START", "_GENERATED_ANYWHERE",
             "_GENERATED_TOOL_LINE", "_COMMENT_LEAD", "GENERATED_NAME_SUFFIXES", "GENERATED_NAMES",
             "_MOC_LINE", "_UIC_LINE", "_starts_with_generated_marker", "is_generated_cpp", "_SOURCE_SUFFIXES",
             "_HEADER_SUFFIXES", "_SOURCE_ROOTS", "CppPairs")
CPP_WALK = ("_Walk",)
CPP_WALK_STATE = ("_TOKEN", "_tokens", "_PENDING", "_Frame", "_child", "_Record")
CPP_WALK_DIRECTIVES = ("MAX_IF_DEPTH", "MAX_ELIF_NEGATIONS", "_GUARD_CONDITION", "_DIRECTIVE",
                       "_LINE_COMMENT", "_CONTINUATION", "_negated", "_read_directive")
CPP_WALK_SCAN = ("_MAX_RUN", "_TYPE_LIKE_STARTS", "_count_arguments", "_parameters", "_argument_name")
CPP_WALK_TYPES = ("MAX_NESTING_DEPTH", "_CLASS_KEYS")
CPP_WALK_FUNCTIONS = ("_NOT_NAMES", "_SAL_NAME", "_OPERATORS", "_OPERATOR_TEXT")
CPP_WALK_HEADS = ("CPP_TEST_HEADS", "GOOGLETEST_HEADS", "CPP_SECTION_HEADS", "_TEST_SUFFIX", "_MODIFIERS",
                  "_SPECIFIER_CALLS")
# The project model's family: the modules split out of cpp_projects.py
CPP_COMMANDS = ("_JOINED_FLAGS", "_WINDOWS_COMPILERS", "_WINDOWS_ABSOLUTE", "split_command", "_windows_compiler",
                "_POSIX_SPACE", "_POSIX_PLAIN", "_POSIX_QUOTED", "_split_posix", "_split_windows", "_backslashes",
                "_include_dirs", "_project_dir", "_relative_inside", "_within")
CPP_INDEX = ("INC_SUFFIX", "CONVENTIONAL_ROOTS", "is_cpp_path", "CPP_STANDARD_HEADERS", "LOCAL", "SYSTEM",
             "parse_include", "include_text", "_join", "_plain", "CppProjectIndex")
CPP_CYCLES = ("exclusive_include_pairs", "cycles_without_exclusive_pairs", "_components", "_rotated",
              "_cycle_outside_pairs", "_shortest_path")
# The dangerous-call checker's family: the modules split out of checkers/patterns.py
REGEX_PROBE = ("MAX_CUSTOM_REGEX_CHARS", "MAX_CUSTOM_LINE_CHARS", "PROBE_LINE_CHARS", "PROBE_BUDGET_SECONDS",
               "PROBE_RUNS", "PROBE_PATTERN_SECONDS", "PROBE_STARTUP_SECONDS", "PROBE_TOTAL_SECONDS",
               "_PROBE_MAX_CHARACTERS", "_PROBE_TAILS", "_PROBE_CLASSES", "_PROBE_ESCAPES", "_REGEX_META",
               "_PROBE_MAX_GROUPS", "_PROBE_PREFIX_CHARS", "_PROBE_MAX_DEPTH", "_PROBE_CATEGORIES", "_PROBE_CANDIDATES",
               "_probe_verdicts", "_PROBE_SCRIPT", "probe_inputs", "_sre_parser", "_op", "_set_contains", "_set_char",
               "_atom_char", "_children", "_shortest", "_chars", "_repeated_groups", "_slow_reason",
               "_timed_out_reason", "_untested_reason", "probe_custom_regexes", "_probe")
DANGEROUS_COMMON = ("_GO_SHELLS", "_GO_SHELL_FLAGS", "_GO_SHELL_SUGGESTION", "_GO_BRACKETS", "_RUST_BRACES",
                    "_PHP_EVAL_SUGGESTION", "_go_bracket_spans", "_go_arguments", "_blank_spans", "_merged")
DANGEROUS_PYTHON = ("_PYTHON_CALLS", "_SHELL_SUGGESTION", "_YAML_SUGGESTION", "_BUILTINS", "_dotted_name",
                    "_FUNCTION_SCOPES", "_COMPREHENSIONS", "GLOBAL", "_NAMED_BINDINGS", "_Bindings", "_scope_bindings",
                    "_Imports", "_DEFINITIONS", "_nonlocal_target", "_received_bindings", "_scope_names", "_inner",
                    "_calls_in_scope", "_canonical", "_python_dangerous")
DANGEROUS_JS = ("_JS_NOT_AFTER", "_JS_GLOBAL", "_JS_IDENT", "_JS_CALLS", "_JS_PARAMETERS_MAX",
                "_JS_DEFINITION_MODIFIERS", "_CHILD_PROCESS_SUGGESTION", "_CHILD_PROCESS_CALLS", "_CP_MODULE",
                "_CP_REQUIRE", "_CP_NAMESPACES", "_CP_DESTRUCTURE", "_CP_NAMED_IMPORT", "_CP_DIRECT",
                "_js_member_start", "_js_defines_eval")
DANGEROUS_GO_JVM = ("_GO_EXEC_CALLS", "_GO_TEMPLATE_TYPES", "_GO_TEMPLATE_SUGGESTION", "_GO_STRING", "_JVM_CLASSES",
                    "_JVM_SUGGESTIONS", "_JVM_STRING", "_JVM_LIST_CALL", "_JVM_RECEIVER", "_JVM_READ_OBJECT",
                    "_JVM_EVAL", "_JVM_SCRIPT_PACKAGE", "_go_package_names", "_go_literal", "_go_runs_a_shell",
                    "_go_marks_safe", "_jvm_imports", "_jvm_class_names", "_jvm_class_pattern", "_jvm_literal",
                    "_jvm_runs_a_shell", "_jvm_shell_command")
DANGEROUS_RUST = ("_RUST_PROCESS_MODULES", "_RUST_COMMAND_TYPES", "_RUST_SUGGESTIONS", "_RUST_NOT_AFTER",
                  "_RUST_STRING", "_RUST_CHAIN_CALL", "_RUST_CHAIN_LIMIT", "_RUST_LIST_START", "_RUST_LET",
                  "_RUST_ARG_CALL", "_RUST_LET_NAME", "_RustScopes", "_rust_use_bindings", "_rust_bindings",
                  "_rust_literal", "_rust_passes_a_shell_flag")
DANGEROUS_PHP = ("_PHP_SHELL_SUGGESTION", "_PHP_SUGGESTIONS", "_PHP_BACKTICK", "_PHP_CALL", "_PHP_NOT_A_CALL",
                 "_PHP_NEW", "_PHP_NAMED_CALL", "_PHP_ARRAY", "_PHP_QUOTED_KEY", "_php_option", "_php_attribute_spans",
                 "_php_shadowed")
DANGEROUS_CSHARP = ("_CSHARP_CLASSES", "_CSHARP_SHELL", "_CSHARP_FORMATTER", "_CSHARP_SQL", "_CSHARP_SUGGESTIONS",
                    "_CSHARP_STATIC_CALLS", "_CSHARP_SQL_NAMESPACES", "_CSHARP_TYPE_ARGUMENTS",
                    "_CSHARP_TYPE_ARGUMENTS_PATTERN", "_CSHARP_NOT_AFTER", "_CSHARP_DESERIALIZE", "_CSHARP_DECLARATION",
                    "_CSHARP_NEW_TYPE", "_CSHARP_NOT_A_TYPE", "_CSHARP_FORMATTER_TYPES", "_CSHARP_COMMAND_TEXT",
                    "_CSHARP_INITIALIZER_MEMBER", "_CSHARP_BEFORE_A_CALL", "_CsharpNames", "_csharp_global_usings",
                    "_csharp_declared_types", "_csharp_receiver", "_csharp_formatter_type", "_csharp_declares")
CSHARP_VALUES = ("_CSHARP_SHELLS", "_CSHARP_SHELL_FLAGS", "_CSHARP_VALUE_LIMIT", "_CSHARP_VALUE_STOP", "_CSHARP_PLUS",
                 "_CSHARP_LEADING_TEXT", "_CSHARP_PLAIN_STRING", "_CSHARP_NAMED_ARGUMENT",
                 "_CSHARP_SHELL_PARAMETERS", "_csharp_leading_flag", "_csharp_program_and_arguments",
                 "_csharp_runs_a_shell", "_csharp_holes", "_csharp_concatenated", "_csharp_value_end")
DANGEROUS_SWIFT = ("_SWIFT_CALLED_NAME", "_SWIFT_SHELL", "_SWIFT_UNARCHIVER", "_SWIFT_DLOPEN", "_SWIFT_DYNAMIC",
                   "_SWIFT_SQL", "_SWIFT_SUGGESTIONS", "_SWIFT_FOUNDATION", "_SWIFT_LIBC", "_SWIFT_SHELLS",
                   "_SWIFT_ENV", "_SWIFT_ENV_SHELLS", "_SWIFT_SHELL_FLAG", "_SWIFT_PROCESS_STATEMENTS",
                   "_SWIFT_PROCESS_CHARACTERS", "_SWIFT_NOT_AFTER", "_SWIFT_BARE", "_SWIFT_CASE_LOOK_BACK",
                   "_SWIFT_FOUNDATION_QUALIFIER", "_SWIFT_UNARCHIVER_CALL", "_SWIFT_PROCESS", "_SWIFT_PROCESS_STATIC",
                   "_SWIFT_STATEMENT_STOP", "_SWIFT_URL", "_SWIFT_URL_LABEL", "_SWIFT_NSEXPRESSION",
                   "_SWIFT_APPLESCRIPT", "_SWIFT_JS_CONTEXT", "_SWIFT_EVALUATE_SCRIPT", "_SWIFT_EVALUATE_JAVASCRIPT",
                   "_SWIFT_EXCLUDED_MACROS", "_SWIFT_FUNC_BEFORE", "_swift_program",
                   "_swift_runs_a_shell", "_swift_in_case_list", "_swift_excluded_spans", "_swift_enclosing_ends")
SWIFT_VALUES = ("_SWIFT_PLUS", "_SWIFT_LITERAL", "_SWIFT_LITERAL_START", "_SWIFT_NAMED_ARGUMENT", "_swift_operands",
                "_swift_literal", "_swift_has_holes", "_swift_built", "_swift_arguments", "_swift_labelled",
                "_swift_array")
DANGEROUS_CPP = ("_CPP_SHELL", "_CPP_DLOPEN", "_CPP_SQL", "_CPP_UNBOUNDED", "_CPP_FORMAT", "_CPP_SUGGESTIONS",
                 "_CPP_ANY_ARGUMENT", "_CPP_EXEC", "_CPP_SHELLS", "_CPP_ENV", "_CPP_ENV_SHELLS", "_CPP_CREATE_PROCESS",
                 "_CPP_SYMBOL_LOOKUP", "_CPP_SQL_CALLS", "_CPP_SCANF", "_CPP_PRINTF", "_CPP_NAMES", "_CPP_CALL",
                 "_CPP_BEFORE", "_CPP_UNEVALUATED", "_CPP_SCANF_STRING", "_CPP_SHELL_COMMAND_FLAG", "_CPP_SHELL_TEXT",
                 "_cpp_runs_a_shell", "cpp_own_definitions", "cpp_file_definitions", "cpp_local_definitions")
CPP_VALUES = ("_CPP_SCAN_STATEMENTS", "_CPP_SCAN_CHARACTERS", "_CPP_LITERAL_PART", "_CPP_STRING_TEXT",
              "_CPP_LEADING_NAME", "_CPP_LEADING_POINTERS", "_CPP_NAMED_CAST", "_CPP_CAST_BRACKETS", "_CPP_CAST_CALL",
              "_CPP_CAST_TYPE", "_CPP_AFTER_CAST", "_CPP_PARENTHESES", "_CPP_PLUS", "_cpp_arguments", "_cpp_literal",
              "_CPP_ALL_CAPS", "_CPP_CONDITIONAL_TOKENS", "_CPP_FORMAT_DEPTH", "_cpp_trimmed", "_cpp_conditional",
              "_cpp_literal_format", "_CPP_MACRO_CALL", "_cpp_macro_literal", "_cpp_leading_name",
              "_cpp_named_cast_end", "_cpp_closing_parenthesis", "_cpp_scan_start", "_cpp_statements_of", "_CPP_SETS",
              "_CPP_BUILDS", "_cpp_literals_in", "_CPP_WRAPPED", "_CPP_WRAPPED_START", "_CPP_WRAPPED_END",
              "_CPP_WRAPPED_TAIL", "_cpp_joined", "_CPP_FORMATTED", "_cpp_formatted", "_cpp_built", "_cpp_set_literals")

# (old module, new module, the names moved, the package modules the new module may import when it loads)
MOVES = [
    ("cpp_symbols", "cpp_records", CPP_RECORDS, set()),
    # budgets: the row "#if depth" of the one table, whose limit builds the frame of a cut stack (line K16 Qt, N-89);
    # it is below every module of the package
    ("cpp_symbols", "cpp_gates", CPP_GATES, {"budgets"}),
    ("cpp_symbols", "cpp_declarators", CPP_DECLARATORS, {"cpp_records", "globs"}),
    ("cpp_symbols", "cpp_measure", CPP_MEASURE, {"cpp_records", "cpp_gates", "source_masking"}),
    # language_table: CPP_TEST_DIRS moved into the table of languages (stream lang-guard-family, cluster C9)
    ("cpp_symbols", "cpp_files", CPP_FILES, {"cpp_records", "language_table", "source_masking"}),
    ("cpp_symbols", "cpp_walk", CPP_WALK,
     {"cpp_walk_directives", "cpp_walk_functions", "cpp_walk_heads", "cpp_walk_scan", "cpp_walk_state",
      "cpp_walk_types"}),
    # budgets: the weight of the qualified names a record builds (budgets.QualifiedWeight, repair line R-E); it is
    # below every module of the package, as it imports none but log.py, when loaded or called
    # (tests/test_expansion_budgets.py, test_the_table_imports_nothing_of_the_package_but_the_log_when_loaded_or_called)
    ("cpp_symbols", "cpp_walk_state", CPP_WALK_STATE, {"budgets", "cpp_gates", "cpp_records"}),
    ("cpp_walk", "cpp_walk_state", CPP_WALK_STATE, {"budgets", "cpp_gates", "cpp_records"}),
    # budgets: the limit of the row "#if depth", asked once (line K16 Qt, N-89)
    ("cpp_symbols", "cpp_walk_directives", CPP_WALK_DIRECTIVES,
     {"budgets", "cpp_gates", "cpp_records", "cpp_walk_state"}),
    ("cpp_walk", "cpp_walk_directives", CPP_WALK_DIRECTIVES, {"budgets", "cpp_gates", "cpp_records", "cpp_walk_state"}),
    ("cpp_symbols", "cpp_walk_scan", CPP_WALK_SCAN, {"cpp_declarators", "cpp_records", "cpp_walk_directives"}),
    ("cpp_walk", "cpp_walk_scan", CPP_WALK_SCAN, {"cpp_declarators", "cpp_records", "cpp_walk_directives"}),
    # budgets: the row "qualified segments" and the record of its cut (line K16 Qt, N-89)
    ("cpp_symbols", "cpp_walk_types", CPP_WALK_TYPES,
     {"budgets", "cpp_declarators", "cpp_measure", "cpp_records", "cpp_walk_scan", "cpp_walk_state"}),
    ("cpp_walk", "cpp_walk_types", CPP_WALK_TYPES,
     {"budgets", "cpp_declarators", "cpp_measure", "cpp_records", "cpp_walk_scan", "cpp_walk_state"}),
    ("cpp_symbols", "cpp_walk_functions", CPP_WALK_FUNCTIONS,
     {"cpp_declarators", "cpp_measure", "cpp_walk_scan", "cpp_walk_state"}),
    ("cpp_walk", "cpp_walk_functions", CPP_WALK_FUNCTIONS,
     {"cpp_declarators", "cpp_measure", "cpp_walk_scan", "cpp_walk_state"}),
    ("cpp_symbols", "cpp_walk_heads", CPP_WALK_HEADS,
     {"cpp_declarators", "cpp_measure", "cpp_walk_functions", "cpp_walk_scan", "cpp_walk_state", "cpp_walk_types"}),
    ("cpp_walk", "cpp_walk_heads", CPP_WALK_HEADS,
     {"cpp_declarators", "cpp_measure", "cpp_walk_functions", "cpp_walk_scan", "cpp_walk_state", "cpp_walk_types"}),
    ("cpp_projects", "cpp_commands", CPP_COMMANDS, {"source_walk"}),
    ("cpp_projects", "cpp_index", CPP_INDEX, {"languages", "project_paths"}),
    ("cpp_projects", "cpp_cycles", CPP_CYCLES, {"cpp_index", "project_paths"}),
    # children: the probe's limits are rows of the one table of child limits (line K8 L1, the lead's ruling 1)
    ("checkers/patterns", "checkers/regex_probe", REGEX_PROBE, {"children"}),
    ("checkers/patterns", "checkers/dangerous_calls/common", DANGEROUS_COMMON, set()),
    ("checkers/patterns", "checkers/dangerous_calls/python", DANGEROUS_PYTHON,
     {"checkers/base", "python_syntax"}),  # mask_python's home since design K13, line L1 (it was source_masking)
    # Design K10, Line 0: the families that will ask the two shared places (the one table of shells in common, the
    # one reader of local values) may import them, allowed here once so that no family line edits this test; js may
    # also ask js_scan for its imports of child_process (Line B1)
    ("checkers/patterns", "checkers/dangerous_calls/js", DANGEROUS_JS,
     {"checkers/base", "js_masking", "checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values",
      "js_scan"}),
    ("checkers/patterns", "checkers/dangerous_calls/go_jvm", DANGEROUS_GO_JVM,
     {"checkers/base", "checkers/dangerous_calls/common", "masking_translation",  # repair line R-F, ruling 6 (A)
      "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/rust", DANGEROUS_RUST,
     {"checkers/base", "checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/php", DANGEROUS_PHP,
     {"checkers/base", "checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/csharp", DANGEROUS_CSHARP,
     {"checkers/base", "checkers/dangerous_calls/common", "checkers/dangerous_calls/csharp_values",
      "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/csharp_values", CSHARP_VALUES,
     {"checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/swift", DANGEROUS_SWIFT,
     {"checkers/base", "checkers/dangerous_calls/common", "checkers/dangerous_calls/swift_values",
      "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/swift_values", SWIFT_VALUES,
     {"checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/cpp", DANGEROUS_CPP,
     {"checkers/base", "checkers/dangerous_calls/common", "checkers/dangerous_calls/cpp_values", "languages",
      "checkers/dangerous_calls/local_values"}),
    ("checkers/patterns", "checkers/dangerous_calls/cpp_values", CPP_VALUES,
     {"checkers/dangerous_calls/common", "checkers/dangerous_calls/local_values"}),
]


def _path(module: str) -> Path:
    return PACKAGE / (module + ".py")


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[move[1] for move in MOVES])
def test_the_names_moved_unchanged_and_the_old_module_offers_them(old, new, names, allowed):
    assert_moved("headrace." + old.replace("/", "."), "headrace." + new.replace("/", "."), names)


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[move[1] for move in MOVES])
def test_the_new_module_imports_only_modules_below_it(old, new, names, allowed):
    assert headrace_imports(_path(new), top_level_only=True) <= allowed


# (module of the class, the class, module of the mixin, the mixin, the methods moved to the mixin unchanged)
MIXINS = [
    ("cpp_index", "CppProjectIndex", "cpp_index", "_IncludeLookup",
     ("_suffix_index", "_through_roots", "_suffix_match", "_resolve")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/python", "_PythonCalls",
     ("_python_calls",)),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/js", "_JsCalls",
     ("_js_calls", "_child_process_calls")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/go_jvm", "_GoJvmCalls",
     ("_go_calls", "_jvm_calls")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/rust", "_RustCalls",
     ("_rust_calls", "_rust_runs_with_a_flag")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/php", "_PhpCalls",
     ("_php_calls",)),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/csharp", "_CsharpCalls",
     ("_csharp_calls", "_csharp_project_usings")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/swift", "_SwiftCalls",
     ("_swift_calls", "_swift_reexports", "_swift_processes")),
    ("checkers/patterns", "ForbiddenPatternChecker", "checkers/dangerous_calls/cpp", "_CppCalls",
     ("_cpp_own_definitions", "_cpp_calls", "_cpp_kind")),
    ("cpp_walk", "_Walk", "cpp_walk_state", "_State",
     ("__init__", "line", "text", "current_gates", "record")),
    ("cpp_walk", "_Walk", "cpp_walk_directives", "_Directives",
     ("directive", "later_branch", "include_guard", "skip_dir", "directive_at", "pass_over", "opened_in_head", "live")),
    ("cpp_walk", "_Walk", "cpp_walk_scan", "_Scan",
     ("balanced", "angle_end", "skip_statement")),
    ("cpp_walk", "_Walk", "cpp_walk_types", "_Types",
     ("namespace", "using", "typedef", "type_record", "type_head", "type_attributes", "type_name", "base_list",
      "access_label", "declarators", "enumerator")),
    ("cpp_walk", "_Walk", "cpp_walk_functions", "_Functions",
     ("declaration", "operator_function", "name_before", "function_named", "parenthesized_declarator",
      "macro_named_function", "variable", "function", "function_tail", "initializers", "function_record")),
    ("cpp_walk", "_Walk", "cpp_walk_heads", "_Heads",
     ("head", "specifier", "macro_word", "by_keyword", "requires_clause", "test_head", "test_statement")),
]


def _class_body_methods(module: str, name: str) -> set:
    tree = ast.parse(_path(module).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return {item.name for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))}
    raise AssertionError(f"{module} defines no class {name}")


@pytest.mark.parametrize("module, name, mixin_module, mixin, methods", MIXINS, ids=[entry[3] for entry in MIXINS])
def test_the_class_keeps_every_method_through_its_mixin(module, name, mixin_module, mixin, methods):
    cls = getattr(importlib.import_module("headrace." + module.replace("/", ".")), name)
    holder = getattr(importlib.import_module("headrace." + mixin_module.replace("/", ".")), mixin)
    assert holder in cls.__mro__ and cls.__module__ == "headrace." + module.replace("/", ".")
    for method in methods:
        assert method in vars(holder), method
        assert inspect.getattr_static(cls, method) is vars(holder)[method], method
    assert not _class_body_methods(module, name) & set(methods)
    assert set(methods) <= _class_body_methods(mixin_module, mixin)
