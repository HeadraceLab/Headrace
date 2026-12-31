"""Calls of Headrace's entry points from module-scoped fixtures (no capsys or monkeypatch there): the command line in
process, an MCP tool through the server's request handler, the instructions of the server's initialize answer."""
import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

# What the calls of a recorder print to standard error and the exit codes of its commands (guard 2 of the systemic
# guards: they are outputs too); None while no recorder runs
_SINK = None


def recorded(call, *args):
    """(call(*args), {"stderr": text, "exit": [codes], "envelope": [results]}): what the calls inside print to
    standard error, the exit code of each command run inside, and the whole result of each MCP tool call made inside
    (its envelope: content, isError, structuredContent), which no digest of the outputs reads"""
    global _SINK
    saved, _SINK = _SINK, []
    try:
        result = call(*args)
        sink = _SINK
    finally:
        _SINK = saved
    return result, {"stderr": "".join(text for kind, text in sink if kind == "stderr"),
                    "exit": [code for kind, code in sink if kind == "exit"],
                    "envelope": [value for kind, value in sink if kind == "envelope"]}


def _record(kind, value):
    if _SINK is not None:
        _SINK.append((kind, value))


# The variables the program reads, cleared around each call as the suite's autouse fixture clears them for a test
_TOOL_ENV = ("HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_AUTO_SENSING")


@contextlib.contextmanager
def inside(root: Path):
    """The working directory root and none of the program's variables, restored after"""
    saved_cwd, saved_env = os.getcwd(), {name: os.environ.pop(name) for name in _TOOL_ENV if name in os.environ}
    os.chdir(root)
    try:
        yield
    finally:
        os.chdir(saved_cwd)
        os.environ.update(saved_env)


def cli(root: Path, *argv: str):
    """(exit code, standard output) of `headrace <argv>` run in root"""
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved_argv = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved_argv
        _record("stderr", err.getvalue())
    _record("exit", code)
    return code, out.getvalue()


def cli_json(root: Path, *argv: str):
    return json.loads(cli(root, *argv)[1])


class _Lines:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text

    def flush(self):
        pass


def _request(root: Path, method: str, params: dict, guard=None) -> dict:
    from headrace import Headrace, mcp_server
    from headrace.tools import get_all_tools
    registry = {tool.get_name(): tool for tool in get_all_tools()}
    out, saved, err = _Lines(), mcp_server.real_stdout, io.StringIO()
    mcp_server.real_stdout = out
    try:
        with inside(root), contextlib.redirect_stderr(err):
            mcp_server.handle_request({"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                      guard if guard is not None else Headrace(str(root)), registry)
    finally:
        mcp_server.real_stdout = saved
        _record("stderr", err.getvalue())
    return json.loads(out.text)


def tool(root: Path, name: str, arguments: dict) -> dict:
    """The answer of the MCP tool name, as the server sends it (the JSON of its text content); the whole result (the
    envelope) is recorded beside it for a recorder (recorded), apart from the outputs the frozen table digests"""
    response = _request(root, "tools/call", {"name": name, "arguments": arguments})
    _record("envelope", response["result"])
    return json.loads(response["result"]["content"][0]["text"])


def instructions(root: Path) -> str:
    """The instructions of the server's initialize answer for the project root"""
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "0"}}
    return _request(root, "initialize", params)["result"]["instructions"]


def tool_schemas(root: Path) -> dict:
    """name -> the schema tools/list gives for each tool"""
    return {entry["name"]: entry for entry in _request(root, "tools/list", {})["result"]["tools"]}


def git_staged(root: Path, *paths: str, forced=()) -> None:
    """root as a Git repository with paths staged (every file without paths), and the files forced staged as with git
    add -f (a file .gitignore names, staged on purpose: the state grid's gen/out.py)"""
    for argv in (["init", "-q"], ["add", *(paths or ["-A"])]) + ((["add", "-f", *forced],) if forced else ()):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)


def quiet(call, *args, **kwargs):
    """call(*args, **kwargs) with its standard output and error dropped (the scan's warnings)"""
    err = io.StringIO()
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            return call(*args, **kwargs)
    finally:
        _record("stderr", err.getvalue())
