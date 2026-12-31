"""Design A8 of 2026-11-13, option B (rulings 1-8): the MCP server's project root comes from HEADRACE_PROJECT, from the
client's workspace roots, or from the directory the server was started in, never from a tool argument. With
HEADRACE_PROJECT unset and a client that declares the roots capability, the server asks for the roots once the client
has sent notifications/initialized, and binds to the chosen root from the next tool call."""
import os

import pytest

from _size_limits import limit
from headrace import Headrace
from _instructions_budget import budgeted_length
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


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(client.recv())["project_path"]


# -- Ruling 1: HEADRACE_PROJECT set: no roots/list, even when the client declares roots ---------------------------------

def test_headrace_project_set_never_asks_for_roots(start, tmp_path, monkeypatch):
    other = _project(tmp_path / "other")
    monkeypatch.setenv("HEADRACE_PROJECT", str(other))
    client = Client()
    client.send(initialize(), INITIALIZED, LIST_CHANGED)
    assert client.recv()["id"] == 1
    client.quiet()
    assert _bound_to(client, 2) == str(other)
    assert client.close() == []


# -- Ruling 2: unset, a client without the roots capability: no roots/list, the start directory -------------------------

@pytest.mark.parametrize("value", [None, ""], ids=["unset", "empty"])
def test_a_client_without_roots_is_never_asked(start, monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("HEADRACE_PROJECT", value)
    client = Client()
    client.send(initialize(roots=False), INITIALIZED, LIST_CHANGED)
    assert client.recv()["id"] == 1
    client.quiet()
    assert _bound_to(client, 2) == str(start)
    client.close()


# -- Ruling 3: unset, the client declares roots: exactly one roots/list after notifications/initialized ----------------

def test_one_roots_request_after_initialized_and_none_before(start):
    client = Client()
    client.send(initialize())
    assert client.recv()["id"] == 1
    client.quiet()
    client.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert client.recv() == {"jsonrpc": "2.0", "id": 2, "result": {}}
    client.send(INITIALIZED)
    request = client.recv()
    assert set(request) == {"jsonrpc", "id", "method"} and request["method"] == "roots/list"
    assert isinstance(request["id"], str) and request["id"].startswith("headrace-roots-")
    client.send(INITIALIZED)
    client.quiet()
    client.close()


@pytest.fixture
def logged(monkeypatch):
    """The lines the roots logic writes to the server log (stderr)"""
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


# -- Ruling 4: the answer to the roots request is consumed; any other response object is ignored as today -------------

def test_the_answer_is_consumed_without_output_and_binds_the_root(start, tmp_path):
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, workspace))
    client.quiet()
    assert _bound_to(client, 2) == str(workspace)
    client.close()


@pytest.mark.parametrize("other_id", [99, "headrace-roots-99", None])
def test_another_response_object_is_ignored(start, tmp_path, monkeypatch, other_id):
    from headrace import mcp_server
    ignored = []
    monkeypatch.setattr(mcp_server, "write_log", lambda message, level="info": ignored.append(message)
                        if message == "ignoring a response object sent by the client" else None)
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, start), {**roots_answer(request, workspace), "id": other_id},
                roots_answer(request, workspace))
    client.quiet()
    assert _bound_to(client, 2) == str(start)
    # The other id, and the second answer to a request already answered: neither is outstanding
    assert len(ignored) == 2
    client.close()


# -- Ruling 5: the choice among the roots -----------------------------------------------------------------------------

def _chosen(uris, start_dir):
    from headrace.mcp_roots import choose_root
    return choose_root({"roots": [{"uri": uri} for uri in uris]}, str(start_dir))


def _uri(path):
    return "file://" + os.path.abspath(str(path))


def test_the_deepest_root_that_contains_the_start_directory(tmp_path):
    outer = _project(tmp_path / "outer")
    inner = _project(outer / "inner")
    here = _project(inner / "pkg")
    elsewhere = _project(tmp_path / "elsewhere")
    assert _chosen([_uri(elsewhere), _uri(outer), _uri(inner)], here) == (str(inner), None)
    assert _chosen([_uri(inner), _uri(outer)], here) == (str(inner), None)


def test_the_first_usable_root_when_none_contains_the_start_directory(tmp_path):
    first, second = _project(tmp_path / "first"), _project(tmp_path / "second")
    here = _project(tmp_path / "here")
    assert _chosen(["https://example.com/x", _uri(first), _uri(second)], here) == (str(first), None)


def test_only_local_file_uris_of_existing_directories_are_usable(tmp_path):
    from headrace.mcp_roots import root_path
    spaced = _project(tmp_path / "my project")
    (tmp_path / "file.txt").write_text("", encoding="utf-8")
    assert root_path("file://" + str(spaced).replace(" ", "%20")) == str(spaced)
    assert root_path("file://localhost" + str(spaced).replace(" ", "%20")) == str(spaced)
    assert root_path("FILE://" + str(spaced).replace(" ", "%20")) == str(spaced)
    for unusable in ["https://example.com" + str(spaced), "file://server" + str(tmp_path), _uri(tmp_path / "missing"),
                     _uri(tmp_path / "file.txt"), "file:relative/dir", "", 42, None, "file://" + str(tmp_path) + "?q=1",
                     "file://" + str(tmp_path) + "#top", "file://" + str(tmp_path) + "%00x"]:
        assert root_path(unusable) is None, unusable


def test_no_usable_root_keeps_the_start_directory_and_logs_one_line(start, tmp_path, logged):
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, uris=[{"uri": "https://example.com/repo"}, {"uri": _uri(tmp_path / "gone")},
                                            {"name": "no uri"}, "not an object"]))
    assert _bound_to(client, 2) == str(start)
    warnings = [message for level, message in logged if level == "warning"]
    assert warnings == ["the client's workspace roots are not used (none of its 4 roots is an existing local directory "
                        "given as a file:// URI); Headrace checks the directory the server was started in: "
                        f"{start}"]
    client.close()


# -- Ruling 6: an error answer, or a result without a roots list: the start directory; the server keeps answering ------

@pytest.mark.parametrize("answer,reason", [
    ({"error": {"code": -32601, "message": "Roots not supported"}},
     "the client answered roots/list with an error: Roots not supported"),
    ({"result": {}}, "the answer to roots/list has no roots list"),
    ({"result": {"roots": "file:///"}}, "the answer to roots/list has no roots list"),
    ({"result": None}, "the answer to roots/list has no roots list"),
], ids=["error", "no-roots", "roots-not-a-list", "null-result"])
def test_an_unusable_answer_keeps_the_start_directory(start, logged, answer, reason):
    client = Client()
    request = _asked(client)
    client.send({"jsonrpc": "2.0", "id": request["id"], **answer}, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert client.recv() == {"jsonrpc": "2.0", "id": 2, "result": {}}
    assert _bound_to(client, 3) == str(start)
    assert [message for level, message in logged if level == "warning"] == [
        f"the client's workspace roots are not used ({reason}); Headrace checks the directory the server was started "
        f"in: {start}"]
    client.close()


# -- Ruling 8: notifications/roots/list_changed asks again; a new root applies from the next tool call -----------------

SMALL_FILES = "size:\n  max_file_lines: 1\n"


def test_a_changed_root_applies_from_the_next_call_with_its_own_rules(start, tmp_path):
    workspace = _project(tmp_path / "workspace")
    (workspace / ".headrace").mkdir()
    (workspace / ".headrace" / "rules.yaml").write_text(SMALL_FILES, encoding="utf-8")
    client = Client()
    first = _asked(client)
    client.send(roots_answer(first, start))
    client.send(call(2, "check_file", {"file_path": "app.py"}))
    assert tool_payload(client.recv())["thresholds"]["max_file_lines"] == limit("python")  # Python's (design A)
    client.send(LIST_CHANGED)
    second = client.recv()
    assert second["method"] == "roots/list" and second["id"].startswith("headrace-roots-") and second["id"] != first["id"]
    client.send(roots_answer(second, workspace))
    client.quiet()
    assert _bound_to(client, 3) == str(workspace)
    client.send(call(4, "check_file", {"file_path": "app.py"}))
    assert tool_payload(client.recv())["thresholds"]["max_file_lines"] == 1
    client.close()


def test_list_changed_before_initialized_asks_nothing(start):
    client = Client()
    client.send(initialize(), LIST_CHANGED)
    assert client.recv()["id"] == 1
    client.quiet()
    client.close()


def test_an_unusable_new_list_keeps_the_bound_root(start, tmp_path):
    """Ruling R8-2: only the first ask falls back to the start directory (tests/test_mcp_roots_binding.py)"""
    workspace = _project(tmp_path / "workspace")
    client = Client()
    first = _asked(client)
    client.send(roots_answer(first, workspace))
    assert _bound_to(client, 2) == str(workspace)
    client.send(LIST_CHANGED)
    second = client.recv()
    client.send({"jsonrpc": "2.0", "id": second["id"], "error": {"code": -32603, "message": "internal"}})
    assert _bound_to(client, 3) == str(workspace)
    client.close()


# -- Ruling 7 (and A8.7): a tool call waits for the roots answer, at most ROOTS_WAIT_SECONDS ----------------------------

def test_the_wait_is_five_seconds():
    from headrace import mcp_roots
    assert mcp_roots.ROOTS_WAIT_SECONDS == 5


def test_a_tool_call_waits_for_the_roots_answer_and_later_requests_keep_their_order(start, tmp_path):
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert client.recv()["id"] == 2, "a request before the first tool call is answered at once"
    client.send(call(3, "enforcement_status"), {"jsonrpc": "2.0", "id": 4, "method": "ping"},
                [{"jsonrpc": "2.0", "id": 5, "method": "tools/list"}], call(6, "enforcement_status"))
    client.quiet(1.0)
    client.send(roots_answer(request, workspace))
    answers = [client.recv(timeout=2) for _ in range(4)]  # at once, not after the wait
    assert [answer["id"] if isinstance(answer, dict) else [a["id"] for a in answer] for answer in answers] == [
        3, 4, [5], 6]
    assert tool_payload(answers[0])["project_path"] == str(workspace)
    assert tool_payload(answers[3])["project_path"] == str(workspace)
    client.close()


def test_a_client_that_never_answers_gets_the_start_directory_after_the_wait(start, tmp_path, monkeypatch, logged):
    from headrace import mcp_roots
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 1.0)
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send(call(2, "enforcement_status"), {"jsonrpc": "2.0", "id": 3, "method": "ping"})
    client.quiet(0.6)
    assert tool_payload(client.recv(timeout=5))["project_path"] == str(start)
    assert client.recv()["id"] == 3
    assert [message for level, message in logged if level == "warning"] == [
        "no answer to roots/list within 1 s; Headrace checks the directory the server was started in until the answer "
        f"comes: {start}"]
    # Later calls do not wait again for the same request; a late answer applies from the next call
    client.send(call(4, "enforcement_status"))
    assert tool_payload(client.recv(timeout=0.5))["project_path"] == str(start)
    client.send(roots_answer(request, workspace))
    assert _bound_to(client, 5) == str(workspace)
    client.close()


def test_the_end_of_input_answers_the_held_calls_and_ends_the_server(start):
    client = Client()
    _asked(client)
    client.send(call(2, "enforcement_status"))
    client.quiet(0.3)
    rest = client.close()
    assert [answer["id"] for answer in rest] == [2]
    assert tool_payload(rest[0])["project_path"] == str(start)


# -- Ruling 9 (A8.9): the instructions name the workspace root as the project when the client declares roots ----------

def _instructions(client, roots):
    client.send(initialize(roots=roots))
    return client.recv()["result"]["instructions"]


@pytest.mark.parametrize("rules,second", [
    ("size:\n  max_file_lines: 333\n", "The rules are those in .headrace/rules.yaml."),
    ("size: [unclosed\n", "The rules are the built-in default rules: the rules file .headrace/rules.yaml could not be "
                          "loaded (headrace rules check tells why)."),
], ids=["rules-file", "unreadable"])
def test_in_the_roots_case_only_the_first_sentence_says_what_headrace_checks(tmp_path, monkeypatch, rules, second):
    """R8-7: one sentence begins "Headrace checks", and the start directory is named once, as where the rules were read"""
    from headrace.mcp_sections import at_width, path_shown
    root = _project(tmp_path / "start")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    monkeypatch.chdir(root)
    lines = _instructions(Client(), roots=True).splitlines()
    assert lines[1] == second
    assert [line for line in lines if line.startswith("Headrace checks")] == lines[:1]
    assert sum(line.count(at_width(path_shown(root))) for line in lines) == 1


def test_the_workspace_sentence_stays_within_the_limit_with_long_rules(tmp_path, monkeypatch):
    from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS
    root = _project(tmp_path / "start")
    (root / ".headrace").mkdir()
    layers = "".join(f"  - name: layer_{i}_{'x' * 40}\n    pattern: src/layer_{i}_{'y' * 40}/**\n"
                     "    forbidden_dependencies: [a, b, c, d, e, f, g, h, i, j]\n" for i in range(30))
    (root / ".headrace" / "rules.yaml").write_text("layers:\n" + layers, encoding="utf-8")
    monkeypatch.chdir(root)
    text = _instructions(Client(), roots=True)
    assert text.startswith("Headrace checks the project in the client workspace root ")
    assert budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS  # counted at the width (tests/_instructions_budget.py)


def test_without_roots_or_with_headrace_project_the_instructions_are_as_before(start, tmp_path, monkeypatch):
    from headrace.mcp_server import server_instructions
    assert _instructions(Client(), roots=False) == server_instructions(Headrace(str(start)))
    close_all()
    monkeypatch.setenv("HEADRACE_PROJECT", str(start))
    assert _instructions(Client(), roots=True) == server_instructions(Headrace(str(start)))


# -- A8.19: enforcement_status names the project directory as an absolute path, also for a relative HEADRACE_PROJECT -----

@pytest.mark.parametrize("value", [".", "./sub/..", "sub"], ids=["dot", "dot-dot", "relative"])
def test_a_relative_headrace_project_is_named_as_an_absolute_path(start, monkeypatch, value):
    (start / "sub").mkdir()
    monkeypatch.setenv("HEADRACE_PROJECT", value)
    client = Client()
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    client.quiet()
    named = _bound_to(client, 2)
    assert os.path.isabs(named), named
    assert named == str(start / "sub" if value == "sub" else start)
    assert client.close() == []


# -- R8-8: tests that kill the mutants the review of batch 2 listed (rulings 6 and 8 first) ---------------------------

def test_an_error_that_is_not_an_object_is_reported_as_it_came(start, logged):
    client = Client()
    request = _asked(client)
    client.send({"jsonrpc": "2.0", "id": request["id"], "error": "boom"})
    assert _bound_to(client, 2) == str(start)
    assert [message for level, message in logged if level == "warning"] == [
        "the client's workspace roots are not used (the client answered roots/list with an error: boom); Headrace "
        f"checks the directory the server was started in: {start}"]
    client.close()


def test_a_call_waits_again_for_a_new_request_after_a_give_up(start, tmp_path, monkeypatch, logged):
    from headrace import mcp_roots
    monkeypatch.setattr(mcp_roots, "ROOTS_WAIT_SECONDS", 1.0)
    workspace = _project(tmp_path / "workspace")
    client = Client()
    _asked(client)
    assert _bound_to(client, 2) == str(start)  # after the wait: the first request is never answered
    client.send(LIST_CHANGED)
    second = client.recv()
    client.send(call(3, "enforcement_status"))
    client.quiet(0.5)
    client.send(roots_answer(second, workspace))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(workspace)
    client.close()


def test_the_answer_to_an_older_request_is_not_used(start, tmp_path):
    older = _project(tmp_path / "older")
    newer = _project(tmp_path / "newer")
    client = Client()
    first = _asked(client)
    client.send(LIST_CHANGED)
    second = client.recv()
    client.send(roots_answer(first, older), call(2, "enforcement_status"))
    client.quiet(0.5)  # the call still waits for the answer to the newest request
    client.send(roots_answer(second, newer))
    assert tool_payload(client.recv(timeout=2))["project_path"] == str(newer)
    client.close()


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="symbolic links")
def test_a_root_naming_the_directory_in_use_by_another_path_keeps_the_guard(start, tmp_path):
    link = tmp_path / "link-to-start"
    os.symlink(start, link)
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, link))
    assert _bound_to(client, 2) == str(start)  # the same directory: the guard in use is kept, not built anew
    client.close()


def test_in_the_roots_case_a_summary_that_fails_names_the_start_directory_once(tmp_path, monkeypatch):
    from headrace import mcp_server
    from headrace.mcp_sections import at_width, path_shown
    root = _project(tmp_path / "start")
    monkeypatch.setattr(mcp_server, "_instruction_lines", lambda *args: (_ for _ in ()).throw(TypeError("x")))
    lines = mcp_server.server_instructions(Headrace(str(root)), client_roots=True).splitlines()
    assert lines[1] == ("The rules of this project could not be read for this summary; check code with "
                        "pre_flight_check before writing it, write the file with safe_write, and call "
                        "explain_violation to understand a violation.")
    assert sum(line.count(at_width(path_shown(root))) for line in lines) == 1
