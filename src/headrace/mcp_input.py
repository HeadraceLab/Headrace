"""The input side of the MCP server (ruling A8.7 of 2026-11-13): in a roots session (HEADRACE_PROJECT unset, the client
declared the roots capability) one reader thread reads stdin line by line and hands the lines to the main loop through
a queue, so the main loop can wait for a message with a time limit (stdin has no portable timed read on Windows pipes).
Otherwise the main thread reads stdin itself and there is no thread that outlives a call (ruling R8-1). The main loop
stays the only place that handles messages."""
import collections
import contextlib
import itertools
import json
import os
import queue
import re
import signal
import sys
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Set, Union

from . import mcp_roots
from .thread_mask import start_with_sigint_blocked

# What the queue hands over after the last line
END = object()
# How many lines the reader reads ahead of the main loop; beyond this it waits, as the pipe made the client wait before
_READ_AHEAD = 16
# Where the main thread's read of stdin runs with SIGINT's default action (ruling F17 of 2026-11-14): where the fault
# was shown; elsewhere (Windows) the read is as before
_POSIX = os.name == "posix"


class ReadFailure:
    """A read of stdin failed: the main loop raises error, as the loop over stdin raised it before"""

    def __init__(self, error: BaseException):
        self.error = error


def _read_line(stream, size: int) -> Union[bytes, str]:
    """stream.readline(size). On POSIX, when the main thread reads (outside a roots session it reads stdin itself),
    SIGINT has its default action for the time of the read, and Python's handler is back when the read returns or
    raises (ruling F17 of 2026-11-14; the conditions and the switch are those of _interrupt_ends_at_once). Python's
    handler only records an interrupt, and one recorded just before a blocking read is acted on when the read
    returns, at the next line or the end of input: an idle server would not end. The default action ends the process
    at once, by the signal. An interrupt while a message is handled is a KeyboardInterrupt as before. As process 1 of
    a PID namespace (a container whose command is the server, without an init) the read is as before: the kernel
    gives process 1 no signal whose action is the default one, so there Python's handler stays (review W1 of F17)."""
    if not _POSIX or os.getpid() == 1:
        return stream.readline(size)
    with _interrupt_ends_at_once():
        return stream.readline(size)


def read_lines(stream, limit: int) -> Iterator[Optional[Union[bytes, str]]]:
    """Read line by line; a line longer than limit bytes is read in chunks up to its end, discarded, and yielded as None."""
    while True:
        chunk = _read_line(stream, limit + 1)
        if not chunk:
            return
        newline = b"\n" if isinstance(chunk, bytes) else "\n"
        if len(chunk) > limit and not chunk.endswith(newline):
            while True:
                rest = _read_line(stream, limit + 1)
                if not rest or rest.endswith(newline):
                    break
            yield None
        else:
            yield chunk


def start_reader(stream, limit: int) -> "queue.Queue":
    """Start the reader thread on stream (a daemon: it never keeps the process alive) and return its queue: each line
    of the stream (None for an over-long one), then a ReadFailure if a read failed, then END"""
    return hand_over(read_lines(stream, limit))


def hand_over(source: Iterator[Optional[Union[bytes, str]]]) -> "queue.Queue":
    """Start the reader thread on the rest of source (read_lines of the stream, part of which the main thread may have
    read itself) and return its queue, as start_reader"""
    lines: "queue.Queue" = queue.Queue(maxsize=_READ_AHEAD)

    def run() -> None:
        try:
            for line in source:
                lines.put(line)
        except BaseException as e:  # handed to the main loop, which raises it
            lines.put(ReadFailure(e))
        finally:
            lines.put(END)

    start_with_sigint_blocked(threading.Thread(target=run, name="headrace-mcp-reader", daemon=True))
    return lines


class Parsed(NamedTuple):
    """A line of stdin, parsed: the message, or the detail of the parse error (JSON-RPC -32700)"""
    message: Any = None
    error: Optional[str] = None


# The deepest a message may nest, arrays and objects counted together, the same on every interpreter version (ruling
# C1 of 2026-11-22): where the json module itself stops depends on the version, and no message of the protocol nests
# like this. A deeper line is a parse error, decided on the text of the line before json.loads sees it
MAX_NESTING = 500
# A JSON string, or one that never closes (it runs to the end of the line): always matches at a quote, so the scan
# never looks at the same text twice
_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*\\?"?', re.DOTALL)
_NOT_A_BRACKET = re.compile(r"[^\[\]{}]+")
_STEP = {"[": 1, "{": 1, "]": -1, "}": -1}


def _reject_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")


def _deepest_nesting(line: str) -> int:
    """How deep the brackets of line nest outside its strings: for valid JSON the depth of the value. One pass over
    the text, without recursion: strings are removed first (a string that never closes runs to the end of the line,
    as the parser reads it), then the brackets left are counted"""
    brackets = _NOT_A_BRACKET.sub("", _STRING.sub("", line))
    return max(itertools.accumulate(map(_STEP.__getitem__, brackets)), default=0)


def parse_line(line: Union[bytes, str]) -> Optional[Parsed]:
    """The message of a line (bytes decoded as strict UTF-8, whitespace around it removed), the parse error, or None
    for a blank line. A line nested deeper than MAX_NESTING is a parse error decided on its text, before the parser
    sees it (ruling C1 of 2026-11-22). The main loop decides on this, never on the text of the line, whether a line
    waits (ruling R8-4)"""
    if isinstance(line, bytes):
        try:
            line = line.decode("utf-8")
        except UnicodeDecodeError as e:
            return Parsed(error=f"invalid UTF-8 at byte {e.start}")
    line = line.strip()
    if not line:
        return None
    # A value cannot nest deeper than the line has opening brackets: the usual message is settled by two counts
    if line.count("[") + line.count("{") > MAX_NESTING and _deepest_nesting(line) > MAX_NESTING:
        return Parsed(error="nesting too deep")
    try:
        return Parsed(json.loads(line, parse_constant=_reject_constant))
    except json.JSONDecodeError as e:
        return Parsed(error=e.msg)
    except RecursionError:
        return Parsed(error="nesting too deep")
    except ValueError as e:
        return Parsed(error=str(e))


def read_and_handle(stream, limit: int, handle: Callable[[Optional[Parsed]], None], roots: Any,
                    send: Callable[[Dict], None]) -> None:
    """Hand each line of stream, parsed, to handle until the end of input. The main thread reads stdin itself, as
    before the roots feature, until the client has declared roots in a session that may use them (roots.enabled);
    only then the rest is read by the reader thread, since only a roots session waits for an answer with a time limit
    (ruling R8-1). send writes a roots/list request of the server."""
    def parse(line: Optional[Union[bytes, str]]) -> Optional[Parsed]:
        return parse_line(line) if line is not None else Parsed(error=f"message too large (limit {limit} bytes)")

    source = read_lines(stream, limit)
    with _terminate_ends_at_once():
        for line in source:
            handle(parse(line))
            if roots.enabled:
                with _interrupt_ends_at_once():
                    pump(hand_over(source), parse, handle, roots, send)
                return


@contextlib.contextmanager
def _terminate_ends_at_once() -> Iterator[None]:
    """As process 1 of a PID namespace, which the kernel gives no signal whose action is the default one, SIGTERM
    ends the process at once for the time of the session, by _end_at_once (status 143), in every kind of session
    (ruling F20b of 2026-11-15). Only in the main thread, on POSIX, and only where SIGTERM has its default action (a
    handler or SIG_IGN chosen by the caller is kept); otherwise nothing changes"""
    replace = (_POSIX and os.getpid() == 1 and threading.current_thread() is threading.main_thread()
               and signal.getsignal(signal.SIGTERM) == signal.SIG_DFL)
    if replace:
        signal.signal(signal.SIGTERM, _end_at_once)
    try:
        yield
    finally:
        if replace:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)


@contextlib.contextmanager
def _interrupt_ends_at_once() -> Iterator[None]:
    """While the reader thread runs, SIGINT ends the process at once by the signal itself (the status the transport
    without the thread has), not by KeyboardInterrupt: an interpreter that shuts down while the reader thread is
    blocked in a read of stdin aborts ("could not acquire lock ... possibly due to daemon threads"), ruling R8-1.
    SIGTERM ends the process that way already. Only Python's own SIGINT handler is replaced (a handler or SIG_IGN
    chosen by the caller is kept), and only in the main thread, the only one that can set it. The main thread's own
    read of stdin runs under the same switch (_read_line). The switch is made inside the try, so an exception raised
    right after it (a handler of another signal that raises at the unblock) cannot leave the default action in force.
    As process 1 of a PID namespace, which the kernel gives no signal whose action is the default one, the switch is to
    _end_at_once instead (ruling F20 of 2026-11-15)."""
    replace = (threading.current_thread() is threading.main_thread()
               and signal.getsignal(signal.SIGINT) is signal.default_int_handler)
    try:
        if replace and os.getpid() == 1:
            signal.signal(signal.SIGINT, _end_at_once)
        elif replace:
            _to_the_default_action()
        yield
    finally:
        if replace:
            signal.signal(signal.SIGINT, signal.default_int_handler)


@contextlib.contextmanager
def interrupt_deferred() -> Iterator[None]:
    """An interrupt that arrives inside the block is handed to the SIGINT handler of before once, after it (ruling
    F19): Thread.start turns a KeyboardInterrupt raised while it waits into "release unlocked lock", and CPython
    swallows one raised while a thread object is freed. Only in the main thread and when the handler in force is a
    Python callable: a stand-in records the signal number (the C-level disposition and the signal mask stay); the
    finally puts the handler back and calls it with that number and the frame current then (None where there is
    none). The recorded interrupt wins over an exception of the block or of the put-back; from the finally on the
    stand-in hands interrupts straight to the handler of before, so one left in force behaves as that handler."""
    before = signal.getsignal(signal.SIGINT)
    if threading.current_thread() is not threading.main_thread() or not callable(before):
        yield
        return
    recorded: List[int] = []
    over = False

    def stand_in(signum: int, frame: Any) -> None:
        if over:
            before(signum, frame)
        else:
            recorded.append(signum)

    signal.signal(signal.SIGINT, stand_in)
    try:
        yield
    finally:
        over = True
        try:
            signal.signal(signal.SIGINT, before)
        finally:
            if recorded:
                before(recorded[0], getattr(sys, "_getframe", lambda: None)())


def _end_at_once(signum: int, frame: Any) -> None:
    """The handler of process 1 where any other process has the default action of SIGINT or SIGTERM: the process
    ends at once with status 128 + the signal's number (130, 143) and without Python-level cleanup, as the default
    action ends it as seen from outside"""
    os._exit(128 + signum)


def _to_the_default_action() -> None:
    """Give SIGINT its default action, with SIGINT blocked in this thread (the main one) for the time of the switch
    (the amendment to ruling F17, 2026-11-14). signal.signal looks for a recorded interrupt first and changes the
    disposition after: an interrupt that Python's handler records in between is dropped at the next look ("Signal 2
    ignored due to race condition"), and the server stays. Blocked, such an interrupt waits in the kernel and takes
    the default action at the unblock. The block is taken inside the try: pthread_sigmask itself raises the
    KeyboardInterrupt of an interrupt recorded just before it, after it has blocked. A block of SIGINT the caller had
    set is kept, also when the block call raises: the set of before is read before the try (a block of no signal
    returns it and changes nothing). The way back needs no block: under the default action nothing is recorded.
    Where signal masks do not exist (Windows) the switch is made without one."""
    if not hasattr(signal, "pthread_sigmask"):
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        return
    blocked_before: Set[int] = signal.pthread_sigmask(signal.SIG_BLOCK, ())
    try:
        signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGINT,))
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    finally:
        if signal.SIGINT not in blocked_before:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGINT,))


def _is_response(item: Any) -> bool:
    return isinstance(item, dict) and "method" not in item and ("result" in item or "error" in item)


def _is_roots_notification(item: Any) -> bool:
    return (isinstance(item, dict) and item.get("jsonrpc") == "2.0" and "id" not in item
            and item.get("method") in (mcp_roots.ROOTS_INITIALIZED, mcp_roots.ROOTS_LIST_CHANGED))


def _parts(parsed: Optional[Parsed]) -> List[Optional[Parsed]]:
    """A batch, taken apart for the roots wait: its response objects and roots notifications first, one by one (they
    write nothing, so the batch's answer is the same array), then the rest as one batch; any other line as it is. So a
    roots answer inside a batch is seen at once, and a list_changed inside one asks before the batch's calls run."""
    if parsed is None or not isinstance(parsed.message, list) or not parsed.message:
        return [parsed]
    first = [item for item in parsed.message if _is_response(item) or _is_roots_notification(item)]
    rest = [item for item in parsed.message if not (_is_response(item) or _is_roots_notification(item))]
    return [Parsed(item) for item in first] + ([Parsed(rest)] if rest else [])


def _kind(parsed: Optional[Parsed]) -> str:
    """"response" for a response object, "call" for a tools/call request (or a batch with one), "other" for anything
    else, a line that does not parse included (its handling reports that)"""
    message = parsed.message if parsed is not None and parsed.error is None else None
    if _is_response(message):
        return "response"
    items = message if isinstance(message, list) else [message]
    if any(isinstance(item, dict) and item.get("method") == "tools/call" for item in items):
        return "call"
    return "other"


class _RootsWait:
    """Ruling 7 of design A8, with R8-4, R8-5 and R8-10: while a roots answer is outstanding (roots.waiting), a tool
    call is held, and every line after it, until the answer comes or ROOTS_WAIT_SECONDS pass; responses are handled
    at once, since the answer is one. A call of a session that has not asked for the roots yet asks first"""

    def __init__(self, handle: Callable[[Optional[Parsed]], None], roots: Any, send: Callable[[Dict], None]):
        self.handle, self.roots, self.send = handle, roots, send
        self.held: collections.deque = collections.deque()
        self.deadline: Optional[float] = None

    def _must_wait(self) -> bool:
        if self.roots.waiting:
            return True
        request = self.roots.ask_before_call()
        if request is not None:
            self.send(request)
        return self.roots.waiting

    def _hold(self, parsed: Optional[Parsed], first: bool = False) -> None:
        if first:
            self.held.appendleft(parsed)
        else:
            self.held.append(parsed)
        if self.deadline is None:
            self.deadline = time.monotonic() + mcp_roots.ROOTS_WAIT_SECONDS

    def feed(self, parsed: Optional[Parsed]) -> None:
        for part in _parts(parsed):
            kind = _kind(part)
            if kind == "response":
                self.handle(part)
                if self.held and not self.roots.waiting:
                    self.release()
            elif self.held or (kind == "call" and self._must_wait()):
                self._hold(part)
            else:
                self.handle(part)

    def release(self) -> None:
        """Handle the held lines in arrival order, each decided again: a call after a held list_changed waits for the
        answer to the request that notification made (R8-5)"""
        self.deadline = None
        while self.held:
            part = self.held.popleft()
            if _kind(part) == "call" and self._must_wait():
                self._hold(part, first=True)
                return
            self.handle(part)

    def time_out(self) -> None:
        """No answer within the wait: the calls held run without it"""
        self.roots.give_up()
        self.release()


def pump(lines: "queue.Queue", parse: Callable[[Any], Optional[Parsed]], handle: Callable[[Optional[Parsed]], None],
         roots: Any, send: Callable[[Dict], None]) -> None:
    """The main loop of a roots session: hand each line of the queue, parsed, to handle, in order, until END, under
    the roots wait (_RootsWait); at the end of input the held lines are handled without the answer"""
    wait = _RootsWait(handle, roots, send)
    while True:
        try:
            item = lines.get(timeout=None if wait.deadline is None else max(wait.deadline - time.monotonic(), 0))
        except queue.Empty:
            wait.time_out()
            continue
        if item is END:
            while wait.held:
                wait.time_out()
            return
        if isinstance(item, ReadFailure):
            try:
                raise item.error
            finally:
                del item  # no cycle error -> traceback -> this frame -> item -> error
        wait.feed(parse(item))
