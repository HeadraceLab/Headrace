"""Ruling R8-2 of the follow-up round (2026-11-13): once a root is bound, a later roots/list (asked after a
list_changed) that brings no usable answer (no answer within the wait, an error, no usable root, a root whose guard
cannot be built) leaves the binding as it is. Only the first ask falls back to the start directory."""
import pytest

from _mcp_client import INITIALIZED, LIST_CHANGED, Client, call, close_all, initialize, roots_answer, tool_payload


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def start(tmp_path, monkeypatch):
    root = _project(tmp_path / "start")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def logged(monkeypatch):
    from headrace import mcp_roots, mcp_server
    lines = []
    record = lambda message, level="info": lines.append((level, message))  # noqa: E731
    monkeypatch.setattr(mcp_roots, "write_log", record)
    monkeypatch.setattr(mcp_server, "write_log", record)
    return lines


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(client.recv(timeout=10))["project_path"]


def _bound_then_asked_again(client, root):
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    first = client.recv()
    client.send(roots_answer(first, root))
    assert _bound_to(client, "bound") == str(root)
    client.send(LIST_CHANGED)
    second = client.recv()
    assert second["method"] == "roots/list" and second["id"] != first["id"]
    return second


def _warnings(logged):
    return [message for level, message in logged if level in ("warning", "error")]


def test_no_answer_to_a_later_ask_keeps_the_bound_root(start, tmp_path, monkeypatch, logged):
    from headrace import mcp_roots
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 1.0)
    workspace = _project(tmp_path / "workspace")
    client = Client()
    _bound_then_asked_again(client, workspace)
    client.send(call(2, "safe_write", {"file_path": "w5.py", "content": "x = 1\n"}))
    assert tool_payload(client.recv(timeout=5))["success"] is True
    assert (workspace / "w5.py").is_file() and not (start / "w5.py").exists()
    assert _bound_to(client, 3) == str(workspace)
    assert _warnings(logged) == [
        f"no answer to roots/list within 1 s; Headrace keeps checking the root bound before until the answer comes: "
        f"{workspace}"]
    client.close()


@pytest.mark.parametrize("answer,reason", [
    ({"error": {"code": -32603, "message": "internal"}}, "the client answered roots/list with an error: internal"),
    ({"result": {"roots": [{"uri": "https://example.com/repo"}]}},
     "none of its 1 root is an existing local directory given as a file:// URI"),
    ({"result": {}}, "the answer to roots/list has no roots list"),
], ids=["error", "no-usable-root", "no-roots-list"])
def test_an_unusable_later_answer_keeps_the_bound_root(start, tmp_path, logged, answer, reason):
    workspace = _project(tmp_path / "workspace")
    client = Client()
    second = _bound_then_asked_again(client, workspace)
    client.send({"jsonrpc": "2.0", "id": second["id"], **answer})
    assert _bound_to(client, 2) == str(workspace)
    assert _warnings(logged) == [
        f"the client's workspace roots are not used ({reason}); Headrace keeps checking the root bound before: "
        f"{workspace}"]
    client.close()


def test_a_later_root_that_cannot_be_built_keeps_the_bound_root_and_is_logged_once(start, tmp_path, monkeypatch,
                                                                                    logged):
    from headrace import mcp_server
    workspace = _project(tmp_path / "workspace")
    broken = _project(tmp_path / "broken")
    build = mcp_server._guard_at

    def guard_at(path):
        if str(path) == str(broken):
            raise PermissionError("not readable")
        return build(path)

    monkeypatch.setattr(mcp_server, "_guard_at", guard_at)
    client = Client()
    second = _bound_then_asked_again(client, workspace)
    client.send(roots_answer(second, broken))
    client.send(call(2, "safe_write", {"file_path": "x1.py", "content": "x = 1\n"}))
    assert tool_payload(client.recv())["success"] is True
    assert (workspace / "x1.py").is_file()
    assert _bound_to(client, 3) == str(workspace)
    assert _warnings(logged) == [
        f"cannot check {broken}: PermissionError: not readable; still checking {workspace}"]
    client.close()


def test_a_first_root_that_cannot_be_built_keeps_the_start_directory(start, tmp_path, monkeypatch, logged):
    from headrace import mcp_server
    broken = _project(tmp_path / "broken")
    build = mcp_server._guard_at
    monkeypatch.setattr(mcp_server, "_guard_at",
                        lambda path: (_ for _ in ()).throw(OSError("gone")) if str(path) == str(broken) else build(path))
    client = Client()
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    client.send(roots_answer(client.recv(), broken))
    assert _bound_to(client, 2) == str(start)
    assert _bound_to(client, 3) == str(start)
    assert _warnings(logged) == [f"cannot check {broken}: OSError: gone; still checking {start}"]
    client.close()
