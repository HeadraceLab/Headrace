"""The tree-sitter worker pool: a parallel scan with N scan workers may use up to N worker processes.

- Outside a pool (every sequential path) the handle keeps one worker process, and concurrent requests wait for it,
  as before.
- Inside handle.pool(n) (ParallelScanner.scan_files opens one with its number of scan workers), a request that finds
  every running worker busy starts another one, up to HEADRACE_TREE_SITTER_WORKERS (a positive whole number; default
  the number of scan workers; an invalid value is dropped with a warning once, like the other variables). Workers are
  started on demand, so a pool used by one thread still has one worker. When the last pool ends, the extra workers
  end; the first one stays, as outside a pool. shutdown() ends them all.
- Each worker has the same limits; the circuit breaker, the retry window and the content memo belong to the handle,
  so they are shared across the pool: three failures in a row anywhere disable it, and a remembered failure applies
  whichever worker would have taken the request.

The stand-in workers sleep instead of parsing (no tree-sitter needed) and answer with their own pid.
"""
import sys
import threading
import time
from pathlib import Path

import pytest
from _processes import gone_within

from headrace import ts_worker
from headrace.parallel import ParallelScanner
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

SRC = str(Path(__file__).resolve().parents[1] / "src")
WORKERS_ENV = "HEADRACE_TREE_SITTER_WORKERS"


def _stub(body: str):
    code = (f"import os, sys, time\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n{body}\n"
            f"run_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


# Answers after a short sleep, with its pid; dies for files named die*.js
SLEEPY = ("def parse(path, content):\n"
          "    if os.path.basename(path).startswith('die'):\n        os._exit(3)\n"
          "    time.sleep(float(content or 0))\n"
          "    return {'path': path, 'language': 'javascript', 'functions': [], 'pid': os.getpid()}\n")


@pytest.fixture
def proxy():
    handle = TreeSitterWorker(command=_stub(SLEEPY))
    yield handle
    handle.shutdown()


def _gone(pid: int, within: float = 5.0) -> bool:
    return gone_within(pid, within)  # a zombie counts as gone (tests/_processes.py)


def _concurrently(handle, requests):
    """Run handle.parse(path, content) for each request in its own thread, all released at once; the answers (or
    failures) in request order"""
    barrier = threading.Barrier(len(requests))
    answers = [None] * len(requests)

    def run(index, path, content):
        barrier.wait()
        try:
            answers[index] = handle.parse(path, content)
        except TreeSitterFailure as failure:
            answers[index] = failure

    threads = [threading.Thread(target=run, args=(i, path, content)) for i, (path, content) in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    return answers


def _warm(handle, count):
    """Start count workers (concurrent requests that finish at once) so that later timings leave out the startup"""
    _concurrently(handle, [(f"warm{i}.js", "0.3") for i in range(count)])


# ---------- the size of the pool ----------

@pytest.mark.parametrize("raw, expected", [(None, 4), ("", 4), ("1", 1), ("2", 2), (" 3 ", 3), ("4", 4), ("8", 4),
                                           ("16", 4)])
def test_the_number_of_workers_from_the_environment(monkeypatch, raw, expected):
    monkeypatch.delenv(WORKERS_ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(WORKERS_ENV, raw)
    assert ts_worker.pool_workers(4) == expected


@pytest.mark.parametrize("raw", ["0", "-1", "2.5", "abc", "inf", "nan", "1e3"])
def test_an_invalid_number_of_workers_falls_back_to_the_scan_workers_with_one_warning(monkeypatch, caplog, raw):
    monkeypatch.setenv(WORKERS_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert ts_worker.pool_workers(3) == 3
        assert ts_worker.pool_workers(3) == 3
    warnings = [r.getMessage() for r in caplog.records if WORKERS_ENV in r.getMessage()]
    assert len(warnings) == 1 and repr(raw) in warnings[0]


def test_the_default_is_at_least_one_worker(monkeypatch):
    monkeypatch.delenv(WORKERS_ENV, raising=False)
    assert ts_worker.pool_workers(0) == 1


# ---------- outside a pool: one worker, as before ----------

def test_outside_a_pool_concurrent_requests_share_one_worker(proxy):
    answers = _concurrently(proxy, [(f"a{i}.js", "0.2") for i in range(3)])
    assert len({answer["pid"] for answer in answers}) == 1
    assert proxy.pool_size == 1


# ---------- inside a pool ----------

def test_a_pool_runs_concurrent_requests_on_separate_workers(proxy, monkeypatch):
    monkeypatch.delenv(WORKERS_ENV, raising=False)
    with proxy.pool(4):
        assert proxy.pool_size == 4
        _warm(proxy, 4)
        started = time.monotonic()
        answers = _concurrently(proxy, [(f"a{i}.js", "0.6") for i in range(4)])
        elapsed = time.monotonic() - started
    assert len({answer["pid"] for answer in answers}) == 4
    assert elapsed < 4 * 0.6 * 0.75  # not serialized on one worker


def test_the_variable_caps_the_pool(proxy, monkeypatch):
    monkeypatch.setenv(WORKERS_ENV, "2")
    with proxy.pool(4):
        assert proxy.pool_size == 2
        answers = _concurrently(proxy, [(f"a{i}.js", "0.4") for i in range(4)])
    assert len({answer["pid"] for answer in answers}) == 2


def test_the_variable_does_not_raise_the_pool_above_the_scan_workers(proxy, monkeypatch):
    monkeypatch.setenv(WORKERS_ENV, "8")
    with proxy.pool(4):
        assert proxy.pool_size == 4


def test_one_worker_through_the_variable_is_the_old_behaviour(proxy, monkeypatch):
    monkeypatch.setenv(WORKERS_ENV, "1")
    with proxy.pool(4):
        answers = _concurrently(proxy, [(f"a{i}.js", "0.1") for i in range(3)])
    assert len({answer["pid"] for answer in answers}) == 1


def test_workers_start_on_demand(proxy):
    with proxy.pool(4):
        pids = {proxy.parse(f"a{i}.js", "0")["pid"] for i in range(5)}
    assert len(pids) == 1


def test_the_extra_workers_end_with_the_pool(proxy):
    with proxy.pool(3):
        answers = _concurrently(proxy, [(f"a{i}.js", "0.3") for i in range(3)])
    pids = {answer["pid"] for answer in answers}
    assert len(pids) == 3
    alive = [pid for pid in pids if not _gone(pid, within=2.0)]
    assert alive == [proxy.pid]  # the first worker stays, as outside a pool
    assert proxy.parse("b.js", "0")["pid"] == proxy.pid


def test_shutdown_ends_every_worker_of_a_pool(proxy):
    with proxy.pool(3):
        answers = _concurrently(proxy, [(f"a{i}.js", "0.3") for i in range(3)])
        proxy.shutdown()
        assert all(_gone(answer["pid"]) for answer in answers)
        assert proxy.pid is None


# ---------- shared state ----------

def test_three_failures_anywhere_in_the_pool_disable_it(proxy):
    with proxy.pool(3):
        answers = _concurrently(proxy, [(f"die{i}.js", "0") for i in range(3)])
        assert all(isinstance(a, TreeSitterFailure) and a.reason == ts_worker.WORKER_FAILED for a in answers)
        assert proxy._failures == 3 and proxy._disabled is True
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("a.js", "0")
        assert info.value.reason == ts_worker.WORKER_DISABLED


def test_a_success_anywhere_resets_the_count(proxy):
    with proxy.pool(2):
        for name in ("die1.js", "die2.js"):
            with pytest.raises(TreeSitterFailure):
                proxy.parse(name, "0")
        assert proxy._failures == 2
        proxy.parse("a.js", "0")
        assert proxy._failures == 0 and proxy._disabled is False


def test_a_remembered_failure_applies_to_every_worker(proxy, monkeypatch):
    with proxy.pool(2):
        busy = threading.Thread(target=proxy.parse, args=("slow.js", "1.5"))
        busy.start()
        time.sleep(0.3)  # the first worker is busy with slow.js
        with pytest.raises(TreeSitterFailure) as first:
            proxy.parse("die.js", "x")  # on a second worker, which dies
        assert first.value.counted is True
        monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("no worker should be started"))
        with pytest.raises(TreeSitterFailure) as again:
            proxy.parse("die.js", "x")
        assert again.value.counted is False and again.value.reason == first.value.reason
        assert proxy._failures == 1
        busy.join(30)
    assert proxy._failures == 0  # slow.js parsed: a success anywhere resets the count


def test_a_failure_while_disabled_does_not_extend_the_cooldown(proxy, monkeypatch):
    """A request already under way when the pool is disabled may fail afterwards; it does not restart the cooldown"""
    with proxy.pool(4):
        _warm(proxy, 4)
        answers = _concurrently(proxy, [("die1.js", "0"), ("die2.js", "0"), ("die3.js", "0"), ("die4.js", "0")])
        assert all(isinstance(a, TreeSitterFailure) for a in answers)
        assert proxy._disabled is True and proxy._failures == ts_worker.MAX_CONSECUTIVE_FAILURES


# ---------- the parallel scan opens a pool ----------

def test_a_parallel_scan_opens_a_pool_with_its_scan_workers(tmp_path, monkeypatch):
    monkeypatch.delenv(WORKERS_ENV, raising=False)
    handle = ts_worker.get_worker()
    seen = []

    def scan(path):
        seen.append(handle.pool_size)
        return {"path": path}

    files = [f"f{i}.js" for i in range(6)]
    ParallelScanner(tmp_path, max_workers=3).scan_files(files, scan, {".js"})
    assert seen and set(seen) == {3}
    assert handle.pool_size == 1


def test_a_worker_busy_when_the_pool_is_disabled_ends_with_its_request(proxy):
    with proxy.pool(2):
        answers = []
        busy = threading.Thread(target=lambda: answers.append(proxy.parse("slow.js", "1.5")))
        busy.start()
        time.sleep(0.4)  # the first worker is busy with slow.js
        for name in ("die1.js", "die2.js", "die3.js"):
            with pytest.raises(TreeSitterFailure):
                proxy.parse(name, "0")
        assert proxy._disabled is True
        busy.join(30)
        assert answers and _gone(answers[0]["pid"])
        assert proxy.pid is None
