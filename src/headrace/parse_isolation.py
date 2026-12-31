"""Pre-screening and isolation before parsing (option HEADRACE_PARSE_ISOLATION): source is rejected outright, with no
subprocess (except at the off level), when the dot count of an import name reaches the threshold, when a single name's
estimated memory is at least the budget, or when the estimates for the whole file add up to at least the budget; at the
default level, only source larger than 1 MB and, before 3.12, source with too many opening braces is first trial-parsed
in a resource-limited subprocess.

The CPython parser itself has several kinds of pathological cost that cannot be contained within this process: an
extremely long dotted name (import a.b.b…) takes memory quadratic in its number of segments, and before 3.12 a huge
number of replacement fields in a single f-string takes quadratic time. A guarded caller could use these to make the
MCP server run out of memory or stop responding for a long time. The trial parse runs in a subprocess; exceeding the
memory or time limit, or crashing, is treated as "code too complex" (the caller records it as
parse_error), and the source is parsed in this process only after the subprocess succeeds.

Three levels: off does no pre-screening and no isolation (the same as not having this option); suspicious (the default)
isolates only source that pre-screening flags as suspicious; all always isolates first.
Pre-screening looks at five things: source over 1 MB (trial parse first); too many opening braces before 3.12 (trial
parse first); a single name in an import statement whose dot count reaches the threshold (rejected outright); a name
below the dot threshold whose worst-case estimated parsing memory is at least the budget (a name with very long
segments; also rejected outright, because after the subprocess trial parse "succeeds" this process still has to parse
it again, and from 3.13 on parsed names are also interned permanently, so a trial parse does not help); the estimates of
all dotted import names in the whole file adding up to at least the file budget (many names each under the budget; also
rejected outright).
Import lines inside multi-line triple-quoted strings, such as docstrings, are text and are left out (see _string_spans).
Memory limit HEADRACE_PARSE_MEMORY_MB (default 1024); time limit HEADRACE_PARSE_TIMEOUT seconds (default 5).
The defaults come from measurements: across 2466 files in 7 real codebases, the slowest single-file parse took 55 ms
and the largest file was 561 KB; none of them triggers a trial parse.
On Linux the subprocess additionally gets RLIMIT_AS; macOS does not support lowering this kind of limit, so the parent
process polls the subprocess's actual memory.
If the parent process is killed, the subprocess ends through its own CPU time limit (RLIMIT_CPU, POSIX). The subprocess
reports its result on stdout; the exit code is not consulted.
"""
import math
import os
# A seam of the tests that stub subprocess through this module (tests/test_review9_iso_trial.py: iso.subprocess.Popen);
# children.start looks subprocess.Popen up at the call, so such a stand-in is reached
import subprocess  # noqa: F401
import sys
import threading
import time
from typing import List, Optional, Set, Tuple

from .budgets import Where, over_budget_words
from . import children
from .children import resident_bytes
from .log import write_log
from .prescreen import (  # noqa: F401  (re-exported: moved to prescreen)
    _AFTER_KEYWORD, _BYTES_PER_CHAR, DOTTED_SEGMENTS, _expansion, _has_long_import, HEAVY_FILE_BUDGET,
    HEAVY_NAME_BUDGET, _IMPORT_END, _IMPORT_KEYWORDS, _INLINE_SPACE, _LEX_CODE, _LEX_LINE_END, _LEX_STRING_END,
    _measure_file, _measure_imports, _measure_names, _measure_statements, _NAME_HEAVY, _NAME_LONG, _NAME_OK,
    _NFKC_EXPANSION, _SCAN_CHUNK, _scan_imports, _scan_names, _SEPARATORS_AS_COMMA, _starts_statement,
    _STATEMENT_BOUNDARY, _string_spans, _TEMPLATE_PREFIX)

MODE_ENV = "HEADRACE_PARSE_ISOLATION"
MEMORY_ENV = "HEADRACE_PARSE_MEMORY_MB"
TIMEOUT_ENV = "HEADRACE_PARSE_TIMEOUT"
MODES = ("off", "suspicious", "all")
DEFAULT_MODE = "suspicious"
DEFAULT_MEMORY_MB = int(children.default("trial parse memory"))  # the rows of the trial-parse child (children.LIMITS)
DEFAULT_TIMEOUT = children.default("trial parse time")

# Wording of the "code too complex" reasons, defined once: every reason starts with TOO_COMPLEX, and checkers/base.py
# imports these same constants to classify a parse_error by its reason (nesting too deep; a name rejected outright by
# its worst-case estimate, and of those the whole-file total; a name with too many segments). The reasons below are
# spelled out in full, so the documents can quote them as they are; tests keep every reason in line with these words
TOO_COMPLEX = "code too complex"
NESTED_TOO_DEEP = "nesting too deep"
WORST_CASE_ESTIMATE = "in the worst case"
FILE_TOTAL_ESTIMATE = "of memory in total"
IMPORT_STATEMENT = "import statement"

# Pre-screening thresholds: source with more than ISOLATE_ABOVE_CHARS characters, or, before 3.12, more than
# MAX_BRACES_BEFORE_312 opening braces is first trial-parsed in a subprocess (default level); a single name in an
# import statement with at least DOTTED_SEGMENTS dots is rejected outright, with no subprocess
ISOLATE_ABOVE_CHARS = 1024 * 1024
MAX_BRACES_BEFORE_312 = 20000
_POLL_SECONDS = 0.02
# The most bytes of the verdict the trial-parse child writes that are read ("lag:" and a digit, or nothing)
_VERDICT_CAP = 256

# The subprocess first sets limits on itself (arguments: memory limit in bytes, time limit in seconds). Even when the
# parent process is killed and stops polling, the subprocess must not run forever: on POSIX it sets RLIMIT_CPU and ends
# once its CPU time exceeds "the time limit rounded up, plus 1 second" (normally the parent's time limit comes first).
# The default action of SIGXCPU writes a core file (and on macOS also pops up a crash report), so it is taken over: a
# Python-level handler can run only after the C code (one very long ast.parse) returns, so the C function _exit is used
# directly as the handler, exiting as soon as the signal arrives; the hard limit is 1 second later, at which point
# Linux sends SIGKILL (macOS does not enforce the hard limit). On Linux RLIMIT_AS is set as well; Windows has no
# resource module
_CHILD_LIMITS = r"""
import sys
limit, seconds = int(sys.argv[1]), float(sys.argv[2])
try:
    import resource
except ImportError:
    resource = None
if resource is not None:
    try:
        import math, os, signal
        signal.signal(signal.SIGXCPU, lambda signum, frame: os._exit(signum))
        try:
            import ctypes
            libc = ctypes.CDLL(None)
            libc.signal.restype = ctypes.c_void_p
            libc.signal.argtypes = (ctypes.c_int, ctypes.c_void_p)
            libc.signal(signal.SIGXCPU, ctypes.cast(libc._exit, ctypes.c_void_p))
        except Exception:
            pass
        soft = int(math.ceil(seconds)) + 1
        hard = resource.getrlimit(resource.RLIMIT_CPU)[1]
        if hard == resource.RLIM_INFINITY:
            resource.setrlimit(resource.RLIMIT_CPU, (soft, soft + 1))
        else:
            resource.setrlimit(resource.RLIMIT_CPU, (min(soft, hard), min(soft + 1, hard)))
    except Exception:
        pass
    if sys.platform.startswith("linux"):
        try:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        except Exception:
            pass
"""
# The verdict is written to stdout before exiting: lag:0 success, lag:3 an ordinary error such as a syntax error (this
# process's own parse gives the reason), lag:4 out of memory, lag:5 nesting too deep.
# Nesting too deep is a fixed interpreter limit (RecursionError while building the syntax tree from 3.11 on, and the
# MemoryError "Parser stack overflowed" from the parser's own nesting limit from 3.12 on); it is independent of the
# memory and time limits and is a definitive result; any other MemoryError relates to the memory limit.
# On 3.10 and 3.11 the parser reports nesting too deep as a MemoryError with no message, which cannot be told apart from
# genuine memory exhaustion and can only be treated as out of memory.
# The parent does not rely on the exit code: when SIGCHLD=SIG_IGN is inherited, the subprocess is reaped automatically
# and wait() always gets exit code 0
# Its first act unblocks SIGINT: a child started from a thread born with SIGINT blocked (a nested parse inside the
# parse thread, ruling F21) inherits the block and would survive an interrupt
CHILD_SCRIPT = r"""
import signal
if hasattr(signal, "pthread_sigmask"):
    signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGINT,))
""" + _CHILD_LIMITS + r"""
import ast
data = sys.stdin.buffer.read()
outcome = []

def parse():
    try:
        ast.parse(data.decode("utf-8", "surrogatepass"))
        outcome.append(0)
    except RecursionError:
        outcome.append(5)
    except MemoryError as error:
        outcome.append(5 if str(error).startswith("Parser stack overflowed") else 4)
    except Exception:
        outcome.append(3)

if sys.version_info < (3, 11):
    # On 3.10 parse in a large-stack thread, as this process does: deep nesting must not actually segfault (macOS pops up a report for every crash)
    import threading
    try:
        threading.stack_size(256 * 1024 * 1024)
        worker = threading.Thread(target=parse)
        worker.start()
        worker.join()
    except (ValueError, RuntimeError):
        parse()
else:
    parse()
code = outcome[0] if outcome else 4
sys.stdout.buffer.write(b"lag:%d" % code)
sys.stdout.flush()
sys.exit(code)
"""
_VERDICT_OK = (b"lag:0", b"lag:3")
_VERDICT_OUT_OF_MEMORY = b"lag:4"
_VERDICT_TOO_DEEP = b"lag:5"


class TooComplex(MemoryError):
    """Raised for "code too complex" (the caller records it as parse_error). transient True means the result
    depends on machine load or limit settings (trial parse timed out, exceeded the memory limit, ran out of memory, was
    killed by a signal, exited abnormally, or gave no result) and should not be cached long-term; False means a
    definitive result (a name in an import statement too long, rejected outright by pre-screening; code nested too
    deep, beyond the interpreter's fixed limit)"""

    def __init__(self, message: str, transient: bool):
        super().__init__(message)
        self.transient = transient

    def __reduce__(self):
        # Keep transient when passed between processes (pickle)
        return type(self), (str(self), self.transient)


_warned: Set[tuple] = set()
_warned_lock = threading.Lock()


def _warn_once(key: tuple, message: str) -> None:
    with _warned_lock:
        if key in _warned:
            return
        _warned.add(key)
    write_log(message, "warning")


def current_mode() -> str:
    raw = os.environ.get(MODE_ENV, "")
    value = raw.strip().lower()
    if not value:
        return DEFAULT_MODE
    if value in MODES:
        return value
    from .visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
    _warn_once(("mode", raw),
               f"{MODE_ENV} should be off, suspicious, or all; treating it as {DEFAULT_MODE}: {shown_value(raw)}")
    return DEFAULT_MODE


def _positive(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if math.isfinite(value) and value > 0 else default


def isolation_memory_limit_bytes() -> int:
    return int(_positive(MEMORY_ENV, DEFAULT_MEMORY_MB) * 1024 * 1024)


def isolation_timeout_seconds() -> float:
    return _positive(TIMEOUT_ENV, DEFAULT_TIMEOUT)


def looks_expensive(source: str) -> bool:
    """Cheap (linear) pre-screening: return True for source that may trigger pathological parser costs"""
    return _needs_trial(source) or _scan_imports(source) != _NAME_OK


def _needs_trial(source: str) -> bool:
    """Source that needs a trial parse in a subprocess first: very large source, or, before 3.12, a huge number of braces (f-string parsing takes quadratic time)"""
    if len(source) > ISOLATE_ABOVE_CHARS:
        return True
    return sys.version_info < (3, 12) and source.count("{") > MAX_BRACES_BEFORE_312


# The reading of a child's resident memory, kept under its old name: it lives in children (line K8 L1)
_resident_bytes = resident_bytes


_child_check: Optional[bool] = None
_child_check_lock = threading.Lock()


def isolated_python() -> List[str]:
    """The start of the command line of a child interpreter: this interpreter in isolated mode (-I), and with -B when
    this process writes no bytecode (sys.dont_write_bytecode, set by -B or PYTHONDONTWRITEBYTECODE), since -I ignores
    PYTHONDONTWRITEBYTECODE and the child would write bytecode the caller asked not to have (queue row AZL-32). Every
    place that starts a child interpreter begins with it: python_child_check, trial_parse, the custom pattern probe
    (checkers.regex_probe) and the tree-sitter worker (ts_worker)"""
    return [sys.executable, "-I"] + (["-B"] if sys.dont_write_bytecode else [])


def python_child_check() -> Tuple[Optional[bool], str]:
    """Whether sys.executable can run code as a Python interpreter (it cannot under PyInstaller-style packaging or in
    an embedded interpreter): (True, ""), (False, why not), or (None, why not) when no subprocess could be created
    this time. Shared by the trial-parse subprocess and the tree-sitter worker process (ts_worker).
    Only definitive results are cached (the subprocess ran and either is or is not Python); a temporary failure to
    create a process (e.g. the process count briefly at its limit) is not cached and is retried next time, so a single
    sporadic failure cannot disable isolation for the whole lifetime of the process"""
    global _child_check
    with _child_check_lock:
        if not sys.executable:
            # In an embedded interpreter this may be None or an empty string: a Python subprocess definitely cannot be started. Check it first every time so Popen does not raise TypeError
            _child_check = False
            return False, "sys.executable is empty"
        if _child_check is not None:
            return _child_check, "" if _child_check else f"{sys.executable} cannot run as a Python interpreter"
        token = "headrace-child-ok"
        ran = children.run_once(isolated_python() + ["-c", f"print({token!r})"],
                                seconds=children.default("python check time"), cap=_VERDICT_CAP)
        if isinstance(ran, children.NotStarted):
            return None, ran.detail
        if not isinstance(ran, children.Finished):  # past its time: no answer this time, nothing cached
            return None, type(ran).__name__
        _child_check = ran.exit_code == 0 and ran.out.strip() == token.encode()
        return _child_check, "" if _child_check else f"{sys.executable} cannot run as a Python interpreter"


def _python_child_works() -> bool:
    """python_child_check for the trial parse: when the interpreter is unusable, warn once and fall back from trial
    parse to direct parsing"""
    usable, detail = python_child_check()
    if usable is None:
        _warn_once(("spawn",), f"cannot start the trial-parse subprocess, parsing directly this time: {detail}")
        return False
    if not usable:
        _warn_once(("child",), f"{detail}; parse isolation is unavailable, parsing directly instead")
    return usable


def _raise_for_verdict(verdict: bytes, code: int) -> None:
    """Raise the TooComplex of a trial parse whose subprocess left verdict and exited with code; return for a
    successful parse (part of trial_parse)"""
    if verdict in _VERDICT_OK:
        return
    if verdict == _VERDICT_TOO_DEEP:
        raise TooComplex("code too complex: nesting too deep, beyond the interpreter's fixed limit (unrelated to the memory and time limits)", transient=False)
    if verdict == _VERDICT_OUT_OF_MEMORY:
        note = "" if sys.version_info >= (3, 12) else " (before 3.12, the parser also reports out of memory when its nesting depth exceeds the limit)"
        raise TooComplex(f"code too complex: out of memory during the trial parse{note}", transient=True)
    # No verdict given: killed by the system (out of memory, etc.), crashed, or exited abnormally. The exit code is used
    # only to word the reason, never to decide success or failure
    if code < 0:
        raise TooComplex(f"code too complex: the interpreter crashed during the trial parse (signal {-code})", transient=True)
    if code == 0:
        raise TooComplex("code too complex: the trial parse gave no result", transient=True)
    raise TooComplex(f"code too complex: the trial parse exited abnormally (exit code {code})", transient=True)



def trial_parse(source: str) -> None:
    """Trial-parse in a subprocess; raise TooComplex (transient=True) when it exceeds the memory or time limit,
    crashes, or runs out of memory, and TooComplex with transient=False when nesting is too deep (the reasons all start
    with "code too complex").
    Ordinary failures such as syntax errors are not reported here; this process's own parse gives the exact reason and
    line number. When the subprocess cannot be started, warn once and return."""
    if not _python_child_works():
        return
    limit, timeout = isolation_memory_limit_bytes(), isolation_timeout_seconds()
    data = source.encode("utf-8", "surrogatepass")
    try:
        proc = children.start(isolated_python() + ["-c", CHILD_SCRIPT, str(limit), repr(timeout)])
    except OSError as e:
        _warn_once(("spawn",), f"cannot start the trial-parse subprocess, parsing directly instead: {e.strerror or type(e).__name__}")
        return
    why = children.INTERRUPT  # over a limit, or interrupted while writing or waiting: the child is not left behind
    try:
        # The time limit counts from before the write (C11-8): a child that does not read its input cannot hold the
        # parse; the write runs in a thread of children's, so an interrupt reaches this one
        deadline = time.monotonic() + timeout
        if children.feed_within(proc, data, deadline) == children.LATE:
            passed = children.TimedOut()
        else:
            passed = children.wait_within(proc, deadline - time.monotonic(), memory=limit, reading=_resident_bytes)
        if isinstance(passed, children.TimedOut):
            why = children.LIMIT
            raise TooComplex(f"code too complex: trial parse exceeded {timeout:g} seconds", transient=True)
        if isinstance(passed, children.OverMemory):
            why = children.LIMIT
            raise TooComplex(f"code too complex: trial parse used more than {limit // (1024 * 1024)} MB of memory", transient=True)
        why, code = children.DONE, proc.returncode
        # the subprocess has exited: only a few bytes; a read that fails gives no verdict
        verdict = children.read_capped(proc.stdout, _VERDICT_CAP, time.monotonic() + children.DRAIN_SECONDS).data.strip()
    finally:
        children.end(proc, why)
        children.close_streams(proc)
    _raise_for_verdict(verdict, code)  # the verdict the subprocess left, or its exit code when it left none


# What holds the names Python's pre-screen weighs: its import statements (budgets.Where)
_IMPORTS = Where("the import statement", "the import statements")


def guard(source: str) -> None:
    """Decide from the current option whether to trial-parse in a subprocess first (see the module docstring). An
    extremely long name in an import statement is judged too complex outright: the cost grows with the square of the
    number of segments, and after the subprocess "succeeds" within the memory limit, parsing again in this process would
    still take a lot of memory.
    A name below the dot threshold whose estimated memory is at least the budget is likewise rejected outright with no
    subprocess: a trial parse does not help, since after the subprocess "succeeds" this process still has to parse it
    again, and from 3.13 on parsed names are also interned permanently. The result depends only on the constant budget,
    not on machine state, so transient=False (when the estimate is also not below the memory limit, the reason gets an
    extra clause, which the suggestion classification relies on). When the combined estimate of the dotted import names
    in the whole file is at least the file budget, the file is likewise rejected outright (the per-name rule takes
    precedence)"""
    mode = current_mode()
    if mode == "off":
        return
    names, estimate, total = _measure_file(source)
    # The words of each refusal are the row "names" of budgets.TABLE, the one copy every language says, with what held
    # the name in Python's words (ruling 5 of brief w76 at line R-E)
    if names == _NAME_LONG:
        raise TooComplex(over_budget_words("names", "segments", where=_IMPORTS), transient=False)
    if names == _NAME_HEAVY:
        if estimate >= HEAVY_NAME_BUDGET:
            limit = isolation_memory_limit_bytes()
            # Add a clause when the estimate is also not below the memory limit: the suggestion classification relies on
            # it; below the limit it is left out, so nobody is led to think raising the limit would help
            note = f", also not below the memory limit of {limit // (1024 * 1024)} MB" if estimate >= limit else ""
            raise TooComplex(over_budget_words("names", "name", measure=estimate, where=_IMPORTS) + note, transient=False)
        raise TooComplex(over_budget_words("names", "file", measure=total, where=_IMPORTS), transient=False)
    if mode == "suspicious" and not _needs_trial(source):
        return
    trial_parse(source)
