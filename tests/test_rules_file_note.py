"""Ruling S3b of 2026-11-15: an MCP session reads the rules file once and applies those rules until the server
restarts (or the workspace root changes). When the rules file on disk is no longer the one the session read (edited,
created where there was none, deleted), enforcement_status says so in one field with one sentence, and the answers of
the checking tools carry the same sentence as one note. A file touched or saved without a change of content counts as
unchanged: the rules applied are still those of the file. Without a change nothing is added anywhere.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_notes, mcp_server
from headrace.tools import get_all_tools

SRC = Path(__file__).resolve().parent.parent / "src"
NOTE_KEY = "rules_file_note"
SENTENCE = ("The rules file changed after this session read it; the session applies the rules as read at its start, "
            "and a restart of the MCP server applies the file.")
FIRST = "layers:\n  - name: api\n    pattern: src/api/**\nsize:\n  max_file_lines: 400\n"
SECOND = "layers:\n  - name: web\n    pattern: src/web/**\nsize:\n  max_file_lines: 300\n"
CHECKING_CALLS = {
    "pre_flight_check": {"file_path": "src/app.py", "code": "x = 1\n"},
    "check_file": {"file_path": "src/app.py"},
    "check_new_code": {"file_path": "src/new.py", "code": "y = 2\n"},
    "check_naming": {"code": "def run():\n    return 1\n"},
    "check_dependency": {"source": "src/app.py", "target": "src/other.py"},
    "enforcement_check": {"file_path": "src/app.py", "content": "x = 1\n"},
    "safe_write": {"file_path": "src/written.py", "content": "z = 3\n"},
    "check_project": {"path": "src"},
}
REGISTRY = {tool.get_name(): tool for tool in get_all_tools()}


def _project(root, rules=FIRST):
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (root / "src" / "other.py").write_text("o = 1\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _call(capsys, guard, name, args):
    """The text of a tool's answer, as the server writes it"""
    mcp_server.handle_request({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                               "params": {"name": name, "arguments": args}}, guard, REGISTRY)
    return json.loads(capsys.readouterr().out.strip())["result"]["content"][0]["text"]


def _session(tmp_path, rules=FIRST):
    root = _project(tmp_path / "p", rules)
    guard = Headrace(str(root))
    mcp_server.server_instructions(guard)  # as initialize does: the session reads its rules
    return root, guard


def _rules(root):
    return root / ".headrace" / "rules.yaml"


def _notes_after(capsys, guard):
    answers = {name: json.loads(_call(capsys, guard, name, args)) for name, args in CHECKING_CALLS.items()}
    answers["enforcement_status"] = json.loads(_call(capsys, guard, "enforcement_status", {}))
    # enforcement_config shows the enforcement settings the note is about (review of wave 1, lens A, ruling 3)
    answers["enforcement_config"] = json.loads(_call(capsys, guard, "enforcement_config", {"action": "get"}))
    return {name: answer.get(NOTE_KEY) for name, answer in answers.items()}


def _edit(root):
    _rules(root).write_text(SECOND, encoding="utf-8")


def _create(root):
    (root / ".headrace").mkdir(exist_ok=True)
    _rules(root).write_text(SECOND, encoding="utf-8")


def _delete(root):
    _rules(root).unlink()


@pytest.mark.parametrize("change,rules", [(_edit, FIRST), (_create, None), (_delete, FIRST)],
                         ids=["edited", "created where there was none", "deleted"])
def test_a_changed_rules_file_is_named_by_enforcement_status_and_every_checking_tool(tmp_path, capsys, change, rules):
    root, guard = _session(tmp_path, rules)
    change(root)
    notes = _notes_after(capsys, guard)
    assert notes == {name: SENTENCE for name in notes}


def test_the_session_still_applies_the_rules_as_read_at_its_start(tmp_path, capsys):
    root, guard = _session(tmp_path)
    _edit(root)
    answer = json.loads(_call(capsys, guard, "pre_flight_check", CHECKING_CALLS["pre_flight_check"]))
    assert answer["thresholds"]["max_file_lines"] == 400 and answer[NOTE_KEY] == SENTENCE


def _touch(root):
    stat = _rules(root).stat()
    os.utime(_rules(root), ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))


def _same_text(root):
    _rules(root).write_text(FIRST, encoding="utf-8")
    _touch(root)


def _there_and_back(root):
    _edit(root)
    _same_text(root)


@pytest.mark.parametrize("change", [lambda root: None, _touch, _same_text, _there_and_back],
                         ids=["no change", "touched", "saved with the same text", "edited and restored"])
def test_without_a_change_of_content_nothing_is_added(tmp_path, capsys, change, monkeypatch):
    root, guard = _session(tmp_path)
    change(root)
    texts = {name: _call(capsys, guard, name, args) for name, args in CHECKING_CALLS.items() if name != "safe_write"}
    texts["enforcement_status"] = _call(capsys, guard, "enforcement_status", {})
    assert all(NOTE_KEY not in text for text in texts.values())
    # Byte-identical with the answers of a server that has no notes at all
    monkeypatch.setattr(mcp_notes, "with_rules_note", lambda name, guard, result: result)  # where it is called
    assert {name: _call(capsys, guard, name, args) for name, args in CHECKING_CALLS.items()
            if name != "safe_write"} | {"enforcement_status": _call(capsys, guard, "enforcement_status", {})} == texts


def test_a_session_without_a_rules_file_that_stays_without_one_adds_nothing(tmp_path, capsys):
    root, guard = _session(tmp_path, None)
    assert set(_notes_after(capsys, guard).values()) == {None}


@pytest.mark.parametrize("name, args", [
    ("explain_violation", {"violation_type": "layer_violation"}),
    ("scan_project", {}),
    ("generate_rules", {}),
    ("analyze_architecture", {}),
], ids=["explain_violation", "scan_project", "generate_rules", "analyze_architecture"])
def test_tools_that_check_nothing_carry_no_note(tmp_path, capsys, name, args):
    """Mutant (review of wave 1, lens A, O10): the note on tools that are no checking tools"""
    root, guard = _session(tmp_path)
    _edit(root)
    answer = _call(capsys, guard, name, args)
    assert NOTE_KEY not in answer


def test_the_banner_says_that_enforcement_status_tells_whether_the_rules_file_changed(tmp_path):
    root, guard = _session(tmp_path)
    assert mcp_server.server_instructions(guard).endswith(
        " This summary gives the rules as they were read when the session started; enforcement_status says whether "
        "the rules file has changed since.")


# -- A roots session after a root change: the guard of the new root reads its own rules, so there is no note --


def test_after_a_root_change_the_new_root_s_guard_has_no_note(tmp_path):
    start = _project(tmp_path / "start")
    other = _project(tmp_path / "other", SECOND)
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env.update(PYTHONPATH=str(SRC), HEADRACE_KEY_DIR=str(tmp_path / "keys"), HOME=str(tmp_path / "home"))
    proc = subprocess.Popen([sys.executable, "-m", "headrace.mcp_server"], cwd=str(start), env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        def send(message):
            proc.stdin.write((json.dumps(message) + "\n").encode())
            proc.stdin.flush()

        def recv():
            return json.loads(proc.stdout.readline())
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {"roots": {"listChanged": True}}}})
        assert recv()["id"] == 1
        _edit(start)  # the start directory's rules change after the start guard read them
        _write_enforcement(start, SECOND_ENFORCEMENT)  # and so does its enforcement file (S3c)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        request = recv()
        assert request["method"] == "roots/list"
        send({"jsonrpc": "2.0", "id": request["id"], "result": {"roots": [{"uri": other.as_uri()}]}})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "enforcement_status",
                                                                             "arguments": {}}})
        status = json.loads(recv()["result"]["content"][0]["text"])
        assert status["project_path"] == str(other.resolve()) or status["project_path"] == str(other)
        assert NOTE_KEY not in status
    finally:
        proc.stdin.close()  # the server ends at the end of input
        assert proc.wait(timeout=60) == 0
        proc.stdout.close()


# -- S3c (2026-11-15, 10:54): the note also watches .headrace/enforcement.json, and names the file or files changed --

ENFORCEMENT_SENTENCE = ("The enforcement file (.headrace/enforcement.json) changed after this session read it; the "
                        "session applies the rules as read at its start, and a restart of the MCP server applies the "
                        "file.")
BOTH_SENTENCE = ("The rules file and the enforcement file (.headrace/enforcement.json) changed after this session read "
                 "them; the session applies the rules as read at its start, and a restart of the MCP server applies "
                 "the files.")
FIRST_ENFORCEMENT = {"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "threshold": 45}]}}
SECOND_ENFORCEMENT = {"enforcement": {"rules": [{"name": "lax", "check_type": "pre-write", "threshold": 70}]}}


def _enforcement(root):
    return root / ".headrace" / "enforcement.json"


def _write_enforcement(root, data):
    (root / ".headrace").mkdir(exist_ok=True)
    _enforcement(root).write_text(json.dumps(data), encoding="utf-8")


def _session_with_enforcement(tmp_path, enforcement):
    root = _project(tmp_path / "p")
    if enforcement is not None:
        _write_enforcement(root, enforcement)
    guard = Headrace(str(root))
    mcp_server.server_instructions(guard)
    return root, guard


@pytest.mark.parametrize("change,start", [
    (lambda root: _write_enforcement(root, SECOND_ENFORCEMENT), FIRST_ENFORCEMENT),
    (lambda root: _write_enforcement(root, SECOND_ENFORCEMENT), None),
    (lambda root: _enforcement(root).unlink(), FIRST_ENFORCEMENT),
], ids=["edited", "created where there was none", "deleted"])
def test_a_changed_enforcement_file_is_named_by_the_note(tmp_path, capsys, change, start):
    root, guard = _session_with_enforcement(tmp_path, start)
    change(root)
    notes = _notes_after(capsys, guard)
    assert notes == {name: ENFORCEMENT_SENTENCE for name in notes}


def test_both_files_changed_are_named_in_one_note(tmp_path, capsys):
    root, guard = _session_with_enforcement(tmp_path, FIRST_ENFORCEMENT)
    _edit(root)
    _write_enforcement(root, SECOND_ENFORCEMENT)
    notes = _notes_after(capsys, guard)
    assert notes == {name: BOTH_SENTENCE for name in notes}


def _touch_enforcement(root):
    stat = _enforcement(root).stat()
    os.utime(_enforcement(root), ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))


def _enforcement_there_and_back(root):
    _write_enforcement(root, SECOND_ENFORCEMENT)
    _write_enforcement(root, FIRST_ENFORCEMENT)
    _touch_enforcement(root)


@pytest.mark.parametrize("change", [_touch_enforcement, _enforcement_there_and_back],
                         ids=["touched", "edited and restored"])
def test_an_enforcement_file_without_a_change_of_content_adds_nothing(tmp_path, capsys, change):
    root, guard = _session_with_enforcement(tmp_path, FIRST_ENFORCEMENT)
    before = {name: _call(capsys, guard, name, args) for name, args in CHECKING_CALLS.items() if name != "safe_write"}
    change(root)
    after = {name: _call(capsys, guard, name, args) for name, args in CHECKING_CALLS.items() if name != "safe_write"}
    assert after == before and all(NOTE_KEY not in text for text in after.values())


DOC_SENTENCE = re.compile(r"When the content of either on disk has changed since \(edited, created, or deleted\), (.+?) "
                          r"carry the field `rules_file_note`")


@pytest.mark.parametrize("doc", ["docs/GUIDE.md", "docs/API.md"])
def test_the_documents_name_every_tool_that_carries_the_note(doc):
    """The sentence of GUIDE.md and docs/API.md names exactly the tools of NOTED_TOOLS. Mutant: a tool added to
    NOTED_TOOLS and not to the sentence"""
    from headrace.mcp_answer import NOTED_TOOLS
    text = (SRC.parent / doc).read_text(encoding="utf-8")
    m = DOC_SENTENCE.search(text)
    assert m, f"{doc} has no sentence on rules_file_note"
    assert set(re.findall(r"`(\w+)`", m.group(1))) == set(NOTED_TOOLS)
