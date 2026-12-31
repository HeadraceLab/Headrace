"""Follow-up tail T8 (b), round four (the ruling of 2026-11-14; review round 2 lens 1, N-3). Rule 4: when a live
answer to roots/list (to the pending request, or to the request sent again at notifications/initialized) is an
answered empty list while a root is bound (the bookkeeping's root, or the extra root of the request sent again), the
client says that no folder is open: every tool call is answered with the error "the client reports no open workspace
root: open a folder, or set HEADRACE_PROJECT" until an answer to the pending request brings a usable root. No answer,
an error and a list without a usable root keep the refusal; with nothing bound an empty list changes nothing; the
answer of a stale request does nothing. The refusal changes no field of the bookkeeping: a refused call still builds
the guard the bookkeeping would build."""
import os
import queue

import pytest

from headrace import mcp_roots, mcp_server
from _mcp_client import INITIALIZED, LIST_CHANGED, Client, call, close_all, initialize, tool_payload
from _mcp_roots_overlay import (AGAIN, EMPTY, ERROR, NO_ROOT, NO_ROOT_IDS, REFUSAL, answer, bookkeeping, project,
                                runs_on, session_at)

SENT_AGAIN = {"jsonrpc": "2.0", "id": AGAIN, "method": "roots/list"}
NOT_USED = ("the client's workspace roots are not used (none of its 0 roots is an existing local directory given as "
            "a file:// URI); ")
STILL_REFUSED = "tool calls are refused until an answer brings a usable root"


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


@pytest.fixture(autouse=True)
def inside(tmp_path, monkeypatch):
    """The home directory is a stub, and a guard is only built inside the test's own directory"""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    build = mcp_server._guard_at

    def guard_at(path):
        if not os.path.realpath(path).startswith(os.path.realpath(tmp_path) + os.sep):
            raise RuntimeError("refused by the test: outside the test's directory")
        return build(path)

    monkeypatch.setattr(mcp_server, "_guard_at", guard_at)


@pytest.fixture
def start(tmp_path, monkeypatch):
    root = project(tmp_path / "start")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def workspace(tmp_path):
    return project(tmp_path / "workspace")


@pytest.fixture
def other(tmp_path):
    return project(tmp_path / "other")


@pytest.fixture
def logged(monkeypatch):
    lines = []
    monkeypatch.setattr(mcp_roots, "write_log", lambda message, level="info": lines.append((level, message)))
    return lines


@pytest.fixture
def brief_wait(monkeypatch):
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 0.3)


# -- On the two classes ------------------------------------------------------------------------------------------------

def _bound(session, root):
    """The first request of the session, at notifications/initialized, answered with root; a call ran on it"""
    first = session.roots.on_notification(mcp_roots.ROOTS_INITIALIZED)
    assert session.roots.consume(answer(first, root))
    assert runs_on(session) == str(root)


def _changed(session, *paths, **body):
    """A list_changed and the answer to its request: the directories, or body (nothing: an empty list)"""
    request = session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)
    assert session.roots.consume(answer(request, *paths, **body)) is True
    return request


def _refused(session):
    """Whether a tool call is refused now; the statements of the bookkeeping run first, as in the server"""
    session.guard_for_call()
    return getattr(session.roots, "closed", False)


def _early_unanswered_and_again(session):
    early = session.roots.ask_before_call()
    session.roots.give_up()
    again = session.roots.on_notification(mcp_roots.ROOTS_INITIALIZED)
    assert again == SENT_AGAIN
    return early, again


def test_an_empty_list_while_a_root_is_bound_refuses_the_calls_and_changes_no_field(start, workspace, logged):
    session, builds = session_at(start)
    _bound(session, workspace)
    request = session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)
    before = bookkeeping(session)
    del logged[:]
    assert session.roots.consume(answer(request)) is True
    assert _refused(session)
    # The bookkeeping took the answer as it takes any answer without a root: the request is answered, the root stays
    assert bookkeeping(session) == {**before, "pending": None, "sent": []}
    assert session.roots.root == str(workspace) and builds.built == [str(workspace)]
    assert logged == [("warning", NOT_USED + STILL_REFUSED)]


def test_the_refusal_lasts_until_the_pending_request_brings_a_usable_root(start, workspace, other, logged,
                                                                         monkeypatch):
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 1.0)
    session, _ = session_at(start)
    _bound(session, workspace)
    _changed(session)
    for body in NO_ROOT + [EMPTY]:
        _changed(session, **body)
        assert _refused(session), body
        assert logged[-1][1].endswith("; " + STILL_REFUSED)
    session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)  # never answered
    session.roots.give_up()
    assert _refused(session)
    assert logged[-1] == ("warning", "no answer to roots/list within 1 s; " + STILL_REFUSED)
    _changed(session, other)
    assert not _refused(session)
    assert runs_on(session) == str(other)


@pytest.mark.parametrize("body", NO_ROOT + [EMPTY], ids=NO_ROOT_IDS + ["empty-list"])
def test_an_answer_without_a_root_keeps_the_refusal(start, workspace, body):
    session, _ = session_at(start)
    _bound(session, workspace)
    _changed(session)
    before = bookkeeping(session)
    _changed(session, **body)
    assert _refused(session)
    assert bookkeeping(session) == {**before, "next_number": before["next_number"] + 1}


def test_an_empty_list_with_nothing_bound_changes_nothing(start):
    """The first answer of a session, and every later one while no root is bound: the start directory, as before"""
    session, builds = session_at(start)
    first = session.roots.on_notification(mcp_roots.ROOTS_INITIALIZED)
    assert session.roots.consume(answer(first))
    assert not _refused(session) and runs_on(session) == str(start)
    _changed(session)
    assert not _refused(session) and runs_on(session) == str(start)
    assert builds.built == []


def test_an_empty_answer_to_the_request_sent_again_with_nothing_bound_changes_nothing(start):
    session, _ = session_at(start)
    early, again = _early_unanswered_and_again(session)
    assert session.roots.consume(answer(again))
    assert not _refused(session)
    assert session.roots.consume(answer(early))
    assert not _refused(session) and runs_on(session) == str(start)


@pytest.mark.parametrize("call_between", [False, True], ids=["answers-together", "call-between"])
def test_an_empty_answer_to_the_request_sent_again_while_the_early_root_is_bound_refuses(start, workspace,
                                                                                         call_between, logged):
    session, _ = session_at(start)
    early, again = _early_unanswered_and_again(session)
    assert session.roots.consume(answer(early, workspace))
    if call_between:
        assert runs_on(session) == str(workspace)
    before = bookkeeping(session)
    del logged[:]
    assert session.roots.consume(answer(again)) is True
    assert _refused(session)
    assert logged[0] == ("warning", NOT_USED + STILL_REFUSED)
    assert bookkeeping(session) == {**before, "guard": str(workspace)}


@pytest.mark.parametrize("call_between", [False, True], ids=["answers-together", "call-between"])
def test_an_empty_answer_to_the_early_request_while_the_extra_root_is_bound_refuses(start, workspace, call_between):
    session, _ = session_at(start)
    early, again = _early_unanswered_and_again(session)
    assert session.roots.consume(answer(again, workspace))
    if call_between:
        assert runs_on(session) == str(workspace)
    assert session.roots.consume(answer(early)) is True
    assert _refused(session)
    assert session.roots.extra is None, "the extra root is dropped when the calls are refused"
    assert bookkeeping(session)["root"] is None and bookkeeping(session)["guard"] == str(start)


def test_an_empty_answer_after_a_list_changed_while_the_extra_root_is_in_use_refuses(start, workspace, other):
    session, builds = session_at(start)
    _, again = _early_unanswered_and_again(session)
    assert session.roots.consume(answer(again, workspace))
    assert runs_on(session) == str(workspace)
    _changed(session)
    assert _refused(session)
    # A root of the pending request ends the refusal; the calls are the bookkeeping's own from then on
    _changed(session, other)
    builds.broken.add(str(other))
    assert not _refused(session)
    assert runs_on(session) == str(start)


def test_the_empty_answer_of_an_older_request_does_nothing(start, workspace):
    session, _ = session_at(start)
    _bound(session, workspace)
    older = session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)
    session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)
    assert session.roots.consume(answer(older)) is True
    session.roots.give_up()
    assert not _refused(session) and runs_on(session) == str(workspace)


def test_the_empty_answer_of_the_stale_request_sent_again_does_nothing(start, workspace):
    session, _ = session_at(start)
    early, again = _early_unanswered_and_again(session)
    assert session.roots.consume(answer(early, workspace))
    newer = session.roots.on_notification(mcp_roots.ROOTS_LIST_CHANGED)
    assert session.roots.consume(answer(again)) is True
    assert session.roots.consume(answer(newer, **ERROR))
    assert not _refused(session) and runs_on(session) == str(workspace)


@pytest.mark.parametrize("buildable", [True, False], ids=["built", "cannot-be-built"])
def test_a_refused_call_still_builds_the_guard_the_bookkeeping_would_build(start, workspace, other, buildable):
    """The root moved to another directory, then the empty list came, and no call ran between: the refused call
    builds the guard of that directory, or falls back to the guard in use and keeps the binding with it, exactly as
    the call did before T8"""
    session, builds = session_at(start)
    _bound(session, workspace)
    _changed(session, other)
    _changed(session)
    if not buildable:
        builds.broken.add(str(other))
    assert builds.built == [str(workspace)]
    assert _refused(session)
    assert builds.built == [str(workspace), str(other)]
    in_use = other if buildable else workspace
    assert str(session.guard.project_path) == str(in_use) and session.roots.root == str(in_use)
    assert _refused(session)
    assert builds.built == [str(workspace), str(other)]


def test_f3_a_usable_root_whose_guard_cannot_be_built_ends_the_refusal_on_the_guard_in_use(start, workspace, other):
    """F-3 of the review, left as it was before T8 on purpose: the answer brings a usable root, so the refusal
    ends; its guard cannot be built, so the guard in use answers"""
    session, builds = session_at(start)
    _bound(session, workspace)
    _changed(session)
    assert _refused(session)
    builds.broken.add(str(other))
    _changed(session, other)
    assert not _refused(session)
    assert runs_on(session) == str(workspace)


# -- Over the server loop ----------------------------------------------------------------------------------------------

def _next(client, what, timeout=10.0):
    try:
        return client.recv(timeout=timeout)
    except queue.Empty:
        raise AssertionError(f"the server did not write {what} within {timeout:g} s") from None


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(_next(client, "the answer to enforcement_status"))["project_path"]


def _first_bound(client, root):
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    client.send(answer(_next(client, "the first roots/list"), root))
    assert _bound_to(client, "bound") == str(root)


def _asked_after_list_changed(client):
    client.send(LIST_CHANGED)
    request = _next(client, "the roots/list after list_changed")
    assert request["method"] == "roots/list"
    return request


def _is_refused(client, id_, name="safe_write", arguments=None):
    client.send(call(id_, name, arguments if arguments is not None else {"file_path": "w.py", "content": "x = 1\n"}))
    response = _next(client, "the answer to a refused call")
    assert response["id"] == id_ and response["result"]["isError"] is True, response
    assert tool_payload(response) == {"error": REFUSAL}
    assert response["result"]["content"] == [{"type": "text", "text": '{\n  "error": "' + REFUSAL + '"\n}'}]


def test_an_empty_list_after_a_bound_root_refuses_every_call_until_a_usable_root_comes(start, workspace, other,
                                                                                       brief_wait):
    client = Client()
    _first_bound(client, workspace)
    client.send(answer(_asked_after_list_changed(client)))  # no roots: the folder was closed
    _is_refused(client, 2)
    _is_refused(client, 3, "enforcement_status", {})
    _is_refused(client, 4, "check_file", {"file_path": "app.py", "unknown": 1})
    for number, body in enumerate([ERROR, {"result": {"roots": [{"uri": "https://example.com/repo"}]}}]):
        client.send(answer(_asked_after_list_changed(client), **body))
        _is_refused(client, 5 + number)
    _asked_after_list_changed(client)  # never answered: the call waits, and is refused
    _is_refused(client, 7)
    assert not (workspace / "w.py").exists() and not (start / "w.py").exists()
    client.send(answer(_asked_after_list_changed(client), other))
    assert _bound_to(client, 8) == str(other)
    client.send(call(9, "safe_write", {"file_path": "w.py", "content": "x = 1\n"}))
    assert tool_payload(_next(client, "the answer to the write"))["success"] is True
    assert (other / "w.py").is_file() and not (workspace / "w.py").exists()
    assert client.close() == []


def test_an_empty_list_before_any_root_keeps_the_start_directory(start):
    client = Client()
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    client.send(answer(_next(client, "the first roots/list")))
    assert _bound_to(client, 2) == str(start)
    client.send(answer(_asked_after_list_changed(client)))
    assert _bound_to(client, 3) == str(start)
    assert client.close() == []


def _early_unanswered(client, start):
    """initialize, a call and notifications/initialized in one write; the early request is not answered within the
    wait: (the early request, the request sent again)"""
    client.send(initialize(), call(2, "enforcement_status"), INITIALIZED)
    assert client.recv()["id"] == 1
    early = _next(client, "the early roots/list")
    assert tool_payload(_next(client, "the answer to the early call"))["project_path"] == str(start)
    again = _next(client, "roots/list again at notifications/initialized", 5)
    assert again == SENT_AGAIN
    return early, again


def test_the_request_sent_again_answered_with_an_empty_list_after_the_early_root_refuses(start, workspace,
                                                                                         brief_wait):
    client = Client()
    early, again = _early_unanswered(client, start)
    client.send(answer(early, workspace))
    assert _bound_to(client, 3) == str(workspace)
    client.send(answer(again))
    _is_refused(client, 4)
    assert not (workspace / "w.py").exists() and not (start / "w.py").exists()
    assert client.close() == []


def test_an_empty_list_while_the_root_of_the_request_sent_again_is_in_use_refuses(start, workspace, brief_wait):
    client = Client()
    _, again = _early_unanswered(client, start)
    client.send(answer(again, workspace))
    assert _bound_to(client, 3) == str(workspace)
    client.send(answer(_asked_after_list_changed(client)))
    _is_refused(client, 4)
    assert not (workspace / "w.py").exists() and not (start / "w.py").exists()
    assert client.close() == []


def test_while_refused_the_other_requests_are_answered_as_before(start, workspace):
    """A call the protocol refuses (an unknown tool, arguments that are no object) gets its JSON-RPC error; the tool
    list and ping are answered"""
    client = Client()
    _first_bound(client, workspace)
    client.send(answer(_asked_after_list_changed(client)))
    client.send(call(2, "nosuch"), {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                    "params": {"name": "check_file", "arguments": [1]}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 5, "method": "ping"})
    assert client.recv()["error"] == {"code": -32602, "message": "unknown tool: nosuch"}
    assert client.recv()["error"] == {"code": -32602, "message": "arguments must be an object"}
    assert len(client.recv()["result"]["tools"]) > 5
    assert client.recv() == {"jsonrpc": "2.0", "id": 5, "result": {}}
    _is_refused(client, 6)
    assert client.close() == []


def test_a_refused_call_leaves_the_guard_of_the_bookkeeping_where_it_would_be(start, workspace, other):
    client = Client()
    _first_bound(client, workspace)
    client.send(answer(_asked_after_list_changed(client), other))
    client.send(answer(_asked_after_list_changed(client)))
    _is_refused(client, 2)
    session = mcp_server._session
    assert str(session.guard.project_path) == str(other) and session.roots.root == str(other)
    client.send(answer(_asked_after_list_changed(client), workspace))
    assert _bound_to(client, 3) == str(workspace)
    assert client.close() == []


@pytest.mark.parametrize("case", ["headrace_project_set", "no_roots_declared"])
def test_a_session_without_client_roots_is_as_before(start, workspace, monkeypatch, case):
    """No request is sent again, and a response with an id of the roots requests is not this server's: nothing is
    refused, and the project stays the one of the session"""
    if case == "headrace_project_set":
        monkeypatch.setenv("HEADRACE_PROJECT", str(workspace))
    where = workspace if case == "headrace_project_set" else start
    client = Client()
    client.send(initialize(roots=case == "headrace_project_set"))
    assert client.recv()["id"] == 1
    assert _bound_to(client, 2) == str(where)
    client.send(INITIALIZED, LIST_CHANGED)
    client.quiet()
    for id_ in (AGAIN, "headrace-roots-1"):
        client.send({"jsonrpc": "2.0", "id": id_, "result": {"roots": []}})
    assert _bound_to(client, 3) == str(where)
    client.send(call(4, "safe_write", {"file_path": "w.py", "content": "x = 1\n"}))
    assert tool_payload(client.recv())["success"] is True and (where / "w.py").is_file()
    assert client.close() == []


def test_the_texts_of_the_request_and_the_refusal():
    assert mcp_roots.AGAIN_REQUEST_ID == AGAIN
    assert mcp_roots.NO_OPEN_ROOT == REFUSAL
