"""Git runs - the one runner of git for a question that has one answer (design K8 of 2026-12-22, F2), on children.run_once:
the answer, or a failure that says why. An end that is no answer is never given as one.

- git_answer: git's standard output, whole, where git ended with status 0. OSError where git was not started (FileNotFoundError:
  there is none on the search path). GitFailed for every other end: another status, a signal, the limit of time, an
  answer longer than its cap or not read to its end.
- A status other than 0 is an answer only for a question whose caller names that status (GitFailed.returncode): a git
  without its developer tools on macOS ends every call with 1.
- OLDEST: the oldest git Headrace is tested with. Where git ends with status 129 (an option it does not know), its version is
  asked, once, and an older one is said in the words of the failure (GitFailed.older). It never chooses the form of a question.
- failure: the words of a failure, made here alone. no_repository: the one test of git's "not a git repository". no_git:
  whether git was not started because there is none, and not because the one that is there does not start.
- Fed: one git that is asked one question after another on its standard input, each answer whole or a failure in the same
  words. Contents: the contents of objects, asked so of one git.
- git_line: the line of git that these words show, None where they are the runner's own.
- whole_list, whole_line, whole_name, NOT_EVERY_CONTENT, NOT_EVERY_SIZE, NO_CONTENT: what is said of an answer that ended
  with status 0 and is not whole.
- not_given: why a question had no answer, whichever of these kept it.
- SideBySide: calls that do not depend on each other, asked at the same time and ended together at an interrupt.

A call with seconds is bound by that limit, reads at most cap bytes, and runs in a session of its own, so git cannot ask
at the terminal (a password for a download) and gives its reason in place of waiting. A call without seconds would run in
this process's session, with no limit and no cap: no function of the package makes one (tests/test_git_starts_once.py). In
both, git's standard input is nothing where the caller gives none, and an output that another process still holds a
second after git ended (children.DRAIN_SECONDS) is a failure, since an answer not read to its end is never given as a
whole one. Every call runs with LC_ALL=C over the caller's environment: git's words do not depend on the user's language, and
what git gives a hook (GIT_DIR, GIT_INDEX_FILE) reaches the child.
"""
import math
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import BinaryIO, Callable, List, Optional, Tuple, TypeVar, Union

from . import children
from .host_programs import git_command, git_program
from .utils import error_reason

# The words of a failure for which git has no line of its own
BY_SIGNAL = "it was ended by signal {number}"
NO_ANSWER = "it did not answer within {seconds:g} seconds"
TOO_LONG = "its answer is longer than {bytes} bytes"
NOT_WHOLE = "its answer could not be read to its end"
STOPPED = "it was stopped before it answered"
BY_STATUS = "exit status {status}"
# What is said of an answer that ended with exit status 0 and is not whole, by what git was asked for
CUT_SHORT = "git's list of the {what} is cut short"
ANSWER_CUT_SHORT = "git's answer on {what} is cut short"
NOT_EVERY_CONTENT = "git did not give every content it was asked for"
NOT_EVERY_SIZE = "git did not give every kind and size it was asked for"
NO_CONTENT = "git cannot give the content of {file} in {side}"
# The start of what is said of a git that is there and cannot be started (no execute permission, another architecture)
CANNOT_START = "cannot start git: "
# The oldest git Headrace is tested with, and what is added to the words of a failure of an older one
OLDEST = "2.20.1"
TOO_OLD = " (this is git {version}; Headrace is tested with git {oldest} and newer)"
# The exit status of git for an option it does not know, and for a few other mistakes in its arguments
USAGE_STATUS = 129
_VERSION = re.compile(rb"git version (\d+(?:\.\d+)*)")
# How git's line begins where it finds no repository it can use; three endings follow it (measured, git 2.54.0)
_NO_REPOSITORY = b"fatal: not a git repository"
# The stop of the calls of a SideBySide, for the threads that make them
_together = threading.local()
T = TypeVar("T")


class GitFailed(subprocess.CalledProcessError):
    """git gave no answer: returncode, its exit status (negative: the signal that ended it; None where git was ended for a
    limit or a stop), stderr, the head of what it said, why, the runner's words where git has none, and older, the version
    of a git that is older than OLDEST and ended with USAGE_STATUS (empty for every other failure)"""

    def __init__(self, command: List[str], status: Optional[int], stderr: bytes = b"", why: str = "", older: str = ""):
        super().__init__(status, command, b"", stderr)
        self.why, self.older = why, older

    def __str__(self) -> str:
        return f"git failed: {failure(self)}"


def failure(error: subprocess.CalledProcessError) -> str:
    """Why git gave no answer, on one line: the runner's words for a limit, a stop or a signal, else the line of git that
    says the failure (the first that begins with fatal: or error:, else the first that is no warning and no hint, else the
    first), else the exit status; with the version of a git that is too old (too_old)"""
    line, why = git_line(error), getattr(error, "why", "")
    if line is None and not why and error.returncode is not None and error.returncode < 0:
        return BY_SIGNAL.format(number=-error.returncode)
    older = too_old(error)
    return (line or why or BY_STATUS.format(status=error.returncode)) + (
        TOO_OLD.format(version=older, oldest=OLDEST) if older else "")


def too_old(error: BaseException) -> str:
    """The version of the git that failed, where it is older than the oldest one Headrace is tested with and does not know an
    option it was given: to run it again changes nothing until the git is another one. Empty for every other failure"""
    return getattr(error, "older", "")


def git_line(error: subprocess.CalledProcessError) -> Optional[str]:
    """The line of git that says the failure, as failure shows it, with the names that follow it (with_names); None where
    failure shows the runner's words: a limit, a stop, an answer that was not read to its end, a signal (whatever git printed
    before it), and an exit status with no word"""
    if getattr(error, "why", "") or (error.returncode is not None and error.returncode < 0):
        return None
    lines = os.fsdecode(error.stderr or b"").splitlines()
    said = [number for number, line in enumerate(lines) if line.strip()]
    failures = ([number for number in said if lines[number].strip().startswith(("fatal:", "error:"))]
                or [number for number in said if not lines[number].strip().startswith(("warning:", "hint:"))] or said)
    return with_names(lines, failures[0]) if failures else None


def with_names(lines: List[str], number: int) -> str:
    """A line of git, its blanks at both ends taken off; where it ends with a colon, with what the lines directly after it
    name, those that begin with a blank or a tab ("unknown repository extensions found: nosuch, northis")"""
    line, names = lines[number].strip(), []
    if line.endswith(":"):
        for each in lines[number + 1:]:
            if not each.strip() or not each.startswith((" ", "\t")):
                break
            names.append(each.strip())
    return f"{line} {', '.join(names)}" if names else line


def no_repository(error: subprocess.CalledProcessError) -> bool:
    """Whether git failed because it finds no repository it can use: exit status 128 and a line that begins so. A
    repository it refuses for its owner, or cannot read, has other words and is a failure"""
    return error.returncode == 128 and any(line.startswith(_NO_REPOSITORY)
                                           for line in (error.stderr or b"").splitlines())


def no_git(error: BaseException) -> bool:
    """Whether git was not started because no program of that name is on the search path. A git that is there and does not
    start is a failure, one whose interpreter is gone included, for which the system says "not found" too"""
    return isinstance(error, FileNotFoundError) and git_program() is None


def git_answer(args: List[str], where: Optional[Union[str, Path]] = None, *, stdin: Optional[bytes] = None,
        index_file: Optional[Path] = None, seconds: Optional[float] = None, cap: Optional[int] = None) -> bytes:
    """The standard output of `git [-C where] <args>`, whole; raises OSError where git was not started and GitFailed for
    every end but the status 0. index_file: an index of the caller's own for that child (GIT_INDEX_FILE), in place of the
    repository's. seconds and cap: the limits of a call that is bound (None: none)"""
    command = [git_command()] + (["-C", str(where)] if where else []) + list(args)
    env = {**os.environ, "LC_ALL": "C"}
    if index_file is not None:
        env["GIT_INDEX_FILE"] = str(index_file)
    bound = seconds is not None
    most = cap if cap is not None else sys.maxsize
    ran = children.run_once(command, seconds=seconds if seconds is not None else math.inf, input=stdin, cap=most,
                            err_cap=children.ERR_HEAD_BYTES if bound else sys.maxsize, env=env, new_session=bound,
                            stop=getattr(_together, "stop", None), ask_first=True)  # git then removes its lock files
    if isinstance(ran, children.NotStarted):
        kind = FileNotFoundError if ran.why == children.MISSING else OSError  # OSError by its number: PermissionError, ...
        raise kind(ran.number, ran.detail, command[0])
    if isinstance(ran, children.TimedOut):
        raise GitFailed(command, None, why=NO_ANSWER.format(seconds=seconds))
    if isinstance(ran, children.OverOutput):
        raise GitFailed(command, None, why=TOO_LONG.format(bytes=most))
    if not isinstance(ran, children.Finished):
        raise GitFailed(command, None, why=STOPPED)
    if ran.exit_code != 0:
        asked_for = ran.exit_code == USAGE_STATUS and list(args) != ["version"]  # not of a failure of that question itself
        older = _older_than_tested(seconds) if asked_for else ""
        raise GitFailed(command, ran.exit_code, ran.err_head, older=older)
    if not ran.whole:
        raise GitFailed(command, ran.exit_code, ran.err_head, why=NOT_WHOLE)
    return ran.out


def _older_than_tested(seconds: Optional[float]) -> str:
    """The version git gives of itself where it is lower than OLDEST, by its numbers; empty where it is not lower, and where git
    does not say it. One question, bound by the limit of the call that failed"""
    try:
        said = _VERSION.match(git_answer(["version"], seconds=seconds, cap=children.ERR_HEAD_BYTES))
    except (OSError, GitFailed):
        return ""
    if said is None:
        return ""
    version = os.fsdecode(said.group(1))
    return version if _numbers(version) < _numbers(OLDEST) else ""


def _numbers(version: str) -> Tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def whole_list(out: bytes, what: str) -> bytes:
    """out, a -z listing: git ends each field with a NUL, so one that does not end with it raises a ValueError"""
    if out and not out.endswith(b"\0"):
        raise ValueError(CUT_SHORT.format(what=what))
    return out


def whole_line(out: bytes) -> Optional[str]:
    """The one line of an answer that is one line, its blanks kept; None for an answer that is empty, cut short, or more"""
    line, end, rest = os.fsdecode(out).partition("\n")
    return line if line and end and not rest else None


def whole_name(out: bytes) -> Optional[str]:
    """The one name (of a directory) of an answer that is one name: its last line end alone is taken off, since a blank or a
    line break may stand in it; None for an answer that is empty or does not end with a line end"""
    name = os.fsdecode(out)
    return name[:-1] if name.endswith("\n") and name != "\n" else None


def list_cap() -> int:
    """The most bytes of one answer of git that is a list (its row in children.LIMITS); a longer one is a failure"""
    return int(children.default("git list output")) * 1024 * 1024


def not_given(error: Exception) -> str:
    """Why git did not serve a question, in one form for each kind: its failure in the runner's words, a git that cannot be
    started, or an answer that is not whole"""
    if isinstance(error, subprocess.CalledProcessError):
        return f"git failed: {failure(error)}"
    return CANNOT_START + error_reason(error) if isinstance(error, OSError) else str(error)


class Fed:
    """One git that is asked one question after another on its standard input (`git -C where <words>`, for cat-file --batch
    and --batch-check), for a caller that learns the next question from the answer before. git starts at the first question,
    in a session of its own, and ends with close(). Each question is bound by seconds, its writing and the wait for its whole
    answer; an answer has no cap: what is kept of it is for its reader to say. After a failure git is ended, and every later
    question raises the same failure. short: what is said where git ended with status 0 before an answer was whole.
    process: the git that runs, None before the first question and once it is ended"""

    def __init__(self, where: Union[str, Path], seconds: float, words: List[str], short: str):
        self.process: Optional[subprocess.Popen] = None
        self._where, self._seconds, self._words, self._short = where, seconds, words, short
        self._command: List[str] = []
        self._said = None  # the reader of its standard error
        self._failed: Optional[Exception] = None

    def asked(self, question: bytes, read: Callable[[BinaryIO], Optional[T]]) -> T:
        """What read makes of git's answer to the question (one line, without its line end) on git's standard output; read
        gives None for an answer that is not whole. Raises OSError where git was not started, GitFailed where it failed or
        passed the limit, and ValueError where it ended with status 0 before the answer was whole"""
        if self._failed is not None:
            raise self._failed
        try:
            return self._answer(question, read)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            self._failed = error
            self._end(children.LIMIT)
            raise
        except BaseException:  # an interrupt: git in a session of its own does not get the terminal's itself
            self._end(children.INTERRUPT)
            raise

    def _start(self) -> subprocess.Popen:
        self._command = [git_command(), "-C", str(self._where), *self._words]
        proc = children.start(self._command, stderr=children.PIPE, env={**os.environ, "LC_ALL": "C"})
        self._said = children.keep_head(proc.stderr, children.ERR_HEAD_BYTES)
        return proc

    def _answer(self, question: bytes, read: Callable[[BinaryIO], Optional[T]]) -> T:
        if self.process is None:
            self.process = self._start()
        proc, deadline = self.process, time.monotonic() + self._seconds
        # a git that closed its input first has ended, or will: what it gave is read all the same
        late = children.feed_within(proc, question + b"\n", deadline, close=False) == children.LATE
        answer = children.LATE if late else children.read_within(proc, lambda: read(proc.stdout), deadline)
        if answer is children.LATE:
            raise GitFailed(self._command, None, why=NO_ANSWER.format(seconds=self._seconds))
        if answer is None:
            raise self._not_whole()
        return answer

    def _not_whole(self) -> Exception:
        """Why an answer is not whole: git's failure, or the words for a git that ended with status 0 or goes on"""
        try:
            status = self.process.wait(timeout=children.DRAIN_SECONDS)
        except subprocess.TimeoutExpired:
            status = 0
        if status != 0:
            return GitFailed(self._command, status, self._said.result(time.monotonic() + children.DRAIN_SECONDS).data)
        return ValueError(self._short)

    def close(self) -> None:
        """End git, which ends by itself once its input is closed (a later question starts another). An interrupt while it
        is waited for ends it too, and goes on to the caller"""
        if self.process is None:
            return
        why = children.INTERRUPT
        try:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=children.DRAIN_SECONDS)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
            why = children.DONE
        finally:
            self._end(why)

    def _end(self, why: str) -> None:
        proc, self.process = self.process, None
        if proc is not None:
            children.end(proc, why, ask_first=True)
            self._said.finish()
            children.close_streams(proc)


class Contents:
    """The contents of objects of the repository at where, asked one after another of ONE `git cat-file --batch` (Fed), for
    a caller that learns the next name from the content before. Each question is bound by seconds; a content has no cap"""

    def __init__(self, where: Union[str, Path], seconds: float):
        self._git = Fed(where, seconds, ["cat-file", "--batch"], NOT_EVERY_CONTENT)

    def content(self, name: str) -> Optional[bytes]:
        """The content of the blob of this name; None where git says that it holds none (missing, or no blob). Raises
        OSError where git was not started, GitFailed where it failed or passed the limit, and ValueError where it ended
        with status 0 before the answer was whole"""
        asked = name.encode("ascii")
        held, content = self._git.asked(asked, lambda out: self._answer(asked, out))
        return content if held else None

    @staticmethod
    def _answer(name: bytes, out: BinaryIO) -> Optional[Tuple[bool, bytes]]:
        """git's next answer: (whether it is a content, the content); None for one that is not whole. A content is
        "<name> blob <size>", the content and one newline; any other answer on the name is one line ("<name> missing")"""
        line = out.readline()
        header = line.split()
        if not line.endswith(b"\n") or header[:1] != [name] or len(header) < 2:
            return None
        if len(header) != 3 or not header[2].isdigit():
            return False, b""
        size = int(header[2])
        data = out.read(size + 1)
        return (header[1] == b"blob", data[:size]) if len(data) == size + 1 else None

    def close(self) -> None:
        """End git (Fed.close); a later question starts another"""
        self._git.close()


class SideBySide:
    """Calls of git made at the same time, at most workers of them: submit(function, *arguments) gives the Future of a
    function that asks git. An interrupt while they are waited for (KeyboardInterrupt, SystemExit) ends the calls still
    under way: git in a session of its own does not get the terminal's interrupt itself. A failure of one ends no other"""

    def __init__(self, workers: int):
        self._pool, self._stop = ThreadPoolExecutor(max_workers=workers), threading.Event()

    def submit(self, function, *arguments) -> Future:
        return self._pool.submit(self._asked, function, arguments)

    def _asked(self, function, arguments):
        _together.stop = self._stop
        try:
            return function(*arguments)
        finally:
            _together.stop = None

    def __enter__(self) -> "SideBySide":
        return self

    def __exit__(self, kind, error, trace) -> None:
        if kind is not None and not issubclass(kind, Exception):
            self._stop.set()
        try:
            self._pool.shutdown(wait=True)
        except BaseException:  # the interrupt came while the calls were waited for here
            self._stop.set()
            self._pool.shutdown(wait=True)
            raise
