"""The places of src/headrace that still write a kind of finding's name outside the table of kinds (stage S2 of the
structure plan), as conformance.finding_scan finds them, each with what it is and why it does not import the table.
Every other place that says or computes something per kind reads headrace.core_findings; a new literal of a kind's name
in a kind's context fails tests/test_conformance_findings_places.py until it reads the table or is entered here.

Kinds of place:
- PRODUCER: makes a finding of the kind (`Violation(type="...")`). The checkers are the checks layer, which cannot
  import the engine where the table is; core, core_scope, core_cycles and cli_commands write the literal as the
  checkers do, so
  that the completeness test (an AST search for the literal types of every Violation call) reads every type the
  program makes and holds it to a row.
- FOUNDATION: a list of kinds in the foundation layer, which cannot import the engine; held to the table by a test.
- NOT_A_KIND: the same word for something else (a cache field, a frame or cycle kind of a reader, a checker's name).
The checks a cut leaves short (result_notes.Cut.checks, design K3) are KIND names written by the readers that cut, in
the foundation layer: FOUNDATION, held to the table by tests/test_cut_producers.py.
"""
from typing import Dict, Tuple

PRODUCER, FOUNDATION, NOT_A_KIND = "producer", "foundation", "not a kind"
_P = "makes the finding (the checks layer cannot import the engine)"
_PE = "makes the finding (a literal type, read by the completeness test)"
_FRAME = "a frame or item kind of the language reader"

# (module relative to src/headrace, owner, kind) -> (kind of place, reason)
PLACES: Dict[Tuple[str, str, str], Tuple[str, str]] = {
    **{(module, owner, kind): (PRODUCER, _P) for module, owner, kind in (
        ("checkers/base.py", "heavy_name_error", "parse_error"),
        ("checkers/base.py", "open_conflict_error", "parse_error"),
        ("checkers/base.py", "python_parse_error", "parse_error"),
        ("checkers/base.py", "undecodable_source_error", "parse_error"),
        ("checkers/base.py", "too_complex_violation", "parse_error"),
        ("checkers/base.py", "over_cap_violation", "parse_error"),
        ("checkers/coverage_rules.py", "_probe_error", "path"),
        ("checkers/coverage_rules.py", "missing_test_violation", "test_presence"),
        ("checkers/dependency_languages.py", "r_manifest_warnings", "dependency"),
        ("checkers/dependency_packages.py", "_package_violation", "dependency"),
        ("checkers/duplication.py", "_report", "duplication"),
        ("checkers/duplication.py", "check_content", "duplicate_content"),
        ("checkers/duplication_content.py", "_content_index", "duplicate_content"),
        ("checkers/layer_pair.py", "layer_violation", "dependency"),
        ("checkers/naming.py", "_check_class_name", "naming"),
        ("checkers/naming.py", "_check_file_name", "naming"),
        ("checkers/naming.py", "_check_func_name", "naming"),
        ("checkers/naming.py", "_check_js", "naming"),
        ("checkers/naming.py", "_report_constant", "naming"),
        ("checkers/naming_languages.py", "_check_csharp", "naming"),
        ("checkers/naming_languages.py", "_check_go", "naming"),
        ("checkers/naming_languages.py", "_check_jvm", "naming"),
        ("checkers/naming_languages.py", "_check_php", "naming"),
        ("checkers/naming_languages.py", "_check_rust", "naming"),
        ("checkers/naming_languages.py", "_check_swift", "naming"),
        ("checkers/naming_languages.py", "_cpp_constants", "naming"),
        ("checkers/naming_languages.py", "_cpp_functions", "naming"),
        ("checkers/naming_languages.py", "_cpp_namespaces", "naming"),
        ("checkers/naming_languages.py", "_cpp_types", "naming"),
        ("checkers/naming_r.py", "_check_r", "naming"),
        ("checkers/naming_r.py", "_check_r_file_name", "naming"),
        ("checkers/patterns.py", "_custom", "pattern"),
        ("checkers/patterns.py", "_violation", "pattern"),
        ("checkers/r_globals.py", "_entry_finding", "implicit_global"),
        ("checkers/r_globals.py", "_finding", "implicit_global"),
        ("checkers/r_globals.py", "_hidden", "implicit_global"),
        ("checkers/r_globals.py", "_load_finding", "implicit_global"),
        ("checkers/r_structure.py", "_numbered", "naming"),
        ("checkers/r_structure.py", "_project_finding", "script_structure"),
        ("checkers/r_structure.py", "_side_effects", "side_effect"),
        ("checkers/r_structure.py", "_top_level", "script_structure"),
        ("checkers/r_structure.py", "misplaced_artifact", "artifact_placement"),
        ("checkers/r_targets.py", "targets_file_findings", "script_structure"),
        ("checkers/size.py", "_violation", "size"),
        ("checkers/unused_imports.py", "_unused_names", "unused_import"),
    )},
    **{(module, owner, kind): (PRODUCER, _PE) for module, owner, kind in (
        ("cli_commands.py", "_committed_result", "file"),
        ("core.py", "violation", "file"),
        ("core.py", "violation", "path"),
        ("core_rules_file.py", "finding", "rules_file"),
        ("core_cycles.py", "_file_finding", "dependency_cycle"),
        ("core_cycles.py", "_layer_finding", "dependency_cycle"),
        ("core_cycles.py", "_not_run_finding", "dependency_cycle"),
        ("core_scope.py", "_directory_target", "path"),
        ("core_scope.py", "_unusable_target", "path"),
        ("core_scope.py", "normalize_path", "path"),
        ("core_second_opinion.py", "violation", "second_opinion"),
    )},
    **{("language_checks.py", "R_SECTION_CHECKS", kind): (
        FOUNDATION, "the checks of the r section in the table of languages (foundation layer): the kinds whose "
                    "section is r") for kind in ("script_structure", "implicit_global", "side_effect",
                                                 "artifact_placement")},
    ("core_languages.py", "_build", "size"): (NOT_A_KIND, "the name of a family's size checker (checker_of)"),
    **{("config_family.py", "_NORMALIZE", kind): (NOT_A_KIND, "the normalizer of a section of the rules file")
       for kind in ("naming", "size", "duplication", "test_presence")},
    **{("cli_init_header.py", "ROWS", kind): (NOT_A_KIND, "the header line of a section of the rules file")
       for kind in ("naming", "size", "duplication", "test_presence")},
    **{("core_languages.py", "_SECTIONS", kind): (NOT_A_KIND, "a family checker's name and the sections it reads")
       for kind in ("size", "pattern")},
    ("core_report.py", "group_sentence", "file"): (NOT_A_KIND, "a kind of dependency cycle (file-level)"),
    ("core_report.py", "label", "file"): (NOT_A_KIND, "a kind of dependency cycle (file-level)"),
    ("core_report.py", "names_file", "file"): (NOT_A_KIND, "a kind of dependency cycle (file-level): the cycle "
                                                           "suggestion that names a file of a one-file report"),
    ("file_info.py", "entry['parse_error']", "parse_error"): (NOT_A_KIND, "a field of a scan cache entry"),
    **{("repository_files.py", owner, "rules_file"): (NOT_A_KIND, "a kind of file of the one reader of repository "
                                                                  "files (the rules file), not a kind of finding")
       for owner in ("FILE_KINDS", "kind")},
    ("scan_cache.py", "_info_from_cache", "parse_error"): (NOT_A_KIND, "a field of a scan cache entry"),
    ("tools/refactor_tools.py", "_concerns", "file"): (NOT_A_KIND, "a kind of refactoring suggestion's subject"),
    ("sync_graph.py", "_read_nodes", "file"): (NOT_A_KIND, "a node kind of graph.json"),
    ("yaml_reading.py", "(budget_kind, budget_cap)", "rules_file"): (NOT_A_KIND, "the kind of file whose read cap "
                                                                     "the rules files' YAML loader passes to the table "
                                                                     "of budgets (repair line R-E)"),
    ("graph_validate.py", "rule_problems", "file"): (NOT_A_KIND, "a node kind of graph.json"),
    ("project_map.py", "_locate_rust_files", "file"): (NOT_A_KIND, "a kind of Rust module location"),
    ("gitignore_patterns.py", "__init__", "path"): (NOT_A_KIND, "a kind of ignore pattern"),
    ("php_composer.py", "_path_repositories", "path"): (NOT_A_KIND, "a Composer repository type"),
    ("csharp_projects.py", "holds", "file"): (NOT_A_KIND, "a kind of C# project item"),
    **{(module, owner, "file"): (NOT_A_KIND, _FRAME) for module, owner in (
        ("cpp_walk_functions.py", "in_scope"), ("csharp_walk.py", "declaration"), ("csharp_walk.py", "open_block"),
        ("php_walk.py", "const_item"), ("php_walk.py", "use_item"), ("rust_walk.py", "item_position"),
        ("rust_walk.py", "pass_brackets"), ("swift_walk.py", "function"), ("swift_walk.py", "nested"),
        ("swift_walk.py", "statement"))},
}
# The checks a cut leaves short, by KIND name, in the readers that cut (the record of a cut, design K3): the foundation
# layer cannot import the engine where the table is; tests/test_cut_producers.py holds every one to the table
_CUT = "the checks a cut leaves short (result_notes.Cut.checks; the foundation layer cannot import the engine)"
PLACES.update({(module, owner, kind): (FOUNDATION, _CUT) for module, owner, kind in (
    ("budgets.py", "_IMPORTS", "dependency"), ("budgets.py", "_IMPORTS", "dependency_cycle"),
    ("repository_files.py", "_IMPORTS", "dependency"), ("repository_files.py", "_IMPORTS", "dependency_cycle"),
    ("repository_files.py", "_DECLARED", "dependency"), ("repository_files.py", "_PACKAGE_FILES", "dependency"),
    ("repository_files.py", "_PACKAGE_FILES", "duplication"), ("repository_files.py", "_PACKAGE_FILES", "test_presence"),
    ("resolution.py", "EDGE_CUT_CHECKS", "dependency_cycle"),
    # the checks a source file the project does not hold leaves short (the designer's letter 8 (a) of 2026-12-22)
    *(("repository_files.py", "NOT_HELD_CHECKS", kind) for kind in ("dependency", "duplication", "duplicate_content",
                                                                    "dependency_cycle", "naming", "pattern",
                                                                    "test_presence")),
    # the checks the vendored role of a C++ file leaves out (design K5: the decider returns its reason)
    *(("source_walk.py", "_VENDORED_CHECKS", kind) for kind in ("naming", "duplication", "duplicate_content",
                                                                  "test_presence", "pattern")),
    # the checks whose answer Python's masked text can change, by the road that reads it (design K13, line L1): the row
    # "python string nesting" of the one table of budgets, which python_syntax asks for both kinds of its cut
    ("budgets.py", "TABLE", "duplicate_content"),
    # a cut that leaves the dependency edges short (its checks name the cycles): the one predicate, which the build of
    # the results (project_map._say_edge_cuts) and the outputs that show the edges (resolution.edge_cut_notes) ask;
    # result_notes imports nothing of Headrace, so it cannot ask the table (the look's k2scan-4)
    ("result_notes.py", "leaves_edges_short", "dependency_cycle"),
    # the checks of the row "#if depth" (line K16 Qt): the answers a stack cut there can change, duplicate names for
    # C++ and Swift and, for C++, the include cycles
    ("budgets.py", "TABLE", "duplication"), ("budgets.py", "TABLE", "dependency_cycle"),
    # the checks an entry of import_roots or installed_names decided (row C07-5): the checks layer cannot import the engine
    # either
    ("checkers/stated_imports.py", "CHECKS", "dependency"), ("checkers/stated_imports.py", "CHECKS", "dependency_cycle"),
)})
# The modules of the table itself, which the scan leaves out
TABLE_MODULES = ("core_findings.py", "core_findings_texts.py", "core_findings_facts.py")
