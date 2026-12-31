"""A retry changes exactly one thing (the lead's invariant A of 2026-11-30 on the review's H1; the designer's answer Q2):
for every pair of a file A that could not be loaded when the session started and a file B in each start state (loads,
absent), with B changed during the session in each way (created, edited, removed, replaced by a link), then A repaired
or removed, B's settings in effect are B's start state and the note names A only. The project's languages, which no
file of the three gives here, are not detected again by a retry either."""
import json
import os
import sys

import pytest

from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX links")

GO_LONG = "package main\n\nfunc main() {\n\tx := 1\n\tx++\n\tx++\n\tx++\n\tx++\n\tx++\n\tprintln(x)\n}\n"
BROKEN = "- a\n- b\n"
# Each file's settings, as its start text ("start") and as the text a change brings ("changed"), and how an answer
# shows which of the two is in effect: the rules file's naming style (app.py's snake_case function), the enforcement
# file's threshold (lib.py's 15 points), the family file's file length (main.go's 11 lines)
FILES = {
    "rules": (".headrace/rules.yaml", "language: [python, go]\nnaming:\n  functions: camelCase\n",
              "language: [python, go]\n"),
    "enforcement": (".headrace/enforcement.json",
                    json.dumps({"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write",
                                                           "threshold": 10, "blocking": True}]}}),
                    json.dumps({"enforcement": {"rules": [{"name": "loose", "check_type": "pre-write",
                                                           "threshold": 100, "blocking": True}]}})),
    "family": (".headrace/rules.go.yaml", "size:\n  max_file_lines: 5\n", "size:\n  max_file_lines: 500\n"),
}
# The text a repaired file A gets: none of B's settings in it
REPAIRED = {"rules": "language: [python, go]\n", "enforcement": json.dumps({"enforcement": {}}),
            "family": "size:\n  max_function_lines: 50\n"}


def _effect(name, answers):
    """Whether B's start settings are in effect, from the three answers (app.py, lib.py, main.go)"""
    app, lib, main = answers
    if name == "rules":
        return any(v["type"] == "naming" for v in app["violations"])
    if name == "enforcement":
        return lib["go_ahead"] is False
    return any(v["type"] == "size" for v in main["violations"])


CASES = [(a, b, start, change, action)
         for a in FILES for b in FILES if b != a
         for start in ("loads", "absent")
         for change in (("created",) if start == "absent" else ("edited", "removed", "link"))
         for action in ("repaired", "removed")]


def _make(root, a, b, start):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def do_thing():\n    return 1\n", encoding="utf-8")
    (root / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    if "rules" not in (a, b):  # the third file: a rules file that names the languages and sets nothing else
        (root / FILES["rules"][0]).write_text(FILES["rules"][2], encoding="utf-8")
    (root / FILES[a][0]).write_text(BROKEN if a != "enforcement" else "[1]", encoding="utf-8")
    if start == "loads":
        (root / FILES[b][0]).write_text(FILES[b][1], encoding="utf-8")


def _change(root, b, change):
    path = root / FILES[b][0]
    if change in ("created", "edited"):
        path.write_text(FILES[b][2] if change == "edited" else FILES[b][1], encoding="utf-8")
    elif change == "removed":
        path.unlink()
    else:
        other = root / "elsewhere" / path.name
        other.parent.mkdir()
        other.write_text(FILES[b][2], encoding="utf-8")
        path.unlink()
        os.symlink(os.path.relpath(other, path.parent), path)


def _act(root, a, action):
    path = root / FILES[a][0]
    path.unlink()
    if action == "repaired":
        path.write_text(REPAIRED[a], encoding="utf-8")


def _ask_three(client, first):
    answers = []
    for offset, name in enumerate(("app.py", "lib.py", "main.go")):
        client.send(call(first + offset, "check_file", {"file_path": name}))
        answers.append(tool_payload(client.recv(timeout=60)))
    return answers


@pytest.mark.parametrize("a, b, start, change, action", CASES,
                         ids=[f"{a}-{b}-{start}-{change}-{action}" for a, b, start, change, action in CASES])
def test_a_retry_changes_exactly_one_file(tmp_path, monkeypatch, a, b, start, change, action):
    root = tmp_path / "p"
    _make(root, a, b, start)
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        client = Client()
        client.send(initialize(roots=False))
        client.recv()
        client.send(INITIALIZED)
        before = _ask_three(client, 10)
        _change(root, b, change)
        _act(root, a, action)
        after = _ask_three(client, 20)
        client.close()
    finally:
        close_all()
    if not (a == "rules" and b == "enforcement"):  # before the repair every result is held back by A's finding
        assert _effect(b, before) == (start == "loads"), before
    assert _effect(b, after) == (start == "loads"), (a, b, start, change, action, after)
    notes = [note for answer in after for note in answer.get("notes", [])]
    assert len(notes) == 1 and FILES[a][0] in notes[0], notes


def test_a_retry_does_not_detect_the_languages_again(tmp_path, monkeypatch):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        client = Client()
        client.send(initialize(roots=False))
        client.recv()
        client.send(INITIALIZED)
        client.send(call(1, "check_file", {"file_path": "app.py"}))
        client.recv(timeout=60)
        (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
        (root / "main.go").write_text(GO_LONG, encoding="utf-8")
        (root / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
        client.send(call(2, "check_file", {"file_path": "main.go"}))
        answer = tool_payload(client.recv(timeout=60))
        client.close()
    finally:
        close_all()
    assert answer.get("notes") and "enforcement.json now loads" in answer["notes"][0], answer
    assert answer["summary"].startswith("⏭️") and not answer["violations"], answer  # Go is still no project language
