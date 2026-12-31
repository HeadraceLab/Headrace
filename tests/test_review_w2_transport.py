"""Robustness of the MCP stdio transport and JSON-RPC 2.0 conformance (review round 2, W2).

Most tests run the real main() in-process, replacing sys.stdin with a text stream in a given encoding (simulating
different locales); every line on stdout must be strict JSON (no NaN/Infinity). A few tests use a subprocess to check
the real startup environment.
"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import mcp_server

SRC = Path(__file__).resolve().parent.parent / "src"


def _reject_constant(name):
    raise ValueError(f"non-strict JSON constant: {name}")


def strict_loads(text):
    return json.loads(text, parse_constant=_reject_constant)


def ping(id_):
    return json.dumps({"jsonrpc": "2.0", "id": id_, "method": "ping"}).encode()


def call(id_, name, arguments):
    return json.dumps({"jsonrpc": "2.0", "id": id_, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}}, ensure_ascii=False).encode("utf-8")


def run_main(capsys, lines, encoding="utf-8", stdin_buffer=None):
    """Runs main() in-process with stdin as a text stream decoded with encoding (the underlying bytes are joined from lines)."""
    data = b"".join(line + b"\n" for line in lines)
    buffer = stdin_buffer if stdin_buffer is not None else io.BytesIO(data)
    fake_stdin = io.TextIOWrapper(buffer, encoding=encoding, errors="strict", newline="\n")
    saved_stdin, saved_stdout = sys.stdin, sys.stdout
    sys.stdin = fake_stdin
    try:
        mcp_server.main()
    finally:
        sys.stdin, sys.stdout = saved_stdin, saved_stdout
        mcp_server.real_stdout = None
    out = capsys.readouterr().out
    return [strict_loads(line) for line in out.splitlines() if line.strip()]


# -- W2-1: a single malicious line cannot stop the server; stdin decoding is locale-independent -------------------

def test_deeply_nested_json_is_parse_error_and_server_survives(capsys):
    responses = run_main(capsys, [b"[" * 100000 + b"]" * 100000, ping(2)])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32700
    assert responses[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_invalid_utf8_is_parse_error_and_server_survives(capsys):
    responses = run_main(capsys, [b"\xff\xfe{", ping(2)])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32700
    assert responses[1]["id"] == 2 and responses[1]["result"] == {}


def test_too_many_integer_digits_does_not_crash(capsys):
    huge = b'{"jsonrpc":"2.0","id":' + b"9" * 5000 + b',"method":"ping"}'
    responses = run_main(capsys, [huge, ping(2)])
    assert responses[-1] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_stdin_is_decoded_as_utf8_whatever_the_locale(capsys):
    # The text stream decodes as latin-1 (simulating an ISO-8859-1 locale); the server must still read arguments as UTF-8
    # CJK fixture: characters outside Latin-1, so decoding their UTF-8 bytes as latin-1 would garble them
    responses = run_main(capsys, [call(1, "explain_violation", {"violation_type": "naming", "message": "中文消息"})],
                         encoding="latin-1")
    payload = json.loads(responses[0]["result"]["content"][0]["text"])
    assert payload["message"] == "中文消息"


def test_message_larger_than_limit_is_rejected_without_losing_sync(capsys, monkeypatch):
    monkeypatch.setattr(mcp_server, "MAX_MESSAGE_BYTES", 1000)
    big = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"pad": "x" * 5000}}).encode()
    at_limit = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping", "params": {"pad": "y"}}).encode()
    at_limit = at_limit[:-2] + b" " * (1000 - len(at_limit)) + at_limit[-2:]
    assert len(at_limit) == 1000
    responses = run_main(capsys, [big, ping(2), at_limit])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32700
    assert "large" in responses[0]["error"]["message"]
    assert responses[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}
    assert responses[2] == {"jsonrpc": "2.0", "id": 3, "result": {}}


def test_default_message_limit_is_64_mib():
    assert mcp_server.MAX_MESSAGE_BYTES == 64 * 1024 * 1024


class _BoundedReader(io.BytesIO):
    """Allows only bounded readline calls and records the largest single read."""

    def __init__(self, data, limit):
        super().__init__(data)
        self.limit = limit
        self.largest = 0

    def readline(self, size=-1):
        if size is None or size < 0 or size > self.limit + 1:
            raise AssertionError(f"readline called without a length limit: {size}")
        chunk = super().readline(size)
        self.largest = max(self.largest, len(chunk))
        return chunk


def test_oversized_line_is_read_in_bounded_chunks(capsys, monkeypatch):
    monkeypatch.setattr(mcp_server, "MAX_MESSAGE_BYTES", 1000)
    data = b'{"pad":"' + b"z" * 200000 + b'"}\n' + ping(2) + b"\n"
    reader = _BoundedReader(data, 1000)
    responses = run_main(capsys, [], stdin_buffer=reader)
    assert responses[0]["error"]["code"] == -32700
    assert responses[1]["id"] == 2
    assert reader.largest <= 1001


def test_exception_escaping_a_message_does_not_end_the_loop(capsys, monkeypatch):
    original = mcp_server.handle_request
    calls = []

    def flaky(req, guard, tools_registry):
        calls.append(req)
        if len(calls) == 1:
            raise RuntimeError("unexpected failure")
        return original(req, guard, tools_registry)

    monkeypatch.setattr(mcp_server, "handle_request", flaky)
    responses = run_main(capsys, [ping(1), ping(2)])
    assert responses == [{"jsonrpc": "2.0", "id": 2, "result": {}}]


def _run_subprocess(project, data, extra_env):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["HEADRACE_PROJECT"] = str(project)
    env.pop("HEADRACE_AUTO_SENSING", None)
    env.pop("PYTHONUTF8", None)
    env.update(extra_env)
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], input=data,
                          capture_output=True, timeout=120, env=env, cwd=str(project))
    lines = [line for line in proc.stdout.decode("ascii").splitlines() if line.strip()]
    return [strict_loads(line) for line in lines], proc


def test_real_server_survives_hostile_lines(tmp_path):
    lines = [b"[" * 100000 + b"]" * 100000, b"\xff", b'{"id":NaN}', ping(9)]
    responses, proc = _run_subprocess(tmp_path, b"\n".join(lines) + b"\n",
                                      {"PYTHONIOENCODING": "utf-8:strict"})
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-2000:]
    assert [r["error"]["code"] for r in responses[:3]] == [-32700, -32700, -32700]
    assert responses[3] == {"jsonrpc": "2.0", "id": 9, "result": {}}


def test_real_server_reads_utf8_under_latin1_locale(tmp_path):
    # CJK fixture: characters outside Latin-1, so decoding their UTF-8 bytes as latin-1 would garble them
    data = call(1, "explain_violation", {"violation_type": "naming", "message": "中文"}) + b"\n"
    responses, proc = _run_subprocess(tmp_path, data, {"PYTHONIOENCODING": "latin-1", "LC_ALL": "en_US.ISO8859-1"})
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-2000:]
    assert json.loads(responses[0]["result"]["content"][0]["text"])["message"] == "中文"


# -- W2-8: NaN / Infinity are not JSON ----------------------------------------------

@pytest.mark.parametrize("line", [
    b'{"jsonrpc":"2.0","id":NaN,"method":"ping"}',
    b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":Infinity}}',
    b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":-Infinity}}',
])
def test_non_finite_constants_are_parse_errors(capsys, line):
    responses = run_main(capsys, [line, ping(2)])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32700
    assert responses[1]["id"] == 2


class _Tool:
    def __init__(self, result, schema=None):
        self.result = result
        self.schema = schema or {"description": "test tool", "inputSchema": {"type": "object", "properties": {}}}

    def get_schema(self):
        return self.schema

    def execute(self, guard, args):
        return self.result


def test_non_finite_numbers_in_tool_results_become_null(capsys):
    tool = _Tool({"nan": float("nan"), "items": [float("inf"), 1.5, -float("inf")], "nested": {"x": float("nan")}})
    mcp_server._handle_tool_call(1, {"name": "t", "arguments": {}}, None, {"t": tool})
    line = capsys.readouterr().out.strip()
    response = strict_loads(line)
    payload = strict_loads(response["result"]["content"][0]["text"])
    assert payload == {"nan": None, "items": [None, 1.5, None], "nested": {"x": None}}


def test_write_response_never_emits_non_finite_numbers(capsys):
    mcp_server.write_response(1, result={"x": float("inf"), "y": [float("nan")]})
    assert strict_loads(capsys.readouterr().out.strip())["result"] == {"x": None, "y": [None]}


# -- W2-9: validation of the id and jsonrpc fields -------------------------------------------------

@pytest.mark.parametrize("bad_id", [None, 1.5, True, False, {"x": 1}, [1]])
def test_invalid_request_id_is_invalid_request_with_null_id(capsys, bad_id):
    line = json.dumps({"jsonrpc": "2.0", "id": bad_id, "method": "ping"}).encode()
    responses = run_main(capsys, [line, ping(2)])
    assert responses[0] == {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32600, "message": responses[0]["error"]["message"]}}
    assert responses[0]["error"]["code"] == -32600
    assert responses[1]["id"] == 2


@pytest.mark.parametrize("good_id", ["abc", "", 0, -7, 12345678901234567890])
def test_string_and_integer_ids_are_accepted(capsys, good_id):
    responses = run_main(capsys, [ping(good_id)])
    assert responses == [{"jsonrpc": "2.0", "id": good_id, "result": {}}]


@pytest.mark.parametrize("message", [
    {"id": 5, "method": "ping"},
    {"jsonrpc": "1.0", "id": 5, "method": "ping"},
    {"jsonrpc": 2.0, "id": 5, "method": "ping"},
    {"method": "notifications/initialized"},
])
def test_wrong_or_missing_jsonrpc_version_is_invalid_request(capsys, message):
    responses = run_main(capsys, [json.dumps(message).encode(), ping(2)])
    assert responses[0]["id"] is None and responses[0]["error"]["code"] == -32600
    assert responses[1]["id"] == 2


# -- W2-10: response objects sent by the client are silently ignored ------------------------------------------

@pytest.mark.parametrize("message", [
    {"jsonrpc": "2.0", "id": 9, "result": {}},
    {"jsonrpc": "2.0", "id": 10, "error": {"code": 1, "message": "x"}},
    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "x"}},
])
def test_response_objects_from_client_are_ignored(capsys, message):
    responses = run_main(capsys, [json.dumps(message).encode(), ping(2)])
    assert responses == [{"jsonrpc": "2.0", "id": 2, "result": {}}]


# -- W2-11: no pagination, so every cursor is invalid ---------------------------------------------

@pytest.mark.parametrize("cursor", ["bogus", 5, "", {"a": 1}])
def test_tools_list_rejects_any_cursor(capsys, cursor):
    line = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {"cursor": cursor}}).encode()
    responses = run_main(capsys, [line])
    assert responses[0]["id"] == 3 and responses[0]["error"]["code"] == -32602


def test_tools_list_without_cursor_still_lists(capsys):
    lines = [json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {"cursor": None}}).encode(),
             json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/list"}).encode()]
    responses = run_main(capsys, lines)
    assert [len(r["result"]["tools"]) for r in responses] == [27, 27]
    assert all("nextCursor" not in r["result"] for r in responses)


# -- W2-7: JSON-RPC batch requests ------------------------------------------------------

def _batch(*items):
    return json.dumps(list(items)).encode()


def test_batch_answers_with_one_array_in_order(capsys):
    responses = run_main(capsys, [_batch({"jsonrpc": "2.0", "id": 20, "method": "ping"},
                                         {"jsonrpc": "2.0", "id": 21, "method": "ping"}), ping(2)])
    assert responses[0] == [{"jsonrpc": "2.0", "id": 20, "result": {}}, {"jsonrpc": "2.0", "id": 21, "result": {}}]
    assert responses[1]["id"] == 2


def test_batch_mixed_elements(capsys):
    responses = run_main(capsys, [_batch(
        {"jsonrpc": "2.0", "id": "a", "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        5,
        {"jsonrpc": "2.0", "id": "r", "result": {}},
        {"jsonrpc": "2.0", "id": "b", "method": "no/such"},
    )])
    batch = responses[0]
    assert isinstance(batch, list) and len(batch) == 3
    assert batch[0] == {"jsonrpc": "2.0", "id": "a", "result": {}}
    assert batch[1]["id"] is None and batch[1]["error"]["code"] == -32600
    assert batch[2]["id"] == "b" and batch[2]["error"]["code"] == -32601


def test_batch_of_only_notifications_produces_no_output(capsys):
    responses = run_main(capsys, [_batch({"jsonrpc": "2.0", "method": "notifications/initialized"},
                                         {"jsonrpc": "2.0", "id": 1, "result": {}}), ping(2)])
    assert responses == [{"jsonrpc": "2.0", "id": 2, "result": {}}]


def test_empty_batch_is_single_invalid_request(capsys):
    responses = run_main(capsys, [b"[]"])
    assert responses == [{"jsonrpc": "2.0", "id": None, "error": responses[0]["error"]}]
    assert responses[0]["error"]["code"] == -32600


def test_initialize_inside_batch_is_rejected(capsys):
    responses = run_main(capsys, [_batch(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
    )])
    batch = responses[0]
    assert batch[0]["id"] == 1 and batch[0]["error"]["code"] == -32600
    assert batch[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_tool_call_inside_batch(capsys):
    responses = run_main(capsys, [_batch(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "explain_violation", "arguments": {"violation_type": "size", "message": "m"}}},
    )])
    result = responses[0][0]["result"]
    assert result["isError"] is False
    assert json.loads(result["content"][0]["text"])["type"] == "size"


# -- W2-14: behavior the review confirmed as correct stays unchanged ----------------------------------------------

def test_kept_line_handling(capsys):
    responses = run_main(capsys, [
        ping(1) + b"\r",                                       # CRLF line ending
        b"",
        b"   \t ",
        b"   " + ping(2) + b"   ",
        "﻿".encode("utf-8") + ping(3),                    # a BOM prefix is treated as a parse error
        b'{"jsonrpc":"2.0","id":"a\xe2\x80\xa8b","method":"ping"}',  # U+2028 inside a string
        b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}',     # lone surrogate escape
    ])
    assert responses[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert responses[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}
    assert responses[2]["id"] is None and responses[2]["error"]["code"] == -32700
    assert responses[3] == {"jsonrpc": "2.0", "id": "a b", "result": {}}
    assert responses[4] == {"jsonrpc": "2.0", "id": "\ud800", "result": {}}
    assert len(responses) == 5


def test_kept_notifications_and_errors(capsys):
    responses = run_main(capsys, [
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(),
        json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "scan_project"}}).encode(),
        json.dumps({"jsonrpc": "2.0", "method": "x", "params": [1]}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": 7}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": 8, "method": 5}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": 11, "method": "ping", "params": [1]}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": 13, "method": "resources/list"}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": "v", "method": "initialize",
                    "params": {"protocolVersion": "2025-03-26"}}).encode(),
        b"42",
    ])
    assert [(r["id"], r.get("error", {}).get("code")) for r in responses] == [
        (7, -32600), (8, -32600), (11, -32602), (13, -32601), ("v", None), (None, -32600)]
    assert responses[4]["result"]["protocolVersion"] == "2025-03-26"
