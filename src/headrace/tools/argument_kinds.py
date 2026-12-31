"""What a row of the table of tool arguments is made of (stage S3 of the structure plan): the kinds of argument, the
unusable cases of each kind, the forms in which a case is answered, the sentences of those answers, and the two row
types, Argument (one argument of one tool) and Tool (what a tool does with its arguments as a whole). Since Q6 (the
designer's answer of 2026-11-24, the lead's rulings of 2026-11-25) a tool has a kind (verdict or data) and a path
argument a path kind, and the cells of a path case follow from the two (path_cells).

The rows themselves are in tools.argument_rows; tools.argument_resolver derives the input schemas from them and
resolves every tool's arguments by them. This module and those two are the MCP layer's own (src/headrace/tools/**): the
tools, the server and the tests import them, nothing below the MCP layer does."""
from typing import Any, Dict, NamedTuple, Optional, Tuple

from ..sync import HEADRACE_DIR

# ---------- The kinds of argument, with the JSON type each is declared as ----------
PATH, FILE, NAME_OR_PATH = "project path", "project file", "name or path"
CONTENT, TEXT, NAME, CHOICE, NUMBER, FLAG, NAMES = "content", "text", "name", "choice", "number", "flag", "names"
PATH_KINDS = (PATH, FILE, NAME_OR_PATH)
JSON_TYPES = {PATH: "string", FILE: "string", NAME_OR_PATH: "string", CONTENT: "string", TEXT: "string",
              NAME: "string", CHOICE: "string", NUMBER: "integer", FLAG: "boolean", NAMES: "array"}

# ---------- The unusable cases (stage S0's list): by kind, see Argument.cases ----------
OUTSIDE_RELATIVE, OUTSIDE_ABSOLUTE, NUL, DIRECTORY = "outside, relative", "outside, absolute", "NUL", "directory"
# A name the file system refuses for the name alone (AZL-34: utils.refused_name, a component or the whole path longer
# than it takes), answered in the form of the row's NUL cell
REFUSED_NAME = "a name the file system refuses"
# A path whose extension names no language the project checks (S0 B-7: a case of the value, of the path kinds project
# file and language name), answered as not checked, never as a pass
NO_LANGUAGE = "no project language reads it"
WRONG_TYPE, MISSING, NOT_A_CHOICE, BELOW, ABOVE, EMPTY = ("wrong type", "missing", "not a choice", "below the minimum",
                                                          "above the maximum", "empty list")

# ---------- The kinds of tool (Tool.kind) and of path argument (Argument.path_kind) ----------
# A verdict tool answers a pass or a fail (go_ahead, passed, success) with a risk score; a data tool answers counts,
# lists, diagrams, files, a status or the classification of one dependency
VERDICT, DATA = "verdict", "data"
# What a tool writes (Tool.writes, G-22), measured by tests/test_tool_writes.py: no file; only Headrace's own cache
# (.headrace/cache/, the scan cache and the size-trend history, and the cache key); a file of the project or at a
# location the call names
NOTHING, OWN_CACHE, A_FILE = "nothing", "own cache", "a file"
WRITES = (NOTHING, OWN_CACHE, A_FILE)
# What a path argument's value names: a file of the project (existing or to be written), a directory or a file of the
# project covered by the scan (default "."), a file read or written as data, or a name whose extension chooses a
# language (never a path of the file system)
PROJECT_FILE, PROJECT_DIRECTORY, DATA_FILE, LANGUAGE_NAME = (
    "project file", "project directory", "data file", "language name")

# ---------- How a case is answered ----------
# the server's argument error, the tool's own error result, a check result whose violation says the path cannot be
# used (the verdict tools' own form), a result that says no check ran (risk_level "not_checked"), or none of these: the
# value is taken as if it were usable
ARGUMENT_ERROR, TOOL_ERROR, PATH_VIOLATION, ACCEPTED = "argument error", "tool error", "path violation", "accepted"
NOT_CHECKED = "not checked"
REFUSALS = (ARGUMENT_ERROR, TOOL_ERROR, PATH_VIOLATION)

# Where an answer is made: the resolver answers only the cells made by it; the others are made after it, by the
# server before the tool runs or by the code the tool hands the value to (shared with the API and the command line)
SERVER = "the server (tools.base.validate_arguments)"
RESOLVER = "the resolver (tools.argument_resolver)"
CORE_PATH = "the check (CoreChecker.normalize_path, shared with the API)"
CORE_DIRECTORY = "the check (CoreChecker, a directory where new code is written, shared with the API)"
CORE_FILE = "the check (Headrace.check_file, shared with the API)"
CORE_REFUSED = "the check (CoreChecker._refused_name, a name the file system refuses, shared with the API)"
CORE_NOT_CHECKED = "the check (the result of a file no project language reads, shared with the API)"
NAMING_SKIPS = "the check (Headrace.naming_skips, shared with the API)"
NAMING_CHECKED = "the check (Headrace.check_naming, the extension choosing the language, shared with the API)"
LEFT_OUT_MARK = "the tool's own work (CoreChecker.left_out_mark, the mark of a source the checks leave out)"
DEPENDENCY_LAYERS = "the tool's own work (the layer of a path that names no file)"
GRAPH_READ = "the tool's own work (reading graph.json)"
IMPORT_READ = "the tool's own work (DataSync.import_graph_json, shared with the command line)"
ENFORCEMENT = "the enforcement layer (EnforcementLayer.safe_write, shared with the API)"
GENERATE_RULES = "the engine (Headrace.generate_rules raises ValueError, shared with the API)"

# ---------- The sentences ({path}: the value as given, {reason}: the file system's reason, {value}: the value) ----
# Where a sentence is made elsewhere (utils, the core, the enforcement layer, the engine), it stays a literal there,
# shared with the command line and the API, and its template here is held to the answer by the conformance suite
# (test_the_sentence_today_is_the_one_the_cell_states, which matches each template whole)
INVALID_ARGUMENTS = "invalid arguments: {problems}"
OUTSIDE = "path is outside the project directory: {path}"
EMPTY_PATH = "path is empty"
INVALID_PATH = "invalid path: {reason}"
TARGET_NUL = "target contains a NUL character"
NOT_A_FILE = "not a file: {path}"
CANNOT_READ = "cannot read file: {path} ({reason})"
A_DIRECTORY = "path is a directory, not a file: {path}"
# A path under a file (the reason of the core, core_scope, in the sentence of INVALID_PATH)
UNDER_A_FILE = "invalid path: parent path {parent} is a file, not a directory"
GRAPH_MISSING = "graph.json does not exist: {path}"
FILE_MISSING = "file does not exist: {path}"
NOT_CODE = ("only code files can be written: {path} is not a code file (determined by extension, the same rule as the "
            "checks); to write other file types, a person must add the extensions to .headrace/enforcement.json, for "
            'example "safe_write": {"allow_extensions": [".md"]}')
# The sentences of sync_export's export location rule (argument_resolver.export_problem builds its answers from them)
EXPORT_BASELINE = "cannot overwrite the baseline (headrace baseline writes it): {path}"
EXPORT_UNDER = "export location must be under " + HEADRACE_DIR + "/: {path}"
EXPORT_JSON = "export file must end in .json: {path}"
EXPORT_ENFORCEMENT = "cannot overwrite the enforcement layer configuration: {path}"
EXPORT_CACHE = "cannot export to the cache directory " + HEADRACE_DIR + "/cache/: {path}"
EXPORT_EXTERNAL = ("cannot export to the place the external graph.json is read from: {path} "
                   "(Headrace's own export goes to .headrace/graph.json)")
# What an accepted answer holds (a text of its JSON): check_naming's names checked with no note; what a not-checked
# answer holds
NAMES_CHECKED = '"skipped_checks": []'
NOT_CHECKED_MARK = '"risk_level": "not_checked"'
# The sentences of the server's argument errors, by case ({name}: the argument; tools.base builds them from these)
ARGUMENT_SENTENCES = {WRONG_TYPE: "argument {name} should be {expected}, got {actual}",
                      MISSING: "missing required argument: {name}",
                      NOT_A_CHOICE: "argument {name} must be one of: {choices}",
                      BELOW: "argument {name} must not be less than {minimum}",
                      ABOVE: "argument {name} must not be greater than {maximum}",
                      EMPTY: "argument {name} must have at least {count}"}  # {count}: "1 item", "2 items"

# ---------- The failure forms of a tool error ----------
ERROR_ONLY = "error"  # {"error": sentence}
SYNC_FAILURE = "sync failure"  # success false, error, message, nodes_synced 0, edges_synced 0
SYNC_FAILURE_NO_DATA = "sync failure, no data"  # the same with has_data false
SAFE_WRITE_REJECTED = "safe_write rejected"  # the layout mcp.safe_write:invalid (success false, error, action)
# The layout of a path the enforcement layer refuses (api.safe_write:rejected, then mcp.safe_write's skipped_checks):
# the keys of safe_write's answer to a NUL character, for the path the resolver refuses in its place (AZL-34)
SAFE_WRITE_PATH_REJECTED = "safe_write path rejected"
NOT_ALLOWED = "not allowed"  # success false, error


class Answer(NamedTuple):
    """One cell: how one case of one argument is answered today. sentence: the error's sentence (a template, see
    above), for a tool error or a path violation; made_by: where the answer is made; shape: the failure form when it
    is not the tool's own; fact: for an answer that differs from the one the conformance suite demands, what it is (the
    reason of the suite's named exception); applies: for a case a row's value meets only when it is read one way,
    when that is"""
    form: str
    sentence: str = ""
    made_by: str = SERVER
    shape: Optional[str] = None
    fact: str = ""
    applies: str = ""


class Tool(NamedTuple):
    """What a tool does with its arguments as a whole: name; failure, the form of its tool errors (every tool validates
    a mapping of arguments against its schema, in a direct call too, A-6d of 2026-11-24); refuses_no_mapping, whether a
    direct call whose arguments are no mapping is answered with the argument error (the four tools that validated
    before A-6d), not with the exception the tool's first read of them raises; lists_required, whether the schema
    writes "required" when no argument is required; kind, VERDICT or DATA (Q6: how its path arguments answer an
    unusable path); writes, what a call writes (NOTHING, OWN_CACHE or A_FILE), from which its annotations in tools/list
    derive"""
    name: str
    writes: str
    kind: str = DATA
    failure: str = ERROR_ONLY
    refuses_no_mapping: bool = False
    lists_required: bool = False

    def may_start_a_program(self) -> bool:
        """Whether a call may start the program the rules name (the second opinion): every verdict entry point of the
        result table asks it, so a tool with one (mcp.<tool>, mcp.<tool>.<form>) may"""
        from ..core_result_fields import ENTRY_POINTS, VERDICT
        return any(entry.kind == VERDICT and entry.name.startswith("mcp.")
                   and entry.name[len("mcp."):].split(".")[0] == self.name for entry in ENTRY_POINTS)

    def annotations(self) -> Dict[str, bool]:
        """MCP's tool annotations in tools/list (G-22), in the specification's meaning: readOnlyHint (the tool does
        not modify its environment) exactly for a tool that writes nothing; destructiveHint (false: the tool performs
        only additive updates) exactly for a tool that writes a file, since each replaces an existing one (safe_write
        the file's content, sync_export and sync_auto the graph.json export); openWorldHint (true: the tool may
        interact with an open world of external entities; the specification's default when it is missing) exactly
        for a tool that may start the program the rules name, in a process where the host has enabled external
        commands for a project: what that program reaches is not known. Every other reach is the project's files and
        this machine (tests/test_tool_open_world.py holds that no module opens a network connection)"""
        from ..core_second_opinion_host import enabled_projects
        return {"readOnlyHint": self.writes == NOTHING, "destructiveHint": self.writes == A_FILE,
                "openWorldHint": self.may_start_a_program() and bool(enabled_projects())}


# The keys of a property's schema, as a row may order them (Argument.layout)
SCHEMA_KEYS = ("type", "items", "enum", "minItems", "default", "minimum", "maximum", "description")
NO_DEFAULT = object()

# Present values an argument takes as absent (Argument.absent): None, or any falsy value ("", [], None) and a string of
# blanks (Q6 row b)
ONLY_MISSING, NONE_ABSENT, FALSY_ABSENT = (), (None,), "falsy"
EXPORT_LOCATION = "export location"  # the rule of sync_export's output_path (argument_resolver.export_problem)


class Argument(NamedTuple):
    """One row: one argument of one tool.

    tool, name, kind, description; required; default (NO_DEFAULT: an absent argument stays absent; the schema states
    it when layout holds "default"); choices and choices_from (where the program's own list of choices comes from);
    minimum, maximum, min_items; layout, the order of the keys of its schema; answers, the cell of each unusable case
    of its kind (cases) (a direct call is validated as the server validates it, A-6d, so no value has an answer only
    a direct call gets); path_kind, what a path argument's value names (Q6: with the tool's kind, the cells of its
    path cases, path_cells; one reading for every path, a backslash a separator); and how its value is resolved:
    absent (present values taken as absent), accepts_unread (a project path
    the scan does not cover is taken when it holds unread source files), rule (a further rule of the value),
    checked_file (it names the file a checking tool checks: mcp_roots.PATH_ARGUMENTS), rerooted (a path in the same
    nested checkout as the checked file is re-rooted with it: mcp_roots.REROOTED_WITH)"""
    tool: str
    name: str
    kind: str
    description: str
    required: bool = False
    default: Any = NO_DEFAULT
    choices: Optional[Tuple] = None
    choices_from: str = ""
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    min_items: Optional[int] = None
    layout: Tuple[str, ...] = ("type", "description")
    answers: Dict[str, Answer] = {}
    absent: Any = ONLY_MISSING
    path_kind: Optional[str] = None
    accepts_unread: bool = False
    rule: Optional[str] = None
    checked_file: bool = False
    rerooted: bool = False

    @property
    def key(self) -> str:
        return f"{self.tool}.{self.name}"

    @property
    def cases(self) -> Tuple[str, ...]:
        """The unusable cases of the row's kind (stage S0's list)"""
        return cases(self.kind, self.required, self.minimum, self.maximum, self.min_items, self.path_kind)

    @property
    def schema(self) -> Dict:
        """The row's property in the input schema, its keys in the order of layout"""
        values = {"type": JSON_TYPES[self.kind], "items": {"type": "string"} if self.kind == NAMES else None,
                  "enum": list(self.choices) if self.choices is not None else None, "minItems": self.min_items,
                  "default": self.default, "minimum": self.minimum,
                  "maximum": self.maximum, "description": self.description}
        return {key: values[key] for key in self.layout}

    def answer(self, case: str) -> Answer:
        """The cell of a case"""
        return self.answers[case]


def cases(kind: str, required: bool, minimum=None, maximum=None, min_items=None, path_kind=None) -> Tuple[str, ...]:
    """The unusable cases of a kind: a value of the wrong type, a missing required one, and by kind a path outside the
    project (relative and absolute), a NUL character, a name the file system refuses, a directory where a file is
    meant, a path no project language reads (path kinds project file and language name), a value outside the choices,
    a number out of bounds, an empty list"""
    found = [WRONG_TYPE] + ([MISSING] if required else [])
    if kind in (PATH, FILE):
        found += [OUTSIDE_RELATIVE, OUTSIDE_ABSOLUTE, NUL, REFUSED_NAME] + ([DIRECTORY] if kind == FILE else [])
        found += [NO_LANGUAGE] if path_kind in (PROJECT_FILE, LANGUAGE_NAME) else []
    if kind == NAME_OR_PATH:
        found += [OUTSIDE_ABSOLUTE, NUL, REFUSED_NAME]  # ../x is a relative import, a name the argument takes
    if kind == CHOICE:
        found.append(NOT_A_CHOICE)
    if kind == NUMBER:
        found += ([BELOW] if minimum is not None else []) + ([ABOVE] if maximum is not None else [])
    if kind == NAMES and min_items:
        found.append(EMPTY)
    return tuple(found)


def server_answers(kind: str, required: bool, minimum=None, maximum=None, min_items=None) -> Dict[str, Answer]:
    """The cells of the cases the input schema rules out: the server's argument error, its sentence by case"""
    return {case: Answer(ARGUMENT_ERROR, INVALID_ARGUMENTS.format(problems=ARGUMENT_SENTENCES[case]))
            for case in cases(kind, required, minimum, maximum, min_items) if case in ARGUMENT_SENTENCES}


# The sentence of each case of confinement (one per kind of error, Q6 row d)
_CONFINEMENT = {OUTSIDE_RELATIVE: OUTSIDE, OUTSIDE_ABSOLUTE: OUTSIDE, NUL: INVALID_PATH, REFUSED_NAME: INVALID_PATH}
_IN_THE_CHECK = {OUTSIDE_RELATIVE: CORE_PATH, OUTSIDE_ABSOLUTE: CORE_PATH, NUL: CORE_PATH, REFUSED_NAME: CORE_REFUSED}


def path_cells(tool_kind: str, path_kind: str) -> Dict[str, Answer]:
    """The cells of the path cases of a row, from the kind of its tool and its own path kind (the matrix of the Q6
    design, section 2): a language name is never refused (its names are checked, a directory and a path of no project
    language are not checked); a verdict tool's project file is answered in the check's result; a data tool's path is
    the resolver's tool error, a project file of a data tool also for a directory, a path of no project language
    carrying the not-checked mark; a verdict tool's project directory (check_project) is answered in its result too,
    for the four cases of confinement. A data file's directory is its reader's own sentence, a cell of its row"""
    if path_kind == LANGUAGE_NAME:
        named = {case: Answer(ACCEPTED, NAMES_CHECKED, NAMING_CHECKED) for case in _CONFINEMENT}
        return {**named, **{case: Answer(NOT_CHECKED, NOT_CHECKED_MARK, NAMING_SKIPS) for case in (DIRECTORY, NO_LANGUAGE)}}
    if tool_kind == VERDICT and path_kind == PROJECT_DIRECTORY:  # check_project: its path cases in its result
        return {case: Answer(PATH_VIOLATION, sentence, _IN_THE_CHECK[case]) for case, sentence in _CONFINEMENT.items()}
    if tool_kind == VERDICT:
        return {**{case: Answer(PATH_VIOLATION, sentence, _IN_THE_CHECK[case]) for case, sentence in _CONFINEMENT.items()},
                DIRECTORY: Answer(PATH_VIOLATION, A_DIRECTORY, CORE_DIRECTORY),
                NO_LANGUAGE: Answer(NOT_CHECKED, NOT_CHECKED_MARK, CORE_NOT_CHECKED)}
    cells = {case: Answer(TOOL_ERROR, sentence, RESOLVER) for case, sentence in _CONFINEMENT.items()}
    if path_kind == PROJECT_FILE:
        cells.update({DIRECTORY: Answer(TOOL_ERROR, A_DIRECTORY, RESOLVER),
                      NO_LANGUAGE: Answer(NOT_CHECKED, NOT_CHECKED_MARK, LEFT_OUT_MARK)})
    return cells
