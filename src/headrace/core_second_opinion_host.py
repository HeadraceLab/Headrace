"""
Core second opinion host - what the host says of a second opinion (the designer's answer 40 of 2026-11-27; the design
of 2026-11-28, sections 1.4 and 2.3): whether external commands are enabled for a project, and the limits a command
runs within. The host is whoever starts Headrace: a person, a CI job, the client that starts the MCP server, a program
on the Python API.

Consent (condition C1; the designer's answer 6 of 2026-12-19: "Binding the consent to the command (path or digest)
and running nothing until the host consents again is the consistent reading"). A command the rules name runs only
when the host has consented to THAT command for this project, outside every file Headrace reads as rules:

- the variable HEADRACE_EXTERNAL_COMMANDS (ENV), whose items are separated as a search path is, each
  <directory>=sha256:<hex>: the absolute path of the project directory and the identity of the command
  (program_identity: the digest of the argument list as the rules write it and, for a program kept in the project,
  of its bytes). The item is split at its LAST "=", so a directory holding "=" is read; on a system whose search path
  separator is ":" the colon of "sha256:" belongs to the item. The project is enabled for the command when its
  directory, links resolved, and the command's identity are one item. A bare directory (the form before 2026-12-22)
  enables nothing and is warned of once, with the exact item to set; any other item (1, a relative path, a directory
  that does not exist, a digest of another form) enables nothing and is warned of once: a switch would let a
  stranger's clone run its command on a host that enabled another project, and a directory alone would let a change
  of the rules or of a program kept in the project run what the host never saw;
- the option --external-commands=sha256:<hex> of check, report and pre-commit, and the argument
  external_commands="sha256:<hex>" of Headrace, for the call, its project and the command of that identity (consent
  and its digest on core_second_opinion.SecondOpinion; the designer's answer 10 (a) of 2026-12-22). The option
  without a digest, and True, enable nothing and say what to give.

consent_for is the one place that answers whether the host consented, and why not; program_identity is the one
function that makes the identity of a command (asked by consent_for, by headrace rules check, which prints the item
to set and runs nothing, and later by the key of remembered answers). A program reached only through the arguments
(a script given to an interpreter, python -m <module>) is not bound by its bytes: the argument list is.

No MCP tool and no tool argument enables: an agent must not choose the rules it is judged by. The first time a process
runs a provider it says so in one line on standard error (announce), with the argument list and what enabled it.

The limits (condition C2) are the host's alone: environment variables read as the tree-sitter worker's are, an
invalid value dropped for the default with one warning (ts_worker_io.positive_setting). No key of the rules raises
them: a repository cannot raise what protects the host from it.

The state of the limits lives here too: the breaker (three limit failures in a row leave a command alone for
RETRY_SECONDS, then one trial) and the answers remembered for REMEMBER_SECONDS under the project, the file's path,
the digest of its text and the argument list, both of the process; and the time the providers ran in the call that
is being made, against the budget. The budget counts per call (the designer's answer Q4 of 2026-11-30): one MCP tool
call, one command-line invocation, one call of a public method of the Python API (call(): a call made inside another
belongs to the outer one), so that a process that runs for days is bounded call by call, not once. Nothing of it is
written to disk. reset() forgets it all (the tests' isolation).
"""
import hashlib
import json
import os
import re
import sys
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Dict, Iterator, List, NamedTuple, Optional, Tuple

from . import children

ENV = "HEADRACE_EXTERNAL_COMMANDS"
OPTION = "--external-commands"
ARGUMENT = "external_commands"
# The digest the option or the argument holds when it was given without one (--external-commands alone, True)
BARE = ""

TIMEOUT_ENV = "HEADRACE_SECOND_OPINION_TIMEOUT"
MEMORY_ENV = "HEADRACE_SECOND_OPINION_MEMORY_MB"
MAX_KB_ENV = "HEADRACE_SECOND_OPINION_MAX_KB"
BUDGET_ENV = "HEADRACE_SECOND_OPINION_BUDGET"
LIMIT_VARIABLES = (TIMEOUT_ENV, MEMORY_ENV, MAX_KB_ENV, BUDGET_ENV)
# The defaults are the rows of the one table of child limits (children.LIMITS; line K8 L1)
DEFAULT_TIMEOUT = children.default("second opinion time")  # seconds, from the start of the process to its end
# of resident memory, watched where the system gives the reading (Linux, macOS)
DEFAULT_MEMORY_MB = int(children.default("second opinion memory"))
DEFAULT_MAX_KB = int(children.default("second opinion output"))  # of the text sent, and of the standard output read, each
# seconds the providers may run in one call, all files together (the addition A1; answer Q4)
DEFAULT_BUDGET = children.default("second opinion budget")
MAX_FAILURES = 3  # limit failures in a row before a command is left alone
RETRY_SECONDS = 300.0  # how long it is left alone, before one trial
REMEMBER_SECONDS = 300.0  # how long an answer is remembered in this process

# The value is shown as the program shows a path to a person: as it is, a control character escaped by the log's
# formatter (log.write_log through visible), not as Python's repr, which doubled every backslash of a Windows
# path
WRONG_ITEM = ("{env} names '{item}', which is not the absolute path of an existing directory: it enables external "
              "commands for no project")
WRONG_DIGEST = ("{env} names '{item}', whose digest is not sha256: followed by 64 lowercase hexadecimal digits: it "
                "enables external commands for no project")
# A bare directory, the item's form before 2026-12-22: it enables nothing; the warning gives the item to set
BARE_ITEM = ("{env} names the directory '{directory}' without the identity of a command, which enables nothing: to "
             "let the command {command} run for this project, set the item {item}")
# Why the host's consent does not reach the command the rules name (the end of the sentence of not_enabled)
ANOTHER_COMMAND = "enabled for another command ({given}); the rules now name {command} ({digest})"
CANNOT_CONSENT = "the program {program} cannot be consented to: {reason}"
# Why the option or the argument does not reach the command (question 10 (a): they name the command as the variable does)
NAMES_NONE = "{by} names no command: give {by}={digest} to let the rules' command {command} run"
NAMES_ANOTHER = "{by} names another command ({given}); the rules now name {command} ({digest})"
# The variable consents where the option or the argument names another command (the lead's ruling on choice 4): said
OVERRIDDEN = ("{by} names another command ({given}) than the rules do ({digest}); {env} is what enabled the run")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
ANNOUNCED = "[headrace] second opinion: running the command {command} ('{name}') for the project {project}, enabled by {by}"

_lock = threading.Lock()
_warned: set = set()
_announced: set = set()
# command key -> [limit failures in a row, the time it was left alone at (None: it is not)]
_breaker: Dict[Tuple, List] = {}
# the seconds the providers ran in the call being made (None: no call is being made)
_CALL: ContextVar[Optional[List[float]]] = ContextVar("headrace_second_opinion_call", default=None)
_answers: Dict[Tuple, Tuple[float, tuple]] = {}
clock: Callable[[], float] = time.monotonic  # the clock of the breaker and of the remembered answers (tests inject one)


def reset() -> None:
    """Forget everything this process holds of second opinions: the warnings given, the announcement, the breaker
    and the remembered answers"""
    global clock
    with _lock:
        _warned.clear()
        _announced.clear()
        _breaker.clear()
        _answers.clear()
        clock = time.monotonic


def _warn_once(key: str, message: str) -> None:
    with _lock:
        if key in _warned:
            return
        _warned.add(key)
    from .log import write_log
    write_log(message, "warning")


def _resolved(path) -> str:
    return os.path.normcase(os.path.realpath(os.fspath(path)))


class Why(NamedTuple):
    """Why a consent does not reach the command (ANOTHER_COMMAND, NAMES_NONE, NAMES_ANOTHER, CANNOT_CONSENT): the
    sentence's template and its values, so that each road writes the values a repository or a person typed by its own
    one writer (k9ab-1): the result holds them raw (str(), the lead's T-4: escaped once where a person reads it), the
    MCP instructions through mcp_sections._value (text(writer))"""
    template: str
    values: Tuple[Tuple[str, str], ...]

    def text(self, writer: Optional[Callable[[str], str]] = None) -> str:
        """The sentence, its typed values written by writer (None: raw); a list of digests checked against DIGEST
        is written as it is"""
        def written(key: str, value: str) -> str:
            if writer is None or (key == "given" and all(DIGEST.fullmatch(part) for part in value.split(", "))):
                return value
            return writer(value) if key in _TYPED else value
        return self.template.format(**{key: written(key, value) for key, value in self.values})

    def __str__(self) -> str:
        return self.text()


# The values of a Why that a repository's rules or a person typed (every other value is Headrace's own)
_TYPED = ("command", "program", "given")


def why(template: str, **values) -> Why:
    return Why(template, tuple((key, str(value)) for key, value in values.items()))


class ProgramIdentity(NamedTuple):
    """The identity of a command (program_identity): the argument list as the rules write it, the absolute path of
    the program it starts (None: none is found), whether that program is kept in the project (its bytes are then part
    of the digest), and the digest "sha256:<hex>"; None with why_not when it cannot be made (the program kept in the
    project cannot be read)"""
    command: Tuple[str, ...]
    program: Optional[str]
    kept: bool
    digest: Optional[str]
    why_not: Optional[Why] = None


class Consent(NamedTuple):
    """The host's consent for a command of a project (consent_for): what gave it (ENV, the option's or the argument's
    words; None: nothing did), the digest of the command, whether it is given, why not beyond "not enabled" (another
    command; a program that cannot be consented to; None otherwise), and the command's identity"""
    by: Optional[str]
    digest: Optional[str]
    given: bool
    why_not: Optional[Why]
    identity: ProgramIdentity


def _digest_of(command, data: Optional[bytes]) -> str:
    """sha256 over the canonical JSON of the argument list and, for a program kept in the project, a NUL byte and the
    program's bytes (a JSON text holds no NUL byte, so the two parts cannot be confused)"""
    made = hashlib.sha256(json.dumps(list(command), ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8", "surrogatepass"))
    if data is not None:
        made.update(b"\0")
        made.update(data)
    return "sha256:" + made.hexdigest()


def _kept_in(project_path, program: str) -> bool:
    """Whether the program lies in the project: by its text below the project directory, or (its directories' links
    resolved, the file's own name kept) by project_place.contains, K2's judge"""
    from .project_place import contains, within_text
    top = os.path.abspath(os.fspath(project_path))
    if within_text(top, os.path.abspath(program)):
        return True
    placed = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(program))), os.path.basename(program))
    return contains(os.path.realpath(top), placed).inside


def _program_bytes(project_path, program: str, shown: str) -> Tuple[Optional[str], Optional[Why]]:
    """(the digest part of a program kept in the project, None), or (None, why it cannot be consented to), or
    (None, None) where there are no bytes to bind (no regular file: a directory or a device is no program, and its
    run says so); read by the one reader of repository files (kind program, the cap on a source file) at each asking,
    so the bytes bound are those of this moment"""
    from .repository_files import ABSENT, DIRECTORY, FILE_KINDS, NOT_REGULAR, read_repository_file
    read = read_repository_file(project_path, program, FILE_KINDS["program"])
    if read.refusal is None:
        return hashlib.sha256(read.data).hexdigest(), None
    if read.refusal.kind in (ABSENT, DIRECTORY, NOT_REGULAR):
        return None, None
    return None, why(CANNOT_CONSENT, program=shown, reason=read.refusal.reason)


def program_identity(project_path, command) -> ProgramIdentity:
    """The identity of the command the rules name for the project: the one function that makes it (consent_for,
    headrace rules check and the key of remembered answers ask it). The program is the one core_second_opinion_run
    starts (program_of: a name with a slash in the project directory, a bare name on the host's search path)"""
    from .core_second_opinion_run import program_of
    found = program_of(list(command), project_path)
    program = os.path.abspath(found) if found is not None else None
    if program is None or not _kept_in(project_path, program):
        return ProgramIdentity(tuple(command), program, False, _digest_of(command, None))
    part, why_not = _program_bytes(project_path, program, command[0])
    if why_not is not None:
        return ProgramIdentity(tuple(command), program, True, None, why_not)
    if part is None:  # no regular file: the arguments alone are bound, and the run says what the program is
        return ProgramIdentity(tuple(command), program, False, _digest_of(command, None))
    return ProgramIdentity(tuple(command), program, True, _digest_of(command, part.encode("ascii")))


def consent_item(project_path, identity: ProgramIdentity) -> Optional[str]:
    """The item of ENV that consents to the command for the project, <directory>=sha256:<hex> (the directory with its
    links resolved); None when the command cannot be consented to"""
    if identity.digest is None:
        return None
    return f"{os.path.realpath(os.fspath(project_path))}={identity.digest}"


def _items(value: str) -> List[str]:
    """The items of the variable, separated as a search path is; where the separator is ":", the colon of "sha256:"
    joins the digest to its item"""
    pieces = [piece for piece in value.split(os.pathsep)]
    items: List[str] = []
    for piece in pieces:
        if os.pathsep == ":" and items and items[-1].endswith("=sha256"):
            items[-1] += ":" + piece
        else:
            items.append(piece)
    return [item for item in items if item]


def enabled_items() -> List[Tuple[str, Optional[str]]]:
    """The items of ENV as (the directory, links resolved; the digest, None for a bare directory); an item that is no
    absolute path of an existing directory, or whose digest has another form, enables nothing and is warned of once
    in this process"""
    found: List[Tuple[str, Optional[str]]] = []
    for item in _items(os.environ.get(ENV, "")):
        directory, sep, digest = item.rpartition("=")
        if not sep or not digest.startswith("sha256"):  # a bare directory (a directory holding "=" is read whole)
            directory, digest = item, None
        elif not DIGEST.fullmatch(digest):
            _warn_once(f"{ENV}={item}", WRONG_DIGEST.format(env=ENV, item=item))
            continue
        if os.path.isabs(directory) and os.path.isdir(directory):
            found.append((_resolved(directory), digest))
        else:
            _warn_once(f"{ENV}={item}", WRONG_ITEM.format(env=ENV, item=item))
    return found


def enabled_projects() -> List[str]:
    """The directories an item of ENV consents to a command for, links resolved (a bare directory consents to none)"""
    return [directory for directory, digest in enabled_items() if digest is not None]


def consent_for(project_path, command, consent: str = "", given: Optional[str] = None) -> Consent:
    """The host's consent for the command the rules name in the project: the one place that answers it. consent: the
    option's or the argument's words, given for this project by its caller, with given, the digest it names (BARE:
    none); else ENV, whose item must name the project directory and the command's identity (program_identity). A
    bare item for the project is warned of once, with the item to set; an item, the option or the argument for
    another command gives why_not, which the sentence of not_enabled ends with"""
    identity = program_identity(project_path, command)
    if identity.digest is None:
        return Consent(None, None, False, identity.why_not, identity)
    from .config_second_opinion import opinion_text, shown_command
    shown = shown_command(list(command))  # raw in a sentence of the result, escaped once where a person reads it (T-4)
    if consent and given == identity.digest:
        return Consent(consent, identity.digest, True, None, identity)
    here = _resolved(project_path)
    digests = [digest for directory, digest in enabled_items() if directory == here]
    if identity.digest in digests:  # the variable consents whatever an option or argument for another command says
        if consent:  # but not in silence: one line, once
            _warn_once(f"{consent}={given}|{identity.digest}", OVERRIDDEN.format(
                by=consent, given=given or "none", digest=identity.digest, env=ENV))
        return Consent(ENV, identity.digest, True, None, identity)
    if consent:
        template = NAMES_NONE if not given else NAMES_ANOTHER
        return Consent(None, identity.digest, False, why(template, by=consent, given=given, command=shown,
                                                         digest=identity.digest), identity)
    if None in digests:
        item = consent_item(project_path, identity)
        _warn_once(f"{ENV}={here}|{identity.digest}", BARE_ITEM.format(
            env=ENV, directory=os.path.realpath(os.fspath(project_path)), command=opinion_text(shown), item=item))
    others = [digest for digest in digests if digest is not None]
    why_not = why(ANOTHER_COMMAND, given=", ".join(others), command=shown, digest=identity.digest) if others else None
    return Consent(None, identity.digest, False, why_not, identity)


# The largest value of a limit in its smallest unit (seconds, bytes) that is used: beyond it a value cannot be used,
# and the default stands (the lead's ruling on the security review, 2026-11-30: whatever its form)
_LARGEST = 2 ** 62


def _setting(name: str, default: float, unit: int = 1) -> float:
    """The variable as a positive number whose amount in the smallest unit can be used; the default otherwise, with
    one warning (ts_worker_io.positive_setting's, for a value that is no positive finite number)"""
    from .ts_worker_io import _warn_once, positive_setting
    value = positive_setting(name, default)
    if value * unit < _LARGEST:
        return value
    raw = os.environ.get(name, "")
    from .visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
    _warn_once(f"{name}={raw}",
               f"{name} should be a positive number; using the default {default:g}: {shown_value(raw)}")
    return default


def time_limit_seconds() -> float:
    return _setting(TIMEOUT_ENV, DEFAULT_TIMEOUT)


def memory_megabytes() -> float:
    return _setting(MEMORY_ENV, DEFAULT_MEMORY_MB, 1024 * 1024)


def max_kilobytes() -> float:
    return _setting(MAX_KB_ENV, DEFAULT_MAX_KB, 1024)


def max_bytes() -> int:
    return int(max_kilobytes() * 1024)


def budget_seconds() -> float:
    return _setting(BUDGET_ENV, DEFAULT_BUDGET)


def announce(command: str, name: str, project_path, by: str) -> None:
    """The one line on standard error of the first run of a provider in this process"""
    with _lock:
        if _announced:
            return
        _announced.add(True)
    from .visible import visible
    print(visible(ANNOUNCED.format(command=command, name=name, project=os.fspath(project_path), by=by)),
          file=sys.stderr)


def command_key(project_path, command: List[str]) -> Tuple:
    return (_resolved(project_path), tuple(command))


def left_alone(key: Tuple) -> Optional[int]:
    """The whole seconds until a command the breaker left alone is tried again; None when it may run (after
    RETRY_SECONDS it is enabled for one trial, which leaves it alone again when it fails at a limit)"""
    with _lock:
        state = _breaker.get(key)
        if state is None or state[1] is None:
            return None
        waited = clock() - state[1]
        if waited < RETRY_SECONDS:
            return max(1, int(RETRY_SECONDS - waited + 0.999))
        state[0], state[1] = MAX_FAILURES - 1, None
        return None


@contextmanager
def call() -> Iterator[None]:
    """One call for the length of the block: the providers' time counts toward one budget within it; a block inside
    another belongs to the outer call, so it starts with the outermost block and ends with it"""
    if _CALL.get() is not None:
        yield
        return
    token = _CALL.set([0.0])
    try:
        yield
    finally:
        _CALL.reset(token)


def note_run(key: Tuple, seconds: float, limit_failure: bool) -> None:
    """A run of the command ended: its time counts toward the budget of the call being made, and a limit failure
    toward the breaker (any other end starts the count again)"""
    spent = _CALL.get()
    if spent is not None:
        spent[0] += max(0.0, seconds)
    with _lock:
        state = _breaker.setdefault(key, [0, None])
        if not limit_failure:
            state[0] = 0
            return
        state[0] += 1
        if state[0] >= MAX_FAILURES:
            state[1] = clock()


def over_budget() -> bool:
    """Whether the providers have run for the budget in the call being made: no file not yet asked is asked then
    (outside every call an asking is a call of its own, which the time limit bounds)"""
    return spent_seconds() >= budget_seconds()


def spent_seconds() -> float:
    """The seconds the providers ran in the call being made (0 outside every call)"""
    spent = _CALL.get()
    return spent[0] if spent is not None else 0.0


def answer_key(project_path, rel: str, text: str, command: List[str]) -> Tuple:
    digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    return (_resolved(project_path), rel, digest, tuple(command))


def remembered(key: Tuple) -> Optional[tuple]:
    """The findings of an answer given for the key within REMEMBER_SECONDS; None when none is remembered"""
    with _lock:
        held = _answers.get(key)
        if held is None:
            return None
        if clock() - held[0] >= REMEMBER_SECONDS:
            del _answers[key]
            return None
        return held[1]


def remember(key: Tuple, findings: tuple) -> None:
    """Remember an answer (never a failure: the next check asks again, and the breaker bounds the waiting)"""
    with _lock:
        now = clock()
        for old in [name for name, held in _answers.items() if now - held[0] >= REMEMBER_SECONDS]:
            del _answers[old]
        _answers[key] = (now, findings)
