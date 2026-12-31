"""One retry rule for the three files in an MCP session (headrace.mcp_retry; the designer's answer Q2 of 2026-11-30,
stream three-files, milestone 3): a session that holds no settings of a file tries it again at each check, loads it
once it loads (or is gone), says so once, and uses it from then on; a session whose settings of a file did load never
reloads that file, also when another file's retry reads the rules again; the words that sent a person to start the
server again say what is true now. The grid of every file and cause is tests/test_loaded_files_grid.py."""
import json
import sys

import pytest

from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
from conformance.entry_calls import instructions
from conformance.loaded_files import LOADED_FILES, make_project

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")

GO_LONG = "package main\n\nfunc main() {\n\tx := 1\n\tx++\n\tx++\n\tx++\n\tx++\n\tx++\n\tprintln(x)\n}\n"


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _session(root, monkeypatch):
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    client = Client()
    client.send(initialize(roots=False))
    client.recv()
    client.send(INITIALIZED)
    return client


def _ask(client, index, name, arguments):
    client.send(call(index, name, arguments))
    return tool_payload(client.recv(timeout=60))


def _types(answer):
    return sorted(v["type"] for v in answer.get("violations", []))


def test_a_removed_family_file_ends_the_state_and_is_said_once(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "family", "not_mapping")
    client = _session(root, monkeypatch)
    first = _ask(client, 1, "check_file", {"file_path": "main.go"})
    (root / ".headrace" / "rules.go.yaml").unlink()
    second = _ask(client, 2, "check_file", {"file_path": "main.go"})
    third = _ask(client, 3, "check_file", {"file_path": "main.go"})
    assert "rules_file" in _types(first) and "rules_file" not in _types(second), (first, second)
    assert second.get("notes") == ["The rules file .headrace/rules.go.yaml, which could not be loaded, is gone, and this "
                                   "session checks without it from now on."], second
    assert not third.get("notes"), third


def test_a_loaded_rules_file_is_never_read_again_when_the_family_file_is_repaired(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "family", "not_mapping")
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    (root / "app.py").write_text("def do_thing():\n    return 1\n", encoding="utf-8")  # snake_case, not camelCase
    (root / ".headrace" / "rules.yaml").write_text(LOADED_FILES["rules"].content + "naming:\n  functions: camelCase\n",
                                                 encoding="utf-8")
    client = _session(root, monkeypatch)
    _ask(client, 1, "check_file", {"file_path": "app.py"})
    (root / ".headrace" / "rules.yaml").write_text(LOADED_FILES["rules"].content, encoding="utf-8")  # changed: not read
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 5\n", encoding="utf-8")  # repaired
    go = _ask(client, 2, "check_file", {"file_path": "main.go"})
    py = _ask(client, 3, "check_file", {"file_path": "app.py"})
    assert _types(go) == ["size"], go  # the family file's limit of 5 lines per file, now in use
    assert "naming" in _types(py), py  # camelCase, as first read
    assert "rules_file_note" in py and "rules file" in py["rules_file_note"], py


def test_a_loaded_enforcement_file_is_never_read_again_when_the_rules_file_is_repaired(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "rules", "not_mapping")
    client = _session(root, monkeypatch)
    _ask(client, 1, "check_file", {"file_path": "app.py"})
    enforcement = root / ".headrace" / "enforcement.json"
    enforcement.write_text(json.dumps({"enforcement": {"rules": [{"name": "loose", "check_type": "pre-write",
                                                                  "threshold": 90, "blocking": True}]}}),
                           encoding="utf-8")  # changed during the session: not read
    (root / ".headrace" / "rules.yaml").write_text(LOADED_FILES["rules"].content, encoding="utf-8")  # repaired
    checked = _ask(client, 2, "check_file", {"file_path": "lib.py"})
    written = _ask(client, 3, "safe_write", {"file_path": "other.py", "content": "def BadName():\n    return 2\n"})
    assert checked["go_ahead"] is False and "rules_file" not in _types(checked), checked  # threshold 10 as first read
    assert written["success"] is False and not (root / "other.py").exists(), written


def test_a_session_whose_rules_loaded_keeps_them_when_the_file_breaks(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "rules", None)
    client = _session(root, monkeypatch)
    _ask(client, 1, "check_file", {"file_path": "app.py"})
    (root / ".headrace" / "rules.yaml").write_text("- a\n", encoding="utf-8")
    answer = _ask(client, 2, "check_file", {"file_path": "app.py"})
    assert "rules_file" not in _types(answer) and not answer.get("notes"), answer


def test_a_file_absent_at_the_start_is_not_loaded_during_the_session(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "rules", None)
    (root / ".headrace" / "rules.go.yaml").unlink()
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    client = _session(root, monkeypatch)
    _ask(client, 1, "check_file", {"file_path": "main.go"})
    (root / ".headrace" / "rules.go.yaml").write_text(LOADED_FILES["family"].content, encoding="utf-8")
    answer = _ask(client, 2, "check_file", {"file_path": "main.go"})
    assert _types(answer) == [] and not answer.get("notes"), answer


def test_the_suggestion_says_the_session_tries_again(tmp_path, monkeypatch):
    root = make_project(tmp_path / "p", "enforcement", "not_mapping")
    client = _session(root, monkeypatch)
    answer = _ask(client, 1, "check_file", {"file_path": "app.py"})
    suggestion = [v["suggestion"] for v in answer["violations"] if v["type"] == "rules_file"][0]
    assert "start the MCP server again" not in suggestion, suggestion
    assert suggestion.endswith("; this session tries to load the enforcement file again at each check, and uses it "
                               "from the first check after the repair"), suggestion


@pytest.mark.parametrize("row", sorted(LOADED_FILES))
def test_the_instructions_say_the_state_and_the_retry(tmp_path, row):
    root = make_project(tmp_path / "p", row, "not_mapping")
    text = instructions(root)
    assert "started again" not in text, text
    assert "the session tries it again at each check" in text, text
    assert LOADED_FILES[row].path in text, text


def _named_linked_outside(tmp_path, monkeypatch, text):
    """The project's own rules file, named by HEADRACE_CONFIG, a link to a file outside the project holding text"""
    root = make_project(tmp_path / "p", "rules", None)
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    outside = tmp_path / "outside.yaml"
    outside.write_text(text, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").unlink()
    (root / ".headrace" / "rules.yaml").symlink_to(outside)
    monkeypatch.setenv("HEADRACE_CONFIG", str(root / ".headrace" / "rules.yaml"))
    return root, outside


# The rules file with its limit of lines per file at 5 (a second size key would be a duplicate key, a file that cannot
# be parsed: design K1, line A1)
_FIVE_LINES = LOADED_FILES["rules"].content.replace("max_file_lines: 400", "max_file_lines: 5")


def test_a_named_rules_file_linked_outside_is_tried_again_as_the_named_file(tmp_path, monkeypatch):
    """The lead's ruling 3 of w74 (the look's m04): the session's retry reads the rules file a person named as the
    named file (the configuration's record), so once it loads it is used, though its link leads outside"""
    root, outside = _named_linked_outside(tmp_path, monkeypatch, "- not a mapping\n")
    client = _session(root, monkeypatch)
    first = _ask(client, 1, "check_file", {"file_path": "main.go"})
    outside.write_text(_FIVE_LINES, encoding="utf-8")
    second = _ask(client, 2, "check_file", {"file_path": "main.go"})
    assert "rules_file" in _types(first), first
    assert "rules_file" not in _types(second) and "size" in _types(second), second  # its limit of 5 lines, in use


def test_a_named_rules_file_linked_outside_that_changes_is_said_changed(tmp_path, monkeypatch):
    """The lead's ruling 3 of w74 (the look's m05): the session's record of the rules file in use reads the named file
    as named, so a change to it is seen and said (the session keeps what it read)"""
    root, outside = _named_linked_outside(tmp_path, monkeypatch, LOADED_FILES["rules"].content)
    client = _session(root, monkeypatch)
    first = _ask(client, 1, "check_file", {"file_path": "main.go"})
    outside.write_text(_FIVE_LINES, encoding="utf-8")
    second = _ask(client, 2, "check_file", {"file_path": "main.go"})
    assert "rules_file_note" not in first, first
    assert "rules_file_note" in second, second


# ---------- the look k1a1-3: a refused file is not "loads" to the retry ----------

REFUSED = "size:\n  severity: loud\n"  # a mistake that would loosen the gate: the file is refused (design K1, line A1)
REFUSED_ELSEWHERE = "naming:\n  files: nope\n"


def _in_process(root):
    """A session's retry run in this process, counting the guards it builds"""
    from headrace import Headrace
    from headrace.mcp_retry import recorded, retried

    class Session:
        def __init__(self):
            self.builds, self.extra_guard, self.nested_guards, self.pending_notes = 0, None, {}, []
            self.guard = recorded(Headrace, str(root), None, None)

        def build(self, path):
            self.builds += 1
            return recorded(Headrace, path, None, None)

    session = Session()
    return session, lambda: retried(session, session.guard)


def _refused_project(root, rules):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _reason(guard):
    found = [v.message for v in guard.check_file("app.py").violations if v.type == "rules_file"]
    assert len(found) == 1, found
    return found[0]


def test_a_refused_file_left_as_it_is_builds_no_guard_at_a_call(tmp_path):
    session, call = _in_process(_refused_project(tmp_path / "p", REFUSED))
    for _ in range(5):
        guard = call()
    assert session.builds == 0 and guard is session.guard
    assert "size.severity at line 2 is 'loud'" in _reason(guard)


def test_a_refused_file_whose_reason_changes_is_said_with_the_reason_of_now(tmp_path):
    root = _refused_project(tmp_path / "p", REFUSED)
    session, call = _in_process(root)
    (root / ".headrace" / "rules.yaml").write_text(REFUSED_ELSEWHERE, encoding="utf-8")
    guard = call()
    reason = _reason(guard)
    assert "naming.files at line 2 is 'nope'" in reason and "size.severity" not in reason, reason
    builds = session.builds
    for _ in range(3):
        guard = call()
    assert session.builds == builds, session.builds  # the same text: still refused, nothing built again
    assert "naming.files at line 2 is 'nope'" in _reason(guard)
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")  # repaired
    guard = call()
    assert [v for v in guard.check_file("app.py").violations if v.type == "rules_file"] == []
    assert session.pending_notes == ["The rules file .headrace/rules.yaml now loads, and this session uses it from now "
                                     "on."], session.pending_notes


def test_the_session_says_the_reason_of_now_for_a_refused_file(tmp_path, monkeypatch):
    root = _refused_project(tmp_path / "p", REFUSED)
    client = _session(root, monkeypatch)
    first = _ask(client, 1, "check_file", {"file_path": "app.py"})
    (root / ".headrace" / "rules.yaml").write_text(REFUSED_ELSEWHERE, encoding="utf-8")
    second = _ask(client, 2, "check_file", {"file_path": "app.py"})
    words = [v["message"] for v in second["violations"] if v["type"] == "rules_file"]
    assert "size.severity at line 2" in json.dumps(first), first
    assert len(words) == 1 and "naming.files at line 2 is 'nope'" in words[0], second
