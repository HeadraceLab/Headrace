"""Follow-up tail T8 (a), round four (the ruling of 2026-11-14; review round 2 lens 1, N-1), on the two classes of
headrace.mcp_roots. In a roots session whose roots/list was sent early (a tool call came before
notifications/initialized) and brought no root, the server sends roots/list once more at the first
notifications/initialized, with the fixed id headrace-roots-again. That request is laid over the bookkeeping and is not
part of it: the early request stays the pending one, its late answer binds at once, and every field the bookkeeping
had before holds what it held before for the same input.
Rule 1: the request is sent once, and is live until it is answered or a newer request is sent.
Rule 2: its answer has two effects only: a usable root while no root is bound becomes the extra root; an empty list
        while a root is bound refuses the tool calls (tests/test_mcp_roots_closed.py).
Rule 3: the extra root answers the tool calls the start directory would answer: its guard is built at its first use
        and kept; when it cannot be built it is dropped for the session; it is dropped when the pending request
        brings a root.
Amendment B of 2026-11-14 (rule 5 is withdrawn): a tool call never waits for the request sent again; its root is
        used from the first call after its answer; waiting and give_up are the bookkeeping's own, unchanged."""
import pytest

from headrace import mcp_roots
from _mcp_roots_overlay import (AGAIN, EMPTY, ERROR, NO_ROOT, NO_ROOT_IDS, UNUSABLE, answer, bookkeeping, project,
                                runs_on, session_at)

INITIALIZED, LIST_CHANGED = mcp_roots.ROOTS_INITIALIZED, mcp_roots.ROOTS_LIST_CHANGED
SENT_AGAIN = {"jsonrpc": "2.0", "id": AGAIN, "method": "roots/list"}
EARLY = "headrace-roots-1"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """The home directory is a stub: choose_root compares every root with it"""
    stub = tmp_path / "home"
    stub.mkdir()
    monkeypatch.setenv("HOME", str(stub))
    monkeypatch.setenv("USERPROFILE", str(stub))


@pytest.fixture
def start(tmp_path):
    return project(tmp_path / "start")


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


def _early(session, body=None, given_up=True):
    """The early request of a session, answered with body (None: not answered; then the wait for it has passed)"""
    early = session.roots.ask_before_call()
    assert early["id"] == EARLY
    if body is not None:
        assert session.roots.consume(answer(early, **body))
    elif given_up:
        session.roots.give_up()
    return early


def _asked_again(session, body=None):
    """A session whose early request brought no root (body, or no answer), at notifications/initialized: (the early
    request, the request sent again)"""
    early = _early(session, body)
    again = session.roots.on_notification(INITIALIZED)
    assert again == SENT_AGAIN
    return early, again


# -- Rule 1: the request sent again ----------------------------------------------------------------------------------

@pytest.mark.parametrize("body", [None, EMPTY] + NO_ROOT, ids=["no-answer", "empty-list"] + NO_ROOT_IDS)
def test_the_request_is_sent_again_at_initialized_when_the_early_one_brought_no_root(start, body):
    session, _ = session_at(start)
    _early(session, body)
    before = bookkeeping(session)
    assert session.roots.on_notification(INITIALIZED) == SENT_AGAIN
    # The bookkeeping is as it was but for initialized: the early request is still the pending one when it was not
    # answered, the fixed id is none of the numbered ones, and the next request takes the next number
    assert bookkeeping(session) == {**before, "initialized": True}
    assert session.roots.pending == (None if body is not None else EARLY)
    assert session.roots.on_notification(LIST_CHANGED)["id"] == "headrace-roots-2"


def test_the_request_is_sent_again_while_the_early_one_is_still_waited_for(start):
    session, _ = session_at(start)
    _early(session, given_up=False)
    assert session.roots.on_notification(INITIALIZED) == SENT_AGAIN
    assert session.roots.pending == EARLY and not session.roots._gave_up


def test_no_request_is_sent_again_when_the_early_one_brought_a_root(start, workspace):
    session, _ = session_at(start)
    early = session.roots.ask_before_call()
    assert session.roots.consume(answer(early, workspace))
    assert session.roots.on_notification(INITIALIZED) is None
    assert runs_on(session) == str(workspace)


@pytest.mark.parametrize("body", [None, ERROR, EMPTY], ids=["no-answer", "error", "empty-list"])
def test_no_request_is_sent_again_in_a_session_without_an_early_call(start, body):
    """The first request of such a session is the bookkeeping's own, at notifications/initialized, as before"""
    session, _ = session_at(start)
    first = session.roots.on_notification(INITIALIZED)
    assert first == {"jsonrpc": "2.0", "id": EARLY, "method": "roots/list"}
    if body is not None:
        assert session.roots.consume(answer(first, **body))
    assert session.roots.on_notification(INITIALIZED) is None
    assert session.roots.ask_before_call() is None


@pytest.mark.parametrize("answered", [False, True], ids=["outstanding", "answered"])
def test_no_request_is_sent_again_at_a_second_initialized(start, answered):
    session, _ = session_at(start)
    _, again = _asked_again(session)
    if answered:
        assert session.roots.consume(answer(again, **ERROR))
    assert session.roots.on_notification(INITIALIZED) is None


def test_the_answer_to_the_request_sent_again_is_consumed_once(start, workspace):
    session, _ = session_at(start)
    _, again = _asked_again(session)
    assert session.roots.consume(answer(again, workspace)) is True
    assert session.roots.consume(answer(again, workspace)) is False, "a second answer is not this server's"


def test_a_response_with_the_fixed_id_is_not_this_servers_before_the_request_was_sent(start, workspace):
    session, _ = session_at(start)
    assert session.roots.consume(answer({"id": AGAIN}, workspace)) is False
    early = _early(session)
    assert session.roots.consume(answer({"id": AGAIN}, workspace)) is False
    assert runs_on(session) == str(start) and session.roots.pending == early["id"]


# -- Rules 2 and 3: a usable answer becomes the extra root, which answers where the start directory would ------------

def test_the_root_the_request_sent_again_brings_is_used_by_the_calls_that_follow(start, workspace, logged):
    """N-1 of the review, cases 1 and 2: the guard of that root is built at its first use, on the path as it is
    then, and kept; the bookkeeping still has no root of its own, and its guard is the start directory's"""
    session, builds = session_at(start)
    _, again = _asked_again(session)
    before = bookkeeping(session)
    assert session.roots.consume(answer(again, workspace)) is True
    assert builds.built == [], "nothing is built when the answer arrives"
    assert runs_on(session) == str(workspace)
    assert runs_on(session) == str(workspace)
    assert builds.built == [str(workspace)], "built once, at the first call, and kept"
    assert bookkeeping(session) == before
    assert session.roots.root is None and str(session.guard.project_path) == str(start)
    assert ("info", f"Project: {workspace} (the client's workspace root, from the roots/list sent again)") in logged


@pytest.mark.parametrize("body", [EMPTY] + NO_ROOT, ids=["empty-list"] + NO_ROOT_IDS)
def test_an_answer_to_the_request_sent_again_without_a_root_changes_nothing(start, body):
    session, builds = session_at(start)
    _, again = _asked_again(session, ERROR)
    before = bookkeeping(session)
    assert session.roots.consume(answer(again, **body)) is True
    assert not session.roots.waiting
    assert runs_on(session) == str(start) and builds.built == []
    assert bookkeeping(session) == before


def test_an_answer_to_the_request_sent_again_with_an_error_and_a_result_is_read_as_an_error(start, workspace):
    """T-5 of the acceptance: an answer that carries an error AND a result naming a usable directory is read as
    consume reads the answer to the pending request, as an error: no extra root, the next call is answered by the
    guard of the start directory"""
    session, builds = session_at(start)
    _, again = _asked_again(session, ERROR)
    before = bookkeeping(session)
    both = {**ERROR, **answer(again, workspace)}
    assert "error" in both and "result" in both
    assert session.roots.consume(both) is True
    assert session.roots.extra is None
    assert session.guard_for_call() is session.guard
    assert runs_on(session) == str(start) and builds.built == []
    assert bookkeeping(session) == before


def test_the_start_directory_named_by_the_request_sent_again_is_answered_by_the_guard_in_use(start):
    session, builds = session_at(start)
    _, again = _asked_again(session)
    assert session.roots.consume(answer(again, start))
    assert session.guard_for_call() is session.guard
    assert builds.built == [], "no second guard for the directory of the guard in use"


def test_a_root_whose_guard_cannot_be_built_is_dropped_for_the_session(start, workspace, logged):
    """F-2 of the review: the call is answered as before T8, by the start directory's guard, and so is every later
    call: the root is not tried again when its directory can be read again"""
    session, builds = session_at(start)
    _, again = _asked_again(session)
    assert session.roots.consume(answer(again, workspace))
    builds.broken.add(str(workspace))
    before = bookkeeping(session)
    assert runs_on(session) == str(start)
    assert ("error", f"cannot check {workspace}: PermissionError: not readable; still checking {start}") in logged
    builds.broken.clear()
    assert runs_on(session) == str(start)
    assert builds.built == [str(workspace)], "tried once"
    assert bookkeeping(session) == before


@pytest.mark.parametrize("body", NO_ROOT, ids=NO_ROOT_IDS)
def test_an_answer_to_the_pending_request_without_a_root_keeps_the_extra_root(start, workspace, body, logged):
    session, _ = session_at(start)
    _, again = _asked_again(session, ERROR)
    assert session.roots.consume(answer(again, workspace))
    assert runs_on(session) == str(workspace)
    changed = session.roots.on_notification(LIST_CHANGED)
    del logged[:]
    assert session.roots.consume(answer(changed, **body))
    assert runs_on(session) == str(workspace)
    assert [message.rsplit("; ", 1)[1] for _, message in logged] == [
        f"Headrace keeps checking the root bound before: {workspace}"]


def test_a_usable_answer_to_the_pending_request_drops_the_extra_root(start, workspace, other):
    """From then on every call is the bookkeeping's own: when the guard of its root cannot be built, the guard in
    use answers, which is the start directory's, not the extra root's"""
    session, builds = session_at(start)
    _, again = _asked_again(session, ERROR)
    assert session.roots.consume(answer(again, workspace))
    assert runs_on(session) == str(workspace)
    changed = session.roots.on_notification(LIST_CHANGED)
    assert session.roots.consume(answer(changed, other))
    builds.broken.add(str(other))
    assert runs_on(session) == str(start)
    assert session.roots.root is None
    assert runs_on(session) == str(start)


# -- The early request stays live (RT-1 of the review of the tails) ---------------------------------------------------

def test_a_late_answer_to_the_early_request_binds_at_once(start, workspace, other):
    session, builds = session_at(start)
    early, again = _asked_again(session)
    assert not session.roots.waiting, "no call waits for the request sent again"
    assert session.roots.consume(answer(early, workspace)) is True
    assert session.roots.root == str(workspace)
    assert runs_on(session) == str(workspace)
    # The answer to the request sent again has no effect after it
    assert session.roots.consume(answer(again, other)) is True
    assert runs_on(session) == str(workspace) and session.roots.root == str(workspace)
    assert builds.built == [str(workspace)]


def test_a_root_from_the_request_sent_again_is_not_kept_while_the_early_root_is_bound(start, workspace, other):
    """The early root's guard cannot be built at the call: the guard in use answers (the start directory's), as
    before T8, and not the root the request sent again named after the early root was bound"""
    session, builds = session_at(start)
    early, again = _asked_again(session)
    assert session.roots.consume(answer(early, workspace))
    assert session.roots.consume(answer(again, other))
    builds.broken.add(str(workspace))
    assert runs_on(session) == str(start)
    assert runs_on(session) == str(start)
    assert str(other) not in builds.built


def test_the_early_answer_after_the_usable_answer_to_the_request_sent_again(start, workspace, other):
    """The root of the bookkeeping is used and the extra root is gone, also when that root cannot be built later"""
    session, builds = session_at(start)
    early, again = _asked_again(session)
    assert session.roots.consume(answer(again, other))
    assert runs_on(session) == str(other)
    assert session.roots.consume(answer(early, workspace))
    builds.broken.add(str(workspace))
    assert runs_on(session) == str(start)
    builds.broken.clear()
    assert runs_on(session) == str(start), "the bookkeeping's own result: its root went back to the start directory"
    assert bookkeeping(session)["root"] is None


def test_an_early_answer_without_a_root_leaves_the_request_sent_again_live(start, workspace):
    session, _ = session_at(start)
    early, again = _asked_again(session)
    assert session.roots.consume(answer(early, **UNUSABLE))
    assert runs_on(session) == str(start)
    assert session.roots.consume(answer(again, workspace))
    assert runs_on(session) == str(workspace)


# -- Rule 1: stale after a list_changed --------------------------------------------------------------------------------

def test_the_request_sent_again_is_stale_after_a_list_changed(start, workspace):
    """Its late answer is consumed and has no effect, as the answer to any older request"""
    session, builds = session_at(start)
    _, again = _asked_again(session, ERROR)
    changed = session.roots.on_notification(LIST_CHANGED)
    before = bookkeeping(session)
    assert session.roots.consume(answer(again, workspace)) is True
    assert session.roots.consume(answer(again, workspace)) is False
    assert bookkeeping(session) == before
    assert session.roots.consume(answer(changed, **ERROR))
    assert not session.roots.waiting
    assert runs_on(session) == str(start) and builds.built == []


@pytest.mark.parametrize("body", [None, EMPTY] + NO_ROOT, ids=["no-answer", "empty-list"] + NO_ROOT_IDS)
def test_a_call_never_waits_for_the_request_sent_again(start, body, logged):
    """The request sent again is no reason to wait: waiting is what it was before T8 (the early request's wait is
    over here, or the request is answered), give_up finds nothing to give up, and the call that comes before the
    answer runs on the start directory"""
    session, builds = session_at(start)
    _asked_again(session, body)
    before = bookkeeping(session)
    del logged[:]
    assert not session.roots.waiting
    session.roots.give_up()
    assert logged == [] and bookkeeping(session) == before
    assert runs_on(session) == str(start) and builds.built == []


# -- Amendment B: no call waits for the request sent again -------------------------------------------------------------

def test_the_root_of_the_request_sent_again_is_used_from_the_first_call_after_its_answer(start, workspace):
    session, _ = session_at(start)
    _, again = _asked_again(session, ERROR)
    assert runs_on(session) == str(start), "before the answer: the start directory, as before T8"
    assert session.roots.consume(answer(again, workspace))
    assert runs_on(session) == str(workspace)


def test_the_answer_to_the_request_sent_again_ends_no_wait_for_the_pending_request(start, workspace, logged):
    """The early request is still waited for when notifications/initialized comes (the classes allow that order):
    the wait is the bookkeeping's, the answer to the request sent again releases nothing, and give_up gives up the
    early request as before, with its one log line; the extra root answers the call after that"""
    session, _ = session_at(start)
    _early(session, given_up=False)
    again = session.roots.on_notification(INITIALIZED)
    assert again == SENT_AGAIN and session.roots.waiting
    assert session.roots.consume(answer(again, workspace))
    assert session.roots.waiting, "still waiting for the early request"
    del logged[:]
    session.roots.give_up()
    assert not session.roots.waiting and session.roots._gave_up is True
    assert [message.split(" within ")[0] for _, message in logged] == ["no answer to roots/list"]
    assert runs_on(session) == str(workspace)


def test_a_list_changed_after_the_request_sent_again_is_waited_for_as_before(start):
    session, _ = session_at(start)
    _asked_again(session, ERROR)
    assert not session.roots.waiting
    session.roots.on_notification(LIST_CHANGED)
    assert session.roots.waiting
    session.roots.give_up()
    assert not session.roots.waiting and session.roots._gave_up is True
