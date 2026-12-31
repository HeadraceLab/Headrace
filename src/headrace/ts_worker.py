"""The tree-sitter worker process: tree-sitter parsing under a time limit and a memory limit.

The grammar libraries of the optional tree-sitter dependency take quadratic time on crafted input, py-tree-sitter 0.25
and later has no parse timeout, and an exception raised in its progress callback makes the interpreter segfault, so a
parse cannot be stopped from inside this process. Instead, every file is parsed in a resident worker subprocess,
owned by this process and started on the first tree-sitter parse (the round trip costs about a tenth of the parse
time: 200 JS files of 2 to 8 KB scan in 499 ms in process and 549 ms through the worker). The handle runs one worker;
inside handle.pool(scan_workers), which a parallel scan opens (ParallelScanner.scan_files), it runs up to
pool_workers(scan_workers) of them (the number of scan workers, capped by HEADRACE_TREE_SITTER_WORKERS), each started
when a request finds every running worker busy and each with the limits below; the extra workers end when the last
pool ends. The circuit breaker, the retry period and the remembered failures below belong to the handle, so the
workers of a pool share them (400 JS files of 4 to 8 KB: 1.14 s with one worker, 0.49 s with four):

- the worker is this interpreter (sys.executable -I, and -B when this process writes no bytecode) running
  run_worker() with the in-process parser of tree_sitter_parser (this module does not import it: the worker script
  does); requests and answers are JSON lines on its
  stdin and stdout ({"path", "content", "timeout"}, and "nesting" when the depth is asked, -> {"result": {...}} or {"error": "..."}), one request at a time;
- the first exchange with a new worker is a handshake: this process sends its sys.path ({"hello": {"sys_path": [...]}}),
  and the worker sets its own sys.path to it before importing headrace and the grammar libraries (it still runs with -I,
  so PYTHONPATH, the user site directory and the current directory count only through this process's sys.path), then
  answers with the grammars it could load and those installed that it could not load, with the reason
  ({"ready": {"languages": [...], "load_failures": {grammar: reason}}}, or {"error": "..."} when it could not
  import headrace). The parser treats a grammar as supported only when both sides have it (TreeSitterParser.supports_file);
  a file both sides support that the worker gives no result for fails with reason GRAMMAR_MISSING;
- each request has a time limit, HEADRACE_TREE_SITTER_TIMEOUT (seconds, default 2), counted from the request (after
  the handshake), and a memory limit, HEADRACE_TREE_SITTER_MEMORY_MB (default 512): on Linux the worker sets RLIMIT_AS
  on itself, and everywhere this process also watches the worker's resident memory while it waits. Over either limit,
  or when the worker exits during a request, the worker is killed and the request fails with TreeSitterFailure
  (reason TIMED_OUT, OVER_MEMORY or WORKER_FAILED); the caller then takes the regex path for that file. The next
  request starts a fresh worker. Starting the worker, handshake included, has its own limit,
  HEADRACE_TREE_SITTER_STARTUP_TIMEOUT (seconds, default 10), and is not attempted when sys.executable cannot run code
  as a Python interpreter (parse_isolation.python_child_check, the check the trial-parse subprocess makes);
- circuit breaker: requests that time out, exceed the memory limit, or end the worker process count toward the
  breaker (three in a row, MAX_CONSECUTIVE_FAILURES, disable the worker; it is retried after
  HEADRACE_TREE_SITTER_RETRY_SECONDS); grammar-missing and error answers do not count, since the worker answered. Each
  file counts at most one failure: languages() (the handshake) only starts the worker and counts nothing, a startup
  failure is kept on the handle, and the file's parse request fails with it at once (counted once) instead of
  starting the worker again, so one file waits for at most one startup limit; the next request starts the worker
  again. While the handle is disabled, no worker is started, every request fails at once with reason
  WORKER_DISABLED (the callers take the regex path), and one warning is logged; after HEADRACE_TREE_SITTER_RETRY_SECONDS
  (seconds, default 300) the next request is tried once: one that succeeds enables the handle again, one that fails
  disables it for another period, so a long-running process gets the worker back once the cause is gone. A request
  that succeeds resets the count, and reset_failures() enables the handle at once;
- the same content is not parsed again after a failure until it changes: the handle remembers the most recent
  counted failures by (path, content digest) (RECENT_FAILURES, 64, each with its time), and a request for the same
  content fails at once with the remembered reason, uncounted (TreeSitterFailure.counted is False), without waiting
  for a limit or starting the worker. check_file asks for the same file twice (the scan, then the function length
  check), and an MCP client may check one file again and again: such a file costs one failure and at most one
  limit. A file that parses (its content changed) is forgotten, whatever its content was, so its old content is a
  new request if it comes back, and an entry expires after HEADRACE_TREE_SITTER_RETRY_SECONDS, the breaker's own
  period. A failed start follows the same rule: it is charged to the first request and
  remembered under that file; after a counted failure the handshake (languages()) does not start the worker again,
  the next request for other content does (so the check of a file whose worker cannot start waits for one startup
  limit, not two);
- the worker never outlives this process: it is killed at exit (atexit), an idle worker ends on EOF once this process
  is gone, and a worker in the middle of a parse (which holds the GIL, so no thread in it can run) ends itself through
  an interval timer one second after the request's time limit, with the C function _exit as the SIGALRM handler so
  that it exits even from inside the C parse (POSIX; on Windows such a worker ends when the parse ends).

An invalid value of any of these variables (HEADRACE_TREE_SITTER_WORKERS included) is dropped: the default applies and a warning is logged once (see
"Environment variables" in docs/GUIDE.md); positive_setting is the reader, shared with HEADRACE_TREE_SITTER_MAX_KB (tree_sitter_parser, where an
infinite value is the largest limit).
"""
import atexit
import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import children
from .log import write_log
from .thread_mask import start_with_sigint_blocked
from .ts_worker_io import (  # noqa: F401  (re-exported: moved to ts_worker_io)
    _COUNTED_FAILURES, ANSWER_TOO_LARGE, answer_limit_bytes, DEFAULT_MEMORY_MB, DEFAULT_RETRY_SECONDS, DEFAULT_STARTUP_TIMEOUT, DEFAULT_TIMEOUT,
    DISABLED_DETAIL, GRAMMAR_MISSING, MAX_CONSECUTIVE_FAILURES, MEMORY_ENV, memory_limit_bytes, OVER_MEMORY,
    _POLL_SECONDS, pool_workers, positive_setting, RECENT_FAILURES, resident_bytes, RETRY_ENV, retry_seconds,
    _SELF_EXIT_GRACE, _Slot, STARTUP_TIMEOUT_ENV, startup_timeout_seconds, TIMED_OUT, TIMEOUT_ENV, timeout_seconds,
    TreeSitterFailure, _warn_once, _warned, _warned_lock, WORKER_DISABLED, WORKER_FAILED, WORKERS_ENV)
from .ts_worker_io import _WorkerIO
from .ts_languages import TSFileResult


# ---------- the worker side ----------

# Run in the worker before anything else: the handshake line on stdin carries the parent's sys.path, which becomes the
# worker's (the worker runs with -I, so nothing else puts PYTHONPATH, the user site directory or the current directory
# on it); argv[1] is the directory that holds the headrace package, appended in case it is not on that path; argv[2] the
# memory limit in bytes (RLIMIT_AS on Linux; macOS does not support lowering this kind of limit and the parent watches
# the worker's memory instead). When headrace or the parser cannot be imported, the worker answers the handshake with
# the error and exits, so the parent reports it instead of waiting
WORKER_SCRIPT = r"""
import json, sys
hello = json.loads(sys.stdin.buffer.readline())["hello"]
sys.path[:] = [str(entry) for entry in hello["sys_path"]]
if sys.argv[1] not in sys.path:
    sys.path.append(sys.argv[1])
limit = int(sys.argv[2])
if sys.platform.startswith("linux"):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except Exception:
        pass
try:
    from headrace.tree_sitter_parser import TreeSitterParser
    from headrace.ts_worker import run_worker
    parser = TreeSitterParser(use_worker=False)
except Exception as error:
    sys.stdout.buffer.write(json.dumps({"error": f"{type(error).__name__}: {error}"}).encode("utf-8") + b"\n")
    sys.stdout.flush()
    sys.exit(1)
# the worker never gives the old texts of the records added first back: their places travel in its answer
run_worker(parser._parse_for_answer, languages=parser.get_supported_languages(), hello=hello,
           load_failures=parser.load_failures())
"""


def worker_command() -> List[str]:
    """The worker's command line: this interpreter in isolated mode, with -B when this process writes no bytecode
    (parse_isolation.isolated_python, queue row AZL-32)"""
    from .parse_isolation import isolated_python
    return isolated_python() + ["-c", WORKER_SCRIPT, str(Path(__file__).resolve().parent.parent),
                                str(memory_limit_bytes())]


def _arm_self_exit() -> Optional[Any]:
    """Make SIGALRM end the worker at once, from inside C code too: returns the function that arms the timer for a
    number of seconds (None where interval timers are not available)"""
    try:
        import signal
        if not hasattr(signal, "setitimer") or not hasattr(signal, "SIGALRM"):
            return None
        signal.signal(signal.SIGALRM, lambda signum, frame: os._exit(signum))
        try:
            import ctypes
            libc = ctypes.CDLL(None)
            libc.signal.restype = ctypes.c_void_p
            libc.signal.argtypes = (ctypes.c_int, ctypes.c_void_p)
            libc.signal(signal.SIGALRM, ctypes.cast(libc._exit, ctypes.c_void_p))
        except Exception:
            pass
        return lambda seconds: signal.setitimer(signal.ITIMER_REAL, seconds)
    except Exception:
        return None


def _result_dict(result) -> Optional[Dict]:
    if result is None or isinstance(result, dict):
        return result
    return TSFileResult.answer(result)


def _request_line(file_path: str, content: str, timeout: float, nesting: bool) -> bytes:
    """One request line to the worker: the path, the content, the time limit, and "nesting" when the depth is asked"""
    request = {"path": file_path, "content": content, "timeout": timeout, **({"nesting": True} if nesting else {})}
    return json.dumps(request).encode("utf-8") + b"\n"


def _parse_request(parse, request: Dict):
    """parse of a request's path and content, asked for the nesting depth only when the request asks (so a stand-in
    parse(path, content) answers every other request as before)"""
    if request.get("nesting"):
        return parse(request["path"], request["content"], nesting=True)
    return parse(request["path"], request["content"])


def _answer(stdout, answer: Dict) -> None:
    stdout.write(json.dumps(answer).encode("utf-8") + b"\n")
    stdout.flush()


def run_worker(parse, languages: Optional[Iterable[str]] = None, hello: Optional[Dict] = None,
               load_failures: Optional[Dict[str, str]] = None) -> None:
    """The worker's main loop: answer the handshake, then each request line on stdin with one line on stdout until
    EOF. parse(path, content) returns a TSFileResult, a dict of its fields, or None; the worker process passes the
    in-process tree-sitter parser of this interpreter (WORKER_SCRIPT), tests pass stand-ins. languages is the list of
    grammars reported at the handshake (None: no list, and the parent relies on its own); hello is the handshake
    request when the caller has already read it from stdin (the worker script does, to set sys.path first);
    load_failures, {grammar: reason}, the grammars installed in the worker that could not be loaded, reported at the
    handshake as well."""
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    if hello is None:
        line = stdin.readline()
        if not line:
            return
    _answer(stdout, {"ready": {"languages": None if languages is None else list(languages),
                               "load_failures": dict(load_failures or {})}})
    arm = _arm_self_exit()
    while True:
        line = stdin.readline()
        if not line:
            return
        try:
            request = json.loads(line)
            timeout = float(request.get("timeout") or DEFAULT_TIMEOUT)
            if arm is not None:
                arm(timeout + _SELF_EXIT_GRACE)
            try:
                answer = {"result": _result_dict(_parse_request(parse, request))}
            finally:
                if arm is not None:
                    arm(0)
        except Exception as error:
            answer = {"error": f"{type(error).__name__}: {error}"}
        _answer(stdout, answer)


# ---------- the parent side ----------

def _read_lines(stream, lines: "queue.Queue", next_cap) -> None:
    """Reader thread: each line of the worker's stdout, read up to the limit next_cap() gives for it, the limit of the
    request it answers, taken before the line is read (children.read_line_capped: a longer line is read to its end
    and dropped, and children.LineOverCap is put in its place); then None, at EOF, when next_cap() gives None (the
    worker is discarded), or when the read meets any error (the worker's end for the request: never a traceback from
    this thread)"""
    try:
        while True:
            cap = next_cap()
            if cap is None:
                break
            line = children.read_line_capped(stream, cap)
            if line == b"":
                break
            lines.put(line)
    except Exception:  # whatever the read meets ends it, said to the request as the worker's end
        pass
    lines.put(None)


class TreeSitterWorker(_WorkerIO):
    """This process's handle on its resident worker subprocesses (see the module docstring): one worker, or, inside
    pool(), up to pool_size workers started on demand. Each worker handles one request at a time; the circuit breaker,
    the retry window and the remembered failures belong to the handle and are shared by its workers."""

    def __init__(self, command: Optional[List[str]] = None):
        self._command = command
        self._lock = threading.Lock()
        self._slot_free = threading.Condition(self._lock)  # notified whenever a worker is released
        self._slots: List[_Slot] = [_Slot()]  # the first one is the worker outside a pool (pid)
        self._pools: List[int] = []  # the sizes of the pools open now
        self._failures = 0  # consecutive counted failures
        self._disabled = False  # the circuit breaker: see the module docstring
        self._disabled_at = 0.0  # when it was disabled (time.monotonic), for the retry after the cooldown
        self._startup_failure: Optional[TreeSitterFailure] = None  # a failed start, kept for the next request
        # The most recent counted failures by (path, content digest), each with its time: see the module docstring
        self._recent_failures: "OrderedDict[Tuple[str, bytes], Tuple[TreeSitterFailure, float]]" = OrderedDict()
        # After a counted failure, the next request starts the worker again, the handshake does not
        self._restart_deferred = False

    @property
    def pid(self) -> Optional[int]:
        """The first worker's pid while it runs"""
        proc = self._slots[0].proc
        return proc.pid if proc is not None and proc.poll() is None else None

    @property
    def pool_size(self) -> int:
        """How many workers the handle may run now: 1 outside a pool, otherwise the largest open pool's size"""
        return max(self._pools, default=1)

    def start(self) -> None:
        """Start the first worker now, handshake included (parse() starts workers on demand). The first slot is held
        while it starts, the handle's lock is not (C11-8): a request for remembered content, or one another worker of
        a pool takes, is answered meanwhile"""
        with self._lock:
            slot = self._slots[0]
            while slot.busy:
                self._slot_free.wait()
            slot.busy = True
            self._restart_deferred = False
        try:
            self._ensure_started(slot)
        except TreeSitterFailure:
            with self._lock:
                self._release(slot)
            raise
        except BaseException:
            self._give_back_interrupted(slot)
            raise
        with self._lock:
            self._release(slot)

    def _give_back_interrupted(self, slot: _Slot) -> None:
        """The one way a slot is given back after an interrupt or another exception in the middle of a start or a
        request (C11-5; the look of 2026-12-22, k8l1-3): the worker, whose next line is not known any more, is ended,
        and the slot is released, for start(), languages() and parse() alike"""
        with self._lock:
            self._discard(slot)
            self._release(slot)

    def languages(self) -> Optional[Set[str]]:
        """The grammars a worker reported at its handshake (starting one when none runs); None when it reports no
        list (a stand-in), cannot be started (the failure is kept, counts nothing yet, and the next parse raises it
        at once without starting the worker again), is disabled, or is not started again here after a counted
        failure (the next parse starts it; a parse for remembered content does not need it)"""
        with self._lock:
            while True:
                if self._still_disabled() or self._startup_failure is not None or self._restart_deferred:
                    return None
                running = next((slot for slot in self._slots if slot.ready and slot.alive()), None)
                if running is not None:
                    return None if running.languages is None else set(running.languages)
                slot = self._acquire()
                if slot is not None:
                    break
                self._slot_free.wait()
        failure = None
        try:
            self._ensure_started(slot)
        except TreeSitterFailure as error:
            failure = error
        except BaseException:
            self._give_back_interrupted(slot)
            raise
        try:
            with self._lock:
                reported = slot.languages
                if failure is not None:
                    self._startup_failure = failure
                self._release(slot)
            return None if failure is not None or reported is None else set(reported)
        finally:
            del failure  # kept on the handle; this frame gives it up as it leaves (no traceback cycle through it)

    def load_failures(self) -> Dict[str, str]:
        """{grammar: reason} of the grammars a worker reported at its handshake as installed but not loadable
        (starting one when none runs, as languages() does); empty when it reports none or cannot be started"""
        self.languages()
        with self._lock:
            running = next((slot for slot in self._slots if slot.ready and slot.alive()), None)
            return dict(running.load_failures) if running is not None else {}

    def reset_failures(self) -> None:
        """Forget the failed requests, the remembered content included, and enable the handle again (the circuit
        breaker); the next request starts a worker as usual"""
        with self._lock:
            self._failures, self._disabled, self._startup_failure = 0, False, None
            self._restart_deferred = False
            self._recent_failures.clear()

    def _still_disabled(self) -> bool:
        """Whether the handle is disabled: after HEADRACE_TREE_SITTER_RETRY_SECONDS it is enabled for one request,
        which disables it again when it fails (the lock is held)"""
        if not self._disabled:
            return False
        if time.monotonic() - self._disabled_at < retry_seconds():
            return True
        self._disabled, self._failures = False, MAX_CONSECUTIVE_FAILURES - 1
        write_log("retrying the tree-sitter worker process after the cooldown", "info")
        return False

    def _note_failure(self, failure: TreeSitterFailure) -> None:
        """Count a failed request toward the circuit breaker (the lock is held). A request that was already under way
        on another worker of a pool when the handle was disabled counts nothing more"""
        if not failure.counted or self._disabled:
            return
        self._failures += 1
        self._restart_deferred = True
        if self._failures < MAX_CONSECUTIVE_FAILURES:
            return
        self._disabled, self._disabled_at, self._startup_failure = True, time.monotonic(), None
        self._restart_deferred = False  # the cooldown decides when the worker is tried again
        for slot in self._slots:
            if not slot.busy:  # a busy worker ends when its request gives it back (_release)
                self._discard(slot)
        write_log(f"{DISABLED_DETAIL}: {MAX_CONSECUTIVE_FAILURES} consecutive failures, the last one: {failure}; "
                  f"the regex path is used until the worker is tried again in {retry_seconds():g} seconds", "warning")

    def _ensure_started(self, slot: _Slot) -> None:
        """Start the slot's worker unless it runs (by the request that holds the slot, or with the lock held)"""
        if slot.alive():
            return
        self._discard(slot)
        if self._command is None:
            from .parse_isolation import python_child_check
            usable, detail = python_child_check()
            if usable is False:
                _warn_once("interpreter", f"{detail}; the tree-sitter worker process is unavailable and the regex "
                                          f"path is used")
                raise TreeSitterFailure(WORKER_FAILED, f"cannot start the tree-sitter worker process: {detail}")
        command = self._command or worker_command()
        try:
            slot.proc = children.start(command)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise TreeSitterFailure(WORKER_FAILED, f"cannot start the tree-sitter worker process: "
                                                   f"{getattr(error, 'strerror', None) or type(error).__name__}")
        slot.owner_pid = os.getpid()
        slot.lines, slot.caps = queue.Queue(), queue.Queue()
        start_with_sigint_blocked(threading.Thread(target=_read_lines, args=(slot.proc.stdout, slot.lines, slot.caps.get), daemon=True,
                                                   name="headrace-ts-worker-reader"))
        self._handshake(slot)

    def shutdown(self) -> None:
        """End every worker, once the requests under way are answered, or once the longest a request or a start can
        take has passed (C11-5: it runs at exit, and must not wait for ever)"""
        deadline = time.monotonic() + max(timeout_seconds(), startup_timeout_seconds()) + _SELF_EXIT_GRACE
        with self._lock:
            while any(slot.busy for slot in self._slots):
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self._slot_free.wait(left)
            for slot in self._slots:
                self._discard(slot)

    def parse(self, file_path: str, content: str, nesting: bool = False) -> Dict:
        """The worker's parse result for the file (the fields of a TSFileResult); raises TreeSitterFailure when a
        limit was exceeded (the time limit counts from the request, after the handshake), when the worker failed or
        reported an error (WORKER_FAILED; an error answer costs neither the worker nor the breaker), when it gave no
        result for the file (GRAMMAR_MISSING), or at once when the handle is disabled (WORKER_DISABLED). A start that
        failed in languages() is raised here at once, counted once, without starting the worker again. The same
        content as a remembered counted failure (see the module docstring) raises that failure's reason at once,
        uncounted, without a request; a result forgets the entries of the file's path. Inside a pool, a request that
        finds every worker busy starts another one up to the pool size, and otherwise waits for one"""
        timeout, limit = timeout_seconds(), memory_limit_bytes()
        request = _request_line(file_path, content, timeout, nesting)
        key = (file_path, hashlib.blake2b(content.encode("utf-8", "replace"), digest_size=16).digest())
        slot: Optional[_Slot] = None
        with self._lock:
            while True:
                if self._still_disabled():
                    raise TreeSitterFailure(WORKER_DISABLED, DISABLED_DETAIL)
                remembered = self._remembered(key)
                if remembered is not None:
                    raise TreeSitterFailure(remembered.reason, str(remembered), counted=False)
                failure, self._startup_failure = self._startup_failure, None
                if failure is not None:
                    break
                slot = self._acquire()
                if slot is not None:
                    if not slot.alive():
                        self._restart_deferred = False
                    break
                self._slot_free.wait()
        if slot is not None:
            cap = answer_limit_bytes(len(content.encode("utf-8", "replace")))
            try:
                result = self._request(slot, request, timeout, limit, cap)
            except TreeSitterFailure as error:
                failure = error
            except BaseException:
                self._give_back_interrupted(slot)
                raise
        with self._lock:
            if failure is None:
                self._failures = 0
                self._forget(file_path)
            else:
                self._note_failure(failure)
                if failure.counted:
                    self._remember(key, failure)
            if slot is not None:
                self._release(slot)
        if failure is not None:
            try:
                raise failure
            finally:
                del failure  # no cycle failure -> traceback -> this frame -> failure
        return result

    def _remembered(self, key: Tuple[str, bytes]) -> Optional[TreeSitterFailure]:
        """The counted failure remembered for this (path, content digest), unless it is older than
        HEADRACE_TREE_SITTER_RETRY_SECONDS (the lock is held)"""
        entry = self._recent_failures.get(key)
        if entry is None:
            return None
        failure, noted_at = entry
        if time.monotonic() - noted_at >= retry_seconds():
            del self._recent_failures[key]
            return None
        return failure

    def _remember(self, key: Tuple[str, bytes], failure: TreeSitterFailure) -> None:
        """Keep the failure for this (path, content digest) among the RECENT_FAILURES most recent ones (the lock is
        held)"""
        self._recent_failures.pop(key, None)
        # A copy without the traceback: the failure raised to the caller keeps it, the memo holds no caller frames
        self._recent_failures[key] = (TreeSitterFailure(failure.reason, str(failure), counted=failure.counted),
                                      time.monotonic())
        while len(self._recent_failures) > RECENT_FAILURES:
            self._recent_failures.popitem(last=False)

    def _forget(self, file_path: str) -> None:
        """Drop the entries of this path, whatever their content: the file parses now (the lock is held)"""
        for key in [key for key in self._recent_failures if key[0] == file_path]:
            del self._recent_failures[key]

    def _request(self, slot: _Slot, request: bytes, timeout: float, limit: int, cap: int) -> Dict:
        """One request to the slot's worker (the request holds the slot); cap, the limit of its answer"""
        self._ensure_started(slot)
        self._send(slot, request, "the tree-sitter worker process exited", cap)
        line = self._await_answer(slot, timeout, limit, TIMED_OUT, f"tree-sitter exceeded {timeout:g} seconds")
        answer = self._decode(slot, line)
        if "error" in answer:  # the worker is alive and answered: not counted toward the breaker
            raise TreeSitterFailure(WORKER_FAILED, f"the tree-sitter worker process reported an error for this file: "
                                                   f"{answer['error']}", counted=False)
        result = answer.get("result")
        if not result:
            raise TreeSitterFailure(GRAMMAR_MISSING, "the tree-sitter worker process gave no result for this file")
        return result


_global_worker: Optional[TreeSitterWorker] = None
_global_lock = threading.Lock()


def get_worker() -> TreeSitterWorker:
    """This process's worker handle; the worker is killed when this process exits"""
    global _global_worker
    with _global_lock:
        if _global_worker is None:
            _global_worker = TreeSitterWorker()
            atexit.register(_global_worker.shutdown)
        return _global_worker
