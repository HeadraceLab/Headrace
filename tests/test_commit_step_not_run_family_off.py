"""The commit-time dependency_cycle step that did not run at all, where every file checked is of a family whose commit step is
switched off (the lead's ruling after the look git3b, 2026-12-26; cell S14 of the line "a git that cannot answer"). The step
runs for another language of the project, and it failed: no file can take the finding, and no result of such a family
carried its line, so the answer said nothing. "A stderr warning and exit 0 with no text, JSON or SARIF record is that
silent pass" (the designer, 2026-12-24). The line and its record stand on the results there are, else on one result made to
carry them; the exit status stays 0. A project in which no family has the step on asks nothing and says nothing."""
import pytest

from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import DIFF, FAILS, WORDS, git_that_fails, posix_only
from test_commit_step_not_run import BASE_LINE, COMMIT_LINE, _mixed
from unread_changed_files import READ, answer, cycle_findings, entries, exempt, step_records

pytestmark = posix_only
SINCE, COMMIT = (f"{line}git failed: {WORDS}" for line in (BASE_LINE, COMMIT_LINE))
switches = pytest.mark.parametrize("switch", ["commits: false", "enabled: false"])
FORMATS = ("text", "markdown", "sarif")


def _rules(switch, *families):
    return "languages:\n" + "".join(f"  {family}:\n    dependency_cycles:\n      {switch}\n" for family in families)


def _repo(tmp_path, monkeypatch, changed, rules):
    """app holds Java alone and lib Python; git fails at the diff of the step"""
    repo = _mixed(tmp_path / "repo", ("python", "java"), {"app/A.java": "class A {}\n", "lib/x.py": READ, "notes.txt": "one\n"},
                  changed, rules)
    git_that_fails(monkeypatch, tmp_path / "bin", {DIFF: FAILS})
    return repo


JAVA = {"app/A.java": "class A { }\n"}


@switches
@pytest.mark.parametrize("target", ["app/A.java", "app"])
def test_the_answer_has_the_line_and_the_record_in_every_format(tmp_path, git_env, monkeypatch, capsys, switch,  # noqa: F811
                                                                target):
    repo = _repo(tmp_path, monkeypatch, {**JAVA, "lib/x.py": "X = 2\n"}, _rules(switch, "jvm"))
    code, found = answer(monkeypatch, capsys, repo, target)
    assert cycle_findings(found) == [] and code == 0, found["summary"]
    assert found["skipped_checks"].count(SINCE) == 1 and step_records(found) == [()]
    if target == "app":
        assert {file: step_records(entry) for file, entry in entries(found).items()} == {"app/A.java": [()]}
    for format_ in FORMATS:
        code, out = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", format_)
        assert SINCE in out and code == 0, (format_, out)


@pytest.mark.parametrize("rules, target", [(_rules("commits: false", "jvm"), "app"),
                                           (_rules("commits: false", "jvm"), "app/A.java"), (exempt("**"), "app")],
                         ids=["a family off", "one file", "exempt"])
def test_with_nothing_changed_under_the_path_one_result_carries_them(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                     rules, target):
    """No result was there to carry them, whatever keeps the files from taking the finding"""
    repo = _repo(tmp_path, monkeypatch, {"lib/x.py": "X = 2\n"}, rules)
    code, found = answer(monkeypatch, capsys, repo, target)
    assert cycle_findings(found) == [] and code == 0 and found["skipped_checks"].count(SINCE) == 1, found["summary"]
    assert entries(found)["app/A.java"]["risk_level"] == "not_checked"
    for format_ in FORMATS:
        code, out = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", format_)
        assert SINCE in out and code == 0, (format_, out)


@pytest.mark.parametrize("changed", [JAVA, {"notes.txt": "two\n"}], ids=["a file of the family", "no code file"])
@pytest.mark.parametrize("form", [("--staged",), ()], ids=["staged", "tree"])
def test_pre_commit_says_it_where_no_file_can_take_the_finding(tmp_path, git_env, monkeypatch, capsys, form,  # noqa: F811
                                                               changed):
    repo = _repo(tmp_path, monkeypatch, changed, _rules("commits: false", "jvm") + exempt("lib/**"))
    if form:
        git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", *form)
    assert out.count(f"Skipped: {COMMIT}\n") == 1 and "run the commit again" not in out and code == 0, out


def test_a_result_that_carries_it_is_enough(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The result of the family with its switch off then says nothing of it, as before"""
    repo = _repo(tmp_path, monkeypatch, {**JAVA, "app/b.py": READ}, _rules("commits: false", "jvm") + exempt("**/*.py"))
    code, found = answer(monkeypatch, capsys, repo, "app")
    assert {file: step_records(entry) for file, entry in entries(found).items()} == {"app/A.java": [], "app/b.py": [()]}
    assert code == 0


@switches
def test_two_results_take_the_one_record_of_the_run(tmp_path, git_env, monkeypatch, capsys, switch):  # noqa: F811
    """Each result has it, and the answer has it once: never one for each result"""
    repo = _repo(tmp_path, monkeypatch, {**JAVA, "app/B.java": "class B {}\n"}, _rules(switch, "jvm") + exempt("lib/**"))
    git(repo, "add", "-A")
    code, found = answer(monkeypatch, capsys, repo, "app")
    assert {file: step_records(entry) for file, entry in entries(found).items()} == {"app/A.java": [()], "app/B.java": [()]}
    assert found["skipped_checks"].count(SINCE) == 1 and step_records(found) == [()] and code == 0
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert out.count(f"Skipped: {COMMIT}\n") == 1 and code == 0, out


@switches
def test_where_no_family_has_the_step_nothing_is_asked_and_nothing_said(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                        switch):
    repo = _repo(tmp_path, monkeypatch, JAVA, _rules(switch, "jvm", "python"))
    write(repo, {"lib/x.py": "X = 2\n"})
    for target in (".", "app", "app/A.java"):
        code, found = answer(monkeypatch, capsys, repo, target)
        assert "did not run" not in str(found) and step_records(found) == [] and code == 0
    code, out = run(monkeypatch, capsys, repo, "pre-commit")
    assert "did not run" not in out and code == 0, out
