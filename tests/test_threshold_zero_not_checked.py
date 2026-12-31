"""Under a blocking rule at threshold 0 a file no check ran for does not pass (the designer's note on reading 2 of
2026-11-29: the project wrote "act at every risk"), and every message that refuses it says that the file was not
checked, so that "0/100" is not read as a verdict: the line pre-commit prints per file, the listing of check <dir>
and report's verdict (8f1d226b built it for the enforcement messages). The directory's summary counts true: the
checked files that do not pass of the checked files, and apart the files not checked that do not pass (it read "2 of
1 checked file do not pass"). Under any other threshold nothing changes (review of designer10-small, "old, apart")."""
import json

import pytest

from conformance.entry_calls import cli, git_staged

CODE = "def some_value():\n    return 1\n"
RULES = ("scope: ['src/**']\ntest_presence:\n  enabled: false\nexemptions:\n  - pattern: src/legacy.py\n"
         "    reason: kept as it is\n")


def _project(base, threshold):
    rules = [{"name": "zero", "threshold": threshold, "check_type": "pre-write", "blocking": True}]
    files = {"pyproject.toml": "", ".headrace/rules.yaml": RULES, "src/clean.py": CODE, "src/legacy.py": CODE,
             "tools/build.py": CODE,
             ".headrace/enforcement.json": json.dumps({"enforcement": {"enabled": True, "rules": rules}})}
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    return base


def test_pre_commit_says_which_refused_file_was_not_checked(tmp_path):
    root = _project(tmp_path, 0)
    git_staged(root)
    code, out = cli(root, "pre-commit", "--staged")
    lines = [line.strip() for line in out.splitlines() if line.strip().startswith("⛔")]
    assert code == 1 and lines == [
        "⛔ src/clean.py does not pass (0/100, risk score reached threshold 0): 0 errors, 0 warnings, 0 info",
        "⛔ src/legacy.py does not pass (0/100, risk score reached threshold 0; the file was not checked): "
        "0 errors, 0 warnings, 0 info"], out  # tools/build.py, outside the scope, is outside the rules (Q6 B)


def test_check_of_a_directory_lists_and_counts_true(tmp_path):
    root = _project(tmp_path, 0)
    code, out = cli(root, "check", ".")
    assert code == 1 and "Files that do not pass (2): src/clean.py, src/legacy.py (not checked)" in out.splitlines(), out
    code, out = cli(root, "check", ".", "--format", "json")
    assert json.loads(out)["summary"] == (
        "❌ high risk (max 0/100): 1 of 1 checked file does not pass; 2 files not checked (exempt 1, outside the scope 1), "
        "of which 1 does not pass at threshold 0; 0 errors, 0 warnings, 0 info")  # tools/build.py: outside the scope


def test_report_names_which_refused_file_was_not_checked(tmp_path):
    root = _project(tmp_path, 0)
    code, out = cli(root, "report", ".", "--format", "json")
    assert json.loads(out)["summary"]["verdict"] == (
        "❌ 2 files do not pass: src/clean.py, src/legacy.py (not checked); 2 files not checked (exempt 1, outside the "
        "scope 1)")  # tools/build.py is counted and passes: outside the rules (scope-empty, H1)


@pytest.mark.parametrize("threshold", [1, 60])
def test_under_another_threshold_nothing_changes(tmp_path, threshold):
    root = _project(tmp_path, threshold)
    code, out = cli(root, "check", ".", "--format", "json")
    assert json.loads(out)["summary"] == ("✅ low risk (max 0/100): 1 checked file passes; 2 files not checked "
                                          "(exempt 1, outside the scope 1); 0 errors, 0 warnings, 0 info")
    git_staged(root)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 0 and "⛔" not in out and "was not checked" not in out


# ---------- The review of followups-1130: every place the refusal is made says it (the lead's rulings 1 to 4) ----------

ZERO = json.dumps({"enforcement": {"enabled": True, "rules": [
    {"name": "z", "threshold": 0, "check_type": "pre-write", "blocking": True}]}})


def _files(base, files):
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    return base


def test_the_markdown_listing_marks_a_file_that_was_not_checked(tmp_path):
    root = _project(tmp_path, 0)
    code, out = cli(root, "check", ".", "--format", "markdown")
    assert code == 1 and "- src/clean.py (0/100)" in out.splitlines(), out
    assert "- src/legacy.py (not checked) (0/100)" in out.splitlines(), out


def test_the_closing_line_of_pre_commit_marks_the_files_that_were_not_checked(tmp_path):
    root = _project(tmp_path, 0)
    git_staged(root)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and out.splitlines()[-1] == (
        "❌ check did not pass: 2 files do not pass (src/clean.py, src/legacy.py (not checked)); fix them and try "
        "again"), out  # tools/build.py, outside the scope, passes (the designer's answer Q6 B of 2026-11-30)


def test_the_lines_of_an_r_project_s_other_files_say_they_were_not_checked(tmp_path):
    """The R project files pre-commit checks apart (cli_r_findings): data, a file outside scope, the manifests and the
    rules file are results no check ran for (the reviewer's project)"""
    root = _files(tmp_path, {"DESCRIPTION": "Package: x\n", "R/a.R": "load_items <- function() 1\n",
                             "data/x.csv": "1\n", "notes.txt": "z\n", "out/y.rds": "1\n",
                             ".headrace/rules.yaml": "scope: ['R/**', 'out/**']\nexemptions:\n  - pattern: data/**\n"
                                                   "    reason: data\n",
                             ".headrace/enforcement.json": ZERO})
    git_staged(root)
    code, out = cli(root, "pre-commit", "--staged")
    lines = {line.strip().split(" does not pass ")[0][2:]: line.strip() for line in out.splitlines()
             if line.strip().startswith("⛔")}
    assert code == 1 and lines["R/a.R"] == ("⛔ R/a.R does not pass (0/100, risk score reached threshold 0): 0 errors, "
                                            "0 warnings, 0 info"), out
    assert lines["out/y.rds"] == ("⛔ out/y.rds does not pass (0/100, risk score reached threshold 0; the file was "
                                  "not checked): 0 errors, 0 warnings, 0 info"), out
    # the files outside the scope (data/x.csv is exempt too; the scope comes first) are outside the rules and pass,
    # as in their directory (the designer's answer Q6 B of 2026-11-30)
    assert not {"DESCRIPTION", "data/x.csv", "notes.txt", ".headrace/rules.yaml"} & set(lines), out
    assert "out/y.rds (not checked)" in out.splitlines()[-1] and "R/a.R," in out.splitlines()[-1], out


def test_a_directory_where_no_file_was_checked_says_why_it_does_not_pass(tmp_path):
    root = _files(tmp_path, {"pyproject.toml": "", "src/legacy.py": CODE, ".headrace/enforcement.json": ZERO,
                             ".headrace/rules.yaml": "scope: ['src/**']\nexemptions:\n  - pattern: src/legacy.py\n"
                                                   "    reason: kept\n"})
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False)
    assert answer["summary"] == ("❌ high risk (max 0/100): no file under . was checked, exempt from checks (kept); 1 "
                                 "file not checked (exempt 1), of which 1 does not pass at threshold 0; 0 errors, 0 "
                                 "warnings, 0 info"), answer
    assert answer["risk_level"] == "high"  # as a directory whose project findings alone refuse it (rule 3)
    code, out = cli(root, "check", ".")
    assert "Verdict: ❌ does not pass" in out.splitlines() and "Files that do not pass (1): src/legacy.py (not checked)" \
        in out.splitlines(), out


def test_the_check_of_one_file_not_checked_gives_the_reason_it_does_not_pass(tmp_path):
    """check <file> of an exempt file at threshold 0 exits 1; its text gave only the not-checked verdict. The Reason
    line a checked file gets is given, with the word"""
    root = _project(tmp_path, 0)
    code, out = cli(root, "check", "src/legacy.py")
    assert code == 1 and "Reason: risk score reached threshold 0; the file was not checked" in out.splitlines(), out
    code, out = cli(root, "check", "src/clean.py")
    assert code == 1 and "Reason: risk score reached threshold 0" in out.splitlines(), out


LEVEL = ("`not_checked` when no check ran for the file (its risk score is 0, and it blocks only under a blocking rule "
         "whose `threshold` is 0, which refuses it with that level kept, except a file outside `scope`, which no rule "
         "refuses; a directory under which no file was checked is then `high`)")  # Q6 B: the exception (review L1)


def test_the_readme_says_when_a_file_not_checked_blocks(tmp_path):
    """GUIDE's sentence on risk_level said a not_checked file does not block (the second look, ruling 2); the level
    is kept for the file and the directory's is high, as the test above holds"""
    from pathlib import Path
    root = _project(tmp_path, 0)
    code, out = cli(root, "check", "src/legacy.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_level"]) == (1, False, "not_checked")
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert LEVEL in readme


UNLOADABLE = "scope: [src/**\n"  # not valid YAML: the rules file cannot be loaded (rules-unloadable)


def _state(base, unloadable: bool, zero: bool):
    rules = [{"name": "z", "threshold": 0, "check_type": "pre-write", "blocking": True}] if zero else []
    files = {"pyproject.toml": "", "src/clean.py": CODE, "src/skip.py": CODE,
             ".headrace/rules.yaml": UNLOADABLE if unloadable else "test_presence:\n  enabled: false\n",
             ".headrace/enforcement.json": json.dumps({"enforcement": {"enabled": True, "ignore_patterns": ["src/skip.py"],
                                                                     "rules": rules}})}
    root = _files(base, files)
    git_staged(root)
    return {"summary": json.loads(cli(root, "check", ".", "--format", "json")[1])["summary"],
            "listing": [line for line in cli(root, "check", ".")[1].splitlines() if line.startswith("Files that")],
            "closing": cli(root, "pre-commit", "--staged")[1].splitlines()[-1],
            "verdict": json.loads(cli(root, "report", ".", "--format", "json")[1])["summary"]["verdict"]}


def test_threshold_zero_and_an_unloadable_rules_file_each_give_their_sentences_and_together_the_second(tmp_path):
    """The merge of main dbd94167 (rules-unloadable): a rule at threshold 0 that refuses a file not checked gives A5's
    words; a rules file that cannot be loaded gives its folding ("every file") and its count of the files not
    checked among those that do not pass; with both, every file carries the rules file's finding, which refuses it
    first, so the outputs are the second state's: a file refused by a finding is not one the threshold refuses"""
    zero = _state(tmp_path / "zero", unloadable=False, zero=True)
    assert zero["summary"].startswith("❌ high risk (max 0/100): 1 of 1 checked file does not pass; 1 file not checked "
                                      "(ignore_patterns 1), of which 1 does not pass at threshold 0;"), zero
    assert zero["listing"] == ["Files that do not pass (2): src/clean.py, src/skip.py (not checked)"]
    assert "src/skip.py (not checked)" in zero["closing"] and "src/skip.py (not checked)" in zero["verdict"]
    unloadable = _state(tmp_path / "unloadable", unloadable=True, zero=False)
    assert unloadable["summary"].startswith("❌ high risk (max 100/100): 2 files do not pass; 1 of them not checked "
                                            "(ignore_patterns 1);"), unloadable
    assert unloadable["listing"] == ["Files that do not pass (2): every file (the rules file cannot be loaded)"]
    assert unloadable["verdict"] == ("❌ 2 files do not pass: every file (the rules file cannot be loaded); 1 of them "
                                     "not checked (ignore_patterns 1)")
    assert "(not checked)" not in unloadable["closing"] and "at threshold" not in unloadable["summary"]
    both = _state(tmp_path / "both", unloadable=True, zero=True)
    assert both == unloadable
