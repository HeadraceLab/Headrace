"""Follow-up tail T8, round four with Amendment B of 2026-11-14: the server LOOP is as it was before T8. The first
ruling of the round made a tool call wait for the roots/list sent again at notifications/initialized; the loop
(headrace.mcp_input) holds every line behind a held call, a list_changed among them, so that wait moved the moment its
request went out and gave other directories than before T8 (slow_lc: a write into the start directory where it had
gone into the root the client named). The amendment: a call never waits for that request, and the root it brings is
used from the first call after its answer. These tests play scripted sessions through the real _RootsWait under a
simulated clock (tests/_mcp_roots_overlay.Loop; the wait is the real 5 seconds, no test waits): when each call is
answered, and from which directory.
The first group gives exactly what the server before T8 gives for the same lines at the same times (no call is
answered from the root of the request sent again in them, and none is refused): they pass on that server too. The
second group has the two differences T8 makes: a call answered from that root, and a call refused."""
import pytest

from headrace import mcp_roots
from _mcp_roots_overlay import AGAIN, EMPTY, ERROR, REFUSAL, Loop, project

INITIALIZED, LIST_CHANGED = mcp_roots.ROOTS_INITIALIZED, mcp_roots.ROOTS_LIST_CHANGED
FIRST, SECOND, THIRD = "headrace-roots-1", "headrace-roots-2", "headrace-roots-3"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    stub = tmp_path / "home"
    stub.mkdir()
    monkeypatch.setenv("HOME", str(stub))
    monkeypatch.setenv("USERPROFILE", str(stub))


@pytest.fixture
def start(tmp_path):
    return str(project(tmp_path / "start"))


@pytest.fixture
def proj_a(tmp_path):
    return str(project(tmp_path / "projA"))


@pytest.fixture
def proj_b(tmp_path):
    return str(project(tmp_path / "projB"))


# -- As before T8: the same lines at the same times give the same answers at the same times ---------------------------

def test_slow_lc_the_write_behind_a_list_changed_lands_in_the_root_a_slow_client_names(monkeypatch, start, proj_a):
    """slow_lc of the stop of round four. The early request is answered with an empty list and the request sent
    again never; a call, then a list_changed, then a write 1.5 s later; the client answers the roots/list that
    follows the list_changed 6 s after it received it. The call is answered at once; the request goes out when the
    list_changed is read; the write, held for it, is answered when the answer comes, 4.5 s into its wait, from
    the root it names"""
    loop = Loop(monkeypatch, start, {FIRST: (0.1, EMPTY), SECOND: (6.0, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(1.0, INITIALIZED)
    loop.call(2.0, 3)
    loop.notify(4.0, LIST_CHANGED)
    loop.call(5.5, 4)
    loop.run()
    assert loop.calls == {2: (0.1, start), 3: (2.0, start), 4: (10.0, proj_a)}
    assert loop.numbered() == [(0.0, FIRST), (4.0, SECOND)]


def test_held_lc_the_late_answer_to_the_early_request_is_stale_after_a_list_changed(monkeypatch, start, proj_a):
    """held_lc of the stop of round four. The early request is answered 6.5 s after it went out, with a root, and
    that is after a call and a list_changed: the list_changed made the early request an older one, so its answer
    is not used, and the call behind it runs on the start directory when its wait for the new request is over"""
    loop = Loop(monkeypatch, start, {FIRST: (6.5, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(5.2, INITIALIZED)
    loop.call(5.5, 3)
    loop.notify(6.0, LIST_CHANGED)
    loop.call(7.0, 4)
    loop.run()
    assert loop.calls == {2: (5.0, start), 3: (5.5, start), 4: (12.0, start)}
    assert loop.numbered() == [(0.0, FIRST), (6.0, SECOND)]
    assert loop.session.roots.root is None


def test_never_pipelined_every_call_is_answered_when_the_early_calls_wait_is_over(monkeypatch, start):
    """A client that answers nothing, with the early call, notifications/initialized and two more calls in one
    write: 5 / 5 / 5 seconds"""
    loop = Loop(monkeypatch, start)
    loop.call(0.0, 2)
    loop.notify(0.0, INITIALIZED)
    loop.call(0.0, 3)
    loop.call(0.0, 4)
    loop.run()
    assert loop.calls == {2: (5.0, start), 3: (5.0, start), 4: (5.0, start)}
    assert loop.numbered() == [(0.0, FIRST)]


def test_a_second_list_changed_before_the_answer_to_the_first(monkeypatch, start, proj_a, proj_b):
    """From the loop walk of round four: notifications/initialized, a call and a list_changed are read while the
    early call waits; the request for the list_changed goes out when that wait is over and is answered with projB
    before the early request is answered with projA (stale by then); a second list_changed is never answered: the
    two calls behind it wait their 5 seconds and run on projB"""
    loop = Loop(monkeypatch, start, {FIRST: (8.85, [proj_a]), SECOND: (3.57, [proj_b])})
    loop.call(0.0, 2)
    loop.notify(0.34, INITIALIZED)
    loop.call(1.64, 3)
    loop.notify(2.9, LIST_CHANGED)
    loop.notify(10.73, LIST_CHANGED)
    loop.call(11.44, 4)
    loop.call(11.66, 5)
    loop.run()
    assert loop.calls == {2: (5.0, start), 3: (5.0, start), 4: (16.44, proj_b), 5: (16.44, proj_b)}
    assert loop.numbered() == [(0.0, FIRST), (5.0, SECOND), (10.73, THIRD)]


def test_the_answer_to_the_request_sent_again_releases_no_call_held_for_a_newer_request(monkeypatch, start, proj_a,
                                                                                         proj_b):
    """From the loop walk: the request sent again is answered (with projB) after a list_changed, while a call is
    held for the request the list_changed made: the answer is that of an older request, it releases nothing and
    delays nothing; the call is answered when the newer request is, from its root"""
    loop = Loop(monkeypatch, start, {FIRST: (0.1, ERROR), AGAIN: (3.0, [proj_b]), SECOND: (4.0, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(1.0, INITIALIZED)
    loop.notify(2.0, LIST_CHANGED)
    loop.call(3.0, 3)
    loop.call(9.0, 4)
    loop.run()
    assert loop.calls == {2: (0.1, start), 3: (6.0, proj_a), 4: (9.0, proj_a)}
    assert loop.numbered() == [(0.0, FIRST), (2.0, SECOND)]


def test_a_slow_answer_to_a_list_changed_after_calls_that_ran_on_the_start_directory(monkeypatch, start, proj_a):
    """From the loop walk: the early request is answered with an empty list; much later notifications/initialized,
    a call, a list_changed, a call that waits its 5 seconds for the new request, and after the answer (12.95 s
    after the request) a call on the root it names"""
    loop = Loop(monkeypatch, start, {FIRST: (0.2, EMPTY), SECOND: (12.95, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(8.29, INITIALIZED)
    loop.call(12.17, 3)
    loop.notify(12.69, LIST_CHANGED)
    loop.call(13.98, 4)
    loop.call(25.9, 5)
    loop.run()
    assert loop.calls == {2: (0.2, start), 3: (12.17, start), 4: (18.98, start), 5: (25.9, proj_a)}
    assert loop.numbered() == [(0.0, FIRST), (12.69, SECOND)]


# -- The two differences T8 makes ------------------------------------------------------------------------------------

def test_the_request_goes_out_again_when_initialized_is_handled_and_no_call_waits_for_it(monkeypatch, start, proj_a):
    """The call that comes before the answer is answered at once from the start directory, the first call after
    the answer from the root it brought, at once too"""
    loop = Loop(monkeypatch, start, {FIRST: (0.1, ERROR), AGAIN: (2.0, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(1.0, INITIALIZED)
    loop.call(2.0, 3)
    loop.call(3.5, 4)
    loop.call(3.6, 5)
    loop.run()
    assert loop.sent == [(0.0, FIRST), (1.0, AGAIN)]
    assert loop.calls == {2: (0.1, start), 3: (2.0, start), 4: (3.5, proj_a), 5: (3.6, proj_a)}
    assert loop.builds.built == [proj_a]


def test_the_request_sent_again_behind_a_held_early_call_goes_out_when_the_wait_is_over(monkeypatch, start, proj_a):
    """The notification is read while the early call waits and is handled after it; the calls behind it run at
    once, on the start directory, and the call after the answer on its root"""
    loop = Loop(monkeypatch, start, {AGAIN: (0.5, [proj_a])})
    loop.call(0.0, 2)
    loop.notify(0.0, INITIALIZED)
    loop.call(0.0, 3)
    loop.call(6.0, 4)
    loop.run()
    assert loop.sent == [(0.0, FIRST), (5.0, AGAIN)]
    assert loop.calls == {2: (5.0, start), 3: (5.0, start), 4: (6.0, proj_a)}


def test_an_empty_list_after_a_bound_root_refuses_the_calls_at_once(monkeypatch, start, proj_a, proj_b):
    loop = Loop(monkeypatch, start, {FIRST: (0.1, [proj_a]), SECOND: (0.1, EMPTY), THIRD: (6.0, [proj_b])})
    loop.notify(0.0, INITIALIZED)
    loop.call(1.0, 2)
    loop.notify(2.0, LIST_CHANGED)
    loop.call(3.0, 3)
    loop.notify(4.0, LIST_CHANGED)
    loop.call(4.5, 4)
    loop.call(11.0, 5)
    loop.run()
    assert loop.calls == {2: (1.0, proj_a), 3: (3.0, REFUSAL), 4: (9.5, REFUSAL), 5: (11.0, proj_b)}
    assert loop.numbered() == [(0.0, FIRST), (2.0, SECOND), (4.0, THIRD)]
