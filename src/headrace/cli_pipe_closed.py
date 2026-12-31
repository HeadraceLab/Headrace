"""
CLI pipe closed - telling that the reader of a command's standard output has closed it early, apart from any other
broken pipe, and quieting the stream so that nothing more is written to it

Its reason to change is the platform's, not the command line's: how a closed reader shows on a descriptor (poll's
POLLERR on Linux, POLLHUP on macOS, no poll on Windows) and how a stream left by its reader is kept from being written
again at exit. main() runs each command inside a StdoutWatch: a BrokenPipeError that leaves it while standard output's
reader is gone is held there (the stream quieted, closed_early set) and the command ends quietly with exit status 141;
any other broken pipe (to a child, say) goes on to main's internal error. The process's signal handling is not
changed: SIGPIPE stays ignored as Python sets it, and the handling is by the exception.
"""

import os
import select
import sys


class _Watched:
    """Standard output, recording that a write or a flush of it met a broken pipe (where poll cannot ask). What is
    written to its binary buffer directly is not seen"""

    def __init__(self, stream) -> None:
        self.stream = stream
        self.broke = False

    def write(self, text: str) -> int:
        try:
            return self.stream.write(text)
        except BrokenPipeError:
            self.broke = True
            raise

    def flush(self) -> None:
        try:
            self.stream.flush()
        except BrokenPipeError:
            self.broke = True
            raise

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


class StdoutWatch:
    """Holds a BrokenPipeError that ends a command when it is standard output's reader gone (closed_early). With
    poll the descriptor is asked once the error is met: its reader is gone when poll reports POLLERR or POLLHUP for it
    at once (a descriptor whose reader is there, a stream without a descriptor, are not). Without poll (Windows)
    standard output is watched while the command runs, and the reader is taken as gone when a write or a flush of it
    met the broken pipe"""

    def __init__(self) -> None:
        self._watched = None
        self.closed_early = False

    def __enter__(self) -> "StdoutWatch":
        if not hasattr(select, "poll") and sys.stdout is not None:  # no standard output (>&-): nothing to watch
            self._watched = sys.stdout = _Watched(sys.stdout)
        return self

    def __exit__(self, kind, error, trace) -> bool:
        if self._watched is not None and sys.stdout is self._watched:
            sys.stdout = self._watched.stream
        if kind is None or not issubclass(kind, BrokenPipeError) or not self.reader_gone():
            return False
        quiet_stdout()
        self.closed_early = True
        return True

    def reader_gone(self) -> bool:
        if self._watched is not None:
            return self._watched.broke
        try:
            descriptor = sys.stdout.fileno()
            poller = select.poll()
        except (AttributeError, OSError, ValueError):  # io.UnsupportedOperation is both an OSError and a ValueError
            return False
        poller.register(descriptor, select.POLLOUT)
        return any(events & (select.POLLERR | select.POLLHUP) for _, events in poller.poll(0))


def flush_stdout() -> None:
    """What is still buffered for standard output is written now, so that a reader that left is met inside the
    handling and not at exit; nothing when there is no standard output (None, as Python sets it when the descriptor
    was closed before the start), and a stream without flush is left as it is"""
    flush = getattr(sys.stdout, "flush", None)
    if flush is not None:
        flush()


def quiet_stdout() -> None:
    """Standard output points at the null device, so that what is still buffered for the reader that left is not
    written again at exit (Python's "Exception ignored ... BrokenPipeError"): the way Python's documentation gives.
    A standard output without a descriptor (None, a capture, a wrapper without fileno) has nothing to point"""
    try:
        descriptor = sys.stdout.fileno()
    except (AttributeError, OSError, ValueError):  # io.UnsupportedOperation is both an OSError and a ValueError
        return
    null = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, descriptor)
    finally:
        os.close(null)
