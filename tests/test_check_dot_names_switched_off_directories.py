"""`check .` names a directory a planted file switched off, with that file (design K5, line L1, "Where L1 stopped";
the designer's condition on his answer 1 (a) of 2026-12-19: "the line should name the file and the directory it
switches off, in both the single-file and the `check .` answers"; the lead's ruling: the directory has a count of its
own, never inside files_not_checked.total, and the verdict says "3 checked files pass; 1 directory not checked").

The walk's record (Headrace.directories_not_entered) reaches the directory's answer: the JSON key
directories_not_entered (complete in the command line's JSON and SARIF; first SKIPS_SHOWN in check_project, with
directories_not_entered_count), the text and Markdown lines (source_links.switched_off_lines), the verdict words, the
report's Not entered row, and `check <the directory itself>`. Then two points the lead ruled on 2026-12-20: (a)
check_dependency names the file that switched its source's directory off; (b) pre-commit says it once."""
import json
import sys

import pytest

BAD = "def BadFunctionName(:\n    return 0\n"
NEW_NOTE = ("src/views/CMakeCache.txt: marks src/views as a CMake build tree, a directory the scan does not enter; "
            "no file under it is checked")
RECORD = {"path": "src/views", "by": "src/views/CMakeCache.txt", "rule": "cmake build tree", "note": NEW_NOTE}


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def planted(tmp_path):
    """The five-file project of question 1: an empty CMakeCache.txt anyone can commit switches src/views off"""
    return _tree(tmp_path / "proj", {"pyproject.toml": "", "src/views/CMakeCache.txt": "", "src/views/page.py": BAD,
                                     "src/repositories/repo.py": "def g():\n    return 2\n",
                                     "web/node_modules/m.py": BAD})


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def test_check_dot_as_json_names_the_directory_and_the_file(planted, monkeypatch, capsys):
    code, out = _cli(planted, monkeypatch, capsys, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True
    assert answer.get("directories_not_entered") == [RECORD]
    assert answer["files_not_checked"]["total"] == 0  # never counted among the files (the lead's ruling)
    assert "): 1 checked file passes; 1 directory not checked; " in answer["summary"], answer["summary"]


def test_a_directory_skipped_by_its_own_name_is_not_named(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", "src/a.py": "x = 1\n", "web/node_modules/m.py": BAD})
    code, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert "directories_not_entered" not in answer and "directory not checked" not in answer["summary"]


def test_check_dot_as_text_and_markdown_names_them(planted, monkeypatch, capsys):
    code, out = _cli(planted, monkeypatch, capsys, "check", ".")
    assert NEW_NOTE in out.splitlines()
    assert "1 checked file passes" in out.splitlines() and "1 directory not checked" in out.splitlines()
    code, out = _cli(planted, monkeypatch, capsys, "check", ".", "--format", "markdown")
    assert NEW_NOTE in out


def test_check_dot_as_sarif_names_them_with_the_directory_s_location(planted, monkeypatch, capsys):
    code, out = _cli(planted, monkeypatch, capsys, "check", ".", "--format", "sarif")
    invocation = json.loads(out)["runs"][0]["invocations"][0]
    found = [item for item in invocation["toolExecutionNotifications"] if item["message"]["text"] == NEW_NOTE]
    assert [item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for item in found] == ["src/views"]
    assert invocation["properties"]["directories_not_entered"] == [RECORD]


def test_the_count_and_the_bound_in_check_project(tmp_path):
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    files = {"pyproject.toml": "", "src/ok.py": "x = 1\n"}
    count = SKIPS_SHOWN + 2
    files.update({f"b{index:02d}/CMakeCache.txt": "" for index in range(count)})
    root = _tree(tmp_path / "many", files)
    for detail in ("full", "summary"):
        answer = _tool("check_project").execute_tool(Headrace(str(root)), {"detail": detail})
        assert len(answer.get("directories_not_entered") or ()) == SKIPS_SHOWN, detail
        assert answer.get("directories_not_entered_count") == count
        assert f"): 1 checked file passes; {count} directories not checked; " in answer["summary"]


def test_check_project_of_the_planted_project_names_it(planted):
    from headrace import Headrace
    answer = _tool("check_project").execute_tool(Headrace(str(planted)), {})
    assert answer.get("directories_not_entered") == [RECORD] and answer.get("directories_not_entered_count") == 1


def test_report_names_them(planted, monkeypatch, capsys):
    code, out = _cli(planted, monkeypatch, capsys, "report", ".", "--format", "json")
    assert json.loads(out)["directories_not_entered"] == [RECORD]
    code, out = _cli(planted, monkeypatch, capsys, "report", ".", "--format", "markdown")
    assert NEW_NOTE in out


def test_check_of_the_directory_itself_names_its_path_and_the_file(planted, monkeypatch, capsys):
    code, out = _cli(planted, monkeypatch, capsys, "check", "src/views", "--format", "json")
    answer = json.loads(out)
    assert "(src/views, marked by src/views/CMakeCache.txt)" in answer["summary"], answer["summary"]
    assert answer.get("directories_not_entered") == [RECORD]


# ---------- the lead's points (a) and (b) of 2026-12-20 ----------

def test_check_dependency_names_the_file_that_switched_its_source_s_directory_off(planted):
    from headrace import Headrace
    from headrace.core_road import road
    with road():
        answer = _tool("check_dependency").execute_tool(Headrace(str(planted)), {"source": "src/views/page.py",
                                                                                 "target": "os"})
    assert answer["skipped_checks"][:2] == ["file under a directory the scan skips (views)", NEW_NOTE]
    assert [(record["cause"], record["covers"], record["source"]) for record in answer.get("skips")] == [
        ("role", "src/views", "src/views/CMakeCache.txt")]


def test_left_out_mark_stays_a_predicate_that_hands_no_reason(planted):
    from headrace import Headrace
    from headrace.result_notes import check_in_hand, cuts_in_hand
    guard = Headrace(str(planted))
    with check_in_hand():
        assert guard._checker.left_out_mark("src/views/page.py") is not None
        assert cuts_in_hand() == ()


@pytest.mark.parametrize("staged", [True, False])
def test_pre_commit_says_it_once(planted, monkeypatch, capsys, staged):
    import subprocess
    from headrace.cli_commands import run_pre_commit

    def git(*args):
        subprocess.run(["git", "-C", str(planted), *args], check=True, capture_output=True)
    (planted / "src" / "views" / "page.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    git("init", "-q")
    git("add", "-A", "-f")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    (planted / "src" / "views" / "page.py").write_text(BAD, encoding="utf-8")
    if staged:
        git("add", "-f", "src/views/page.py")
    monkeypatch.chdir(planted)
    assert run_pre_commit(staged=staged) == 0
    out = capsys.readouterr().out
    assert "marked by src/views/CMakeCache.txt" in out  # the summary's line
    assert f"Skipped: {NEW_NOTE}" not in out  # and no second line of the same fact


def test_report_s_verdict_counts_the_directory_as_check_s_does(planted, monkeypatch, capsys):
    """One sentence for the two outputs of the same state (rule 3 of 2026-12-08; the lead's ruling on point 7)"""
    code, out = _cli(planted, monkeypatch, capsys, "check", ".", "--format", "json")
    words = "1 checked file passes; 1 directory not checked"
    assert words in json.loads(out)["summary"]
    for fmt in ("markdown", "json"):
        code, out = _cli(planted, monkeypatch, capsys, "report", ".", "--format", fmt)
        assert words in out, fmt
