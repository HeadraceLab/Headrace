"""The MCP server, checking a Rust file of a project whose Cargo.toml is a link to /dev/stdin (finding 14-3, line R-C
of 2026-12-12): the manifest is refused unread, so the server neither blocks on its own protocol stream nor swallows
the client's next request. The server runs as a child whose standard input is a pipe this test owns and keeps open
until every request is answered; the verdict is the answers received, never a time: a generous wall of WALL seconds
only stops a child that hangs (the fault on main: the read of /dev/stdin waits for bytes the client sends only after
an answer, so the child is stopped there and the test fails naming the answers it got). Only the child ever opens
/dev/stdin, and only when the code is wrong."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not os.path.exists("/dev/stdin") or sys.platform == "win32",
                                reason="/dev/stdin and symbolic links of POSIX")

SRC = Path(__file__).resolve().parents[1] / "src"
WALL = 120  # a wall against a hang only: a slow machine answers well within it, and the verdict is not timed


def _project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
    (root / "Cargo.toml").symlink_to("/dev/stdin")
    return root


def _line(message: dict) -> bytes:
    return (json.dumps(message) + "\n").encode("utf-8")


def test_a_manifest_linked_to_stdin_neither_blocks_the_server_nor_swallows_the_next_request(tmp_path):
    root = _project(tmp_path / "proj")
    env = dict(os.environ, PYTHONPATH=str(SRC), HEADRACE_PROJECT=str(root), HEADRACE_LANGUAGE="rust")
    requests = b"".join(_line(message) for message in (
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "check_file", "arguments": {"file_path": "src/main.rs"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "ping"}))
    child = subprocess.Popen([sys.executable, "-c", "from headrace.mcp_server import main; main()"], cwd=root,
                             env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    lines: "queue.Queue[bytes]" = queue.Queue()
    threading.Thread(target=lambda: [lines.put(line) for line in child.stdout] and None, daemon=True).start()
    got, hung = {}, False
    try:
        child.stdin.write(requests)  # every request at once; the pipe stays open, as a client's does
        child.stdin.flush()
        while set(got) != {1, 2, 3}:
            try:
                line = lines.get(timeout=WALL)  # a wall against a hang only
            except queue.Empty:
                hung = True
                break
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            if isinstance(answer, dict) and "id" in answer:
                got[answer["id"]] = answer
    finally:
        child.kill()
        child.wait(timeout=WALL)
    assert sorted(got) == [1, 2, 3], f"answered: {sorted(got)}" + (f" (the server hung: stopped after {WALL} s)" if hung else "")
    assert "result" in got[3]
    assert "result" in got[2]
