"""The guard of design K3 (its test 7, "Shape B, the table"): a number a reader of repository text stops at is asked of
budgets.TABLE (or of repository_files.FILE_KINDS), and each row of the table is reached from a reader that hands the
record of its cut (result_notes.Cut), so that no reader cuts in silence.

What it holds today, by the names the program gives its limits (a module-level integer whose name says LIMIT, MAX,
DEPTH, BUDGET or WINDOW):
- NOT_YET_DONE: the places of the design's section 1.4 (ledger row N-88: windows of a check that end a search and say
  nothing), the literals 20000 and 64 outside the table (N-89) and the glob search's budget (K16). The readers' lines
  of the second wave take them into the table, one by one: this list only shrinks (a place taken is a red here until
  it is struck out).
- NOT_JUDGED: every other such name found on 2026-12-21, not judged by this line (many are no cut of reading at all:
  limits of presentation, of an argument, of a second opinion's process, a score's cap). A new name is a red: it is
  a row of the table, or it is added here with the reason it is no cut of reading.
The regular-expression windows of section 1.4 (`{0,200}` of the Rust lets and chains) are no named constants and
are not seen by this guard; the line that takes the dangerous-call windows names them."""
import ast
import re
from pathlib import Path

from headrace import budgets

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
LIMIT_NAME = re.compile(r"(LIMIT|MAX|DEPTH|BUDGET|WINDOW)")
NOT_YET_DONE = {
    "c_family_syntax.py:_CF_NAME_WINDOW", "checkers/dangerous_calls/cpp_values.py:_CPP_FORMAT_DEPTH",
    "checkers/dangerous_calls/csharp_values.py:_CSHARP_VALUE_LIMIT",
    "checkers/dangerous_calls/js.py:_JS_PARAMETERS_MAX", "checkers/dangerous_calls/rust.py:_RUST_CHAIN_LIMIT",
    "checkers/js_source.py:_TS_ANNOTATION_MAX", "checkers/naming.py:_RUST_MANIFEST_TARGETS_LIMIT",
    "checkers/package_names.py:STAR_DEPTH", "config_override_bases.py:_IMPORTS_LIMIT",
    "csharp_walk.py:_HOLDER_LIMIT",
    "js_aliases.py:_MAX_CONDITION_DEPTH", "rust_cfg.py:_SCOPE_DEPTH",
    "rust_globs.py:GLOB_SEARCH_BUDGET", "rust_lints.py:_FILE_LINTS_LIMIT", "rust_lints.py:_LINT_WALK_LIMIT",
    "swift_pbxproj.py:_MAX_PBXPROJ_DEPTH",
    "ts_report.py:_MODIFIER_WINDOW",
}
# (core_second_opinion_host.py:DEFAULT_MAX_KB left: it reads its row of children.LIMITS, line K8 L1)
NOT_JUDGED = {
    "benchmark.py:MAX_ITERATIONS", "cargo_toml.py:_MAX_NESTING", "checkers/r_globals.py:MAX_VISITED",
    "checkers/regex_probe.py:MAX_CUSTOM_REGEX_CHARS", "checkers/regex_probe.py:MAX_CUSTOM_LINE_CHARS",
    "checkers/regex_probe.py:_PROBE_MAX_CHARACTERS", "checkers/regex_probe.py:_PROBE_MAX_GROUPS",
    "checkers/regex_probe.py:_PROBE_MAX_DEPTH", "checkers/regex_probe.py:_RECORDS_LIMIT",
    "checkers/unused_imports.py:STRING_ANNOTATION_MAX", "config_second_opinion.py:MAX_ARGUMENTS",
    "config_second_opinion.py:MAX_NAME", "content_hash.py:MAX_CONTENT_HASHES", "content_hash.py:CONTENT_MAX_NESTING",
    "content_hash.py:CONTENT_TOKEN_BUDGET", "content_hash.py:NO_PART_DEPTH", "core_scope.py:MAX_NAME_CHARS",
    "core_score.py:DUPLICATION_MAX_SCORE", "core_score.py:SIZE_MAX_SCORE", "core_second_opinion_answer.py:MAX_DEPTH",
    "core_second_opinion_host.py:MAX_FAILURES",
    "core_second_opinion_run_tree.py:EXTENDED_LIMIT_INFORMATION", "cpp_projects.py:_MAX_DATABASES",
    "cpp_walk_directives.py:MAX_ELIF_NEGATIONS", "cpp_walk_scan.py:_MAX_RUN",
    "csharp_references.py:MAX_REFERENCED_NAMES", "detected_languages.py:DETECTION_BUDGET",
    "detected_languages.py:CANDIDATE_LIMIT", "git_config.py:_MAX_INCLUDE_DEPTH", "git_config.py:_MAX_CONFIG_FILES",
    "gitignore_patterns.py:MAX_CHAIN_FILES", "gitignore_patterns.py:MAX_PATTERNS",
    "gitignore_patterns.py:MAX_WILDCARD_CHARS", "gitignore_patterns.py:MAX_SET_TOKENS",
    "gitignore_patterns.py:MAX_PATTERN_CHARS", "gitignore_patterns.py:MAX_FILE_BYTES",
    "gitignore_sets.py:MAX_EXPANDED_RANGE", "graph_json.py:TITLE_MAX_LENGTH", "graph_json_format.py:SHOWN_MAX_LENGTH",
    "graph_validate.py:MAX_SHOWN", "graph_validate.py:MAX_NESTING", "js_aliases.py:MAX_CHAIN",
    "js_masking.py:_JS_REGEX_MAX", "jvm_symbols.py:MAX_REFERENCED_NAMES", "mcp_input.py:MAX_NESTING",
    "mcp_server.py:INSTRUCTIONS_MAX_CHARS", "parse_isolation.py:MAX_BRACES_BEFORE_312", "r_records.py:MAX_FREE_NAMES",
    "r_records.py:MAX_FRAME_CHAIN",
    # K4 loads: the cut of a shown error message (the first line of a parse error in a refusal's words) to 200
    # characters, not a limit of what is read
    "repository_files.py:_REASON_LIMIT",
    "repository_files.py:_SAID_LIMIT", "rust_module_index.py:_MAX_HOPS",
    "source_extensions.py:MAX_LISTED", "source_extensions.py:MAX_NAMED", "swift_manifest.py:_MAX_NESTING",
    "swift_package_files.py:_MAX_FOLDER_SETS", "swift_pbxproj.py:_MAX_PBXPROJ_OBJECTS",
    "swift_records.py:MAX_REFERENCED_NAMES", "swift_records.py:_MAX_RUN", "swift_xcode.py:_MAX_GROUP_CHAIN",
    "swift_xcode.py:_MAX_PATH_LENGTH", "tools/argument_rows.py:SUGGESTIONS_DEFAULT_LIMIT",
    "tools/argument_rows.py:BENCHMARK_MAX_ITERATIONS", "tools/argument_rows.py:MAX_NODES_BOUND",
    "tools/argument_rows.py:GRAPH_DEFAULT_MAX_NODES", "tools/scan_tools.py:SUMMARY_MAX_DIRECTORIES",
    "tools/scan_tools.py:SUMMARY_MAX_FILES", "tools/scan_tools.py:SUMMARY_MAX_SUBPROJECTS",
    "tools/scan_tools.py:FOLDED_MAX_FILES", "tree_sitter_parser.py:DEFAULT_TREE_SITTER_MAX_KB",
    "trend.py:HISTORY_LIMIT", "trend.py:DEFAULT_LIMIT", "ts_worker_io.py:MAX_CONSECUTIVE_FAILURES",
    # K4 own sites: the most seconds the tree-sitter worker's timer is armed with (the bound of the setting
    # HEADRACE_TREE_SITTER_TIMEOUT), not a limit of what is read
    "ts_worker_io.py:TIMER_LIMIT_SECONDS",
    "visualization.py:DIAGRAM_MAX_NODES",
}
# the functions that hand the record of a budget's cut (budgets.say_over_budget says it, over_budget_cut makes it)
HANDS = ("say_over_budget", "over_budget_cut")


def _named_limits():
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and LIMIT_NAME.search(node.targets[0].id) and isinstance(node.value, ast.Constant) \
                    and type(node.value.value) is int:
                found.add(f"{path.relative_to(SRC).as_posix()}:{node.targets[0].id}")
    return found


def test_every_named_limit_is_asked_of_the_table_or_listed():
    found = _named_limits()
    assert sorted(found - NOT_YET_DONE - NOT_JUDGED) == [], "a new limit: a row of budgets.TABLE, or listed with why"
    assert sorted((NOT_YET_DONE | NOT_JUDGED) - found) == [], "a place taken or gone: strike it out of the list"
    assert not NOT_YET_DONE & NOT_JUDGED


def test_each_row_of_the_table_is_reached_from_a_reader_that_hands_its_cut():
    rows = {row.name: row for row in budgets.TABLE}
    handed = set()
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "budgets.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            name = getattr(node, "func", None)
            name = getattr(name, "attr", None) or getattr(name, "id", None)
            if isinstance(node, ast.Call) and name in HANDS:
                handed |= {arg.value for arg in node.args[:3] if isinstance(arg, ast.Constant) and arg.value in rows}
    # a row whose checks its reader passes (another file's symbols: budgets.symbols_of_another_file(checks=)) is
    # handed by that reader, held by tests/test_cut_producers.py
    passed = {name for name, row in rows.items() if row.checks == budgets.PASSED_BY_THE_READER}
    # a row whose bound shortens the text of a record that no check reads names its cut on that record
    # (budgets.OnTheRecord; the record's mark is held by the tests of its reader, that no check reads the keys by
    # test_no_module_reads_the_keys_a_row_marks_on_the_record below)
    marked = {name for name, row in rows.items() if isinstance(row.checks, budgets.OnTheRecord)}
    assert sorted(set(rows) - handed - passed - marked) == []


# The readings of a key that the keys of an OnTheRecord row share with other dictionaries, each reviewed: (module,
# function, key) and why it is no reading of the shortened record by a check
OTHER_READINGS = {
    ("graph_validate", "rule_problems", "function"):
        "the kinds of a graph.json node (kinds['function']), not a tree-sitter record",
    ("ts_visit", "_visit_call", "function"):
        "the walk's own test of a callee against 'require', in the worker before the answer; a callee that is not "
        "chained keeps its whole text, and a chained one has no function there (.get gives None), so a bound never "
        "changes what it reads",
}


def _in_functions(node, function="<module>"):
    """(the innermost function that holds it, node) for every node below node"""
    for child in ast.iter_child_nodes(node):
        yield function, child
        inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function
        yield from _in_functions(child, inner)


def _readings_in(tree, keys):
    """{(innermost function, key)} of every reading of one of keys in tree: a subscript by the key as a constant, or a
    .get of it (a store, such as record[key] = text, is no reading)"""
    found = set()
    for function, node in _in_functions(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) \
                and isinstance(node.slice, ast.Constant) and node.slice.value in keys:
            found.add((function, node.slice.value))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in keys:
            found.add((function, node.args[0].value))
    return found


def _readings(keys):
    """{(module, innermost function, key)} of every reading of one of keys in src (_readings_in)"""
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).with_suffix("").as_posix().replace("/", ".")
        found |= {(module,) + reading for reading in _readings_in(ast.parse(path.read_text(encoding="utf-8")), keys)}
    return found


def test_no_module_reads_the_keys_a_row_marks_on_the_record():
    """A row of OnTheRecord makes no Cut because no check reads the text it shortens (the lead's ruling (B) of
    2026-12-22). What this sees: a subscript or a .get by the key written as a constant, in any function of src. What it
    cannot see: a key held in a variable, a getattr, a record read whole (json.dumps, a copy of the dictionary) or a
    reading outside src"""
    keys = {key for row in budgets.TABLE if isinstance(row.checks, budgets.OnTheRecord) for key in row.checks.fields}
    found = _readings(keys)
    new = sorted(found - set(OTHER_READINGS))
    assert new == [], (f"a module reads a key a row of budgets.TABLE shortens on the record ({sorted(keys)}): that row "
                       "then needs a reader that hands a Cut (budgets.over_budget_cut), or the reading is reviewed "
                       f"in OTHER_READINGS: {new}")
    assert sorted(set(OTHER_READINGS) - found) == [], "a reviewed reading is gone: strike it out"


def test_the_guard_of_the_marked_keys_sees_a_reading():
    """The guard's own reading on a sample: a subscript and a .get count, a store does not"""
    import textwrap
    tree = ast.parse(textwrap.dedent("""
        def f(record):
            record["statement"] = "x"
            return record["function"], record.get("statement")
    """))
    assert _readings_in(tree, {"function", "statement"}) == {("f", "function"), ("f", "statement")}
