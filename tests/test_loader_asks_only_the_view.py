"""The loader asks only the view: no module of the rules loader reaches the disk but through one object (K1 line B,
the first half of the guard of design 4.1, read from the source by the syntax tree; docstrings and comments do not
count).

The rules are white lists, closed under imports:
1. THE CLOSURE: the loader's modules (ROOTS: the modules that decide what a rule set is) and every module of the
   package they import, at module level and inside functions, relative forms included, and the modules those import,
   to the end; it stops at the modules of BOUNDARY.
2. THE BOUNDARY: the modules where the closure stops, named one by one (NAMED_STOPS) or by where they stand
   (FAMILIES: the side of the code being judged, and the host's). Each stop has its reason and the names a closure
   module may take from it; a use of any other name of it is a site. A stop's reason is one of: it reads the code
   being judged (through `code`); it is the host's (the log, git, the environment); it is a disk form of the shared
   logic that moves onto the view (design 2.5); and two named stops that are not on a rule set's road.
3. THE STANDARD LIBRARY: a closure module imports only modules of a written list that ask no file system, plus `os`
   and `posixpath` under rule 4 and `pathlib` under rule 5; the few ways of the white-listed modules to the disk or
   the process (STANDARD_ASKING: `sys.modules`, `contextlib.chdir`, logging's file handlers) are refused.
4. `os` AND `posixpath`: every use is an attribute on a closed list of names that ask nothing.
5. ATTRIBUTE CALLS: a name of PATH_QUESTIONS, a written list of the names that are a disk question on a path object
   and nothing else in this code base, is a site where it is called and where it is read from a path class uncalled;
   the list is the same on every Python, so the test gives one answer on every lane.
6. THE PERMITTED SITES: a written table, each row with its reason, the test that covers it and how many sites it
   permits; a site not in it fails, and so does a row that permits more or fewer sites than it says.

WHAT THE GUARD READS (each way has a twin test in which a stand-in loader module reaching the disk that way turns the
guard red, ASKING, and one that asks nothing and leaves it green, ASKING_NOTHING):
- `os` and `posixpath`: an attribute chain off the name (rule 4); the name read as a value anywhere (assigned,
  passed, a default, `getattr(os, ...)`); `import os as x`, `import os.path as x`, `from os import ...`; an import
  written anywhere in the module, before or after its use; the module taken as a NAME from any other module (`from
  logging import os`, `from .config import os`), and so for every module rule 3 refuses (REFUSED_MODULE_NAMES).
- A stop: a name taken from it (`from .unsearchable import presence`, renamed or not), read anywhere, called or
  passed on; the module taken (`from . import unsearchable`, `import headrace.unsearchable as u`, `import
  headrace.unsearchable` without `as`) and an attribute read off it; the module read as a value (assigned, passed,
  `getattr`); a name or the module passed on through modules of the closure (`from .first import unsearchable`,
  `first.unsearchable.presence`); a name or a module of a stop imported and never read here (a re-export).
- `host`: its names of words and the current directory (HOST_FREE) are free; any other name of it, one that looks at
  the disk (`enter`), is a site that needs a row; and `host` itself is read so that no free name, nor a function of
  host it calls, asks the disk anything but the current directory.
- The builtins `open`, `eval`, `exec`, `__import__` and `__builtins__`, read in any form where no scope binds the name:
  called, assigned, passed, a default, inside `functools.partial`.
- The standard library: an import of a module off the white list (`subprocess`, `io`, `shutil`, `ctypes`, ...), and
  the names of STANDARD_ASKING as attributes or imported names.
- A path's questions: a call of a name of PATH_QUESTIONS on any receiver (but a module's function, `ast.walk`), and a
  name of it read uncalled off `pathlib` or a name taken from it (`filter(Path.is_file, ...)`).
WHAT THE GUARD CANNOT SEE (and what holds it instead):
- A disk question asked by a name that other objects have too (`stat`, `open`, `resolve`, `replace`, `rename`,
  `match`, `group`, ...): `Path(p).stat()` and `text.replace(a, b)` are one call to the syntax tree; and so the one
  present site of that kind, `gitignore` `GitignoreIndex._source` `entry.stat(follow_symlinks=False)`, is not in the
  red list (L1's worklist names it by hand). Meant to be held by the second half of the guard (design 4.1), which is
  NOT BUILT; as designed it wraps functions of `os` only, so `DirEntry.stat` and the builtin `open` reached through
  such a name would be held by neither half today.
- A call built at run time: a name looked up by a string (`globals()[...]`, `vars(...)`, `getattr(obj, "name")` on an
  object that is not a module), a method of an object handed in from outside the closure, code in C. The second half.
- A module outside the closure (`mcp_retry`, `rule_ui`, the MCP side): not a module that decides a rule set; R-5 is
  line L6's. A root that is not on main (`_NOT_ON_MAIN_YET`) is passed over; a test fails the day one arrives, so that
  it is taken out of that list and read.
- What the stops do inside themselves: a stop is held by its own reason (the code being judged, the host's) and by
  the second half; the names a loader module takes from it are listed.

The modules the view will be (VIEW_MODULES) are named here before they exist; a module that is not there is passed
over, and so is a row of the tables that names one. Until line L1 moves the loader onto the view the main test is a
strict expected failure whose message lists every site, one `<module>:<line>: <what>` a line: L1's worklist. The day
L1 makes it pass, the mark goes (strict: an unexpected pass fails the run)."""
import ast
import os
import pathlib
import re
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"

# The modules the view is made of (design 2.2 to 2.6); none is on main yet, each is passed over while it is not there
VIEW_MODULES = ("file_view", "disk_view", "host", "view_reading", "cli_side_view", "cli_rule_set_views")

# 1. The loader's modules: the roots of the closure (design 4.1, point 1)
ROOTS = ("config", "config_files", "config_loaded_files", "config_family_files", "config_enforcement",
         "core_rules_file", "core_baseline", "baseline", "baseline_file", "gitignore", "guard", "cli_rule_sets",
         "cli_revision_rules", "cli_rule_set_results", "cli_rule_set_views", "cli_side_view", "view_reading",
         "file_view")


class Boundary(NamedTuple):
    reason: str
    names: FrozenSet[str]  # the names a closure module may take from the module; any other is a site


_GIT = "the host's: git's objects and git's program, not a file of the working tree"
_CODE = "it reads the code being judged, through `code` (design 2.3)"
_HOST = "it is the host's (the log, git, the environment)"
_DISK_FORM = ("the disk's forms of the shared logic (design 2.5): only the names that ask nothing; the questions are "
              "view_reading's over a view")
_OFF_ROAD = "not on the two rule-set roads: the names listed are the call sites, and no side's guard reaches them"

# The names the loader's modules take today from each family of stops (a new name is added with its reason)
# The core_* modules the loader does not own (the checker's side); core_rules_file, core_baseline and what they need
# (core_findings, core_second_opinion_reasons) are the loader's
# (core_second_opinion_host is the host's: a named stop)
_CHECKER_MODULES = ("core", "core_class_methods", "core_cycles", "core_scope", "core_second_opinion_lines",
                    "core_analysis_mode", "core_directory", "core_directory_counts",
                    "core_directory_listing", "core_directory_summary", "core_families", "core_function_shapes",
                    "core_language_notes", "core_languages", "core_naming", "core_not_checked", "core_report",
                    "core_result_fields", "core_result_json", "core_result_layouts", "core_result_written", "core_road",
                    "core_score", "core_second_opinion_closed", "core_second_opinion_exports",
                    "core_second_opinion_run", "core_second_opinion_run_tree", "core_shapes_python",
                    "core_shapes_swift", "core_skips", "core_unclosed")
_CHECKERS_NAMES: FrozenSet[str] = frozenset({
    "admit_custom_patterns", "check_operation", "CLASS_FINDING", "custom_patterns_line", "DependencyChecker",
    "DuplicationChecker", "entry_source", "glob_match", "ignore_pattern_matches", "in_effect", "is_range_percent",
    "language_for_path", "LANGUAGE_LABELS", "misplaced_artifact", "names_nothing", "NamingChecker",
    "normalize_rel_path", "overlaid", "OVERRIDE_SIZE_KEYS", "OverridesPattern", "path_in_scope", "PATTERN_LANGUAGES",
    "patterns_problem", "RANGE_PERCENT_BOUNDS", "RESERVED_LAYER_NAMES", "RULE", "scope_parts", "SIZE_KINDS",
    "SizeChecker", "split_patterns", "STYLE_CHECKS", "style_members", "tested_for_backtracking", "Unmeasured",
    "unread_parts", "Violation",
    "current_operation",  # a context variable: the check operation in progress (guard; the lead, section 9)
})
_CHECKER_NAMES: FrozenSet[str] = frozenset({
    "CheckResult", "CoreChecker", "FAMILY_SEVERITY", "OFF_BY_DEFAULT", "off_titles", "program_line", "protect_lines",
    "skipped_directory", "Violation"
})
_ANALYSIS_NAMES: FrozenSet[str] = frozenset({
    "_HeadraceAnalysis", "_HeadraceChecks", "_HeadraceSync", "append_snapshot", "benchmark_guard", "BenchmarkSuite",
    "build_snapshot", "DEFAULT_LAYERS_FROM", "exempt_counts"
})
_SYMBOLS_NAMES: FrozenSet[str] = frozenset({
    "_closing_braces", "_closing_parens", "_KOTLIN_HEADER_STOP", "_KOTLIN_TYPE", "cpp_symbols", "csharp_symbols",
    "go_functions", "jvm_functions", "measured_functions", "php_symbols", "r_symbols", "rust_symbols", "swift_symbols"
})
_SCAN_NAMES: FrozenSet[str] = frozenset({
    "line_at", "mask_source", "newline_offsets"
})
_PARSE_NAMES: FrozenSet[str] = frozenset({
    "CONTENT_MIN_LINES_FLOOR", "CONTENT_MIN_TOKENS_FLOOR", "GRAMMAR_LOAD_FAILED", "GRAMMAR_MISSING", "NOT_INSTALLED",
    "OVER_MEMORY", "TIMED_OUT", "TOO_LARGE", "TREE_SITTER_AVAILABLE", "UNREADABLE", "walk_c_family",
    "WORKER_DISABLED", "WORKER_FAILED"
})
_LOG_NAMES: FrozenSet[str] = frozenset({
    "carried_from", "get_logger", "held", "OWN_LINES", "own_lines_split", "reserved_place", "Said", "said_as",
    "say_or_hold", "verdict_level", "write_log"
})

# 2. The modules where the closure stops, one by one (design 4.1, point 2; the lead's ruling of 2026-12-22, section 6)
NAMED_STOPS: Dict[str, Boundary] = {
    "disk_view": Boundary("the disk view itself: WORKING_TREE only at the permitted sites of PERMITTED", frozenset()),
    "host": Boundary("the host's: the words of a path and the current directory are free (HOST_FREE, held by "
                     "test_the_free_names_of_host_ask_no_question_of_the_disk); a name that looks at the disk "
                     "(enter: the walk above the top) is a permitted site, a row and a test each (the lead's "
                     "ruling on k1bg-9, 2026-12-23)",
                     frozenset({"absolute", "here", "path_in_project", "shown_path", "IS_WINDOWS", "IS_MACOS"})),
    "cli_side_objects": Boundary(_GIT, frozenset()),
    "cli_git": Boundary(_GIT, frozenset()),
    "cli_git_revision": Boundary(_GIT, frozenset()),
    "git_runs": Boundary(_GIT, frozenset()),
    "host_programs": Boundary(_GIT, frozenset({"git_command"})),
    "source_walk": Boundary(_CODE, frozenset({
        "CPP_BUILD_FILES", "CPP_GENERIC_BUILD_FILES", "CPP_STRONG_BUILD_FILES", "CSHARP_PROJECT_FILE",
        "CSHARP_SOLUTION_FILES", "GRADLE_BUILD_FILES", "RENV_LOCK", "RPROJ_FILE", "R_BUILD_IGNORE", "R_DESCRIPTION",
        "R_MANIFESTS", "R_MARKER_FILES", "R_NAMESPACE", "R_STRONG_MARKER_FILES", "SKIP_DIR_NAMES",
        "SKIP_DIR_NAMES_ANYWHERE", "SKIP_DIR_NAMES_AT_ROOT", "TARGETS_SCRIPT", "walk_source_files"})),
    "scanning": Boundary(_CODE, frozenset({"ProjectScanning", "named_languages"})),
    "config_infer": Boundary(_CODE + "; env_languages is the host's (the environment)",
                             frozenset({"INVALID_LANGUAGE", "NO_LAYERS_INFERRED_NOTE", "_ConfigInfer",
                                        "_ConfigLanguages", "env_languages"})),
    "config_infer_families": Boundary(_CODE, frozenset({"walked_family_languages"})),
    "unsearchable": Boundary(_DISK_FORM, frozenset({"ABSENT", "PRESENT", "CANNOT_TELL", "Presence",
                                                    "cannot_tell_error"})),
    "repository_files": Boundary(_DISK_FORM, frozenset({
        "FILE_KINDS", "ABSENT", "DIRECTORY", "OUTSIDE", "NOT_REGULAR", "LINK", "LINK_OUTSIDE", "TOO_LARGE", "CHANGED",
        "UNREADABLE", "UNPARSED", "ANYWHERE", "INSIDE", "NO_LINK", "Loaded", "OverCap",
        "as_text_mode", "over_cap_message", "raise_unless_caused_by_text", "the_bytes"})),
    "safe_io": Boundary(_DISK_FORM, frozenset({"GIT_DIR_NAMES", "GUARD_DIR", "NotRegularFile", "UnsafePath",
                                               "PathOutsideProject", "error_reason", "name_key", "_component_key"})),
    "project_place": Boundary(_DISK_FORM, frozenset({"within_text"})),
    "utils": Boundary(_DISK_FORM, frozenset({"error_reason", "name_key", "count_noun", "PathOutsideProject",
                                             "NO_PARSE_THREAD_PREFIX", "PARSE_THREAD_DIED_PREFIX",
                                             "SOURCE_TOO_LARGE_PREFIX"})),
    "config_lint_schema_copies": Boundary(_OFF_ROAD + " (config_lint: rules check's own lint)",
                                          frozenset({"lint_schema_copies"})),
    "config_override_bases": Boundary(_OFF_ROAD + " (config_normalize: the override bases' own stat, design 1 "
                                      "item 2; the second half proves it)", frozenset({"normalize_override_bases"})),
    "sync": Boundary(_OFF_ROAD + " (guard: the auto-sensing manager of Headrace's own graph files)",
                     frozenset({"SyncManager"})),
    "core_second_opinion": Boundary(_HOST + " (guard: the host's consent to a second opinion, P53)",
                                    frozenset({"consented"})),
    "core_second_opinion_host": Boundary(_HOST + " (the environment and the consent of the second opinion; taken by "
                                         "core_second_opinion_reasons and config_lint_second_opinion)",
                                         frozenset({"BUDGET_ENV", "MAX_KB_ENV", "MEMORY_ENV", "TIMEOUT_ENV",
                                                    "enabled_by", "consent_for", "consent_item", "OPTION"})),
    "project_roots": Boundary(_HOST + ": the walk above the top. Which directory is the project is decided once for "
                              "a call, on the host's working tree (P01, P53); every side reads that same place in its "
                              "own tree (the lead's ruling of 2026-12-23, section 9)",
                              frozenset({"root_below_rules", "BY_API", "BY_GIT_TOP", "BY_START", "BY_ENV",
                                         "BY_CLIENT", "BY_ARGUMENT", "BY_MARKER"})),
}


# The names of `host` that read words and the current directory alone, free to every loader module (the lead's
# ruling on k1bg-9); a test reads host itself and fails when one of them, or a function of host it calls, asks the
# disk anything but the current directory (HOST_FREE_MAY_ASK)
HOST_FREE = frozenset({"absolute", "here", "path_in_project", "shown_path"})
# unsearchable.here_or_refused is the one function that says where the process stands: host.absolute asks it until line
# L1 moves that lookup into host. It is trusted by its name here, and what it asks is held by
# test_the_function_trusted_by_its_name_asks_for_the_current_directory_and_nothing_else
HOST_FREE_MAY_ASK = frozenset({"os.getcwd", "os.path.abspath", "unsearchable.here_or_refused"})


class Family(NamedTuple):
    what: str  # where its modules stand
    exact: FrozenSet[str]
    prefixes: Tuple[str, ...]
    suffixes: Tuple[str, ...]
    contains: Tuple[str, ...]
    boundary: Boundary

    def holds(self, module: str) -> bool:
        return (module in self.exact or module.startswith(self.prefixes) or module.endswith(self.suffixes)
                or any(part in module for part in self.contains))


def _family(what, reason, exact=(), prefixes=(), suffixes=(), contains=(), names=()) -> Family:
    return Family(what, frozenset(exact), tuple(prefixes), tuple(suffixes), tuple(contains),
                  Boundary(reason, frozenset(names)))


# 2, continued. The stops named by where their modules stand (the lead's ruling, section 6, point 1)
FAMILIES: Tuple[Family, ...] = (
    _family("the checkers", _CODE, prefixes=("checkers/",), names=_CHECKERS_NAMES),
    _family("the checker: core and core_*, but the loader's own core_rules_file, core_baseline and what they need",
            _CODE, exact=_CHECKER_MODULES, names=_CHECKER_NAMES),
    _family("the analysis: trend, guard_*, the layer inference, the benchmark", _CODE,
            exact=("trend", "benchmark"), prefixes=("guard_", "layer_graph"), names=_ANALYSIS_NAMES),
    _family("the *_symbols modules", _CODE, suffixes=("_symbols",), names=_SYMBOLS_NAMES),
    _family("the scan: scanning, source_walk, source_links, project_map and their kin (detection, the markers, the "
            "subprojects)", _CODE, exact=("scanner", "project_map", "detection", "jvm_detection",
                                          "build_file_patterns", "layer_subprojects"),
            prefixes=("source_", "scan_", "detected_"), names=_SCAN_NAMES),
    _family("the parsing of the code: tree-sitter, the maskers, the syntax readers, the content hash", _CODE,
            exact=("tree_sitter_parser", "parse_isolation", "prescreen", "content_hash", "content_keywords",
                   "thread_mask", "r_records", "c_family", "c_family_syntax"),
            prefixes=("ts_",), suffixes=("_syntax",), contains=("masking",), names=_PARSE_NAMES),
    _family("the log", _HOST, exact=("log",), names=_LOG_NAMES),
)


class Stops:
    """The boundary: a module is a stop when it is named or when a family holds it (a name wins over a family)"""

    def __init__(self, named: Dict[str, Boundary], families: Iterable[Family]):
        self.named, self.families = named, tuple(families)

    def get(self, module: str) -> Optional[Boundary]:
        if module in self.named:
            return self.named[module]
        return next((family.boundary for family in self.families if family.holds(module)), None)

    def __contains__(self, module: object) -> bool:
        return isinstance(module, str) and self.get(module) is not None

    def __getitem__(self, module: str) -> Boundary:
        found = self.get(module)
        if found is None:
            raise KeyError(module)
        return found

    def values(self) -> List[Boundary]:
        return list(self.named.values()) + [family.boundary for family in self.families]


BOUNDARY = Stops(NAMED_STOPS, FAMILIES)

# 3. The standard library (and the one third-party package) a closure module may import: modules that ask no file
# system. os and posixpath are held by OS_ASK_NOTHING, pathlib by the attribute calls of rule 5.
STANDARD_ASK_NOTHING = frozenset({
    "typing", "re", "json", "copy", "collections", "contextlib", "contextvars", "functools", "itertools", "hashlib",
    "unicodedata", "errno", "threading", "time", "sys", "yaml", "dataclasses", "enum", "abc", "types", "bisect",
    "heapq", "math", "string", "keyword", "numbers", "html", "warnings", "operator", "textwrap", "fnmatch", "shlex",
    "ast", "queue", "statistics", "struct", "sre_parse", "sre_compile", "sre_constants",
    "logging",  # the log is the host's (the lead's ruling of 2026-12-22, section 6, point 3)
})
_PATH_MODULES = frozenset({"os", "posixpath"})

# 4. The names of os and posixpath that ask nothing (design 4.1, point 4); abspath and relpath are not among them
_PATH_TEXT = ("join", "dirname", "basename", "split", "splitext", "normpath", "isabs", "commonpath", "sep", "altsep",
              "curdir", "pardir")
OS_ASK_NOTHING = frozenset({"path." + name for name in _PATH_TEXT}
                           | {"sep", "altsep", "curdir", "pardir", "fspath", "fsencode", "fsdecode", "strerror",
                              "PathLike", "stat_result"})
POSIXPATH_ASK_NOTHING = frozenset(_PATH_TEXT)

# 3. Refused builtins, in any form
REFUSED_BUILTINS = frozenset({"open", "__import__", "eval", "exec"})


# 5. Written, the same on every Python: the names that are a disk question on a path object (pathlib.Path,
# os.DirEntry) and the method of nothing else in this code base. Every name is a method of pathlib.Path or of
# os.DirEntry on some Python of the matrix (test_every_name_of_rule_5_is_a_disk_method).
PATH_QUESTIONS = frozenset({
    "exists", "is_file", "is_dir", "is_symlink", "iterdir", "glob", "rglob", "read_text", "read_bytes", "samefile",
    "readlink", "lstat", "expanduser", "owner", "touch", "mkdir", "unlink", "rmdir", "chmod",
    "write_text", "write_bytes", "is_mount", "is_socket", "is_fifo", "is_block_device", "is_char_device", "lchmod",
    "symlink_to", "hardlink_to", "is_junction", "inode", "cwd", "home", "absolute", "walk",
})


class Permit(NamedTuple):
    module: str
    function: str  # the qualified name of the enclosing function ("<module>" at module level)
    what: str  # the site's text as this test writes it
    reason: str
    test: str
    times: int = 1  # how many sites the row permits: one more, or one fewer, fails


# 6. The permitted sites (design 4.1, point 6). A row naming a module that is not there is passed over.
PERMITTED: Tuple[Permit, ...] = (
    Permit("guard", "Headrace.__init__", "disk_view.WORKING_TREE",
           "the one default view: Headrace(project, ..., view=None) takes WORKING_TREE (design 2.5)",
           "tests/test_views_conform.py"),
    Permit("guard", "Headrace.__init__", "unsearchable.project_or_refused",
           "can the project directory be used: the host's, once for every set (guard.py:63, P28)",
           "tests/test_unsearchable.py, the IT-2 rows"),
    Permit("baseline", "lint_baseline", "unsearchable.presence",
           "rules check's own lint of the working tree's baseline, not a rule set's road (design 4.1, point 6)",
           "rules check's baseline rows (tests/test_baseline_notes.py, test_baseline_place.py)", times=2),
    Permit("cli_revision_rules", "_merge_parents", "repository_files.read_repository_file",
           "the git directory's MERGE_HEAD: the host's, not a file of the working tree (P23)",
           "the merge rows of the rule-set tests (L1 names them; not on main)"),
    Permit("config_unread_directories", "say_unread_directories", "disk_view.WORKING_TREE",
           "the hidden-directories note is the working tree's for every set (design 2.3, R-12)",
           "the hidden-directories rows (L1 names them)"),
    Permit("cli_rule_set_views", "WithUntracked", "disk_view.WORKING_TREE",
           "the designer's road 1 to this machine: a file nobody in git holds is the working tree's (R2, D3)",
           "scenarios 36, 39, 40, 43"),
    Permit("cli_side_view", "SideView", "host.HOST",
           "the designer's road 2 to this machine: a path outside the repository through --config is the host's "
           "(D2, D11)",
           "scenarios 19, 22, 27, 42"),
)


_LOG = "the log is the host's (the lead's ruling, section 6, point 3)"

# 6, continued. baseline --force writes the working tree's own file and never a side's: "do these two names reach one
# file" is asked of the disk the write goes to (the lead's ruling of 2026-12-23, section 9, point 4)
PERMITTED += (
    Permit("baseline_file", "may_replace", "project_place.same_file",
           "headrace baseline --force writes the working tree's own file, never a side's: whether two names reach one "
           "file is asked of the disk the write goes to", "tests/test_baseline_force_other_json.py"),
)

# 6, continued. The log, written through utils.write_log, is the host's
PERMITTED += (
    Permit("config", "ConfigManager._say_custom_patterns", "utils.write_log", _LOG, "(asks nothing of a rule set)"),
    Permit("config", "ConfigManager._load_yaml", "utils.write_log", _LOG, "(asks nothing of a rule set)"),
    Permit("config_enforcement", "_warn_enforcement", "utils.write_log", _LOG, "(asks nothing of a rule set)"),
    Permit("config_enforcement_keys", "load_safe_write", "utils.write_log", _LOG, "(asks nothing of a rule set)"),
)


class Site(NamedTuple):
    module: str
    line: int
    function: str
    what: str

    def shown(self) -> str:
        return f"{self.module}:{self.line}: {self.what}"


# ----- reading the package

def module_file(root: Path, name: str) -> Optional[Path]:
    """The file of the module name ("config", "checkers/base", "checkers/__init__") below root, or None"""
    path = root / (name + ".py")
    return path if path.is_file() else None


def _module_of(root: Path, dotted: str) -> Optional[str]:
    """The module name of a dotted path below the package ("headrace.x.y"), or None when no module is there"""
    parts = dotted.split(".")
    if parts[0] != "headrace" or len(parts) < 2:
        return None
    rel = "/".join(parts[1:])
    if (root / rel / "__init__.py").is_file():
        return rel + "/__init__"
    if (root / (rel + ".py")).is_file() or rel in VIEW_MODULES:
        return rel  # a module of the view is named before it exists
    return None


def _from_dotted(name: str, node: ast.ImportFrom) -> str:
    """The absolute dotted module an ImportFrom in module name reads from"""
    if not node.level:
        return node.module or ""
    package = ["headrace"] + name.split("/")[:-1]
    package = package[:len(package) - (node.level - 1)]
    return ".".join(package + ([node.module] if node.module else []))


class Binding(NamedTuple):
    module: str  # the module of the package the local name comes from
    name: Optional[str]  # the name taken from it; None when the local name is the module itself


def _import_bindings(root: Path, name: str, node: ast.AST) -> Dict[str, Binding]:
    """The local names one import statement of module name binds to the package's modules and names"""
    bound: Dict[str, Binding] = {}
    if isinstance(node, ast.Import):
        for alias in node.names:
            target = _module_of(root, alias.name)
            if target and alias.asname:
                bound[alias.asname] = Binding(target, None)
    elif isinstance(node, ast.ImportFrom):
        dotted = _from_dotted(name, node)
        if dotted.split(".")[0] != "headrace":
            return bound
        source = _module_of(root, dotted)
        for alias in node.names:
            as_module = _module_of(root, dotted + "." + alias.name)
            if as_module:
                bound[alias.asname or alias.name] = Binding(as_module, None)
            elif source:
                bound[alias.asname or alias.name] = Binding(source, alias.name)
    return bound


def bindings(root: Path, name: str, tree: ast.Module) -> Dict[str, Binding]:
    """Every local name a module of the package binds by an import, anywhere in the module"""
    bound: Dict[str, Binding] = {}
    for node in ast.walk(tree):
        bound.update(_import_bindings(root, name, node))
    return bound


_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


class Scope(NamedTuple):
    imports: Dict[str, Binding]  # names the scope binds by an import of the package
    stores: Set[str]  # every other name the scope binds (arguments, assignments, loop and with targets)


def scope_of(root: Path, name: str, node: ast.AST) -> Scope:
    """The names a module, function or class body binds itself (not those of the scopes nested in it)"""
    imports: Dict[str, Binding] = {}
    stores: Set[str] = set()
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        arguments = node.args
        stores.update(a.arg for a in arguments.posonlyargs + arguments.args + arguments.kwonlyargs)
        stores.update(a.arg for a in (arguments.vararg, arguments.kwarg) if a)
    body = node.body if isinstance(node.body, list) else [node.body]
    waiting: List[ast.AST] = list(body)
    while waiting:
        child = waiting.pop()
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            imports.update(_import_bindings(root, name, child))
            stores.update((alias.asname or alias.name).split(".")[0] for alias in child.names)
        elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
            stores.add(child.id)
        elif isinstance(child, ast.ExceptHandler) and child.name:
            stores.add(child.name)
        if isinstance(child, _SCOPES):
            if not isinstance(child, ast.Lambda):
                stores.add(child.name)
            waiting.extend(child.decorator_list if not isinstance(child, ast.Lambda) else [])
            continue
        waiting.extend(ast.iter_child_nodes(child))
    stores.difference_update(imports)
    return Scope(imports, stores)


def imported_modules(root: Path, name: str, tree: ast.Module) -> Set[str]:
    """The modules of the package the module imports, at module level and inside functions, relative forms included"""
    found: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(m for m in (_module_of(root, alias.name) for alias in node.names) if m)
    found.update(binding.module for binding in bindings(root, name, tree).values())
    return found - {"__init__"}


def parse(root: Path, name: str) -> Optional[ast.Module]:
    path = module_file(root, name)
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path)) if path else None


def closure(root: Path, roots: Iterable[str], boundary: Iterable[str]) -> Dict[str, ast.Module]:
    """The modules of the closure (rule 1) with their trees; a root that is not there is passed over"""
    stop = boundary
    trees: Dict[str, ast.Module] = {}
    waiting = [r for r in roots if r not in stop]
    while waiting:
        name = waiting.pop()
        if name in trees or name in stop:
            continue
        tree = parse(root, name)
        if tree is None:
            continue
        trees[name] = tree
        waiting.extend(m for m in imported_modules(root, name, tree) if m not in trees and m not in stop)
    return trees


# ----- the sites of one module

def _final(bound: Dict[str, Dict[str, Binding]], binding: Binding, boundary, depth: int = 0) -> Binding:
    """What a binding stands for in the end: a name a closure module only passes on (`from .first import x`, where
    first took x from elsewhere) is followed to where it comes from"""
    if binding.name is None or binding.module in boundary or depth > 20:
        return binding
    again = bound.get(binding.module, {}).get(binding.name)
    return _final(bound, again, boundary, depth + 1) if again else binding


def _origin(bound: Dict[str, Dict[str, Binding]], binding: Binding, boundary) -> Optional[str]:
    """The site a NAME taken from a stop is when the stop does not let a closure module take it
    ("unsearchable.presence"), re-exports followed; None when it asks nothing or the binding is a module"""
    final = _final(bound, binding, boundary)
    if final.name is None or final.module not in boundary:
        return None
    return None if final.name in boundary[final.module].names else f"{final.module}.{final.name}"


def _stop_module(bound: Dict[str, Dict[str, Binding]], binding, boundary) -> Optional[str]:
    """The stop a binding is the MODULE of (`from . import unsearchable`, passed on or not), else None"""
    if not isinstance(binding, Binding):
        return None
    final = _final(bound, binding, boundary)
    return final.module if final.name is None and final.module in boundary else None


def _through(bound: Dict[str, Dict[str, Binding]], binding: Binding, parts: List[str], boundary) -> Optional[str]:
    """The site a chain of attributes read from a module of the package is (`unsearchable.presence`,
    `first.unsearchable.presence`, `headrace.unsearchable` as a value), or None"""
    current = _final(bound, binding, boundary)
    for part in parts:
        if current.name is not None:
            return _origin(bound, current, boundary)
        if current.module in boundary:
            return None if part in boundary[current.module].names else f"{current.module}.{part}"
        again = bound.get(current.module, {}).get(part)
        if again is None:
            return None  # a name the closure module defines itself
        current = _final(bound, again, boundary)
    if current.name is not None:
        return _origin(bound, current, boundary)
    return f"{current.module} (as a value)" if current.module in boundary else None


_FREE = "free"
# 3, continued. Names of the white-listed modules that do reach the disk or the process: refused as an attribute of
# the module and as a name imported from it
STANDARD_ASKING = frozenset({"sys.modules", "contextlib.chdir", "logging.FileHandler", "logging.basicConfig",
                             "logging.config", "logging.handlers"})
# Modules refused when they are imported as a NAME from another module (`from logging import os`, `from .config
# import os`): the closure takes them only as rules 3 and 4 say
REFUSED_MODULE_NAMES = frozenset({"os", "posixpath", "ntpath", "genericpath", "posix", "nt", "io", "stat", "shutil",
                                  "glob", "tempfile", "subprocess", "builtins", "codecs", "tokenize", "linecache",
                                  "importlib"})
REFUSED_FREE_NAMES = REFUSED_BUILTINS | {"__builtins__"}


class _Reader(ast.NodeVisitor):
    def __init__(self, root: Path, name: str, bound: Dict[str, Dict[str, Binding]], boundary):
        self.root, self.name, self.bound, self.boundary = root, name, bound, boundary
        self.stack: List[str] = []
        self.scopes: List[Tuple[ast.AST, Scope]] = []
        self.sites: List[Site] = []
        self.path_names: Dict[str, str] = {}  # local name -> os or posixpath
        self.module_names: Set[str] = set()  # local names bound to a module (for getattr and a module's function)
        self.standard_names: Dict[str, str] = {}  # local name -> the standard module it is bound to
        self.pathlib_names: Set[str] = set()  # pathlib and the names taken from it (Path, PurePath, ...)
        self.headrace_names: Set[str] = set()  # `headrace`, bound by `import headrace.x` without `as`
        self.called: Set[int] = set()  # the attribute nodes already judged as the function of a call
        self.used: Set[str] = set()  # names of the module's own imports that are read in the module

    def site(self, node: ast.AST, what: str) -> None:
        self.sites.append(Site(self.name, node.lineno, ".".join(self.stack) or "<module>", what))

    def resolve(self, local: str):
        """The binding of local where it is read: a Binding of the package, None for a name the scope binds
        otherwise, _FREE for a name no scope binds (a builtin)"""
        innermost = len(self.scopes) - 1
        for depth in range(innermost, -1, -1):
            node, scope = self.scopes[depth]
            if isinstance(node, ast.ClassDef) and depth != innermost:
                continue  # a class body is not seen from the functions inside it
            if local in scope.imports:
                if depth == 0:
                    self.used.add(local)
                return scope.imports[local]
            if local in scope.stores:
                return None
        return _FREE

    def _imports_first(self, tree: ast.Module) -> None:
        """Every import of the module, wherever it stands, is known before any use is read (an import written after
        the function that uses it binds the name all the same)"""
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    local = alias.asname or top
                    self.module_names.add(local)
                    if top == "headrace":
                        if not alias.asname:
                            self.headrace_names.add(local)
                    elif top in _PATH_MODULES and not alias.asname:
                        self.path_names[local] = top
                    elif top == "pathlib":
                        self.pathlib_names.add(local)
                    else:
                        self.standard_names[local] = alias.name if alias.asname else top
            elif isinstance(node, ast.ImportFrom):
                if node.module == "pathlib" and not node.level:
                    self.pathlib_names.update(alias.asname or alias.name for alias in node.names)
                for local, binding in _import_bindings(self.root, self.name, node).items():
                    if binding.name is None:
                        self.module_names.add(local)

    def visit_Module(self, node: ast.Module) -> None:
        self._imports_first(node)
        self.scopes.append((node, scope_of(self.root, self.name, node)))
        self.generic_visit(node)

    def _scope(self, node) -> None:
        named = not isinstance(node, ast.Lambda)
        if named:  # its decorators, bases, defaults and annotations are read in the scope around it, named by it
            self.stack.append(node.name)
        outer: List[ast.AST] = list(getattr(node, "decorator_list", ())) + list(getattr(node, "bases", ()))
        outer += [keyword.value for keyword in getattr(node, "keywords", ())]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            arguments = node.args
            every = arguments.posonlyargs + arguments.args + arguments.kwonlyargs + [
                a for a in (arguments.vararg, arguments.kwarg) if a]
            outer += arguments.defaults + [d for d in arguments.kw_defaults if d]
            outer += [a.annotation for a in every if a.annotation] + [getattr(node, "returns", None)]
        for part in outer:
            if part is not None:
                self.visit(part)
        self.scopes.append((node, scope_of(self.root, self.name, node)))
        for child in (node.body if isinstance(node.body, list) else [node.body]):
            self.visit(child)
        self.scopes.pop()
        if named:
            self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = _scope

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top == "headrace":
                continue
            if top in _PATH_MODULES:
                if alias.asname:
                    self.site(node, f"import {alias.name} as {alias.asname}")
            elif alias.name in STANDARD_ASKING or (top != "pathlib" and top not in STANDARD_ASK_NOTHING):
                self.site(node, f"import {alias.name}")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        shown = "." * node.level + (node.module or "")
        if _from_dotted(self.name, node).split(".")[0] == "headrace":
            for alias in node.names:
                if alias.name in REFUSED_MODULE_NAMES:
                    self.site(node, f"from {shown} import {alias.name}")
            return
        top = (node.module or "").split(".")[0]
        if top in _PATH_MODULES or (top != "pathlib" and top not in STANDARD_ASK_NOTHING):
            self.site(node, f"from {node.module} import {', '.join(alias.name for alias in node.names)}")
            return
        for alias in node.names:
            if f"{node.module}.{alias.name}" in STANDARD_ASKING or alias.name in REFUSED_MODULE_NAMES:
                self.site(node, f"from {node.module} import {alias.name}")

    def visit_Name(self, node: ast.Name) -> None:
        """A name read as a VALUE (a chain of attributes on it is judged by visit_Attribute and does not come here)"""
        if not isinstance(node.ctx, ast.Load):
            return
        binding = self.resolve(node.id)
        if isinstance(binding, Binding):
            stop = _stop_module(self.bound, binding, self.boundary)
            origin = f"{stop} (as a value)" if stop else _origin(self.bound, binding, self.boundary)
            if origin:
                self.site(node, origin)
        elif node.id in self.path_names:
            self.site(node, f"{self.path_names[node.id]} (as a value)")
        elif binding is _FREE and node.id in REFUSED_FREE_NAMES:
            self.site(node, node.id)
        elif node.id in self.headrace_names:
            self.site(node, "headrace (as a value)")

    def _chain(self, node: ast.Attribute) -> Tuple[Optional[ast.Name], List[str]]:
        parts: List[str] = []
        value: ast.AST = node
        while isinstance(value, ast.Attribute):
            parts.insert(0, value.attr)
            value = value.value
        return (value if isinstance(value, ast.Name) else None), parts

    def _boundary_module(self, root: Optional[ast.Name]) -> Optional[str]:
        return _stop_module(self.bound, self.resolve(root.id), self.boundary) if root is not None else None

    def _headrace_chain(self, node: ast.Attribute, parts: List[str]) -> None:
        """`headrace.a.b.name` read through `import headrace.a.b`: the longest module named, then the chain on it"""
        for length in range(len(parts), 0, -1):
            module = _module_of(self.root, "headrace." + ".".join(parts[:length]))
            if module:
                what = _through(self.bound, Binding(module, None), parts[length:], self.boundary)
                if what:
                    self.site(node, what)
                return

    def visit_Attribute(self, node: ast.Attribute) -> None:
        root, parts = self._chain(node)
        if root is not None and root.id in self.path_names:
            module = self.path_names[root.id]
            what = ".".join(parts[:2] if module == "os" and parts[0] == "path" else parts[:1])
            allowed = OS_ASK_NOTHING if module == "os" else POSIXPATH_ASK_NOTHING
            if what not in allowed:
                self.site(node, f"{module}.{what}")
            return  # the whole chain is judged once
        binding = self.resolve(root.id) if root is not None else None
        if isinstance(binding, Binding) and _final(self.bound, binding, self.boundary).name is None:
            what = _through(self.bound, binding, parts, self.boundary)  # a module of the package and its attributes
            if what:
                self.site(node, what)
            return
        if root is not None and binding is None and root.id in self.headrace_names:
            self._headrace_chain(node, parts)
            return
        if root is not None and root.id in self.standard_names:
            dotted = f"{self.standard_names[root.id]}.{parts[0]}"
            if dotted in STANDARD_ASKING:
                self.site(node, dotted)
        if (node.attr in PATH_QUESTIONS and id(node) not in self.called and root is not None
                and root.id in self.pathlib_names):
            self.site(node, ast.unparse(node))  # a question of a path class passed on uncalled (Path.is_file)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if (isinstance(func, ast.Name) and func.id == "getattr" and node.args
                and isinstance(node.args[0], ast.Name) and node.args[0].id in self.module_names):
            self.site(node, f"getattr({node.args[0].id}, ...)")
        elif isinstance(func, ast.Attribute) and func.attr in PATH_QUESTIONS:
            root, parts = self._chain(func)
            judged_elsewhere = root is not None and (root.id in self.path_names or self._boundary_module(root))
            a_module_s_function = root is not None and len(parts) == 1 and root.id in self.module_names
            if not judged_elsewhere and not a_module_s_function:  # ast.walk is a module's function, not a method
                self.site(node, ast.unparse(func))
                self.called.add(id(func))
        self.generic_visit(node)


def _module_level(tree: ast.Module) -> Iterable[ast.AST]:
    """The import statements of the module's own scope (inside module-level if, try and with blocks included)"""
    waiting: List[ast.AST] = list(tree.body)
    while waiting:
        node = waiting.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        elif not isinstance(node, _SCOPES):
            waiting.extend(ast.iter_child_nodes(node))


def sites_of(trees: Dict[str, ast.Module], root: Path, boundary) -> List[Site]:
    """Every site of the closure's modules (rules 2 to 5), in module and line order"""
    bound = {name: scope_of(root, name, tree).imports for name, tree in trees.items()}
    found: List[Site] = []
    for name, tree in trees.items():
        reader = _Reader(root, name, bound, boundary)
        reader.visit(tree)
        found.extend(reader.sites)
        for node in _module_level(tree):  # a name or a module of a stop the module imports, never reads: passed on
            for local, binding in _import_bindings(root, name, node).items():
                if local in reader.used:
                    continue
                stop = _stop_module(bound, binding, boundary)
                origin = f"{stop} (re-exported module)" if stop else _origin(bound, binding, boundary)
                if origin and not stop:
                    origin += " (re-exported)"
                if origin:
                    found.append(Site(name, node.lineno, "<module>", origin))
    return sorted(set(found))


def _present(module: str, root: Path) -> bool:
    return module not in VIEW_MODULES or module_file(root, module) is not None


def _row_applies(row: Permit, root: Path) -> bool:
    named = row.what.split(".")[0]
    return module_file(root, row.module) is not None and _present(named, root)


def unpermitted(found: List[Site], rows: Iterable[Permit]) -> Tuple[List[Site], List[Tuple[Permit, int]]]:
    """The sites no row permits, and the rows that do not permit exactly as many sites as they say (with the count)"""
    keys = {(row.module, row.function, row.what): row for row in rows}
    counts = {key: sum(1 for s in found if (s.module, s.function, s.what) == key) for key in keys}
    return ([s for s in found if (s.module, s.function, s.what) not in keys],
            [(row, counts[key]) for key, row in keys.items() if counts[key] != row.times])


def failure_message(sites: List[Site], stale: List[Tuple[Permit, int]]) -> str:
    lines = [f"{len(sites)} sites where a module of the loader asks the disk but through the view:"]
    lines += [site.shown() for site in sites]
    if stale:
        lines.append(f"{len(stale)} rows of PERMITTED that do not match as many sites as they say:")
        lines += [f"{row.module}: {row.function}: {row.what}: {count} sites, {row.times} permitted"
                  for row, count in stale]
    return "\n".join(lines)


def loader_sites(root: Path = PACKAGE) -> Tuple[List[Site], List[Tuple[Permit, int]], Dict[str, ast.Module]]:
    trees = closure(root, ROOTS, BOUNDARY)
    rows = [row for row in PERMITTED if _row_applies(row, root)]
    sites, stale = unpermitted(sites_of(trees, root, BOUNDARY), rows)
    return sites, stale, trees


# ----- the claim

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="line L1 of K1 line B (ledger row N-229) moves the loader onto the view; until then the "
                          "failure message is L1's worklist. Remove this mark when L1 makes the test pass.")
def test_no_module_of_the_loader_reaches_the_disk_but_through_the_view():
    sites, stale, _ = loader_sites()
    assert not sites and not stale, failure_message(sites, stale)


# ----- the guard's own parts, each with its twin

def test_the_roots_not_on_main_are_still_absent():
    # when one arrives the guard must read it: take it out of _NOT_ON_MAIN_YET (k1bg-11)
    assert sorted(m for m in _NOT_ON_MAIN_YET if module_file(PACKAGE, m) is not None) == []


def test_the_roots_and_the_boundary_name_modules_of_the_package_or_of_the_view():
    named = set(ROOTS) | set(NAMED_STOPS)
    absent = sorted(m for m in named if module_file(PACKAGE, m) is None and m not in VIEW_MODULES
                    and m not in _NOT_ON_MAIN_YET)
    assert absent == []
    assert set(VIEW_MODULES) <= named


# Roots of the rule-set roads that the interim head 97be3804 had and main has not; the closure passes them over
_NOT_ON_MAIN_YET = frozenset({"cli_rule_sets", "cli_revision_rules", "cli_rule_set_results"})


_NEWER_THAN_3_10 = frozenset({"is_junction", "walk"})  # Path.walk, Path.is_junction, DirEntry.is_junction: 3.12


def test_every_name_of_rule_5_is_a_disk_method_of_a_path_and_of_no_other_type():
    disk = set(dir(pathlib.Path)) | set(dir(os.DirEntry))
    assert sorted(PATH_QUESTIONS - disk - _NEWER_THAN_3_10) == []
    others = set(dir(pathlib.PurePath)) | set(dir(str)) | set(dir(bytes)) | set(dir(dict)) | set(dir(list)) | set(
        dir(re.Match)) | set(dir(re.Pattern))
    assert sorted(PATH_QUESTIONS & others) == []


def test_rule_5_is_a_written_list_and_not_the_running_python_s():
    assert isinstance(PATH_QUESTIONS, frozenset) and "exists" in PATH_QUESTIONS
    assert not {"stat", "open", "resolve", "replace", "rename", "match", "group"} & PATH_QUESTIONS


# What this half cannot see: a disk question asked by a name that other objects have too. The second half holds it.
CANNOT_SEE = [
    "from pathlib import Path\nPath(p).stat()\n",
    "from pathlib import Path\nPath(p).open()\n",
    "from pathlib import Path\nPath(p).resolve()\n",
    "from pathlib import Path\nPath(p).replace(q)\n",
    "def f(entry):\n    return entry.stat()\n",
]


@pytest.mark.parametrize("text", CANNOT_SEE)
def test_a_disk_question_by_a_name_other_objects_have_is_not_seen_here(text):
    assert _sites_of_text(text) == []


def test_the_families_hold_the_code_side_and_not_the_loader_s_own():
    for module in ("checkers/base", "core", "core_scope", "trend", "guard_analysis", "go_symbols", "scanning",
                   "source_walk", "source_links", "project_map", "detection", "ts_visit", "log"):
        assert module in BOUNDARY, module
    for module in ("config", "core_rules_file", "core_baseline", "core_findings", "core_second_opinion_reasons",
                   "guard", "gitignore", "baseline"):
        assert module not in BOUNDARY, module
    assert all(boundary.reason in (_CODE, _HOST) for boundary in (family.boundary for family in FAMILIES))


ASKING = [
    ("import os\nos.stat(p)\n", "os.stat"),
    ("import os\nos.lstat(p)\n", "os.lstat"),
    ("import os\nos.scandir(p)\n", "os.scandir"),
    ("import os\nos.path.realpath(p)\n", "os.path.realpath"),
    ("import os\nos.path.abspath(p)\n", "os.path.abspath"),
    ("import os\nos.path.isfile(p)\n", "os.path.isfile"),
    ("import os\nos.getcwd()\n", "os.getcwd"),
    ("import os\nos.environ.get('X')\n", "os.environ"),
    ("import os\nf = os.stat\n", "os.stat"),
    ("import posixpath\nposixpath.realpath(p)\n", "posixpath.realpath"),
    ("from os import stat\n", "from os import stat"),
    ("from os.path import realpath\n", "from os.path import realpath"),
    ("import os as o\n", "import os as o"),
    ("import os.path as p\n", "import os.path as p"),
    ("import io\n", "import io"),
    ("import shutil\n", "import shutil"),
    ("from stat import S_ISDIR\n", "from stat import S_ISDIR"),
    ("import importlib\n", "import importlib"),
    ("open(p)\n", "open"),
    ("def f(p):\n    with open(p) as h:\n        return h\n", "open"),
    ("__import__('os')\n", "__import__"),
    ("import json\ngetattr(json, 'loads')\n", "getattr(json, ...)"),
    ("eval('1')\n", "eval"),
    ("exec('')\n", "exec"),
    ("from pathlib import Path\nPath(p).read_text()\n", "Path(p).read_text"),
    ("from pathlib import Path\nPath(p).is_dir()\n", "Path(p).is_dir"),
    ("from pathlib import Path\nPath.cwd()\n", "Path.cwd"),
    ("import pathlib\npathlib.Path.cwd()\n", "pathlib.Path.cwd"),
    ("import json\njson.loads(t).exists()\n", "json.loads(t).exists"),
    ("def f(entry):\n    return entry.is_file()\n", "entry.is_file"),
    ("def f(entry):\n    return entry.inode()\n", "entry.inode"),
    ("from headrace.unsearchable import presence\npresence(p)\n", "unsearchable.presence"),
    ("from .unsearchable import presence as there\ndef f():\n    return there(p)\n", "unsearchable.presence"),
    ("from . import unsearchable\nunsearchable.listing(p)\n", "unsearchable.listing"),
    ("import headrace.unsearchable as u\nu.presence(p)\n", "unsearchable.presence"),
    ("from .unsearchable import listing as Base\nclass C(Base):\n    pass\n", "unsearchable.listing"),
    ("from .disk_view import WORKING_TREE\nWORKING_TREE.look(p, True)\n", "disk_view.WORKING_TREE"),
    ("from .host import enter\nenter(p)\n", "host.enter"),  # looks at the disk: a row each (k1bg-9)
    # os taken as a value, imported late, or imported as a name from another module (k1bg-1)
    ("import os\nlook = os\ndef f(p):\n    return look.path.abspath(p)\n", "os (as a value)"),
    ("import os\ndef f(p, where=os):\n    return where.stat(p)\n", "os (as a value)"),
    ("def f(p):\n    return os.stat(p)\nimport os\n", "os.stat"),
    ("import os\ngetattr(os, 'stat')(p)\n", "os (as a value)"),
    ("from logging import os\n", "from logging import os"),
    ("from .config_files import os\n", "from .config_files import os"),
    ("import os\nos.system('x')\n", "os.system"),
    ("import subprocess\n", "import subprocess"),
    # a stop reached through an import without `as`, an alias, a module passed on (k1bg-2)
    ("import headrace.unsearchable\nheadrace.unsearchable.presence(p)\n", "unsearchable.presence"),
    ("import headrace.unsearchable\nf(headrace.unsearchable)\n", "unsearchable (as a value)"),
    ("from . import unsearchable\nu = unsearchable\nu.presence(p)\n", "unsearchable (as a value)"),
    ("from . import unsearchable\ngetattr(unsearchable, 'presence')(p)\n", "unsearchable (as a value)"),
    ("from .unsearchable import presence\nf(presence)\n", "unsearchable.presence"),
    # a question of a path the written list holds, called or passed on (k1bg-3, k1bg-x2)
    ("from pathlib import Path\nPath(p).absolute()\n", "Path(p).absolute"),
    ("from pathlib import Path\nPath(p).walk()\n", "Path(p).walk"),
    ("from pathlib import Path\nfilter(Path.is_file, ps)\n", "Path.is_file"),
    ("import pathlib\nmap(pathlib.Path.exists, ps)\n", "pathlib.Path.exists"),
    # the builtins as values, through a default, through a partial, through __builtins__ (k1bg-x1)
    ("reader = open\nreader(p)\n", "open"),
    ("def f(p, _open=open):\n    return _open(p)\n", "open"),
    ("import functools\nfunctools.partial(open, mode='rb')(p)\n", "open"),
    ("x = eval\n", "eval"),
    ("x = __builtins__\n", "__builtins__"),
    # the white-listed modules' own ways to the disk or the process (k1bg-5)
    ("import sys\nsys.modules['os'].stat(p)\n", "sys.modules"),
    ("from sys import modules\n", "from sys import modules"),
    ("import contextlib\ncontextlib.chdir(p)\n", "contextlib.chdir"),
    ("from contextlib import chdir\n", "from contextlib import chdir"),
    ("import logging\nlogging.FileHandler(p)\n", "logging.FileHandler"),
    ("import logging.config\n", "import logging.config"),
]

ASKING_NOTHING = [
    "import os\nos.path.join(a, b)\nos.sep\nos.fspath(p)\nos.path.basename(p)\nos.strerror(2)\n",
    "import posixpath\nposixpath.join(a, b)\nposixpath.normpath(p)\n",
    "from pathlib import PurePosixPath\nPurePosixPath(p).with_suffix('.x').as_posix()\n",
    "from pathlib import Path\nPath(p).name\nPath(p).parent.joinpath('x')\n",
    "import json\nimport re\nimport typing\nfrom collections import OrderedDict\nimport yaml\n",
    "from .unsearchable import ABSENT\nx = ABSENT\n",
    "from . import unsearchable\nunsearchable.PRESENT\n",
    "def open_it(x):\n    return x\n",
    "def f(entry):\n    return entry.name, entry.path\n",
    "import json\ngetattr(value, 'loads', None)\n",
    "import ast\nast.walk(tree)\n",
    "from .host import absolute, here, path_in_project, shown_path\nabsolute(here()), path_in_project, shown_path\n",
    "def f(symbol):\n    return symbol.owner\n",
    "import sys\nsys.argv\n",
    "import logging\nlogging.getLogger('x')\n",
    "from . import unsearchable\nx = unsearchable.ABSENT\ndef f(unsearchable):\n    return unsearchable\n",
    "def f(open):\n    return open(1)\n",
    "import contextlib\ncontextlib.suppress(OSError)\n",
]


def _sites_of_text(text: str, root: Path = PACKAGE, name: str = "the_snippet") -> List[str]:
    return [site.what for site in sites_of({name: ast.parse(text)}, root, BOUNDARY)]


@pytest.mark.parametrize("text, what", ASKING, ids=[what for _, what in ASKING])
def test_each_form_of_asking_the_disk_is_a_site(text, what):
    assert what in _sites_of_text(text)


@pytest.mark.parametrize("text", ASKING_NOTHING)
def test_what_asks_nothing_is_no_site(text):
    assert _sites_of_text(text) == []


# Stand-in modules of a scratch package for the guard as a whole: the root `config` holds the form, the stops it
# names are empty files
_STAND_INS = {"config_files.py": "", "unsearchable.py": ""}


@pytest.mark.parametrize("text, what", ASKING, ids=[what for _, what in ASKING])
def test_a_loader_module_that_reaches_the_disk_that_way_turns_the_guard_red(text, what, tmp_path):
    sites, _, _ = loader_sites(_package(tmp_path, {"config.py": text, **_STAND_INS}))
    assert what in [site.what for site in sites]


@pytest.mark.parametrize("text", ASKING_NOTHING)
def test_a_loader_module_that_asks_nothing_leaves_the_guard_without_a_site(text, tmp_path):
    sites, _, _ = loader_sites(_package(tmp_path, {"config.py": text, **_STAND_INS}))
    assert sites == []


def _package(tmp_path: Path, files: Dict[str, str]) -> Path:
    root = tmp_path / "headrace"
    for rel, text in {"__init__.py": "", **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_closure_follows_every_form_of_import_and_stops_at_the_boundary(tmp_path):
    root = _package(tmp_path, {
        "first.py": "from . import second\nimport headrace.fourth\n",
        "second.py": "def late():\n    from .sub.third import x\n",
        "sub/__init__.py": "",
        "sub/third.py": "from ..unsearchable import presence\nx = 1\n",
        "fourth.py": "from headrace.fifth import y\n",
        "fifth.py": "y = 1\n",
        "unsearchable.py": "from . import beyond\n",
        "beyond.py": "",
        "alone.py": "",
    })
    trees = closure(root, ("first", "not_there"), BOUNDARY)
    assert set(trees) == {"first", "second", "sub/third", "fourth", "fifth"}


def test_the_closure_of_nothing_but_a_root_is_the_root(tmp_path):
    root = _package(tmp_path, {"first.py": "import json\n"})
    assert set(closure(root, ("first",), BOUNDARY)) == {"first"}


def test_a_name_passed_on_through_a_module_of_the_closure_is_still_the_boundary_s(tmp_path):
    root = _package(tmp_path, {
        "first.py": "from .unsearchable import presence  # noqa: F401\n",
        "second.py": "from .first import presence\ndef f(p):\n    return presence(p)\n",
        "unsearchable.py": "",
    })
    found = sites_of(closure(root, ("first", "second"), BOUNDARY), root, BOUNDARY)
    assert [site.shown() for site in found] == ["first:1: unsearchable.presence (re-exported)",
                                                "second:3: unsearchable.presence"]


def test_a_stop_s_module_passed_on_through_a_module_of_the_closure_is_still_the_stop(tmp_path):
    root = _package(tmp_path, {
        "first.py": "from . import unsearchable  # noqa: F401\n",
        "second.py": "from .first import unsearchable\ndef f(p):\n    return unsearchable.presence(p)\n",
        "third.py": "from . import first\ndef g(p):\n    return first.unsearchable.listing(p)\n",
        "unsearchable.py": "",
    })
    found = sites_of(closure(root, ("first", "second", "third"), BOUNDARY), root, BOUNDARY)
    assert [site.shown() for site in found] == ["first:1: unsearchable (re-exported module)",
                                                "second:3: unsearchable.presence", "third:3: unsearchable.listing"]


def test_a_name_passed_on_that_asks_nothing_is_no_site(tmp_path):
    root = _package(tmp_path, {
        "first.py": "from .unsearchable import ABSENT  # noqa: F401\n",
        "second.py": "from .first import ABSENT\nx = ABSENT\n",
        "unsearchable.py": "",
    })
    assert sites_of(closure(root, ("first", "second"), BOUNDARY), root, BOUNDARY) == []


def test_a_row_permits_its_site_and_a_row_that_matches_nothing_fails():
    found = [Site("m", 3, "f", "os.stat"), Site("m", 9, "g", "os.stat")]
    rows = [Permit("m", "f", "os.stat", "why", "where"), Permit("m", "h", "os.lstat", "why", "where")]
    left, stale = unpermitted(found, rows)
    assert left == [Site("m", 9, "g", "os.stat")]
    assert stale == [(rows[1], 0)]


def test_a_row_that_permits_two_sites_fails_on_a_third_and_on_one():
    row = Permit("m", "f", "os.stat", "why", "where", times=2)
    two = [Site("m", 3, "f", "os.stat"), Site("m", 4, "f", "os.stat")]
    assert unpermitted(two, [row]) == ([], [])
    assert unpermitted(two + [Site("m", 5, "f", "os.stat")], [row])[1] == [(row, 3)]
    assert unpermitted(two[:1], [row])[1] == [(row, 1)]


def test_the_site_carries_its_enclosing_function():
    text = "import os\nclass C:\n    def m(self):\n        return os.stat(p)\n"
    assert sites_of({"x": ast.parse(text)}, PACKAGE, BOUNDARY) == [Site("x", 4, "C.m", "os.stat")]


def _functions(tree: ast.Module) -> Dict[str, ast.AST]:
    """The functions at the top of a module, by their names"""
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def free_reaches(root: Path, module: str, names: FrozenSet[str], may_ask: FrozenSet[str] = frozenset()) -> List[Site]:
    """The sites of the names a module gives free: of each function of names and of every function and class of the module whose
    name it holds, called or not, to the end (handed on, raised, a decorator; of a class: all its methods, and the classes it
    is made from); but those of may_ask. None when the module is not there."""
    tree = parse(root, module)
    if tree is None:
        return []
    own = {**_functions(tree), **{node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}}
    reached, waiting = set(), [name for name in names if name in own]
    while waiting:
        name = waiting.pop()
        if name in reached:
            continue
        reached.add(name)
        waiting.extend(n.id for n in ast.walk(own[name]) if isinstance(n, ast.Name) and n.id in own)
    return [site for site in sites_of({module: tree}, root, BOUNDARY)
            if site.function.split(".")[0] in reached and site.what not in may_ask]


def host_free_reaches(root: Path) -> List[Site]:
    """The sites of host's free names, but the current directory (HOST_FREE_MAY_ASK)"""
    return free_reaches(root, "host", HOST_FREE, HOST_FREE_MAY_ASK)


def test_the_free_names_of_host_ask_no_question_of_the_disk():
    if module_file(PACKAGE, "host") is None:
        pytest.skip("host is line S's module and is not on this branch yet; the twins below hold the reading")
    assert [site.shown() for site in host_free_reaches(PACKAGE)] == []


def test_a_free_name_of_host_that_asks_the_disk_turns_the_test_red(tmp_path):
    root = _package(tmp_path, {"host.py": (
        "import os\n"
        "def absolute(p):\n    return os.path.join(here(), p)\n"
        "def here():\n    return _looked(os.getcwd())\n"
        "def _looked(p):\n    os.stat(p)\n    return p\n"
        "def enter(p):\n    return os.lstat(p)\n")})
    assert [site.shown() for site in host_free_reaches(root)] == ["host:7: os.stat"]


def test_free_names_of_host_on_words_and_the_current_directory_leave_it_green(tmp_path):
    root = _package(tmp_path, {"host.py": (
        "import os\n"
        "def absolute(p):\n    return os.path.abspath(p)\n"
        "def here():\n    return os.getcwd()\n"
        "def path_in_project(p, top):\n    return os.path.join(top, p)\n"
        "def enter(p):\n    return os.lstat(p)\n")})
    assert host_free_reaches(root) == []


def the_trusted_name_asks_one_thing(root: Path) -> None:
    """The function that HOST_FREE_MAY_ASK trusts by its name is there, and asks the system for the current directory, at one
    site, and for nothing else: read by the reader that reads host's free names"""
    module, name = _TRUSTED.split(".")
    tree = parse(root, module)
    assert tree is not None and name in _functions(tree), f"{module}.{name} is not there: a trusted name that is gone"
    sites = free_reaches(root, module, frozenset({name}))
    assert [site.what for site in sites] == ["os.getcwd"], "\n".join(site.shown() for site in sites)


# The modules of the package that import the view of a side of git, the reader of git's objects under it, or host, each
# with the reason. Today the view's own alone: NO COMMAND READS A SIDE, and the view came to main on that (question R0 to
# the designer of 2026-12-29). The first module that reads a side is entered here by its name, with its order
READS_A_SIDE = {"cli_side_view": "the view itself: over the reader of git's objects, and host for this machine"}
_OF_A_SIDE = frozenset({"cli_side_view", "cli_side_objects", "host"})


def readers_of_a_side(root: Path) -> Set[str]:
    """Every module below root that imports one of _OF_A_SIDE, at module level or inside a function"""
    names = (path.relative_to(root).with_suffix("").as_posix() for path in root.rglob("*.py"))
    return {name for name in names if imported_modules(root, name, parse(root, name)) & _OF_A_SIDE}


# ----- the one function that HOST_FREE_MAY_ASK trusts by its name

_TRUSTED = "unsearchable.here_or_refused"
_HOST_AS_IT_IS = ("import os\ndef absolute(path):\n    from headrace.unsearchable import here_or_refused\n"
                  "    return os.path.join(here_or_refused(), path)\n")


def test_the_trusted_name_is_the_one_function_that_the_free_names_of_host_may_ask():
    assert {name for name in HOST_FREE_MAY_ASK if not name.startswith("os.")} == {_TRUSTED}


def test_the_function_trusted_by_its_name_asks_for_the_current_directory_and_nothing_else():
    """G3: here_or_refused, and every function of unsearchable it calls, to the end, ask the system one thing, at one site"""
    the_trusted_name_asks_one_thing(PACKAGE)


@pytest.mark.parametrize("text, site", [
    ("import os\ndef here_or_refused():\n    return _where()[0]\n"
     "def _where():\n    os.stat('.')\n    return os.getcwd(), None\n", "unsearchable:5: os.stat"),
    ("import os\ndef here_or_refused():\n    return _where()[0]\n"
     "def _where():\n    return _looked(os.getcwd()), None\n"
     "def _looked(path):\n    os.stat(path)\n    return path\n", "unsearchable:7: os.stat"),
    ("import os\ndef here_or_refused():\n    here = os.getcwd()\n    return here or os.getcwd()\n", "unsearchable:4: os.getcwd"),
    ("import os\ndef here_or_refused():\n    return Place().path\n"
     "class Place:\n    def __init__(self):\n        self.path = os.getcwd()\n        os.stat(self.path)\n",
     "unsearchable:7: os.stat"),
    ("import os\ndef here_or_refused():\n    raise Gone(os.getcwd())\n"
     "class Base(OSError):\n    def __init__(self, path):\n        super().__init__(_looked(path))\n"
     "class Gone(Base):\n    pass\ndef _looked(path):\n    return os.stat(path)\n", "unsearchable:10: os.stat"),
    ("import os\ndef here_or_refused():\n    return Place.now(os.getcwd())\n"
     "class Place:\n    @staticmethod\n    def now(path):\n        os.stat(path)\n        return path\n", "unsearchable:7: os.stat"),
    ("import os\ndef here_or_refused():\n    if not os.getcwd():\n        raise Gone\n"
     "class Gone(OSError):\n    def __init__(self):\n        super().__init__(os.stat('.'))\n", "unsearchable:7: os.stat"),
    ("import os\ndef here_or_refused():\n    return (A if os.getcwd() else B)('x')\n"
     "class A:\n    def __init__(self, path):\n        os.stat(path)\nclass B(A):\n    pass\n", "unsearchable:6: os.stat"),
    ("import os\ndef here_or_refused():\n    return list(map(_looked, [os.getcwd()]))\n"
     "def _looked(path):\n    return os.stat(path)\n", "unsearchable:5: os.stat"),
    ("import os\ndef _looking(asked):\n    os.stat('.')\n    return asked\n"
     "@_looking\ndef here_or_refused():\n    return os.getcwd()\n", "unsearchable:3: os.stat"),
    ("import os\ndef here():\n    return os.getcwd()\n", "here_or_refused is not there"),
    ("", "here_or_refused is not there"),
], ids=["in _where", "in a third function", "twice", "in a class", "behind the base of a class",
        "a static method, through its class", "a class raised without a call", "a class chosen by a condition",
        "a function handed on", "a decorator", "the name is gone", "an empty module"])
def test_a_trusted_function_that_asks_more_or_is_gone_turns_the_guard_red(text, site, tmp_path):
    """G1, G2, G4: host.absolute is as it is, so the test of host's free names sees nothing of it"""
    root = _package(tmp_path, {"host.py": _HOST_AS_IT_IS, "unsearchable.py": text})
    with pytest.raises(AssertionError) as red:
        the_trusted_name_asks_one_thing(root)
    assert site in str(red.value)


# ----- that no command reads a side of git

def test_the_modules_that_read_a_side_of_git_are_the_ones_written_down():
    """G5. The view comes to main while no command uses it (R0): what holds that is this list"""
    assert readers_of_a_side(PACKAGE) == set(READS_A_SIDE)


@pytest.mark.parametrize("text", [
    "def run():\n    from headrace.cli_side_view import SideView\n    return SideView\n",
    "from . import host\n", "import headrace.cli_side_objects as objects\n"],
    ids=["the view, inside a function", "host", "the reader of objects"])
def test_a_command_that_reads_a_side_of_git_is_no_name_of_the_list(text, tmp_path):
    root = _package(tmp_path, {"cli_commands.py": text, "cli_side_view.py": "from headrace import host\n", "host.py": "",
                               "cli_side_objects.py": "", "checkers/__init__.py": "", "checkers/base.py": "import json\n"})
    assert readers_of_a_side(root) - set(READS_A_SIDE) == {"cli_commands"}


def _without(boundary: "Stops", module: str, name: Optional[str]) -> "Stops":
    """The boundary with one name taken out of a stop's list (name None: the stop itself taken out)"""
    named = dict(boundary.named)
    if module in named:
        if name is None:
            del named[module]
        else:
            named[module] = Boundary(named[module].reason, named[module].names - {name})
        return Stops(named, boundary.families)
    families = tuple(family._replace(boundary=Boundary(family.boundary.reason, family.boundary.names - {name}))
                     if family.holds(module) else family for family in boundary.families)
    return Stops(named, families)


# Each name added to a stop's list on the lead's ruling of section 9, with a loader module that takes it
ADDED_NAMES = [
    ("core_second_opinion_host", "consent_for",
     "from .core_second_opinion_host import consent_for\nconsent_for(r, c)\n"),
    ("core_second_opinion_host", "consent_item",
     "from .core_second_opinion_host import consent_item\nconsent_item(r)\n"),
    ("core_second_opinion_host", "OPTION", "from .core_second_opinion_host import OPTION\nx = OPTION\n"),
    ("checkers/package_names", "current_operation",
     "from .checkers.package_names import current_operation\ncurrent_operation()\n"),
    ("project_roots", "root_below_rules", "from .project_roots import root_below_rules\nroot_below_rules(p)\n"),
    ("project_roots", "BY_API", "from .project_roots import BY_API\nx = BY_API\n"),
]
_SECTION_9_STAND_INS = {"core_second_opinion_host.py": "", "checkers/__init__.py": "", "checkers/package_names.py": "",
                        "project_roots.py": "import os\ndef root_below_rules(p):\n    return os.stat(p)\n"}


@pytest.mark.parametrize("module, name, text", ADDED_NAMES, ids=[f"{m}.{n}" for m, n, _ in ADDED_NAMES])
def test_a_name_added_to_a_stop_s_list_is_free_and_without_it_the_guard_is_red(module, name, text, tmp_path):
    root = _package(tmp_path, {"config.py": text, **_SECTION_9_STAND_INS})
    assert sites_of(closure(root, ("config",), BOUNDARY), root, BOUNDARY) == []
    narrower = _without(BOUNDARY, module, name)
    assert f"{module}.{name}" in [site.what for site in sites_of(closure(root, ("config",), narrower), root, narrower)]


def test_project_roots_is_a_stop_and_without_it_its_questions_are_the_loader_s(tmp_path):
    root = _package(tmp_path, {"config.py": "from .project_roots import root_below_rules\nroot_below_rules(p)\n",
                               **_SECTION_9_STAND_INS})
    assert sites_of(closure(root, ("config",), BOUNDARY), root, BOUNDARY) == []
    open_ = _without(BOUNDARY, "project_roots", None)
    assert [site.shown() for site in sites_of(closure(root, ("config",), open_), root, open_)] == [
        "project_roots:3: os.stat"]


def test_the_row_of_may_replace_permits_its_one_call_and_no_other(tmp_path):
    root = _package(tmp_path, {
        "baseline_file.py": ("from .project_place import same_file\n"
                             "def may_replace(a, b):\n    return same_file(a, b)\n"
                             "def other(a, b):\n    return same_file(a, b)\n"),
        "project_place.py": ""})
    sites, _, _ = loader_sites(root)
    assert [site.shown() for site in sites] == ["baseline_file:5: project_place.same_file"]
    found = sites_of(closure(root, ("baseline_file",), BOUNDARY), root, BOUNDARY)
    assert unpermitted(found, [])[0] == found and len(found) == 2  # without the row, may_replace's call is a site


def test_every_permitted_row_has_a_reason_and_a_test():
    assert all(row.reason and row.test for row in PERMITTED)
    assert all(boundary.reason for boundary in BOUNDARY.values())
