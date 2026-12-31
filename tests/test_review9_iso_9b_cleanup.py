"""Review round 9 follow-up (9b, parse isolation): extra cases for pipe cleanup (a test gap from SEC-3 in the
previous round).

- the close of a child's pipes (children.close_streams, which the trial parse asks; it was parse_isolation._close_quietly
  before line K8 L1): when a half-written buffer fails to flush because the subprocess has already terminated
  (BrokenPipeError and the like), that failure must not mask the exception being propagated
  (KeyboardInterrupt, "code too complex" and so on), and the remaining pipes are still closed.
"""
from types import SimpleNamespace

import pytest

from headrace import children
from headrace import parse_isolation as iso
from headrace import utils


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def mode(monkeypatch):
    def set_mode(value):
        monkeypatch.setenv(iso.MODE_ENV, value)
    return set_mode


def _too_complex(source):
    with pytest.raises(MemoryError, match="^code too complex") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value



class _StdinThatCannotFlush:
    """Wraps the real stdin pipe: write raises the given exception (interrupted mid-write), and close fails to
    flush with BrokenPipeError (the subprocess has been terminated with unwritten data still in the buffer)"""

    def __init__(self, inner, error):
        self.inner, self.error = inner, error
        self.close_attempts = 0

    def write(self, data):
        raise self.error

    def close(self):
        self.close_attempts += 1
        self.inner.close()
        raise BrokenPipeError(32, "Broken pipe")

    @property
    def closed(self):
        return self.inner.closed


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError], ids=["keyboard-interrupt", "runtime-error"])
def test_flush_failure_does_not_mask_the_propagating_error(mode, monkeypatch, error):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)
    started = []
    real_popen = iso.subprocess.Popen

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        proc.stdin = _StdinThatCannotFlush(proc.stdin, error)
        started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    try:
        with pytest.raises(error):                      # must not turn into BrokenPipeError
            utils.parse_python_ast("x = 1\n", "z.py")
        proc = started[-1]
        assert proc.poll() is not None
        assert proc.stdin.close_attempts >= 1 and proc.stdout.closed      # closing the first pipe fails, the second still closes
    finally:
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            proc.stdin.inner.close()


def test_flush_failure_does_not_mask_too_complex(mode, monkeypatch):
    """stdin fails to close while a timeout raises TooComplex: the caller still sees "code too complex"."""
    mode("all")
    monkeypatch.setenv(iso.TIMEOUT_ENV, "0.3")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)
    started = []
    real_popen = iso.subprocess.Popen

    class _WritesButCannotClose(_StdinThatCannotFlush):
        def write(self, data):
            return len(data)

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        proc.stdin = _WritesButCannotClose(proc.stdin, None)
        started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    try:
        error = _too_complex("x = 1\n")
        assert "seconds" in str(error) and error.transient is True
        assert started[-1].stdout.closed
    finally:
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            proc.stdin.inner.close()


@pytest.mark.parametrize("failure", [BrokenPipeError(32, "Broken pipe"), OSError("flush failed"),
                                     ValueError("I/O operation on closed file")], ids=["broken-pipe", "os-error",
                                                                                       "value-error"])
def test_close_quietly_closes_every_stream(failure):
    closed = []

    class Stream:
        def __init__(self, name, error=None):
            self.name, self.error = name, error

        def close(self):
            closed.append(self.name)
            if self.error is not None:
                raise self.error
    children.close_streams(SimpleNamespace(stdin=Stream("stdin", failure), stdout=Stream("stdout", failure),
                                           stderr=Stream("stderr")))
    assert closed == ["stdin", "stdout", "stderr"]
