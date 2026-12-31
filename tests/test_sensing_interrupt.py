"""Ruling F19 of 2026-11-15: with HEADRACE_AUTO_SENSING=1 every tool call ends by starting a background sensing thread,
after the call's answer is written. An interrupt (SIGINT) that Python's handler raises while the main thread creates,
starts or releases that thread is deferred: a recording handler stands in, the handler of before is put back, and
the recorded interrupt is handed to it once, outside Thread.start. An Exception of the start is logged, not answered:
one id gets one answer.

Every test runs the scheduler in a CHILD Python process; the signals are raised there (signal.raise_signal), never in
the pytest process. The races themselves are not reproduced: the stand-in thread classes below set their end states
on purpose (an interrupt inside start, an interrupt while the thread object is released)."""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")

# The child: argv[1] is a JSON plan. It replaces the thread class the scheduler uses by a stand-in, sends a tools/call
# (and, when the plan says so, a ping) through handle_request with HEADRACE_AUTO_SENSING=1, and prints one JSON line:
# the ids answered, how handle_request ended, the SIGINT handler in force afterwards and the events in order
_CHILD = r'''
import _thread, io, json, os, signal, sys, threading
os.environ["HEADRACE_AUTO_SENSING"] = "1"
from headrace import mcp_input, mcp_server

plan = json.loads(sys.argv[1])
events = []
_Real = threading.Thread


def caller_handler(signum, frame):
    events.append(["handler", signum, type(frame).__name__])


def name(handler):
    return {id(signal.default_int_handler): "python's handler", id(caller_handler): "the caller's handler",
            id(signal.SIG_IGN): "SIG_IGN", id(signal.SIG_DFL): "SIG_DFL", id(None): "None"}.get(id(handler),
                                                                                         "another handler")


class StandIn(_Real):
    def __init__(self, *args, **kwargs):
        if plan.get("fail_init"):
            raise RuntimeError(plan["fail_init"])
        super().__init__(*args, **kwargs)

    def start(self):
        events.append(["in start", name(signal.getsignal(signal.SIGINT))])
        interrupted = False
        for _ in range(plan.get("signals", 0)):
            if plan.get("convert"):
                try:
                    signal.raise_signal(signal.SIGINT)
                except KeyboardInterrupt:
                    interrupted = True
            else:
                signal.raise_signal(signal.SIGINT)
        if plan.get("fail"):
            raise {"RuntimeError": RuntimeError, "OSError": OSError}[plan.get("fail_type", "RuntimeError")](
                plan["fail"])
        super().start()
        if plan.get("join"):
            self.join()  # finished: the scheduler's reference is now the last one
        events.append(["start returned"])
        if interrupted:
            # The end state of the race, set on purpose: what CPython's Thread.start makes of a KeyboardInterrupt
            # raised while it waits for the new thread
            raise RuntimeError("release unlocked lock")

    def __del__(self):
        events.append(["released"])
        if plan.get("signal_at_release"):
            signal.raise_signal(signal.SIGINT)  # CPython swallows what is raised here


class Tool:
    def get_schema(self):
        return {"inputSchema": {"type": "object"}}

    def execute(self, guard, args):
        return {"ok": True}


threading.Thread = StandIn
signal.signal(signal.SIGINT, {"own": signal.default_int_handler, "caller": caller_handler, "ignore": signal.SIG_IGN,
                              "default": signal.SIG_DFL, "none": signal.default_int_handler}[plan["handler"]])
if plan["handler"] == "none":
    # CPython reads None for a SIGINT handler that was installed outside Python before it started; a child started
    # by exec cannot have one (exec resets handlers), so the read is stood in
    _getsignal = signal.getsignal
    signal.getsignal = lambda signum: None if signum == signal.SIGINT else _getsignal(signum)
before = signal.getsignal(signal.SIGINT)
switches = []  # every change of SIGINT's handler from here on
_set = signal.signal


def usr1_handler(signum, frame):
    raise RuntimeError("the caller's SIGUSR1 handler")


def switch(signum, handler):
    if signum == signal.SIGINT:
        switches.append(name(handler))
        if plan.get("usr1_at_put_back") and handler is before:
            # Another signal whose Python handler raises becomes due just as SIGINT's handler is put back:
            # signal.signal runs the handlers that are due before it switches
            _thread.interrupt_main(signal.SIGUSR1)
    return _set(signum, handler)


if plan.get("usr1_at_put_back"):
    _set(signal.SIGUSR1, usr1_handler)
signal.signal = switch
log_handlers = []  # the SIGINT handler in force while the line of a failed start is logged
_write_log = mcp_server.write_log


def write_log(msg, *args, **kwargs):
    if "could not start" in msg:
        log_handlers.append(name(signal.getsignal(signal.SIGINT)))
    return _write_log(msg, *args, **kwargs)


mcp_server.write_log = write_log
out = io.StringIO()
mcp_server.real_stdout = out
outcome = []
context = []


def block():
    with mcp_input.interrupt_deferred():
        signal.raise_signal(signal.SIGINT)
        raise ValueError("the block's exception")


def run():
    try:
        if plan.get("helper"):
            block()
            outcome.append("returned")
            return
        mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                   "params": {"name": "tool", "arguments": {}}}, object(), {"tool": Tool()})
        if plan.get("ping"):
            mcp_server.handle_request({"jsonrpc": "2.0", "id": 3, "method": "ping"}, object(), {})
        outcome.append("returned")
    except BaseException as e:
        outcome.append(type(e).__name__)
        events.append(["outcome", type(e).__name__])
        context.append(type(e.__context__).__name__)


if plan.get("other_thread"):
    worker = _Real(target=run)
    worker.start()
    worker.join()
else:
    run()
later = "nothing"
if plan.get("later_sigint"):
    try:
        signal.raise_signal(signal.SIGINT)
    except KeyboardInterrupt:
        later = "KeyboardInterrupt"
answers = [json.loads(line) for line in out.getvalue().splitlines()]
print(json.dumps({"ids": [a["id"] for a in answers], "errors": [a["error"] for a in answers if "error" in a],
                  "outcome": outcome[0], "handler_after": name(signal.getsignal(signal.SIGINT)),
                  "handler_back": signal.getsignal(signal.SIGINT) is before, "events": events,
                  "switches": switches, "context": context, "log_handlers": log_handlers, "later": later}))
'''


def _run(**plan):
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = str(SRC)
    proc = subprocess.run([sys.executable, "-c", _CHILD, json.dumps(plan)], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=60)
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 0, err[-3000:]
    return json.loads(proc.stdout.decode("utf-8").splitlines()[-1]), err


# -- 1. The interrupt during the start ------------------------------------------------------------------------------
def test_an_interrupt_during_the_start_set_on_purpose_as_the_race_ends_is_a_keyboardinterrupt_with_one_answer():
    """The stand-in's start raises SIGINT, turns the KeyboardInterrupt into "release unlocked lock" as CPython's
    Thread.start does when the race ends this way, and starts the real thread. On main: a second answer for id 2
    (-32603) and no KeyboardInterrupt, so the server stays. The KeyboardInterrupt comes after the release"""
    result, err = _run(handler="own", signals=1, convert=True, join=True)
    assert result["ids"] == [2], result
    assert result["events"][-2:] == [["released"], ["outcome", "KeyboardInterrupt"]], result
    assert result["errors"] == [], result
    assert result["outcome"] == "KeyboardInterrupt", result
    assert result["handler_after"] == "python's handler" and result["handler_back"], result


# -- 2. The interrupt during the release ----------------------------------------------------------------------------
def test_an_interrupt_while_the_finished_thread_object_is_released_is_a_keyboardinterrupt_after_the_release():
    """The thread has finished when start returns; the stand-in raises SIGINT when the scheduler drops its last
    reference. On main the KeyboardInterrupt is raised inside __del__, where CPython swallows it"""
    result, err = _run(handler="own", join=True, signal_at_release=True)
    assert result["events"][-2:] == [["released"], ["outcome", "KeyboardInterrupt"]], result
    assert result["outcome"] == "KeyboardInterrupt", (result, err[-3000:])
    assert "Exception ignored" not in err, err[-3000:]
    assert result["ids"] == [2] and result["handler_back"], result


# -- 3. What is kept ------------------------------------------------------------------------------------------------
# Only the signal number is recorded; the handler gets the frame current at the delivery (the lead's amendment to
# point 1): a recorded frame would be the stand-in's start, which holds the thread object past the deferral
def test_a_handler_chosen_by_the_caller_is_called_once_with_the_signal_number_after_the_release():
    result, err = _run(handler="caller", signals=1, join=True)
    assert result["events"] == [["in start", "another handler"], ["start returned"], ["released"],
                                ["handler", signal.SIGINT, "frame"]], result
    assert result["outcome"] == "returned" and result["ids"] == [2], result
    assert result["handler_after"] == "the caller's handler" and result["handler_back"], result


def test_several_interrupts_during_the_start_give_one_call():
    result, err = _run(handler="caller", signals=3, join=True)
    assert result["events"][1:] == [["start returned"], ["released"], ["handler", signal.SIGINT, "frame"]], result


@pytest.mark.parametrize("handler, shown", [("ignore", "SIG_IGN"), ("default", "SIG_DFL"), ("none", "None")])
def test_with_sig_ign_sig_dfl_or_none_in_force_nothing_is_switched(handler, shown):
    """None: a SIGINT handler installed outside Python reads as None"""
    result, err = _run(handler=handler, join=True)
    assert result["events"][0] == ["in start", shown], result
    assert result["switches"] == [], result
    assert result["handler_after"] == shown and result["ids"] == [2] and result["outcome"] == "returned", result


def test_from_a_thread_that_is_not_the_main_thread_nothing_is_switched():
    result, err = _run(handler="own", other_thread=True, join=True)
    assert result["events"][0] == ["in start", "python's handler"], result  # the start was reached
    assert result["ids"] == [2] and result["outcome"] == "returned" and result["handler_back"], result


def test_the_handler_is_put_back_when_the_start_raises():
    result, err = _run(handler="caller", fail="can't start new thread")
    assert result["handler_after"] == "the caller's handler" and result["handler_back"], result


def test_when_the_start_raises_the_thread_object_is_released_inside_the_deferral():
    """The stand-in's start raises and its release raises SIGINT: a KeyboardInterrupt after the release and the log
    line, one answer. At fdc528d8 the release came at the function's return, where CPython swallowed it"""
    result, err = _run(handler="own", fail="can't start new thread", signal_at_release=True)
    assert result["events"][-2:] == [["released"], ["outcome", "KeyboardInterrupt"]], (result, err[-3000:])
    assert "Exception ignored" not in err, err[-3000:]
    assert result["ids"] == [2] and result["errors"] == [] and result["handler_back"], result
    assert "Background sensing could not start: RuntimeError: can't start new thread" in err, err[-3000:]


def test_an_interrupt_recorded_wins_over_an_exception_of_the_start():
    result, err = _run(handler="own", signals=1, fail="can't start new thread")
    assert result["outcome"] == "KeyboardInterrupt", result
    assert result["ids"] == [2] and result["handler_back"], result


def test_an_interrupt_recorded_wins_over_an_exception_of_the_block_of_the_helper():
    """The block raises SIGINT, then ValueError: the KeyboardInterrupt comes out, with the ValueError as its context"""
    result, err = _run(handler="own", helper=True)
    assert result["outcome"] == "KeyboardInterrupt" and result["context"] == ["ValueError"], result
    assert result["handler_back"], result


# -- W1 of the review: another signal's raising Python handler is due as SIGINT's handler is put back --------------
def test_when_another_signal_s_handler_raises_at_the_put_back_a_later_sigint_still_reaches_the_handler_of_before():
    """signal.signal runs the due handler of SIGUSR1 (which raises) before it switches, so the put-back fails and the
    stand-in stays in force: it hands every interrupt to the handler of before from then on. At 6232e552 the later
    SIGINT was recorded and never read"""
    result, err = _run(handler="own", join=True, usr1_at_put_back=True, later_sigint=True)
    assert result["later"] == "KeyboardInterrupt", (result, err[-3000:])


def test_when_another_signal_s_handler_raises_at_the_put_back_the_recorded_interrupt_is_delivered():
    """At 6232e552 the RuntimeError of the put-back left the recorded interrupt undelivered (and handle_request answered
    id 2 again)"""
    result, err = _run(handler="own", signals=1, join=True, usr1_at_put_back=True)
    assert result["outcome"] == "KeyboardInterrupt" and result["context"] == ["RuntimeError"], (result, err[-3000:])
    assert result["ids"] == [2], result


# -- 4. One id, one answer ------------------------------------------------------------------------------------------
def test_a_start_that_fails_is_logged_and_not_answered_and_the_next_request_is_answered():
    """On main handle_request answers id 2 a second time (-32603)"""
    result, err = _run(handler="own", fail="can't start new thread", ping=True)
    assert result["ids"] == [2, 3] and result["errors"] == [], result
    assert result["outcome"] == "returned", result
    line = next((line for line in err.splitlines() if "can't start new thread" in line), "")
    assert "sensing" in line, err[-3000:]


def test_a_creation_of_the_thread_that_raises_is_logged_and_not_answered_and_the_next_request_is_answered():
    result, err = _run(handler="own", fail_init="can't create the thread", ping=True)
    assert result["ids"] == [2, 3] and result["errors"] == [] and result["outcome"] == "returned", (result, err)
    assert "Background sensing could not start: RuntimeError: can't create the thread" in err, err[-3000:]


def test_a_start_that_raises_an_exception_other_than_runtimeerror_is_logged_and_not_answered():
    result, err = _run(handler="own", fail="no thread for you", fail_type="OSError", ping=True)
    assert result["ids"] == [2, 3] and result["errors"] == [] and result["outcome"] == "returned", (result, err)
    assert "Background sensing could not start: OSError: no thread for you" in err, err[-3000:]


# -- L4 of the review: the line of a failed start is logged after the deferral ---------------------------------------
@pytest.mark.parametrize("handler, shown", [("own", "python's handler"), ("caller", "the caller's handler")])
def test_the_line_of_a_failed_start_is_logged_under_the_handler_of_before(handler, shown):
    result, err = _run(handler=handler, fail="can't start new thread")
    assert result["log_handlers"] == [shown], result
