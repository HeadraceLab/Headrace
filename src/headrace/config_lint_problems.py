"""
Config lint problems - the file of each finding of rules check (the designer's answer 11 of 2026-11-27; the lead's
rulings of 2026-11-28); config_lint.rules_problems gives the findings at chosen levels

Each finding of config_lint.lint_rules is {"level", "message", "file"}: file is the project-relative path of the
configuration file the problem is in (the rules file, a family file, .headrace/enforcement.json, the baseline file), or
None for a finding in no single one (an info on the project, a .gitignore cap). lint_rules adds them through a
FindingList, whose file is the default of the phase it is in; a helper that spans files names the file itself.
"""

import contextlib
import logging
import threading
from typing import Callable, Dict, Iterator, List, Optional

from .config_keys import ENFORCEMENT_FILE, RULES_FILE

# The rules file and the enforcement configuration as the lint names them (the paths cli_init writes)
RULES_YAML, ENFORCEMENT_JSON = f".headrace/{RULES_FILE}", f".headrace/{ENFORCEMENT_FILE}"
# The levels that are problems: the errors and warnings of rules check; an info is none (the lead's reading 1)
PROBLEM_LEVELS = ("error", "warning")
_PHASE = object()  # add's file left out: the file of the phase

# The end of config_r's warning on an unknown key of the r section (its words only: its level is the verdict's, which
# config_r says)
R_UNKNOWN_KEY_TAIL = " is not a key of the r section, ignored"


class FindingList:
    """The findings of lint_rules in order, and add(level, message, file): file defaults to self.file, the file of the
    phase lint_rules is in"""

    def __init__(self):
        self.findings: List[dict] = []
        self.file: Optional[str] = None

    def __call__(self, level: str, message: str, file=_PHASE) -> None:
        self.findings.append({"level": level, "message": str(message),
                              "file": self.file if file is _PHASE else file})


def bound(add: Callable, file: Optional[str]) -> Callable:
    """add with its file fixed: for a helper whose findings all lie in one file"""
    return lambda level, message: add(level, message, file)


def verdict_findings(manager) -> List[dict]:
    """The findings of the loader's verdicts on manager's reads (config_not_read.Verdict), in order: each its level,
    its words and its file, as made where the loader said it (work order K11, field F1)"""
    from headrace.config_not_read import verdicts
    return [{"level": found.level, "message": found.words, "file": found.file} for found in verdicts(manager)]


class _ThreadCapture(logging.Filter):
    """The headrace logger's filter while some thread captures: a record of a capturing thread goes into that thread's
    list (a warning or above, one line per finding) and no further; every other record passes as before. A logger's
    filters run in the thread that logs, so the thread is the running one, not the record's field (which a host that
    sets logging.logThreads to False leaves empty)"""

    def __init__(self):
        super().__init__()
        self.lists: Dict[int, List[str]] = {}

    def filter(self, record) -> bool:
        messages = self.lists.get(threading.get_ident())
        if messages is None:
            return True
        if record.levelno >= logging.WARNING:
            from headrace.log import OWN_LINES, own_lines_split
            from headrace.visible import one_line
            # One line per finding: a multi-line reason (a YAML syntax error shows the offending line) on one line as
            # check's finding gives it (visible.one_line, TX-1); every other text is taken whole
            before, own, after = own_lines_split(record.getMessage(), getattr(record, OWN_LINES, None))
            messages.append(before + one_line(own) + after)
        return False


_CAPTURE = _ThreadCapture()
_CAPTURE_LOCK = threading.Lock()


@contextlib.contextmanager
def thread_capture() -> Iterator[List[str]]:
    """The warnings the headrace logger emits in the calling thread while the block runs, kept from its handlers; the
    filter sits on the logger while any thread captures (so that two lints in two threads, as two MCP calls, each
    get their own warnings only)"""
    from headrace.log import get_logger
    logger, ident, messages = get_logger(), threading.get_ident(), []
    with _CAPTURE_LOCK:
        outer = _CAPTURE.lists.get(ident)
        _CAPTURE.lists[ident] = messages
        if _CAPTURE not in logger.filters:
            logger.addFilter(_CAPTURE)
    try:
        yield messages
    finally:
        with _CAPTURE_LOCK:
            if outer is None:
                del _CAPTURE.lists[ident]
            else:
                _CAPTURE.lists[ident] = outer
            if not _CAPTURE.lists:
                logger.removeFilter(_CAPTURE)
