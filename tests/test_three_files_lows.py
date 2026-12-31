"""The review of stream three-files (2026-11-30): its lows and the reviewer's surviving mutants, one test each, written
before their repair. L1: a file the session tries again is not sent to a restart, and its finding gives the reason of
the disk now; L2: `headrace baseline` prints one line per file; L3: the instructions never name a family file outside
the project by its path; r-01 and r-02: a nested checkout's guard and the extra root's guard are tried again too;
r-06 and r-07: the family sentence with enforcement off, the family finding's session tail; r-09: generate_rules
carries every file's words; reading 9: the enforcement section of an unreadable .headrace/rules.yaml under --config."""
import json
import os
import subprocess
import sys

import pytest

from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
from conformance.entry_calls import cli, instructions, tool

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX")

GO = "package main\n\nfunc main() {\n\tprintln(1)\n}\n"
RULES = "language: [python, go]\n"


def _project(root, family="- a\n", enforcement=None, rules=RULES):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text(GO, encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if family is not None:
        (root / ".headrace" / "rules.go.yaml").write_text(family, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(enforcement, encoding="utf-8")
    return root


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


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def test_l1_a_file_tried_again_is_not_sent_to_a_restart_and_its_reason_is_the_disk_s(tmp_path, monkeypatch):
    root = _project(tmp_path / "p")
    client = _session(root, monkeypatch)
    _ask(client, 1, "check_file", {"file_path": "main.go"})
    (root / ".headrace" / "rules.go.yaml").write_text("size: [\n", encoding="utf-8")  # still cannot be loaded
    answer = _ask(client, 2, "check_file", {"file_path": "main.go"})
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert found and "while parsing a flow node" in found[0]["message"], found
    assert "restart" not in answer.get("rules_file_note", ""), answer.get("rules_file_note")


def test_l2_baseline_prints_one_line_per_file(tmp_path):
    root = _project(tmp_path / "p", enforcement="[1]")
    import headrace  # the child finds the package under test wherever the suite runs (no PYTHONPATH in the container)
    env = {key: value for key, value in os.environ.items() if not key.startswith("HEADRACE_PROJECT")}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [os.path.dirname(os.path.dirname(headrace.__file__)),
                                                      env.get("PYTHONPATH")]))
    process = subprocess.run([sys.executable, "-m", "headrace", "baseline"], cwd=root, capture_output=True, text=True,
                             env=env, timeout=300)
    errors = [line for line in process.stderr.splitlines() if line.startswith("error: ")]
    assert process.returncode == 1 and len(errors) == 2, process.stderr
    assert "\\n" not in process.stderr, process.stderr


def test_l3_the_instructions_never_name_a_family_file_outside_the_project(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", family=None)
    outside = tmp_path / "outside-rules"
    outside.mkdir()
    (outside / "team.yaml").write_text(RULES, encoding="utf-8")
    (outside / "rules.go.yaml").write_text("- a\n", encoding="utf-8")
    from headrace import Headrace
    from headrace.mcp_server import server_instructions
    monkeypatch.chdir(root)
    text = server_instructions(Headrace(str(root), str(outside / "team.yaml")))
    assert "outside-rules" not in text and "rules.go.yaml" not in text, text  # (the project's own path is named)
    assert "a rules file outside the project" in text, text


def test_r06_the_family_sentence_with_enforcement_off_says_writes_go_through(tmp_path):
    root = _project(tmp_path / "p", enforcement=json.dumps({"enforcement": {"enabled": False}}))
    text = instructions(root)
    assert "no file of the family go passes a check until a person repairs it" in text, text
    assert "or a write" not in text, text


def test_r07_in_a_session_the_family_finding_says_the_session_tries_it_again(tmp_path, monkeypatch):
    root = _project(tmp_path / "p")
    client = _session(root, monkeypatch)
    answer = _ask(client, 1, "check_file", {"file_path": "main.go"})
    suggestion = [v["suggestion"] for v in answer["violations"] if v["type"] == "rules_file"][0]
    assert suggestion.endswith("this session tries to load the rules file again at each check, and uses it from the "
                               "first check after the repair"), suggestion


def test_r09_generate_rules_carries_the_words_of_every_file(tmp_path):
    answer = tool(_project(tmp_path / "p", enforcement="[1]"), "generate_rules", {})
    notes = [note for note in answer.get("notes", []) if "cannot be loaded" in note]
    assert len(notes) == 2 and any("rules.go.yaml" in n for n in notes) and any("enforcement.json" in n for n in notes)


def _linked_worktree(root):
    git = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    for argv in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-qm", "x", "--no-verify"],
                 ["worktree", "add", "-q", "sub", "-b", "w"]):
        subprocess.run(git + argv, cwd=root, check=True, capture_output=True)
    return root / "sub"


def test_r01_a_nested_checkout_s_guard_tries_its_file_again(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", family=None)
    sub = _linked_worktree(root)
    (sub / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    try:
        client = _session(root, monkeypatch)
        first = _ask(client, 1, "check_file", {"file_path": "sub/app.py"})
        (sub / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
        second = _ask(client, 2, "check_file", {"file_path": "sub/app.py"})
    finally:
        close_all()
        subprocess.run(["git", "worktree", "remove", "--force", "sub"], cwd=root, capture_output=True)
    assert [v for v in first["violations"] if v["type"] == "rules_file"], first
    assert not [v for v in second["violations"] if v["type"] == "rules_file"], second
    assert [note for note in second.get("notes", []) if "enforcement.json now loads" in note], second


def test_r02_the_extra_root_s_guard_is_replaced_by_the_guard_read_again(tmp_path):
    from headrace.mcp_retry import _replace
    session = type("S", (), {})()
    old, new, other = object(), object(), object()
    session.guard, session.extra_guard, session.nested_guards = other, old, {"x": old}
    _replace(session, old, new)
    assert (session.guard, session.extra_guard, session.nested_guards["x"]) == (other, new, new)


def test_reading_9_the_enforcement_section_of_an_unreadable_project_rules_file_under_config(tmp_path):
    """The enforcement section's file is a row of the loaded files (config_loaded_files.LOADED, enforcement-section):
    while --config names another rules file, the project's .headrace/rules.yaml that cannot be loaded gives the finding
    on every file, as the enforcement file does (formerly the queue entry enforcement-section-under-config)"""
    root = _project(tmp_path / "p", family=None, rules="- a\n")
    (root / "cfg").mkdir()
    (root / "cfg" / "custom.yaml").write_text(RULES, encoding="utf-8")
    code, out = cli(root, "check", "lib.py", "--format", "json", "--config", "cfg/custom.yaml")
    found = [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
    assert code == 1 and found and ".headrace/rules.yaml" in found[0]["message"], out


def test_d_the_pass_rule_and_the_required_line_are_never_left_out():
    """The lines the fitting may leave out (mcp_fitting._may_be_left_out, from the top) are never the first line, the
    pass rule, a required opinion's line or the workflow"""
    from headrace.mcp_fitting import _may_be_left_out
    lines = ["Headrace checks this project.", "Layers: " + "x" * 50 + ".", "A check passes " + "y" * 80 + ".",
             "second_opinion 'r': it is required.", "Scope: " + "z" * 50 + ".", "Workflow: w."]
    assert _may_be_left_out(lines) == [1, 4]


def test_r05_a_session_s_enforcement_layer_holds_the_enforcement_file_as_the_session_read_it(tmp_path, monkeypatch):
    strict = {"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "threshold": 10,
                                         "blocking": True}]}}
    root = _project(tmp_path / "p", family=None, enforcement=json.dumps(strict))
    client = _session(root, monkeypatch)
    loose = {"enforcement": {"rules": [{"name": "loose", "check_type": "pre-write", "threshold": 90,
                                        "blocking": True}]}}
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(loose), encoding="utf-8")
    status = _ask(client, 1, "enforcement_status", {})
    assert [rule["threshold"] for rule in status["rules"]] == [10], status["rules"]


def test_r09_the_api_s_generate_rules_carries_the_words_of_every_file(tmp_path):
    """The MCP tool's notes are completed by the server (mcp_notes.with_unloaded_note); the API's are its own"""
    from conformance.entry_calls import inside, quiet
    from headrace import Headrace
    root = _project(tmp_path / "p", enforcement="[1]")
    with inside(root):
        notes = quiet(quiet(Headrace, str(root)).generate_rules)["notes"]
    assert len([note for note in notes if "cannot be loaded" in note]) == 2, notes
