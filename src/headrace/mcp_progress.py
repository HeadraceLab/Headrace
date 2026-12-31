"""Progress notifications of the MCP server (design A8 of 2026-11-13, rulings 12-16). A tools/call whose params
carry _meta.progressToken gets notifications/progress lines while the project is scanned for it, so a client that
resets its timeout on progress (the specification allows it) can wait out a long first scan, and, for check_project,
the check of the files after it."""
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, Optional, Union

# The first notification comes no earlier than this after the scan starts, and the next ones at least this far apart
PROGRESS_INTERVAL_SECONDS = 1.0
# The protocol version whose progress notification has no message (the message came with 2025-03-26)
_WITHOUT_MESSAGE = "2024-11-05"


def progress_token(params: Dict) -> Optional[Union[str, int]]:
    """The progress token of a request's params: a string or an integer that is not a boolean; None for anything else
    (ignored, not an error)"""
    meta = params.get("_meta")
    token = meta.get("progressToken") if isinstance(meta, dict) else None
    if isinstance(token, str) or (isinstance(token, int) and not isinstance(token, bool)):
        return token
    return None


class ProgressReporter:
    """The scan's progress callback for one call: called with (files parsed, files to parse), it writes a notification
    through emit when PROGRESS_INTERVAL_SECONDS have passed since the scan started or since the last one, and the
    count went up; after close it writes nothing. checked, called with (files checked, files to check) while a tool
    checks the files (check_project, the lead's ruling P6 of 2026-11-29), goes on with the same counter: the files
    the scan parsed and those checked, of the files to parse and to check"""

    def __init__(self, token: Union[str, int], emit: Callable[[Dict], None], with_message: bool,
                 clock: Callable[[], float] = time.monotonic):
        self._token = token
        self._emit = emit
        self._with_message = with_message
        self._clock = clock
        self._lock = threading.Lock()
        self._closed = False
        self._mark: Optional[float] = None
        self._last = 0
        self._parsing = 0  # the files the scan of this call had to parse

    def __call__(self, parsed: int, total: int) -> None:
        with self._lock:
            self._parsing = max(self._parsing, total)
            self._report(parsed, total, f"Scanning the project: {parsed} of {total} files parsed")

    def checked(self, done: int, total: int) -> None:
        with self._lock:
            self._report(self._parsing + done, self._parsing + total,
                         f"Checking the project: {done} of {total} files checked")

    def _report(self, progress: int, total: int, message: str) -> None:
        if self._closed:
            return
        now = self._clock()
        if self._mark is None:
            self._mark = now
        if progress <= self._last or now - self._mark < PROGRESS_INTERVAL_SECONDS:
            return
        self._mark, self._last = now, progress
        params: Dict[str, Any] = {"progressToken": self._token, "progress": progress, "total": total}
        if self._with_message:
            params["message"] = message
        self._emit({"jsonrpc": "2.0", "method": "notifications/progress", "params": params})

    def close(self) -> None:
        with self._lock:
            self._closed = True


@contextmanager
def progress_reported(params: Dict, scanning: Any, emit: Callable[[Dict], None],
                      version: Optional[str]) -> Iterator[None]:
    """For the duration of a call: with a progress token, the scan of scanning (a ProjectScanning) reports to a
    ProgressReporter, closed before the call's response is written; without one, nothing changes"""
    token = progress_token(params)
    if token is None or scanning is None:
        yield
        return
    reporter = ProgressReporter(token, emit, version != _WITHOUT_MESSAGE)
    scanning.progress = reporter
    try:
        yield
    finally:
        reporter.close()
        scanning.progress = None
