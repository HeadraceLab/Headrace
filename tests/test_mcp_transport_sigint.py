"""The handlers of SIGINT and SIGTERM in the MCP transport's own process (F17's repair and its amendment, and the
in-process tests of process 1 of rulings F20 and F20b): while the main thread reads stdin SIGINT has its default action,
blocked while the disposition is switched; Python's handler is back while a line is handled. Split out of
tests/test_mcp_transport.py, which keeps the tests that run the server as a process."""
import _signal
import _thread
import io
import itertools
import os
import signal
import threading
from types import SimpleNamespace

import pytest

from headrace import mcp_input

# -- F17, the repair (ruling of 2026-11-14, option 1b): on POSIX, while the MAIN thread waits in a read of stdin, -----
# SIGINT has its default action (it ends the process at once, by the signal), and Python's handler is back as soon as
# the read returns, so an interrupt while a message is handled is a KeyboardInterrupt as before. Only Python's own
# handler is replaced, and only in the main thread

class _Watched(io.BytesIO):
    """A stand-in for stdin that notes, at every readline, the handler of SIGINT in force"""

    def __init__(self, data, seen):
        super().__init__(data)
        self.seen = seen

    def readline(self, size=-1):
        self.seen.append(signal.getsignal(signal.SIGINT))
        return super().readline(size)


# The real functions, whatever a test puts in their place
_SET_HANDLER = signal.signal
_SIGMASK = getattr(signal, "pthread_sigmask", None)


def _blocked():
    """Whether SIGINT is in the calling thread's set of blocked signals"""
    return signal.SIGINT in _SIGMASK(signal.SIG_BLOCK, [])


@pytest.fixture
def sigint():
    """Set this process's SIGINT handler for a test (pytest's main thread); the one of before is put back, and so
    is the thread's set of blocked signals"""
    assert threading.current_thread() is threading.main_thread()
    if _SIGMASK is not None and _blocked():
        pytest.skip("SIGINT is blocked in this process")
    before = signal.getsignal(signal.SIGINT)
    mask = _SIGMASK(signal.SIG_BLOCK, []) if _SIGMASK is not None else None
    yield lambda handler: _SET_HANDLER(signal.SIGINT, handler)
    if before is not None:
        _SET_HANDLER(signal.SIGINT, before)
    if mask is not None:
        _SIGMASK(signal.SIG_SETMASK, mask)


def _read_and_handle(data, limit=1000):
    """Run the main loop of a session without roots over data: the handlers of SIGINT seen at each read and while
    each line was handled"""
    reads, handled = [], []
    mcp_input.read_and_handle(_Watched(data, reads), limit, lambda parsed: handled.append(
        signal.getsignal(signal.SIGINT)), SimpleNamespace(enabled=False), None)
    return reads, handled


_OWN = signal.default_int_handler
# One short line, one line over the limit of 10 bytes (read in five chunks, the second readline call), one short line
_THREE_LINES = b"one\n" + b"x" * 50 + b"\ntwo\n"


@pytest.mark.skipif(os.name != "posix", reason="the switch is made on POSIX only")
def test_sigint_has_its_default_action_while_the_main_thread_reads_and_python_s_handler_while_a_line_is_handled(sigint):
    sigint(_OWN)
    reads, handled = _read_and_handle(_THREE_LINES, limit=10)
    assert reads == [signal.SIG_DFL] * 8  # one, five chunks of the long line, two, the end of input
    assert handled == [_OWN] * 3
    assert signal.getsignal(signal.SIGINT) is _OWN


@pytest.mark.parametrize("chosen", [signal.SIG_IGN, lambda signum, frame: None],
                         ids=["SIG_IGN", "a handler of the caller"])
def test_a_sigint_handler_chosen_by_the_caller_is_kept_while_the_main_thread_reads(sigint, chosen):
    sigint(chosen)
    reads, handled = _read_and_handle(_THREE_LINES, limit=10)
    assert reads == [chosen] * 8 and handled == [chosen] * 3
    assert signal.getsignal(signal.SIGINT) is chosen


def test_a_read_in_a_thread_that_is_not_the_main_thread_switches_nothing(sigint):
    sigint(_OWN)
    reads, lines = [], []
    thread = threading.Thread(target=lambda: lines.extend(mcp_input.read_lines(_Watched(_THREE_LINES, reads), 10)))
    thread.start()
    thread.join(30)
    assert lines == [b"one\n", None, b"two\n"]
    assert reads == [_OWN] * 8
    assert signal.getsignal(signal.SIGINT) is _OWN


@pytest.mark.skipif(os.name != "posix", reason="the switch is made on POSIX only")
@pytest.mark.parametrize("good_reads", [0, 1], ids=["the read of a line", "the read of the rest of a long line"])
def test_python_s_sigint_handler_is_back_when_a_read_raises(sigint, good_reads):
    sigint(_OWN)
    reads = []

    class Broken(_Watched):
        def readline(self, size=-1):
            if len(reads) == good_reads:
                reads.append(signal.getsignal(signal.SIGINT))
                raise OSError("broken pipe")
            return super().readline(size)

    with pytest.raises(OSError, match="broken pipe"):
        list(mcp_input.read_lines(Broken(b"x" * 50 + b"\n", reads), 10))
    assert reads == [signal.SIG_DFL] * (good_reads + 1)
    assert signal.getsignal(signal.SIGINT) is _OWN


def test_where_the_platform_is_not_posix_nothing_is_switched(sigint, monkeypatch):
    monkeypatch.setattr(mcp_input, "_POSIX", False)
    sigint(_OWN)
    reads, handled = _read_and_handle(_THREE_LINES, limit=10)
    assert reads == [_OWN] * 8 and handled == [_OWN] * 3


# The kernel gives process 1 of a PID namespace (a container whose command is the server, without an init) no signal
# whose action is the default one, so there Python's handler stays while the main thread reads, as before F17
# (review W1). Where the roots pump would give SIGINT the default action, process 1 gets a handler that ends the
# process at once with status 130 and without Python-level cleanup (ruling F20 of 2026-11-15)
class _Exited(BaseException):
    pass


def test_as_process_1_the_main_thread_reads_under_python_s_handler_and_the_roots_pump_ends_at_once(sigint,
                                                                                                  monkeypatch):
    monkeypatch.setattr(mcp_input.os, "getpid", lambda: 1)
    sigint(_OWN)
    reads, handled = _read_and_handle(_THREE_LINES, limit=10)
    assert reads == [_OWN] * 8 and handled == [_OWN] * 3
    with mcp_input._interrupt_ends_at_once():
        handler = signal.getsignal(signal.SIGINT)
    assert signal.getsignal(signal.SIGINT) is _OWN
    assert callable(handler) and handler is not _OWN
    statuses = []

    def exit_now(status):
        statuses.append(status)
        raise _Exited()
    monkeypatch.setattr(mcp_input.os, "_exit", exit_now)
    with pytest.raises(_Exited):
        handler(signal.SIGINT, None)
    assert statuses == [130]


@pytest.fixture
def sigterm():
    """SIGTERM's handler of this process is put back after the test"""
    before = signal.getsignal(signal.SIGTERM)
    yield
    _SET_HANDLER(signal.SIGTERM, before)


def _term_handlers(data=b"one\ntwo\n"):
    """The handlers of SIGTERM in force while each line of a session without roots is handled"""
    handled = []
    mcp_input.read_and_handle(io.BytesIO(data), 1000, lambda parsed: handled.append(signal.getsignal(signal.SIGTERM)),
                              SimpleNamespace(enabled=False), None)
    return handled


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_as_process_1_sigterm_ends_the_process_at_once_with_status_143_for_the_time_of_a_session(sigterm,
                                                                                                monkeypatch):
    monkeypatch.setattr(mcp_input.os, "getpid", lambda: 1)
    _SET_HANDLER(signal.SIGTERM, signal.SIG_DFL)
    handled = _term_handlers()
    assert len(handled) == 2 and handled[0] is handled[1] and callable(handled[0])
    assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
    statuses = []

    def exit_now(status):
        statuses.append(status)
        raise _Exited()
    monkeypatch.setattr(mcp_input.os, "_exit", exit_now)
    with pytest.raises(_Exited):
        handled[0](signal.SIGTERM, None)
    assert statuses == [143]


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_not_as_process_1_or_with_a_handler_of_the_caller_sigterm_is_left_alone(sigterm, monkeypatch):
    _SET_HANDLER(signal.SIGTERM, signal.SIG_DFL)
    monkeypatch.setattr(mcp_input.os, "getpid", lambda: 2)
    assert _term_handlers() == [signal.SIG_DFL] * 2
    monkeypatch.setattr(mcp_input.os, "getpid", lambda: 1)
    chosen = lambda signum, frame: None  # noqa: E731
    _SET_HANDLER(signal.SIGTERM, chosen)
    assert _term_handlers() == [chosen] * 2


def test_not_as_process_1_the_roots_pump_gives_sigint_its_default_action(sigint, monkeypatch):
    monkeypatch.setattr(mcp_input.os, "getpid", lambda: 2)
    sigint(_OWN)
    with mcp_input._interrupt_ends_at_once():
        assert signal.getsignal(signal.SIGINT) is signal.SIG_DFL
    assert signal.getsignal(signal.SIGINT) is _OWN


# -- F17, the amendment (2026-11-14): SIGINT is blocked in the main thread while the disposition is switched to the --
# default one, and unblocked right after. signal.signal looks for a recorded interrupt first and changes the
# disposition after; an interrupt that Python's handler records in between is dropped at the next check ("Signal 2
# ignored due to race condition") and the server stays. Blocked, it waits in the kernel and takes the default action
# at the unblock. The stand-ins below take the place of signal.signal and signal.pthread_sigmask as headrace.mcp_input
# calls them, note what they see, and do the real thing

_masks = pytest.mark.skipif(os.name != "posix" or _SIGMASK is None, reason="POSIX signal masks")


class _Noted(io.BytesIO):
    """A stand-in for stdin that calls note at every readline"""

    def __init__(self, data, note):
        super().__init__(data)
        self.note = note

    def readline(self, size=-1):
        self.note()
        return super().readline(size)


def _note_the_switches(monkeypatch, events):
    """Put into events, in order: "block" or "unblock" for a change of the blocked set (by what it leaves), and
    "default action" or "python's handler" for a change of SIGINT's handler; a block of no signal (it reads the set
    and changes nothing) is not noted"""
    def set_handler(signum, handler):
        assert signum == signal.SIGINT
        events.append("default action" if handler is signal.SIG_DFL else "python's handler")
        return _SET_HANDLER(signum, handler)

    def sigmask(how, mask):
        result = _SIGMASK(how, mask)
        if not (how == signal.SIG_BLOCK and not list(mask)):
            events.append("block" if _blocked() else "unblock")
        return result

    monkeypatch.setattr(signal, "signal", set_handler)
    monkeypatch.setattr(signal, "pthread_sigmask", sigmask)


@_masks
def test_sigint_is_blocked_while_the_disposition_is_switched_to_the_default_one_and_at_no_other_time(sigint,
                                                                                                    monkeypatch):
    sigint(_OWN)
    switches, at_reads, at_handling = [], [], []

    def set_handler(signum, handler):
        switches.append((handler, _blocked()))
        return _SET_HANDLER(signum, handler)

    monkeypatch.setattr(signal, "signal", set_handler)
    mcp_input.read_and_handle(_Noted(_THREE_LINES, lambda: at_reads.append(_blocked())), 10,
                              lambda parsed: at_handling.append(_blocked()), SimpleNamespace(enabled=False), None)
    assert switches == [(signal.SIG_DFL, True), (_OWN, False)] * 8  # the way back needs no block
    assert at_reads == [False] * 8 and at_handling == [False] * 3 and not _blocked()


@_masks
def test_sigint_is_not_left_blocked_when_the_switch_raises(sigint, monkeypatch):
    sigint(_OWN)
    seen = []

    def failing(signum, handler):
        seen.append((handler, _blocked()))
        if handler is signal.SIG_DFL:
            raise OSError("no switch")
        return _SET_HANDLER(signum, handler)

    monkeypatch.setattr(signal, "signal", failing)
    with pytest.raises(OSError, match="no switch"):
        list(mcp_input.read_lines(io.BytesIO(b"one\n"), 10))
    # the failed switch was made under the block; the way back (the switch is inside the try) restores the handler
    assert seen == [(signal.SIG_DFL, True), (_OWN, False)] and not _blocked()
    assert signal.getsignal(signal.SIGINT) is _OWN


@_masks
def test_an_interrupt_recorded_just_before_the_block_is_a_keyboardinterrupt_and_leaves_sigint_unblocked(sigint,
                                                                                                       monkeypatch):
    sigint(_OWN)
    events, when_raised = [], []
    _note_the_switches(monkeypatch, events)
    noting = signal.pthread_sigmask

    def interrupted(how, mask):
        if how == signal.SIG_BLOCK and signal.SIGINT in mask:
            try:
                # One sweep of C calls, with no bytecode in between at which Python would act on the interrupt: SIGINT
                # is recorded the way the C handler records it, then the real block is taken, and its own look for
                # recorded signals raises the KeyboardInterrupt AFTER it has blocked
                list(itertools.chain(map(_thread.interrupt_main, [signal.SIGINT]),
                                     map(_signal.pthread_sigmask, [how], [mask])))
            finally:
                when_raised.append(_blocked())
        return noting(how, mask)

    monkeypatch.setattr(signal, "pthread_sigmask", interrupted)
    with pytest.raises(KeyboardInterrupt):
        list(mcp_input.read_lines(io.BytesIO(b"one\n"), 10))
    assert when_raised == [True]  # the device works: the interrupt was raised by the block, with SIGINT blocked
    assert not _blocked()
    assert "default action" not in events and signal.getsignal(signal.SIGINT) is _OWN


@_masks
def test_a_block_of_sigint_set_by_the_caller_is_kept_when_the_block_call_raises(sigint, monkeypatch):
    sigint(_OWN)
    _SIGMASK(signal.SIG_BLOCK, [signal.SIGINT])
    raised = []
    real = signal.pthread_sigmask

    def interrupted(how, mask):
        if how == signal.SIG_BLOCK and signal.SIGINT in mask:
            raised.append(None)
            # an interrupt recorded by hand just before the block (the caller's own SIGINT is blocked): the same sweep
            # of C calls as above, so the block call itself raises the KeyboardInterrupt
            list(itertools.chain(map(_thread.interrupt_main, [signal.SIGINT]),
                                 map(_signal.pthread_sigmask, [how], [mask])))
        return real(how, mask)

    monkeypatch.setattr(signal, "pthread_sigmask", interrupted)
    with pytest.raises(KeyboardInterrupt):
        list(mcp_input.read_lines(io.BytesIO(b"one\n"), 10))
    assert raised == [None]  # the device works: the block call raised
    assert _blocked()
    assert signal.getsignal(signal.SIGINT) is _OWN


@_masks
@pytest.mark.parametrize("through", ["the main thread's read", "the switch of the roots pump"])
def test_the_switch_blocks_sigint_takes_the_default_action_and_unblocks_in_that_order(sigint, monkeypatch, through):
    sigint(_OWN)
    events = []
    _note_the_switches(monkeypatch, events)
    if through == "the main thread's read":
        assert list(mcp_input.read_lines(_Noted(b"one\n", lambda: events.append("read")), 10)) == [b"one\n"]
        # the line, then the end of input
        assert events == ["block", "default action", "unblock", "read", "python's handler"] * 2
    else:
        with mcp_input._interrupt_ends_at_once():
            events.append((signal.getsignal(signal.SIGINT), _blocked()))
        assert events == ["block", "default action", "unblock", (signal.SIG_DFL, False), "python's handler"]
    assert not _blocked()


@_masks
@pytest.mark.parametrize("through", ["the main thread's read", "the switch of the roots pump"])
def test_python_s_handler_is_back_when_an_exception_is_raised_right_after_the_switch(sigint, monkeypatch, through):
    sigint(_OWN)
    real = signal.pthread_sigmask

    def raising_at_the_unblock(how, mask):
        result = real(how, mask)
        if how == signal.SIG_UNBLOCK:
            # the handler of another signal, chosen by the caller, that raises when the unblock delivers its signal
            raise RuntimeError("the caller's handler of another signal")
        return result

    monkeypatch.setattr(signal, "pthread_sigmask", raising_at_the_unblock)
    with pytest.raises(RuntimeError, match="another signal"):
        if through == "the main thread's read":
            list(mcp_input.read_lines(io.BytesIO(b"one\n"), 10))
        else:
            with mcp_input._interrupt_ends_at_once():
                pass
    assert signal.getsignal(signal.SIGINT) is _OWN and not _blocked()


@pytest.mark.skipif(os.name != "posix", reason="the switch is made on POSIX only")
def test_where_signal_masks_do_not_exist_the_switch_is_made_without_a_block(sigint, monkeypatch):
    monkeypatch.delattr(signal, "pthread_sigmask", raising=False)
    sigint(_OWN)
    reads, handled = _read_and_handle(_THREE_LINES, limit=10)
    assert reads == [signal.SIG_DFL] * 8 and handled == [_OWN] * 3
    assert signal.getsignal(signal.SIGINT) is _OWN


@_masks
def test_a_block_of_sigint_set_by_the_caller_is_kept(sigint):
    sigint(_OWN)
    _SIGMASK(signal.SIG_BLOCK, [signal.SIGINT])
    at_reads, at_handling = [], []
    mcp_input.read_and_handle(_Noted(_THREE_LINES, lambda: at_reads.append(_blocked())), 10,
                              lambda parsed: at_handling.append(_blocked()), SimpleNamespace(enabled=False), None)
    assert at_reads == [True] * 8 and at_handling == [True] * 3 and _blocked()


def _blocked_set():
    """The calling thread's set of blocked signals, of SIGINT and SIGUSR1"""
    return {signum for signum in _SIGMASK(signal.SIG_BLOCK, []) if signum in (signal.SIGINT, signal.SIGUSR1)}


@_masks
@pytest.mark.parametrize("caller_blocks", [{"SIGUSR1"}, {"SIGINT", "SIGUSR1"}],
                         ids=["another signal", "SIGINT and another signal"])
def test_the_signals_the_caller_has_blocked_stay_blocked_and_no_other_is_left_blocked(sigint, monkeypatch,
                                                                                     caller_blocks):
    sigint(_OWN)
    blocked = {getattr(signal, name) for name in caller_blocks}
    _SIGMASK(signal.SIG_BLOCK, blocked)
    after_switches, at_reads, at_handling = [], [], []

    def set_handler(signum, handler):
        result = _SET_HANDLER(signum, handler)
        if handler is signal.SIG_DFL:
            after_switches.append(None)
        return result

    monkeypatch.setattr(signal, "signal", set_handler)
    mcp_input.read_and_handle(_Noted(_THREE_LINES, lambda: at_reads.append(_blocked_set())), 10,
                              lambda parsed: at_handling.append(_blocked_set()), SimpleNamespace(enabled=False), None)
    assert len(after_switches) == 8  # the switch is made at every read
    assert at_reads == [blocked] * 8 and at_handling == [blocked] * 3 and _blocked_set() == blocked
