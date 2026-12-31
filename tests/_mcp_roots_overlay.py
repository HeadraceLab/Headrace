"""Helpers for the tests of follow-up tail T8, round four (the ruling of 2026-11-14): the request sent again at
notifications/initialized and the refusal after an answered empty roots list, laid over the roots bookkeeping without
changing it. A session of the two classes with a recording guard builder, the answers a client can give, the fields
of the bookkeeping as one value, the server loop under a simulated clock, and a server in a process of its own for
the cases that change the start directory or must end by a hard time limit."""
import heapq
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from headrace.mcp_roots import McpSession

SRC = Path(__file__).resolve().parents[1] / "src"
AGAIN = "headrace-roots-again"
REFUSAL = "the client reports no open workspace root: open a folder, or set HEADRACE_PROJECT"
EMPTY = {"result": {"roots": []}}
ERROR = {"error": {"code": -32603, "message": "internal"}}
UNUSABLE = {"result": {"roots": [{"uri": "https://example.com/repo"}]}}
NO_LIST = {"result": {}}
# The answers that bring no root and say nothing about an open folder
NO_ROOT = [ERROR, UNUSABLE, NO_LIST]
NO_ROOT_IDS = ["error", "no-usable-root", "no-roots-list"]


def project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


def answer(request, *paths, **body):
    """The client's answer to a roots/list request: the directories as file:// URIs, or body as given"""
    listed = {"result": {"roots": [{"uri": "file://" + os.path.abspath(str(path))} for path in paths]}}
    return {"jsonrpc": "2.0", "id": request["id"], **(body or listed)}


class Guard:
    def __init__(self, path):
        self.project_path = str(path)


class Builds:
    """The guard builder of a session: every directory a guard was asked for, in order; the directories in broken
    cannot be built"""

    def __init__(self):
        self.built, self.broken = [], set()

    def __call__(self, path):
        self.built.append(str(path))
        if str(path) in self.broken:
            raise PermissionError("not readable")
        return Guard(path)


def session_at(start):
    """(a roots session started in start whose client declared roots, its guard builder)"""
    builds = Builds()
    session = McpSession(Guard(start), builds, allow_roots=True)
    session.roots.on_initialize({"capabilities": {"roots": {"listChanged": True}}})
    return session, builds


def bookkeeping(session):
    """The fields the roots bookkeeping had before T8, and the directory of its guard: T8 never writes them"""
    roots = session.roots
    return {"asked": roots.asked, "initialized": roots.initialized, "pending": roots.pending,
            "sent": sorted(roots._sent), "root": roots.root, "gave_up": roots._gave_up,
            "next_number": int(repr(roots._ids)[len("count("):-1]), "guard": str(session.guard.project_path)}


def runs_on(session):
    """The directory a tool call would be answered from now"""
    return str(session.guard_for_call().project_path)


class Loop:
    """The server loop under a simulated clock: the real _RootsWait of headrace.mcp_input holds the calls, releases
    them and times out, as pump() drives it, on a session of the two classes with a recording guard builder. The
    client is a script: at(seconds, line) for each line it sends, and for a roots/list request (by its id) the
    answer it gives and how long after the server SENT the request (answers); a request without an entry is never
    answered. run() plays it; calls says when each tool call was answered and from which directory (REFUSAL when
    refused), sent when each roots/list went out"""

    def __init__(self, monkeypatch, start, answers=None):
        from headrace import mcp_input
        self.now, self.lines, self.sent, self.calls, self._count = 0.0, [], [], {}, 0
        self.answers = answers or {}
        monkeypatch.setattr(mcp_input, "time", self)
        self.session, self.builds = session_at(start)
        self.wait = mcp_input._RootsWait(self._handle, self.session.roots, self._send)
        self._parsed = mcp_input.Parsed

    def monotonic(self):
        return self.now

    def at(self, seconds, line):
        self._count += 1
        heapq.heappush(self.lines, (seconds, self._count, line))

    def call(self, seconds, id_):
        self.at(seconds, {"jsonrpc": "2.0", "id": id_, "method": "tools/call"})

    def notify(self, seconds, method):
        self.at(seconds, {"jsonrpc": "2.0", "method": method})

    def _send(self, request):
        self.sent.append((round(self.now, 3), request["id"]))
        if request["id"] in self.answers:
            delay, reply = self.answers[request["id"]]
            self.at(self.now + delay, answer(request, **reply) if isinstance(reply, dict) else answer(request, *reply))

    def _handle(self, parsed):
        line = parsed.message
        if "method" not in line:
            self.session.roots.consume(line)
        elif line["method"] == "tools/call":
            guard = self.session.guard_for_call()
            refused = getattr(self.session.roots, "closed", False)
            self.calls[line["id"]] = (round(self.now, 3), REFUSAL if refused else str(guard.project_path))
        else:
            request = self.session.roots.on_notification(line["method"])
            if request is not None:
                self._send(request)

    def run(self):
        """As pump(): the next line, or the end of the wait when that comes first; after the last line the client
        stays connected and silent, so every wait that is left runs out"""
        while self.lines or self.wait.deadline is not None:
            deadline = self.wait.deadline
            if deadline is not None and (not self.lines or deadline <= self.lines[0][0]):
                self.now = max(self.now, deadline)
                self.wait.time_out()
                continue
            seconds, _, line = heapq.heappop(self.lines)
            self.now = max(self.now, seconds)
            self.wait.feed(self._parsed(line))
        assert not self.wait.held
        return self

    def numbered(self):
        """When each numbered roots/list request went out (the request sent again left out)"""
        return [(seconds, id_) for seconds, id_ in self.sent if id_ != AGAIN]


# The server in a process of its own: main() with the roots wait set to argv[1] seconds
_DRIVER = r"""
import sys
from headrace import mcp_roots, mcp_server

mcp_roots.ROOTS_WAIT_SECONDS = float(sys.argv[1])
mcp_server.main()
"""


def server_environment(tmp_path):
    """The environment of a server process: HOME, the temporary directory and the key directory inside tmp_path"""
    env = {key: value for key, value in os.environ.items() if not key.startswith("HEADRACE_")}
    for name in ("home", "tmp", "keys"):
        (tmp_path / name).mkdir(exist_ok=True)
    env.update(PYTHONPATH=str(SRC), HOME=str(tmp_path / "home"), USERPROFILE=str(tmp_path / "home"),
               TMPDIR=str(tmp_path / "tmp"), HEADRACE_KEY_DIR=str(tmp_path / "keys"),
               GIT_CEILING_DIRECTORIES=str(tmp_path))
    return env


def server_command(wait_seconds):
    return [sys.executable, "-c", _DRIVER, str(wait_seconds)]


class Process:
    """A server process started in start: send writes lines to its stdin, recv takes the next line of its stdout
    within a time limit; the process is killed when the test leaves it running"""

    def __init__(self, start, tmp_path, wait_seconds):
        self.proc = subprocess.Popen(server_command(wait_seconds), cwd=str(start), env=server_environment(tmp_path),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.put(json.loads(line))

    def send(self, *messages):
        for message in messages:
            self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def recv(self, timeout=20.0):
        try:
            return self.lines.get(timeout=timeout)
        except queue.Empty:
            raise AssertionError(f"the server wrote nothing within {timeout:g} s") from None

    def close(self):
        """The end of input; the exit status, or None when the server had to be killed"""
        try:
            self.proc.stdin.close()
            return self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            return None
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
