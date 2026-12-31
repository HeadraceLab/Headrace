"""A scripted MCP client for the tests of the server's project root and progress (design A8 of 2026-11-13): it runs
the real serve() loop in a thread, writes the client's lines into a pipe the server reads as stdin, and takes every
line the server writes to stdout from a queue, so a test can wait for one message, or check that none came."""
import json
import os
import queue
import threading

from headrace import mcp_server
from headrace.tools import get_all_tools

INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}
LIST_CHANGED = {"jsonrpc": "2.0", "method": "notifications/roots/list_changed"}


def initialize(id_=1, roots=True, version="2025-06-18"):
    capabilities = {"roots": {"listChanged": True}} if roots else {}
    return {"jsonrpc": "2.0", "id": id_, "method": "initialize",
            "params": {"protocolVersion": version, "capabilities": capabilities,
                       "clientInfo": {"name": "pytest", "version": "0"}}}


def call(id_, name, arguments=None, token=None):
    params = {"name": name, "arguments": arguments or {}}
    if token is not None:
        params["_meta"] = {"progressToken": token}
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": params}


def roots_answer(request, *paths, uris=None):
    """The client's answer to the server's roots/list request: the given directories as file:// URIs, or uris as given"""
    listed = uris if uris is not None else [{"uri": "file://" + os.path.abspath(str(p))} for p in paths]
    return {"jsonrpc": "2.0", "id": request["id"], "result": {"roots": listed}}


def tool_payload(response):
    return json.loads(response["result"]["content"][0]["text"])


class _Lines:
    """stdout of the server: each written line goes into the queue"""

    def __init__(self, lines):
        self._lines, self._partial = lines, ""

    def write(self, text):
        self._partial += text
        while "\n" in self._partial:
            line, self._partial = self._partial.split("\n", 1)
            self._lines.put(line)

    def flush(self):
        pass


_OPEN = []


def close_all():
    """End every server a test left running (a failed assertion skips its close), so none outlives its test"""
    while _OPEN:
        client = _OPEN.pop()
        if not client._stdin.closed:
            client._stdin.close()
        client._thread.join(timeout=60)
    mcp_server.real_stdout = None


class Client:
    """The server under test, started with guard (by default the one the environment gives, as main() builds it)"""

    def __init__(self, guard=None):
        _OPEN.append(self)
        self.lines = queue.Queue()
        mcp_server.real_stdout = _Lines(self.lines)
        guard = guard if guard is not None else mcp_server.create_guard_from_env()
        registry = {tool.get_name(): tool for tool in get_all_tools()}
        read_end, write_end = os.pipe()
        self._stdin = os.fdopen(write_end, "wb", buffering=0)
        self._thread = threading.Thread(target=mcp_server.serve, args=(os.fdopen(read_end, "rb"), guard, registry),
                                        daemon=True)
        self._thread.start()

    def send(self, *messages):
        for message in messages:
            line = message if isinstance(message, str) else json.dumps(message)
            self._stdin.write(line.encode("utf-8") + b"\n")

    def recv(self, timeout=10.0):
        return json.loads(self.lines.get(timeout=timeout))

    def quiet(self, seconds=0.3):
        """Nothing is written within seconds"""
        try:
            line = self.lines.get(timeout=seconds)
        except queue.Empty:
            return True
        raise AssertionError(f"unexpected output: {line}")

    def close(self):
        """End of input: the server must end, and every line it wrote after the last recv is returned"""
        self._stdin.close()
        self._thread.join(timeout=60)
        assert not self._thread.is_alive(), "the server did not end at the end of input"
        mcp_server.real_stdout = None
        rest = []
        while not self.lines.empty():
            rest.append(json.loads(self.lines.get()))
        return rest
