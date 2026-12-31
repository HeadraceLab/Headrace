"""The repairs of the independent review of stream rules-unloadable (the lead's rulings of 2026-11-30): M1 a link that
leads nowhere named by --config or HEADRACE_CONFIG is the state too (a named file that does not exist is not); M2
`headrace baseline` refuses in the state; L1 one number of files that do not pass in every output; L2 check_project's
summary carries the reason; L3 the instructions say that nothing passes; and pre-commit's buffered lines survive an
exception."""
import json
import os
import sys

import pytest

from _instructions_budget import budgeted_length
from conformance.entry_calls import cli, inside, instructions, quiet, tool
from headrace import mcp_server

NOT_A_MAPPING = "- a\n- b\n"
SOURCE = "def main():\n    return 1\n"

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


def _rules_findings(answer):
    return [v for v in answer["violations"] if v["type"] == "rules_file"]


# ---------- M1 ----------

@pytest.mark.parametrize("where", ["inside", "outside"])
def test_config_naming_a_link_that_leads_nowhere_is_the_state(tmp_path, where):
    root = _project(tmp_path / "p", rules=None)
    link = (root if where == "inside" else tmp_path) / "dang.yaml"
    os.symlink("nothere.yaml", link)
    named = "dang.yaml" if where == "inside" else str(link)
    code, out = cli(root, "check", "app.py", "--format", "json", "--config", named)
    found = _rules_findings(json.loads(out))
    assert code == 1 and len(found) == 1, out
    assert found[0]["message"].startswith(f"the rules file {named} cannot be loaded ({os.strerror(2)})"), found


def test_headrace_config_naming_a_link_that_leads_nowhere_is_the_state(tmp_path, monkeypatch):
    from headrace.mcp_server import _guard_at
    root = _project(tmp_path / "p", rules=None)
    os.symlink("nothere.yaml", root / "dang.yaml")
    monkeypatch.setenv("HEADRACE_CONFIG", str(root / "dang.yaml"))
    monkeypatch.chdir(root)
    result = quiet(quiet(_guard_at, str(root)).check_file, "app.py")
    assert not result.go_ahead and [v.type for v in result.violations].count("rules_file") == 1


def test_config_naming_a_file_that_does_not_exist_is_not_the_state(tmp_path):
    root = _project(tmp_path / "p", rules=None)
    code, out = cli(root, "check", "app.py", "--format", "json", "--config", "missing.yaml")
    assert code == 0 and not _rules_findings(json.loads(out)), out


# ---------- M2 ----------

def test_baseline_refuses_and_writes_nothing(tmp_path, capsys):
    root = _project(tmp_path / "p")
    from headrace.cli import main
    saved = sys.argv
    sys.argv = ["headrace", "baseline"]
    try:
        with inside(root):
            code = main()
    finally:
        sys.argv = saved
    printed = capsys.readouterr()
    assert code == 1 and not (root / ".headrace" / "baseline.json").exists(), printed
    assert "the rules file .headrace/rules.yaml cannot be loaded (top level should be a mapping)" in printed.err, printed
    assert "left out" not in printed.out + printed.err and "could not be read" not in printed.out + printed.err


def test_baseline_leaves_an_existing_file_untouched(tmp_path):
    root = _project(tmp_path / "p")
    old = b'{"headrace_baseline": 4, "files": {}, "findings": []}\n'
    (root / ".headrace" / "baseline.json").write_bytes(old)
    for argv in (("baseline",), ("baseline", "--force"), ("baseline", "--update")):
        assert cli(root, *argv)[0] == 1, argv
        assert (root / ".headrace" / "baseline.json").read_bytes() == old, argv


# ---------- L1 ----------

@pytest.fixture
def mixed(tmp_path):
    return _project(tmp_path / "mixed", files=("app.py", "lib.py", "mix/m.py", "gen/a.py", "gen/b.py"),
                    enforcement={"ignore_patterns": ["gen/**"]})


def test_one_number_of_files_that_do_not_pass_in_every_output(mixed):
    summary = json.loads(cli(mixed, "check", ".", "--format", "json")[1])["summary"]
    assert summary.startswith("❌ high risk (max 100/100): 5 files do not pass; 2 of them not checked "
                              "(ignore_patterns 2); 5 errors"), summary
    assert "Files that do not pass (5): every file (the rules file cannot be loaded)" in cli(mixed, "check", ".")[1]
    report = json.loads(cli(mixed, "report", "--format", "json")[1])["summary"]
    assert report["failed_files"] == 5 and report["verdict"] == (
        "❌ 5 files do not pass: every file (the rules file cannot be loaded); 2 of them not checked "
        "(ignore_patterns 2)"), report
    assert tool(mixed, "check_project", {"path": "."})["summary"] == summary.replace("; 5 errors", "; 5 errors", 1)


# ---------- L2 ----------

def test_check_project_summary_carries_the_reason(tmp_path):
    root = _project(tmp_path / "p", files=("app.py", "lib.py"))
    answer = tool(root, "check_project", {"path": ".", "detail": "summary"})
    reasons = {entry["block_reason"] for entry in answer["files"]}
    assert reasons == {"the rules file .headrace/rules.yaml cannot be loaded (top level should be a mapping): no file "
                       "passes until a person repairs it (the agent's tools cannot write it); headrace rules check "
                       "tells what is wrong"}, answer["files"]


# ---------- L3 ----------

def test_the_instructions_say_that_nothing_passes(tmp_path):
    """While the rules file cannot be loaded the sentence says that nothing passes. The text is within the limit with
    the project directory, named whole, counted at 120 characters (the designer's answer 5 B of 2026-12-03,
    tests/_instructions_budget.py): this form, a rules file that cannot be loaded, is held here"""
    root = _project(tmp_path / "p")
    text = instructions(root)
    assert ("While the rules file cannot be loaded, no check passes and no write goes through until a person repairs "
            "it; the session tries it again at each check.") in text, text
    assert budgeted_length(text, root) <= mcp_server.INSTRUCTIONS_MAX_CHARS, len(text)


def test_the_instructions_of_a_project_in_order_do_not(tmp_path):
    assert "cannot be loaded" not in instructions(_project(tmp_path / "p", rules="size:\n  max_file_lines: 400\n"))


# ---------- the note on pre-commit ----------

def test_the_buffered_lines_are_printed_when_the_call_raises(capsys):
    from headrace.cli_rules_fold import group_first

    def call():
        print("a file's lines")
        raise RuntimeError("stop")
    with pytest.raises(RuntimeError):
        group_first(call, [])
    assert capsys.readouterr().out == "a file's lines\n"
