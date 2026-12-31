"""The one place where a child process is started, fed, read, waited on and ended (headrace.children; the design K8
of 2026-12-22, F1, line L1 step 1). Real children of this interpreter, each bounded: a child that sleeps sleeps at
most SLEEP seconds, and every test ends what it started."""
import io
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from headrace import children
from _processes import gone_within, is_gone

SLEEP = 30
POSIX = os.name == "posix"
posix_only = pytest.mark.skipif(not POSIX, reason="process groups and sessions are POSIX")


def _python(code: str) -> list:
    return [sys.executable, "-I", "-c", code]


# A child that starts a grandchild sleeping SLEEP seconds (its standard output given to the grandchild as named),
# writes the grandchild's pid on a line, then does what `then` says
def _parent(then: str, grandchild_output: str = "subprocess.DEVNULL") -> list:
    return _python(
        "import subprocess, sys, time\n"
        f"g = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep({SLEEP})'], "
        f"stdout={grandchild_output}, stdin=subprocess.DEVNULL)\n"
        "sys.stdout.write(str(g.pid) + '\\n'); sys.stdout.flush()\n" + then)


def _kill(pid: int) -> None:
    try:
        os.kill(pid, 9)
    except OSError:
        pass


# ---------- start ----------

def test_start_refuses_this_process_s_own_input():
    with pytest.raises(ValueError, match="pipe or nothing"):
        children.start(_python("pass"), stdin=None)


def test_start_reaches_a_stand_in_put_on_the_subprocess_module(monkeypatch):
    seen = []

    def stand_in(argv, **kwargs):
        seen.append((argv, kwargs["stdin"], kwargs["shell"]))
        raise OSError("not started")
    monkeypatch.setattr(subprocess, "Popen", stand_in)
    with pytest.raises(OSError):
        children.start(["prog", "a;b"])
    assert seen == [(["prog", "a;b"], subprocess.PIPE, False)]


@posix_only
@pytest.mark.parametrize("new_session", [True, False])
def test_a_child_runs_in_a_session_of_its_own_unless_told_otherwise(new_session):
    proc = children.start(_python("import os, sys; sys.stdout.write(str(os.getpgid(0)))"), stdin=children.DEVNULL,
                          new_session=new_session)
    try:
        group = int(proc.stdout.read())
    finally:
        children.end(proc, children.DONE)
        children.close_streams(proc)
    assert (group == proc.pid) is new_session
    assert (group == os.getpgid(0)) is not new_session


# ---------- run_once: the outcome is never an empty success ----------

def test_a_child_that_ends_by_itself_is_finished_with_its_output_and_the_head_of_its_error():
    outcome = children.run_once(_python("import sys; sys.stdout.write('out'); sys.stderr.write('e' * 10000); sys.exit(3)"),
                           seconds=SLEEP, cap=100, err_cap=5)
    assert outcome == children.Finished(3, b"out", b"eeeee")


def test_input_is_fed_and_closed():
    outcome = children.run_once(_python("import sys; sys.stdout.write(sys.stdin.read()[::-1])"), seconds=SLEEP, cap=100,
                           input=b"abc")
    assert outcome == children.Finished(0, b"cba", b"")


def test_no_input_is_nothing_never_this_process_s_input():
    outcome = children.run_once(_python("import sys; sys.stdout.write(repr(sys.stdin.read()))"), seconds=SLEEP, cap=100)
    assert outcome == children.Finished(0, b"''", b"")


def test_a_program_that_is_not_there_is_not_started_not_finished(tmp_path):
    outcome = children.run_once([str(tmp_path / "no-such-program")], seconds=SLEEP, cap=100)
    assert isinstance(outcome, children.NotStarted) and outcome.why == children.MISSING
    assert not isinstance(outcome, children.Finished)


@posix_only
def test_a_child_past_its_time_is_timed_out_and_its_grandchild_is_gone():
    proc = children.start(_parent(f"time.sleep({SLEEP})"), stdin=children.DEVNULL, bufsize=0)
    grandchild = None
    try:
        grandchild = int(children.read_line_capped(proc.stdout, 100))
        limit = children.wait_within(proc, 0.3)
        assert limit == children.TimedOut()
        assert children.end(proc, children.LIMIT) == children.TREE
        assert gone_within(grandchild, 10), "the grandchild of a child ended at a limit still runs"
    finally:
        children.end(proc, children.INTERRUPT)
        children.close_streams(proc)
        if grandchild is not None:
            _kill(grandchild)


def test_a_child_past_its_time_through_run_once_is_timed_out_not_finished():
    outcome = children.run_once(_python(f"import time; time.sleep({SLEEP})"), seconds=0.3, cap=100)
    assert isinstance(outcome, children.TimedOut) and not isinstance(outcome, children.Finished)
    assert outcome.ended in (children.TREE, children.CHILD)


@posix_only
def test_output_over_the_cap_is_over_output_and_the_child_is_ended_with_its_group():
    outcome = children.run_once(_python("import sys, time; sys.stdout.write('x' * 1000000); sys.stdout.flush(); "
                                   f"time.sleep({SLEEP})"), seconds=SLEEP, cap=1000)
    assert outcome == children.OverOutput(children.TREE)


@posix_only
def test_an_output_a_process_left_behind_still_holds_is_not_whole():
    """The child ended by itself, and more may have been to come: said, for a caller that must have the whole"""
    code = "g = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(4)'], stdin=subprocess.DEVNULL)\n"
    outcome = children.run_once(_python(f"import subprocess, sys\nsys.stdout.write('out'); sys.stdout.flush()\n{code}"),
                                seconds=SLEEP, cap=100)
    assert outcome == children.Finished(0, b"out", b"", whole=False)


def test_a_wait_the_caller_stops_is_interrupted_and_the_child_ended():
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    outcome = children.run_once(_python(f"import time; time.sleep({SLEEP})"), seconds=SLEEP, cap=100, stop=stop)
    assert isinstance(outcome, children.Interrupted) and outcome.ended in (children.TREE, children.CHILD)


HOLDS_A_LOCK = ("import os, signal, sys, time\nlock = sys.argv[1]\nopen(lock, 'w').close()\n"
                "def leave(*_):\n    os.unlink(lock)\n    os._exit(1)\n")


@posix_only
@pytest.mark.parametrize("new_session", [True, False])
@pytest.mark.parametrize("ask_first", [True, False])
def test_a_child_asked_first_to_end_removes_its_lock(tmp_path, new_session, ask_first):
    """git removes its lock files at SIGTERM; ended outright it leaves .git/index.lock, which stops the next commit"""
    lock = tmp_path / "lock"
    code = f"{HOLDS_A_LOCK}signal.signal(signal.SIGTERM, leave)\ntime.sleep({SLEEP})"
    outcome = children.run_once([*_python(code), str(lock)], seconds=2.0, cap=100, new_session=new_session,
                                ask_first=ask_first)
    assert isinstance(outcome, children.TimedOut) and lock.exists() is not ask_first


@posix_only
def test_a_child_that_does_not_end_when_asked_is_ended(tmp_path):
    begun = time.monotonic()
    code = f"{HOLDS_A_LOCK}signal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep({SLEEP})"
    outcome = children.run_once([*_python(code), str(tmp_path / "lock")], seconds=0.5, cap=100, ask_first=True)
    assert outcome == children.TimedOut(children.TREE) and time.monotonic() - begun < SLEEP / 2


@posix_only
def test_a_child_that_ends_by_itself_leaves_what_it_started():
    outcome = children.run_once(_parent("sys.exit(0)"), seconds=SLEEP, cap=100)
    assert isinstance(outcome, children.Finished) and outcome.exit_code == 0
    grandchild = int(outcome.out)
    try:
        assert not is_gone(grandchild), "what a child started and left was ended"
    finally:
        _kill(grandchild)


@posix_only
def test_a_child_that_passed_its_cap_and_then_ended_by_itself_has_its_group_ended():
    """The twin of the test above: the output cap was passed while the child ran (its grandchild holds the pipe), so
    the end is at a limit, though the child ended by itself (the lead's ruling 9 of design K8)"""
    proc = children.start(_parent("sys.stdout.write('x' * 5000); sys.stdout.flush(); sys.exit(0)",
                                  grandchild_output="None"), stdin=children.DEVNULL, bufsize=0)
    grandchild = None
    try:
        grandchild = int(children.read_line_capped(proc.stdout, 100))
        got = children.read_capped(proc.stdout, 1000, time.monotonic() + SLEEP)
        assert got.over and not got.complete
        proc.wait(SLEEP)
        assert children.end(proc, children.LIMIT) == children.TREE
        assert gone_within(grandchild, 10), "the grandchild still runs after an end at a limit"
    finally:
        children.end(proc, children.INTERRUPT)
        children.close_streams(proc)
        if grandchild is not None:
            _kill(grandchild)


def test_an_end_when_done_with_a_child_that_ended_by_itself_ends_nothing():
    proc = children.start(_python("pass"), stdin=children.DEVNULL)
    try:
        proc.wait(SLEEP)
        assert children.end(proc, children.DONE) == ""
    finally:
        children.close_streams(proc)


def test_an_interrupt_during_run_once_ends_the_child_and_is_raised(monkeypatch):
    started = []
    real_start = children.start

    def start(*args, **kwargs):
        started.append(real_start(*args, **kwargs))
        return started[-1]

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(children, "start", start)
    monkeypatch.setattr(children, "wait_within", interrupted)
    with pytest.raises(KeyboardInterrupt):
        children.run_once(_python(f"import time; time.sleep({SLEEP})"), seconds=SLEEP, cap=100)
    assert started and started[0].poll() is not None, "the child of an interrupted run still runs"
    assert started[0].stdout.closed and started[0].stderr.closed


# ---------- feed_within (C11-8) ----------

def test_a_child_that_does_not_read_its_input_cannot_hold_the_writer_past_the_deadline():
    proc = children.start(_python(f"import time; time.sleep({SLEEP})"))
    try:
        assert children.feed_within(proc, b"x" * (4 * 1024 * 1024), time.monotonic() + 0.3) == children.LATE
    finally:
        children.end(proc, children.LIMIT)
        children.close_streams(proc)
    assert proc.poll() is not None and proc.stdin.closed


def test_a_child_that_reads_its_input_is_fed_within_the_deadline():
    proc = children.start(_python("import sys; sys.stdin.buffer.read()"))
    try:
        assert children.feed_within(proc, b"x" * (4 * 1024 * 1024), time.monotonic() + SLEEP) == children.FED
        assert proc.wait(SLEEP) == 0
    finally:
        children.end(proc, children.DONE)
        children.close_streams(proc)


def test_a_child_that_closed_its_input_refuses_it():
    proc = children.start(_python("import os; os.close(0)"))
    try:
        proc.wait(SLEEP)
        assert children.feed_within(proc, b"x" * (4 * 1024 * 1024), time.monotonic() + SLEEP) == children.REFUSED
    finally:
        children.end(proc, children.DONE)
        children.close_streams(proc)


def test_an_error_of_the_write_other_than_a_closed_pipe_is_raised():
    class Failing:
        closed = False

        def write(self, data):
            raise RuntimeError("the write failed")

        def close(self):
            self.closed = True

    class Proc:
        stdin = Failing()
    with pytest.raises(RuntimeError, match="the write failed"):
        children.feed_within(Proc(), b"x", time.monotonic() + SLEEP)
    assert Proc.stdin.closed


# ---------- read_capped and read_line_capped ----------

def test_read_capped_keeps_the_cap_and_says_the_output_passed_it():
    assert children.read_capped(io.BytesIO(b"abcdef"), 3, time.monotonic() + SLEEP) == children.Capped(b"abc", True,
                                                                                                      False)
    assert children.read_capped(io.BytesIO(b"abc"), 3, time.monotonic() + SLEEP) == children.Capped(b"abc", False,
                                                                                                   True)


def test_a_read_that_fails_gives_what_was_read_not_complete():
    class Unreadable:
        def read(self, *args):
            raise OSError("cannot read")
    assert children.read_capped(Unreadable(), 3, time.monotonic() + SLEEP) == children.Capped(b"", False, False)


def test_a_line_over_the_cap_is_read_to_its_end_and_dropped():
    stream = io.BytesIO(b"short\n" + b"y" * 200000 + b"\nnext\n")
    assert children.read_line_capped(stream, 10) == b"short\n"
    assert children.read_line_capped(stream, 10) == children.LineOverCap(200001, 10)
    assert children.read_line_capped(stream, 10) == b"next\n"
    assert children.read_line_capped(stream, 10) == b""


def test_a_line_of_exactly_the_cap_is_a_line():
    assert children.read_line_capped(io.BytesIO(b"abc\n"), 4) == b"abc\n"
    assert children.read_line_capped(io.BytesIO(b"abcd\n"), 4) == children.LineOverCap(5, 4)


# ---------- wait_within ----------

def test_memory_over_its_limit_is_over_memory_and_unread_memory_is_no_limit():
    proc = children.start(_python(f"import time; time.sleep({SLEEP})"), stdin=children.DEVNULL)
    try:
        assert children.wait_within(proc, SLEEP, memory=1, reading=lambda pid: 2) == children.OverMemory()
        assert children.wait_within(proc, 0.2, memory=1, reading=lambda pid: None) == children.TimedOut()
    finally:
        children.end(proc, children.LIMIT)
        children.close_streams(proc)


def test_a_stopped_wait_is_interrupted():
    proc = children.start(_python(f"import time; time.sleep({SLEEP})"), stdin=children.DEVNULL)
    stop = threading.Event()
    stop.set()
    try:
        assert children.wait_within(proc, SLEEP, stop=stop) == children.Interrupted()
    finally:
        children.end(proc, children.INTERRUPT)
        children.close_streams(proc)


def test_a_child_that_ended_by_itself_is_no_limit():
    proc = children.start(_python("pass"), stdin=children.DEVNULL)
    try:
        assert children.wait_within(proc, SLEEP) is None
        assert proc.returncode == 0
    finally:
        children.close_streams(proc)


# ---------- the memory reading and the table of limits ----------

def test_the_memory_reading_reads_a_child_where_the_system_gives_it():
    proc = children.start(_python(f"import time; time.sleep({SLEEP})"), stdin=children.DEVNULL)
    try:
        used = children.resident_bytes(proc.pid)
        if sys.platform.startswith("linux") or sys.platform == "darwin":
            assert used is None or used > 0
        else:
            assert used is None
    finally:
        children.end(proc, children.LIMIT)
        children.close_streams(proc)


def test_every_limit_has_a_positive_default_and_a_measure():
    for kind, limit in children.LIMITS.items():
        assert limit.default > 0 and limit.measure in ("seconds", "MB", "KB", "bytes", "bytes per byte"), kind
        assert children.default(kind) == limit.default
        assert limit.variable == "" or limit.variable.startswith("HEADRACE_"), kind


# ---------- the engines on children (line L1 steps 3 and 4) ----------

SRC = str(Path(__file__).resolve().parents[1] / "src")
ECHO = "def parse(path, content):\n    return {'path': path, 'language': 'javascript', 'functions': []}\n"


def _worker_command(body: str, before: str = "") -> list:
    """A tree-sitter worker whose parse function is body's `parse`, after `before` runs"""
    code = (f"import os, sys, time\n{before}\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            f"{body}\nrun_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


@posix_only
def test_c06_16_a_program_past_its_output_cap_that_then_ends_by_itself_is_ended_with_what_it_started(tmp_path,
                                                                                                     monkeypatch):
    """The second opinion's program starts a sleeper that holds its standard output, prints past the cap and ends by
    itself: the cap was passed while it ran, so the end is at a limit (the lead's ruling 9): the group is ended and
    `ended` is given. Before: `ended` empty and the sleeper alive"""
    from headrace import core_second_opinion_run as run
    from headrace.core_second_opinion_run import TOO_MUCH_OUTPUT, run_program
    # The output is read only once the program has ended, so the cap is found passed after its end, always (without
    # this the reader may find it first, which the old code also called a limit: the batch of 2026-12-22)
    read = run._Pipes._read

    def read_after_the_end(self):
        while self.proc.poll() is None and not self.stop.is_set():
            time.sleep(0.01)
        read(self)
    monkeypatch.setattr(run._Pipes, "_read", read_after_the_end)
    pid_file = tmp_path / "sleeper.pid"
    script = ("import subprocess, sys\n"
              f"g = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep({SLEEP})'], "
              "stdin=subprocess.DEVNULL)\n"
              "open(sys.argv[1], 'w').write(str(g.pid))\n"
              "sys.stdout.write('x' * 5000); sys.stdout.flush()\n")
    ran = run_program([sys.executable, "-I", "-c", script, str(pid_file)], tmp_path, b"", 20.0, 512 * 1024 * 1024,
                      1000)
    sleeper = int(pid_file.read_text())
    try:
        assert (ran.end, ran.ended) == (TOO_MUCH_OUTPUT, children.TREE)
        assert gone_within(sleeper, 10), "the sleeper the program left still runs"
    finally:
        _kill(sleeper)


@posix_only
def test_c06_16_twin_a_program_within_its_cap_leaves_what_it_started(tmp_path):
    from headrace.core_second_opinion_run import ENDED, run_program
    pid_file = tmp_path / "sleeper.pid"
    script = ("import subprocess, sys\n"
              f"g = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep({SLEEP})'], "
              "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)\n"
              "open(sys.argv[1], 'w').write(str(g.pid))\n"
              "sys.stdout.write('x' * 500); sys.stdout.flush()\n")
    ran = run_program([sys.executable, "-I", "-c", script, str(pid_file)], tmp_path, b"", 20.0, 512 * 1024 * 1024,
                      1000)
    sleeper = int(pid_file.read_text())
    try:
        assert (ran.end, ran.ended, ran.output) == (ENDED, "", b"x" * 500)
        assert not is_gone(sleeper)
    finally:
        _kill(sleeper)


def test_c11_5_an_interrupt_during_a_tree_sitter_request_releases_and_discards_the_worker(monkeypatch):
    """KeyboardInterrupt in a request: the slot is released, the worker (whose answer is never read) is discarded, and
    shutdown, which runs at exit, returns. Before: the slot stayed busy and shutdown waited for ever"""
    from headrace import ts_worker
    proxy = ts_worker.TreeSitterWorker(command=_worker_command(ECHO))
    proxy.start()
    worker = proxy.pid
    assert worker is not None

    def interrupted(self, *args):
        raise KeyboardInterrupt
    monkeypatch.setattr(ts_worker.TreeSitterWorker, "_request", interrupted)
    with pytest.raises(KeyboardInterrupt):
        proxy.parse("a.js", "function f() {}")
    assert not any(slot.busy for slot in proxy._slots), "the slot of an interrupted request is still held"
    assert proxy.pid is None and gone_within(worker, 10), "the worker of an interrupted request still runs"
    ending = threading.Thread(target=proxy.shutdown, daemon=True)
    ending.start()
    ending.join(ts_worker.timeout_seconds() + 5)
    assert not ending.is_alive(), "shutdown waits for a request that is never answered"


def test_c11_5_twin_a_request_that_is_answered_keeps_its_worker():
    from headrace import ts_worker
    proxy = ts_worker.TreeSitterWorker(command=_worker_command(ECHO))
    try:
        assert proxy.parse("a.js", "function f() {}")["language"] == "javascript"
        assert proxy.pid is not None and not any(slot.busy for slot in proxy._slots)
    finally:
        proxy.shutdown()


def test_c11_8_a_trial_parse_child_that_does_not_read_its_input_is_too_complex_within_its_limit(monkeypatch):
    """The write to a trial-parse child counts inside the time limit: a child that does not read its input cannot
    hold the parse. Before: the write blocked until the child ended (here SLEEP seconds)"""
    from headrace import parse_isolation as iso
    monkeypatch.setenv(iso.TIMEOUT_ENV, "0.5")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", f"import time; time.sleep({SLEEP})")
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)
    started, box = [], {}
    real = subprocess.Popen

    def popen(*args, **kwargs):
        started.append(real(*args, **kwargs))
        return started[-1]
    monkeypatch.setattr(subprocess, "Popen", popen)

    def trial():
        try:
            iso.trial_parse("x = 1\n" * 400000)  # 2.4 MB, past the buffer of any pipe
        except MemoryError as error:
            box["error"] = error
    parsing = threading.Thread(target=trial, daemon=True)
    parsing.start()
    parsing.join(SLEEP / 3)
    try:
        assert not parsing.is_alive(), "the write to a child that does not read held the trial parse past its limit"
        assert "exceeded 0.5 seconds" in str(box["error"]) and box["error"].transient is True
        assert started and started[-1].poll() is not None
    finally:
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def test_c11_8_twin_a_trial_parse_child_that_reads_its_input_parses(monkeypatch):
    from headrace import parse_isolation as iso
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)
    # past the buffer of any pipe, and cheap to parse (one comment): 2 MB of statements take more than the child's
    # 1024 MB to parse (the batch of 2026-12-22)
    assert iso.trial_parse("# " + "x" * (2 * 1024 * 1024) + "\n") is None


def test_c11_8_a_worker_slow_to_say_ready_does_not_hold_a_remembered_failure():
    """A worker that takes seconds to start: another thread's parse of content whose failure is remembered answers at
    once. Before: start() held the handle's lock through the handshake, and the parse waited for it"""
    import hashlib
    from headrace import ts_worker
    proxy = ts_worker.TreeSitterWorker(command=_worker_command(ECHO, before="time.sleep(5)"))
    content = "function f() {}"
    key = ("a.js", hashlib.blake2b(content.encode("utf-8", "replace"), digest_size=16).digest())
    proxy._remember(key, ts_worker.TreeSitterFailure(ts_worker.TIMED_OUT, "remembered"))
    starting = threading.Thread(target=proxy.start, daemon=True)
    starting.start()
    deadline = time.monotonic() + SLEEP
    while proxy._slots[0].proc is None and time.monotonic() < deadline:
        time.sleep(0.02)
    answered = {}

    def parse():
        try:
            proxy.parse("a.js", content)
        except ts_worker.TreeSitterFailure as error:
            answered["reason"] = error.reason
    asking = threading.Thread(target=parse, daemon=True)
    asking.start()
    asking.join(2.0)
    try:
        assert not asking.is_alive(), "a remembered failure waited for a worker's start"
        assert answered == {"reason": ts_worker.TIMED_OUT}
    finally:
        starting.join(SLEEP)
        proxy.shutdown()


# ---------- each row of LIMITS read where its default was held: today's value and today's warning stand ----------

def _readers():
    from headrace import cli_git
    from headrace import core_second_opinion_host as host
    from headrace import core_second_opinion_run_tree as tree
    from headrace import parse_isolation as iso
    from headrace import repository_regex, ts_worker_io
    from headrace.checkers import regex_probe
    mb = 1024 * 1024
    return {
        "trial parse time": (iso.isolation_timeout_seconds, 5.0),
        "trial parse memory": (iso.isolation_memory_limit_bytes, 1024 * mb),
        "python check time": (lambda: children.default("python check time"), 10.0),
        "git ignore time": (lambda: children.default("git ignore time"), 10.0),
        "git state time": (lambda: children.default("git state time"), 10.0),
        "git time": (cli_git.git_seconds, 300.0),
        "git list output": (cli_git.list_cap, 1024 * mb),
        "tree-sitter start time": (ts_worker_io.startup_timeout_seconds, 10.0),
        "tree-sitter request time": (ts_worker_io.timeout_seconds, 2.0),
        "tree-sitter memory": (ts_worker_io.memory_limit_bytes, 512 * mb),
        "regex item time": (lambda: repository_regex.PATTERN_SECONDS, 2.0),
        "regex total time": (lambda: repository_regex.TOTAL_SECONDS, 10.0),
        "regex start time": (lambda: repository_regex.STARTUP_SECONDS, 10.0),
        "taskkill time": (lambda: tree._TASKKILL_SECONDS, 10.0),
        "second opinion time": (host.time_limit_seconds, 10.0),
        "second opinion memory": (host.memory_megabytes, 512),
        "second opinion output": (host.max_kilobytes, 256),
        "second opinion budget": (host.budget_seconds, 600.0),
        "probe item time": (lambda: regex_probe.PROBE_PATTERN_SECONDS, 0.5),
        "probe start time": (lambda: regex_probe.PROBE_STARTUP_SECONDS, 10.0),
        "probe total time": (lambda: regex_probe.PROBE_TOTAL_SECONDS, 5.0),
        "tree-sitter answer per byte": (lambda: ts_worker_io.answer_limit_bytes(1) - ts_worker_io.answer_limit_bytes(0),
                                        8),
        "tree-sitter answer floor": (lambda: ts_worker_io.answer_limit_bytes(0), 16384),
    }


def test_every_row_has_its_reader_and_today_s_value(monkeypatch):
    readers = _readers()
    assert set(readers) == set(children.LIMITS)
    for kind, (read, value) in readers.items():
        variable = children.LIMITS[kind].variable
        if variable:
            monkeypatch.delenv(variable, raising=False)
        assert read() == value, kind


# The rows a person can change by a variable, with the warning a wrong value gives today. The trial parse's two
# variables give none (parse_isolation._positive drops a wrong value in silence): that stands as it is here
WARNINGS = {
    "git time": "HEADRACE_GIT_TIMEOUT should be a positive number; using the default 300: 'abc'",
    "tree-sitter start time": "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT should be a positive number; using the default 10: 'abc'",
    "tree-sitter request time": "HEADRACE_TREE_SITTER_TIMEOUT should be a positive number; using the default 2: 'abc'",
    "tree-sitter memory": "HEADRACE_TREE_SITTER_MEMORY_MB should be a positive number; using the default 512: 'abc'",
    "second opinion time": "HEADRACE_SECOND_OPINION_TIMEOUT should be a positive number; using the default 10: 'abc'",
    "second opinion memory": "HEADRACE_SECOND_OPINION_MEMORY_MB should be a positive number; using the default 512: 'abc'",
    "second opinion output": "HEADRACE_SECOND_OPINION_MAX_KB should be a positive number; using the default 256: 'abc'",
    "second opinion budget": "HEADRACE_SECOND_OPINION_BUDGET should be a positive number; using the default 600: 'abc'",
    "trial parse time": None,
    "trial parse memory": None,
}


def test_a_wrong_value_of_a_row_s_variable_gives_today_s_default_and_today_s_warning(monkeypatch, caplog):
    from headrace import parse_isolation, ts_worker_io
    readers = _readers()
    assert set(WARNINGS) == {kind for kind, limit in children.LIMITS.items() if limit.variable}
    for kind, warning in WARNINGS.items():
        read, value = readers[kind]
        monkeypatch.setenv(children.LIMITS[kind].variable, "abc")
        monkeypatch.setattr(ts_worker_io, "_warned", set())
        monkeypatch.setattr(parse_isolation, "_warned", set())
        caplog.clear()
        with caplog.at_level("WARNING", logger="headrace"):
            assert read() == value, kind
        said = [record.getMessage() for record in caplog.records]
        assert said == ([] if warning is None else [warning]), kind
        monkeypatch.delenv(children.LIMITS[kind].variable)


# ---------- k8l1-3: an interrupt while the worker starts, in languages() and start(), gives the slot back ----------

@pytest.mark.parametrize("begin", ["languages", "start"])
def test_an_interrupt_while_the_worker_starts_gives_its_slot_back_and_ends_the_worker(monkeypatch, begin):
    from headrace import ts_worker
    proxy = ts_worker.TreeSitterWorker(command=_worker_command(ECHO))
    started = []

    def handshake(self, slot):
        started.append(slot.proc.pid)
        raise KeyboardInterrupt
    monkeypatch.setattr(ts_worker.TreeSitterWorker, "_handshake", handshake)
    with pytest.raises(KeyboardInterrupt):
        getattr(proxy, begin)()
    assert not any(slot.busy for slot in proxy._slots), "the slot of an interrupted start is still held"
    assert started and gone_within(started[0], 10) and proxy._slots[0].proc is None
    monkeypatch.undo()
    try:
        assert proxy.parse("a.js", "function f() {}")["language"] == "javascript"
    finally:
        proxy.shutdown()


def test_a_regex_reader_that_meets_an_error_ends_the_read_and_writes_no_traceback(monkeypatch):
    """k8l1-2: the regex child's reader ends at an error it meets (None: the child's end) and writes no traceback"""
    import queue
    import types
    from headrace import repository_regex
    hooked = []
    monkeypatch.setattr(threading, "excepthook", hooked.append)
    lines = queue.Queue()
    repository_regex._start_reader(types.SimpleNamespace(stdout=io.StringIO("text, not bytes\n")), lines,
                                   name="headrace-test-reader")
    assert lines.get(timeout=SLEEP) is None and hooked == []


def test_a_children_reader_that_meets_an_error_gives_what_it_read_not_complete(monkeypatch):
    hooked = []
    monkeypatch.setattr(threading, "excepthook", hooked.append)

    class Broken:
        def read(self, *args):
            raise TypeError("not bytes")
    assert children.read_capped(Broken(), 3, time.monotonic() + SLEEP) == children.Capped(b"", False, False)
    assert hooked == []


# ---------- the request to a regex child within the exchange's time (the same fault as C11-8 (a)) ----------

def test_a_regex_child_that_does_not_read_its_request_ends_the_exchange_within_its_limit(monkeypatch):
    """A child that says ready and never reads its request, which is larger than a pipe holds: the exchange ends within
    its total time, the item untested and the exchange out of time (no empty success), the child ended. Before: the
    write blocked until the child ended by itself (here SLEEP seconds)"""
    from collections import deque
    from headrace import repository_regex
    started, box = [], {}
    real = subprocess.Popen

    def popen(*args, **kwargs):
        started.append(real(*args, **kwargs))
        return started[-1]
    monkeypatch.setattr(subprocess, "Popen", popen)
    pending, settled = deque([0]), []

    def exchange():
        box["how"] = repository_regex.ask_limited_children(
            f"import sys, time\nprint('ready', flush=True)\ntime.sleep({SLEEP})\n", pending,
            lambda items: "x" * (4 * 1024 * 1024) + "\n", lambda item, line: settled.append(item) or True,
            settled.append, 0.5, 1.0, 10.0, "headrace-test-child")
    asking = threading.Thread(target=exchange, daemon=True)
    asking.start()
    asking.join(SLEEP / 3)
    try:
        assert not asking.is_alive(), "the request to a child that does not read held the exchange past its time"
        how = box["how"]
        assert how.started and how.out_of_time and list(pending) == [0] and settled == []
        assert started and started[-1].poll() is not None
    finally:
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def test_a_regex_child_that_reads_its_request_answers_it():
    from collections import deque
    from headrace import repository_regex
    pending, answers = deque([0]), []
    how = repository_regex.ask_limited_children(
        "import sys\nprint('ready', flush=True)\nsys.stdin.readline()\nprint('[1]', flush=True)\n", pending,
        lambda items: "x" * (4 * 1024 * 1024) + "\n", lambda item, line: answers.append((item, line.strip())) or True,
        answers.append, 5.0, 10.0, 10.0, "headrace-test-child")
    assert how.started and not how.out_of_time and answers == [(0, "[1]")] and not pending
