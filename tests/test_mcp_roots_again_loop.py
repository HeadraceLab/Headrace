"""Follow-up tail T8 (a), round four (the ruling of 2026-11-14), over the server loop with real directories: what
tests/test_mcp_roots_again.py says of the two classes, as a client sees it. N-1 of review round 2 (lens 1): a client
that does not answer the roots/list sent before notifications/initialized, or answers it without a root, is asked
once more at notifications/initialized, and the calls after its answer run on the root it names then. By
Amendment B of 2026-11-14 no call waits for that request: a call that comes before its answer is answered at once
from the start directory, as before T8, and the calls differ from the server before T8 in two ways only: a call
answered from that root where the start directory answered, and the refusal of tests/test_mcp_roots_closed.py."""
import json
import os
import queue
import shutil
import subprocess
import sys
import time

import pytest

from headrace import mcp_roots, mcp_server
from _mcp_client import INITIALIZED, LIST_CHANGED, Client, call, close_all, initialize, tool_payload
from _mcp_roots_overlay import (AGAIN, EMPTY, ERROR, UNUSABLE, Process, answer, project, server_command,
                                server_environment)

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

SENT_AGAIN = {"jsonrpc": "2.0", "id": AGAIN, "method": "roots/list"}
EARLY = {"jsonrpc": "2.0", "id": "headrace-roots-1", "method": "roots/list"}
PING = {"jsonrpc": "2.0", "id": "ping", "method": "ping"}


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


@pytest.fixture(autouse=True)
def inside(tmp_path, monkeypatch):
    """The home directory is a stub, and a guard is only built inside the test's own directory: a wrong choice of the
    server shows as an error, never as a walk of another directory"""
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
    """The directory the server is started in"""
    root = project(tmp_path / "start")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def waits(monkeypatch):
    """Sets the roots wait (0.3 s to begin with: only the early call's wait has to pass)"""
    def set_wait(seconds):
        monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", seconds)

    set_wait(0.3)
    return set_wait


@pytest.fixture
def logged(monkeypatch):
    lines = []
    record = lambda message, level="info": lines.append((level, message))  # noqa: E731
    monkeypatch.setattr(mcp_roots, "write_log", record)
    return lines


@pytest.fixture
def modes():
    """Makes a directory unreadable (mode 000) or readable again (700); every directory is readable again after the
    test. Skipped where a mode does not keep this user out (an administrator account, a file system without modes)"""
    changed = []

    def set_mode(directory, readable):
        changed.append(directory)
        os.chmod(directory, 0o700 if readable else 0)
        if not readable and os.access(directory, os.R_OK):
            os.chmod(directory, 0o700)
            pytest.skip("a directory of mode 000 is still readable for this user")

    yield set_mode
    for directory in changed:
        if os.path.isdir(directory):
            os.chmod(directory, 0o700)


def _next(client, what, timeout=10.0):
    try:
        return client.recv(timeout=timeout)
    except queue.Empty:
        raise AssertionError(f"the server did not write {what} within {timeout:g} s") from None


def _write(client, id_, name):
    client.send(call(id_, "safe_write", {"file_path": name, "content": "x = 1\n"}))
    return tool_payload(_next(client, f"the answer to the write of {name}"))


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(_next(client, "the answer to enforcement_status"))["project_path"]


def _read_so_far(client):
    """Every line sent so far is handled: the server answers a ping only after them"""
    client.send(PING)
    assert _next(client, "the answer to ping")["id"] == "ping"


def _early_call(client, start, body=None, name="early.py"):
    """initialize, then a write before notifications/initialized: the server asks for the roots at once; the request
    is answered with body, or not at all (then the write runs after the wait); the write lands in the start
    directory. Returns the early request"""
    client.send(initialize())
    assert client.recv()["id"] == 1
    client.send(call(2, "safe_write", {"file_path": name, "content": "x = 1\n"}))
    early = _next(client, "the early roots/list")
    assert early == EARLY
    if body is not None:
        client.send(answer(early, **body))
    assert tool_payload(_next(client, "the answer to the early call"))["success"] is True
    assert (start / name).is_file()
    return early


def _sent_again(client):
    client.send(INITIALIZED)
    again = _next(client, "roots/list again at notifications/initialized", 5)
    assert again == SENT_AGAIN
    return again


# -- N-1: the request sent again and its root ------------------------------------------------------------------------

@pytest.mark.parametrize("body", [None, ERROR, EMPTY, UNUSABLE],
                         ids=["no-answer", "error", "empty-list", "no-usable-root"])
def test_n1_the_calls_after_initialized_run_on_the_root_the_request_sent_again_brings(start, tmp_path, waits, body):
    workspace = project(tmp_path / "workspace")
    client = Client()
    _early_call(client, start, body, name="n1.py")
    again = _sent_again(client)
    client.send(answer(again, workspace))
    assert _bound_to(client, 3) == str(workspace)
    assert _bound_to(client, 4) == str(workspace)
    assert _write(client, 5, "after.py")["success"] is True
    assert (workspace / "after.py").is_file() and not (start / "after.py").exists()
    client.send(INITIALIZED)  # once only
    client.quiet()
    assert client.close() == []


def test_no_request_is_sent_again_when_the_early_one_was_answered_with_a_root(start, tmp_path, waits):
    workspace = project(tmp_path / "workspace")
    client = Client()
    client.send(initialize())
    assert client.recv()["id"] == 1
    client.send(call(2, "enforcement_status"))
    client.send(answer(_next(client, "the early roots/list"), workspace))
    assert tool_payload(_next(client, "the answer to the early call"))["project_path"] == str(workspace)
    client.send(INITIALIZED)
    client.quiet()
    assert _bound_to(client, 3) == str(workspace)
    assert client.close() == []


def test_a_session_without_an_early_call_sends_one_request_as_before(start, tmp_path, waits):
    client = Client()
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    assert _next(client, "the first roots/list") == EARLY
    client.send(INITIALIZED)
    client.quiet()
    assert _bound_to(client, 2) == str(start), "after the wait, on the start directory"
    client.send(INITIALIZED)
    client.quiet()
    assert client.close() == []


# -- RT-1: the early request stays live ------------------------------------------------------------------------------

def test_rt1_a_late_answer_to_the_early_request_binds_although_the_request_was_sent_again(start, tmp_path, waits):
    """The early request stays the pending one: its late answer binds at once. No call waits for the request sent
    again (the wait is set to 30 s here: a call that waited for it would not be answered in time); the answer to
    that request, which comes after the early root was bound, changes nothing"""
    workspace, other = project(tmp_path / "workspace"), project(tmp_path / "other")
    client = Client()
    early = _early_call(client, start)
    again = _sent_again(client)
    waits(30)
    assert _bound_to(client, 3) == str(start), "at once, on the start directory, as before T8"
    client.send(answer(early, workspace))
    assert _write(client, 4, "late.py")["success"] is True
    assert (workspace / "late.py").is_file() and not (start / "late.py").exists()
    client.send(answer(again, other))
    assert _bound_to(client, 5) == str(workspace)
    assert client.close() == []


def test_the_root_of_the_request_sent_again_is_used_from_the_first_call_after_its_answer(start, tmp_path, waits):
    workspace = project(tmp_path / "workspace")
    client = Client()
    _early_call(client, start)
    again = _sent_again(client)
    waits(30)
    assert _bound_to(client, 3) == str(start), "before the answer: at once, on the start directory"
    client.send(answer(again, workspace))
    assert _bound_to(client, 4) == str(workspace)
    assert client.close() == []


def test_held_lc_a_list_changed_and_the_late_early_answer_behind_a_call_are_handled_as_before(start, tmp_path, waits):
    """held_lc of the stop of round four, in one write after the request was sent again: a call, a list_changed,
    and the late answer to the early request. The call is answered at once on the start directory; the list_changed
    is handled at once, so the early request's answer behind it is the answer of an older request and is not used;
    the write that follows waits for the new request and lands in the start directory"""
    workspace = project(tmp_path / "workspace")
    client = Client()
    early = _early_call(client, start)
    _sent_again(client)
    client.send(call(3, "enforcement_status"), LIST_CHANGED, answer(early, workspace))
    assert tool_payload(_next(client, "the answer to call 3"))["project_path"] == str(start)
    assert _next(client, "the roots/list after list_changed")["id"] == "headrace-roots-2"
    assert _write(client, 4, "w.py")["success"] is True
    assert (start / "w.py").is_file() and not (workspace / "w.py").exists()
    assert _bound_to(client, 5) == str(start)
    assert client.close() == []


def test_the_request_sent_again_answered_after_a_list_changed_has_no_effect(start, tmp_path, waits):
    workspace = project(tmp_path / "workspace")
    client = Client()
    _early_call(client, start, ERROR)
    again = _sent_again(client)
    client.send(LIST_CHANGED)
    changed = _next(client, "the roots/list after list_changed")
    assert changed["id"] == "headrace-roots-2"
    client.send(answer(again, workspace), answer(changed, **ERROR))
    assert _bound_to(client, 3) == str(start)
    assert _write(client, 4, "stale.py")["success"] is True
    assert (start / "stale.py").is_file() and not (workspace / "stale.py").exists()
    assert client.close() == []


# -- Amendment B: no second wait ---------------------------------------------------------------------------------------

def test_never_pipelined_the_calls_sent_with_initialized_are_answered_after_one_wait(start, waits, logged):
    """A client that answers no request, with the early call, notifications/initialized and two more calls in one
    write: every call is answered when the early call's wait is over (5 / 5 / 5 seconds with the wait of 5, as
    before T8; 1 here), and the request sent again starts no second wait (one warning; the 5 / 5 / 5 itself is
    pinned under the simulated clock in tests/test_mcp_roots_loop.py, since a wall-clock bound fails under load)"""
    waits(1.0)
    client = Client()
    client.send(initialize())
    assert client.recv()["id"] == 1
    began = time.monotonic()
    client.send(call(2, "enforcement_status"), INITIALIZED, call(3, "enforcement_status"),
                call(4, "safe_write", {"file_path": "w.py", "content": "x = 1\n"}))
    assert _next(client, "the early roots/list") == EARLY
    second = _next(client, "the answer to the early call")
    second_at = time.monotonic() - began
    assert _next(client, "roots/list again at notifications/initialized") == SENT_AGAIN
    third = _next(client, "the answer to the call behind the notification")
    fourth = _next(client, "the answer to the write behind it")
    assert (second["id"], third["id"], fourth["id"]) == (2, 3, 4)
    assert tool_payload(second)["project_path"] == tool_payload(third)["project_path"] == str(start)
    assert tool_payload(fourth)["success"] is True and (start / "w.py").is_file()
    assert second_at >= 0.9, "the early call's wait"
    assert [message.split(";")[0] for level, message in logged if level == "warning"] == [
        "no answer to roots/list within 1 s"]
    assert client.close() == []


def test_the_end_of_input_ends_a_session_whose_request_was_sent_again(tmp_path):
    """In a process of its own, so that a loop that never ends is killed by the time limit: the early call, the
    notification and two calls, then the end of input; every call is answered on the start directory"""
    start = project(tmp_path / "start")
    session = [initialize(), call(2, "enforcement_status"), INITIALIZED, call(3, "enforcement_status"),
               call(4, "safe_write", {"file_path": "w.py", "content": "x = 1\n"})]
    try:
        done = subprocess.run(server_command(30), cwd=str(start), env=server_environment(tmp_path),
                              input="".join(json.dumps(message) + "\n" for message in session).encode("utf-8"),
                              capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        pytest.fail("the server did not end at the end of input")
    assert done.returncode == 0, done.stderr[-2000:]
    written = [json.loads(line) for line in done.stdout.splitlines()]
    assert [message["id"] for message in written] == [1, "headrace-roots-1", 2, AGAIN, 3, 4]
    assert [tool_payload(written[index])["project_path"] for index in (2, 4)] == [str(start), str(start)]
    assert tool_payload(written[5])["success"] is True and (start / "w.py").is_file()


# -- The extra root with directories that change on disk ---------------------------------------------------------------

def test_a_root_removed_after_its_answer_gives_the_error_of_a_removed_root_and_writes_nothing(start, tmp_path, waits):
    """W1 of the acceptance of the second version: the root is chosen when its answer arrives and its guard is built
    at the first call on the path as it is then; a removed root answers as the bookkeeping's own root does when it
    is removed after its answer, and nothing is written anywhere"""
    gone, own = project(tmp_path / "gone"), project(tmp_path / "own")
    client = Client()
    _early_call(client, start)
    client.send(answer(_sent_again(client), gone))
    _read_so_far(client)
    shutil.rmtree(gone)
    by_extra = _write(client, 3, "w.py")
    assert _bound_to(client, 4) == str(gone)
    assert client.close() == []
    client = Client()  # the same with the root of the first request of a session without an early call
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    client.send(answer(_next(client, "the first roots/list"), own))
    _read_so_far(client)
    shutil.rmtree(own)
    by_own = _write(client, 3, "w.py")
    assert by_extra.get("success") is not True
    assert json.dumps(by_extra).replace(str(gone), "<root>") == json.dumps(by_own).replace(str(own), "<root>")
    assert not (start / "w.py").exists() and not gone.exists()


@POSIX_MODES
def test_a_root_that_cannot_be_read_is_dropped_and_not_tried_again_when_it_can_be(start, tmp_path, waits, modes,
                                                                                  logged):
    """F-2 of the review, with a real directory of mode 000: the write lands in the start directory, as before T8,
    and so does the next one although the directory can be read by then"""
    locked = project(tmp_path / "locked")
    modes(locked, readable=False)
    client = Client()
    _early_call(client, start)
    client.send(answer(_sent_again(client), locked))
    assert _write(client, 3, "one.py")["success"] is True
    modes(locked, readable=True)
    assert _write(client, 4, "two.py")["success"] is True
    assert _bound_to(client, 5) == str(start)
    assert (start / "one.py").is_file() and (start / "two.py").is_file()
    assert not (locked / "one.py").exists() and not (locked / "two.py").exists()
    assert sum(message.startswith(f"cannot check {locked}: ") for _, message in logged) == 1
    assert client.close() == []


@POSIX_MODES
def test_after_a_root_of_the_pending_request_the_calls_are_the_bookkeepings_own(start, tmp_path, waits, modes):
    """The extra root is in use; a list_changed is answered with a root that cannot be read: the write lands where
    it landed before T8, in the start directory (the guard in use of the bookkeeping), not in the extra root"""
    proj_a, locked = project(tmp_path / "projA"), project(tmp_path / "locked")
    modes(locked, readable=False)
    client = Client()
    _early_call(client, start)
    client.send(answer(_sent_again(client), proj_a))
    assert _bound_to(client, 3) == str(proj_a)
    client.send(LIST_CHANGED)
    client.send(answer(_next(client, "the roots/list after list_changed"), locked))
    assert _write(client, 4, "w.py")["success"] is True
    assert (start / "w.py").is_file() and not (proj_a / "w.py").exists()
    assert _bound_to(client, 5) == str(start)
    assert client.close() == []


@POSIX_MODES
def test_case_start_the_start_directory_named_in_other_letters_then_made_unreadable(tmp_path, modes):
    """case_start of the acceptance of the second version, in a process of its own (its start directory changes
    mode): the extra root projA is in use; a list_changed is answered with the start directory in capital letters,
    which is the bookkeeping's choice; the start directory becomes unreadable; the write is the bookkeeping's (its
    guard of the start directory: nothing is written), not a write into projA"""
    start, proj_a, upper = project(tmp_path / "start"), project(tmp_path / "projA"), tmp_path / "START"
    if not upper.is_dir():
        pytest.skip("this volume tells the letter case of names apart")
    server = Process(start, tmp_path, wait_seconds=0.3)
    try:
        server.send(initialize())
        assert server.recv()["id"] == 1
        server.send(call(2, "enforcement_status"), INITIALIZED)
        assert server.recv() == EARLY
        assert tool_payload(server.recv())["project_path"] == str(start)
        again = server.recv()
        assert again == SENT_AGAIN
        server.send(answer(again, proj_a), call(3, "enforcement_status"))
        assert tool_payload(server.recv())["project_path"] == str(proj_a)
        server.send(LIST_CHANGED)
        server.send(answer(server.recv(), upper), PING)
        assert server.recv()["id"] == "ping"
        modes(start, readable=False)
        server.send(call(4, "safe_write", {"file_path": "w.py", "content": "x = 1\n"}))
        written = tool_payload(server.recv())
        modes(start, readable=True)
        assert written.get("success") is not True, written
        assert not (proj_a / "w.py").exists() and not (start / "w.py").exists()
        server.send(call(5, "enforcement_status"), call(6, "safe_write", {"file_path": "w2.py", "content": "x = 1\n"}))
        assert tool_payload(server.recv())["project_path"] == str(start)
        assert tool_payload(server.recv())["success"] is True
        assert (start / "w2.py").is_file() and not (proj_a / "w2.py").exists()
        assert server.close() == 0
    finally:
        server.close()
