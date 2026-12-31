"""The grid of the files Headrace loads as settings (tests/conformance/loaded_files.py): every file x every cause x every
entry point. While a file cannot be loaded, each result its finding reaches carries it once, with its words; no entry
point passes such a result; the files it does not reach are judged as usual; headrace baseline refuses; and an MCP
session that held no settings of the file loads it at the first check after the repair, says so once, and uses it
from then on (the designer's answers 1.3, Q1, Q2, Q3 and the note on R11 of 2026-11-30; stream three-files)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from conformance.loaded_files import (CAUSES, CODE, GO_CODE, LOADED_FILES, SPELLINGS, make_project,
                                      restore_modes)
from headrace import Headrace

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links, pipes and a mode that keeps the owner out (POSIX, not root)")

CELLS = [(row, cause) for row in LOADED_FILES for cause in CAUSES]


@pytest.fixture(scope="module", params=CELLS, ids=[f"{row}-{cause}" for row, cause in CELLS])
def cell(request, tmp_path_factory):
    """(the row, the cause, the project): one project per cell, shared by the entry points (none of them writes while
    the file cannot be loaded)"""
    row_name, cause = request.param
    root = make_project(tmp_path_factory.mktemp(f"{row_name}-{cause}"), row_name, cause)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    yield LOADED_FILES[row_name], cause, root
    restore_modes(root)


def _found(violations, row):
    return [v for v in violations if v["type"] == "rules_file" and v["message"].startswith(row.words)]


def _one(answer, row, cause):
    """The answer carries the row's finding once, with the cause's reason, and does not pass"""
    found = _found(answer["violations"], row)
    assert len(found) == 1, answer["violations"]
    assert found[0]["message"].startswith(row.words + CAUSES[cause].reason(row.format)), found[0]["message"]
    assert found[0]["severity"] == "error" and "rule_id" not in found[0], found[0]
    assert answer["go_ahead"] is False and answer["risk_score"] == 100, answer


def _new(row):
    return ("new.go", GO_CODE) if row.blocked.endswith(".go") else ("new.py", CODE)


def test_check_file(cell):
    row, cause, root = cell
    code, out = cli(root, "check", row.blocked, "--format", "json")
    _one(json.loads(out), row, cause)
    assert code == 1


def test_a_file_it_does_not_reach_is_judged_as_usual(cell):
    row, cause, root = cell
    if row.free is None:
        pytest.skip("the row's finding reaches every file")
    code, out = cli(root, "check", row.free, "--format", "json")
    assert (code, _found(json.loads(out)["violations"], row)) == (0, []), out


def test_check_directory(cell):
    row, cause, root = cell
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    reached = sorted(v["file"] for v in _found(answer["violations"], row))
    files = sorted(entry["file"] for entry in answer["files"])
    expected = [name for name in files if row.family is None or name.endswith(".go")]
    assert (code, answer["go_ahead"], reached) == (1, False, expected), answer["violations"]
    assert all(not entry["go_ahead"] for entry in answer["files"] if entry["file"] in reached), answer["files"]


def test_pre_commit(cell):
    row, cause, root = cell
    subprocess.run(["git", "-C", str(root), "add", row.blocked], check=True, capture_output=True)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and row.words in out, out


@pytest.mark.parametrize("name", ("pre_flight_check", "check_new_code"))
def test_the_code_tools(cell, name):
    row, cause, root = cell
    path, code = _new(row)
    _one(tool(root, name, {"file_path": path, "code": code}), row, cause)


def test_check_file_tool(cell):
    row, cause, root = cell
    _one(tool(root, "check_file", {"file_path": row.blocked}), row, cause)


def test_enforcement_check_and_safe_write(cell):
    row, cause, root = cell
    path, code = _new(row)
    checked = tool(root, "enforcement_check", {"file_path": path, "content": code})
    written = tool(root, "safe_write", {"file_path": path, "content": code})
    assert (checked["passed"], len(_found(checked["violations"], row))) == (False, 1), checked
    assert written["success"] is False and not (root / path).exists(), written


def test_check_project(cell):
    row, cause, root = cell
    answer = tool(root, "check_project", {"path": "."})
    assert answer["go_ahead"] is False, answer
    assert [entry["go_ahead"] for entry in answer["files"] if entry["file"] == row.blocked] == [False]


DATA_CALLS = {"check_naming": {"code": CODE, "file_path": "new.py"}, "check_dependency": {"source": "app.py",
              "target": "lib.py"}, "suggest_refactoring": {}, "analyze_architecture": {}, "dependency_report": {},
              "scan_project": {}, "visualize_dependencies": {}, "visualize_cycles": {}, "generate_rules": {}}


def test_the_data_tools_are_the_program_s_nine():
    from headrace.mcp_notes import DATA_TOOLS
    assert set(DATA_CALLS) == DATA_TOOLS


@pytest.mark.parametrize("name", sorted(DATA_CALLS))
def test_the_data_tools_notes(cell, name):
    row, cause, root = cell
    answer = tool(root, name, DATA_CALLS[name])
    assert [note for note in answer.get("notes", []) if note.startswith(row.words)], answer


def test_rules_check_names_the_file(cell):
    row, cause, root = cell
    code, out = cli(root, "rules", "check")
    assert code == 1 and [line for line in out.splitlines() if line.startswith("error: ") and row.path in line], out


def test_the_api(cell):
    row, cause, root = cell
    with inside(root):
        result = quiet(quiet(Headrace, str(root)).check_file, row.blocked)
    assert not result.go_ahead and [v.message for v in result.violations if v.type == "rules_file"
                                     and v.message.startswith(row.words)], result.violations


def test_baseline_refuses(cell):
    row, cause, root = cell
    code, out = cli(root, "baseline")
    assert code == 1 and not (root / ".headrace" / "baseline.json").exists(), out


# -- The spellings of a rules file a person names ------------------------------------------------------------------

def _named(tmp_path, cause, spelling):
    root = make_project(tmp_path / "p", "rules", None)
    (root / "cfg").mkdir()
    CAUSES[cause].make(root / "cfg" / "custom.yaml", LOADED_FILES["rules"])
    os.symlink("custom.yaml", root / "cfg" / "alias.yaml")
    given, shown = SPELLINGS[spelling]
    return root, given.replace("@root", str(root)), shown


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("cause", CAUSES)
def test_a_named_rules_file_in_every_spelling(tmp_path, cause, spelling):
    root, given, shown = _named(tmp_path, cause, spelling)
    there = os.path.lexists(os.path.join(root, given))  # what the file system makes of the spelling
    try:
        code, out = cli(root, "check", "app.py", "--format", "json", "--config", given)
        found = [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
        if not there:  # a named file that does not exist falls back (R10), whatever the file it was meant to name
            assert found == [], out
            return
        assert code == 1 and len(found) == 1, out
        assert found[0]["message"].startswith(f"the rules file {shown} cannot be loaded ("), found[0]["message"]
    finally:
        restore_modes(root)


@pytest.mark.parametrize("spelling", ("relative", "absolute", "link"))
def test_the_server_s_headrace_config_in_every_spelling(tmp_path, monkeypatch, spelling):
    from headrace.mcp_server import _guard_at
    root, given, shown = _named(tmp_path, "not_mapping", spelling)
    monkeypatch.setenv("HEADRACE_CONFIG", given)
    monkeypatch.chdir(root)
    result = quiet(quiet(_guard_at, str(root)).check_file, "app.py")
    assert [v.message for v in result.violations if v.type == "rules_file"
            and v.message.startswith(f"the rules file {shown} cannot be loaded (")], result.violations


# -- The retry of a session (the designer's Q2) --------------------------------------------------------------------

def _repair(root, row):
    path = root / row.path
    if path.is_symlink() or path.is_file() or (path.exists() and not path.is_dir()):
        path.chmod(0o600) if not path.is_symlink() and path.is_file() else None
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    for other in path.parent.glob("other" + path.suffix):
        other.unlink()
    path.write_text(row.content, encoding="utf-8")


@pytest.mark.parametrize("row_name, cause", CELLS, ids=[f"{row}-{cause}" for row, cause in CELLS])
def test_a_session_loads_the_repaired_file_and_says_so_once(tmp_path, monkeypatch, row_name, cause):
    from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
    row = LOADED_FILES[row_name]
    root = make_project(tmp_path / "p", row_name, cause)
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        client = Client()
        client.send(initialize(roots=False))
        client.recv()
        client.send(INITIALIZED)
        answers = []
        for index in range(3):
            if index == 1:
                _repair(root, row)
            client.send(call(10 + index, "check_file", {"file_path": row.blocked}))
            answers.append(tool_payload(client.recv(timeout=60)))
        client.close()
    finally:
        close_all()
        restore_modes(root)
    assert _found(answers[0]["violations"], row) and not answers[0].get("notes"), answers[0]
    assert not _found(answers[1]["violations"], row), answers[1]
    said = f"The {row.kind} {row.path} now loads"
    assert [note for note in answers[1].get("notes", []) if note.startswith(said)], answers[1]
    assert not [note for note in answers[2].get("notes", []) if note.startswith(said)], answers[2]


def test_every_row_is_a_row_of_the_program_s_table():
    from headrace.config_loaded_files import LOADED_FILES as PROGRAM
    assert {row.kind for row in LOADED_FILES.values()} <= {row.kind for row in PROGRAM}
    assert {row.path for row in LOADED_FILES.values() if row.family is None} <= {row.path for row in PROGRAM}
