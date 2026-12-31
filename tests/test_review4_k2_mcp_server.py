"""Round 4, K2: MCP server startup and transport layer (FA-6, FC-52)."""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import mcp_server

SRC = Path(__file__).resolve().parent.parent / "src"
UNEXPANDED_MACRO = "${CLAUDE_PROJECT_DIR:-.}"


def _ping():
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"


def _run_main_in_process(capsys, caplog, monkeypatch, project_value):
    """Run main() in-process; return (exit code or None, stdout, error-level logs).

    The log handler binds to the stderr current at first use, so in-process logs are taken from caplog; the real stderr is checked by the subprocess tests."""
    monkeypatch.setenv("HEADRACE_PROJECT", project_value)
    saved_stdin, saved_stdout = sys.stdin, sys.stdout
    sys.stdin = io.TextIOWrapper(io.BytesIO(_ping().encode()), encoding="utf-8")
    code = None
    try:
        mcp_server.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdin, sys.stdout = saved_stdin, saved_stdout
        mcp_server.real_stdout = None
    errors = "\n".join(r.getMessage() for r in caplog.records if r.levelname == "ERROR")
    return code, capsys.readouterr().out, errors


# -- FA-6: refuse to start when the project directory does not exist or is not a directory ------------------------------------

def test_create_guard_from_env_rejects_missing_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="HEADRACE_PROJECT"):
        mcp_server.create_guard_from_env()


def test_create_guard_from_env_rejects_regular_file(tmp_path, monkeypatch):
    plain = tmp_path / "plain.txt"
    plain.write_text("x\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_PROJECT", str(plain))
    with pytest.raises(ValueError, match="is not a directory"):
        mcp_server.create_guard_from_env()


def test_create_guard_from_env_still_accepts_existing_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path))
    guard = mcp_server.create_guard_from_env()
    assert Path(guard.project_path).resolve() == tmp_path.resolve()


def test_create_guard_from_env_unset_uses_current_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert Path(mcp_server.create_guard_from_env().project_path).resolve() == tmp_path.resolve()


def test_main_exits_2_without_answering_when_project_is_missing(tmp_path, capsys, caplog, monkeypatch):
    code, out, err = _run_main_in_process(capsys, caplog, monkeypatch, str(tmp_path / "missing"))
    assert code == 2
    assert out == "", "must not answer as an empty project when the project directory is invalid"
    assert "HEADRACE_PROJECT" in err and "does not exist" in err


def test_main_exits_2_when_project_is_a_regular_file(tmp_path, capsys, caplog, monkeypatch):
    plain = tmp_path / "plain.txt"
    plain.write_text("x\n", encoding="utf-8")
    code, out, err = _run_main_in_process(capsys, caplog, monkeypatch, str(plain))
    assert code == 2
    assert out == ""
    assert "is not a directory" in err


def test_real_server_with_unexpanded_macro_fails_loudly(tmp_path):
    """When the client does not expand the macro in .mcp.json, the server receives it literally: it must exit non-zero and ask for an absolute path."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["HEADRACE_PROJECT"] = UNEXPANDED_MACRO
    env.pop("HEADRACE_AUTO_SENSING", None)
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], input=_ping(),
                          capture_output=True, text=True, timeout=120, env=env, cwd=str(tmp_path))
    assert proc.returncode == 2, proc.stderr
    assert proc.stdout == ""
    assert UNEXPANDED_MACRO in proc.stderr
    assert "absolute path" in proc.stderr
    assert not (tmp_path / UNEXPANDED_MACRO).exists(), "must not create a directory named after the literal macro"


# -- FC-52: result serialization and the sensing lock -----------------------------------------------------

class _Tool:
    def __init__(self, result):
        self.result = result

    def get_schema(self):
        return {"description": "test tool", "inputSchema": {"type": "object", "properties": {}}}

    def execute(self, guard, args):
        return self.result


def _tool_call(capsys, result):
    mcp_server._handle_tool_call(7, {"name": "t", "arguments": {}}, None, {"t": _Tool(result)})
    response = json.loads(capsys.readouterr().out.strip())
    return response["result"]["isError"], response["result"]["content"][0]["text"]


def test_paths_and_sets_in_results_are_serialized_as_text(capsys):
    is_error, text = _tool_call(capsys, {"file": Path("x") / "y.py", "tags": {"only"}})
    assert is_error is False
    payload = json.loads(text)
    assert payload["file"] == str(Path("x") / "y.py")
    assert payload["tags"] == "{'only'}"


def test_unserializable_result_is_a_tool_error(capsys):
    circular = {"name": "loop"}
    circular["self"] = circular
    is_error, text = _tool_call(capsys, circular)
    assert is_error is True
    payload = json.loads(text)
    assert list(payload) == ["error"] and payload["error"].startswith("tool result cannot be serialized: ")


def test_sensing_returns_at_once_when_another_sensing_holds_the_lock(monkeypatch):
    """The sensing thread uses only a non-blocking lock: if the previous sensing run has not finished, this one gives up at once instead of queuing or hanging"""
    import threading

    monkeypatch.setenv("HEADRACE_AUTO_SENSING", "1")
    calls = []

    class _Guard:
        def post_call_sensing_and_sync(self):
            calls.append(1)
            return {"status": "noop"}

    assert mcp_server._sensing_lock.acquire(timeout=5)
    try:
        worker = threading.Thread(target=mcp_server._schedule_post_call_sensing, args=(_Guard(),),
                                  kwargs={"sync": True}, daemon=True)
        worker.start()
        worker.join(timeout=2)
        finished = not worker.is_alive()
    finally:
        mcp_server._sensing_lock.release()
    worker.join(timeout=5)
    assert finished, "synchronous sensing must not wait while the lock is held"
    assert calls == []


def test_sensing_runs_and_releases_the_lock_when_free(monkeypatch):
    monkeypatch.setenv("HEADRACE_AUTO_SENSING", "1")
    calls = []

    class _Guard:
        def post_call_sensing_and_sync(self):
            calls.append(1)
            raise RuntimeError("boom")

    mcp_server._schedule_post_call_sensing(_Guard(), sync=True)
    mcp_server._schedule_post_call_sensing(_Guard(), sync=True)
    assert calls == [1, 1], "the lock must be released after an exception"
    assert not mcp_server._sensing_lock.locked()
