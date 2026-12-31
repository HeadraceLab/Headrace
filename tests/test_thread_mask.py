"""Ruling F21 of 2026-11-15: the four kinds of thread that start no process (the parse thread, the tree-sitter
worker's reader, the MCP reader, the pattern probe's reader) are born with SIGINT blocked, so that an interrupt always
reaches a thread that handles it. With a second thread that does not block SIGINT the kernel may hand the interrupt
to that thread while the main thread switches SIGINT's disposition, and CPython drops it ("Signal 2 ignored due to
race condition"). The helper thread_mask.start_with_sigint_blocked blocks SIGINT in the creating thread around
Thread.start (the new thread inherits the mask) and restores the creator's mask afterwards, also when the start
fails; an interrupt that arrives during the start is then delivered to the creator after it. Where
signal.pthread_sigmask does not exist nothing changes.

The sensing thread and the pool of scan_parallel start child processes, which would inherit a blocked mask: they are
left as they are, and their tests pin that.

Every test runs in a CHILD Python process, started with SIGINT's disposition set back to the default; every signal is
raised or sent there, never in the pytest process. The masks are read inside the threads themselves (a recording
Thread class stands in for threading.Thread)."""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
SIGINT = int(signal.SIGINT)
SIGUSR1 = int(getattr(signal, "SIGUSR1", 10))

pytestmark = pytest.mark.skipif(not hasattr(signal, "pthread_sigmask"), reason="POSIX signal masks")

# The child: argv[1] names the case. Each thread records its own mask when it starts running (Recording.run); the
# child prints one JSON line: the masks of the threads by name, the creator's mask before and after, the events
_CHILD = r'''
import io, json, os, queue, signal, subprocess, sys, threading, time, types

_mask = signal.pthread_sigmask
masks = {}
events = []
_Real = threading.Thread


def own():
    return sorted(int(s) for s in _mask(signal.SIG_BLOCK, ()))


class Recording(_Real):
    def run(self):
        masks[self.name] = own()
        super().run()


def wait_for(name):
    deadline = time.monotonic() + 20
    while name not in masks and time.monotonic() < deadline:
        time.sleep(0.01)
    return masks.get(name)


# The child sleeps in short steps: a SIGINT that arrives after its last check of pending signals and before a sleep
# starts does not interrupt that sleep (CPython's handler only records the signal), so one long sleep could hold the
# KeyboardInterrupt for its whole length (queue row AZL-24: 30 s instead of milliseconds, once under load); with
# steps of 50 ms the recorded signal is raised when the step ends
STEPS = "import time\nprint('up', flush=True)\nwhile True:\n    time.sleep(0.05)\n"


def interrupt_child():
    """Start a child process from this thread, send it SIGINT, return its status (as main: -2)"""
    child = subprocess.Popen([sys.executable, "-I", "-c", STEPS], stdout=subprocess.PIPE, text=True)
    child.stdout.readline()
    os.kill(child.pid, signal.SIGINT)
    try:
        return child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        return "still running after SIGINT"


threading.Thread = Recording
case = sys.argv[1]
out = {}
before = own()

if case in ("helper", "keeps_sigint", "keeps_other"):
    from headrace.thread_mask import start_with_sigint_blocked
    if case == "keeps_sigint":
        _mask(signal.SIG_BLOCK, (signal.SIGINT,))
    if case == "keeps_other":
        _mask(signal.SIG_BLOCK, (signal.SIGUSR1,))
    before = own()
    t = threading.Thread(target=lambda: None, name="probe")
    start_with_sigint_blocked(t)
    t.join()
elif case == "fails":
    from headrace.thread_mask import start_with_sigint_blocked
    t = threading.Thread(target=lambda: None, name="probe")
    t.start()
    t.join()
    try:
        start_with_sigint_blocked(t)  # a thread can be started once
    except RuntimeError as e:
        events.append(["raised", "RuntimeError"])
elif case == "interrupt":
    from headrace.thread_mask import start_with_sigint_blocked

    class Raising(Recording):
        def start(self):
            events.append(["start in"])
            signal.raise_signal(signal.SIGINT)
            super().start()
            events.append(["start out"])

    t = Raising(target=lambda: None, name="probe")
    try:
        start_with_sigint_blocked(t)
        events.append(["returned"])
    except KeyboardInterrupt:
        events.append(["KeyboardInterrupt", t.ident is not None])
    t.join()
elif case == "block_raises":
    from headrace.thread_mask import start_with_sigint_blocked

    def interrupted(how, sigs):
        result = _mask(how, sigs)
        if how == signal.SIG_BLOCK and signal.SIGINT in set(sigs):
            raise KeyboardInterrupt  # as pthread_sigmask raises an interrupt recorded just before it
        return result

    signal.pthread_sigmask = interrupted
    t = threading.Thread(target=lambda: None, name="probe")
    try:
        start_with_sigint_blocked(t)
        events.append(["returned"])
    except KeyboardInterrupt:
        events.append(["KeyboardInterrupt", t.ident is not None])
    signal.pthread_sigmask = _mask
elif case == "no_sigmask":
    from headrace.thread_mask import start_with_sigint_blocked
    del signal.pthread_sigmask
    t = threading.Thread(target=lambda: None, name="probe")
    start_with_sigint_blocked(t)
    t.join()
    signal.pthread_sigmask = _mask
elif case == "parse":
    from headrace import utils
    utils._NEEDS_BIG_STACK = True  # the parse thread of Python 3.10, on every version
    utils.parse_python_ast("x = 1\n")
    wait_for("headrace-parse")
elif case == "ts_reader":
    from headrace.ts_worker import TreeSitterWorker
    stub = ("import sys\nsys.path.insert(0, %r)\nfrom headrace.ts_worker import run_worker\n"
            "run_worker(parse=lambda path, content: None)\n" % sys.argv[2])
    worker = TreeSitterWorker(command=[sys.executable, "-c", stub])
    worker.start()
    wait_for("headrace-ts-worker-reader")
    worker.shutdown()
elif case == "mcp_reader":
    from headrace import mcp_input
    mcp_input.hand_over(iter([]))
    wait_for("headrace-mcp-reader")
elif case == "probe_reader":
    from headrace import repository_regex  # the one exchange's reader, named by the probe (ask_limited_children)
    # bytes, as children.start gives the child's output (line K8 L1; a text stand-in killed the reader: N-241)
    repository_regex._start_reader(types.SimpleNamespace(stdout=io.BytesIO(b"")), queue.Queue(),
                                   name="headrace-pattern-probe")
    wait_for("headrace-pattern-probe")
elif case == "sensing":
    os.environ["HEADRACE_AUTO_SENSING"] = "1"
    from headrace import mcp_server
    done = threading.Event()

    class Guard:
        def post_call_sensing_and_sync(self):
            masks["sensing"] = own()
            out["child"] = interrupt_child()
            done.set()

    mcp_server._schedule_post_call_sensing(Guard())
    done.wait(20)
elif case == "pool":
    from pathlib import Path
    from headrace.parallel import ParallelScanner

    def scan(path):
        masks["pool"] = own()
        out["child"] = interrupt_child()
        return {"ok": True}

    ParallelScanner(Path("."), max_workers=2).scan_files(["a.py"], scan, {".py"})
elif case in ("nested_trial", "outside_trial"):
    # The trial-parse child, sent SIGINT at once after its start: from inside the parse thread (a nested parse from a
    # warnings hook during a parse, Python 3.10's corner) or from the main thread (outside any blocked thread). The
    # child is born with SIGINT blocked in both cases (the parse thread runs with it blocked; the main thread blocks it
    # around the start alone), so the signal stays pending until the child's first act unblocks it. Sent to a child
    # born with SIGINT unblocked, it could land while the interpreter is still starting (after CPython installs its
    # handler, before the script runs): "Fatal Python error: init_import_site" and exit status 1, not -2 (queue row
    # AZL-33, once under load in the Linux 3.15 lane; reproduced at will by delaying the signal 1-16 ms)
    os.environ["HEADRACE_PARSE_ISOLATION"] = "all"
    import warnings
    from headrace import parse_isolation, utils
    trials = []
    _Popen = subprocess.Popen

    def popen(args, *rest, **kwargs):
        if parse_isolation.CHILD_SCRIPT not in args or threading.current_thread().name not in plan_threads:
            return _Popen(args, *rest, **kwargs)
        held = _mask(signal.SIG_BLOCK, (signal.SIGINT,))
        try:
            proc = _Popen(args, *rest, **kwargs)
            os.kill(proc.pid, signal.SIGINT)
        finally:
            _mask(signal.SIG_SETMASK, held)
        trials.append([threading.current_thread().name, proc])
        return proc

    parse_isolation.subprocess.Popen = popen
    if case == "outside_trial":
        plan_threads = {"MainThread"}
        try:
            parse_isolation.trial_parse("x = 1\n")
        except Exception as e:
            events.append(["raised", type(e).__name__])
    else:
        plan_threads = set()
        utils._NEEDS_BIG_STACK = True  # the parse thread of Python 3.10, on every version

        def hook(*args, **kwargs):
            if threading.current_thread().name == "headrace-parse" and not trials:
                plan_threads.add("headrace-parse")
                try:
                    utils.parse_python_ast("y = 2\n")
                except Exception as e:
                    events.append(["raised", type(e).__name__])

        warnings.simplefilter("always")
        warnings.showwarning = hook
        utils.parse_python_ast("s = '\\d'\n")  # an invalid escape: a warning during the parse
    out["trials"] = [[name, proc.returncode] for name, proc in trials]

out.update({"masks": masks, "before": before, "after": own(), "events": events})
print(json.dumps(out))
'''


def _default_sigint() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def _run(case: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = str(SRC)
    # SIGINT's disposition set back to the default in the child: one inherited as ignored (pytest started with & in
    # a non-interactive shell, or under nohup) would keep the child and its own children from ending on SIGINT
    proc = subprocess.run([sys.executable, "-c", _CHILD, case, str(SRC)], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=60, preexec_fn=_default_sigint)
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 0, err[-3000:]
    return json.loads(proc.stdout.decode("utf-8").splitlines()[-1])


def test_the_new_thread_is_born_with_sigint_blocked_and_the_creators_mask_is_restored():
    got = _run("helper")
    assert SIGINT in got["masks"]["probe"]
    assert got["before"] == got["after"] == []


def test_a_sigint_block_the_creator_had_is_kept():
    got = _run("keeps_sigint")
    assert got["before"] == got["after"] == [SIGINT]
    assert SIGINT in got["masks"]["probe"]


def test_the_creators_other_blocked_signals_are_kept_and_inherited():
    got = _run("keeps_other")
    assert got["before"] == got["after"] == [SIGUSR1]
    assert sorted(got["masks"]["probe"]) == sorted([SIGINT, SIGUSR1])


def test_the_creators_mask_is_restored_when_the_start_fails():
    got = _run("fails")
    assert got["events"] == [["raised", "RuntimeError"]]
    assert got["before"] == got["after"] == []


def test_an_interrupt_raised_during_the_start_reaches_the_creator_after_it():
    got = _run("interrupt")
    assert got["events"] == [["start in"], ["start out"], ["KeyboardInterrupt", True]]
    assert SIGINT in got["masks"]["probe"]
    assert got["after"] == []


def test_the_creators_mask_is_restored_when_the_block_call_raises_an_interrupt():
    got = _run("block_raises")
    assert got["events"] == [["KeyboardInterrupt", False]]
    assert got["after"] == []


def test_without_signal_masks_the_thread_is_started_as_before():
    got = _run("no_sigmask")
    assert got["masks"]["probe"] == []
    assert got["after"] == []


@pytest.mark.parametrize("case, name", [
    ("parse", "headrace-parse"),
    ("ts_reader", "headrace-ts-worker-reader"),
    ("mcp_reader", "headrace-mcp-reader"),
    ("probe_reader", "headrace-pattern-probe"),
])
def test_the_four_threads_that_start_no_process_run_with_sigint_blocked(case, name):
    got = _run(case)
    assert got["masks"].get(name) is not None, got
    assert SIGINT in got["masks"][name]
    assert got["after"] == got["before"] == []


@pytest.mark.parametrize("case", ["sensing", "pool"])
def test_the_threads_that_start_processes_keep_sigint_unblocked_and_their_children_end_on_it(case):
    got = _run(case)
    assert got["masks"].get(case) == [], got
    assert got["child"] == -signal.SIGINT


@pytest.mark.parametrize("case, thread", [("nested_trial", "headrace-parse"), ("outside_trial", "MainThread")])
def test_the_trial_parse_child_ends_on_sigint_also_when_started_from_the_parse_thread(case, thread):
    """Ruling F21, follow-up: the trial-parse child unblocks SIGINT as its first act, so that a child started by a
    nested parse inside the parse thread (which runs with SIGINT blocked) ends on SIGINT as one started elsewhere.
    The signal is sent while the child's SIGINT is still blocked, so it is delivered at that first act and never
    during the interpreter's start (AZL-33). Planted change: the child script without the unblock"""
    got = _run(case)
    assert got["trials"] == [[thread, -signal.SIGINT]], got


def test_the_children_end_on_sigint_also_when_pytest_runs_with_sigint_ignored():
    """pytest started with SIGINT ignored (a command run with & in a non-interactive shell, or nohup) passed the
    ignore on to the children, and the tests that send SIGINT failed. Each child starts with SIGINT's disposition set
    back to the default. The pytest process only ignores SIGINT for the time of the run; no signal is sent to it.
    Planted change: _run without the reset"""
    held = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        got = _run("sensing")
    finally:
        signal.signal(signal.SIGINT, held if held is not None else signal.default_int_handler)
    assert got["child"] == -signal.SIGINT
