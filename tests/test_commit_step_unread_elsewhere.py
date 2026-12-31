"""A changed file that the scan cannot read and that has no result in the run (cell U6 of the line "a git that cannot
answer", the lead's ruling L4 of 2026-12-26, put to the designer): `check app --base` while it lies outside app, or
pre-commit while it is staged and another file is not. Where no changed file under the path can take the finding, the line
and ONE record for the run stand on every result; where the run has no result, one of the unread file carries them. "A
stderr warning and exit 0 with no text, JSON or SARIF record is that silent pass"."""
import json

import pytest

from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from unread_changed_files import (READ, SINCE, THEIR, UNREAD, answer, cycle_findings, entries, exempt, python, said,
                                  step_records, the_scan_refuses_the_mark)  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("the_scan_refuses_the_mark")
LINE = said("base", "lib/x.py")[0]


def _outside(tmp_path):
    return python(tmp_path, {"app/a.py": READ, "lib/x.py": READ}, {"lib/x.py": UNREAD})


@pytest.mark.parametrize("target", ["app", "app/a.py"])
def test_with_nothing_changed_under_the_path_the_unread_file_has_the_line(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                          capsys, target):
    repo = _outside(tmp_path)
    code, found = answer(monkeypatch, capsys, repo, target)
    assert cycle_findings(found) == [] and code == 0 and found["skipped_checks"].count(LINE) == 1
    assert step_records(found) == [("lib/x.py",)]
    assert {file: step_records(entry) for file, entry in entries(found).items()} == {"lib/x.py": [("lib/x.py",)]}
    for format_ in ("text", "markdown", "sarif"):
        code, out = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", format_)
        assert LINE in out and code == 0, (format_, out)


def test_that_result_is_of_a_file_no_check_ran_for(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Nothing says that lib/x.py was checked, or that it passes"""
    repo = _outside(tmp_path)
    monkeypatch.chdir(repo)
    found = answer(monkeypatch, capsys, repo, "app")[1]
    assert entries(found)["lib/x.py"]["risk_level"] == "not_checked" and found["risk_level"] == "not_checked"
    out = run(monkeypatch, capsys, repo, "check", "app", "--base", "HEAD")[1]
    assert "passes" not in out and "no file under app was checked" in out and "for its type" not in out, out


def test_standard_error_still_says_that_nothing_was_checked(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    import sys
    from headrace import cli
    repo = _outside(tmp_path)
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "app", "--base", "HEAD"])
    assert cli.main() == 0
    assert "no file under app that check selects changed since HEAD; nothing was checked" in capsys.readouterr().err


def test_a_threshold_of_0_does_not_refuse_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Such a rule acts on every file that is judged; this one stands there for its line alone"""
    repo = python(tmp_path, {"app/a.py": READ, "lib/x.py": READ,
                             ".headrace/enforcement.json": json.dumps({"rules": [
                                 {"name": "strict", "check_type": "pre-write", "threshold": 0}]})}, {"lib/x.py": UNREAD})
    code, found = answer(monkeypatch, capsys, repo, "app")
    assert code == 0 and found["skipped_checks"].count(LINE) == 1, found["summary"]


def test_a_result_of_the_run_carries_it_where_there_is_one(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """app/a.py changed and cannot take the finding"""
    repo = python(tmp_path, {"app/a.py": READ, "lib/x.py": READ}, {"app/a.py": "X = 2\n", "lib/x.py": UNREAD},
                  exempt("app/a.py"))
    code, found = answer(monkeypatch, capsys, repo, "app")
    assert cycle_findings(found) == [] and code == 0
    assert {file: step_records(entry) for file, entry in entries(found).items()} == {"app/a.py": [("lib/x.py",)]}


def test_several_are_one_record_on_each_result(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Never one for each unread file on each result: the line names the first, and `files` holds them all"""
    names = [f"lib/m{number}.py" for number in range(7)]
    apps = [f"app/a{number}.py" for number in range(3)]
    repo = python(tmp_path, {name: READ for name in apps + names},
                  {**{name: "X = 2\n" for name in apps}, **{name: UNREAD for name in names}}, exempt("app/**"))
    line = SINCE + "lib/m0.py, lib/m1.py, lib/m2.py, and 4 more: " + THEIR
    code, found = answer(monkeypatch, capsys, repo, "app")
    assert code == 0 and step_records(found) == [tuple(names)]
    for entry in entries(found).values():
        assert step_records(entry) == [tuple(names)] and entry["skipped_checks"].count(line) == 1
    assert sorted(entries(found)) == apps


def test_a_result_whose_family_has_the_step_off_does_not_carry_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """So the unread file has a result of its own"""
    repo = python(tmp_path, {"app/A.java": "class A {}\n", "lib/x.py": READ},
                  {"app/A.java": "class A { }\n", "lib/x.py": UNREAD, ".headrace/rules.yaml": (
                      "language: [python, java]\nlanguages:\n  jvm:\n    dependency_cycles:\n      commits: false\n")})
    found = answer(monkeypatch, capsys, repo, "app")[1]
    records = {file: step_records(entry) for file, entry in entries(found).items()}
    assert records == {"app/A.java": [], "lib/x.py": [("lib/x.py",)]}


@pytest.mark.parametrize("switch", ["commits: false", "enabled: false"])
def test_a_check_of_one_such_file_carries_it(tmp_path, git_env, monkeypatch, capsys, switch):  # noqa: F811
    """The answer about one file is one result, so that one says it, in every format: no other result would be shown"""
    repo = python(tmp_path, {"app/A.java": "class A {}\n", "lib/x.py": READ},
                  {"app/A.java": "class A { }\n", "lib/x.py": UNREAD, ".headrace/rules.yaml": (
                      f"language: [python, java]\nlanguages:\n  jvm:\n    dependency_cycles:\n      {switch}\n")})
    code, found = answer(monkeypatch, capsys, repo, "app/A.java")
    assert found["file"] == "app/A.java" and cycle_findings(found) == [] and code == 0
    assert found["skipped_checks"].count(LINE) == 1 and step_records(found) == [("lib/x.py",)]
    for format_ in ("text", "markdown", "sarif"):
        code, out = run(monkeypatch, capsys, repo, "check", "app/A.java", "--base", "HEAD", "--format", format_)
        assert LINE in out and code == 0, (format_, out)


def test_pre_commit_says_it_where_none_of_its_files_is_a_code_file(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """lib/x.py is staged, so pre-commit without --staged checks notes.txt alone, and compares both with HEAD"""
    repo = python(tmp_path, {"lib/x.py": READ, "notes.txt": "one\n"}, {"lib/x.py": UNREAD}, exempt("lib/**"))
    git(repo, "add", "-A")
    write(repo, {"notes.txt": "two\n"})
    code, out = run(monkeypatch, capsys, repo, "pre-commit")
    line, message = said("tree", "lib/x.py")
    assert out.count(f"Skipped: {line}\n") == 1 and message not in out and code == 0, out
    assert "lib/x.py passes" not in out


def test_pre_commit_says_it_once_beside_a_code_file(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {"app/a.py": READ, "lib/x.py": READ}, {"lib/x.py": UNREAD}, exempt("**"))
    git(repo, "add", "-A")
    write(repo, {"app/a.py": "X = 2\n"})
    code, out = run(monkeypatch, capsys, repo, "pre-commit")
    assert out.count(f"Skipped: {said('tree', 'lib/x.py')[0]}\n") == 1 and code == 0, out
