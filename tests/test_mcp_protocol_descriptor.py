"""The MCP server reads its protocol from a private duplicate of standard input and points descriptor 0 at the null
device (line R-C of 2026-12-12, the lead's ruling 4): a file of the repository opened as /dev/stdin, or a child
process that inherits standard input, then reads an empty file, never the client's messages.

The server runs as a child whose standard input is a pipe this test owns, with a hard time limit; serve is replaced
in the child by a probe that reports what it was given and what descriptor 0 is."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="descriptors and the null device of POSIX")

SRC = Path(__file__).resolve().parents[1] / "src"
LIMIT = 10

CHILD = r"""
import json, os
from headrace import mcp_server

def probe(stream, guard, tools_registry, max_message_bytes=None):
    zero, null = os.fstat(0), os.stat(os.devnull)
    line = stream.readline(1 << 16)
    found = {"descriptor_0_is_null": (zero.st_dev, zero.st_ino, zero.st_rdev) == (null.st_dev, null.st_ino, null.st_rdev),
             "stream_descriptor": stream.fileno(), "line": line.decode("utf-8")}
    os.write(1, (json.dumps(found) + "\n").encode("utf-8"))

mcp_server.serve = probe
mcp_server.main()
"""


def test_the_protocol_is_read_from_a_private_descriptor_and_descriptor_0_is_the_null_device(tmp_path):
    (tmp_path / ".git").mkdir()
    done = subprocess.run([sys.executable, "-c", CHILD], input=b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n',
                          capture_output=True, timeout=LIMIT, cwd=tmp_path,
                          env=dict(os.environ, PYTHONPATH=str(SRC), HEADRACE_PROJECT=str(tmp_path)))
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    found = json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])
    assert found["descriptor_0_is_null"] is True
    assert found["stream_descriptor"] != 0
    assert found["line"] == '{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n'


def test_the_wall_stands_before_the_guard_is_built_and_detection_reads_manifests(monkeypatch):
    """main() moves descriptor 0 (protocol_input) first, before the guard is built, the tools are registered and the
    languages line detects the project's languages (which reads manifests), so the wall is independent of the one
    reader (the second look's L5)"""
    from headrace import mcp_server
    order = []
    monkeypatch.setattr(mcp_server, "protocol_input", lambda: order.append("protocol_input") or "stream")
    monkeypatch.setattr(mcp_server, "create_guard_from_env", lambda: order.append("guard") or __import__("types").SimpleNamespace(project_path="p"))
    monkeypatch.setattr(mcp_server, "get_all_tools", lambda: order.append("tools") or [])
    monkeypatch.setattr(mcp_server, "languages_log_line", lambda guard: order.append("languages") or "")
    monkeypatch.setattr(mcp_server, "serve", lambda stream, guard, tools: order.append(f"serve {stream}"))
    monkeypatch.setattr(mcp_server, "write_log", lambda *args, **kwargs: None)
    mcp_server.main()
    assert order == ["protocol_input", "guard", "tools", "languages", "serve stream"]


@pytest.mark.parametrize("ending", ["returns", "raises"])
def test_main_puts_back_the_streams_it_set_when_it_ends(monkeypatch, ending):
    """main() sets the protocol's writer (real_stdout) to stdout and points sys.stdout at stderr while it runs; when it
    returns or raises it puts both back, so a later call in the same process writes to its own stdout (the cause of
    the b-06 red of 2026-12-18: a test's in-process main() left real_stdout on that test's closed capture)"""
    import io
    import types
    from headrace import mcp_server
    before_writer, before_stdout = mcp_server.real_stdout, sys.stdout
    seen = []

    def serve(stream, guard, tools):
        seen.append((mcp_server.real_stdout is before_stdout, sys.stdout is sys.stderr))
        if ending == "raises":
            raise RuntimeError("serve ends by an exception")
    monkeypatch.setattr(mcp_server, "protocol_input", lambda: io.BytesIO(b""))
    monkeypatch.setattr(mcp_server, "create_guard_from_env", lambda: types.SimpleNamespace(project_path="p"))
    monkeypatch.setattr(mcp_server, "get_all_tools", lambda: [])
    monkeypatch.setattr(mcp_server, "languages_log_line", lambda guard: "")
    monkeypatch.setattr(mcp_server, "serve", serve)
    monkeypatch.setattr(mcp_server, "write_log", lambda *args, **kwargs: None)
    try:
        mcp_server.main()
    except RuntimeError:
        assert ending == "raises"
    assert seen == [(True, True)]
    assert mcp_server.real_stdout is before_writer
    assert sys.stdout is before_stdout
