"""The tree-sitter worker process (headrace.ts_worker): one resident subprocess parses with tree-sitter on behalf of
this process, one request at a time, under a time limit (HEADRACE_TREE_SITTER_TIMEOUT, default 2 seconds) and a memory
limit (HEADRACE_TREE_SITTER_MEMORY_MB, default 512 MB).

- The worker is a JSON-lines protocol over stdin/stdout: {"path", "content", "timeout"} -> {"result": {...}} or
  {"error": "..."}, after a handshake (test_tree_sitter_worker_handshake.py); its parse function is injectable
  (run_worker(parse=...)), so these tests drive the proxy with stand-in workers that are slow, crash, or allocate
  memory, without tree-sitter and without crafted inputs.
- Over the time limit, or when the worker exits or exceeds the memory limit, the request fails with a
  TreeSitterFailure that names the reason, the worker is killed, and the next request starts a fresh worker.
- The worker never outlives this process: it is killed at exit, an idle worker ends on EOF when this process is
  gone, and a worker in the middle of a parse ends on its own shortly after the request's time limit (POSIX).
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from _processes import gone_within

from headrace import ts_worker
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

SRC = str(Path(__file__).resolve().parents[1] / "src")
TIMEOUT_ENV = "HEADRACE_TREE_SITTER_TIMEOUT"
MEMORY_ENV = "HEADRACE_TREE_SITTER_MEMORY_MB"
POSIX = os.name == "posix"


def _stub(body: str):
    """A worker command whose parse function is defined by body (the function is named parse)"""
    code = f"import os, sys, time\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n{body}\nrun_worker(parse=parse)\n"
    return [sys.executable, "-c", code]


ECHO = "def parse(path, content):\n    return {'path': path, 'language': 'javascript', 'functions': [{'name': 'f', 'line': 1, 'length': len(content)}]}\n"
SLOW = "def parse(path, content):\n    time.sleep(30)\n    return None\n"
DIES = "def parse(path, content):\n    os._exit(3)\n"
# Writes 300 MB (bytes actually touched, so resident memory grows), then waits for the parent to notice
HUNGRY = "def parse(path, content):\n    global keep\n    keep = b'x' * (300 << 20)\n    time.sleep(30)\n    return None\n"


@pytest.fixture
def worker():
    started = []

    def make(body):
        proxy = TreeSitterWorker(command=_stub(body))
        started.append(proxy)
        return proxy

    yield make
    for proxy in started:
        proxy.shutdown()


def _gone(pid: int, within: float = 5.0) -> bool:
    return gone_within(pid, within)  # a zombie counts as gone (tests/_processes.py)


# ---------- the limits ----------

@pytest.mark.parametrize("raw, expected", [(None, 2.0), ("", 2.0), ("0.5", 0.5), (" 3 ", 3.0)])
def test_timeout_from_environment(monkeypatch, raw, expected):
    monkeypatch.delenv(TIMEOUT_ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(TIMEOUT_ENV, raw)
    assert ts_worker.timeout_seconds() == expected


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf"])
def test_an_invalid_timeout_falls_back_to_the_default_with_a_warning(monkeypatch, caplog, raw):
    """Section 1 of CONFIG.md: an invalid value is dropped, the default applies, and a warning is logged"""
    monkeypatch.setenv(TIMEOUT_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert ts_worker.timeout_seconds() == 2.0
    assert any(TIMEOUT_ENV in record.getMessage() and "2" in record.getMessage() for record in caplog.records)


@pytest.mark.parametrize("raw, expected", [(None, 512), ("64", 64), ("abc", 512), ("0", 512)])
def test_memory_limit_from_environment(monkeypatch, raw, expected):
    monkeypatch.delenv(MEMORY_ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(MEMORY_ENV, raw)
    ts_worker._warned.clear()
    assert ts_worker.memory_limit_bytes() == expected * 1024 * 1024


# ---------- the protocol ----------

def test_a_request_is_answered_with_the_parse_result(worker):
    proxy = worker(ECHO)
    result = proxy.parse("a.js", "function f() {}\n")
    assert result["functions"] == [{"name": "f", "line": 1, "length": 16}]
    assert result["path"] == "a.js"


def test_requests_reuse_one_resident_worker(worker):
    proxy = worker(ECHO)
    proxy.parse("a.js", "x")
    first = proxy.pid
    proxy.parse("b.js", "y" * 100_000)
    assert proxy.pid == first and first is not None and _gone(first, within=0) is False


# ---------- over a limit: kill, fall back, restart ----------

def test_a_slow_parse_times_out_and_the_worker_is_replaced(worker, monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV, "0.3")
    proxy = worker(SLOW)
    proxy.start()
    first = proxy.pid
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", "x")
    assert time.monotonic() - started < 3.0
    assert info.value.reason == ts_worker.TIMED_OUT
    assert proxy.pid is None and _gone(first)
    # the next request gets a fresh worker
    proxy.start()
    assert proxy.pid not in (None, first)
    with pytest.raises(TreeSitterFailure):
        proxy.parse("b.js", "y")


def test_a_worker_that_exits_during_a_request_is_replaced(worker):
    proxy = worker(DIES)
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", "x")
    assert info.value.reason == ts_worker.WORKER_FAILED
    with pytest.raises(TreeSitterFailure):
        proxy.parse("b.js", "y")


def test_a_worker_that_died_between_requests_is_restarted_before_the_next_one(worker):
    proxy = worker(ECHO)
    proxy.parse("a.js", "x")
    first = proxy.pid
    os.kill(first, signal.SIGKILL)
    time.sleep(0.2)
    assert proxy.parse("b.js", "y")["functions"][0]["length"] == 1
    assert proxy.pid not in (None, first)
    assert _gone(first)  # reaped when the proxy noticed it


@pytest.mark.skipif(ts_worker.resident_bytes(os.getpid()) is None and not sys.platform.startswith("linux"),
                    reason="the memory of a subprocess cannot be observed on this platform")
def test_a_parse_over_the_memory_limit_is_stopped(worker, monkeypatch):
    monkeypatch.setenv(MEMORY_ENV, "64")
    monkeypatch.setenv(TIMEOUT_ENV, "10")
    proxy = worker(HUNGRY)
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", "x")
    assert time.monotonic() - started < 8.0
    # Linux enforces RLIMIT_AS inside the worker (the allocation fails or the worker dies); elsewhere the parent
    # watches the worker's resident memory
    assert info.value.reason in (ts_worker.OVER_MEMORY, ts_worker.WORKER_FAILED)


def test_a_worker_that_cannot_start_fails_the_request(worker):
    proxy = TreeSitterWorker(command=[str(Path("/nonexistent") / "python")])
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", "x")
    assert info.value.reason == ts_worker.WORKER_FAILED
    proxy.shutdown()


# ---------- lifecycle ----------

def test_shutdown_ends_the_worker(worker):
    proxy = worker(ECHO)
    proxy.parse("a.js", "x")
    pid = proxy.pid
    proxy.shutdown()
    assert _gone(pid)
    assert proxy.pid is None


def test_the_global_worker_is_shut_down_at_exit(monkeypatch):
    """A scan in a child interpreter starts the global worker; when that interpreter exits, the worker is gone (the
    request itself may fail with GRAMMAR_MISSING where tree-sitter is not installed: the worker stays either way)"""
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\n"
            "from headrace.ts_worker import TreeSitterFailure, get_worker\n"
            "worker = get_worker()\n"
            "try:\n    worker.parse('a.js', 'function f() {}\\n')\nexcept TreeSitterFailure:\n    pass\n"
            "print(worker.pid, flush=True)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    pid = int(out.stdout.strip())
    assert _gone(pid)


@pytest.mark.skipif(not POSIX, reason="the worker ends itself through an interval timer, which needs POSIX signals")
def test_a_worker_in_the_middle_of_a_parse_ends_itself_when_this_process_is_killed(monkeypatch):
    """The parent is killed with SIGKILL (no cleanup runs) while the worker is inside a long parse: the worker ends
    on its own shortly after the request's time limit instead of finishing the parse"""
    monkeypatch.setenv(TIMEOUT_ENV, "0.5")
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\n"
            "from headrace.ts_worker import TreeSitterWorker\n"
            f"worker = TreeSitterWorker(command={_stub(SLOW)!r})\n"
            "worker.start()\n"
            "print(worker.pid, flush=True)\n"
            "worker.parse('a.js', 'x')\n")
    parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        pid = int(parent.stdout.readline().strip())
        time.sleep(0.2)  # the request is under way
        parent.kill()
        parent.wait()
        assert _gone(pid, within=6.0)
    finally:
        parent.kill()
        parent.wait()
        parent.stdout.close()


def test_the_global_worker_registers_its_shutdown_at_exit(monkeypatch):
    registered = []
    monkeypatch.setattr(ts_worker.atexit, "register", lambda func: registered.append(func))
    monkeypatch.setattr(ts_worker, "_global_worker", None)
    proxy = ts_worker.get_worker()
    assert registered == [proxy.shutdown]
    assert ts_worker.get_worker() is proxy and len(registered) == 1
