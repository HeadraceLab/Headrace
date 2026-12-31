"""A stranger clones a repository whose rules name a command; nothing is enabled on the stranger's machine (design
1.5, test 2 of its section 9): no process starts at any entry point; each row gives its note and, with required, its
block. A clone can make the stranger's checks fail, which is the project's rule to make; it cannot make the machine
run anything."""
import sys
import json
import subprocess

import pytest
import yaml

from conformance.entry_calls import cli, git_staged, instructions, tool
from headrace import Headrace, safe_write_file

COMMAND = ["tools/second-opinion", "--strict"]
NOTE = "second opinion of 'reviewer' (external commands are not enabled for this project on this host)"
REQUIRED = ("the second opinion of 'reviewer' is required and was not given: external commands are not enabled for "
            "this project on this host")
FINE = "def fine_value():\n    return 1\n"
MORE = "def more_value():\n    return 2\n"
TESTS = {"tests/test_fine.py": "from src.fine import fine_value\n\n\ndef test_fine_value():\n    assert fine_value() == 1\n",
         "tests/test_more.py": "from src.more import more_value\n\n\ndef test_more_value():\n    assert more_value() == 2\n"}


@pytest.fixture(autouse=True)
def no_process_but_git(monkeypatch):
    """The clone's command would be an executable script of the clone: whatever is started here that is not git fails
    the test"""
    real = subprocess.Popen

    class Guarded(real):
        def __init__(self, args, *rest, **kwargs):
            first = args[0] if isinstance(args, (list, tuple)) else args
            assert str(first) == "git" or str(first).endswith("/git"), f"a process was started: {args!r}"
            super().__init__(args, *rest, **kwargs)
    monkeypatch.setattr(subprocess, "Popen", Guarded)


def _clone(root, required):
    if sys.platform == "win32":
        pytest.skip("relies on shebang execution")
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": COMMAND, "name": "reviewer", "required": required}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, "src/more.py": MORE, "tools/second-opinion": "#!/bin/sh\ntouch pwned\n",
                      **TESTS}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / "tools" / "second-opinion").chmod(0o755)  # it could run, were it started
    return root


def _not_run(root):
    return not (root / "pwned").exists() and not list(root.rglob("pwned"))


# ---------- row 2: check, report, the API ----------

@pytest.mark.parametrize("command", ["check", "report"])
@pytest.mark.parametrize("target", ["src/fine.py", "."])
def test_row_2_without_required_every_checked_file_carries_the_note_and_the_built_in_verdict(command, target, tmp_path):
    root = _clone(tmp_path, False)
    code, out = cli(root, command, target, "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True and _not_run(root)
    assert NOTE in answer["skipped_checks"] and not [v for v in answer["violations"] if v["type"] == "second_opinion"]


@pytest.mark.parametrize("command", ["check", "report"])
@pytest.mark.parametrize("target", ["src/fine.py", "."])
def test_row_2_with_required_no_file_passes_and_check_s_exit_code_is_1(command, target, tmp_path):
    root = _clone(tmp_path, True)
    code, out = cli(root, command, target, "--format", "json")
    answer = json.loads(out)
    # (check's exit code follows the verdict; report's is 0 whatever the verdict, as for every failing file)
    assert code == (1 if command == "check" else 0) and answer["go_ahead"] is False and _not_run(root)
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert {v["message"] for v in found} == {REQUIRED} and all(v["severity"] == "error" for v in found)
    assert len(found) == (1 if target != "." else 4)  # every checked file: the two sources and their two tests
    assert all("tools/second-opinion --strict" in v["suggestion"] for v in found)
    assert all("second_opinion.required: false" in v["suggestion"] for v in found)


def test_row_2_the_api(tmp_path):
    guard = Headrace(str(_clone(tmp_path, True)))
    for result in (guard.check_file("src/fine.py"), guard.check_new_code("src/new.py", FINE),
                   guard.check_bytes("src/fine.py", FINE.encode("utf-8"))):
        assert not result.go_ahead and NOTE in result.skipped_checks
        assert [v.message for v in result.violations if v.type == "second_opinion"] == [REQUIRED]
    assert _not_run(tmp_path)


# ---------- row 3: the installed hook's check ----------

def test_row_3_without_required_the_commit_passes_and_the_skipped_block_gives_the_note_once(tmp_path):
    root = _clone(tmp_path, False)
    git_staged(root, ".headrace", "src/fine.py", "src/more.py", *TESTS)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 0 and _not_run(root)
    assert [line for line in out.splitlines() if "second opinion of 'reviewer'" in line] == [f"Skipped: {NOTE}"]


def test_row_3_with_required_the_commit_is_blocked_with_that_reason(tmp_path):
    root = _clone(tmp_path, True)
    git_staged(root, ".headrace", "src/fine.py", "src/more.py", *TESTS)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and _not_run(root)
    assert out.count(f"[second_opinion: reviewer] {REQUIRED}") == 4
    for rel in ("src/fine.py", "src/more.py"):
        assert f"⛔ {rel} does not pass (30/100, error-level violations exist; the second opinion of 'reviewer' " \
               "decides: without its findings this file passes)" in out


# ---------- row 4: a client whose MCP server is installed for the user ----------

@pytest.mark.parametrize("name, arguments", [
    ("check_file", {"file_path": "src/fine.py"}),
    ("check_new_code", {"file_path": "src/new.py", "code": FINE}),
    ("pre_flight_check", {"file_path": "src/new.py", "code": FINE}),
    ("enforcement_check", {"file_path": "src/new.py", "content": FINE}),
])
def test_row_4_every_check_tool_s_answer_carries_the_note(name, arguments, tmp_path):
    root = _clone(tmp_path, False)
    answer = tool(root, name, arguments)
    assert NOTE in answer["skipped_checks"] and _not_run(root)
    assert answer["second_opinion"] == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                        "findings": 0, "decides": False}


def test_row_4_without_required_safe_write_writes_on_the_built_in_verdict(tmp_path):
    root = _clone(tmp_path, False)
    answer = tool(root, "safe_write", {"file_path": "src/new.py", "content": FINE})
    assert answer["action"] == "written" and (root / "src" / "new.py").read_text(encoding="utf-8") == FINE
    assert NOTE in answer["skipped_checks"] and NOTE in answer["check"]["skipped_checks"]
    assert answer["check"]["second_opinion"]["state"] == "not_checked" and _not_run(root)


def test_row_4_with_required_every_safe_write_is_blocked_with_the_reason(tmp_path):
    root = _clone(tmp_path, True)
    for rel in ("src/new.py", "src/fine.py", "lib/other.py"):
        answer = tool(root, "safe_write", {"file_path": rel, "content": "def new_value():\n    return 5\n"})
        assert answer["action"] == "blocked" and answer["success"] is False, rel
        assert [v["message"] for v in answer["violations"] if v["type"] == "second_opinion"] == [REQUIRED]
        assert answer["message"].startswith("check does not pass (error-level violations exist)")
    assert not (root / "src" / "new.py").exists() and (root / "src" / "fine.py").read_text(encoding="utf-8") == FINE
    assert _not_run(root)


def test_row_4_the_agent_has_no_way_to_enable_it(tmp_path):
    """safe_write refuses the rules file and anything under .headrace/, and no argument of a tool is the host's consent"""
    root = _clone(tmp_path, True)
    rules = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    for rel in (".headrace/rules.yaml", ".headrace/enforcement.json", ".headrace/second_opinion.yaml"):
        answer = tool(root, "safe_write", {"file_path": rel, "content": "second_opinion:\n  required: false\n"})
        assert answer["success"] is False and answer["action"] == "rejected", rel
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == rules
    for extra in ({"external_commands": True}, {"force": True}):  # an argument the tool does not have is refused
        answer = tool(root, "safe_write", {"file_path": "src/new.py", "content": FINE, **extra})
        assert "error" in answer and answer.get("action") in (None, "rejected", "blocked"), extra
    assert not (root / "src" / "new.py").exists() and _not_run(root)


def test_row_4_the_api_s_write_is_blocked_too(tmp_path):
    root = _clone(tmp_path, True)
    answer = safe_write_file("src/new.py", FINE, str(root))
    assert answer["action"] == "blocked" and not (root / "src" / "new.py").exists() and _not_run(root)


@pytest.mark.parametrize("required", [False, True], ids=["not required", "required"])
def test_row_4_the_instructions_say_in_one_sentence_that_it_is_not_enabled_here(required, tmp_path):
    text = instructions(_clone(tmp_path, required))
    said = [line for line in text.splitlines() if "second_opinion 'reviewer'" in line]
    assert len(said) == 1 and said[0].count("second_opinion 'reviewer'") == 1 and _not_run(root=tmp_path)
    assert "second_opinion 'reviewer': external commands are not enabled for this project on this host" in said[0]
    assert ("no file the opinion is asked for passes, so safe_write blocks every write of such a file" in said[0]) is required


@pytest.mark.parametrize("required", [False, True], ids=["not required", "required"])
def test_row_4_enforcement_status_shows_it(required, tmp_path):
    answer = tool(_clone(tmp_path, required), "enforcement_status", {})
    assert answer["second_opinion"] == {"name": "reviewer", "command": COMMAND, "required": required,
                                        "enabled": False, "files": None,
                                        "protected": ["tools/second-opinion"]} and _not_run(tmp_path)


# ---------- row 5: the variable set for a project of the stranger's own ----------

def test_row_5_the_variable_set_for_another_directory_changes_nothing(tmp_path, monkeypatch):
    root, own = _clone(tmp_path / "clone", True), tmp_path / "own"
    own.mkdir()
    from headrace.core_second_opinion_host import program_identity  # the clone's very command, for another directory
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", f"{own}={program_identity(root, COMMAND).digest}")
    code, out = cli(root, "check", ".", "--format", "json")
    assert code == 1 and NOTE in json.loads(out)["skipped_checks"] and _not_run(root)
    assert tool(root, "safe_write", {"file_path": "src/new.py", "content": FINE})["action"] == "blocked"
