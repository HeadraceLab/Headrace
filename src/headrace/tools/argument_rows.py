"""The table of tool arguments (stage S3 of the structure plan): one row per argument of each MCP tool (ROWS) and one
per tool (TOOLS). The input schemas are derived from it and every tool obtains its arguments through it
(tools.argument_resolver); the conformance suite reads it (tests/conformance/tool_arguments.py).

Each row states, for each unusable case of its kind, the form in which it is answered today (argument_kinds.Answer).
Since Q6 (the designer's answer of 2026-11-24, the lead's rulings of 2026-11-25) the cells of a path case are derived
from the kind of the tool (Tool.kind) and the path kind of the argument (Argument.path_kind) by
argument_kinds.path_cells: a verdict tool answers an unusable path in its own result, a data tool with the resolver's
tool error, a language name is never refused. A row writes a cell over the derived ones only for a fact (corrected
7.1-3): check_file's file finding for a directory (since Q12 of 2026-11-27 no longer for a name the file system
refuses), safe_write's refusal form, check_dependency.target's own sentence for a NUL character, the data-file
readers' own sentence for a directory. The resolver confines a path itself exactly when its
tool is a data tool (the row's outside cells are then the resolver's)."""
import json
from typing import Dict, NamedTuple, Tuple

from ..core_findings_texts import EXPLANATIONS
from ..graph_json import DEFAULT_GRAPH_JSON, DEPENDENCY_RELATIONS, TITLE_MAX_LENGTH
from ..layer_graph_infer import DEFAULT_LAYERS_FROM, LAYERS_FROM
from ..rule_ui import RuleUI
from ..trend import DEFAULT_LIMIT, HISTORY_LIMIT
from ..visualization import DIAGRAM_MAX_NODES
from .argument_kinds import (
    A_FILE, NOTHING, OWN_CACHE, CHOICE, CONTENT, CORE_FILE, DATA_FILE, DIRECTORY, ENFORCEMENT, EXPORT_LOCATION, EXPORT_UNDER,
    FALSY_ABSENT, FILE, FILE_MISSING, FLAG, GRAPH_MISSING, GRAPH_READ, IMPORT_READ, INVALID_PATH, LANGUAGE_NAME, NAME,
    NAMES, NAME_OR_PATH, NO_LANGUAGE, NOT_A_FILE, NOT_CODE, NUL, NUMBER, OUTSIDE, OUTSIDE_ABSOLUTE, OUTSIDE_RELATIVE,
    PATH, PATH_VIOLATION, PROJECT_DIRECTORY, PROJECT_FILE, REFUSED_NAME, RESOLVER, SAFE_WRITE_PATH_REJECTED,
    SAFE_WRITE_REJECTED, SYNC_FAILURE, SYNC_FAILURE_NO_DATA, TARGET_NUL, TEXT, TOOL_ERROR, VERDICT, Answer, Argument,
    Tool, path_cells, server_answers,
)

# The program's own values the rows state (the tools import them from here)
SUGGESTIONS_DEFAULT_LIMIT = 50
# The failing files check_project's summary lists, those of highest risk (ruling P3: the default of
# suggest_refactoring.limit)
PROJECT_SUMMARY_FILES = SUGGESTIONS_DEFAULT_LIMIT
BENCHMARK_MAX_ITERATIONS = 100
BENCHMARK_DEFAULT_ITERATIONS = 5
MAX_NODES_BOUND = 1000  # the bound of max_nodes of the three diagram tools
GRAPH_DEFAULT_MAX_NODES = 50
DEFAULT_DEPENDENCY_TITLE = "Project dependency graph"
DEFAULT_GRAPH_TITLE = "Dependencies"

# The tools, in the order of get_all_tools(), with what a call writes (G-22: NOTHING, OWN_CACHE or A_FILE, measured
# by tests/test_tool_writes.py) and their kind (Q6 column 1: seven verdict tools, twenty data tools)
TOOLS: Tuple[Tool, ...] = (
    Tool("scan_project", OWN_CACHE, refuses_no_mapping=True, lists_required=True),
    Tool("check_new_code", OWN_CACHE, VERDICT), Tool("check_file", OWN_CACHE, VERDICT),
    Tool("check_project", OWN_CACHE, VERDICT),  # the designer's answer 14: it scans, so it writes the scan cache
    Tool("pre_flight_check", OWN_CACHE, VERDICT), Tool("check_naming", NOTHING, VERDICT),
    Tool("check_dependency", OWN_CACHE),
    Tool("suggest_refactoring", OWN_CACHE, refuses_no_mapping=True, lists_required=True),
    Tool("generate_rules", OWN_CACHE, lists_required=True), Tool("explain_violation", NOTHING),
    Tool("analyze_architecture", OWN_CACHE, lists_required=True),
    Tool("visualize_dependencies", OWN_CACHE, refuses_no_mapping=True), Tool("visualize_cycles", OWN_CACHE),
    Tool("dependency_report", OWN_CACHE, refuses_no_mapping=True), Tool("benchmark", OWN_CACHE),
    Tool("graph_json_visualize", NOTHING), Tool("graph_json_cycles", NOTHING), Tool("graph_json_edge_types", NOTHING),
    Tool("sync_export", A_FILE, failure=SYNC_FAILURE), Tool("sync_import", NOTHING, failure=SYNC_FAILURE_NO_DATA),
    Tool("sync_status", NOTHING), Tool("sync_auto", A_FILE),
    Tool("enforcement_check", OWN_CACHE, VERDICT), Tool("safe_write", A_FILE, VERDICT, failure=SAFE_WRITE_REJECTED),
    Tool("enforcement_status", NOTHING), Tool("enforcement_config", NOTHING),
    Tool("scan_trend", NOTHING, lists_required=True),
)
TOOL_BY_NAME: Dict[str, Tool] = {tool.name: tool for tool in TOOLS}
# A tool the server's instructions name in no project, as a stated fact with its reason (the designer's answer of
# 2026-11-29 on the directory tool, item 5: "In none"); tests/test_project_tools.py holds every project's text to it
NOT_NAMED_IN_INSTRUCTIONS: Dict[str, str] = {
    "check_project": "the tool list describes the tool where an agent looks for tools; the 1,500 characters of the "
                     "instructions are for what an agent cannot learn from the list (name the deviations, not the "
                     "defaults)"}

# ---------- The facts a row writes over the derived cells (corrected 7.1-3) ----------
_REFUSAL_FORM = ("safe_write answers the case '{case}' in its refusal form (success false, action rejected, risk 100, "
                 "isError true), a tool error, not in the verdict form of the other verdict tools (corrected 7.1-4; "
                 "its violations wait for Q8 (b))")
# safe_write hands its path to the enforcement layer, which refuses it (a name the file system refuses: the resolver's
# _unrefused step, corrected 7.1-10); a path of no project language is refused by its write policy, never a pass
WRITE_REFUSED = {
    **{case: Answer(TOOL_ERROR, sentence, ENFORCEMENT, fact=_REFUSAL_FORM.format(case=case))
       for case, sentence in ((OUTSIDE_RELATIVE, OUTSIDE), (OUTSIDE_ABSOLUTE, OUTSIDE), (NUL, INVALID_PATH))},
    REFUSED_NAME: Answer(TOOL_ERROR, INVALID_PATH, RESOLVER, shape=SAFE_WRITE_PATH_REJECTED,
                         fact=_REFUSAL_FORM.format(case=REFUSED_NAME)),
    DIRECTORY: Answer(TOOL_ERROR, NOT_CODE, ENFORCEMENT, fact=_REFUSAL_FORM.format(case=DIRECTORY) + ", and with its "
                      "write policy's sentence, not 'path is a directory, not a file' (ruling 9 of 2026-11-25)"),
    NO_LANGUAGE: Answer(TOOL_ERROR, NOT_CODE, ENFORCEMENT)}
# check_file answers as the API's Headrace.check_file (ruling 9 of 2026-11-25); a name the file system refuses takes the
# derived cell, the path violation of every verdict tool (the designer's answer Q12 of 2026-11-27, replacing ruling 3)
CHECKED_FILE = {
    DIRECTORY: Answer(PATH_VIOLATION, NOT_A_FILE, CORE_FILE, fact="check_file answers a directory with the API's file "
                      "finding 'not a file: <path>' (risk 100), not with the path violation 'path is a directory, not a "
                      "file: <path>' (ruling 9 of 2026-11-25)")}


# When check_dependency.target is read as a path, so that a name the file system refuses is refused
_TARGET_AS_PATH = ("a target read as a path (a / or \\ and no leading ., from a source whose language does not read it "
                   "as an import); a bare name or a relative import is a name, not a path, and is taken as such")


def argument_row(tool: str, name: str, kind: str, description: str, cells: Dict[str, Answer] = None, **facts) -> Argument:
    """A row: the server's cells for the cases the schema rules out, the cells of its path cases derived from the two
    kinds (path_cells), then the row's own cells (its facts)"""
    answers = server_answers(kind, facts.get("required", False), facts.get("minimum"), facts.get("maximum"),
                             facts.get("min_items"))
    if facts.get("path_kind"):
        answers.update(path_cells(TOOL_BY_NAME[tool].kind, facts["path_kind"]))
    return Argument(tool, name, kind, description, answers={**answers, **(cells or {})}, **facts)


# ---------- Descriptions shared by several rows ----------
_FILE_PATH_FOR_NEW_CODE = "Path of the file the code will be written to (relative to the project root)"
_CODE = "The code to check"
_FILE_TO_WRITE = "Path of the file to write (relative to the project root)"
_CONTENT = "The complete file content to write"
_GRAPH_JSON_PATH = f"Path of graph.json relative to the project root; default {DEFAULT_GRAPH_JSON.as_posix()}"
_DIAGRAM_PATH = ("A directory or a file of the project (relative to the project root): the diagram holds the files under "
                 "it and the files they import directly")
_DIAGRAM_MAX_NODES = (f"The most files drawn one node each (1 to {MAX_NODES_BOUND}); a diagram of more files is drawn per "
                      "directory")
_TITLE = f"Diagram title (single line, at most {TITLE_MAX_LENGTH} characters)"
_DETAIL_LAYOUT = ("type", "enum", "default", "description")
_SHOWN = ("type", "description", "default")
_BOUNDED = ("type", "description", "default", "minimum", "maximum")


def _diagram_rows(tool: str) -> Tuple[Argument, ...]:
    return (argument_row(tool, "path", PATH, _DIAGRAM_PATH, default=".", absent=FALSY_ABSENT,
                         path_kind=PROJECT_DIRECTORY),
            argument_row(tool, "max_nodes", NUMBER, _DIAGRAM_MAX_NODES, minimum=1, maximum=MAX_NODES_BOUND,
                default=DIAGRAM_MAX_NODES, layout=_BOUNDED))


def _graph_json_path(tool: str) -> Argument:
    return argument_row(tool, "graph_json_path", FILE, _GRAPH_JSON_PATH,
               {DIRECTORY: Answer(TOOL_ERROR, GRAPH_MISSING, GRAPH_READ)},
               default=DEFAULT_GRAPH_JSON, absent=FALSY_ABSENT, path_kind=DATA_FILE)


ROWS: Tuple[Argument, ...] = (
    argument_row("scan_project", "detail", CHOICE, "The summary (default: counts, directories and the largest files) or the full "
        "scan results (every file, function, class, and import)", choices=("summary", "full"), default="summary",
        layout=_DETAIL_LAYOUT),
    argument_row("scan_project", "path", PATH, "A directory or a file of the project (relative to the project root): the result "
        "covers the files under it", default=".", absent=FALSY_ABSENT, path_kind=PROJECT_DIRECTORY, accepts_unread=True),
    argument_row("check_new_code", "file_path", FILE, _FILE_PATH_FOR_NEW_CODE, required=True, path_kind=PROJECT_FILE,
        checked_file=True),
    argument_row("check_new_code", "code", CONTENT, _CODE, required=True),
    argument_row("check_file", "file_path", FILE, "File path (relative to the project root)", CHECKED_FILE, required=True,
        default="", path_kind=PROJECT_FILE, checked_file=True),
    argument_row("check_file", "known", FLAG, "Also list the findings the project's baseline knows (known_violations), for "
        f"example to pay off the debt of this file (optional, default {json.dumps(False)})", default=False),
    argument_row("check_project", "path", PATH, "A directory or a file of the project (relative to the project root): the "
        "verdict of the files under it", default=".", absent=FALSY_ABSENT, path_kind=PROJECT_DIRECTORY, checked_file=True),
    argument_row("check_project", "detail", CHOICE, "The summary (default: the verdict, the counts, the notes and the "
        f"{PROJECT_SUMMARY_FILES} files of highest risk that do not pass) or the full result (every file, and the new "
        "and worsened findings, the findings that count)", choices=("summary", "full"), default="summary",
        layout=_DETAIL_LAYOUT),
    argument_row("pre_flight_check", "file_path", FILE, _FILE_PATH_FOR_NEW_CODE, required=True, path_kind=PROJECT_FILE,
        checked_file=True),
    argument_row("pre_flight_check", "code", CONTENT, _CODE, required=True),
    argument_row("check_naming", "code", CONTENT, _CODE, required=True, default=""),
    argument_row("check_naming", "file_path", FILE, "File path (optional; selects the language by extension; the project "
        "language is used when omitted). A path whose names check_new_code does not check (no language the project checks, "
        "generated code, a file outside scope, exempt from naming, ignored by .gitignore or ignore_patterns, under a "
        "directory the scan skips, or minified) gives no violations and the reason in skipped_checks, as check_new_code gives it",
        default="", path_kind=LANGUAGE_NAME),
    argument_row("check_dependency", "source", FILE, "Source file path (relative to the project root)", required=True,
        default="", path_kind=PROJECT_FILE, checked_file=True),
    argument_row("check_dependency", "target", NAME_OR_PATH, "Target: a module name, a relative import, or a file path inside "
        "the project; from a C++ source, an include as written (\"x.h\", <x>, or bare: x/y.h, y.h) or as the scan "
        "records it (local:x.h, system:x); from an R source, a package (DBI), pkg::name, or a file as source() names "
        "it (ui.R)",
        {OUTSIDE_ABSOLUTE: Answer(TOOL_ERROR, OUTSIDE, RESOLVER), NUL: Answer(
            TOOL_ERROR, TARGET_NUL, RESOLVER, fact="check_dependency answers a NUL character in target with 'target "
            "contains a NUL character', not with the 'invalid path: <reason>' of the other path arguments"),
         REFUSED_NAME: Answer(TOOL_ERROR, INVALID_PATH, RESOLVER, applies=_TARGET_AS_PATH)},
        required=True, default="", rerooted=True),
    argument_row("suggest_refactoring", "limit", NUMBER, "The most suggestions to show (0 for all)", minimum=0,
        default=SUGGESTIONS_DEFAULT_LIMIT, layout=("type", "minimum", "default", "description")),
    argument_row("suggest_refactoring", "path", PATH, "A directory or a file of the project (relative to the project root): the "
        "suggestions for the files under it (a file cycle when one of its files is under it; layer cycles always)",
        default=".", absent=FALSY_ABSENT, path_kind=PROJECT_DIRECTORY),
    argument_row("generate_rules", "template", CHOICE, "Rule template name (optional; headrace init --template takes the same "
        "names)", choices=tuple(template.name for template in RuleUI.TEMPLATES), choices_from="rule_ui.RuleUI.TEMPLATES",
        default=None, layout=("type", "enum", "description")),
    argument_row("generate_rules", "layers_from", CHOICE, "Where the layers come from: auto (the default: the directory names "
        "when one of the layers they give forbids another, else a proposal from the import graph), names (the directory names only) or graph (the "
        "import graph only); headrace init --layers-from takes the same values", choices=LAYERS_FROM,
        choices_from="layer_graph_infer.LAYERS_FROM", default=DEFAULT_LAYERS_FROM, layout=("type", "enum", "description")),
    argument_row("generate_rules", "proposals", FLAG, "Whether to propose, where the first check would report them, an "
        "overrides entry for test files with size findings and exemptions for vendored files with "
        "findings (default true; headrace init --no-proposals writes none)", default=True, layout=_SHOWN),
    argument_row("explain_violation", "violation_type", NAME, "Violation type (the type of each violation in check results): "
        + ", ".join(EXPLANATIONS), required=True, default=""),
    argument_row("explain_violation", "message", TEXT, "The original violation message", required=True, default=""),
    argument_row("visualize_dependencies", "title", TEXT, _TITLE, default=DEFAULT_DEPENDENCY_TITLE, layout=_SHOWN),
    *_diagram_rows("visualize_dependencies"),
    argument_row("dependency_report", "detail", CHOICE, "The full report (default: with the dependency diagram and the cycle "
        "diagram) or the summary (the statistics, the cycles, the warnings and, with several project languages, "
        "languages and subprojects, without the diagrams; max_nodes has no effect there)", choices=("full", "summary"),
        default="full", layout=_DETAIL_LAYOUT),
    *_diagram_rows("dependency_report"),
    argument_row("benchmark", "iterations", NUMBER, f"Number of iterations for each test (1 to {BENCHMARK_MAX_ITERATIONS})",
        minimum=1, maximum=BENCHMARK_MAX_ITERATIONS, default=BENCHMARK_DEFAULT_ITERATIONS, layout=_BOUNDED),
    _graph_json_path("graph_json_visualize"),
    argument_row("graph_json_visualize", "title", TEXT, _TITLE, default=DEFAULT_GRAPH_TITLE, layout=_SHOWN),
    argument_row("graph_json_visualize", "show_edge_types", FLAG, "Whether to show edge types", default=True, layout=_SHOWN),
    argument_row("graph_json_visualize", "max_nodes", NUMBER, f"Maximum number of nodes (1 to {MAX_NODES_BOUND})", minimum=1,
        maximum=MAX_NODES_BOUND, default=GRAPH_DEFAULT_MAX_NODES, layout=_BOUNDED),
    _graph_json_path("graph_json_cycles"),
    argument_row("graph_json_cycles", "relations", NAMES, "Edge types (relation) to follow in cycle detection; default "
        f"{json.dumps(list(DEPENDENCY_RELATIONS))}", min_items=1, default=list(DEPENDENCY_RELATIONS), absent=FALSY_ABSENT,
        layout=("type", "items", "minItems", "description")),
    _graph_json_path("graph_json_edge_types"),
    argument_row("sync_export", "output_path", FILE, "Output path relative to the project root; must be under .headrace/ and end "
        "in .json, and is not .headrace/external-graph.json, where the external graph.json is read from (optional)", {DIRECTORY: Answer(TOOL_ERROR, EXPORT_UNDER, RESOLVER)}, default=None,
        absent=FALSY_ABSENT, path_kind=DATA_FILE, rule=EXPORT_LOCATION),
    argument_row("sync_import", "graph_json_path", FILE, "Path of graph.json relative to the project root (optional)",
        {DIRECTORY: Answer(TOOL_ERROR, FILE_MISSING, IMPORT_READ)}, default=None, absent=FALSY_ABSENT,
        path_kind=DATA_FILE),
    argument_row("sync_auto", "force", FLAG, "Read and report the external graph.json even if it has not been updated",
        default=False, layout=_SHOWN),
    argument_row("enforcement_check", "file_path", FILE, _FILE_TO_WRITE, required=True, default="",
        path_kind=PROJECT_FILE, checked_file=True),
    argument_row("enforcement_check", "content", CONTENT, _CONTENT, required=True, default=""),
    argument_row("safe_write", "file_path", FILE, _FILE_TO_WRITE, WRITE_REFUSED, required=True, default="",
        path_kind=PROJECT_FILE, checked_file=True),
    argument_row("safe_write", "content", CONTENT, _CONTENT, required=True, default=""),
    argument_row("enforcement_config", "action", CHOICE, "Operation type; the value is get", choices=("get",), required=True,
        default="get", layout=("type", "enum", "description")),
    argument_row("scan_trend", "limit", NUMBER, f"Number of most recent snapshots to return (1 to {HISTORY_LIMIT}, default "
        f"{DEFAULT_LIMIT})", minimum=1, maximum=HISTORY_LIMIT, default=DEFAULT_LIMIT,
        layout=("type", "minimum", "maximum", "description")),
)

BY_TOOL: Dict[str, Tuple[Argument, ...]] = {tool.name: tuple(r for r in ROWS if r.tool == tool.name) for tool in TOOLS}
BY_KEY: Dict[str, Argument] = {r.key: r for r in ROWS}


class Difference(NamedTuple):
    """A difference between arguments that is no case of stage S0's list, stated for the designer (not repaired):
    what it is; attribute, the fact of the rows (or of the Tool rows) that carries it, whose rows the test derives;
    and calls that reproduce it, each (how: "server" or "direct", tool, arguments, a text the answer holds, built
    from the cells' sentences), run in the trial project of the conformance suite (tests/test_argument_rows.py)"""
    what: str
    attribute: str
    calls: Tuple[Tuple[str, str, Dict, str], ...]


# Q6 of 2026-11-24 settled the last two (an empty string, a backslash): no difference is left for the designer
DIFFERENCES: Tuple[Difference, ...] = ()
