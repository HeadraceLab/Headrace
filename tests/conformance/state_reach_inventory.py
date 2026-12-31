"""The entry points of Headrace and the arguments that name a path, made from the program's own tables (IT-2 of the
queue: the row one-answer holds every entry point and every path it reads, so that a new one cannot be left out):

- the command line: `headrace.cli.create_parser()`, each command (each value of its `action` where it has one) and each
  argument that takes free text (no `choices`, no flag; with or without a `type`);
- the MCP tools: `headrace.tools.get_all_tools()`, each tool and each property of its schema of type string without
  `enum`;
- the Python API: `headrace.__all__`, each public callable (a class's `__init__` and public methods) and each of its
  parameters whose name says a path (PATH_WORDS);
- the environment: every `HEADRACE_*` name the source spells (`os.environ` is the server's and the hook's argument list);
- the server's start and its instructions.

Each key the program has is held by a case of conformance.state_reach (its entry and argument) or named here with its
reason in NOT_PATHS (an argument that names no path) or WITHOUT_CASE (an entry point that reads no path of the
project); tests/test_one_answer_reach.py fails for a key that is neither."""
import argparse
import ast
import functools
import inspect
import re
from pathlib import Path
from typing import Dict, Tuple

PATH_WORDS = re.compile(r"path|file|dir|root|output|project|config|target|where")  # target, where: L3 (round 2)
SRC = Path(__file__).resolve().parents[2] / "src" / "headrace"


def _free(action: argparse.Action) -> bool:
    """An argument that takes free text: no choices, a value (not a flag), with or without a type of its own (a path
    may be declared with `type=str` or a converter: L3 of round 2; a number is named in NOT_PATHS)"""
    return action.choices is None and action.nargs != 0 and \
        not isinstance(action, (argparse._HelpAction, argparse._VersionAction, argparse._SubParsersAction))


def cli_inventory() -> Dict[str, Tuple[str, ...]]:
    """"cli:<command>[ <action>]" -> the dests of its arguments that take free text"""
    from headrace.cli import create_parser
    parser = create_parser()
    commands = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    found: Dict[str, Tuple[str, ...]] = {}
    for command, sub in commands.choices.items():
        actions = [action for action in sub._actions if action.dest == "action" and action.choices]
        free = tuple(action.dest for action in sub._actions if _free(action))
        for name in ([f"cli:{command} {value}" for value in actions[0].choices] if actions else [f"cli:{command}"]):
            found[name] = free
    return found


def tool_inventory() -> Dict[str, Tuple[str, ...]]:
    """"tool:<name>" -> the properties of its schema that take free text"""
    from headrace.tools import get_all_tools
    found = {}
    for tool in get_all_tools():
        properties = tool.get_schema()["inputSchema"].get("properties", {})
        found[f"tool:{tool.get_name()}"] = tuple(key for key, value in properties.items()
                                                 if value.get("type") == "string" and "enum" not in value)
    return found


def api_inventory() -> Dict[str, Tuple[str, ...]]:
    """"api:<name>[.<method>]" -> its parameters whose name says a path, for every public callable of headrace.__all__
    that has one"""
    import headrace
    found = {}
    for name in headrace.__all__:
        obj = getattr(headrace, name)
        members = [(f"{name}.{method}", value) for method, value in inspect.getmembers(obj, callable)
                   if not method.startswith("_") or method == "__init__"] if inspect.isclass(obj) else \
            [(name, obj)] if callable(obj) else []
        for qualified, value in members:
            try:
                parameters = inspect.signature(value).parameters
            except (TypeError, ValueError):
                continue
            paths = tuple(key for key in parameters if key not in ("self", "cls") and PATH_WORDS.search(key))
            if paths:
                found[f"api:{qualified}"] = paths
    return found


def env_inventory() -> Dict[str, Tuple[str, ...]]:
    """"env:<NAME>" -> ("value",) for every HEADRACE_* name the source spells"""
    names = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and \
                    re.fullmatch(r"HEADRACE_[A-Z_]+", node.value):
                names.add(node.value)
    return {f"env:{name}": ("value",) for name in sorted(names)}


@functools.lru_cache(maxsize=None)
def inventory() -> Dict[str, Tuple[str, ...]]:
    """Every entry point -> its arguments that may name a path (the program's tables, above)"""
    return {**cli_inventory(), **tool_inventory(), **api_inventory(), **env_inventory(),
            "server:start": (), "server:instructions": ()}


TEXT = "free text that names no path"
NAME = "a name the program looks up in its own table (a template, a source of layers, a revision of git)"
CODE = "the code or content to check or write, not a path"
SPELLING = ("a path the call takes as a name inside the scan's map or the rules (no file-system look of its own: the "
            "guard's answer for the project is held by Headrace's cases)")
PART = ("a part a Headrace is built from (its scan, its checks, its writer): the project path it is given comes from the "
        "entry point that holds the case (Headrace, EnforcementLayer, DataSync, SyncManager)")
NUMBER = "a number, a switch or a list of words: no path"

# (entry, argument) -> why the argument names no path the row must put into the three ways
# NOT_PATHS counts the arguments excused as naming no path, each with its reason; an entry is added only by the lead,
# with a reason, seen by an independent look (L2).
NOT_PATHS: Dict[Tuple[str, str], str] = {
    ("cli:check", "base"): NAME, ("cli:init", "template"): NAME, ("cli:init", "layers_from"): NAME,
    ("tool:check_new_code", "code"): CODE, ("tool:pre_flight_check", "code"): CODE, ("tool:check_naming", "code"): CODE,
    ("tool:enforcement_check", "content"): CODE, ("tool:safe_write", "content"): CODE,
    ("tool:explain_violation", "violation_type"): TEXT, ("tool:explain_violation", "message"): TEXT,
    ("tool:visualize_dependencies", "title"): TEXT, ("tool:graph_json_visualize", "title"): TEXT,
    ("tool:check_naming", "file_path"): ("chooses the language of the code only, never read or refused (README: "
                                        "check_naming's file_path only chooses the language)"),
    ("tool:check_dependency", "target"): ("names a module the source would import, compared with the layers by its "
                                          "spelling; the source's directory is the case"),
    **{(f"env:{name}", "value"): NUMBER for name in (
        "HEADRACE_AUTO_SENSING", "HEADRACE_GIT_TIMEOUT", "HEADRACE_HOOK_LENIENT", "HEADRACE_LANGUAGE",
        "HEADRACE_PARSE_ISOLATION",
        "HEADRACE_PARSE_MEMORY_MB", "HEADRACE_PARSE_TIMEOUT", "HEADRACE_PLAIN", "HEADRACE_SECOND_OPINION_BUDGET",
        "HEADRACE_SECOND_OPINION_MAX_KB", "HEADRACE_SECOND_OPINION_MEMORY_MB", "HEADRACE_SECOND_OPINION_TIMEOUT",
        "HEADRACE_STRUCTURED_RESULTS", "HEADRACE_TREE_SITTER_MAX_KB", "HEADRACE_TREE_SITTER_MEMORY_MB",
        "HEADRACE_TREE_SITTER_RETRY_SECONDS", "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT", "HEADRACE_TREE_SITTER_TIMEOUT",
        "HEADRACE_TREE_SITTER_WORKERS")},
    ("env:HEADRACE_HOOKS_DIR", "value"): ("named only in the installed hooks' message of where to remove them by hand "
                                        "(hooks.py's scripts); no command reads a directory from it"),
    ("env:HEADRACE_KEY_DIR", "value"): ("the directory of the cache's keys, outside the project (a machine's place): "
                                      "no answer tells the state of a directory outside the project"),
    ("env:HEADRACE_EXTERNAL_COMMANDS", "value"): ("the host's consent, a list of items <directory>=sha256:<hex>: an "
                                                "item whose directory is not an existing one enables nothing (the "
                                                "stricter side) and is warned of (core_second_opinion_host."
                                                "enabled_items)"),
    # the lead's word of 2026-12-22 (K9 line A)
    **{(f"cli:{name}", "external_commands"): ("the value of --external-commands=sha256:<hex> (as of the API's "
                                              "argument and of the variable's item after the =) is a digest, not a "
                                              "path, so it reaches no file; the lead's word of 2026-12-22 (K9 line A)"
                                              ) for name in ("check", "report", "pre-commit")},
    **{(f"api:Headrace.{name}", key): SPELLING for name, key in (
        ("check_bytes", "file_path"), ("check_naming", "file_path"),
        ("in_scope", "file_path"), ("is_gitignored", "file_path"), ("left_out", "file_path"),
        ("left_out_of_checks", "path"), ("make_result", "file_path"), ("naming_skips", "file_path"),
        ("rules_for", "path"))},
    ("api:Headrace.__init__", "tracked_paths"): SPELLING,
    # the lead's word of 2026-12-23 (K5 line L1b)
    ("api:Headrace.__init__", "root_taken_from"): ("one of project_roots' words for what chose project_path as the "
                                                   "project root (BY_API by default), put into the record of a root "
                                                   "below a rules file: a word, not a path, so it reaches no file "
                                                   "(project_path is the argument the cases put in the three ways)"),
    ("api:ConfigManager.path_in_project", "path"): SPELLING,
    ("api:ProjectScanning.__init__", "detect_by_files"): NUMBER, ("api:ProjectScanning.map_with", "project_map"): PART,
    ("api:ProjectScanning.scanner_at", "root"): PART, ("api:ProjectScanner.__init__", "cpp_roots"): PART,
    **{(f"api:ProjectScanner.{name}", key): SPELLING for name, key in (
        ("file_language", "rel_path"), ("keep_checked", "files"), ("within_scope", "files"))},
    ("api:DataSync.is_previous_export", "path"): SPELLING, ("api:SyncManager.written", "output_path"): SPELLING,
    ("api:GraphJsonReader.resolve", "graph_json_path"): SPELLING,
    ("api:DependencyVisualizer.add_node", "file"): SPELLING,
    ("api:DependencyVisualizer.add_edge", "target"): SPELLING, ("api:CycleDetector.add_edge", "target"): SPELLING,
    ("api:DependencyChecker.allowance", "target_layer"): NAME, ("cli:benchmark", "iterations"): NUMBER,
    ("cli:trend", "limit"): NUMBER,
    **{(f"api:{name}.__init__", "file"): "a field of a result's data class, filled by the check that made it"
       for name in ("Violation", "CheckResult", "EnforcementResult")},
    **{("cli:rules schema", key): ("rules schema reads no project: a value other than the current directory, or any "
                                   "--config, is refused as a stray argument by its spelling (cli_rules_schema)")
       for key in ("path", "config")},
}
# Every checker of headrace.__all__ is a part: its parameters are names inside the scan's map, its project its caller's
for _name, _keys in {"NamingChecker": {"__init__": ("config", "project_root"), "check": ("file_path", "project_map")},
                     "DuplicationChecker": {"__init__": ("config", "project_root"),
                                            "check": ("project_map", "current_file"),
                                            "check_content": ("project_map", "current_file"),
                                            "content_applies": ("project_map", "current_file")},
                     "SizeChecker": {"__init__": ("config",), "check": ("file_path",), "check_file_lines": ("file_path",),
                                     "check_function_lengths": ("file_path",), "check_class_methods": ("file_path",),
                                     "file_thresholds": ("project",)},
                     "TestCoverageChecker": {"__init__": ("project_path", "config"),
                                             "check": ("file_path", "project_map"),
                                             "example_test_name": ("filename",), "expected_test_names": ("filename",)},
                     "DependencyChecker": {method: ("file_path",) for method in (
                         "allowance", "forbidden_layers", "layer_of")}}.items():
    for _method, _params in _keys.items():
        NOT_PATHS.update({(f"api:{_name}.{_method}", key): PART for key in _params})
NOT_PATHS.update({("api:DependencyChecker.check", key): PART for key in ("file_path", "project_map")})
NOT_PATHS.update({(f"api:DependencyChecker.{method}", "project_map"): PART for method in (
    "detect_cycles", "forbidden_package", "include_index", "layer_edges", "layer_of_import", "layers_of_import",
    "names_by_declaration", "names_workspace_package", "package_index", "unmatched_layers")})

# Entry points that read no path of the project: why no case is owed
WITHOUT_CASE: Dict[str, str] = {
    "cli:rules schema": ("prints the JSON Schema of a rules file from the program's own table and reads no project: a path other "
                         "than the current directory is refused as a stray argument by its spelling (cli_rules_schema)"),
}

# Which reasons have been RUN, not only read: the review of IT-2 (2026-12-03, REPORTS/is-it-there-2-review.md H1 and
# L8, its probe s_notpaths.py) put each of these arguments in the five ways (there, absent, mode 0, a link that leads
# nowhere, a link loop) on main and on the branch. 33 were run: 9 were read as paths and are cells of the row now
# (state_reach.NAMED), 22 answered as their reason says, 2 answered alike but their reason is untrue (RUN_UNTRUE). Every
# other reason is marked NOT_YET_RUN (queue IT-3).
RUN = frozenset({
    ("api:ConfigManager.path_in_project", "path"), ("api:DataSync.is_previous_export", "path"),
    ("api:GraphJsonReader.resolve", "graph_json_path"), ("api:Headrace.check_bytes", "file_path"),
    ("api:Headrace.check_naming", "file_path"), ("api:Headrace.in_scope", "file_path"),
    ("api:Headrace.is_gitignored", "file_path"), ("api:Headrace.left_out", "file_path"),
    ("api:Headrace.left_out_of_checks", "path"), ("api:Headrace.make_result", "file_path"),
    ("api:Headrace.naming_skips", "file_path"), ("api:Headrace.rules_for", "path"),
    ("api:ProjectScanner.file_language", "rel_path"), ("api:SyncManager.written", "output_path"),
    ("api:TestCoverageChecker.check", "file_path"), ("api:TestCoverageChecker.__init__", "project_path"),
    ("cli:init", "template"), ("cli:init", "layers_from"), ("cli:rules schema", "path"),
    ("env:HEADRACE_EXTERNAL_COMMANDS", "value"), ("env:HEADRACE_HOOKS_DIR", "value"), ("tool:check_naming", "file_path")})
RUN_UNTRUE = {
    ("tool:check_dependency", "target"): ("run: the resolver refuses it as a project path, with the state's sentence "
                                          "in the three ways, not compared by its spelling (L8; queue IT-3)"),
    ("env:HEADRACE_KEY_DIR", "value"): ("run: the cache-key warning names the state in three sentences, the verdict the "
                                      "same (L8; queue IT-3)")}
NOT_YET_RUN = "reason not yet run"


def reason_mark(key: Tuple[str, str]) -> str:
    """"run", RUN_UNTRUE's sentence, or NOT_YET_RUN for an entry of NOT_PATHS"""
    return "run" if key in RUN else RUN_UNTRUE.get(key, NOT_YET_RUN)
