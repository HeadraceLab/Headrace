"""The leftovers of stream rules-unloadable, the first group of stream scope-empty (the second look at f8d7201c, L5 to
L9 and its notes; the lead's ruling on generate_rules of 2026-11-30): the instructions' sentence follows
enforcement.enabled (G1), the singular of one failing file not checked (G2), the number of files that do not pass in
every output when only not-checked files exist (G3), a link that leads nowhere named by --config is not "a file that
does not exist" (G4), pre-commit prints the rules file's finding once when no source file is staged (G6), and
generate_rules proposes nothing while the rules file cannot be loaded (G7)."""
import json
import os
import subprocess
import sys

import pytest

from _instructions_budget import budgeted_length
from conformance.entry_calls import cli, inside, instructions, tool
from headrace import mcp_server

NOT_A_MAPPING = "- a\n- b\n"
SOURCE = "def main():\n    return 1\n"
FINDING = ("the rules file .headrace/rules.yaml cannot be loaded (top level should be a mapping): no file passes until a "
           "person repairs it (the agent's tools cannot write it); headrace rules check tells what is wrong")

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")


def _project(root, rules=NOT_A_MAPPING, files=("app.py",), enforcement=None):
    (root / ".headrace").mkdir(parents=True)
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement}), encoding="utf-8")
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(SOURCE, encoding="utf-8")
    return root


# ---------- G1 (L5): the instructions' sentence follows enforcement.enabled ----------

def test_the_instructions_say_no_write_goes_through_when_enforcement_is_off(tmp_path):
    """With enforcement off the sentence still says that no write goes through: a rules file that cannot be loaded
    closes every file of the project to safe_write (k1a1-2, the lead's ruling of 2026-12-22). The text is within the
    limit with the project directory, named whole, counted at 120 characters (the designer's answer 5 B of 2026-12-03,
    tests/_instructions_budget.py): this form, a rules file that cannot be loaded, is held here"""
    root = _project(tmp_path / "p", enforcement={"enabled": False})
    text = instructions(root)
    assert "safe_write still writes" not in text, text
    assert ("While the rules file cannot be loaded, no check passes and no write goes through until a person repairs "
            "it; enforcement_check warns, since enforcement.enabled is false; the session tries it again at each "
            "check.") in text, text
    assert budgeted_length(text, root) <= mcp_server.INSTRUCTIONS_MAX_CHARS, len(text)


def test_the_instructions_keep_the_sentence_when_enforcement_is_on(tmp_path):
    text = instructions(_project(tmp_path / "p", enforcement={"enabled": True}))
    assert ("While the rules file cannot be loaded, no check passes and no write goes through until a person repairs "
            "it; the session tries it again at each check.") in text, text


def test_safe_write_writes_nothing_when_enforcement_is_off(tmp_path):
    """What the sentence says, as the tool does it: the rules file that cannot be loaded closes every file of the
    project, the switch notwithstanding (k1a1-2)"""
    root = _project(tmp_path / "p", enforcement={"enabled": False})
    answer = tool(root, "safe_write", {"file_path": "new.py", "content": SOURCE})
    assert answer.get("action") == "rejected" and not (root / "new.py").exists(), answer


# ---------- G2 (L6) and G3 (L7) ----------

def test_one_failing_file_not_checked_is_said_in_the_singular(tmp_path):
    root = _project(tmp_path / "p", files=("gen/a.py",), enforcement={"ignore_patterns": ["gen/**"]})
    report = json.loads(cli(root, "report", "--format", "json")[1])["summary"]
    assert report["verdict"] == ("❌ 1 file does not pass: every file (the rules file cannot be loaded); it was not "
                                 "checked (ignore_patterns 1)"), report
    summary = json.loads(cli(root, "check", ".", "--format", "json")[1])["summary"]
    assert summary.startswith("❌ high risk (max 100/100): 1 file does not pass; it was not checked (ignore_patterns "
                              "1); 1 error"), summary


@pytest.fixture
def only_not_checked(tmp_path):
    return _project(tmp_path / "two", files=("gen/a.py", "gen/b.py"), enforcement={"ignore_patterns": ["gen/**"]})


@pytest.mark.parametrize("form", ["json", "sarif"])
def test_only_not_checked_files_give_the_number_that_does_not_pass(only_not_checked, form):
    out = cli(only_not_checked, "check", ".", "--format", form)[1]
    expected = "❌ high risk (max 100/100): 2 files do not pass; 2 of them not checked (ignore_patterns 2); 2 errors"
    if form == "json":
        assert json.loads(out)["summary"].startswith(expected), out
    else:
        assert expected in json.dumps(json.loads(out), ensure_ascii=False), out


def test_only_not_checked_files_give_the_number_in_check_project(only_not_checked):
    summary = tool(only_not_checked, "check_project", {"path": "."})["summary"]
    assert summary.startswith("❌ high risk (max 100/100): 2 files do not pass; 2 of them not checked"), summary


def test_only_not_checked_files_text_and_report_unchanged(only_not_checked):
    assert "Files that do not pass (2): every file (the rules file cannot be loaded)" in cli(
        only_not_checked, "check", ".")[1]
    report = json.loads(cli(only_not_checked, "report", "--format", "json")[1])["summary"]
    assert report["verdict"] == ("❌ 2 files do not pass: every file (the rules file cannot be loaded); 2 of them not "
                                 "checked (ignore_patterns 2)"), report


# ---------- G4 (L8): a link that leads nowhere, named by --config, does not "not exist" ----------

@pytest.mark.parametrize("argv", [("rules", "check"), ("check", "app.py")])
def test_a_named_link_that_leads_nowhere_gets_no_line_that_it_does_not_exist(tmp_path, argv):
    root = _project(tmp_path / "p", rules=None)
    os.symlink("nothere.yaml", root / "dang.yaml")
    script = ("import sys; from headrace import cli; sys.argv = ['headrace', *sys.argv[1:]]; sys.exit(cli.main())")
    env = {key: value for key, value in os.environ.items() if not key.startswith("HEADRACE_") or key == "HEADRACE_KEY_DIR"}
    env["PYTHONPATH"] = os.pathsep.join(sys.path)
    done = subprocess.run([sys.executable, "-c", script, *argv, "--config", "dang.yaml"], cwd=root, env=env,
                          capture_output=True, text=True, timeout=120)
    assert "does not exist" not in done.stdout + done.stderr, done.stdout + done.stderr
    assert "dang.yaml" in done.stdout + done.stderr


# ---------- G6: pre-commit with no source file staged prints the finding once ----------

def _git(root, *argv):
    subprocess.run(["git", *argv], cwd=root, check=True, capture_output=True,
                   env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})


def test_pre_commit_with_only_a_non_source_file_prints_the_finding_once(tmp_path):
    root = _project(tmp_path / "p", files=())
    (root / "data.xyz").write_text("x\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "data.xyz")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and out.count(FINDING) == 1, out
    assert "❌ check did not pass: 1 file does not pass (.headrace/rules.yaml); fix them and try again" in out, out


def test_pre_commit_with_a_source_file_keeps_the_group(tmp_path):
    root = _project(tmp_path / "p")
    _git(root, "init", "-q")
    _git(root, "add", "app.py")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and out.count(FINDING) == 1, out
    assert "❌ every file (1): the rules file cannot be loaded" in out, out
    assert "1 file does not pass: every file (the rules file cannot be loaded)" in out, out


# ---------- G7: generate_rules proposes nothing while the rules file cannot be loaded ----------

def _t_go(tmp_path, rules):
    from test_init_proposals_trial import make_t_go
    root = make_t_go(tmp_path / "t_go")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def test_generate_rules_proposes_nothing_while_the_rules_file_cannot_be_loaded(tmp_path):
    from headrace import Headrace
    root = _t_go(tmp_path, NOT_A_MAPPING)
    with inside(root):
        answer = Headrace(str(root)).generate_rules()
    assert "proposals" not in answer and "exemptions" not in answer and "overrides" not in answer, answer
    assert not any(note.startswith("proposed ") for note in answer["notes"]), answer["notes"]
    assert answer["notes"][-1] == FINDING.replace(".headrace/rules.yaml", ".headrace/rules.yaml"), answer["notes"]


def test_the_generate_rules_tool_proposes_nothing_and_says_why_once(tmp_path):
    root = _t_go(tmp_path, NOT_A_MAPPING)
    answer = tool(root, "generate_rules", {})
    assert "proposals" not in answer and "exemptions" not in answer and "overrides" not in answer, answer
    assert sum(FINDING in note for note in answer["notes"]) == 1, answer["notes"]


# ---------- G5 (L9): the documents name the exception of a link that leads nowhere ----------

@pytest.mark.parametrize("document, start", [
    ("CONFIG.md", "1. An explicitly specified rules file:"),
    ("docs/GUIDE.md", "| `HEADRACE_CONFIG` |"),
    ("docs/API.md", "| `config_path` |")])
def test_the_fallback_of_a_named_file_that_does_not_exist_names_the_link_exception(document, start):
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / document).read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith(start))
    assert "does not exist" in line and "a symbolic link that leads nowhere is a rules file that cannot be loaded" in \
        line, line
