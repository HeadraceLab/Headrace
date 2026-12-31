"""
Log - the headrace logger

Kept apart from utils and depending on nothing else in Headrace but visible (which depends on nothing), so that any
module can log without an import cycle.
"""

import logging
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Iterator, List, Optional

from .visible import visible, visible_lines

# The attribute of a record with a part whose line breaks are Headrace's own (write_log(..., own_lines=<part>)): the
# reason of the parse warnings, a YAML error that shows the offending line of the file and a caret
OWN_LINES = "headrace_own_lines"


def own_lines_split(message: str, part) -> tuple:
    """(before, part, after) of message around the last occurrence of part, the text whose line breaks are Headrace's
    own; (message, "", "") when the record names none or message does not hold it"""
    at = message.rfind(part) if isinstance(part, str) and part else -1
    if at < 0:
        return message, "", ""
    return message[:at], part, message[at + len(part):]


def _shown_message(message: str, part) -> str:
    """message through visible; the part with Headrace's own line breaks keeps them, written by visible_lines (each line
    on its own, a YAML error's caret under its character), so a name around it (a path with a line break) cannot add a
    line"""
    before, own, after = own_lines_split(message, part)
    return visible(before) + visible_lines(own) * bool(own) + visible(after)


class _VisibleFormatter(logging.Formatter):
    """Write the message of every record through visible (_shown_message), so that a name taken from the project
    shows a control character as a visible escape and a warning stays on its lines. record.msg stays as it is"""

    def formatMessage(self, record):
        raw = record.message
        record.message = _shown_message(raw, getattr(record, OWN_LINES, None))
        try:
            return super().formatMessage(record)
        finally:
            record.message = raw


class _CurrentStderrHandler(logging.StreamHandler):
    """Use the current sys.stderr on every log write (as the standard library's logging.lastResort does): after the
    caller or a test framework replaces or closes the original sys.stderr, warnings still go to the current standard
    error instead of to the closed old stream, which would print "Logging error"."""

    def __init__(self):
        super().__init__(sys.stderr)

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, value):
        pass

    def handleError(self, record):
        """Drop the record when the current sys.stderr is broken (None, closed, or without write): logging's default
        handling would write a traceback to the same broken stream, and the exception would propagate to the caller
        that logged. When standard error is intact (e.g. formatting a log message with arguments failed), defer to the
        default handling, which prints "--- Logging error ---" and a traceback as usual; if that write fails too, the
        error still does not propagate to the caller."""
        if not _stream_usable(sys.stderr):
            return
        try:
            super().handleError(record)
        except Exception:
            pass


def _stream_usable(stream) -> bool:
    """The stream is writable: not None, not closed, and has a callable write"""
    if stream is None:
        return False
    try:
        return not getattr(stream, "closed", False) and callable(getattr(stream, "write", None))
    except Exception:
        return False


def get_logger(name: str = "headrace") -> logging.Logger:
    """Get the logger
    
    Args:
        name: logger name
        
    Returns:
        Logger instance
    """
    logger = logging.getLogger(name)
    
    # If there is no handler, add a console handler
    if not logger.handlers:
        handler = _CurrentStderrHandler()
        formatter = _VisibleFormatter(
            "[%(name)s] %(levelname)s: %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    
    return logger


class Held:
    """What is said while a read of the rules is held (held): the log lines and the notes recorded with them, in the
    order they were said, and the places reserved for words a later step gives (reserve), so that what the rules'
    loader says comes out in the order of the rules' sections whatever step words it (the lead's ruling 7 after the
    fourth look at design A)"""

    def __init__(self):
        self.items: List[object] = []

    def reserve(self) -> List[Callable[[], None]]:
        """A place in the order, filled later with the calls that say its words (none: it says nothing)"""
        place: List[Callable[[], None]] = []
        self.items.append(place)
        return place

    def flush(self) -> None:
        for item in self.items:
            for call in (item if isinstance(item, list) else [item]):
                call()
        self.items = []


_HELD: ContextVar[Optional[Held]] = ContextVar("headrace_log_held", default=None)


@contextmanager
def held() -> Iterator[Held]:
    """Within the block, what write_log and say_or_hold are given is held in order and said at its end (also when the
    block raises); a block inside one already held adds to it"""
    outer = _HELD.get()
    if outer is not None:
        yield outer
        return
    queue = Held()
    token = _HELD.set(queue)
    try:
        yield queue
    finally:
        _HELD.reset(token)
        queue.flush()


def say_or_hold(call: Callable[[], None]) -> None:
    """call now, or in its order at the end of the held block that is under way"""
    queue = _HELD.get()
    if queue is None:
        call()
    else:
        queue.items.append(call)


def reserved_place() -> Optional[List[Callable[[], None]]]:
    """A place reserved in the held block under way (Held.reserve); None outside one"""
    queue = _HELD.get()
    return None if queue is None else queue.reserve()


def write_log(msg: str, level: str = "info", own_lines: str = ""):
    """Write a log message (compatible with the old interface); within a held block (held), at its end, in order
    
    Args:
        msg: log message
        level: log level (debug, info, warning, error)
        own_lines: the part of msg whose line breaks are Headrace's own (OWN_LINES)
    """
    if _HELD.get() is not None:
        say_or_hold(lambda: write_log(msg, level, own_lines))
        return
    logger = get_logger()
    
    level_map = {
        "debug": logger.debug,
        "info": logger.info,
        "warning": logger.warning,
        "error": logger.error,
    }
    
    log_func = level_map.get(level.lower(), logger.info)
    log_func(msg, extra={OWN_LINES: own_lines} if own_lines else None)


class Said(str):
    """The words of a warning with what its producer knows beside them, for whoever reads them as data: the level of
    the verdict rules check gives a loader warning (error unless its producer says warning: work order K11, field F1),
    and what config_not_read reads of a wrong value (design K1, line A1). A wrapper that rewrites the words keeps it
    (carried_from); a reader that takes the words as text sees the text"""
    level = "error"


def said_as(words: str, level: str = "error") -> Said:
    """words with the level of their verdict (Said)"""
    made = Said(words)
    made.level = level
    return made


def carried_from(before, words: str) -> str:
    """words, rewritten by a wrapper from before, with what before carried (Said); a plain str stays plain"""
    if not isinstance(before, Said):
        return words
    made = Said(words)
    made.__dict__.update(before.__dict__)
    return made


def verdict_level(words) -> str:
    """The level of the verdict of words (Said), error by default"""
    return getattr(words, "level", "error")
