"""MCP stdio protocol conformance: start the real server as a subprocess and check it item by item against JSON-RPC 2.0 and the MCP specification."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import __version__

SRC = Path(__file__).resolve().parent.parent / "src"
SUPPORTED = {"2024-11-05", "2025-03-26", "2025-06-18"}
LATEST = "2025-06-18"


def run_server(project, messages, extra_env=None):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["HEADRACE_PROJECT"] = str(project)
    env.pop("HEADRACE_AUTO_SENSING", None)
    env.update(extra_env or {})
    lines = [m if isinstance(m, str) else json.dumps(m) for m in messages]
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], input="\n".join(lines) + "\n",
                          capture_output=True, text=True, timeout=120, env=env, cwd=str(project))
    out = [line for line in proc.stdout.splitlines() if line.strip()]
    responses = [json.loads(line) for line in out]  # stdout may contain only JSON-RPC messages
    return responses, proc


def req(id_, method, params=None):
    msg = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


INIT = req(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                             "clientInfo": {"name": "pytest", "version": "0"}})
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return tmp_path


def by_id(responses):
    return {r.get("id"): r for r in responses}


def test_every_stdout_line_is_jsonrpc(project):
    responses, proc = run_server(project, [INIT, INITIALIZED, req(2, "tools/list"),
                                           req(3, "tools/call", {"name": "scan_project", "arguments": {}})])
    assert proc.returncode == 0, proc.stderr
    assert responses and all(r.get("jsonrpc") == "2.0" for r in responses)
    assert len(responses) == 3, "notifications must not produce responses"


def test_initialize(project):
    responses, _ = run_server(project, [INIT])
    result = responses[0]["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["serverInfo"] == {"name": "headrace", "version": __version__}
    assert result["capabilities"] == {"tools": {"listChanged": False}}


@pytest.mark.parametrize("client_version,expected", [("2024-11-05", "2024-11-05"), ("1999-01-01", LATEST)])
def test_protocol_version_negotiation(project, client_version, expected):
    responses, _ = run_server(project, [req(1, "initialize", {"protocolVersion": client_version})])
    assert responses[0]["result"]["protocolVersion"] == expected
    assert expected in SUPPORTED


def test_tools_list_shape(project):
    responses, _ = run_server(project, [INIT, req(2, "tools/list")])
    tools = by_id(responses)[2]["result"]["tools"]
    assert len(tools) == 27
    for tool in tools:
        assert set(tool) >= {"name", "description", "inputSchema"}
        assert tool["description"].strip()
        assert tool["inputSchema"]["type"] == "object"


def test_tool_call_success(project):
    responses, _ = run_server(project, [INIT, req(2, "tools/call", {"name": "scan_project", "arguments": {"detail": "full"}})])
    result = by_id(responses)[2]["result"]
    assert result.get("isError", False) is False
    assert result["content"][0]["type"] == "text"
    payload = json.loads(result["content"][0]["text"])
    assert [f["path"] for f in payload["files"]] == ["app.py"]


def test_unknown_tool_is_invalid_params(project):
    responses, _ = run_server(project, [INIT, req(2, "tools/call", {"name": "no_such_tool", "arguments": {}})])
    assert by_id(responses)[2]["error"]["code"] == -32602


def test_tool_exception_is_reported_as_tool_error(project):
    responses, _ = run_server(project, [
        INIT,
        req(2, "tools/call", {"name": "check_new_code", "arguments": {}}),  # required argument missing
        req(3, "ping"),
    ])
    got = by_id(responses)
    assert "error" not in got[2]
    assert got[2]["result"]["isError"] is True
    assert got[2]["result"]["content"][0]["type"] == "text"
    assert got[3]["result"] == {}, "the server must keep running after a tool raises"


def test_tool_error_payload_sets_is_error(project):
    responses, _ = run_server(project, [INIT, req(2, "tools/call", {"name": "graph_json_visualize", "arguments": {}})])
    result = by_id(responses)[2]["result"]
    assert result["isError"] is True
    assert "graph.json" in result["content"][0]["text"]


def test_parse_error(project):
    responses, _ = run_server(project, ["{not json", req(2, "ping")])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32700
    assert by_id(responses)[2]["result"] == {}


@pytest.mark.parametrize("payload", ["[]", "42", '"text"', '{"jsonrpc": "2.0", "id": 7}'])
def test_invalid_request(project, payload):
    responses, proc = run_server(project, [payload, req(2, "ping")])
    assert proc.returncode == 0, proc.stderr
    first = responses[0]
    assert first["error"]["code"] == -32600
    assert by_id(responses)[2]["result"] == {}


def test_unknown_method(project):
    responses, _ = run_server(project, [req(5, "resources/list_everything")])
    assert responses[0]["error"]["code"] == -32601


def test_notification_gets_no_response(project):
    responses, _ = run_server(project, [{"jsonrpc": "2.0", "method": "tools/list"}, req(2, "ping")])
    assert [r.get("id") for r in responses] == [2]


def test_non_object_params_rejected(project):
    responses, _ = run_server(project, [req(2, "tools/call", ["scan_project"]),
                                        req(3, "tools/call", {"name": "scan_project", "arguments": [1]})])
    got = by_id(responses)
    assert got[2]["error"]["code"] == -32602
    assert got[3]["error"]["code"] == -32602
