"""Round 9 r9/util: handleError of the log handler (F7).

_CurrentStderrHandler.handleError used to discard everything: with an intact stderr, formatting errors with
arguments (wrong argument count, a message object whose __str__ raises) were silently swallowed too, while logging
by default prints "--- Logging error ---" and a traceback.
Now it discards only when the current sys.stderr is broken (None, closed, or without write); when stderr is intact
it defers to logging's default handling.
"""
import io
import logging
import sys

import pytest

from headrace.utils import get_logger, write_log


@pytest.fixture
def handler(monkeypatch):
    """The handler get_logger installs on this package's logger. Log records go straight to it, bypassing pytest's own
    handlers (they fail the test outright on formatting errors)"""
    logger = logging.getLogger("headrace")
    saved = list(logger.handlers)
    for item in saved:
        logger.removeHandler(item)
    monkeypatch.setattr(logging, "raiseExceptions", True)
    installed = get_logger().handlers[0]
    yield installed
    for item in list(logger.handlers):
        logger.removeHandler(item)
    for item in saved:
        logger.addHandler(item)


def _record(msg, *args):
    return logging.LogRecord("headrace.ext", logging.WARNING, __file__, 1, msg, args, None)


class _BadStr:
    def __str__(self):
        raise RuntimeError("message object cannot be converted to a string")


@pytest.mark.parametrize("record", [lambda: _record("%s %s", 1), lambda: _record(_BadStr())],
                         ids=["missing-argument", "bad-str"])
def test_format_error_is_reported_when_stderr_is_intact(handler, monkeypatch, record):
    """F7: with an intact stderr, formatting errors still print Logging error and a traceback instead of being silently swallowed"""
    buffer = io.StringIO()
    monkeypatch.setattr(sys, "stderr", buffer)
    handler.handle(record())
    text = buffer.getvalue()
    assert "--- Logging error ---" in text, text
    assert "Traceback" in text, text


def _broken(kind):
    if kind == "none":
        return None
    if kind == "closed":
        stream = io.StringIO()
        stream.close()
        return stream
    return object()


@pytest.mark.parametrize("kind", ["none", "closed", "no-write"])
def test_broken_stderr_still_does_not_raise(handler, monkeypatch, kind):
    """Control for F7: when the current sys.stderr is broken, records are still discarded and no exception reaches the logging caller"""
    monkeypatch.setattr(sys, "stderr", _broken(kind))
    handler.handle(_record("broken stderr"))
    handler.handle(_record("%s %s", 1))


def test_stderr_that_fails_while_reporting_does_not_raise(handler, monkeypatch):
    """F7: a stderr that looks intact but fails on write: the default handling cannot write the traceback either, and the exception still must not reach the caller"""
    class Failing(io.StringIO):
        def write(self, text):
            raise ValueError("cannot write")
    monkeypatch.setattr(sys, "stderr", Failing())
    handler.handle(_record("warning that cannot be written"))
    handler.handle(_record("%s %s", 1))


def test_write_log_reaches_an_intact_stderr(handler, monkeypatch):
    """Control: an ordinary warning is written to the current stderr as usual"""
    buffer = io.StringIO()
    monkeypatch.setattr(sys, "stderr", buffer)
    write_log("intact stderr", "warning")
    assert "intact stderr" in buffer.getvalue()
