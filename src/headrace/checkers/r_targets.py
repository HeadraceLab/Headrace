"""
R targets file - the _targets.R rule of design section 9(a) (r.targets_file), split out of checkers/r_structure

_targets.R holds target definitions only: library() and require() (also wrapped in suppressPackageStartupMessages(),
suppressMessages() or suppressWarnings()), source() and tar_source(), the session set-up calls of TARGETS_CALLS, a
crew controller, a value assignment (the values of tar_map(), a controller) and the list of targets; every other
top-level statement is reported, each. A value assignment that reads data when the file runs (TARGETS_READERS,
outside a target's command) is reported too (decisions Addendum 8 (4)).
"""
from bisect import bisect_right
from typing import Dict, List, Set, Tuple

from .base import Violation, ruled

# The statements _targets.R may hold: these kinds, and the bare calls of TARGETS_CALLS or crew controllers
TARGETS_KINDS = frozenset({"library", "source", "target_list", "assignment", "literal_constant", "alias"})
TARGETS_CALLS = frozenset({"library", "require", "source", "tar_source", "options", "tar_option_set", "Sys.setenv",
                           "tar_config_set", "plan"})
TARGETS_MESSAGE = "_targets.R should hold target definitions only; move this into a function under R/"
# The data readers an assignment of _targets.R may not call: these names (bare, or qualified by base, utils,
# data.table or jsonlite), and the read_*() functions, bare or of TARGETS_READER_PACKAGES
TARGETS_READERS = frozenset({"read.csv", "read.table", "readRDS", "load", "fread", "fromJSON"})
TARGETS_READER_PACKAGES = frozenset({"readr", "readxl", "arrow", "yaml"})
TARGETS_READS_MESSAGE = "_targets.R reads data at definition time; make it a target"


def _last_segment(name: str) -> str:
    """A called name without its pkg:: qualifier"""
    return name.rsplit("::", 1)[-1].rsplit(":::", 1)[-1]


def targets_file_findings(rel: str, symbols) -> List[Violation]:
    """The findings of _targets.R (see the module docstring), one per offending top-level statement"""
    heads: Dict[int, str] = {}
    for call in sorted(symbols.calls, key=lambda call: call.args_span[0]):
        if call.top_level:
            heads.setdefault(call.line, _last_segment(call.name))
    reads = _reading_lines(symbols)
    found = []
    for line, kind in symbols.top_level:
        if kind == "assignment" and line in reads:
            found.append(Violation(type="script_structure", severity="warning", line=line, file=rel,
                                   message=TARGETS_READS_MESSAGE,
                                   suggestion="read the data in a target (tar_target(raw, read.csv(path)), with the "
                                              "path as a file target), so targets tracks it"))
            continue
        if kind in TARGETS_KINDS:
            continue
        head = heads.get(line, "") if kind == "other" else ""
        if head in TARGETS_CALLS or head.startswith("crew_controller_"):
            continue
        found.append(Violation(type="script_structure", severity="warning", line=line, file=rel,
                               message=TARGETS_MESSAGE,
                               suggestion="keep library(), tar_option_set() and the list of targets in _targets.R, "
                                          "and the functions under R/ (tar_source())"))
    return [ruled(violation, "r.targets_file") for violation in found]


def _reading_lines(symbols) -> Set[int]:
    """The statement lines of _targets.R whose code calls a data reader when the file runs, a call inside a target's
    command (the arguments of a tar_*() call) aside; a call is credited to the statement that starts last at or
    before its line"""
    starts = sorted(line for line, _ in symbols.top_level)
    commands = _merged(sorted(call.args_span for call in symbols.calls
                              if call.top_level and _last_segment(call.name).startswith("tar_")))
    begins = [start for start, _ in commands]
    found: Set[int] = set()
    for call in symbols.calls:
        if not call.top_level or not _is_reader(call.name):
            continue
        k = bisect_right(begins, call.args_span[0]) - 1
        if k >= 0 and call.args_span[0] <= commands[k][1]:
            continue
        at = bisect_right(starts, call.line) - 1
        if at >= 0:
            found.add(starts[at])
    return found


def _merged(spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Sorted spans joined where they overlap"""
    joined: List[Tuple[int, int]] = []
    for start, end in spans:
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return joined


def _is_reader(written: str) -> bool:
    """Whether a called name is a data reader (see TARGETS_READERS)"""
    name = _last_segment(written)
    package = written[:-len(name)].rstrip(":") if written != name else None
    if name in TARGETS_READERS and package in (None, "base", "utils", "data.table", "jsonlite"):
        return True
    return name.startswith("read_") and (package is None or package in TARGETS_READER_PACKAGES)
