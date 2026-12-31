"""Rulings R8-4, R8-5 and R8-10 of the follow-up round (2026-11-13): in a roots session (HEADRACE_PROJECT unset, the
client declared the roots capability) no tool call runs before the roots answer or the end of ruling 7's wait.
Whether a line waits is decided on the parsed message, never on the text of the line (R8-4); every call read while
a roots answer is outstanding waits for it, also the calls after a list_changed (R8-5); a call before
notifications/initialized makes the server ask for the roots at that moment (R8-10)."""
import json
import time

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
    """The directory the server is started in"""
    root = _project(tmp_path / "start")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def workspace(tmp_path):
    return _project(tmp_path / "workspace")


@pytest.fixture
def logged(monkeypatch):
    from headrace import mcp_roots
    lines = []
    monkeypatch.setattr(mcp_roots, "write_log", lambda message, level="info": lines.append((level, message)))
    return lines


def _asked(client):
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    request = client.recv()
    assert request["method"] == "roots/list"
    return request


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(client.recv())["project_path"]


def _status_line(id_):
    return json.dumps(call(id_, "enforcement_status"))


# -- R8-4: the parsed message decides, not the text of the line ------------------------------------------------------

@pytest.mark.parametrize("before,after", [("\f", ""), ("\v", ""), (" ", ""), ("\x1c", ""), ("", " ")],
                         ids=["form-feed", "vertical-tab", "no-break-space", "file-separator", "line-separator-after"])
def test_a_call_with_unicode_whitespace_around_it_waits_for_the_roots_answer(start, workspace, before, after):
    client = Client()
    request = _asked(client)
    client.send(before + _status_line(2) + after)
    client.quiet(0.5)
    client.send(roots_answer(request, workspace))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(workspace)
    client.close()


def test_a_batch_with_the_roots_answer_and_a_call_is_answered_without_the_wait(start, workspace, logged):
    client = Client()
    request = _asked(client)
    began = time.monotonic()
    client.send([roots_answer(request, workspace), call(2, "enforcement_status")])
    answer = client.recv(timeout=3)
    assert time.monotonic() - began < 3
    assert [tool_payload(item)["project_path"] for item in answer] == [str(workspace)]
    assert [message for level, message in logged if level == "warning"] == []
    client.close()


def test_a_batch_with_a_call_before_the_roots_answer_is_answered_on_the_answered_root(start, workspace):
    client = Client()
    request = _asked(client)
    client.send([call(2, "enforcement_status"), roots_answer(request, workspace)])
    answer = client.recv(timeout=3)
    assert [tool_payload(item)["project_path"] for item in answer] == [str(workspace)]
    client.close()


# -- R8-5: every call read while a roots answer is outstanding waits, also after a list_changed ----------------------

def test_a_call_held_behind_a_list_changed_waits_for_the_new_answer(start, tmp_path, workspace):
    other = _project(tmp_path / "other")
    client = Client()
    first = _asked(client)
    client.send(call(2, "enforcement_status"), LIST_CHANGED, call(3, "enforcement_status"))
    client.quiet(0.3)
    client.send(roots_answer(first, workspace))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(workspace)
    second = client.recv(timeout=2)
    assert second["method"] == "roots/list" and second["id"] != first["id"]
    client.quiet(0.5)  # the call after the list_changed waits for the answer to the second request
    client.send(roots_answer(second, other))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(other)
    client.close()


def test_a_batch_with_a_list_changed_and_a_call_waits_for_the_new_answer(start, tmp_path, workspace):
    other = _project(tmp_path / "other")
    client = Client()
    first = _asked(client)
    client.send(roots_answer(first, workspace))
    assert _bound_to(client, 2) == str(workspace)
    client.send([LIST_CHANGED, call(3, "enforcement_status")])
    second = client.recv(timeout=2)
    assert second["method"] == "roots/list"
    client.quiet(0.5)
    client.send(roots_answer(second, other))
    assert [tool_payload(item)["project_path"] for item in client.recv(timeout=2)] == [str(other)]
    client.close()


def test_a_call_after_a_list_changed_waits_for_the_new_answer(start, tmp_path, workspace):
    other = _project(tmp_path / "other")
    client = Client()
    first = _asked(client)
    client.send(roots_answer(first, workspace))
    assert _bound_to(client, 2) == str(workspace)
    client.send(LIST_CHANGED)
    second = client.recv(timeout=2)
    client.send(call(3, "enforcement_status"))
    client.quiet(0.5)
    client.send(roots_answer(second, other))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(other)
    client.close()


# -- R8-10: a call before notifications/initialized asks for the roots and waits ------------------------------------

def test_a_call_before_initialized_asks_for_the_roots_and_waits_for_the_answer(start, workspace):
    client = Client()
    client.send(initialize())
    assert client.recv()["id"] == 1
    client.send(call(2, "safe_write", {"file_path": "early.py", "content": "x = 1\n"}))
    request = client.recv(timeout=2)
    assert request["method"] == "roots/list" and request["id"].startswith("headrace-roots-")
    client.quiet(0.5)
    client.send(roots_answer(request, workspace))
    assert tool_payload(client.recv(timeout=2))["success"] is True
    assert (workspace / "early.py").is_file() and not (start / "early.py").exists()
    client.send(INITIALIZED)  # asked already: no second request
    client.quiet()
    assert _bound_to(client, 3) == str(workspace)
    client.close()


def test_a_call_before_initialized_without_an_answer_runs_after_the_wait(start, monkeypatch, logged):
    from headrace import mcp_roots
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 1.0)
    client = Client()
    client.send(initialize())
    assert client.recv()["id"] == 1
    began = time.monotonic()
    client.send(call(2, "enforcement_status"))
    assert client.recv(timeout=2)["method"] == "roots/list"
    assert tool_payload(client.recv(timeout=5))["project_path"] == str(start)
    assert time.monotonic() - began >= 0.9
    client.close()


def test_a_session_without_roots_still_answers_a_call_before_initialized_at_once(start):
    client = Client()
    client.send(initialize(roots=False), call(2, "enforcement_status"))
    assert client.recv()["id"] == 1
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(start)
    client.close()


def test_a_response_that_is_not_the_roots_answer_releases_nothing(start, workspace):
    """R8-8 (mutant M10 of the review of batch 2)"""
    client = Client()
    request = _asked(client)
    client.send(call(2, "enforcement_status"), {"jsonrpc": "2.0", "id": 99, "result": {}})
    client.quiet(0.5)
    client.send(roots_answer(request, workspace))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(workspace)
    client.close()
