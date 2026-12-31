"""Review round 9 (parse isolation): the trial-parse subprocess's verdict, cleanup and limits, and the contract
of the "code too complex" exception.

- C9-1: "code too complex" is a subclass of MemoryError with a boolean attribute transient: True when the trial
  parse times out, exceeds its memory limit, is killed by a signal, exits abnormally or yields no verdict (these
  depend on machine load and limit settings and should not be cached long term); False when the pre-screen
  rejects an import name as too long.
- SEC-1: the subprocess's verdict does not rely on the exit code (wait() always returns 0 when the parent inherited
  SIGCHLD=SIG_IGN) but on a marker the subprocess writes to stdout before exiting; a missing marker is always
  treated as "code too complex".
- SEC-3: when writing the source to the subprocess is interrupted (KeyboardInterrupt or any other exception), the
  subprocess must still be terminated and reaped, and all pipes closed.
- R4: sys.executable being None or an empty string (embedded interpreter) is a definitive result: cached as
  unavailable, warned once, falls back to direct parsing, and raises nothing.
- R5: when the parent is killed (and stops polling), the subprocess must end on its own: it sets RLIMIT_CPU at
  startup (the time limit rounded up plus 1 second) and handles SIGXCPU itself (the default action dumps core
  and, on macOS, pops up a crash report), so it exits promptly even while parsing is stuck in C code.
"""
import json
import os
import pickle
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from headrace import children
from headrace import parse_isolation as iso
from headrace import utils

SRC = str(Path(__file__).resolve().parents[1] / "src")


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    """Every case starts from a clean state; the developer's local limit settings do not affect the result"""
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
    with pytest.raises(MemoryError, match="code too complex") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value


# ---------- C9-1: exception type and transient ----------

def test_long_import_rejection_is_definite(mode, monkeypatch):
    """An import name that is too long is a definitive result: transient is False (cached as usual)"""
    mode("suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))
    error = _too_complex("import a" + ".b" * 300 + "\n")
    assert error.transient is False


@pytest.mark.parametrize("script, pattern", [
    ("import time; time.sleep(30)", "seconds"),
    ("import os, signal; os.kill(os.getpid(), signal.SIGKILL)", "signal 9"),
    ("import sys; sys.exit(7)", "exit code 7"),
], ids=["timeout", "killed", "exit-code"])
def test_trial_failures_are_transient(mode, monkeypatch, script, pattern):
    """Trial-parse failures depend on machine load and limit settings: transient is True"""
    mode("all")
    monkeypatch.setenv(iso.TIMEOUT_ENV, "0.3")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", script)
    error = _too_complex("x = 1\n")
    assert pattern in str(error)
    assert error.transient is True


def test_memory_limit_failure_is_transient(mode, monkeypatch):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    monkeypatch.setattr(iso, "_resident_bytes", lambda pid: 1 << 60)
    error = _too_complex("x = 1\n")
    assert "memory" in str(error) and error.transient is True


def test_too_complex_keeps_transient_through_pickle(mode, monkeypatch):
    """Parallel scans and the like may pass the exception across processes: type, message and transient must
    all survive"""
    mode("suspicious")
    error = _too_complex("import a" + ".b" * 300 + "\n")
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is type(error) and isinstance(copy, MemoryError)
    assert str(copy) == str(error) and copy.transient is False


def test_other_memory_errors_have_no_transient_flag():
    """Callers use getattr(error, "transient", False): an ordinary MemoryError is unaffected"""
    assert getattr(MemoryError("x"), "transient", False) is False
    assert issubclass(iso.TooComplex, MemoryError)


# ---------- SEC-1: the verdict comes from a marker the subprocess writes to stdout ----------

@pytest.mark.parametrize("script", [
    "import sys; sys.exit(0)",                                      # exit code 0 but no verdict
    "import os; os._exit(0)",
], ids=["exit-0", "os-exit-0"])
def test_exit_code_zero_without_verdict_is_too_complex(mode, monkeypatch, script):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", script)
    error = _too_complex("x = 1\n")
    assert error.transient is True


def test_verdict_marker_decides_not_the_exit_code(mode, monkeypatch):
    """A marker saying "out of memory" is treated as too complex even with exit code 0; a marker saying success
    parses as usual even with an abnormal exit code"""
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import sys; sys.stdout.write('lag:4'); sys.exit(0)")
    assert "out of memory" in str(_too_complex("x = 1\n"))
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import os, sys; sys.stdout.write('lag:0'); sys.stdout.flush(); os._exit(9)")
    assert utils.parse_python_ast("x = 1\n", "z.py").body


class _UnreadableStdout:
    """Wraps the real stdout pipe: reading the verdict fails"""

    def __init__(self, inner):
        self.inner = inner

    def read(self, *args):
        raise OSError("cannot read")

    def close(self):
        self.inner.close()

    @property
    def closed(self):
        return self.inner.closed


def test_unreadable_verdict_is_too_complex(mode, monkeypatch):
    """A missing marker (including a failed pipe read) is always treated as "code too complex", and the OSError
    is not raised to the caller"""
    mode("all")
    real_popen = iso.subprocess.Popen
    started = []

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        if kwargs.get("stdout") is iso.subprocess.PIPE and "lag:" in str(args[0]):
            proc.stdout = _UnreadableStdout(proc.stdout)
            started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    error = _too_complex("x = 1\n")
    assert error.transient is True
    assert started and started[-1].stdout.closed


_SIGCHLD_IGNORED = textwrap.dedent("""
    import json, signal, sys
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)       # simulate a launcher or host program that left this process inheriting "ignore SIGCHLD"
    from headrace import parse_isolation as iso
    if sys.argv[1]:
        iso.CHILD_SCRIPT = sys.argv[1]
    try:
        iso.trial_parse(sys.argv[2])
    except MemoryError as e:
        print(json.dumps({"raised": str(e), "transient": getattr(e, "transient", None)}))
    else:
        print(json.dumps({"raised": None}))
""")


def _trial_with_sigchld_ignored(tmp_path, child_script, source="x = 1\n"):
    """Set SIGCHLD=SIG_IGN in a separate process, then trial-parse (keeps the pytest process clean)"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = SRC
    done = subprocess.run([sys.executable, "-c", _SIGCHLD_IGNORED, child_script, source], capture_output=True,
                          text=True, env=env, cwd=str(tmp_path), timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.mark.skipif(not hasattr(signal, "SIGCHLD"), reason="Windows has no SIGCHLD")
@pytest.mark.parametrize("script", [
    "import os, signal; os.kill(os.getpid(), signal.SIGKILL)",     # killed by the system (for example, out of memory)
    "import sys; sys.exit(4)",                                      # "out of memory" in the old protocol
    "import sys; sys.exit(7)",
], ids=["sigkill", "exit-4", "exit-7"])
def test_failure_is_seen_when_sigchld_is_ignored(tmp_path, script):
    outcome = _trial_with_sigchld_ignored(tmp_path, script)
    assert outcome["raised"] and "code too complex" in outcome["raised"]
    assert outcome["transient"] is True


@pytest.mark.skipif(not hasattr(signal, "SIGCHLD"), reason="Windows has no SIGCHLD")
@pytest.mark.parametrize("source", ["x = 1\n", "def broken(:\n"], ids=["ok", "syntax-error"])
def test_real_child_still_succeeds_when_sigchld_is_ignored(tmp_path, source):
    """The real subprocess script still gives a verdict under SIG_IGN (syntax errors are left for this process
    to report)"""
    assert _trial_with_sigchld_ignored(tmp_path, "", source) == {"raised": None}


# ---------- SEC-3: interrupted while writing ----------

class _FailingStdin:
    """Wraps the real stdin pipe: write raises the given exception (simulates SIGINT during a large write)"""

    def __init__(self, inner, error):
        self.inner, self.error = inner, error

    def write(self, data):
        raise self.error

    def close(self):
        self.inner.close()

    @property
    def closed(self):
        return self.inner.closed


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError], ids=["keyboard-interrupt", "runtime-error"])
def test_failure_while_writing_kills_the_child(mode, monkeypatch, error):
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)
    started = []
    real_popen = iso.subprocess.Popen

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        proc.stdin = _FailingStdin(proc.stdin, error)
        started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    try:
        with pytest.raises(error):
            utils.parse_python_ast("x = 1\n", "z.py")
        assert started and started[-1].poll() is not None, "the subprocess is still running"
        assert started[-1].stdin.closed and started[-1].stdout.closed
    finally:
        for proc in started:           # before the fix the subprocess was left behind: the test cleans up itself, leaving no orphans
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for stream in (proc.stdin, proc.stdout):
                stream.close()


_SIGINT_WHILE_WRITING = textwrap.dedent("""
    import json, os, signal, sys, threading, warnings
    warnings.simplefilter("error", ResourceWarning)
    # This process may have inherited "ignore SIGINT" or a signal mask (e.g. the tests were started in the
    # background): then the SIGINT below has no effect, the write blocks until the subprocess starts reading, the
    # trial parse reports "gave no result", and "write interrupted" goes untested. Restore the default handler and
    # unblock first
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGINT])
    from headrace import parse_isolation as iso
    # The subprocess sleeps 3 seconds before reading its input: the parent's 8 MB write is sure to block on the
    # pipe, and SIGINT is sent to this process at that point
    iso.CHILD_SCRIPT = "import sys, time; time.sleep(3); sys.stdin.buffer.read()"
    started = []
    real_popen = iso.subprocess.Popen
    def popen(*args, **kwargs):
        started.append(real_popen(*args, **kwargs))
        return started[-1]
    iso.subprocess.Popen = popen
    iso._child_check = True
    threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGINT)).start()
    try:
        iso.trial_parse("x = 1\\n" * (1400 * 1024))
        result = {"interrupted": False}
    except KeyboardInterrupt:
        result = {"interrupted": True}
    proc = started[-1]
    result.update(alive=proc.poll() is None, stdin_closed=proc.stdin.closed, stdout_closed=proc.stdout.closed)
    if proc.poll() is None:
        proc.kill()
        proc.wait()
    print(json.dumps(result))
""")


# The SIGINT state the separate process inherits at startup: a command started in the background with & from a
# non-interactive shell (and the pytest it starts, and the processes pytest starts) all inherit "ignore SIGINT";
# a signal mask may be inherited too. Set it up in the launcher, then exec into the real script (exec keeps the
# ignore setting and the mask)
_INHERITED_SIGINT = {
    "default": "",
    "ignored": "signal.signal(signal.SIGINT, signal.SIG_IGN)",
    "blocked": "signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGINT])",
}
_LAUNCHER = "import os, signal, sys\n{setup}\nos.execv(sys.executable, [sys.executable, '-c', sys.argv[1]])\n"


@pytest.mark.skipif(sys.platform == "win32", reason="interrupts a blocked write with SIGINT")
@pytest.mark.parametrize("inherited", list(_INHERITED_SIGINT))
def test_sigint_while_writing_a_large_source_reaps_the_child(tmp_path, inherited):
    """A real large write interrupted by SIGINT (done in a separate process so pytest is unaffected): the subprocess
    is reaped, the pipes are closed, and no ResourceWarning is raised. This holds however the test process was
    started ("write interrupted" must be tested even when ignoring or blocking SIGINT was inherited)"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = SRC
    launcher = _LAUNCHER.format(setup=_INHERITED_SIGINT[inherited])
    done = subprocess.run([sys.executable, "-c", launcher, _SIGINT_WHILE_WRITING], capture_output=True, text=True,
                          env=env, cwd=str(tmp_path), timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == {
        "interrupted": True, "alive": False, "stdin_closed": True, "stdout_closed": True}


# ---------- R4: sys.executable is None or empty ----------

@pytest.mark.parametrize("value", [None, ""], ids=["none", "empty"])
def test_missing_executable_falls_back_once(mode, monkeypatch, caplog, value):
    import logging
    mode("all")
    monkeypatch.setattr(sys, "executable", value)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert utils.parse_python_ast("x = 1\n", "z.py").body
        assert iso._child_check is False                     # definitive result: cached
        monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not try to start a subprocess again"))
        assert utils.parse_python_ast("y = 2\n", "z.py").body
    warnings = [r.getMessage() for r in caplog.records if "parsing directly" in r.getMessage()]
    assert len(warnings) == 1, warnings


def test_missing_executable_does_not_break_checks_of_large_files(monkeypatch, tmp_path):
    """At the default level, source over 1 MB is trial-parsed: with an empty interpreter path the check runs as
    usual and does not raise TypeError"""
    from headrace.core import CoreChecker
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(sys, "executable", None)
    source = "x = 1\n" * (iso.ISOLATE_ABOVE_CHARS // 6 + 1)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/big.py", source, {"files": []})
    assert not [v for v in result.violations if v.type == "parse_error"]


# ---------- R5: the subprocess's own CPU time limit ----------

# An infinite loop that stays in C code and never returns to bytecode (like a very long ast.parse, Python-level
# signal handlers never get a chance to run)
_BUSY_IN_C = "import collections, itertools\ncollections.deque(itertools.repeat(None), maxlen=0)\n"
_needs_resource = pytest.mark.skipif(sys.platform == "win32", reason="Windows has no resource module; only the parent's time limit applies")


def _ended_by_cpu_limit(returncode):
    """Ended by the CPU limit: with SIGXCPU handled, the process exits with its number, or (on Linux, if handling
    fails) it is SIGKILLed at the hard limit; it must never be SIGXCPU's default action (core dump, crash report
    on macOS)"""
    return returncode in (signal.SIGXCPU, -signal.SIGKILL) and returncode != -signal.SIGXCPU


@_needs_resource
def test_child_ends_itself_when_nobody_polls(tmp_path):
    """Start the limits part of the subprocess script plus a C-level infinite loop directly, with the parent only
    waiting and never polling: a 0.1-second time limit gives a 2-second CPU limit"""
    import time
    start = time.monotonic()
    proc = subprocess.Popen([sys.executable, "-I", "-c", iso._CHILD_LIMITS + _BUSY_IN_C,
                             str(iso.isolation_memory_limit_bytes()), "0.1"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            cwd=str(tmp_path))
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        pytest.fail("the subprocess did not end on its own (terminated by the test after 30 seconds)")
    assert time.monotonic() - start < 20
    assert _ended_by_cpu_limit(proc.returncode), proc.returncode


@_needs_resource
def test_trial_passes_its_timeout_to_the_child(mode, monkeypatch):
    """Started via trial_parse: the parent's time limit is passed to the subprocess. With the parent's timing and
    memory polling both disabled, the subprocess still ends on its own, and the result is treated as
    "code too complex" (transient)"""
    import threading
    import time
    from types import SimpleNamespace
    mode("all")
    monkeypatch.setenv(iso.TIMEOUT_ENV, "0.1")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", iso._CHILD_LIMITS + _BUSY_IN_C)
    monkeypatch.setattr(iso, "time", SimpleNamespace(monotonic=lambda: 0.0))      # the parent never times out
    monkeypatch.setattr(children, "time", SimpleNamespace(monotonic=lambda: 0.0, sleep=time.sleep))  # nor its wait
    monkeypatch.setattr(iso, "_resident_bytes", lambda pid: None)                 # and ignores memory
    started = []
    real_popen = iso.subprocess.Popen

    def popen(*args, **kwargs):
        started.append(real_popen(*args, **kwargs))
        return started[-1]
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    watchdog = threading.Timer(30, lambda: [p.kill() for p in started])           # before the fix the subprocess never ended on its own
    watchdog.start()
    begin = time.monotonic()
    try:
        error = _too_complex("x = 1\n")
    finally:
        watchdog.cancel()
    assert time.monotonic() - begin < 20, "the subprocess did not end on its own"
    assert error.transient is True
    assert _ended_by_cpu_limit(started[-1].returncode), started[-1].returncode
