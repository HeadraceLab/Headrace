"""The directory result and `check_project` while the rules file cannot be loaded (the designer's answer 1.3 B, the
lead's ruling B1 of 2026-11-30, stream rules-unloadable, milestone 4): one finding per file result, so that every
result entry, every count and every verdict agree; a not-checked file that has a result entry carries it too and stays
counted as not checked; a directory result with no file result at all carries the finding once, in a result of the
rules file's own (as a project finding), and only then."""
import json

import pytest

from conformance.entry_calls import cli, tool

NOT_A_MAPPING = "- a\n- b\n"
SOURCE = "def main():\n    return 1\n"


def _project(root, files, enforcement=None):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(NOT_A_MAPPING, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": enforcement}), encoding="utf-8")
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(SOURCE if rel.endswith(".py") else "text\n", encoding="utf-8")
    return root


def _found(violations):
    return [v["file"] for v in violations if v["type"] == "rules_file"]


@pytest.fixture
def three(tmp_path):
    return _project(tmp_path, ["src/a.py", "src/b.py", "src/c.py"])


def test_check_dir_one_finding_per_file_result_and_every_count_agrees(three):
    code, out = cli(three, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100)
    assert sorted(_found(answer["violations"])) == ["src/a.py", "src/b.py", "src/c.py"]
    assert [entry["go_ahead"] for entry in answer["files"]] == [False, False, False]
    assert answer["summary"].startswith("❌ high risk (max 100/100): 3 of 3 files do not pass; 3 errors"), answer


def test_report_json_counts_every_file_as_failed(three):
    code, out = cli(three, "report", "--format", "json")
    summary = json.loads(out)["summary"]
    assert (summary["go_ahead"], summary["failed_files"], summary["max_risk_score"]) == (False, 3, 100), summary


def test_check_project_fails_every_file(three):
    answer = tool(three, "check_project", {"path": "."})
    assert (answer["go_ahead"], answer["risk_score"]) == (False, 100)
    assert answer["summary"].startswith("❌ high risk (max 100/100): 3 of 3 files do not pass"), answer["summary"]


def test_a_not_checked_file_with_an_entry_carries_it_and_stays_counted_as_not_checked(tmp_path):
    root = _project(tmp_path, ["app.py", "gen/made.py"], enforcement={"ignore_patterns": ["gen/**"]})
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert code == 1 and sorted(_found(answer["violations"])) == ["app.py", "gen/made.py"]
    assert answer["files_not_checked"] == {"total": 1, "by_kind": {"ignore_patterns": 1}}
    # one number of files that do not pass, the not-checked one among them (the lead's L1 after the review)
    assert answer["summary"].startswith("❌ high risk (max 100/100): 2 files do not pass; 1 of them not checked "
                                        "(ignore_patterns 1)"), answer["summary"]


@pytest.mark.parametrize("files", [[], ["docs/notes.txt"]], ids=["empty", "no-file-result"])
def test_a_directory_with_no_file_result_carries_the_finding_once(tmp_path, files):
    root = _project(tmp_path, ["app.py", *files])
    (root / "docs").mkdir(exist_ok=True)
    code, out = cli(root, "check", "docs", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    assert _found(answer["violations"]) == [".headrace/rules.yaml"], answer["violations"]


def test_check_project_of_a_directory_with_no_file_result_fails(tmp_path):
    root = _project(tmp_path, ["app.py"])
    (root / "docs").mkdir()
    answer = tool(root, "check_project", {"path": "docs"})
    assert (answer["go_ahead"], answer["risk_score"]) == (False, 100), answer


def test_a_single_not_checked_result_says_it_does_not_pass(tmp_path):
    root = _project(tmp_path, ["README.md"])
    code, out = cli(root, "check", "README.md", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_level"]) == (1, False, "not_checked"), answer
    assert answer["summary"] == ("❌ high risk (100/100): ⏭️ not checked, Headrace has no checks for .md files: "
                                 "README.md"), answer["summary"]
