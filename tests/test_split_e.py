"""Cluster E of the size-debt split (the front end): the oversized modules checkers/base, gitignore, utils, config,
enforcement, team and cli_commands are split into smaller modules with no change of behaviour.

For each new module: the names moved into it are the very objects the old module still offers (a re-export), the old
module no longer defines them, and the new module imports only modules below its hub (split plan, section 3). For each
mixin: the class keeps every method name, and its own body no longer defines the moved methods. Every new module is in
the module list of tests/test_decoupling.py."""
import ast
import importlib
from pathlib import Path

import pytest

from _split import assert_moved, headrace_imports
from test_decoupling import EXPECTED_MODULES

PACKAGE = Path(importlib.import_module("headrace").__file__).resolve().parent

# The package modules the parts of the directory result import at top level (stream dir-move)
COUNTS_IMPORTS = {"baseline", "checkers/layer_pair", "skip_notes", "utils"}
# visible: the one helper of a counted noun and its verb (guard 8, class K), a leaf below every layer
SUMMARY_IMPORTS = {"core_directory_counts", "core_not_checked", "utils", "visible"}
# result_notes: a result made again outside its file's check gets a collector of its own (line R-C, ruling A)
DIRECTORY_IMPORTS = {"config_keys", "core_directory_counts", "core_directory_summary", "core_not_checked", "utils",
                     "visible", "result_notes"}

# (old module, new module, the names moved, the package modules the new module may import at top level)
MOVES = [
    ("checkers/base", "checkers/path_globs",
     ("normalize_rel_path", "directory_form", "non_directory_parent", "_PathGlob", "compile_glob",
      "glob_match", "path_in_scope", "name_matches", "ignore_pattern_matches",
      "split_patterns"),
     {"globs"}),
    ("checkers/base", "checkers/python_source",
     ("_WORST_CASE_ESTIMATE", "_FILE_TOTAL_ESTIMATE", "_IMPORT_STATEMENT", "_PARSER_STACK_OVERFLOW", "_SKIPPED_CHECKS",
      "_SYNTAX_ADVICE", "_RAISE_LIMITS", "_IGNORE_GENERATED", "_NEWER_PYTHON", "_memory_advice", "_ADVICE",
      "_TOO_COMPLEX_KINDS", "_memory_error_kind", "_parse_error_kind", "_advice_kind", "_hits_nesting_limit",
      "_first_two_lines"),
     {"parse_isolation", "utils", "source_decoding"}),
    # Ledger row N-286: how a Python file declares its encoding moved down to the one place where the bytes of a source
    # file become text, so that the scan reads the file as its check does; python_source gives the names on to base
    ("checkers/python_source", "source_decoding",
     ("source_encoding_problem", "declared_encoding"),
     {"language_table", "python_syntax", "source_masking"}),
    ("checkers/base", "checkers/js_source",
     ("_NOT_NEWLINE", "blank_out", "mask_js", "blank_js_strings", "_non_space_ranges", "_JS_NAME_EXTRA",
      "_JS_IDENT_START", "_JS_IDENT_CHAR", "_JS_IDENT", "_js_keyword", "_JS_PARENS", "_TS_GENERIC", "_TS_ANNOTATION_MAX",
      "_TS_VARIABLE_ANNOTATION", "_JS_FUNCTION_VALUE", "JS_FUNCTION_DECL", "JS_CLASS_DECL",
      "JS_CONST_DECL", "_declarations_in", "js_declarations", "js_function_names", "js_symbols", "js_symbols_in"),
     {"js_masking", "source_masking"}),
    ("gitignore", "gitignore_patterns",
     ("MAX_CHAIN_FILES", "MAX_PATTERNS", "MAX_WILDCARD_CHARS", "MAX_SET_TOKENS", "MAX_PATTERN_CHARS", "MAX_FILE_BYTES",
      "_trim_trailing_spaces", "_component_tokens", "Pattern", "_literal", "_parse_pattern", "IgnoreFile", "_decode",
      "parse_gitignore"),
     {"globs", "log", "gitignore_sets"}),
    # Self-compliance design D-lexers, ruling G7: the character-set parser left gitignore_patterns for a module of its
    # own; gitignore_patterns re-exports it, and gitignore through it
    ("gitignore_patterns", "gitignore_sets",
     ("MAX_EXPANDED_RANGE", "WIDE_RANGE_TOKENS", "_POSIX_CLASSES", "_Never", "_char_set_at"),
     {"globs"}),
    ("utils", "safe_io",
     ("PathOutsideProject", "UnsafePath", "CACHE_GITIGNORE", "_REPARSE_POINT", "_NOFOLLOW", "_NONBLOCK", "_BINARY",
      "GUARD_DIR", "name_key", "_is_link", "_relative_parts", "_verified_dir", "safe_mkdir", "safe_write_text",
      "write_text_in_dir", "_replace_in_dir", "safe_read_text", "read_text_in_dir", "_read_in_dir", "MAX_CONFIG_BYTES",
      "NotRegularFile", "read_small_file", "_check_name", "_unlink_quietly", "is_real_dir", "is_lexically_within",
      "verified_dir", "cache_write_root", "ensure_cache_dir", "error_reason"),
     {"log"}),
    ("utils", "cache_keys",
     ("KEY_DIR_ENV", "CACHE_KEY_NAME", "CACHE_KEY_BYTES", "_KEY_DIR_NAME", "_KEYS", "_KEY_WARNED", "_KEY_LOCK",
      "UnusableKey", "cache_key_dir", "cache_key", "_warn_key_once", "_read_key", "_create_key", "sign_record",
      "record_signature_ok"),
     {"log"}),
    ("utils", "jvm_detection",
     ("GRADLE_SETTINGS_FILES", "GRADLE_PLUGIN_IDS", "_BUILD_SCRIPT_HEAD", "_PLUGIN_ID", "_PLUGINS_BLOCK",
      "_PLUGIN_IN_BLOCK", "_PLUGIN_APPLIED", "_GRADLE_PLUGIN_BLOCK", "_GRADLE_SPECIAL", "_PLAIN_STRING", "_STRING_BODY",
      "_RAW_STRING_BODY", "_BLOCK_COMMENT_EDGE", "_SCRIPT_WARNED", "_SCRIPT_WARNED_LOCK", "_block_comment_end",
      "_gradle_code", "_applies_plugin_build", "_read_script_head", "_script_applies_plugin_build", "_OUTPUT_DIR_NAMES",
      "_is_resources_dir", "_java_sources_only"),
     {"log", "source_walk", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    ("utils", "detection",
     ("_COMPOSER_READ_LIMIT", "_composer_autoloads", "_SOLUTION_READ_LIMIT", "_SLN_CSPROJ", "_SLNX_CSPROJ",
      "_SLN_VCXPROJ", "_SLNX_VCXPROJ", "_root_files", "_names_csproj", "_names_vcxproj", "_solution_names",
      "_csharp_markers", "_build_file_below", "_csharp_project_below", "_swift_package_below",
      "_XCODE_DIRECTORY_SUFFIXES", "_XCODE_SWIFT_LEVELS", "_source_file_within", "_cpp_source_within",
      "_swift_file_within", "_swift_markers", "_CPP_SOURCE_LEVELS", "_cpp_build_file", "_cpp_markers",
      "_cpp_strong_build_markers", "_cpp_swift_manifest", "_cpp_strong_markers", "_cpp_generic_markers",
      "_cpp_build_file_below", "_root_holds", "_kotlin_markers", "DETECTION_ORDER", "detect_language"),
     # build_file_patterns: the build-file entries moved out of source_walk (stream size-headroom)
     {"log", "languages", "source_walk", "build_file_patterns", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    ("config", "config_enforcement",
     ("DEFAULT_GO_AHEAD_THRESHOLD", "ENFORCEMENT_CONFIG_FILES",
      "_is_positive_int", "is_valid_threshold", "rule_blocking", "rule_problem", "go_ahead_threshold_of",
      "enforcement_config_path", "_enforcement_warnings", "_warn_enforcement",
      "_read_enforcement_section", "load_enforcement_config", "load_enforcement_rules",
      "_string_list", "_RUST_PACKAGE", "_PHP_NAME", "_PHP_PACKAGE", "_valid_package_name", "normalize_forbidden_packages"),
     {"checkers/base", "utils", "safe_io", "config_loaded_files", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    # The readers of the loaded files moved on into the module of their table (stream three-files, guard 5)
    ("config_enforcement", "config_loaded_files",
     # and "is it there" is unsearchable's one function (IT-1), a module below that imports utils and safe_io alone
     # and visible (which depends on nothing): the one-line form of a parse reason (TX-1); and yaml_reading, the one
     # reader of YAML with its bound on what aliases expand to, which the rules loader is a kind of (repair line R-E)
     ("_RulesYamlLoader", "RulesYamlLoader", "_parse_error_reason", "read_config_text"),
     {"utils", "safe_io", "unsearchable", "visible", "yaml_reading", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    ("config", "config_normalize", ("SEVERITIES", "NAMING_STYLE_KEYS", "SIZE_KEYS", "SIZE_SOFT_KEYS", "_holds_a_glob"),
     # the layers section's loader lives in config_layers (the designer's answer 39 of 2026-11-27); the append form
     # of the lists, config_lists (stream append)
     {"checkers/base", "utils", "config_r", "config_override_bases", "config_keys", "config_layers", "config_lists"}),
    ("enforcement", "git_config",
     ("_MAX_CONFIG_BYTES", "_MAX_INCLUDE_DEPTH", "_MAX_CONFIG_FILES", "_read_small_file", "_line_end", "_is_key_char",
      "_read_header", "_ESCAPES", "_read_value", "_git_config_entries", "_include_target", "_scan_git_configs",
      "_listed_config", "_unique"),
     {"utils", "repository_files"}),  # and the one reader of repository files (line R-C), a leaf of log and safe_io
    ("enforcement", "git_state",
     ("GIT_AREA", "GUARD_AREA", "CONFIG_AREA", "_GIT_ENV_NAMES", "_keys",
      "_is_hidden", "_rel_parts", "_lexical_parts", "_raw_parts", "_run_git", "_entries", "_gitdir_from_file",
      "_stat_key", "_signature", "_git_env_key", "_global_config_candidates", "_Protected", "_GitState",
      "_collect_git_state", "_describe_write_error"),
     {"utils", "safe_io", "children", "git_runs", "unsearchable",  # the one runner of git, and whether a .git stands
      "project_place"}),  # the one judgement of inside the project (K2 line 1): a Git place that holds the project
    # the one identity function moved on to safe_io (the lead's ruling 1 of w79); git_state still offers it
    ("git_state", "safe_io", ("_identity",), set()),
    ("enforcement", "enforcement_policy",
     ("GUARD_DIR_NAME", "GUARD_RULE_FILES", "ENFORCEMENT_CONFIG", "GIT_STATE_TTL", "_monotonic",
      "_EXEC_BITS"),
     {"checkers/base", "config", "utils", "safe_io"}),  # safe_io: GIT_DIR_NAMES, imported from there (R-B, 2026-12-12)
    ("team", "team_records",
     ("RuleVersion", "TeamRule", "TeamDataError", "_require", "_is_str_list", "_content_problem", "_version_from_data",
      "_rule_from_data", "_rule_to_data"),
     {"utils"}),
    ("cli_commands", "project_roots",
     ("ROOT_MARKERS", "PROJECT_MARKERS", "FAMILY_ROOT_MARKERS", "_EXACT_FAMILY_MARKERS", "_GLOB_FAMILY_SUFFIXES",
      "_marked", "_is_dir", "_has_glob_marker", "_has_strong_marker", "_has_family_marker", "_marked_root",
      "_unmarked_root", "_find_project_root", "_project_root_noted", "_note_unmarked_root"),
     {"guard", "core", "checkers/base", "scanner", "languages", "source_walk", "utils", "safe_io", "unsearchable",
      "visible",  # the root it takes is named escaped once (TX-1 round 3: a typed directory name)
      "repository_files",  # and the one reader of repository files (line R-C), a leaf of log and safe_io
      "project_place",  # and the one judgement of inside the project (K2 line 1): nested_checkout
      "result_notes"}),  # and the record of a root chosen below an unused rules file (letter 10 (a)), a leaf
    ("cli_commands", "cli_report",
     ("_files_not_passing", "_report_verdict", "_generate_report",
      "_generate_markdown_report", "_generate_json_report", "_verdict_text", "_generate_html_report",
      "_print_file_violations"),
     {"guard", "core", "checkers/base", "scanner", "languages", "source_walk", "utils", "cli_report_languages",
      "visible", "cli_check_output", "core_result_json", "config_sources",  # the rule of a finding (answer 2)
      "core_directory", "core_directory_counts", "cli_output_file"}),
    # the file --output names moved on from cli_report (IT-2: its directory's state, cli_report at its ceiling)
    # and visible (which depends on nothing): the path it names, escaped once (TX-1)
    # safe_io: whether a link stands at the output, which is replaced, never followed (R-B, 02-3)
    # project_place: the one judgement of inside the project (K2 line 1), which --output's way is held by (it was
    # git_state._identity, the second look's L2 of 2026-12-17)
    ("cli_report", "cli_output_file", ("write_output", "_output_report"),
     {"unsearchable", "utils", "visible", "safe_io", "project_place"}),
    # cli_report reached 499 lines; the output of check moved on into cli_check_output before the next change (feature
    # wishes of 2026-11-20, cluster A)
    # (SEVERITY_ORDER, _skipped and _filter_violations moved on: cli_check_output re-exports the builder's _RANKS,
    # _skipped_of and at_least under these names, held by tests/test_core_directory.py; review L1, L2 of dir-move)
    ("cli_report", "cli_check_output",
     ("_severity_name", "_listing", "_output_result",
      "NO_VIOLATIONS", "_verdict_label", "_level", "_output_json", "_thresholds", "_thresholds_line", "_blocked_files",
      "_not_checked", "_output_markdown", "_md_cell", "_output_text"),
     # check --format sarif (brief integration): the SARIF rendering and the predicate of a file not checked
     {"core", "utils", "visible", "config_keys", "core_result_json", "cli_sarif", "cli_not_checked",
      "config_sources",  # the rule of a finding (the designer's answer 2)
      "core_directory"}),  # the severity filter and the skipped notes, written once (review L1, L2 of dir-move)
    ("cli_commands", "cli_rules", ("show_trend", "rules_check"),
     # config_lint: the lint of rules check, moved out of the cli layer (the lead's ruling 1 of 2026-11-28)
     {"guard", "core", "checkers/base", "scanner", "languages", "source_walk", "utils", "visible", "config_keys",
      "config_lint"}),
    # The lint of rules check left the cli layer for the engine layer, so that the MCP tools may use it (the lead's
    # ruling 1 of 2026-11-28 on the designer's answer 11); cli_rules prints its findings and re-exports every name
    ("cli_rules", "config_lint",
     ("RULES_TOP_LEVEL_KEYS", "_rules_section_keys", "CONTENT_KEYS",
      "LAYER_ENTRY_KEYS", "CUSTOM_PATTERN_KEYS", "ENFORCEMENT_TOP_LEVEL_KEYS", "_captured_warnings", "_shown_path",
      "_read_mapping", "_parse_yaml", "_lint_top_level", "_lint_section_keys", "GITIGNORE_OFF_INFO", "_lint_scope",
      "_lint_ignore_patterns", "_lint_naming_styles", "_lint_ignore", "lint_rules", "rules_problems"),
     # config_lint_problems: R_UNKNOWN_KEY_TAIL, re-exported after its move with the loader messages (answer 11)
     {"checkers/base", "source_walk", "config_keys", "config_lint_layers", "config_lint_problems",
      "config_lint_globs",  # a glob that names nothing: one warning (the lead's ruling of 2026-12-01)
      "config_own_keys"}),  # whether a key is unknown, beside the table of keys (unknown-keys, the designer's 7 (a))
    # cli_rules reached 498 lines; the lint of the layers moved on into cli_rules_layers (now config_lint_layers),
    # beside the lint of their allowed_dependencies (the designer's answer 39 of 2026-11-27)
    ("config_lint", "config_lint_layers", ("_lint_layers", "RESERVED_LAYER_NAME", "COMMA_IN_LIST_ITEM",
                                           "GITIGNORE_EXEMPTION_HINT"),
     {"checkers/base", "config_keys", "config_lint_globs", "config_own_keys"}),  # config_own_keys: unknown-keys
    # cli_rules reached the 500-line limit; its init part moved on into cli_init (R milestone, rework R1-Q); init
    # --schema wraps the files it writes (cli_init_schema, Q7 d)
    ("cli_commands", "cli_init",
     ("RULES_YAML", "ENFORCEMENT_JSON", "RULES_YAML_HEADER", "INIT_NEXT_STEPS", "_init_rules_text",
      "_init_enforcement_text", "init_project"),
     {"guard", "utils", "visible", "cli_init_schema",
      "host_programs"}),  # the lookup of headrace-mcp on the search path, shared with git's (R-B, 12-2)
    # cli_report reached 499 lines; the lines and tables of several project languages moved on into
    # cli_report_languages before the next change (final check L12)
    ("cli_report", "cli_report_languages",
     ("_language_item",
      "_language_paragraph", "_subproject_rows", "_subproject_lines", "_subproject_table"),
     {"languages", "visible", "core_directory_summary"}),
    # The directory result of check <dir> moved below both front ends, so that the MCP tools may use it as well (stream
    # dir-move of 2026-11-29): the listing, the call and the result; the r section's project findings of check and
    # report (end-to-end campaign 1, P-003; final check L11); the summary, its counts and the words of the files no
    # check ran for; the cli modules keep the lines each output adds and re-export every name
    ("cli_commands", "core_directory_listing", ("_code_files_under", "_listing_index", "_is_checked_file"),
     {"checkers/base", "scanner", "languages", "source_walk", "utils"}),
    ("cli_check_summary", "core_directory",
     ("combine_results", "shown_results", "directory_result", "shown_result", "add_vanished_fixed", "_gone",
      "vanished_fixed", "apply_neighbour_rule", "add_update_hint"), DIRECTORY_IMPORTS),
    ("cli_r_findings", "core_directory", ("REQUIREMENT_FILES", "_with_project_findings"), DIRECTORY_IMPORTS),
    ("cli_report", "core_directory", ("_all_files_pass",), DIRECTORY_IMPORTS),
    ("cli_check_summary", "core_directory_summary",
     ("MISSING_FILE", "NO_LAYER_NAMES", "_shown", "check_summary", "_languages", "source_results", "no_layer_note",
      "directory_skips", "counted_unclosed_notes", "report_skips", "directory_reason", "add_not_checked"),
     SUMMARY_IMPORTS),
    ("cli_report_languages", "core_directory_summary",
     ("_several_languages", "_subproject_roots", "PRIMARY_OWN_LANGUAGES", "_checked_languages"), SUMMARY_IMPORTS),
    ("cli_check_counts", "core_directory_counts",
     ("layer_violations", "add_counts", "add_layer_violations", "UNREAD_FUNCTIONS_NOTE", "_unread_notes",
      "counted_unread_notes", "unmeasured_functions", "add_unmeasured_functions"), COUNTS_IMPORTS),
    ("cli_report", "core_directory_counts", ("add_unread_sources",), COUNTS_IMPORTS),
    ("cli_not_checked", "core_not_checked",
     ("NOTHING_CHECKED", "NOT_CHECKED_COUNT", "NO_CHECKS_KIND", "SKIPPED_DIRECTORY_KIND", "_kinds", "_field",
      "is_not_checked", "not_checked_kind", "not_checked_reason", "not_checked_counts", "not_checked_line",
      "checked_files_pass", "no_file_checked", "nothing_checked", "common_reason"), {"utils", "visible"}),
]
# fix/bf-ctrl: headrace.visible, which depends on nothing in Headrace, is allowed in the modules that print text from the
# project (CTRL); fix/python-314-315: headrace.safe_io, which depends on nothing in Headrace, in those that probe paths
# feat/r1-rules-per-language: headrace.config_keys, the table of the rules file's keys (it imports only languages), is
# allowed in the modules whose lists of keys and levels derive from it (step D0, ruling K2); refactor/s1-one-result:
# headrace.core_result_json, the one serialiser of a check result, in the modules that print a result as JSON (stage S1)

# (old module, class, new module, mixin, the methods (and class attributes) moved)
MIXINS = [
    ("config", "ConfigManager", "config_normalize", "_ConfigNormalize",
     ("DEFAULT_CONFIG", "_normalize_scan", "_default_naming", "_normalize", "_normalize_forbidden_patterns", "_normalize_custom_pattern",
      "_normalize_exemptions", "_normalize_scope", "_normalize_naming", "_normalize_ignore", "_normalize_size",
      "_normalize_size_severities", "_normalize_switches", "_normalize_content", "_normalize_layers")),
    ("config", "ConfigManager", "config_infer", "_ConfigInfer",
     ("LAYER_DIR_NAMES", "CPP_LAYER_DIR_NAMES", "LAYER_FORBIDDEN", "infer_layers", "CPP_INFERRED_STYLES",
      "INFERENCE_THRESHOLD", "INFERENCE_MINIMUM", "infer_naming", "infer_cpp_naming", "generate_rules")),
    ("enforcement", "EnforcementLayer", "enforcement_policy", "_EnforcementPolicy",
     ("_write_target", "_rejected", "_write_policy", "_allowed_extensions", "_protected_reason", "_area_message",
      "_protected", "_git_state_for")),
    # enforcement reached 486 lines; its status moved on into enforcement_status (feature wishes of 2026-11-20,
    # cluster A)
    ("enforcement", "EnforcementLayer", "enforcement_status", "_EnforcementStatus", ("get_status", "_display_path")),
]
# The package modules each mixin module may import at top level (besides the lower modules split from the same hub)
MIXIN_IMPORTS = {
    "config_normalize": {"checkers/base", "utils", "config_r", "config_override_bases", "config_keys", "config_layers",
                         "config_lists"},  # the append form of the lists (stream append)
    "config_infer": {"checkers/base", "utils",
                     "languages",  # the sentence of a wrong language value (languages.language_problem, LW-1)
                     "language_table",  # CPP_LAYER_DIRS and family_row (lang-guard-family, cluster C9)
                     "repository_files",  # and the one reader of repository files (line R-C), a leaf of log and safe_io
                     "source_decoding",  # and source_decoding, the one place source bytes become text (line R-F)
                     # and the rule templates, moved below config (design K1, row C06-4)
                     "rule_templates_tables"},
    # safe_io (which depends on nothing in Headrace): the Git directory's names, read there by the rules key baseline too
    # (line R-B of 2026-12-12)
    "enforcement_policy": {"checkers/base", "config", "utils", "safe_io"},
    "enforcement_status": {"project_place"},  # the one judgement of inside the project (K2 line 1)
}


def _dotted(module: str) -> str:
    return "headrace." + module.replace("/", ".")


def _path(module: str) -> Path:
    return PACKAGE / (module + ".py")


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[m[1] for m in MOVES])
def test_the_names_moved_unchanged_and_are_re_exported(old, new, names, allowed):
    assert_moved(_dotted(old), _dotted(new), names)


@pytest.mark.parametrize("old, new, names, allowed", MOVES, ids=[m[1] for m in MOVES])
def test_the_new_module_imports_only_modules_below_its_hub(old, new, names, allowed):
    imported = headrace_imports(_path(new), top_level_only=True)
    assert imported <= allowed | {m[1] for m in MOVES if m[0] == old} - {new}, imported


@pytest.mark.parametrize("old, cls, new, mixin, methods", MIXINS, ids=[m[3] for m in MIXINS])
def test_the_class_keeps_every_method_through_its_mixin(old, cls, new, mixin, methods):
    hub = importlib.import_module(_dotted(old))
    holder = getattr(importlib.import_module(_dotted(new)), mixin)
    klass = getattr(hub, cls)
    assert holder in klass.__mro__
    tree = ast.parse(_path(old).read_text(encoding="utf-8"))
    body = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls).body
    own = {n.name for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    own |= {t.id for n in body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    for name in methods:
        assert name in vars(holder), f"{mixin} does not define {name}"
        assert name not in own, f"{cls} still defines {name}"
        assert getattr(klass, name) is getattr(holder, name)
    assert holder.__module__ == _dotted(new) and not set(vars(holder)) & own


@pytest.mark.parametrize("old, cls, new, mixin, methods", MIXINS, ids=[m[3] for m in MIXINS])
def test_the_mixin_module_imports_only_modules_below_its_hub(old, cls, new, mixin, methods):
    lower = {m[1] for m in MOVES if m[0] == old} | {m[2] for m in MIXINS if m[0] == old}
    imported = headrace_imports(_path(new), top_level_only=True)
    assert imported <= MIXIN_IMPORTS[new] | lower - {new}, imported


def test_every_new_module_is_in_the_module_list():
    new = {m[1] for m in MOVES} | {m[2] for m in MIXINS}
    assert new <= EXPECTED_MODULES


def test_config_binds_the_enforcement_warning_record_by_assignment():
    """_ENFORCEMENT_WARNED moved to config_enforcement; config binds the same object by assignment, not by an import,
    because ConfigManager.__init__ calls its get() and on Python 3.12 a method call on a name bound by an import
    compiles to different bytecode (the split keeps every function's bytecode unchanged)"""
    from headrace import config, config_enforcement
    assert config._ENFORCEMENT_WARNED is config_enforcement._ENFORCEMENT_WARNED
    tree = ast.parse(_path("config").read_text(encoding="utf-8"))
    imported = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
                for alias in node.names}
    assert "_ENFORCEMENT_WARNED" not in imported


def test_team_binds_the_version_pattern_by_assignment():
    """VERSION_PATTERN moved to team_records with the records that read it; team binds the same object by assignment,
    not by an import, because TeamCollaboration._next_version calls its match() (see the test above for config)"""
    from headrace import team, team_records
    assert team.VERSION_PATTERN is team_records.VERSION_PATTERN
    tree = ast.parse(_path("team").read_text(encoding="utf-8"))
    imported = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
                for alias in node.names}
    assert "VERSION_PATTERN" not in imported


def test_the_normalizing_mixin_names_itself_not_config_manager():
    """The normalizing staticmethods call each other through _ConfigNormalize, which holds DEFAULT_CONFIG; neither
    config_normalize nor config binds or imports ConfigManager in the other's namespace (an import of config from
    config_normalize, even inside a function, makes a file-level cycle in Headrace's own dependency report)"""
    from headrace import config, config_normalize
    names = {node.id for node in ast.walk(ast.parse(_path("config_normalize").read_text(encoding="utf-8")))
             if isinstance(node, ast.Name)}
    assert "ConfigManager" not in names
    assert "config" not in headrace_imports(_path("config_normalize"))
    assert not hasattr(config_normalize, "ConfigManager")
    assert config.ConfigManager.DEFAULT_CONFIG is config_normalize._ConfigNormalize.DEFAULT_CONFIG


def test_languages_text_has_one_definition():
    """The report and the MCP server's log line write the project languages with the one function of languages.py,
    which cli_report, cli_report_languages and tools.base offer unchanged (ruling F3 of the self-compliance work)"""
    from headrace import cli_report, cli_report_languages, languages
    from headrace.tools import base
    assert cli_report.languages_text is cli_report_languages.languages_text is languages.languages_text
    assert base.languages_text is languages.languages_text
    assert languages.languages_text(["go"]) == "go"
    assert languages.languages_text(("typescript", "go", "python")) == "typescript (primary), go, python"
