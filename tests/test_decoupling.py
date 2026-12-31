"""Public interface contract: tool names, module list, environment variables, CLI options. Changing these changes the public interface."""
from pathlib import Path


from headrace.tools import get_all_tools

EXPECTED_TOOLS = {
    "scan_project", "analyze_architecture",
    "check_new_code", "check_file", "check_project", "pre_flight_check", "check_naming", "check_dependency",
    "suggest_refactoring", "generate_rules", "explain_violation",
    "visualize_dependencies", "visualize_cycles", "dependency_report", "benchmark",
    "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types",
    "sync_export", "sync_import", "sync_status", "sync_auto",
    "enforcement_check", "safe_write", "enforcement_status", "enforcement_config",
    "scan_trend",
}


def test_tool_names_contract():
    names = [t.get_name() for t in get_all_tools()]
    assert len(names) == len(set(names)), "duplicate tool names"
    assert set(names) == EXPECTED_TOOLS


def test_graph_json_tools_have_no_binary_cache_source():
    for tool in get_all_tools():
        props = tool.get_schema()["inputSchema"].get("properties", {})
        for prop in props.values():
            assert "cache_db" not in str(prop.get("description", "")), tool.get_name()


# The modules of the package before the size-debt split (wishlist item 5)
BASE = {
    "__init__", "benchmark", "checker", "cli", "cli_commands", "config", "core", "dep_graph",
    "c_family", "enforcement", "gitignore", "globs", "go_modules", "go_symbols", "graph_json", "guard", "hooks", "incremental", "js_masking",
    "csharp_projects", "csharp_symbols", "jvm_builds", "jvm_symbols", "php_packages", "php_symbols",
    "languages", "log", "mcp_server", "mcp_sections", "parallel", "parse_isolation", "rule_ui", "rust_crates", "rust_symbols", "scanner", "scanning",
    "source_masking", "content_hash",
    "source_walk", "source_extensions", "swift_packages", "swift_symbols", "swift_xcode", "cpp_symbols", "cpp_projects",
    "sync", "team",
    "tree_sitter_parser", "trend", "ts_worker", "utils", "visualization",
    "checkers/__init__", "checkers/base", "checkers/dependency", "checkers/duplication",
    "checkers/naming", "checkers/patterns", "checkers/size", "checkers/coverage", "checkers/unused_imports",
    "tools/__init__", "tools/base", "tools/check_tools", "tools/enforcement_tools",
    "tools/explain_tools", "tools/project_tools", "tools/refactor_tools", "tools/scan_tools", "tools/sync_tools",
    "tools/trend_tools", "tools/visualization_tools",
}
# Modules split out of an oversized module, one set per cluster of the size-debt split; each cluster edits only its own
# set (the blank lines between them let the clusters' branches merge without a conflict)
SPLIT_A = {  # refactor/size-A-cpp
    "cpp_records", "cpp_gates", "cpp_declarators", "cpp_measure", "cpp_files", "cpp_walk", "cpp_commands", "cpp_index",
    "cpp_cycles", "checkers/regex_probe", "checkers/dangerous_calls/__init__", "checkers/dangerous_calls/common",
    "checkers/dangerous_calls/python", "checkers/dangerous_calls/js", "checkers/dangerous_calls/go_jvm",
    "checkers/dangerous_calls/rust", "checkers/dangerous_calls/php", "checkers/dangerous_calls/csharp",
    "checkers/dangerous_calls/csharp_values", "checkers/dangerous_calls/swift", "checkers/dangerous_calls/swift_values",
    "checkers/dangerous_calls/cpp", "checkers/dangerous_calls/cpp_values",
    "checkers/dangerous_calls/local_values",  # design K10, Line 0: the one reader of local values
}

SPLIT_B = {"masking_lexicon", "masking_jvm_php", "masking_csharp", "masking_swift", "masking_cpp",  # refactor/size-B-swift
           "swift_records", "swift_walk", "swift_references", "swift_pbxproj", "swift_manifest", "swift_package_files",
           "swift_index_links", "swift_index_modules", "swift_index"}

SPLIT_C = {"cargo_toml", "checkers/coverage_languages", "checkers/coverage_rules", "checkers/naming_languages",
           "csharp_index", "csharp_references", "csharp_resolve", "csharp_syntax", "csharp_walk", "kotlin_symbols",
           "msbuild", "php_composer", "php_syntax", "php_walk", "rust_cfg", "rust_lints", "rust_module_index",
           "rust_syntax", "rust_walk"}  # refactor/size-C-families

SPLIT_D = {  # refactor/size-D-pipeline
    "skip_notes", "core_scope", "core_families", "core_skips", "core_naming", "core_report", "core_rules_file", "mcp_notes", "cli_rules_fold", "config_loaded_files", "mcp_retry", "core_cycles", "core_result_written", "jvm_packages", "resolution",
    "sync_graph", "ts_languages", "ts_visit", "ts_extract", "ts_report", "ts_worker_io", "prescreen",
    "checkers/dependency_languages", "checkers/dependency_packages", "checkers/dependency_classify",
    "checkers/duplication_keys", "checkers/duplication_content", "checkers/duplication_families",
    "checkers/duplication_tables", "file_info", "python_scan", "project_map", "scan_entries/__init__",
    "scan_entries/go", "scan_entries/jvm", "scan_entries/rust", "scan_entries/php", "scan_entries/csharp",
    "scan_entries/swift", "scan_entries/cpp", "js_scan", "scan_cache",
}

SPLIT_E = {  # refactor/size-E-front
    "checkers/path_globs", "checkers/python_source", "checkers/js_source", "gitignore_patterns",
    "safe_io", "cache_keys", "jvm_detection", "detection",
    "config_enforcement", "config_normalize", "config_infer", "git_config", "git_state", "enforcement_policy",
    "team_records", "project_roots", "cli_report", "cli_rules", "cli_init",
}

MULTILANG = {"detected_languages", "subprojects"}  # feat/ml-C1: multi-language repositories (item 24)

R_A = {"masking_r", "r_symbols", "r_records", "r_reader", "r_frames", "r_calls", "r_resolve", "scan_entries/r"}  # feat/r-A: the R recognizer and scan entry (item 25)

R_B = {"r_packages", "r_manifests"}  # feat/r-B: the R package model and resolution (item 25)
R_C = {"checkers/naming_r", "r_names", "checkers/dangerous_calls/r", "checkers/r_structure", "checkers/r_globals", "config_r"}  # feat/r-C: the R checks (item 25)
R_D = {"rule_templates_r"}  # feat/r-D: the R structure templates (item 25)
A10_TEMPLATES = {"rule_templates_frameworks"}  # feat/azf-A10t: the framework layout templates (design A10)
R_R1P = {"checkers/r_targets", "checkers/coverage_r"}  # feat/r-P: the _targets.R rule and the R test-file rules (item 25)
R_R2 = {"source_walk_r"}  # feat/r-R2: the R tables of the walk and the R toolchain's output (item 25)

# fix/e2e-small: the end-to-end campaign's fixes (P-003, P-012, P-017), and cli_report's languages part (final check
# L12)
# The feature wishes of 2026-11-20, cluster B: the pair of a layer-rule finding, the counted summaries of check <dir>
AZW_B = {"checkers/layer_pair", "cli_check_counts"}
E2E_SMALL = {"cli_r_findings", "layer_subprojects", "cli_check_summary", "cli_report_languages"}

# fix/designer-RL: the names a Python package gives, for the layer of from pkg import name (review round 1 of 2026-11-12, RL1)
DESIGNER_RL = {"checkers/package_names"}

# fix/azf-G: the version constant in a leaf module (ruling G1 of 2026-11-13)
AZF_G = {"_version"}

# fix/azf-RV: the counts and verdict words of the files no check ran for (rework RV of 2026-11-13, RV2 to RV4)
AZF_RV = {"cli_not_checked"}

# feat/azf-A9: naming.override_bases (its normalization, its matching, and the proposal of init and generate_rules)
AZF_A9 = {"config_override_bases", "checkers/naming_overrides"}

# feat/azf-A10b: the baseline of known findings (its file and matching, the core's part, the headrace baseline command);
# feat/baseline-identities-v4: the file's formats apart, and the moves of entries to a file's new path
AZF_A10B = {"baseline", "baseline_file", "core_baseline", "cli_baseline", "cli_baseline_moves",
            "cli_baseline_neighbours"}

# feat/azf-A8: the MCP server's reader thread and main loop, its project root, its progress notifications (design A8)
AZF_A8 = {"mcp_input", "mcp_roots", "mcp_progress"}

# feat/azf-A6: the normalizing of size.overrides (design A6; config_normalize is at its size limit)
AZF_A6 = {"config_size"}

# feat/designer-wishes-d: exemptions that name their checks (W19; config_normalize and cli_rules are at their size limits)
DESIGNER_WISHES_D = {"config_exemptions", "config_lint_exemptions"}

# feat/azf-A7: the layers proposed from the import graph (design A7; config_infer is at its size limit)
AZF_A7 = {"layer_graph_infer"}

# fix/u1-rust-ancestor-cycles: the Rust rule of file cycle detection (wishlist U1; rust_module_index is at its size
# limit)
AZF_U1 = {"rust_cycles"}

# fix/bf-rust: the reading of the Rust scan entries (R0; rust_module_index is at its size limit) and the glob
# fallback (R3, row F24)
BF_RUST = {"rust_entries", "rust_globs"}
# fix/bf-thread-sigint: threads that start no process are born with SIGINT blocked (ruling F21)
BF_F21 = {"thread_mask"}
# fix/bf-graph-json-marks: the cycle search split out of graph_json, which now uses the C++ pair rule (ruling F22)
BF_F22 = {"cycle_search"}
# fix/bf-u1b: the Rust ancestor rule read name by name (U1b, rule E1; rust_cycles would pass its size limit)
BF_U1B = {"rust_ancestor_globs", "rust_ancestor_names"}
# fix/bf-ctrl: the one character rule for names from the project in what Headrace writes for a person (CTRL)
BF_CTRL = {"visible"}
# refactor/self-compliance: the project-relative paths the C++, Swift and R project models share (ruling F4)
SELF_F = {"project_paths"}
# refactor/selfc-a-cpp: the layers of the C++ declaration walk (self-compliance design A-cpp)
SELF_A_CPP = {"cpp_walk_state", "cpp_walk_directives", "cpp_walk_scan", "cpp_walk_types", "cpp_walk_functions",
              "cpp_walk_heads"}
# refactor/selfc-b-swift: the Swift walker's tokens and its head reader in their own modules (self-compliance design
# B-swift)
SELF_B_SWIFT = {"swift_tokens", "swift_heads"}
# refactor/selfc-c-recognizers: what one statement says to the declaration-level statement walker, the records of the
# C# recognizer, the naming suppressions of its walk, the function_exists guards of the PHP walk and the attributes of
# a Rust item (self-compliance design C-recognizers)
SELF_C_RECOGNIZERS = {"c_family_syntax", "csharp_records", "csharp_suppressions", "php_guards", "rust_attributes"}
# refactor/selfc-d-lexers: the .gitignore character-set parser (self-compliance design D-lexers, ruling G7) and the
# keyword tables of the body normalisation (design D-lexers, section 4.2)
SELF_D_LEXERS = {"gitignore_sets", "content_keywords"}
# refactor/selfc-e-rest: the mixins of Headrace, one per section of API.md
SELF_E_GUARD = {"guard_checks", "guard_analysis", "guard_sync"}

# fix/csharp-directive-retry: the second parse of a C# file with its directive lines blanked
CS_RETRY = {"ts_directives"}
# feat/designer-wishes-a-20261120: the points of a check result and its verdict (core reached its size limit), the output of
# check (cli_report reached its size limit)
AZW_A = {"core_score", "cli_check_output", "enforcement_status"}
# feat/r0-program: python -m headrace (ruling A15)
AZW_A |= {"__main__"}

# feat/designer-wishes-c: the test file index walk split out of checkers/coverage (at its size limit before {dir}, W15)
AZW_C = {"checkers/coverage_walk"}

# feat/r0-graph: the format number of the exported graph.json and the note for a newer format (LX-GRAPH-010)
R0_GRAPH = {"graph_json_format"}

# feat/r1-rules-per-language: the table of the rules file's keys (step D0, ruling K1), the family rules of the rules
# file and the effective rules of a language, and their rules check (step D1)
R1_D0 = {"config_keys", "config_family", "config_lint_languages", "core_languages", "config_lists"}

# feat/r1-family-files: the set of rules files (the shared file and the family files beside it) and the reading of the
# family files (step D2)
R1_D2 = {"config_files", "config_family_files", "config_family_levels"}  # levels: D4, the lead's rulings
# Step D3 of rules per language: what init writes per family, and init's framework notes split out of cli_init
R1_D3 = {"config_infer_families", "cli_init_families", "cli_init_notes", "cli_rules_families"}
# Stage S5 of the structure plan: the table of languages (its rows, its checks, the extension constants)
S5_LANGUAGES = {"language_table", "language_checks", "language_suffixes"}
# Brief cfg of 2026-11-23: an enforcement rule read key by key and safe_write, their rules check, and init's header
R1_CFG = {"config_enforcement_keys", "config_lint_enforcement", "cli_init_header", "config_naming"}

# refactor/s1-one-result: the result of a check once (stage S1 of the structure plan): the table of its fields and
# entry points, the facts of today's gaps, the layout of each structured answer, and the one serialiser
S1_RESULT = {"core_result_fields", "core_result_facts", "core_result_layouts", "core_result_json"}
# feat/q8-step5b-analysis-mode: the analysis mode of a file, its counts and its line for a person (step 5b)
Q8_ANALYSIS_MODE = {"core_analysis_mode"}
# feat/q8-step7-person-outputs-table: the sixth table, the outputs a person reads (step 7)
Q8_PERSON_OUTPUTS = {"core_person_outputs"}
# feat/q24a-nesting-measure: the nesting depth of a function, Python's walk and the grammars' tables (answer 24a)
Q24A_NESTING = {"checkers/nesting", "ts_nesting"}
# refactor/s2-one-findings-table: a kind of finding once (stage S2 of the structure plan): the table of kinds, the
# explanation texts, the facts of today's gaps
S2_FINDINGS = {"core_findings", "core_findings_texts", "core_findings_facts"}
# feat/ci-integration: plain text, SARIF, check --base and the one module of the command line's git calls
CI_INTEGRATION = {"plain_symbols", "cli_plain", "cli_sarif", "cli_base", "cli_git"}
# feat/rules-schema: a JSON Schema of the rules files from the table of keys, its one table from kind to schema, and
# the command rules schema (brief schema of 2026-11-24)
RULES_SCHEMA = {"config_schema", "config_schema_kinds", "cli_rules_schema"}
# refactor/s3-one-argument-table: the arguments of the tools once (stage S3 of the structure plan): the parts of a row,
# the table, and the one resolver that derives the schemas and resolves every argument
S3_ARGUMENTS = {"tools/argument_kinds", "tools/argument_rows", "tools/argument_resolver"}

# Queue row AZL-31: where the structure of code read without a parser does not close, and the notes that say it
AZL31_CLOSURE = {"source_closure", "js_closure", "core_unclosed"}
# feat/js-workspaces: the workspaces a JS/TS repository declares, and the files their package names name
JS_WORKSPACES = {"js_workspaces"}
# feat/js-aliases: the import aliases a JS/TS project declares (tsconfig/jsconfig paths and baseUrl, package.json imports)
JS_ALIASES = {"js_aliases"}
# Queue row AZL-48: what the hooks commands cannot read (a hook file, a hooks directory that cannot be searched)
AZL48_HOOKS = {"hooks_unreadable"}
# The designer's answer 11 of 2026-12-10: what the hooks directory holds beside this tool's hooks (hooks status)
HOOKS_OTHERS = {"hooks_others"}
# feat/q7-rules-version-schema: the version key of the rules file, init --schema, and rules check's info on a project's
# copy of a schema (the designer's reply of 2026-11-24, Q7)
Q7_VERSION = {"config_version", "cli_init_schema", "config_lint_schema_copies"}
# Ruling Q10: the notes of the checks not made for a file's language, and the function shapes not measured
Q10_NOTES = {"core_language_notes", "core_function_shapes", "core_shapes_python", "core_shapes_swift", "ts_kinds"}  # and the kinds of KN-1
# Ruling Q9: the MCP instructions name the deviations, not the defaults
Q9_DEVIATIONS = {"mcp_deviations", "config_deviations"}  # config_deviations: enforcement_status's deviations
# feat/cycle-commit-check: the dependency cycles a commit or the changes since a revision close, and what that check
# asks of git (design-cycle-followups.md, part 1)
CYCLE_COMMITS = {"cli_cycles", "cli_git_revision"}
# feat/q39-allowed-dependencies: the loader of the layers with their allowed_dependencies, and rules check's lint of
# both (the designer's answer 39 of 2026-11-27)
Q39_ALLOWED = {"config_layers", "config_lint_layers"}
# feat/q36-scope-exclusions: the scope's ! entries, read and checked by rules check (the designer's answer 36)
Q36_SCOPE = {"config_scope", "config_lint_scope"}
# The designer's answer 11: the file of each finding of rules check, and enforcement_status's rules_problems;
# the lint of rules check moved out of the cli layer into config_lint (the lead's ruling 1 of 2026-11-28)
Q11_RULES_PROBLEMS = {"config_lint_problems", "config_lint", "config_lint_families"}
# Detection by own files and its lines in rules check (the designer's answer 31, stream q31)
Q31_DETECT_BY_FILES = {"detected_by_files", "config_lint_detection"}
# feat/q41-overrides: the top-level overrides list, its lint and instruction line, the deprecation entries of the key
# table, and the two modules moved out for room (the designer's answer 41)
Q41_OVERRIDES = {"config_overrides", "config_lint_overrides", "mcp_overrides", "config_deprecated",
                 "config_keys_instructions", "config_path_rules"}
# feat/q24b-max-nesting: rules check's warning on a level of nesting that no limit uses (the designer's answer 24)
Q24B_NESTING = {"config_lint_nesting"}
# The old names of test_presence read for one tag (the designer's answer 32)
Q32_RENAMED = {"config_renamed"}
# feat/rule-source: the one source of a key's value, read by rule_source (the designer's answer 2)
RULE_SOURCE = {"config_sources"}
# The directory result of check <dir> moved below both front ends, so that the MCP tools may use it (stream dir-move of
# 2026-11-29, the design of the directory tool, section 2)
DIR_MOVE = {"core_directory", "core_directory_listing", "core_directory_summary", "core_directory_counts",
            "core_not_checked"}
# feat/second-opinion: a second opinion out of process (the designer's answer 40): the section of the rules file,
# rules check's line of the command it never runs, and the opinion in the result of a check
SECOND_OPINION = {"config_second_opinion", "config_lint_second_opinion", "core_second_opinion",
                  # the host's consent and limits, the run of the program, its answer and the schema's validator
                  # (moved out of the test suite), and the options several commands share
                  "core_second_opinion_host", "core_second_opinion_run", "core_second_opinion_answer",
                  "core_second_opinion_closed", "mcp_closed_writes", "core_second_opinion_exports",
                  "core_second_opinion_lines",
                  "json_schema_subset", "cli_options",
                  # a glob of any glob key that names nothing, one warning (the lead's ruling of 2026-12-01 18:35)
                  "config_lint_globs"}
# feat/init-paths: what init proposes for test files, vendored code and generated code (the refresh of the design of
# init's proposals, 2026-11-29, section 3: the new modules)
INIT_PATHS = {"config_proposal_globs", "config_proposal_marks", "config_proposal_cover", "config_proposals", "checkers/project_tests",
              "cli_init_proposals", "cli_init_parser"}
# followups-1130: the reach of the shared rules moved out of config_infer_families, and RuleUI's fallback without a
# rules file (the lead's rulings on designer10-fallback)
RULE_UI_FALLBACK = {"config_reach", "config_fallback"}
# graph-validate: headrace graph validate, its checks and the schema of graph.json it checks against (the designer's
# answer 40, section 5)
GRAPH_VALIDATE = {"cli_graph", "graph_validate", "graph_json_schema"}
# feat/init-carve-out: the sentences on the names' layers moved out of layer_graph_infer (the helpers of the layer
# inference, moved out of config_infer then, went back into it: the pilot merge of config_infer*, part B)
CARVE_OUT = {"config_infer_sentences"}
# tail-5 item 1: the sentence for a file under a directory that cannot be searched (the CLI and the MCP server's start)
TAIL5_UNSEARCHABLE = {"unsearchable"}
# feat/subproject-units: the candidate layers of the graph inference moved out of layer_graph_infer to make room for
# the units from sub-projects
SUBPROJECT_UNITS = {"layer_graph_units"}
# feat/init-names: the test-file names init proposes as test_presence.patterns (the brief w32-init-names.md)
INIT_NAMES = {"config_proposal_names", "checkers/coverage_owner"}
# windows-tree: the process tree of a second opinion's program on Windows, a Job Object with taskkill as the fallback
# (the designer's Part 3 of reply 12)
WINDOWS_TREE = {"core_second_opinion_run_tree"}
# engine-matrix (the designer's reply 12, Q3 item 6): the language-by-check matrix with the engine of every cell
ENGINE_MATRIX = {"core_language_matrix"}
# append (the designer's answer 4.2): the shape of the append form of a list, in check_base (round 2, the lead's (d))
APPEND_FORM = {"config_form"}
# IT-2: the file --output names, moved out of cli_report (its directory in the three ways a directory cannot be told)
IT2_OUTPUT = {"cli_output_file"}
# class-methods-rules (the design of 2026-12-04, S1 and S5): the one limit of methods per class in effect for a file
CLASS_METHODS_LIMIT = {"config_class_methods"}
# size-headroom: coherent parts moved out of the modules at the 500-line limit (queue row SZ-1)
SIZE_HEADROOM = {"build_file_patterns", "checkers/dependency_context", "checkers/family_test_rules", "core_second_opinion_reasons", "php_visibility", "ts_cpp_names"}
# result-schemas-1: the kinds of the result's values, the generator of a tool's result schema from the tables, and
# the tools that check by the property (the design of the tools' result schemas)
RESULT_SCHEMAS = {"core_result_kinds", "core_result_schema", "mcp_answer"}
# class-walk: the class walk of the seven languages and the report of a file's records (the design of methods per
# class, W2 and W4)
CLASS_WALK = {"ts_class_walk", "ts_class_report"}
# mcp-13: the r section's line of the MCP instructions, moved out of mcp_sections for the path at a fixed width
MCP_13 = {"mcp_r_line"}
# schemas-2: the one reader of the server's on/off environment variables (the lead's ruling H-A)
SCHEMAS_2 = {"mcp_switches"}
# links-named (queue row AZ14-2): the links the scan's walk does not enter and their words (foundation), and what the
# scan's readers take of the walk (scan)
LINKS_NAMED = {"source_links", "scan_links"}
# mcp-14-d: what is sent of the MCP instructions when they do not all fit, the one order and its pass (the designer's
# answer 2 of 2026-12-06; the lead's ruling of that day on the module)
MCP_14_D = {"mcp_fitting"}
# js-kinds (queue row AZ14-1): the twelve kinds of JavaScript/TypeScript function read from the syntax tree, with the
# forms the JS/TS grammars read wrongly without an error
JS_KINDS = {"ts_kinds_js"}
# class-methods-check (queue row AZ13-4): the check of methods per class for the seven languages beyond Python, made in
# one place that check and skipped_checks both ask (the lead's approval of 2026-12-07, NS rulings' last paragraph)
CLASS_METHODS_CHECK = {"core_class_methods"}
# size-notes-3: the notes of the rules' settings the loader does not read as written, recorded where it meets them and
# added to a result once each (the designer's answers 1c and 1e of 2026-12-07; the lead's invariant A)
SIZE_NOTES_3 = {"config_not_read"}
# unknown-keys: the one answer to "is this key of the rules unknown?", x- and . keys being the project's own (the
# designer's answer 7 (a) of 2026-12-08; the lead's ruling (A): one predicate where the key table is asked)
UNKNOWN_KEYS = {"config_own_keys"}
# rules-dir-not-read: the hidden directories at the project root, other than the one read, that hold a file that looks
# like this tool's rules (the designer's reply of 2026-12-09, section 4)
UNREAD_DIRECTORIES = {"config_unread_directories"}
# pipe-closed: telling that the reader of standard output closed it early, apart from another broken pipe, and
# quieting the stream (the designer's 13 and 14, row 2, of 2026-12-10; the lead's ruling (B) of that day on the module)
PIPE_CLOSED = {"cli_pipe_closed"}
# repair line R-E: the one table of what may be built from a text that was read (expansion budgets, the weight of a
# name), and the one reader of YAML with its bound on what aliases expand to (the lead's rulings 1 and 6 of 2026-12-12)
REPAIR_RE = {"budgets", "yaml_reading"}
# line R-C of 2026-12-12: the one reader of a file whose path the repository can shape
REPOSITORY_FILES = {"repository_files",
                    # the notes of the files a check did not use, named in every result (the lead's ruling of
                    # 2026-12-18 on M1 of the second look at line R-C)
                    "result_notes",
                    # the one opening of every road: check operation, second opinion's budget, collector of notes (the
                    # lead's ruling A of 2026-12-18, condition 2)
                    "core_road"}
# repair/rf2: what a language translates before lexing (Java's Unicode escapes), read by the masking and by the readers
# that slice the source at masked offsets (repair line R-F, ruling 6 (A))
MASKING_TRANSLATION = {"masking_translation"}
# defrag-d: the one builder of the size limits headrace init writes per language family, which init, generate_rules
# and the presets of the rule UI use (design D of the defragmentation, D4)
SIZE_BLOCK = {"config_size_block"}
# line R-F of 2026-12-12: the one place where the bytes of a source file become text, as its language reads them
SOURCE_DECODING = {"source_decoding"}
# repair/rd2-20261212 (line R-D of the repair): the one place where a regex the repository writes is admitted and run
REPOSITORY_REGEX = {"repository_regex"}
# repair/rd3-20261217 (line R-D carried): the pairs of the round brackets of a text, one function that the C# syntax
# helpers and the reader of R's NAMESPACE had each written (the repository's check of itself named the two bodies)
ROUND_BRACKET_PAIRS = {"bracket_pairs"}
# repair R-B, part two (12-2): the one lookup of a program Headrace starts by its name, on the absolute entries of the
# search path (the lead's rulings 3 and 4 of 2026-12-12 on the design of line R-B)
HOST_PROGRAMS = {"host_programs"}
# repair2/k1-c: rules check's warnings on an item that covers every scanned file or every name (design K1, line C)
K1_C_COVERAGE = {"config_lint_coverage"}
INSIDE_THE_PROJECT = {"project_place"}  # repair2/k2-inside: the one judgement of inside the project (K2)
# repair2/k8-l1: the one place where a child process is started, fed, read, waited on and ended (design K8, F1)
K8_CHILDREN = {"children"}
# repair2/git-cannot-answer: the one runner of git, on children (design K8, F2)
K8_GIT_RUNS = {"git_runs"}
# repair2/k15-d2: the tokens of the program and the interpreter, in the key of a cached scan entry (design K15, D2)
K15_DERIVED = {"derived"}
# repair2/k1-c064: the rule templates and the functions that read nothing but them, below config (design K1, C06-4)
K1_C064_TEMPLATES = {"rule_templates_tables"}
# repair2/k13-l1: Python's one lexer of its strings, f-strings, t-strings and their fields (design K13, line L1)
PYTHON_LEXER = {"python_syntax"}
# repair2/c07-5-one-place: the one place for the lookup of a Python import (row C07-5, step 1)
C07_5_PLACES = {"python_places"}
# repair2/c07-5-key: the two keys that state where Python starts and which names are installed (row C07-5, step 2)
C07_5_KEY = {"config_python_start", "checkers/stated_imports",  # the keys as read; the line of an entry
             "core_stated_cycles"}  # the entries that took an import of a cycle which a change would close
EXPECTED_MODULES = (MASKING_TRANSLATION | BASE | JS_WORKSPACES | SPLIT_A | SPLIT_B | SPLIT_C | SPLIT_D | SPLIT_E | MULTILANG | R_A | R_B | R_C | R_D | R_R1P
                    | R_R2 | E2E_SMALL | DESIGNER_RL | AZF_G | AZF_RV | AZF_A8 | AZF_A6 | AZF_A9 | AZF_A10B | A10_TEMPLATES
                    | AZF_A7 | AZF_U1 | BF_RUST | BF_F21 | BF_F22 | BF_U1B | BF_CTRL | SELF_F
                    | SELF_A_CPP | SELF_B_SWIFT | SELF_C_RECOGNIZERS | SELF_D_LEXERS | SELF_E_GUARD | AZW_B
                    | CS_RETRY | DESIGNER_WISHES_D | AZW_A
                    | AZW_C | R0_GRAPH | R1_D0 | R1_D2 | R1_D3 | S5_LANGUAGES | R1_CFG | S1_RESULT | S2_FINDINGS
                    | CI_INTEGRATION | RULES_SCHEMA | S3_ARGUMENTS | AZL31_CLOSURE | AZL48_HOOKS | Q7_VERSION
                    | Q10_NOTES | JS_ALIASES | Q9_DEVIATIONS | CYCLE_COMMITS | Q8_ANALYSIS_MODE
                    | Q8_PERSON_OUTPUTS | Q39_ALLOWED | Q36_SCOPE | Q11_RULES_PROBLEMS | Q31_DETECT_BY_FILES
                    | Q41_OVERRIDES | Q24A_NESTING | Q24B_NESTING | Q32_RENAMED | RULE_SOURCE | DIR_MOVE
                    | SECOND_OPINION | INIT_PATHS | RULE_UI_FALLBACK | GRAPH_VALIDATE | CARVE_OUT
                    | TAIL5_UNSEARCHABLE | SUBPROJECT_UNITS | INIT_NAMES | WINDOWS_TREE | ENGINE_MATRIX
                    | SIZE_HEADROOM | APPEND_FORM | IT2_OUTPUT | RESULT_SCHEMAS | CLASS_WALK | MCP_13 | SCHEMAS_2
                    | LINKS_NAMED | CLASS_METHODS_LIMIT | JS_KINDS | CLASS_METHODS_CHECK | MCP_14_D
                    | SIZE_NOTES_3 | UNKNOWN_KEYS | HOOKS_OTHERS | UNREAD_DIRECTORIES | PIPE_CLOSED | REPAIR_RE
                    | SIZE_BLOCK | REPOSITORY_REGEX | ROUND_BRACKET_PAIRS | REPOSITORY_FILES | SOURCE_DECODING
                    | HOST_PROGRAMS | K1_C_COVERAGE | INSIDE_THE_PROJECT
                    | K8_CHILDREN | K8_GIT_RUNS | K15_DERIVED | K1_C064_TEMPLATES
                    | PYTHON_LEXER | C07_5_PLACES | C07_5_KEY)
# repair2/k1b-view-side (design K1 line B, shape V; the designer's answer 1 (a) of 2026-12-22): the four questions a
# loader asks about files, of one object (file_view: the interface and its records), the view of a side of git that
# answers them from git's objects and writes nothing (cli_side_view, over cli_side_objects' one reader of objects), and
# what a side takes from this machine (host). On lines of their own: other lines of the round add to the list above
SIDE_VIEW = {"file_view", "host", "cli_side_view", "cli_side_objects"}
EXPECTED_MODULES = EXPECTED_MODULES | SIDE_VIEW


def test_package_modules_are_allowlisted():
    pkg = Path(__file__).resolve().parent.parent / "src" / "headrace"
    found = {p.relative_to(pkg).with_suffix("").as_posix() for p in pkg.rglob("*.py")}
    assert found == EXPECTED_MODULES, f"added: {sorted(found - EXPECTED_MODULES)}; missing: {sorted(EXPECTED_MODULES - found)}"


def test_guard_from_env_uses_neutral_variable(tmp_path, monkeypatch):
    from headrace import mcp_server
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path))
    guard = mcp_server.create_guard_from_env()
    assert guard.project_path.resolve() == tmp_path.resolve()
    assert not hasattr(mcp_server, "create_unified_gate")


def test_guard_from_env_defaults_to_cwd(tmp_path, monkeypatch):
    from headrace import mcp_server
    monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert mcp_server.create_guard_from_env().project_path.resolve() == tmp_path.resolve()


def test_cli_visualize_sources():
    """--source accepts scan (this tool's scan results, the default) and graph-json; values derived from the old name are no longer accepted"""
    import pytest
    from headrace.cli import create_parser
    parser = create_parser()
    assert parser.parse_args(["visualize", "--source", "graph-json"]).source == "graph-json"
    assert parser.parse_args(["visualize", "--source", "scan"]).source == "scan"
    assert parser.parse_args(["visualize"]).source == "scan"
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["visualize", "--source", "guard"])
    assert exc.value.code == 2
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "--source scan" in readme.replace("\\", "") and "--source guard" not in readme
    changelog = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "the value `guard` of `visualize --source` becomes `scan`" in changelog


def test_public_exports():
    import headrace as pkg
    for name in ("GraphJsonReader", "GraphJsonVisualizer", "create_visualization_from_graph_json"):
        assert name in pkg.__all__ and hasattr(pkg, name)
