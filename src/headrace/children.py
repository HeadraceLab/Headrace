"""Children - how every child process of Headrace is started, fed, read, waited on and ended, and what came of it (the
design K8 of 2026-12-22, F1). Every engine that starts a child asks this module: the trial parse and the check that
this interpreter runs Python (parse_isolation), the tree-sitter worker (ts_worker), the regex children
(repository_regex), the second opinion's program and taskkill (core_second_opinion_run, core_second_opinion_run_tree),
and git (through one runner of its own). Each engine keeps its own exchange with its child; how the child is started,
how long it is waited for and how it ends are decided here once.

- start: the one start of a process in the package. No shell; the standard input is a pipe or nothing, never this
  process's own (a child cannot wait on a terminal); bytes only (each engine decodes as it did); on POSIX the child
  runs in a session of its own unless the caller says otherwise, so that its group can be ended whole.
- feed_within: the input written within a deadline (C11-8): a child that does not read its input cannot hold the
  writer past it.
- read_capped and read_line_capped: output read up to a cap; a line over the cap is read to its end and dropped, never
  held whole.
- read_within: one answer of a child that is asked more than once, read within a deadline; keep_head: a standard error read
  to its end meanwhile, its head kept.
- wait_within: the child waited for within its time, its memory and its output cap; the limit it passed, or None when
  it ended by itself.
- end: the child ended, and reaped within REAP_SECONDS. Its group is ended (POSIX killpg, also when the child itself
  has already ended while a process it started lives) while it still runs, and after it ended by itself only when the
  end is for a limit or an interrupt: a child that ends by itself, with no limit passed, leaves what it started as it
  started it (a git that started a credential cache keeps it).
- run_once: one child from start to end (start, feed, read, wait, end), whose outcome is never an empty success: Finished
  only for a child that ended by itself within every limit; otherwise NotStarted, TimedOut, OverMemory, OverOutput or
  Interrupted, each limit with how the child was ended (TREE, CHILD).
- resident_bytes: the one reading of a child's resident memory (Linux and macOS; None elsewhere).
- LIMITS: the one table of the limits of the children whose engines ask this module, a row for each, with the
  variable that changes it and its default.

The threads this module starts (the writer of an input, the readers of an output) start no process and are born
with SIGINT blocked (thread_mask), so an interrupt reaches the caller, whose `finally` ends the child.
"""
import os
import signal
import subprocess
import sys
import threading
import time
from typing import Callable, List, NamedTuple, Optional, Sequence, Union

from .thread_mask import start_with_sigint_blocked

PIPE, DEVNULL = subprocess.PIPE, subprocess.DEVNULL
POLL_SECONDS = 0.02
_POSIX = os.name == "posix"
_CHUNK = 65536
# How long a read of what is left of an output, a writer that is breaking off, or the reaping of an ended child is
# waited for at most (a process the child left behind may hold a pipe; a child in an uninterruptible state may not
# be reaped at once)
DRAIN_SECONDS = 1.0
REAP_SECONDS = 5.0
# The head of a child's standard error that run_once keeps (what is said of a failure; the rest is read and dropped)
ERR_HEAD_BYTES = 4096
# What a child's own group is recorded under on its process object (start), for end
_OWN_GROUP = "_headrace_own_group"
_WRITER, _READER = "_headrace_writer", "_headrace_reader"

# Why a child is ended (end): a limit it passed, an interrupt of the caller (an exception, KeyboardInterrupt
# included), or the caller is done with it
LIMIT, INTERRUPT, DONE = "limit", "interrupt", "done"
# How a child was ended at a limit: with every process of its group or job (TREE), or only itself (CHILD); "" where
# it ended by itself and nothing was ended
TREE, CHILD = "tree", "child"
# Why a child was not started: no such program, or the system refused to start it
MISSING, CANNOT_START = "missing", "cannot_start"
# What feed_within did: the whole input written and the input closed; the child closed its input first; the deadline
# came first
FED, REFUSED, LATE = "fed", "refused", "late"


class Finished(NamedTuple):
    """A child that ended by itself within every limit: its exit code (negative: the signal that ended it), its
    standard output, the head of its standard error, and whether the output was read to its end (whole: False where a
    process the child left behind still held it, so that more may have been to come)"""
    exit_code: int
    out: bytes = b""
    err_head: bytes = b""
    whole: bool = True


class NotStarted(NamedTuple):
    """A child the system did not start: why (MISSING, CANNOT_START), the system's words and its number of the error
    (errno; 0 where it gave none)"""
    why: str
    detail: str = ""
    number: int = 0


class TimedOut(NamedTuple):
    """A child that passed its time, and how it was ended"""
    ended: str = ""


class OverMemory(NamedTuple):
    """A child whose resident memory passed its limit, and how it was ended"""
    ended: str = ""


class OverOutput(NamedTuple):
    """A child whose standard output passed its cap while it ran, and how it was ended"""
    ended: str = ""


class Interrupted(NamedTuple):
    """A wait the caller stopped (its stop event), and how the child was ended"""
    ended: str = ""


Outcome = Union[Finished, NotStarted, TimedOut, OverMemory, OverOutput, Interrupted]
LIMIT_OUTCOMES = (TimedOut, OverMemory, OverOutput, Interrupted)


class Limit(NamedTuple):
    """One limit of a child: which child, what it limits, the environment variable that changes it ("" where none
    does) and its default"""
    child: str
    measure: str
    variable: str
    default: float


# The limits of the children whose engines ask this module. Each engine's documented reader keeps its name, its value
# and its warning for a wrong value (parse_isolation.isolation_timeout_seconds, ts_worker.timeout_seconds, ...), and
# takes its default from its row here
LIMITS = {
    "trial parse time": Limit("the trial-parse child", "seconds", "HEADRACE_PARSE_TIMEOUT", 5.0),
    "trial parse memory": Limit("the trial-parse child", "MB", "HEADRACE_PARSE_MEMORY_MB", 1024),
    "python check time": Limit("the check that this interpreter runs Python", "seconds", "", 10.0),
    # Measured on 2026-12-26 (macOS, git 2.54.0, 41 turns): the slowest answer took 0.010 s in the largest reference
    # repository (7,346 tracked files) and 0.018 s in one of 100,000; the row is more than 500 times the slower of
    # them (CONFIG.md section 15 states the margin; repair2-n101-baseline-not-ignored, measure/logs/TIMES.md)
    "git ignore time": Limit("git, asked whether it ignores the baseline", "seconds", "", 10.0),
    # The slowest question measured with those below took 0.095 s (CONFIG.md section 16)
    "git state time": Limit("git, asked by safe_write which files it runs or reads", "seconds", "", 10.0),
    # Measured on 2026-12-26 (macOS, git 2.54.0, a warm local disk, a machine with other jobs): the slowest call of the
    # commit-time cycle step took 1.263 s in the largest reference repository (7,346 tracked files: a diff after every
    # file's time had changed) and 29.563 s in a made one of 100,000 (the first write of its whole tree); the row is 237
    # times the first and 10 times the second (CONFIG.md section 16 states both; repair2-git-cannot-answer, logs/times and logs/times2)
    "git time": Limit("git, one call of the command line that has a limit", "seconds", "HEADRACE_GIT_TIMEOUT", 300.0),
    # The longest list measured there: 7,757,890 bytes (ls-tree -r of the made repository; logs/times). An answer over
    # the row is a failure, never a shorter list
    "git list output": Limit("git, one answer that is a list", "MB", "", 1024),
    "tree-sitter start time": Limit("the tree-sitter worker", "seconds", "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT", 10.0),
    "tree-sitter request time": Limit("the tree-sitter worker", "seconds", "HEADRACE_TREE_SITTER_TIMEOUT", 2.0),
    "tree-sitter memory": Limit("the tree-sitter worker", "MB", "HEADRACE_TREE_SITTER_MEMORY_MB", 512),
    "regex item time": Limit("a regex child, for one item", "seconds", "", 2.0),
    "regex total time": Limit("the regex children, for all items", "seconds", "", 10.0),
    "regex start time": Limit("a regex child, until it says ready", "seconds", "", 10.0),
    "taskkill time": Limit("taskkill, ending a second opinion's tree on Windows", "seconds", "", 10.0),
    "second opinion time": Limit("a second opinion's program", "seconds", "HEADRACE_SECOND_OPINION_TIMEOUT", 10.0),
    "second opinion memory": Limit("a second opinion's program", "MB", "HEADRACE_SECOND_OPINION_MEMORY_MB", 512),
    "second opinion output": Limit("a second opinion's program, its standard output (and the text sent)", "KB",
                                   "HEADRACE_SECOND_OPINION_MAX_KB", 256),
    "second opinion budget": Limit("the second opinion's programs of one call, all files together", "seconds",
                                   "HEADRACE_SECOND_OPINION_BUDGET", 600.0),
    "probe item time": Limit("a child of the custom-regex probe, for one regex", "seconds", "", 0.5),
    "probe start time": Limit("a child of the custom-regex probe, until it says ready", "seconds", "", 10.0),
    "probe total time": Limit("the children of the custom-regex probe, for all regexes", "seconds", "", 5.0),
    # The tree-sitter worker's answer for one file: at most "per byte" bytes for each byte of the file, plus "floor"
    # (ts_worker_io.answer_limit_bytes). Measured on 2026-12-22 on the 17,742 files of the 42 reference repositories
    # that the worker parses (each through the product's worker, the depth asked; of the files measured, which hold
    # no Python file: their answers are measured in line K8 L3): every answer was at most 2.03
    # bytes per byte of the file plus 2,108 bytes (the largest answer of a file of at most 1 KB); the rows are about
    # 4 times and 8 times that (repair2-k8-l1, measure_answer.py, logs/measure-answer-2.json)
    "tree-sitter answer per byte": Limit("the tree-sitter worker, its answer for one file", "bytes per byte", "", 8),
    "tree-sitter answer floor": Limit("the tree-sitter worker, its answer for one file", "bytes", "", 16384),
}


def default(kind: str) -> float:
    """The default of a row of LIMITS"""
    return LIMITS[kind].default


def _reason(error: BaseException) -> str:
    return getattr(error, "strerror", None) or type(error).__name__


def start(argv: Sequence[str], *, stdin=PIPE, stdout=PIPE, stderr=DEVNULL, env=None, cwd=None, executable=None,
          new_session: bool = True, creationflags: Optional[int] = None, bufsize: int = -1) -> subprocess.Popen:
    """The one start of a child process: argv as written, no shell, the standard input a pipe or nothing (ValueError
    for anything else), bytes; on POSIX a session of its own when new_session (its group is then ended whole by end).
    subprocess.Popen is looked up at the call, so that a stand-in put on the subprocess module is reached. Raises
    what the system raises (FileNotFoundError for a program that is not there)"""
    if stdin is not PIPE and stdin is not DEVNULL:
        raise ValueError("a child's standard input is a pipe or nothing, never this process's own")
    own = bool(new_session) and _POSIX
    extra = {} if creationflags is None else {"creationflags": creationflags}
    proc = subprocess.Popen(list(argv), executable=executable, stdin=stdin, stdout=stdout, stderr=stderr, env=env,
                            cwd=cwd, shell=False, bufsize=bufsize, start_new_session=own, **extra)
    try:
        setattr(proc, _OWN_GROUP, own)
    except AttributeError:  # a stand-in that takes no attribute: its group is not ended
        pass
    return proc


class Capped(NamedTuple):
    """What a capped read gave: the bytes (at most the cap), whether the output passed the cap, and whether the read
    reached the output's end"""
    data: bytes
    over: bool
    complete: bool


class _Reader:
    """A thread that reads a stream up to a cap. On POSIX, a stream with a descriptor is read with select, so that the
    thread ends when told to (stop) even while a process the child left behind holds the pipe; otherwise it reads
    until the end of the stream. With keep_head the stream is read to its end and only the head kept (a standard
    error a child must be able to write); otherwise the read stops at the cap, and `over` is set"""

    def __init__(self, stream, cap: int, keep_head: bool = False, name: str = "headrace-child-reader"):
        self.stream, self.cap, self.keep_head = stream, cap, keep_head
        self.chunks: List[bytes] = []
        self.size = 0
        self.over, self.stop, self.done = threading.Event(), threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name=name)
        start_with_sigint_blocked(self.thread)

    def _descriptor(self) -> Optional[int]:
        if not _POSIX:
            return None
        try:
            return self.stream.fileno()
        except (AttributeError, OSError, ValueError):
            return None

    def _take(self, chunk: bytes) -> bool:
        """Keep the chunk within the cap; False once the read is to stop"""
        room = self.cap - self.size
        if room > 0:
            self.chunks.append(chunk[:room])
        self.size += len(chunk)
        if self.size > self.cap:
            self.over.set()
            return self.keep_head
        return True

    def _run(self) -> None:
        try:
            fd = self._descriptor()
            if fd is not None:
                import select
                while not self.stop.is_set():
                    if not select.select([fd], [], [], POLL_SECONDS)[0]:
                        continue
                    chunk = os.read(fd, _CHUNK)
                    if not chunk:
                        self.done.set()
                        return
                    if not self._take(chunk):
                        return
            else:
                read = getattr(self.stream, "read1", None) or self.stream.read
                while not self.stop.is_set():
                    chunk = read(_CHUNK)
                    if not chunk:
                        self.done.set()
                        return
                    if not self._take(chunk):
                        return
        except Exception:  # whatever the read meets (never a traceback from this thread, k8l1-2)
            return  # an output that cannot be read: what was read is the output, and it is not complete

    def result(self, deadline: float) -> Capped:
        """What was read once the thread ended or the deadline came (the thread is then told to stop)"""
        self.thread.join(max(0.0, deadline - time.monotonic()))
        self.stop.set()
        self.thread.join(POLL_SECONDS * 5 if self._descriptor() is not None else 0)
        return Capped(b"".join(self.chunks), self.over.is_set(), self.done.is_set())

    def finish(self) -> bool:
        """Tell the thread to stop; whether it has ended (a stream whose reader still runs is not closed: its close
        would wait for the read)"""
        self.stop.set()
        self.thread.join(POLL_SECONDS * 5 if self._descriptor() is not None else 0)
        return not self.thread.is_alive()


def read_capped(stream, cap: int, deadline: float) -> Capped:
    """The stream read up to cap bytes, until its end or the deadline (time.monotonic), whichever comes first. A read
    that fails is not raised: what was read is given, not complete"""
    return _Reader(stream, cap).result(deadline)


def keep_head(stream, cap: int) -> _Reader:
    """The stream read to its end in a thread of its own, from now on, and its first cap bytes kept: result(deadline) gives
    them, finish() ends the thread. For the standard error of a child whose answers are waited for (read_within)"""
    return _Reader(stream, cap, keep_head=True)


def read_within(proc: subprocess.Popen, read: Callable[[], object], deadline: float):
    """What read() gives, a read of the child's standard output that waits for it, or LATE where the deadline
    (time.monotonic) came first: the caller then ends the child, which ends the read. The read runs in a thread, as the
    write of feed_within does, and what it raises is raised here. Where no thread can be started, the read is made here,
    without the deadline"""
    box: dict = {}

    def run():
        try:
            box["value"] = read()
        except BaseException as error:  # handed to the caller
            box["error"] = error

    reader = threading.Thread(target=run, daemon=True, name="headrace-child-answer")
    try:
        start_with_sigint_blocked(reader)
    except RuntimeError:  # no thread can be started here
        run()
    else:
        try:
            setattr(proc, _READER, reader)
        except AttributeError:
            pass
        while reader.is_alive():
            left = deadline - time.monotonic()
            if left <= 0:
                return LATE
            reader.join(min(left, POLL_SECONDS * 5))
    error = box.pop("error", None)
    if error is None:
        return box["value"]
    try:
        raise error
    finally:
        del error


class LineOverCap(NamedTuple):
    """A line longer than the cap: read to its end and dropped; how many bytes it had (its newline included), and the
    cap it was held to (the one number a caller says of it)"""
    size: int
    cap: int = 0


def read_line_capped(stream, cap: int) -> Union[bytes, LineOverCap]:
    """The next line of the stream (its newline included; b"" at the end of the stream), or LineOverCap for a line of
    more than cap bytes, which is read to its end in pieces and never held whole"""
    first = stream.readline(cap + 1)
    if len(first) <= cap:
        return first
    size = len(first)
    while not first.endswith(b"\n"):
        first = stream.readline(_CHUNK)
        if not first:
            break
        size += len(first)
    return LineOverCap(size, cap)


def _write_all(stream, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = stream.write(view)
        if written is None:  # a stream that would block: wait a moment and write again
            time.sleep(POLL_SECONDS)
            continue
        view = view[written:]
    flush = getattr(stream, "flush", None)  # a stream with no buffer of its own has none
    if flush is not None:
        flush()


def feed_within(proc: subprocess.Popen, data: bytes, deadline: float, *, close: bool = True) -> str:
    """Write data to the child's standard input and close it (with close; without, the input stays open, as a child
    whose exchange goes on reads it: close_streams closes it at the end), within the deadline (time.monotonic): FED, REFUSED (the
    child closed its input first: what it does then is its answer), or LATE (the deadline came first: the caller ends
    the child, which ends the write). The write runs in a thread, so the deadline counts from before the write; an
    exception of the write other than a closed pipe is raised here. Where no thread can be started, the write is
    made here, without the deadline"""
    stream = proc.stdin
    box: dict = {}

    def write():
        try:
            _write_all(stream, data)
        except BaseException as error:  # handed to the caller, who raises it unless it is a closed pipe
            box["error"] = error
            ending = True
        else:
            ending = close
        if ending:  # a write that failed leaves an input that cannot be used: it is closed
            try:
                stream.close()
            except (OSError, ValueError):
                pass

    writer = threading.Thread(target=write, daemon=True, name="headrace-child-writer")
    try:
        start_with_sigint_blocked(writer)
    except RuntimeError:  # no thread can be started here
        write()
        writer = None
    if writer is not None:
        try:
            setattr(proc, _WRITER, writer)
        except AttributeError:
            pass
        while writer.is_alive():
            left = deadline - time.monotonic()
            if left <= 0:
                return LATE
            writer.join(min(left, POLL_SECONDS * 5))
    error = box.pop("error", None)
    if error is None:
        return FED
    if isinstance(error, (OSError, ValueError)):
        return REFUSED
    try:
        raise error
    finally:
        del error


def wait_within(proc: subprocess.Popen, seconds: float, *, memory: Optional[int] = None,
                reading: Optional[Callable[[int], Optional[int]]] = None, over: Optional[threading.Event] = None,
                stop: Optional[threading.Event] = None) -> Optional[Outcome]:
    """Wait for the child to end by itself within seconds, within memory bytes of resident memory (read by reading,
    resident_bytes by default, every POLL_SECONDS; no reading, no memory limit) and before over is set (its output
    passed its cap) or stop is set (the caller stops the wait). None when it ended by itself within them (its
    returncode is set; an output cap passed by then still counts: OverOutput); otherwise the limit it passed
    (TimedOut, OverMemory, OverOutput, Interrupted), the child still to be ended (end)"""
    deadline = time.monotonic() + seconds
    read = reading or resident_bytes
    while True:
        if over is not None and over.is_set():
            return OverOutput()
        if stop is not None and stop.is_set():
            return Interrupted()
        try:
            proc.wait(POLL_SECONDS)
            return OverOutput() if over is not None and over.is_set() else None
        except subprocess.TimeoutExpired:
            pass
        if time.monotonic() > deadline:
            return TimedOut()
        if memory is None:
            continue
        used = read(proc.pid)
        if used is not None and used > memory:
            return OverMemory()


def _reap(proc: subprocess.Popen) -> None:
    try:
        proc.wait(timeout=REAP_SECONDS)
    except TypeError:  # a stand-in whose wait takes no time
        try:
            proc.wait()
        except OSError:
            pass
    except (OSError, subprocess.TimeoutExpired):
        pass  # a child in an uninterruptible state: it is reaped when the system lets it go


def _asked_to_end(proc: subprocess.Popen) -> None:
    """Ask a child that still runs, with its group where it has one, to end (SIGTERM), and wait up to DRAIN_SECONDS for
    it: a program that removes its lock files at that signal, as git does, leaves none behind"""
    try:
        if _POSIX and getattr(proc, _OWN_GROUP, False):
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(timeout=DRAIN_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        pass  # it does not end when asked: it is ended


def end(proc: subprocess.Popen, why: str, tree=None, ask_first: bool = False) -> str:
    """End the child for why (LIMIT, INTERRUPT, DONE) and reap it within REAP_SECONDS; how it was ended: TREE, CHILD,
    or "" where the child had ended by itself and why is DONE (what it started is left as it started it). A child
    that still runs is ended with its group (TREE; CHILD where it has no group of its own); a child that ended by
    itself has its group ended for a limit or an interrupt, since a process it left may still hold what it was
    stopped for. tree, on Windows, is the job of the second opinion's program (core_second_opinion_run_tree.Tree),
    which ends the tree its own way. ask_first: a child that still runs is asked to end before it is ended
    (_asked_to_end)"""
    if tree is not None:
        return tree.ended(proc, why != DONE)
    running = proc.poll() is None
    if not running and why == DONE:
        return ""
    if running and ask_first:
        _asked_to_end(proc)
    how = CHILD
    if _POSIX and getattr(proc, _OWN_GROUP, False):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
            how = TREE
        except ProcessLookupError:  # nothing of its group lives any more
            how = TREE
        except (OSError, AttributeError):
            pass
    if running:
        try:
            proc.kill()
        except OSError:
            pass
    _reap(proc)
    return how


def close_streams(proc: subprocess.Popen) -> None:
    """Close the child's pipes once it is ended; a writer of feed_within or a reader of read_within still breaking off is
    waited for up to DRAIN_SECONDS first, and its pipe left to it if it has not ended (its close would wait for it)"""
    streams = [proc.stderr]
    for attribute, stream in ((_READER, proc.stdout), (_WRITER, proc.stdin)):
        thread = getattr(proc, attribute, None)
        if thread is not None:
            thread.join(DRAIN_SECONDS)
        if thread is None or not thread.is_alive():
            streams.insert(0, stream)
    for stream in streams:
        if stream is None:
            continue
        try:
            stream.close()
        except (OSError, ValueError):
            pass


def run_once(argv: Sequence[str], *, seconds: float, input: Optional[bytes] = None, cap: int, memory: Optional[int] = None,
        err_cap: int = ERR_HEAD_BYTES, env=None, cwd=None, executable=None, new_session: bool = True,
        stop: Optional[threading.Event] = None, ask_first: bool = False) -> Outcome:
    """One child from its start to its end: started (no input: its standard input is nothing), fed input, its
    standard output read up to cap bytes and the head of its standard error kept, waited for within seconds (input
    included) and memory, until stop is set (Interrupted), and ended (ask_first: end's). Finished only for a child that
    ended by itself within every limit; NotStarted, or the limit with how the child was ended, otherwise. An exception
    here (KeyboardInterrupt included) ends the child with its group and is raised"""
    try:
        proc = start(argv, stdin=PIPE if input is not None else DEVNULL, stdout=PIPE, stderr=PIPE, env=env, cwd=cwd,
                     executable=executable, new_session=new_session)
    except FileNotFoundError as error:
        return NotStarted(MISSING, _reason(error), getattr(error, "errno", None) or 0)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return NotStarted(CANNOT_START, _reason(error), getattr(error, "errno", None) or 0)
    deadline = time.monotonic() + seconds
    why, limit, readers, got = INTERRUPT, None, [], None
    try:
        readers = [_Reader(proc.stdout, cap), _Reader(proc.stderr, err_cap, keep_head=True)]
        if input is not None and feed_within(proc, input, deadline) == LATE:
            limit = TimedOut()
        else:
            limit = wait_within(proc, deadline - time.monotonic(), memory=memory, over=readers[0].over,
                                stop=stop)
        if limit is None:
            got = readers[0].result(time.monotonic() + DRAIN_SECONDS)
            if got.over:  # the cap was passed while it ran: the rest was in the pipe
                limit = OverOutput()
        why = DONE if limit is None else LIMIT
    finally:
        ended = end(proc, why, ask_first=ask_first)
        for reader in readers:
            reader.finish()
        close_streams(proc)
    if limit is not None:
        return limit._replace(ended=ended)
    return Finished(proc.returncode, got.data, readers[1].result(time.monotonic()).data, got.complete)


_proc_pid_rusage = None


def resident_bytes(pid: int) -> Optional[int]:
    """Physical memory a child uses now; None where it cannot be read (only its time limit applies then)"""
    global _proc_pid_rusage
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{pid}/statm", "rb") as f:
                return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            return None
    if sys.platform == "darwin":
        try:
            import ctypes
            if _proc_pid_rusage is None:
                class RusageInfoV0(ctypes.Structure):
                    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
                        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins",
                        "wired_size", "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]
                lib = ctypes.CDLL("/usr/lib/libproc.dylib")
                lib.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
                _proc_pid_rusage = (lib.proc_pid_rusage, RusageInfoV0)
            func, info_type = _proc_pid_rusage
            info = info_type()
            if func(pid, 0, ctypes.byref(info)) != 0:
                return None
            return max(info.resident_size, info.phys_footprint)
        except (OSError, AttributeError, ValueError):
            return None
    return None
