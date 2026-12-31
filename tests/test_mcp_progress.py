"""Design A8 of 2026-11-13, rulings 12-16: progress notifications. A tools/call whose params carry
_meta.progressToken (a string or a non-boolean integer) gets notifications/progress lines while the project is
scanned: progress = files parsed so far, strictly increasing; total = files to parse in this scan; the first no earlier
than PROGRESS_INTERVAL_SECONDS (1.0) after the scan starts, then at least that far apart; none after the response;
message only when the negotiated version is not 2024-11-05. They are single lines, never inside a batch array; a
failing report never fails the scan; tools/list and every tool result are the same with and without a token."""

import pytest

from headrace import Headrace, mcp_progress
from headrace.mcp_progress import ProgressReporter, progress_token
from _mcp_client import Client, call, close_all, initialize


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def _reporter(with_message=True):
    sent, clock = [], Clock()
    return ProgressReporter("t", sent.append, with_message, clock=clock), sent, clock


def _progress(sent):
    return [(m["params"]["progress"], m["params"]["total"]) for m in sent]


# -- Ruling 12: the token ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("token,expected", [("abc", "abc"), (7, 7), (0, 0), (-3, -3)])
def test_a_string_or_integer_token_is_taken(token, expected):
    assert progress_token({"_meta": {"progressToken": token}}) == expected


@pytest.mark.parametrize("params", [{}, {"_meta": None}, {"_meta": "x"}, {"_meta": {}}, {"_meta": {"progressToken": True}},
                                    {"_meta": {"progressToken": 1.5}}, {"_meta": {"progressToken": None}},
                                    {"_meta": {"progressToken": ["a"]}}, {"_meta": {"progressToken": {"a": 1}}}])
def test_any_other_token_is_ignored(params):
    assert progress_token(params) is None


# -- Ruling 13: when notifications are written --------------------------------------------------------------------------

def test_the_first_notification_comes_one_second_after_the_scan_starts_then_at_most_one_per_second():
    reporter, sent, clock = _reporter()
    reporter(0, 10)
    for done in range(1, 4):
        clock.now += 0.25  # binary fractions: the sums are exact
        reporter(done, 10)
    assert sent == []
    clock.now += 0.25  # 1.0 s after the start
    reporter(4, 10)
    assert sent == [{"jsonrpc": "2.0", "method": "notifications/progress",
                     "params": {"progressToken": "t", "progress": 4, "total": 10,
                                "message": "Scanning the project: 4 of 10 files parsed"}}]
    clock.now += 0.75
    reporter(5, 10)
    clock.now += 0.25
    reporter(6, 10)
    assert _progress(sent) == [(4, 10), (6, 10)]


def test_progress_strictly_increases():
    reporter, sent, clock = _reporter()
    reporter(0, 5)
    clock.now += 1.0
    reporter(3, 5)
    clock.now += 1.0
    reporter(3, 5)
    clock.now += 1.0
    reporter(2, 4)  # a second scan in the same call
    clock.now += 1.0
    reporter(4, 4)
    assert _progress(sent) == [(3, 5), (4, 4)]


def test_a_scan_within_one_second_writes_nothing():
    reporter, sent, clock = _reporter()
    reporter(0, 3)
    for done in range(1, 4):
        clock.now += 0.33
        reporter(done, 3)
    assert sent == []


def test_nothing_after_close():
    reporter, sent, clock = _reporter()
    reporter(0, 3)
    reporter.close()
    clock.now += 5
    reporter(3, 3)
    assert sent == []


def test_no_message_under_2024_11_05():
    reporter, sent, clock = _reporter(with_message=False)
    reporter(0, 3)
    clock.now += 1
    reporter(1, 3)
    assert sent[0]["params"] == {"progressToken": "t", "progress": 1, "total": 3}


def _project(root, files=12):
    root.mkdir(parents=True, exist_ok=True)
    for i in range(files):
        (root / f"m{i}.py").write_text(f"def f{i}():\n    return {i}\n", encoding="utf-8")
    return root


@pytest.fixture
def every_file(monkeypatch):
    """A notification for every parsed file (the interval at 0), so a small project shows them"""
    monkeypatch.setattr(mcp_progress, "PROGRESS_INTERVAL_SECONDS", 0)


def _until_response(client, id_):
    seen = []
    while True:
        message = client.recv()
        seen.append(message)
        if isinstance(message, list) or ("id" in message and message["id"] == id_):
            return seen


@pytest.mark.parametrize("version,with_message", [("2025-06-18", True), ("2025-03-26", True), ("2024-11-05", False)])
def test_a_call_with_a_token_gets_notifications_before_its_response(tmp_path, monkeypatch, every_file, version,
                                                                      with_message):
    monkeypatch.chdir(_project(tmp_path / "p"))
    client = Client()
    client.send(initialize(roots=False, version=version))
    client.recv()
    client.send(call(2, "scan_project", token="scan-1"))
    seen = _until_response(client, 2)
    notes, response = seen[:-1], seen[-1]
    assert response["id"] == 2 and not response["result"]["isError"]
    assert notes and all(n["method"] == "notifications/progress" and "id" not in n for n in notes)
    assert [n["params"]["progress"] for n in notes] == list(range(1, 13))
    assert {n["params"]["total"] for n in notes} == {12} and {n["params"]["progressToken"] for n in notes} == {"scan-1"}
    assert all(("message" in n["params"]) is with_message for n in notes)
    client.send({"jsonrpc": "2.0", "id": 3, "method": "ping"})
    assert client.recv() == {"jsonrpc": "2.0", "id": 3, "result": {}}, "nothing after the response"


def test_without_a_token_nothing_is_written(tmp_path, monkeypatch, every_file):
    monkeypatch.chdir(_project(tmp_path / "p"))
    client = Client()
    client.send(call(2, "scan_project"))
    assert client.recv()["id"] == 2


# -- Ruling 14: single lines, never inside a batch array ------------------------------------------------------------------

def test_in_a_batch_the_notifications_are_lines_of_their_own_before_the_array(tmp_path, monkeypatch, every_file):
    monkeypatch.chdir(_project(tmp_path / "p"))
    client = Client()
    client.send([call(2, "scan_project", token=9), {"jsonrpc": "2.0", "id": 3, "method": "ping"}])
    seen = _until_response(client, "batch")
    batch = seen[-1]
    assert isinstance(batch, list) and [item["id"] for item in batch] == [2, 3]
    assert len(seen) == 13 and all(n["method"] == "notifications/progress" for n in seen[:-1])


# -- Ruling 15: a failing report never fails the scan or the tool -------------------------------------------------------

def test_a_failing_report_is_logged_once_and_the_scan_goes_on(tmp_path, monkeypatch):
    from headrace import scanner
    logged = []
    monkeypatch.setattr(scanner, "write_log", lambda message, level="info": logged.append((level, message)))
    root = _project(tmp_path / "p")
    calls = []

    def failing(done, total):
        calls.append(done)
        raise RuntimeError("stdout is gone")

    guard = Headrace(str(root))
    expected = Headrace(str(_project(tmp_path / "q"))).project_map["files"]
    guard._scanner.progress = failing
    files = guard.project_map["files"]
    assert len(files) == len(expected) == 12
    assert calls == [0]
    assert [entry for entry in logged if "progress" in entry[1]] == [
        ("warning", "cannot report the scan's progress: RuntimeError: stdout is gone")]


# -- Ruling 16: tools/list and the tool results are the same with and without a token -----------------------------------

def test_the_answers_are_the_same_with_and_without_a_token(tmp_path, monkeypatch, every_file):
    answers = {}
    for token in (None, "t"):
        root = _project(tmp_path / f"p-{token}")
        monkeypatch.chdir(root)
        client = Client()
        client.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list",
                     **({"params": {"_meta": {"progressToken": token}}} if token else {})})
        tools = client.recv()
        client.send(call(2, "check_file", {"file_path": "m1.py"}, token=token))
        seen = _until_response(client, 2)
        answers[token] = (tools, seen[-1])
        close_all()
    assert answers[None] == answers["t"]


def test_after_the_call_the_reporter_is_closed_and_removed(tmp_path, every_file, capsys):
    """R8-8 (mutant M12 of the review of batch 2): the scan of a later call without a token reports to nobody, and a
    callback kept from the call writes nothing after its response"""
    from headrace.mcp_server import _handle_tool_call
    from headrace.tools import get_all_tools
    guard = Headrace(str(_project(tmp_path / "project")))
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    seen = []
    original = mcp_progress.ProgressReporter.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        seen.append(self)

    mcp_progress.ProgressReporter.__init__ = init
    try:
        _handle_tool_call(1, {"name": "scan_project", "arguments": {}, "_meta": {"progressToken": "t"}}, guard, tools)
    finally:
        mcp_progress.ProgressReporter.__init__ = original
    assert guard._scanner.progress is None
    capsys.readouterr()
    seen[0](10_000, 10_000)
    assert capsys.readouterr().out == ""
