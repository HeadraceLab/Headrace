"""Round 9 r9/util: the Python parse entry point and the large-stack parse thread on 3.10.

- R2: on 3.10 source longer than SAFE_PARSE_MAX_CHARS is always rejected, yet it used to get a full trial parse
  in a subprocess under parse isolation first (up to 5 seconds, 1 GB) and then be rejected anyway; for even larger
  source the error text turned into "code too complex". The size limit is now checked before the trial parse.
- F1, F2: see the notes on the section below.
"""
import queue
import subprocess
import threading

import pytest

from headrace import parse_isolation, utils


@pytest.fixture
def big_stack_path(monkeypatch):
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)


@pytest.fixture
def no_subprocess(monkeypatch):
    """Records (and blocks) any attempt to start a subprocess"""
    started = []

    def refuse(*args, **kwargs):
        started.append(args[0] if args else kwargs.get("args"))
        raise AssertionError("no subprocess should be started")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    return started


# Larger than ISOLATE_ABOVE_CHARS (1 MB): the suspicious level would also want a trial parse first
LARGE = "x = 1\n" * 200000


@pytest.mark.parametrize("mode", ["suspicious", "all"])
def test_oversized_source_is_rejected_before_trial_parse(big_stack_path, no_subprocess, monkeypatch, mode):
    """R2: source bound to be rejected by the size limit no longer starts a trial-parse subprocess, and the error matches the off level"""
    monkeypatch.setenv(parse_isolation.MODE_ENV, mode)
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    with pytest.raises(MemoryError, match="source exceeds") as info:
        utils.parse_python_ast(LARGE, "m.py")
    assert "code too complex" not in str(info.value)
    assert no_subprocess == []


def test_oversized_source_with_long_import_gets_the_size_message(big_stack_path, monkeypatch):
    """R2: for source over the size limit the error matches the off level (no other pre-screen reports "code too complex" first)"""
    monkeypatch.setenv(parse_isolation.MODE_ENV, "suspicious")
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    source = "import " + ".".join(["a"] * 1000) + "\n"
    with pytest.raises(MemoryError, match="source exceeds"):
        utils.parse_python_ast(source, "m.py")


def test_source_within_the_limit_is_still_guarded(big_stack_path, monkeypatch):
    """Control for R2: source within the size limit still goes through parse isolation first"""
    calls = []
    monkeypatch.setattr(parse_isolation, "guard", lambda source: calls.append(source))
    tree = utils.parse_python_ast("x = 1\n", "m.py")
    assert tree.body[0].targets[0].id == "x" and calls == ["x = 1\n"]


# ---------- F1, F2: the parse thread's queue, thread and "exited" event form one set ----------
# The queue and thread used to live in two globals read separately: when several callers rebuilt after the parse
# thread died, a caller could get "old queue + new live thread", put its request into the old queue with no consumer
# while the liveness check looked at the new thread, and wait forever (F1).
# On 3.10, several threads calling is_alive() at once on a just-finished thread could also raise AssertionError or
# RuntimeError (F2).

@pytest.fixture
def fresh_channel(big_stack_path, monkeypatch):
    """Each test recreates the parse thread; the liveness-check interval while waiting is shortened to speed the tests up"""
    monkeypatch.setattr(utils, "_parse_state", None)
    monkeypatch.setattr(utils, "_PARSE_POLL_SECONDS", 0.05)


def _run_with_deadline(func, seconds=10):
    """Runs in another thread; a timeout counts as a hang (failing the test instead of hanging the whole suite)"""
    box = {}

    def target():
        try:
            box["value"] = func()
        except BaseException as e:
            box["error"] = e
    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(seconds)
    assert not worker.is_alive(), "hung"
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _stop(channel):
    """Makes the parse thread exit as agreed (simulating an unexpected death) and waits for it to finish"""
    channel.requests.put(None)
    channel.worker.join(10)
    assert not channel.worker.is_alive()


def _dead_thread():
    thread = threading.Thread(target=lambda: None)
    thread.start()
    thread.join()
    return thread


def test_caller_judges_the_thread_of_the_queue_it_used(fresh_channel, monkeypatch):
    """F1: after the caller got the channel and before it queued the request, the old parse thread exited and another
    caller finished the rebuild. The caller must judge liveness by the set it got: fail fast instead of watching the
    new thread while waiting on the old queue forever"""
    utils.parse_python_ast("x = 1\n", "m.py")
    real = utils._parse_channel
    seen = {}

    def racing():
        channel = real()
        monkeypatch.setattr(utils, "_parse_channel", real)
        _stop(channel)
        utils.parse_python_ast("y = 2\n", "m.py")          # another caller: finds the thread dead and rebuilds
        seen["old"], seen["new"] = channel, utils._parse_state
        return channel
    monkeypatch.setattr(utils, "_parse_channel", racing)
    with pytest.raises(MemoryError, match="the parse thread exited unexpectedly"):
        _run_with_deadline(lambda: utils.parse_python_ast("z = 3\n", "m.py"))
    assert seen["new"].worker is not seen["old"].worker and seen["new"].worker.is_alive()
    tree = _run_with_deadline(lambda: utils.parse_python_ast("w = 4\n", "m.py"))
    assert tree.body[0].targets[0].id == "w" and utils._parse_state is seen["new"]


def test_thread_that_died_before_its_loop_is_replaced(fresh_channel, monkeypatch):
    """F1 edge case: the thread died before entering its loop, so the "exited" event is never set; it must still be detected via is_alive and rebuilt"""
    stale = utils._ParseChannel(queue.Queue(), _dead_thread(), threading.Event())
    monkeypatch.setattr(utils, "_parse_state", stale)
    tree = _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert tree.body[0].targets[0].id == "y"
    assert utils._parse_state is not stale and utils._parse_state.worker.is_alive()


def test_exited_channel_is_not_used_while_its_thread_still_looks_alive(fresh_channel, monkeypatch):
    """F1: a channel whose "exited" event is set (the thread is exiting) is no longer used, even if is_alive() is still True"""
    release = threading.Event()
    lingering = threading.Thread(target=release.wait, args=(60,), daemon=True)
    lingering.start()
    exited = threading.Event()
    exited.set()
    stale = utils._ParseChannel(queue.Queue(), lingering, exited)
    monkeypatch.setattr(utils, "_parse_state", stale)
    try:
        tree = _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    finally:
        release.set()
    assert tree.body[0].targets[0].id == "y" and utils._parse_state is not stale


class _RacingThread:
    """Simulates a just-finished thread on 3.10: is_alive() raises the race exception. With after_put True, the
    thread is still "alive" until the request is queued and only starts raising afterwards"""

    def __init__(self, error, after_put):
        self.error, self.broken = error, not after_put

    def is_alive(self):
        if self.broken:
            raise self.error
        return True


class _Requests(queue.Queue):
    def __init__(self, thread):
        super().__init__()
        self.thread = thread

    def put(self, item, *args, **kwargs):
        super().put(item, *args, **kwargs)
        self.thread.broken = True


RACE_ERRORS = [AssertionError(), RuntimeError("release unlocked lock")]


@pytest.mark.parametrize("error", RACE_ERRORS, ids=["AssertionError", "RuntimeError"])
def test_racing_is_alive_counts_as_dead_when_choosing_a_channel(fresh_channel, monkeypatch, error):
    """F2: when is_alive() raises the race exception while fetching the channel, the thread is treated as dead and rebuilt instead of the exception reaching the caller"""
    thread = _RacingThread(error, after_put=False)
    stale = utils._ParseChannel(_Requests(thread), thread, threading.Event())
    monkeypatch.setattr(utils, "_parse_state", stale)
    tree = _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert tree.body[0].targets[0].id == "y" and utils._parse_state is not stale


@pytest.mark.parametrize("error", RACE_ERRORS, ids=["AssertionError", "RuntimeError"])
def test_racing_is_alive_while_waiting_is_the_designed_error(fresh_channel, monkeypatch, error):
    """F2: when is_alive() raises the race exception while waiting for the result, the caller gets the intended
    MemoryError (recorded as parse_error), not an AssertionError or RuntimeError propagating up to the tool-call layer"""
    thread = _RacingThread(error, after_put=True)
    monkeypatch.setattr(utils, "_parse_state", utils._ParseChannel(_Requests(thread), thread, threading.Event()))
    with pytest.raises(MemoryError, match="the parse thread exited unexpectedly"):
        _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))


def test_reentrant_parse_from_any_parse_thread(fresh_channel):
    """A re-entrant call from inside the parse thread (e.g. a warnings hook during parsing) parses directly, even if the global channel has been replaced by a new set"""
    import warnings
    utils.parse_python_ast("x = 1\n", "m.py")
    nested = []
    original = warnings.showwarning

    def hook(*args, **kwargs):
        utils._parse_state = None                    # simulate the global channel having been replaced by now
        nested.append(utils.parse_python_ast("z = 3\n", "inner.py").body[0].targets[0].id)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = hook
        try:
            _run_with_deadline(lambda: utils.parse_python_ast("s = '\\d'\n", "outer.py"))
        finally:
            warnings.showwarning = original
    assert nested == ["z"]
    assert utils._parse_state is None                # the re-entrant call parsed directly without creating another thread for it
