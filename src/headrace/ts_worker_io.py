"""The settings and the pipe of the tree-sitter worker handle (a mixin of TreeSitterWorker): the limits read from the
environment, the reasons a request fails, the worker slots of the pool, and the exchange of one request and its
answer with a worker process."""
import contextlib
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Dict, Optional, Set

from . import children
from .children import resident_bytes  # noqa: F401  (the one reading of a child's memory; ts_worker re-exports it)
from .log import write_log


TIMEOUT_ENV = "HEADRACE_TREE_SITTER_TIMEOUT"
MEMORY_ENV = "HEADRACE_TREE_SITTER_MEMORY_MB"
STARTUP_TIMEOUT_ENV = "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT"
RETRY_ENV = "HEADRACE_TREE_SITTER_RETRY_SECONDS"
WORKERS_ENV = "HEADRACE_TREE_SITTER_WORKERS"
# The worker's limits are rows of the one table of child limits (children.LIMITS; line K8 L1)
DEFAULT_TIMEOUT = children.default("tree-sitter request time")
DEFAULT_MEMORY_MB = int(children.default("tree-sitter memory"))
DEFAULT_STARTUP_TIMEOUT = children.default("tree-sitter start time")
DEFAULT_RETRY_SECONDS = 300.0
# Consecutive counted failures (see TreeSitterFailure.counted) after which the handle is disabled
MAX_CONSECUTIVE_FAILURES = 3
# How many failed (path, content digest) pairs the handle remembers (the most recent ones; see the module docstring)
RECENT_FAILURES = 64

# Why a request failed (TreeSitterFailure.reason)
TIMED_OUT = "timed_out"          # the parse exceeded HEADRACE_TREE_SITTER_TIMEOUT
OVER_MEMORY = "over_memory"      # the worker exceeded HEADRACE_TREE_SITTER_MEMORY_MB
WORKER_FAILED = "worker_failed"  # the worker could not be started, exited during the request, or reported an error
GRAMMAR_MISSING = "grammar_missing"  # the worker has no grammar for the file, or gave no result for it
ANSWER_TOO_LARGE = "answer_too_large"  # the worker's answer passed answer_limit_bytes (a limit of the child)
WORKER_DISABLED = "worker_disabled"  # the handle is disabled after MAX_CONSECUTIVE_FAILURES consecutive failures
# The reasons that count toward the circuit breaker (an error answer from a living worker is WORKER_FAILED and does
# not count: TreeSitterFailure.counted)
_COUNTED_FAILURES = frozenset({WORKER_FAILED, TIMED_OUT, OVER_MEMORY, ANSWER_TOO_LARGE})
DISABLED_DETAIL = "tree-sitter worker disabled after repeated failures"

# The worker ends itself this long after the request's time limit when this process has not killed it (it is gone)
_SELF_EXIT_GRACE = 1.0
# The most seconds the worker's timer (setitimer) is armed with on every platform: macOS refuses more than 100,000,000
# (measured 2026-12-21: 100000000.5 taken, 100000001 refused, EINVAL); the worker arms the limit plus the grace
TIMER_LIMIT_SECONDS = 100_000_000
_POLL_SECONDS = 0.02


class TreeSitterFailure(Exception):
    """A tree-sitter parse that could not be completed within the limits; reason is TIMED_OUT, OVER_MEMORY,
    ANSWER_TOO_LARGE, WORKER_FAILED, GRAMMAR_MISSING or WORKER_DISABLED. The caller takes the regex path for the file. counted says
    whether the failure counts toward the circuit breaker: the three counted reasons do, except an error answer
    from a worker that stays alive and a failure remembered from an earlier request for the same content
    (counted=False)."""

    def __init__(self, reason: str, detail: str = "", counted: Optional[bool] = None):
        super().__init__(detail or reason)
        self.reason = reason
        self.counted = (reason in _COUNTED_FAILURES) if counted is None else counted


_warned: Set[str] = set()
_warned_lock = threading.Lock()


def _warn_once(key: str, message: str) -> None:
    with _warned_lock:
        if key in _warned:
            return
        _warned.add(key)
    write_log(message, "warning")


def positive_setting(name: str, default: float, infinite_ok: bool = False, largest: Optional[float] = None) -> float:
    """The environment variable as a positive finite number (with largest, one of at most largest); otherwise the
    default, with a warning the first time. With infinite_ok, a positive infinite value (inf, or a number too large
    for a float, such as 1e309) is returned as math.inf for the caller to cap"""
    raw = os.environ.get(name, "")
    if not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if value > 0 and (math.isfinite(value) or infinite_ok) and (largest is None or value <= largest):
        return value
    from .visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
    # the bound is named only for a value above it: what is wrong with "abc" or -1 is that it is no positive number
    above = largest is not None and value > largest
    bound = f" of at most {largest:.15g}" if above else ""
    _warn_once(f"{name}={raw}",
               f"{name} should be a positive number{bound}; using the default {default:g}: {shown_value(raw)}")
    return default


def timeout_seconds() -> float:
    """The time limit of one parse: at most what the worker's timer can be armed with, its grace included (C11-6)"""
    return positive_setting(TIMEOUT_ENV, DEFAULT_TIMEOUT, largest=TIMER_LIMIT_SECONDS - _SELF_EXIT_GRACE)


def memory_limit_bytes() -> int:
    return int(positive_setting(MEMORY_ENV, DEFAULT_MEMORY_MB) * 1024 * 1024)


def startup_timeout_seconds() -> float:
    return positive_setting(STARTUP_TIMEOUT_ENV, DEFAULT_STARTUP_TIMEOUT)


def retry_seconds() -> float:
    """How long a disabled handle stays disabled before its next request is tried once"""
    return positive_setting(RETRY_ENV, DEFAULT_RETRY_SECONDS)


def answer_limit_bytes(content_bytes: int) -> int:
    """The most bytes the worker's answer line for a file of content_bytes may hold, its newline included: the rows
    "tree-sitter answer per byte" and "tree-sitter answer floor" of children.LIMITS (the answer of an empty file is
    bounded by the floor alone, as the handshake's is)"""
    return int(children.default("tree-sitter answer per byte")) * content_bytes + \
        int(children.default("tree-sitter answer floor"))


def pool_workers(scan_workers: int) -> int:
    """How many worker processes a pool for this many scan workers may run: the number of scan workers (at least 1),
    or HEADRACE_TREE_SITTER_WORKERS (a positive whole number) when it is smaller, since a scan worker waits for one
    parse at a time; an invalid value is dropped with a warning the first time"""
    default = max(1, int(scan_workers))
    raw = os.environ.get(WORKERS_ENV, "")
    if not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        value = 0
    if value > 0:
        return min(value, default)
    from .visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
    _warn_once(f"{WORKERS_ENV}={raw}", f"{WORKERS_ENV} should be a positive whole number; using the number of scan "
                                       f"workers ({default}): {shown_value(raw)}")
    return default


class _Slot:
    """One worker process of a handle: the process, the reader queue of its stdout, the pid of the process that started
    it, the grammars it reported at its handshake, whether the handshake is done, and whether a request holds it"""

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.lines: Optional["queue.Queue"] = None
        self.owner_pid = os.getpid()
        self.languages: Optional[Set[str]] = None
        self.load_failures: Dict[str, str] = {}
        self.ready = False
        self.busy = False
        # The limit of each line the worker is asked for, in the order asked: _send puts it before it writes the
        # request, and the reader thread takes it before it reads the answer, so an answer is held to the limit of
        # its own request (the look of 2026-12-22, k8l1-1); None ends the reader
        self.caps: Optional["queue.Queue"] = None

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and self.owner_pid == os.getpid()


class _WorkerIO:
    """The pool and pipe methods of TreeSitterWorker: slots, the handshake, sending a request and reading its answer"""

    @contextlib.contextmanager
    def pool(self, scan_workers: int):
        """Let up to pool_workers(scan_workers) workers run while the block runs (a request that finds every worker
        busy starts another one); when the last pool ends, the extra workers end and the first one stays"""
        size = pool_workers(scan_workers)
        with self._lock:
            self._pools.append(size)
        try:
            yield self
        finally:
            with self._lock:
                self._pools.remove(size)
                self._trim()

    def _acquire(self) -> Optional[_Slot]:
        """An idle worker for one request, a running one first; a new one when every worker is busy and the pool has
        room; None when the caller must wait (the lock is held)"""
        idle = [slot for slot in self._slots if not slot.busy]
        slot = next((slot for slot in idle if slot.alive()), idle[0] if idle else None)
        if slot is None and len(self._slots) < self.pool_size:
            slot = _Slot()
            self._slots.append(slot)
        if slot is not None:
            slot.busy = True
        return slot

    def _release(self, slot: _Slot) -> None:
        """Give the worker back; a disabled handle ends it (the lock is held)"""
        slot.busy = False
        if self._disabled:
            self._discard(slot)
        self._trim()
        self._slot_free.notify_all()

    def _trim(self) -> None:
        """End the idle workers beyond the pool size, the first worker excepted (the lock is held)"""
        for slot in reversed(self._slots[1:]):
            if len(self._slots) <= self.pool_size:
                break
            if not slot.busy:
                self._discard(slot)
                self._slots.remove(slot)

    def _handshake(self, slot: _Slot) -> None:
        """Send this process's sys.path and wait for the worker's grammar list"""
        hello = json.dumps({"hello": {"sys_path": [str(entry) for entry in sys.path]}}).encode("utf-8") + b"\n"
        startup = startup_timeout_seconds()
        # The handshake's answer (the grammars) is held to the floor of the answer limit, the limit of an empty file
        self._send(slot, hello, "the tree-sitter worker process exited during startup", answer_limit_bytes(0))  # the floor
        line = self._await_answer(slot, startup, memory_limit_bytes(), WORKER_FAILED,
                                  f"the tree-sitter worker process did not start within {startup:g} seconds")
        answer = self._decode(slot, line)
        if "error" in answer:
            self._discard(slot)
            raise TreeSitterFailure(WORKER_FAILED, f"the tree-sitter worker process could not start: {answer['error']}")
        reported = (answer.get("ready") or {}).get("languages")
        slot.languages = None if reported is None else {str(name) for name in reported}
        failures = (answer.get("ready") or {}).get("load_failures")
        slot.load_failures = {str(name): str(reason) for name, reason in failures.items()} \
            if isinstance(failures, dict) else {}
        slot.ready = True

    def _send(self, slot: _Slot, line: bytes, detail: str, cap: int) -> None:
        """Write one line to the worker, its answer's limit (cap) handed to the reader first"""
        slot.caps.put(cap)
        try:
            slot.proc.stdin.write(line)
            slot.proc.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            self._discard(slot)
            raise TreeSitterFailure(WORKER_FAILED, detail)

    def _await_answer(self, slot: _Slot, timeout: float, limit: int, timed_out_reason: str,
                      timed_out_detail: str) -> bytes:
        """The worker's next answer line, within timeout seconds and while its resident memory stays within limit
        bytes; otherwise the worker is killed and the request fails"""
        proc, lines = slot.proc, slot.lines
        deadline = time.monotonic() + timeout
        while True:
            try:
                line = lines.get(timeout=_POLL_SECONDS)
            except queue.Empty:
                line = b""
            else:
                if line is None:
                    self._discard(slot)
                    raise TreeSitterFailure(WORKER_FAILED, "the tree-sitter worker process exited")
                if isinstance(line, children.LineOverCap):  # read to its end and dropped: the worker's line is lost
                    self._discard(slot)
                    raise TreeSitterFailure(ANSWER_TOO_LARGE, f"the tree-sitter worker's answer for this file came to "
                                                              f"more than {line.cap} bytes")  # as applied
                return line
            if time.monotonic() > deadline:
                self._discard(slot)
                raise TreeSitterFailure(timed_out_reason, timed_out_detail)
            used = resident_bytes(proc.pid)
            if used is not None and used > limit:
                self._discard(slot)
                raise TreeSitterFailure(OVER_MEMORY, f"tree-sitter used more than {limit // (1024 * 1024)} MB")

    def _decode(self, slot: _Slot, line: bytes) -> Dict:
        try:
            answer = json.loads(line)
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            self._discard(slot)
            raise TreeSitterFailure(WORKER_FAILED, "the tree-sitter worker process gave an unreadable answer")
        return answer

    @staticmethod
    def _discard(slot: _Slot) -> None:
        """Kill the slot's worker (if any) and forget it"""
        proc, slot.proc, slot.lines, slot.languages, slot.ready = slot.proc, None, None, None, False
        caps, slot.caps = slot.caps, None
        if caps is not None:
            caps.put(None)  # the reader of this worker waits for no further line
        slot.load_failures = {}
        if proc is None:
            return
        if slot.owner_pid == os.getpid():  # a worker of the process that started it (not of a forked copy)
            children.end(proc, children.DONE)
        children.close_streams(proc)
