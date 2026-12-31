"""
Core second opinion run - one run of the program a second opinion names (the design of 2026-11-28, sections 2.1 and
2.3): one process per file, started from the argument list as written, without a shell, in the project directory,
with the environment Headrace itself runs in; the request on its standard input, then the end of input; its standard
output read up to a cap; its standard error not read.

No shell at any point: the list goes to the system's call that starts a process, so a `;`, a `$` or a quote is a
character of its argument. The first element is the program: a bare name is looked up on the host's search path, a
name with a slash in the project directory (program_of).

The limits bound what the run costs Headrace (waiting, memory, the size of an answer), not what the program does: only
the host's consent covers that. Time runs from the start of the process to its end. Memory is a watch, every
POLL_SECONDS, on the resident memory of the process Headrace started, where the system gives the reading (Linux and
macOS; on Windows the time limit and the output cap apply: WINDOWS_LIMITS). At a limit the process is killed with the
processes it started: on POSIX the program runs in a session of its own, and the whole group is killed; on Windows it
runs in a Job Object, which is terminated, with taskkill /T as the fallback (core_second_opinion_run_tree). The run
says how (ended: TREE, or CHILD where only the direct process could be ended). A program that ends by itself within
every limit is left as it ended: what it started is its own, and an answer does not wait for it. An output cap passed
while the program ran is a limit also when the program then ends by itself (C06-16, the lead's ruling 9 of design K8):
what it started is ended with it, and the run says how. The process is started, waited for and ended through
children, the one place of every child process.
"""
import os
import subprocess
import threading
import time
from typing import List, NamedTuple, Optional

from . import children
from .core_second_opinion_run_tree import CHILD, TREE  # noqa: F401  (the words of ended, kept here for its readers)
from .host_programs import command_on_path, endings, search_path
from .thread_mask import start_with_sigint_blocked

POLL_SECONDS = 0.02
_POSIX = os.name == "posix"
_WINDOWS = os.name == "nt"
# On Windows a batch file runs through the command interpreter whatever shell=False says: refused (no shell at any point)
_BATCH = (".bat", ".cmd")
# The limits of a run on each system, the one list the documents' sentences are held to (the memory watch needs the
# resident memory of a process, which Linux and macOS give)
POSIX_LIMITS = ("time limit", "memory limit", "output cap")
WINDOWS_LIMITS = ("time limit", "output cap")
BATCH_REFUSED = "a .bat or .cmd file is run through the command interpreter, and no shell runs a second opinion"
# How long the reader and the writer are waited for once the process is gone (a process that left the group may
# still hold the pipe: what was read by then is the output)
_DRAIN_SECONDS = 1.0
_CHUNK = 65536

# How a run ended: the program's own end (ENDED, with its exit code), or the reason it could not be started or was
# stopped at a limit (the words of core_second_opinion_reasons.REASONS)
ENDED, NOT_FOUND, NOT_EXECUTABLE, CANNOT_TELL = "ended", "not_found", "not_executable", "cannot_tell"
TIMED_OUT, OVER_MEMORY, TOO_MUCH_OUTPUT = "timed_out", "over_memory", "too_much_output"


class Run(NamedTuple):
    """One run: how it ended, the exit code of a program that ended by itself (negative: the signal that ended it),
    the standard output read, the system's reason for a program it refused to start, the seconds it took, and how
    Headrace ended the program at a limit (TREE, CHILD; "" where it ended nothing)"""
    end: str
    exit_code: Optional[int] = None
    output: bytes = b""
    detail: str = ""
    seconds: float = 0.0
    ended: str = ""


def program_of(command: List[str], project_path) -> Optional[str]:
    """The file of the program, the command's first element: a name with a slash is taken in the project directory
    (an absolute one as it is), a bare name is looked up on the host's search path; None when there is none"""
    first = command[0]
    if os.sep in first or (os.altsep and os.altsep in first) or "/" in first:
        path = first if os.path.isabs(first) else os.path.join(os.fspath(project_path), first)
        return path if os.path.exists(path) else None
    # The host's search path alone, its absolute entries, as every program Headrace starts is looked up (host_programs;
    # Windows' own lookup takes the current directory first, and shutil.which an empty or relative entry everywhere:
    # the review's M2 of 2026-12-12), with PATHEXT on Windows
    return command_on_path(first, _WINDOWS, endings(_WINDOWS))


def cannot_tell(command: List[str], project_path) -> Optional[str]:
    """Why Headrace cannot tell whether the program the command's first element names is there (unsearchable.presence:
    a directory on its way cannot be searched; IT-1, class C), or None: a name with a slash in the project directory,
    a bare name in each directory of the search path in turn (the third look's L4), as program_of looks them up"""
    from .unsearchable import CANNOT_TELL as UNKNOWN, presence
    first = command[0]
    if program_of(command, project_path) is not None:  # found: a directory before it that cannot be searched is moot
        return None
    if os.sep in first or (os.altsep and os.altsep in first) or "/" in first:
        places = [first if os.path.isabs(first) else os.path.join(os.fspath(project_path), first)]
    else:
        places = [os.path.join(directory, first + ending) for directory in search_path() for ending in endings(_WINDOWS)]
    for place in places:
        told = presence(place, project_path)
        if told.answer == UNKNOWN:
            return told.reason
    return None


CONSENT_ENV = "HEADRACE_EXTERNAL_COMMANDS"  # core_second_opinion_host.ENV (the host imports nothing of this module)
# What the second opinion closes to safe_write, and rules check's line on what it could run: core_second_opinion_closed


class _Pipes:
    """The two threads of a run: one writes the request and closes the input, one reads the output up to the cap.
    On POSIX both wait for their pipe with a time limit, so that they end when told to (stop) even while a process
    the program left behind holds the pipe open; elsewhere they block, and end when the pipe does"""

    def __init__(self, proc: subprocess.Popen, request: bytes, cap: int):
        self.proc, self.request, self.cap = proc, request, cap
        self.chunks: List[bytes] = []
        self.overflow, self.stop = threading.Event(), threading.Event()
        self.threads = [threading.Thread(target=self._write, daemon=True, name="headrace-second-opinion-writer"),
                        threading.Thread(target=self._read, daemon=True, name="headrace-second-opinion-reader")]
        for thread in self.threads:
            start_with_sigint_blocked(thread)

    def _ready(self, stream, writing: bool) -> bool:
        """Whether the pipe can be written or read now (always, where the system cannot say: the call then blocks)"""
        if not _POSIX:
            return True
        import select
        found = select.select([] if writing else [stream], [stream] if writing else [], [], POLL_SECONDS)
        return bool(found[1] if writing else found[0])

    def _write(self) -> None:
        stream, left = self.proc.stdin, memoryview(self.request)
        try:
            while left and not self.stop.is_set():
                if self._ready(stream, True):
                    left = left[os.write(stream.fileno(), left[:_CHUNK]):]
        except (OSError, ValueError):
            pass  # a program that does not read its input, or is gone: its answer decides
        finally:
            try:
                stream.close()
            except (OSError, ValueError):
                pass

    def _read(self) -> None:
        stream, size = self.proc.stdout, 0
        try:
            while not self.stop.is_set():
                if not self._ready(stream, False):
                    continue
                chunk = os.read(stream.fileno(), _CHUNK)
                if not chunk:
                    return
                size += len(chunk)
                if size > self.cap:
                    self.overflow.set()
                    return
                self.chunks.append(chunk)
        except (OSError, ValueError):
            return

    def drained(self) -> bytes:
        """The output read, once the process is gone: the threads are given _DRAIN_SECONDS to reach the end of their
        pipes, then told to stop; the output's end of the pipe is closed when its reader has ended"""
        deadline = time.monotonic() + _DRAIN_SECONDS
        for thread in reversed(self.threads):
            thread.join(max(0.0, deadline - time.monotonic()))
        self.stop.set()
        for thread in self.threads:
            thread.join(POLL_SECONDS * 5 if _POSIX else 0)
        if not self.threads[1].is_alive():
            try:
                self.proc.stdout.close()
            except (OSError, ValueError):
                pass
        return b"".join(self.chunks)


# How the run ended, by the limit children.wait_within gives
_ENDS = {children.TimedOut: TIMED_OUT, children.OverMemory: OVER_MEMORY, children.OverOutput: TOO_MUCH_OUTPUT}


def _watched(proc: subprocess.Popen, pipes: _Pipes, timeout: float, memory_bytes: int) -> str:
    """Wait for the process within the limits (children.wait_within); how the run ended"""
    from . import ts_worker_io  # the reading of resident memory, asked through its name there
    watched = "memory limit" in (WINDOWS_LIMITS if _WINDOWS else POSIX_LIMITS)
    passed = children.wait_within(proc, timeout, memory=memory_bytes if watched else None,
                                  reading=lambda pid: ts_worker_io.resident_bytes(pid), over=pipes.overflow)
    return ENDED if passed is None else _ENDS[type(passed)]


def _started(command: List[str], program: str, project_path, tree):
    """The process of the program, or the Run of a program the system did not start (the job made for it, on Windows,
    closed then)"""
    proc = None
    try:
        # Headrace's own environment without the variable of the host's consent, so that a program that runs Headrace
        # meets "not enabled" there (the lead's ruling on the security review, 2026-11-30)
        environment = {name: value for name, value in os.environ.items() if name != CONSENT_ENV}
        proc = children.start(list(command), executable=program, cwd=os.fspath(project_path), env=environment,
                              bufsize=0, new_session=_POSIX,
                              creationflags=tree.creationflags if tree is not None else None)
        return proc
    except FileNotFoundError as error:
        # the file is there (program_of found it): what it needs to start is not (an interpreter its first line names)
        return Run(NOT_EXECUTABLE, detail=error.strerror or type(error).__name__)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return Run(NOT_EXECUTABLE, detail=getattr(error, "strerror", None) or type(error).__name__)
    finally:
        if proc is None and tree is not None:
            tree.close(clear=False)


def run_program(command: List[str], project_path, request: bytes, timeout: float, memory_bytes: int, max_output: int) -> Run:
    """Run the command once for the request, within the limits. The process is ended whatever happens here, an
    interrupt included"""
    program = program_of(command, project_path)
    if program is None:
        told = cannot_tell(command, project_path)
        return Run(CANNOT_TELL, detail=told) if told else Run(NOT_FOUND)
    if _WINDOWS and program.lower().rstrip(". ").endswith(_BATCH):  # Windows drops a trailing dot or blank
        return Run(NOT_EXECUTABLE, detail=BATCH_REFUSED)
    started = time.monotonic()
    tree = None
    if _WINDOWS:
        from .core_second_opinion_run_tree import Tree
        tree = Tree()  # created suspended inside its job (creationflags), resumed once it has joined it
    proc = _started(command, program, project_path, tree)
    if isinstance(proc, Run):
        return proc
    pipes, end, output, why = None, None, None, children.INTERRUPT
    try:
        refused = tree.started(proc) if tree is not None else None  # within the end's reach: never left suspended
        if refused is not None:
            why = children.DONE
            return Run(NOT_EXECUTABLE, detail=refused)
        pipes = _Pipes(proc, request, max_output)
        end = _watched(proc, pipes, timeout, memory_bytes)
        if end == ENDED:
            output = pipes.drained()  # what it wrote before its end, read now
            if pipes.overflow.is_set():  # the cap was passed while it ran: a limit (C06-16)
                end = TOO_MUCH_OUTPUT
        why = children.DONE if end == ENDED else children.LIMIT
    finally:
        # at a limit, and when this call is interrupted, the program is ended with what it started
        ended = children.end(proc, why, tree)
        if output is None:
            output = pipes.drained() if pipes is not None else b""
    seconds = time.monotonic() - started
    if end != ENDED:
        return Run(end, seconds=seconds, ended=ended)
    return Run(ENDED, exit_code=proc.returncode, output=output, seconds=seconds)
