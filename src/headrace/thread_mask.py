"""Threads that start no process are born with SIGINT blocked (ruling F21 of 2026-11-15). With a second thread that
does not block SIGINT, the kernel may hand an interrupt to that thread while the main thread changes SIGINT's
disposition, and CPython then drops it ("Signal 2 ignored due to race condition"). A thread started here never
receives SIGINT, so the interrupt reaches a thread that handles it. Not for a thread that starts child processes:
they would inherit the block and survive SIGINT."""
import signal
import threading
from typing import Set


def start_with_sigint_blocked(thread: threading.Thread) -> None:
    """Start thread with SIGINT blocked for it: SIGINT is blocked in the creating thread around thread.start() (the new
    thread inherits the mask) and the creator's mask is restored afterwards, also when the start fails; an interrupt
    that arrives during the start waits in the kernel and is delivered to the creator at the restore. A block of
    SIGINT the creator had is kept: the set of before is read before the try (a block of no signal returns it and
    changes nothing), and the block is taken inside the try, since pthread_sigmask raises the KeyboardInterrupt of an
    interrupt recorded just before it after it has blocked. Where signal masks do not exist (Windows) the thread is
    started as it is."""
    if not hasattr(signal, "pthread_sigmask"):
        thread.start()
        return
    blocked_before: Set[int] = signal.pthread_sigmask(signal.SIG_BLOCK, ())
    try:
        signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGINT,))
        thread.start()
    finally:
        if signal.SIGINT not in blocked_before:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGINT,))
