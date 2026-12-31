"""The baseline, the exemptions, `enforcement.enabled: false`, the not-checked results and the MCP session while the
rules file cannot be loaded (the designer's answer 1.3 B and the lead's rulings of 2026-11-30, stream rules-unloadable,
milestone 5): no baseline takes the finding and none knows it; no exemption can name it; the switch off turns the
write gate's block into a warning as it turns every block, while `check`, `pre-commit` and the hook still fail; a
not-checked file carries it too; and a session whose rules could not be loaded at its start says, once the rules
file changed, that the server must be started again to load it."""
import json
import subprocess
from pathlib import Path

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from headrace import Headrace
from headrace.config_exemptions import EXEMPTIBLE_CHECKS

NOT_A_MAPPING = "- a\n- b\n"
CODE = "def other():\n    return 2\n"
SCHEMAS = Path(__file__).resolve().parent.parent / "schemas"
DISABLED = "enforcement layer disabled (enforcement.enabled is false), not blocking:"
SESSION = ("; this session tries to load the {kind} again at each check, and uses it from the first check after the "
           "repair")  # the designer's answer Q2 of 2026-11-30


def _project(root, enforcement=None, files=("app.py",)):
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(NOT_A_MAPPING, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement}), encoding="utf-8")
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("def main():\n    return 1\n" if rel.endswith(".py") else "text\n", encoding="utf-8")
    return root


def _types(violations):
    return [v["type"] if isinstance(v, dict) else v.type for v in violations]


def _git(root, *paths):
    for argv in (["init", "-q"], ["add", *paths]):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)


def test_no_baseline_takes_it(tmp_path):
    root = _project(tmp_path)  # baseline refuses in this state (the lead's M2; tests/test_rules_unloadable_review.py)
    assert cli(root, "baseline")[0] == 1 and not (root / ".headrace" / "baseline.json").exists()
    code, out = cli(root, "check", "app.py", "--format", "json")
    assert code == 1 and json.loads(out)["go_ahead"] is False


def test_a_hand_written_entry_knows_nothing(tmp_path):
    root = _project(tmp_path)
    message = json.loads(cli(root, "check", "app.py", "--format", "json")[1])["violations"][0]["message"]
    (root / ".headrace" / "baseline.json").write_text(json.dumps({
        "headrace_baseline": 4, "files": {}, "findings": [
            {"file": "app.py", "type": "rules_file", "subject": message, "severity": "error"}]}), encoding="utf-8")
    code, out = cli(root, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer


def test_no_exemption_can_name_it():
    assert "rules_file" not in EXEMPTIBLE_CHECKS
    for schema in sorted(SCHEMAS.glob("rules*.json")):
        assert '"rules_file"' not in schema.read_text(encoding="utf-8"), schema.name


@pytest.fixture
def disabled(tmp_path):
    return _project(tmp_path, enforcement={"enabled": False})


def test_the_switch_off_does_not_open_safe_write_while_the_rules_file_cannot_be_loaded(disabled):
    """What its second opinion closes cannot be known, so every file of the project is closed (k1a1-2, the lead's
    ruling of 2026-12-22); before, the switch let the write through with a warning"""
    answer = tool(disabled, "safe_write", {"file_path": "new.py", "content": CODE})
    assert answer["success"] is False and answer["action"] == "rejected", answer
    assert "the rules file .headrace/rules.yaml cannot be loaded" in answer["message"], answer
    assert not (disabled / "new.py").exists()


def test_the_switch_off_lets_enforcement_check_warn(disabled):
    answer = tool(disabled, "enforcement_check", {"file_path": "new.py", "content": CODE})
    assert (answer["passed"], answer["action_taken"], answer["go_ahead"]) == (True, "warned", False), answer


def test_the_switch_off_leaves_check_pre_commit_and_the_hook_failing(disabled):
    from headrace.cli_commands import run_pre_commit
    _git(disabled, "app.py")
    assert cli(disabled, "check", "app.py")[0] == 1
    assert cli(disabled, "pre-commit", "--staged")[0] == 1
    with inside(disabled):
        assert quiet(run_pre_commit, staged=True) == 1


def test_safe_write_of_a_file_under_ignore_patterns_blocks(tmp_path):
    root = _project(tmp_path, enforcement={"ignore_patterns": ["gen/**"]})
    answer = tool(root, "safe_write", {"file_path": "gen/made.py", "content": CODE})
    assert answer["success"] is False and not (root / "gen" / "made.py").exists(), answer


@pytest.mark.parametrize("staged", ["README.md", "node_modules/pkg/x.py"])
def test_the_hook_refuses_a_commit_of_only_not_checked_files(tmp_path, staged):
    root = _project(tmp_path, files=(staged,))
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-f", staged], check=True, capture_output=True)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1, out


def test_a_session_always_says_that_it_tries_the_file_again(tmp_path, monkeypatch):
    """Since the designer's answer Q2 of 2026-11-30 the session tries the file again at each check (stream
    three-files): the suggestion says so, and no longer sends a person to start the server again"""
    from headrace.mcp_server import _guard_at
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    session = quiet(quiet(_guard_at, str(root)).check_file, "app.py")  # the server's guard, nothing changed yet
    (found,) = [v for v in session.violations if v.type == "rules_file"]
    assert found.suggestion.endswith(SESSION.format(kind="rules file")), found.suggestion
    assert "start the MCP server again" not in found.suggestion, found.suggestion


def test_the_command_line_and_the_api_do_not_say_it(tmp_path):
    root = _project(tmp_path)
    answer = json.loads(cli(root, "check", "app.py", "--format", "json")[1])
    with inside(root):
        result = quiet(quiet(Headrace, str(root)).check_file, "app.py")
    suggestions = [v["suggestion"] for v in answer["violations"]] + [v.suggestion for v in result.violations]
    assert not [s for s in suggestions if "MCP server" in s], suggestions
