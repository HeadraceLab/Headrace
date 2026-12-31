"""Ruling A8.7 of the follow-up round (2026-11-13): one reader thread hands the lines of stdin to the main loop
through a queue; the main loop stays the only place that handles messages. The answers keep the order of the
requests, and the end of input ends the server with the exit code of today (0)."""
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from headrace import mcp_input

SRC = Path(__file__).resolve().parent.parent / "src"


def _drain(lines):
    items = []
    while True:
        item = lines.get(timeout=10)
        if item is mcp_input.END:
            return items
        items.append(item)


def test_the_reader_hands_over_the_lines_in_order_and_then_the_end():
    lines = mcp_input.start_reader(io.BytesIO(b"one\ntwo\n\nthree"), 1000)
    assert _drain(lines) == [b"one\n", b"two\n", b"\n", b"three"]


def test_the_reader_runs_in_a_thread_of_its_own():
    seen = []

    class Stream(io.BytesIO):
        def readline(self, size=-1):
            seen.append(threading.current_thread())
            return super().readline(size)

    _drain(mcp_input.start_reader(Stream(b"a\n"), 1000))
    assert seen and all(thread is not threading.main_thread() for thread in seen)


def test_an_over_long_line_is_handed_over_as_none():
    lines = mcp_input.start_reader(io.BytesIO(b"x" * 50 + b"\nok\n"), 10)
    assert _drain(lines) == [None, b"ok\n"]


def test_a_read_error_reaches_the_main_loop():
    class Broken(io.BytesIO):
        def readline(self, size=-1):
            raise OSError("broken pipe")

    lines = mcp_input.start_reader(Broken(), 1000)
    item = lines.get(timeout=10)
    assert isinstance(item, mcp_input.ReadFailure) and str(item.error) == "broken pipe"


def test_answers_keep_the_order_of_the_requests_and_the_end_of_input_exits_0(tmp_path):
    messages = [{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(1, 41)]
    messages.insert(20, {"jsonrpc": "2.0", "id": "list", "method": "tools/list"})
    env = {**os.environ, "PYTHONPATH": str(SRC), "HEADRACE_PROJECT": str(tmp_path)}
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], cwd=str(tmp_path), env=env, timeout=120,
                          input="\n".join(json.dumps(m) for m in messages) + "\n", capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-2000:]
    ids = [json.loads(line)["id"] for line in proc.stdout.splitlines() if line.strip()]
    assert ids == [m["id"] for m in messages]
