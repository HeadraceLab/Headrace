"""Calling an MCP tool as the server does, for the conformance tests of the tool arguments (test support)"""
import io
import json
import sys

from headrace import mcp_server
from headrace.tools import get_all_tools
from headrace.tools.base import validate_arguments

TOOLS = {tool.get_name(): tool for tool in get_all_tools()}


def call(guard, tool: str, args: dict):
    """(the response object of the server, the exception a direct call lets out or None)"""
    saved, sys.stdout = sys.stdout, io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": tool, "arguments": args}, guard, {tool: TOOLS[tool]})
        response = json.loads(sys.stdout.getvalue())
    finally:
        sys.stdout = saved
    escaped = None
    if validate_arguments(TOOLS[tool].get_schema()["inputSchema"], args, tool) is None:
        try:
            TOOLS[tool].execute(guard, args)
        except Exception as error:  # what the server would have answered as "<Type>: <message>"
            escaped = error
    return response, escaped
