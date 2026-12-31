"""Review round 9 wrap-up (merged tree): utils and checkers/base.py share the prefixes of parse-failure messages.

checkers/base.py classifies the three kinds of MemoryError raised by utils.parse_python_ast by the start of the
message (source over the size limit, parse thread cannot be created, parse thread exited unexpectedly) and gives
each its own suggestion. Each side used to keep its own copy of the literals: if utils changed its wording, the
classification would silently fall back to "out of memory". Now the prefixes are defined in utils
(SOURCE_TOO_LARGE_PREFIX, NO_PARSE_THREAD_PREFIX, PARSE_THREAD_DIED_PREFIX); utils builds its messages from them
and base.py imports the same constants.
All three failures are produced through the real code path (utils._NEEDS_BIG_STACK is set to True, so every
version takes the same path as 3.10), and the tests check that the message starts with the constant and
that _memory_error_kind and parse_python yield the right suggestion category.
"""
import threading

import pytest

from headrace import parse_isolation, utils
from headrace.checkers import base

LARGE = "x = 1\n" * (utils.DIRECT_PARSE_MAX_CHARS // 6 + 10)
PARSE_THREAD_NAME = "headrace-parse"


@pytest.fixture(autouse=True)
def big_stack_path(monkeypatch):
    """Take the big-stack thread path; recreate the parse thread for every case; shorten the liveness-check
    interval while waiting; no trial parse"""
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)
    monkeypatch.setattr(utils, "_parse_state", None)
    monkeypatch.setattr(utils, "_PARSE_POLL_SECONDS", 0.05)
    monkeypatch.setenv(parse_isolation.MODE_ENV, "off")


def _run_with_deadline(func, seconds=10):
    """Run in another thread and treat a timeout as a hang (the test fails instead of hanging the whole suite)"""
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


def _too_large(monkeypatch):
    """Source over the size limit (the limit is lowered, so no real 4 MB source is needed)"""
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    return LARGE


def _no_thread(monkeypatch):
    """Creating the parse thread fails (threading raises RuntimeError when thread count or address space is
    limited); only the parse thread is intercepted, other threads start as usual"""
    real_start = threading.Thread.start

    def start(self):
        if self.name == PARSE_THREAD_NAME:
            raise RuntimeError("can't start new thread")
        return real_start(self)
    monkeypatch.setattr(threading.Thread, "start", start)
    return LARGE


def _thread_died(monkeypatch):
    """On the next channel fetch: hand the real channel to the caller, then make its thread exit as agreed, so the
    caller finds the thread dead only while waiting for the result"""
    utils.parse_python_ast("x = 1\n", "m.py")
    real = utils._parse_channel

    def once():
        channel = real()
        monkeypatch.setattr(utils, "_parse_channel", real)
        channel.requests.put(None)
        channel.worker.join(10)
        assert not channel.worker.is_alive()
        return channel
    monkeypatch.setattr(utils, "_parse_channel", once)
    return "y = 2\n"


FAILURES = [
    pytest.param(_too_large, "SOURCE_TOO_LARGE_PREFIX", "too_large", id="too-large"),
    pytest.param(_no_thread, "NO_PARSE_THREAD_PREFIX", "no_thread", id="no-thread"),
    pytest.param(_thread_died, "PARSE_THREAD_DIED_PREFIX", "thread_died", id="thread-died"),
]


@pytest.mark.parametrize("make, prefix, kind", FAILURES)
def test_real_message_starts_with_the_shared_prefix(monkeypatch, make, prefix, kind):
    source = make(monkeypatch)
    with pytest.raises(MemoryError) as info:
        _run_with_deadline(lambda: utils.parse_python_ast(source, "m.py"))
    message = str(info.value)
    assert message.startswith(getattr(utils, prefix)), message
    assert base._memory_error_kind(message) == kind, message


@pytest.mark.parametrize("make, prefix, kind", FAILURES)
def test_parse_python_gives_the_advice_of_that_kind(monkeypatch, make, prefix, kind):
    """Through the checkers' parse_python: the parse_error suggestion belongs to this category instead of falling
    back to the "out of memory" one"""
    source = make(monkeypatch)
    tree, violation = _run_with_deadline(lambda: base.parse_python(source, "pkg/m.py"))
    assert tree is None and violation.type == "parse_error"
    assert base._advice_kind(violation.suggestion) == kind, violation.message


@pytest.mark.parametrize("make, prefix, kind", FAILURES)
def test_classification_follows_the_utils_constants(make, prefix, kind):
    """base.py uses the utils constants themselves (not its own copies): any message that starts with the constant
    falls into this category"""
    shared = getattr(utils, prefix)
    assert isinstance(shared, str) and shared
    assert getattr(base, prefix) is shared
    assert base._memory_error_kind(shared + ", the rest is free text") == kind
    assert base._memory_error_kind("free text: " + shared) == "memory"
