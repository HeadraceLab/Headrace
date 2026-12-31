"""Tests for mcp_server module"""
import json
from unittest.mock import patch, MagicMock
from headrace.mcp_server import (
    write_response, handle_request, _handle_tool_call, create_guard_from_env,
)


class TestWriteResponse:
    def test_write_result(self, capsys):
        write_response(1, result={"ok": True})
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == 1
        assert data["result"]["ok"] is True

    def test_write_error(self, capsys):
        write_response(2, error={"code": -32600, "message": "bad request"})
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["error"]["code"] == -32600


class TestCreateGuardFromEnv:
    def test_default_env(self):
        with patch.dict("os.environ", {}, clear=False):
            guard = create_guard_from_env()
            assert guard is not None
            assert guard.project_path is not None

    def test_custom_env(self, tmp_path):
        with patch.dict("os.environ", {"HEADRACE_PROJECT": str(tmp_path)}):
            guard = create_guard_from_env()
            assert str(tmp_path) in str(guard.project_path)


class TestHandleRequest:
    def test_initialize(self, capsys):
        guard = MagicMock()
        tools_registry = {}
        req = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
        handle_request(req, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert "serverInfo" in data["result"]
        assert data["result"]["serverInfo"]["name"] == "headrace"

    def test_ping(self, capsys):
        guard = MagicMock()
        tools_registry = {}
        req = {"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}}
        handle_request(req, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["result"] == {}

    def test_tools_list(self, capsys):
        guard = MagicMock()
        mock_tool = MagicMock()
        mock_tool.get_schema.return_value = {"description": "test"}
        tools_registry = {"test_tool": mock_tool}
        req = {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}}
        handle_request(req, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert len(data["result"]["tools"]) == 1
        assert data["result"]["tools"][0]["name"] == "test_tool"

    def test_notification_no_response(self, capsys):
        guard = MagicMock()
        tools_registry = {}
        req = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
        handle_request(req, guard, tools_registry)
        output = capsys.readouterr().out
        assert output == ""

    def test_unknown_method(self, capsys):
        guard = MagicMock()
        tools_registry = {}
        req = {"jsonrpc": "2.0", "id": 4, "method": "unknown_method", "params": {}}
        handle_request(req, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["error"]["code"] == -32601


class TestHandleToolCall:
    def test_known_tool(self, capsys):
        guard = MagicMock()
        mock_tool = MagicMock()
        mock_tool.execute.return_value = {"result": "ok"}
        tools_registry = {"my_tool": mock_tool}
        req_id = 5
        params = {"name": "my_tool", "arguments": {"arg1": "val1"}}
        _handle_tool_call(req_id, params, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["id"] == 5
        content = json.loads(data["result"]["content"][0]["text"])
        assert content["result"] == "ok"

    def test_unknown_tool(self, capsys):
        guard = MagicMock()
        tools_registry = {}
        req_id = 6
        params = {"name": "nonexistent", "arguments": {}}
        _handle_tool_call(req_id, params, guard, tools_registry)
        output = capsys.readouterr().out
        data = json.loads(output.strip())
        assert data["error"]["code"] == -32602  # MCP specification: an unknown tool is Invalid params
