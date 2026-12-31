"""Ruling R8-1 of the follow-up round (2026-11-13): the reader thread of ruling A8.7 exists only where it is needed,
when HEADRACE_PROJECT is unset and the client declared the roots capability. With HEADRACE_PROJECT set, or with a client
that declared no roots, the main thread reads stdin itself, as before the roots feature: the transport is the one
of before, signals included."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from headrace import utils

SRC = Path(__file__).resolve().parent.parent / "src"
_PARSE_THREAD = utils._NEEDS_BIG_STACK

# Runs the real server (main()) with a stdin that records, at every read, the reading thread and the threads alive,
# and with threading.Thread.start recording every thread started; the record is written to argv[1] at the end
_DRIVER = r"""
import json, sys, threading
from headrace import mcp_server

record = {"reads": [], "started": []}
_start = threading.Thread.start

def start(self):
    record["started"].append(self.name)
    return _start(self)

threading.Thread.start = start


class Recorder:
    def __init__(self, raw):
        self.raw = raw

    def readline(self, size=-1):
        record["reads"].append({"reader": threading.current_thread().name,
                                "alive": sorted(t.name for t in threading.enumerate())})
        return self.raw.readline(size)


class Stdin:
    buffer = Recorder(sys.stdin.buffer)


sys.stdin = Stdin()
try:
    mcp_server.main()
finally:
    with open(sys.argv[1], "w", encoding="utf-8") as out:
        json.dump(record, out)
"""


def _session(project):
    """A scripted session: a client that declares roots, the notifications that would make a roots server ask, a fake
    roots answer, the tool list, calls with and without a progress token, a batch, a line that does not parse"""
    def call(id_, name, arguments=None, meta=None):
        params = {"name": name, "arguments": arguments or {}}
        if meta:
            params["_meta"] = meta
        return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": params}

    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {"roots": {"listChanged": True}}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "method": "notifications/roots/list_changed"},
        {"jsonrpc": "2.0", "id": "headrace-roots-1", "result": {"roots": [{"uri": project.as_uri()}]}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        call(3, "enforcement_status"),
        call(4, "scan_project", meta={"progressToken": "t"}),
        call(5, "check_file", {"file_path": "app.py"}),
        call(6, "pre_flight_check", {"file_path": "new.py", "code": "def f():\n    return 2\n"}),
        call(7, "safe_write", {"file_path": "new.py", "content": "def f():\n    return 2\n"}),
        [{"jsonrpc": "2.0", "id": 8, "method": "ping"}, call(9, "enforcement_status")],
    ]
    return "\n".join(json.dumps(m) for m in messages) + "\nnot json\n"


@pytest.mark.parametrize("case", ["headrace_project_set", "no_roots_declared"])
def test_without_a_roots_session_the_main_thread_reads_and_no_other_thread_is_alive(tmp_path, case):
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_") or k == "HEADRACE_PRIVATE_TERMS"}
    env.update(PYTHONPATH=str(SRC), HEADRACE_KEY_DIR=str(tmp_path / "keys"))
    session = _session(project)
    if case == "headrace_project_set":
        env["HEADRACE_PROJECT"] = str(project)
    else:
        session = session.replace('"capabilities": {"roots": {"listChanged": true}}', '"capabilities": {}')
    record_file = tmp_path / "record.json"
    proc = subprocess.run([sys.executable, "-c", _DRIVER, str(record_file)], cwd=str(project), env=env,
                          input=session, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    answered = [json.loads(line) for line in proc.stdout.splitlines()]
    assert all("method" not in message or message["method"] == "notifications/progress" for message in answered)
    assert len(answered) == 9  # initialize, tools/list, five calls, the batch, the parse error
    record = json.loads(record_file.read_text(encoding="utf-8"))
    assert len(record["reads"]) >= 12
    assert all(read["reader"] == "MainThread" for read in record["reads"]), record
    # Python 3.10 parses Python files in a thread with a big stack, with or without the roots feature (utils)
    others = {"headrace-parse"} if _PARSE_THREAD else set()
    assert all(set(read["alive"]) - others == {"MainThread"} for read in record["reads"]), record
    # safe_write asks git through the one runner of children, whose two readers of git's output live within the call
    assert set(record["started"]) <= others | {"headrace-child-reader"}, record


# -- R8-1(b): a signal ends a roots session at once and cleanly ------------------------------------------------------
# Runs main() with enforcement_status made slow: it writes the marker file argv[1] when it starts, then sleeps
_SLOW_DRIVER = r"""
import sys, time
from headrace import mcp_server
from headrace.tools.enforcement_tools import EnforcementStatusTool


def slow(self, guard, args):
    open(sys.argv[1], "w").close()
    time.sleep(60)


EnforcementStatusTool.execute = slow
mcp_server.main()
"""
_FATAL = "Fatal Python error"


def _default_sigint():
    """In the server process before it runs (T3-3 of 2026-11-13): SIGINT's disposition back to the default. pytest
    started in the background of a non-interactive shell has SIGINT ignored, the ignore is inherited, and Python
    leaves an inherited ignore in place, so the server would never see the signal these tests send"""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class _Server:
    def __init__(self, tmp_path, roots, sensing=False, wrap=()):
        self.project = tmp_path / "project"
        self.project.mkdir()
        (self.project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
        self.marker = tmp_path / "in-a-call"
        env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
        env.update(PYTHONPATH=str(SRC), HEADRACE_KEY_DIR=str(tmp_path / "keys"))
        if not roots:
            env["HEADRACE_PROJECT"] = str(self.project)
        if sensing:
            env["HEADRACE_AUTO_SENSING"] = "1"
        self.proc = subprocess.Popen([*wrap, sys.executable, "-c", _SLOW_DRIVER, str(self.marker)], cwd=str(self.project),
                                     env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     preexec_fn=_default_sigint if sys.platform != "win32" else None)
        capabilities = {"roots": {"listChanged": True}} if roots else {}
        self.send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": capabilities}})
        assert self.recv()["id"] == 1
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.request = self.recv() if roots else None

    def send(self, message):
        self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def recv(self):
        return json.loads(self.proc.stdout.readline())

    def answer_roots(self):
        self.send({"jsonrpc": "2.0", "id": self.request["id"],
                   "result": {"roots": [{"uri": self.project.as_uri()}]}})
        self.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert self.recv()["id"] == 2

    def slow_call(self):
        self.send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                   "params": {"name": "enforcement_status", "arguments": {}}})

    def signal(self, signum):
        """Send signum; the exit status, the seconds until the end, and stderr"""
        started = time.monotonic()
        self.proc.send_signal(signum)
        try:
            status = self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            status = "did not end within 20 s"
        seconds = time.monotonic() - started
        self.proc.stdin.close()
        self.proc.stdout.close()
        err = self.proc.stderr.read().decode("utf-8", "replace")
        self.proc.stderr.close()
        return status, seconds, err


def _reach(server, state):
    if state == "waiting for the roots answer":
        assert server.request is not None and server.request["method"] == "roots/list"
        server.slow_call()  # held: the roots answer is outstanding
        time.sleep(0.3)
        assert not server.marker.exists()
        return
    if server.request is not None:
        server.answer_roots()
    if state == "inside a call":
        server.slow_call()
        deadline = time.monotonic() + 30
        while not server.marker.exists():
            assert time.monotonic() < deadline, "the call did not start"
            time.sleep(0.02)
        time.sleep(0.1)


_SIGNALS = [signal.SIGINT, signal.SIGTERM] if sys.platform != "win32" else []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
@pytest.mark.parametrize("signum", _SIGNALS, ids=lambda s: s.name)
@pytest.mark.parametrize("state", ["idle", "inside a call", "waiting for the roots answer"])
def test_a_signal_ends_a_roots_session_at_once_and_cleanly(tmp_path, state, signum):
    server = _Server(tmp_path, roots=True)
    _reach(server, state)
    status, seconds, err = server.signal(signum)
    assert _FATAL not in err, err[-3000:]
    assert status == -signum, err[-3000:]
    assert seconds < 1.0


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
@pytest.mark.parametrize("signum", _SIGNALS, ids=lambda s: s.name)
@pytest.mark.parametrize("state", ["idle", "inside a call"])
def test_a_signal_ends_a_session_with_headrace_project_set_as_before(tmp_path, state, signum):
    server = _Server(tmp_path, roots=False)
    _reach(server, state)
    status, seconds, err = server.signal(signum)
    assert _FATAL not in err, err[-3000:]
    assert status == -signum, err[-3000:]
    assert seconds < 1.0


# F19 (2026-11-15): with HEADRACE_AUTO_SENSING=1 every call ends by starting the background sensing thread, under a
# deferral of SIGINT; after a call that started it, the server still ends on SIGINT inside the next call and while idle
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
@pytest.mark.parametrize("state", ["idle", "inside a call"])
def test_with_auto_sensing_on_sigint_ends_a_session_after_a_call_as_before(tmp_path, state):
    server = _Server(tmp_path, roots=False, sensing=True)
    server.send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "check_file", "arguments": {"file_path": "app.py"}}})
    answer = server.recv()
    assert answer["id"] == 2 and "result" in answer, answer
    time.sleep(0.3)  # the sensing thread of that call has come and gone
    _reach(server, state)
    status, seconds, err = server.signal(signal.SIGINT)
    assert _FATAL not in err, err[-3000:]
    assert status == -signal.SIGINT, err[-3000:]
    assert seconds < 1.0


# -- F17: the end state of the race, set on purpose by a helper thread ----------------------------------------------
# On main the idle-SIGINT case above failed about one run in twenty on Linux: the signal arrived after Python last
# checked for signals and before the main thread entered read(); the C handler recorded it, the read() that followed
# was not interrupted, and Python acted on it only when a line or the end of input arrived. This driver does not
# reproduce the race itself; it sets its end state on purpose: once the file argv[2] exists, a helper thread waits
# until the main thread is blocked in read() of the descriptor the protocol is read from (the driver takes it from the
# stream mcp_server.protocol_input made, and names no number: since line R-C of the repair that stream is a private
# duplicate of descriptor 0), then records SIGINT the way the C handler does (_thread.interrupt_main)
# when Python's own handler is installed, or sends a real SIGINT when another disposition is in place. So it pins that
# the idle read does not run under Python's handler; the stretch of the switch itself is pinned by the in-process
# tests below and measured in containers
_READ_SYSCALL = {"x86_64": 0, "aarch64": 63, "arm64": 63}.get(os.uname().machine if hasattr(os, "uname") else "")
_INTERRUPT_DRIVER = _SLOW_DRIVER.replace("mcp_server.main()", r"""
import _thread, os, signal, threading

protocol = []  # the stream the server reads the protocol from, once the server has made it
made = mcp_server.protocol_input
mcp_server.protocol_input = lambda: protocol.append(made()) or protocol[-1]


def reading(tid):
    if not protocol:
        return False
    try:
        with open(f"/proc/self/task/{tid}/syscall") as f:
            fields = f.read().split()
        return len(fields) > 1 and fields[0] == sys.argv[3] and int(fields[1], 16) == protocol[0].fileno()
    except (OSError, ValueError):
        return False


def interrupt_when_reading():
    tid = threading.main_thread().native_id
    while not os.path.exists(sys.argv[2]):
        time.sleep(0.01)
    while not reading(tid):
        time.sleep(0.01)
    time.sleep(0.2)
    if not reading(tid):
        return
    open(sys.argv[2] + ".sent", "w").close()
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
        _thread.interrupt_main()
    else:
        os.kill(os.getpid(), signal.SIGINT)


threading.Thread(target=interrupt_when_reading, daemon=True).start()
mcp_server.main()
""")


@pytest.mark.skipif(not sys.platform.startswith("linux") or _READ_SYSCALL is None,
                    reason="reads /proc/<pid>/task/<tid>/syscall")
def test_the_end_state_of_the_race_set_by_a_helper_thread_ends_an_idle_session_with_headrace_project_set(
        tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    go = tmp_path / "go"
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env.update(PYTHONPATH=str(SRC), HEADRACE_KEY_DIR=str(tmp_path / "keys"), HEADRACE_PROJECT=str(project))
    proc = subprocess.Popen([sys.executable, "-c", _INTERRUPT_DRIVER, str(tmp_path / "in-a-call"), str(go),
                             str(_READ_SYSCALL)], cwd=str(project), env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=_default_sigint)
    try:
        for message in ({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2025-06-18", "capabilities": {}}},
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": 2, "method": "ping"}):
            proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
            proc.stdin.flush()
        assert [json.loads(proc.stdout.readline())["id"] for _ in range(2)] == [1, 2]
        go.touch()  # the session is idle: the next read of stdin waits for a line that never comes
        try:
            status = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            status = "did not end within 10 s"
        assert Path(str(go) + ".sent").exists(), "the helper did not see the main thread blocked in read()"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.stderr.close()
    assert _FATAL not in err, err[-3000:]
    assert status == -signal.SIGINT, err[-3000:]


def _unshare_works():
    """Whether this machine lets an ordinary process be process 1 of a new PID namespace (Linux, unshare(1), user
    namespaces allowed): the tests below run the server that way, as a container without an init runs it"""
    if not sys.platform.startswith("linux") or shutil.which("unshare") is None:
        return False
    try:
        return subprocess.run(_UNSHARE + ["true"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


_UNSHARE = ["unshare", "--user", "--map-root-user", "--pid", "--fork"]


@pytest.mark.skipif(not _unshare_works(), reason="needs Linux and unshare(1) with user and PID namespaces")
@pytest.mark.parametrize("state", ["idle", "inside a call", "waiting for the roots answer"])
def test_as_process_1_sigint_ends_a_roots_session_at_once_with_status_130(tmp_path, state):
    _as_process_1(tmp_path, True, state, signal.SIGINT, 130)


# F20b (2026-11-15): as process 1, SIGTERM ends the server at once with status 143 in every kind of session
@pytest.mark.skipif(not _unshare_works(), reason="needs Linux and unshare(1) with user and PID namespaces")
@pytest.mark.parametrize("roots,state", [(True, "idle"), (True, "inside a call"), (True, "waiting for the roots answer"),
                                         (False, "idle"), (False, "inside a call")],
                         ids=["roots idle", "roots inside a call", "roots waiting", "HEADRACE_PROJECT idle",
                              "HEADRACE_PROJECT inside a call"])
def test_as_process_1_sigterm_ends_every_session_at_once_with_status_143(tmp_path, roots, state):
    _as_process_1(tmp_path, roots, state, signal.SIGTERM, 143)


def _as_process_1(tmp_path, roots, state, signum, expected):
    """The real server as process 1 of a new PID namespace, signum sent from outside in state: it ends with the
    status expected within 2 s; whatever happens, nothing of the test still runs afterwards"""
    server = _Server(tmp_path, roots=roots, wrap=_UNSHARE)
    pid = int(Path(f"/proc/{server.proc.pid}/task/{server.proc.pid}/children").read_text().split()[0])
    try:
        _reach(server, state)
        nspid = next(line for line in Path(f"/proc/{pid}/status").read_text().splitlines() if line.startswith("NSpid:"))
        assert nspid.split()[-1] == "1"  # the server is process 1 of its PID namespace
        started = time.monotonic()
        os.kill(pid, signum)
        status = server.proc.wait(timeout=10)
        assert status == expected and time.monotonic() - started < 2.0
    finally:
        if server.proc.poll() is None:  # also when an assertion failed: nothing of the test may still run
            os.kill(pid, signal.SIGKILL)  # SIGKILL from the parent namespace reaches process 1
            server.proc.wait()


def _sigint_bit(pid, field):
    """SIGINT's bit of a signal set of /proc/<pid>/status (of the main thread): SigCgt, a handler is installed;
    SigBlk, the signal is blocked"""
    status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
    signals = next(line.split()[1] for line in status.splitlines() if line.startswith(field + ":"))
    return bool(int(signals, 16) & (1 << (signal.SIGINT - 1)))


def _catches_sigint(pid):
    return _sigint_bit(pid, "SigCgt")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc/<pid>/status")
def test_a_running_server_has_sigint_s_default_action_while_idle_and_python_s_handler_inside_a_call(tmp_path):
    server = _Server(tmp_path, roots=False)
    try:
        server.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert server.recv()["id"] == 2
        deadline = time.monotonic() + 10
        while _catches_sigint(server.proc.pid):  # the answer is written before the server waits for the next line
            assert time.monotonic() < deadline, "the idle server still has a handler installed for SIGINT"
            time.sleep(0.02)
        assert not _sigint_bit(server.proc.pid, "SigBlk")  # the block of the switch is over (the amendment)
        _reach(server, "inside a call")
        assert _catches_sigint(server.proc.pid)
        assert not _sigint_bit(server.proc.pid, "SigBlk")
    finally:
        server.signal(signal.SIGKILL)


# -- R8-6: the time to the initialize answer is the base's: what the URI handling needs is imported when used --------

def test_the_server_does_not_import_the_url_opener_until_a_roots_answer_is_handled(tmp_path):
    code = ("import sys\nimport headrace.mcp_server\nprint('urllib.request' in sys.modules)\n"
            "from headrace.mcp_roots import root_path\nprint(root_path(sys.argv[1]) is not None)\n")
    proc = subprocess.run([sys.executable, "-c", code, tmp_path.as_uri()], env={**os.environ, "PYTHONPATH": str(SRC)},
                          capture_output=True, text=True, timeout=60)
    assert proc.stdout.split() == ["False", "True"], proc.stderr[-2000:]
