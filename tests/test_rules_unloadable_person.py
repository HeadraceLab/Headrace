"""The outputs for a person of a directory result while the rules file cannot be loaded (the lead's ruling on
milestone 9 of stream rules-unloadable, 2026-11-30): the finding printed once, first, with "every file" and the number;
a file whose only shown finding is this one not named; a file with findings of its own named with those; the lists of
the files that do not pass say "every file"; the verdict and the counts as before; the JSON keeps one finding per file
result. The project: three files, src/c.py with a naming warning of its own, each without a test file (an info)."""
import html
import json
import subprocess

import pytest

from conformance.entry_calls import cli

WORDS = ("the rules file .headrace/rules.yaml cannot be loaded (top level should be a mapping): no file passes until a "
         "person repairs it (the agent's tools cannot write it); headrace rules check tells what is wrong")
SUGGESTION = "repair .headrace/rules.yaml by hand (headrace rules check names the problem), then check again"


def _project(root, count=3):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("- a\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "tests").mkdir()
    for name in ("a", "b", *(f"f{i}" for i in range(count - 3))):
        (root / "src" / f"{name}.py").write_text(f"def {name}_main():\n    return 1\n", encoding="utf-8")
        if name.startswith("f"):  # a file whose only finding is the rules file's
            (root / "tests" / f"test_{name}.py").write_text("def test_it():\n    assert True\n", encoding="utf-8")
    (root / "src" / "c.py").write_text("def BadName():\n    return 1\n", encoding="utf-8")
    for argv in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)
    return root


@pytest.fixture
def three(tmp_path):
    return _project(tmp_path / "three")


def test_check_text_prints_the_finding_once_first_and_names_no_file_for_it(three):
    code, out = cli(three, "check", ".")
    lines = out.splitlines()
    assert code == 1 and "Files that do not pass (3): every file (the rules file cannot be loaded)" in lines, out
    found = lines.index("Found 7 violations:")  # the count as before
    assert lines[found + 1:found + 4] == [f"  ❌ [rules_file] (every file: 3) {WORDS}", f"     Suggestion: {SUGGESTION}",
                                          "  ⚠️ [naming] (src/c.py:1) function name 'BadName' does not follow the "
                                          "naming convention"], out
    assert out.count(WORDS) == 1


def test_check_markdown_folds_the_list_and_the_rows(three):
    code, out = cli(three, "check", ".", "--format", "markdown")
    assert code == 1 and "## Files that do not pass\n\n- every file (3): the rules file cannot be loaded\n" in out, out
    rows = [line for line in out.splitlines() if line.startswith("| rules_file |")]
    assert rows == [f"| rules_file | error | {WORDS} | every file: 3 |  |"], rows
    assert out.index("| rules_file |") < out.index("| naming |")


def test_report_markdown_verdict_and_details(three):
    code, out = cli(three, "report", "--format", "markdown")
    assert "- **Verdict**: ❌ 3 files do not pass: every file (the rules file cannot be loaded)" in out, out
    details = out.split("## File Details\n\n", 1)[1]
    assert details.startswith(f"### Every file (3): the rules file cannot be loaded\n\n- ❌ {WORDS}\n\n"), details
    assert out.count(WORDS) == 1
    assert "### src/c.py (risk score 100/100, ❌ does not pass)\n\n- ⚠️ function name 'BadName'" in details


def test_report_html_one_row(three):
    code, out = cli(three, "report", "--format", "html")
    assert out.count(html.escape(WORDS)) == 1 and "<td>every file: 3</td>" in out, out
    assert "❌ 3 files do not pass: every file (the rules file cannot be loaded)" in out


def test_pre_commit_prints_the_group_first_and_names_only_the_file_with_its_own(three):
    code, out = cli(three, "pre-commit", "--staged")
    assert code == 1 and out.count(WORDS) == 1, out
    assert out.startswith(f"\n❌ every file (3): the rules file cannot be loaded\n   - {WORDS}\n"), out
    assert "src/a.py" not in out.split("Skipped:")[0] and "⛔ src/c.py does not pass (100/100, error-level " \
        "violations exist): 1 error, 1 warning, 1 info" in out, out
    assert out.rstrip().endswith("❌ check did not pass: 3 files do not pass: every file (the rules file cannot be "
                                 "loaded); fix them and try again"), out


def test_the_json_keeps_one_finding_per_file_result(three):
    answer = json.loads(cli(three, "check", ".", "--format", "json")[1])
    assert sum(v["message"] == WORDS for v in answer["violations"]) == 3


@pytest.mark.parametrize("argv", [("check", "."), ("check", ".", "--format", "markdown"),
                                  ("report", "--format", "markdown"), ("report", "--format", "html"),
                                  ("pre-commit", "--staged")])
def test_thirty_files_print_the_finding_once_and_no_list_of_names(tmp_path, argv):
    out = cli(_project(tmp_path / "thirty", 30), *argv)[1]
    assert out.count(html.escape(WORDS) if "html" in argv else WORDS) == 1, out
    assert "src/f9.py" not in out.replace("Skipped", "\0").split("\0")[0], out  # no name but in the skipped notes
