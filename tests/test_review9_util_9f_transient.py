"""Round 9, 9f r9/util: the "the parse thread exited unexpectedly" MemoryError carries transient=True.

On 3.10 parsing is handed to a long-lived large-stack thread; when that thread dies unexpectedly,
parse_python_ast raises MemoryError "the parse thread exited unexpectedly" and the next call rebuilds the thread. That verdict depends on
machine state, not on the file itself, but the exception used to lack the transient attribute, so the scan path,
which checks getattr(error, "transient", False) per convention C9-1, wrote it to the persistent cache as a
deterministic verdict: with the file unchanged, the next process still reported the same parse_error, contradicting
the advice "check again".
It now sets error.transient = True before raising. Two scan-path tests check that the scanner handles transient per
C9-1 (no persistent cache writes).
"""
import os
import queue
import threading
import time
from pathlib import Path

import pytest

from headrace import parse_isolation, utils

RACE_ERROR = RuntimeError("release unlocked lock")


@pytest.fixture
def fresh_channel(monkeypatch):
    """Takes the large-stack thread path; each test recreates the parse thread; the liveness-check interval while waiting is shortened"""
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)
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


def _stop_after_handing_out(monkeypatch):
    """On the next channel fetch: hands the real channel to the caller, then makes its thread exit; the caller finds the thread dead only while waiting for the result"""
    real = utils._parse_channel

    def once():
        channel = real()
        monkeypatch.setattr(utils, "_parse_channel", real)
        _stop(channel)
        return channel
    monkeypatch.setattr(utils, "_parse_channel", once)


class _RacingThread:
    """Simulates a just-finished thread on 3.10: once the request is queued, is_alive() starts raising the race exception"""

    def __init__(self):
        self.broken = False

    def is_alive(self):
        if self.broken:
            raise RACE_ERROR
        return True


class _Requests(queue.Queue):
    def __init__(self, thread):
        super().__init__()
        self.thread = thread

    def put(self, item, *args, **kwargs):
        super().put(item, *args, **kwargs)
        self.thread.broken = True


# ---------- parse_python_ast: the exception carries transient=True; the next call rebuilds the thread and works ----------

def test_thread_exit_error_is_transient(fresh_channel, monkeypatch):
    utils.parse_python_ast("x = 1\n", "m.py")
    _stop_after_handing_out(monkeypatch)
    with pytest.raises(MemoryError, match="the parse thread exited unexpectedly") as info:
        _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert info.value.transient is True
    tree = _run_with_deadline(lambda: utils.parse_python_ast("z = 3\n", "m.py"))
    assert tree.body[0].targets[0].id == "z" and utils._parse_state.worker.is_alive()


def test_racing_is_alive_error_is_transient(fresh_channel, monkeypatch):
    """The MemoryError raised when is_alive() throws the race exception while waiting for the result (F2) is likewise a non-deterministic verdict"""
    thread = _RacingThread()
    monkeypatch.setattr(utils, "_parse_state", utils._ParseChannel(_Requests(thread), thread, threading.Event()))
    with pytest.raises(MemoryError, match="the parse thread exited unexpectedly") as info:
        _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert getattr(info.value, "transient", False) is True


# ---------- Scan path: results after a thread exit are not persisted; the next scan rebuilds the thread and works ----------

A_PY = "def fa():\n    return 1\n"
B_PY = "def fb():\n    return 2\n"


def _write_old(path: Path, text: str):
    """Sets the mtime an hour back: files modified too recently are never cached, which would hide the problem"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    old = time.time() - 3600
    os.utime(path, (old, old))


def _project(root: Path) -> Path:
    _write_old(root / "pyproject.toml", "")
    _write_old(root / "pkg" / "a.py", A_PY)
    _write_old(root / "pkg" / "b.py", B_PY)
    return root


def _errors(project_map) -> dict:
    return {f["path"]: f.get("parse_error") for f in project_map["files"]}


class _ParseSpy:
    """Counts how many times each file is actually parsed (wraps the real parse_python_ast)"""

    def __init__(self, monkeypatch):
        self.calls = []
        real = utils.parse_python_ast

        def spy(source, filename="<unknown>"):
            self.calls.append(filename)
            return real(source, filename)
        monkeypatch.setattr(utils, "parse_python_ast", spy)

    def parsed(self, name: str) -> int:
        return sum(1 for f in self.calls if str(f).replace(os.sep, "/").endswith(name))


def test_thread_exit_result_is_not_persisted_incremental(tmp_path, fresh_channel, monkeypatch):
    from headrace.scanning import ProjectScanning
    monkeypatch.setenv(parse_isolation.MODE_ENV, "off")
    root = _project(tmp_path / "proj")
    utils.parse_python_ast("x = 1\n", "m.py")
    _stop_after_handing_out(monkeypatch)
    first = _errors(ProjectScanning(root, "python", gitignore=None).scan(incremental=True))
    failed = sorted(path for path, error in first.items() if error)
    assert failed and all("the parse thread exited unexpectedly" in first[path] for path in failed)
    assert len(failed) < len(first), "after the thread is rebuilt the remaining files parse normally"

    spy = _ParseSpy(monkeypatch)
    scanning = ProjectScanning(root, "python", gitignore=None)       # a new scanner: can rely only on the on-disk incremental cache
    second = scanning.scan(incremental=True)
    for path in first:
        assert spy.parsed(path) == (1 if path in failed else 0), path
    assert all(error is None for error in _errors(second).values())
    assert second["functions"]["fa"]["file"] == "pkg/a.py" and second["functions"]["fb"]["file"] == "pkg/b.py"


def test_thread_exit_result_is_not_persisted_parallel(tmp_path, fresh_channel, monkeypatch):
    from headrace.scanning import ProjectScanning
    monkeypatch.setenv(parse_isolation.MODE_ENV, "off")
    root = _project(tmp_path / "proj")
    utils.parse_python_ast("x = 1\n", "m.py")
    _stop_after_handing_out(monkeypatch)
    first = _errors(ProjectScanning(root, "python", gitignore=None).scan_parallel())
    failed = sorted(path for path, error in first.items() if error)
    assert failed and all("the parse thread exited unexpectedly" in first[path] for path in failed)

    spy = _ParseSpy(monkeypatch)
    scanning = ProjectScanning(root, "python", gitignore=None)
    second = _errors(scanning.scan_parallel())
    for path in first:
        assert spy.parsed(path) == (1 if path in failed else 0), path
    assert all(error is None for error in second.values())
    stats = scanning.get_performance_stats()["parallel"]
    assert (stats["cache_hits"], stats["cache_misses"]) == (len(first) - len(failed), len(failed))
