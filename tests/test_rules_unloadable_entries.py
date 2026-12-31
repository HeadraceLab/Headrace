"""Every entry point that gives a check result carries the finding of a rules file that cannot be loaded, and does not
pass (the designer's answer 1.3 B, stream rules-unloadable, milestone 3): the command line beside `check <file>`
(`check <dir>`, `check --format sarif`, `pre-commit` and the installed hook's call), the MCP tools that return a
verdict (`pre_flight_check`, `check_new_code`, `check_file`, `enforcement_check`, `safe_write`, `check_project`), with
the rules file the server's HEADRACE_CONFIG names, and the Python API (Headrace, EnforcementLayer). The cause here is a
rules file whose top level is not a mapping (every cause takes one path: tests/test_rules_unloadable.py)."""
import json
import subprocess

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from headrace import Headrace
from headrace.enforcement import EnforcementLayer

NOT_A_MAPPING = "- a\n- b\n"
CODE = "def other():\n    return 2\n"
WORDS = "the rules file .headrace/rules.yaml cannot be loaded (top level should be a mapping)"


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(NOT_A_MAPPING, encoding="utf-8")
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _found(violations):
    return [v for v in violations if v["type"] == "rules_file"]


def _one(answer):
    """The answer's verdict and its one finding of the rules file"""
    found = _found(answer["violations"])
    assert len(found) == 1 and found[0]["message"].startswith(WORDS), answer["violations"]
    return answer["go_ahead"], answer["risk_score"]


def test_check_dir_exits_1_and_every_file_result_carries_it(root):
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100)
    assert [(entry["go_ahead"], entry["risk_score"]) for entry in answer["files"]] == [(False, 100)]
    assert [v["file"] for v in _found(answer["violations"])] == ["app.py"]  # one per file result


def test_check_sarif_carries_it_with_its_rule(root):
    code, out = cli(root, "check", "app.py", "--format", "sarif")
    run = json.loads(out)["runs"][0]
    found = [r for r in run["results"] if r["ruleId"] == "rules_file"]
    assert code == 1 and len(found) == 1 and found[0]["level"] == "error", run["results"]
    assert run["tool"]["driver"]["rules"][found[0]["ruleIndex"]]["id"] == "rules_file"


def _staged(root):
    for argv in (["init", "-q"], ["add", "app.py"]):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)


def test_pre_commit_refuses_and_names_it(root):
    _staged(root)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and WORDS in out, out


def test_the_installed_hook_s_call_refuses(root):
    from headrace.cli_commands import run_pre_commit
    _staged(root)
    with inside(root):
        assert quiet(run_pre_commit, staged=True) == 1


@pytest.mark.parametrize("name, arguments", [
    ("pre_flight_check", {"file_path": "new.py", "code": CODE}),
    ("check_new_code", {"file_path": "new.py", "code": CODE}),
    ("check_file", {"file_path": "app.py"}),
])
def test_the_verdict_tools_carry_it(root, name, arguments):
    assert _one(tool(root, name, arguments)) == (False, 100)


def test_enforcement_check_blocks(root):
    answer = tool(root, "enforcement_check", {"file_path": "new.py", "content": CODE})
    assert _one(answer) == (False, 100)
    assert (answer["passed"], answer["action_taken"]) == (False, "blocked"), answer


def test_safe_write_refuses_and_writes_nothing(root):
    """Every file of the project is closed while the rules file cannot be loaded (k1a1-2, the lead's ruling of
    2026-12-22): the write is refused before any check, and the reason names the file and why"""
    answer = tool(root, "safe_write", {"file_path": "new.py", "content": CODE})
    assert answer["success"] is False and answer["action"] == "rejected", answer
    assert answer["message"].startswith(f"refusing to write new.py: {WORDS}"), answer
    assert not (root / "new.py").exists(), answer


def test_check_project_fails_and_counts_the_file(root):
    answer = tool(root, "check_project", {"path": "."})
    assert (answer["go_ahead"], answer["risk_score"]) == (False, 100), answer
    assert [entry["go_ahead"] for entry in answer["files"]] == [False], answer["files"]


def test_the_server_s_headrace_config_names_a_file_that_cannot_be_loaded(tmp_path, monkeypatch):
    from headrace.mcp_server import _guard_at
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (tmp_path / "custom.yaml").write_text("size: [\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_CONFIG", str(tmp_path / "custom.yaml"))
    monkeypatch.chdir(tmp_path)  # not inside(), which clears HEADRACE_CONFIG
    result = quiet(quiet(_guard_at, str(tmp_path)).check_file, "app.py")
    found = [v for v in result.violations if v.type == "rules_file"]
    assert not result.go_ahead and len(found) == 1 and "rules file custom.yaml cannot be loaded" in found[0].message


def test_the_api_checks_carry_it(root):
    with inside(root):
        guard = quiet(Headrace, str(root))
        results = (quiet(guard.check_file, "app.py"), quiet(guard.check_new_code, "new.py", CODE),
                   quiet(guard.check_bytes, "new.py", CODE.encode()))
    for result in results:
        assert (result.go_ahead, result.risk_score) == (False, 100)
        assert [v.type for v in result.violations].count("rules_file") == 1, result.violations


def test_the_enforcement_layer_blocks_before_the_write(root):
    with inside(root):
        outcome = quiet(EnforcementLayer(str(root)).check_before_write, "new.py", CODE)
    assert (outcome.passed, outcome.action_taken) == (False, "blocked")
