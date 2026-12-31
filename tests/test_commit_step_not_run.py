"""A commit-time dependency_cycle step that did not run is a finding (ledger row 02-6; the designer's answer 8 (b) of
2026-12-20: "the finding says the step did not run and why (the git or extraction failure), and the message gives the
retry path"). When a git call of the step fails, or git cannot be started, or what it wrote cannot be read, the run
(pre-commit, staged or not, the hook, check --base on a directory and on a file) gives one finding, an error in every
family whatever level the project gives the cycles that are found (his letter 5 (b) of 2026-12-24), and beside it the
step's line in skipped_checks with its record in skips; one line in the log was all it gave."""
import json
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest

from headrace import cli, cli_cycles, cli_git, cli_git_revision
from headrace.cli_commands import run_pre_commit
from headrace.core_scope import OUTSIDE_SCOPE_NOTE

from cycle_commits import committed, cycle_lines, git, git_env, json_cycles, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import BASES, FAMILIES, path, source, write
from test_class_records_missing import SEVEN, _answer_with, _said

FATAL = "fatal: unable to read tree 1234"
REASON = f"git failed: {FATAL}"
COMMIT_LINE = "the dependency cycle check of this commit did not run: "
BASE_LINE = "the dependency cycle check of the changes since HEAD did not run: "
COMMIT_RETRY, BASE_RETRY = "; run the commit again", "; run the check again"
ROADS = ("staged", "tree", "hook", "base", "base file")


def _break_git(monkeypatch, called, error=None):
    """Every call of git by the commit-time cycle step whose arguments called names fails: with error, else as git
    fails (exit status 128 and its words on standard error); the calls made are returned"""
    original, made = cli_git.run_git, []

    def stand_in(args, where=None, *rest, **named):
        if called(list(args)):
            made.append(list(args))
            raise error if error is not None else subprocess.CalledProcessError(
                128, ["git", "-C", str(where), *args], b"", FATAL.encode() + b"\nhint: a second line\n")
        return original(args, where, *rest, **named)
    for module in (cli_cycles, cli_git_revision):  # where the name is imported and called
        monkeypatch.setattr(module, "run_git", stand_in)
    return made


def _revision_diff(args):
    return "--find-renames" in args


def _run(road, monkeypatch, capsys, repo, target="app/alpha.py"):
    """(exit code, standard output) of one road that judges a commit, over the changes of the working tree"""
    git(repo, "add", "-A")
    if road == "tree":
        git(repo, "reset", "-q")
        return run(monkeypatch, capsys, repo, "pre-commit")
    if road == "staged":
        return run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    if road == "hook":
        monkeypatch.chdir(repo)
        return run_pre_commit(staged=True), capsys.readouterr().out
    return run(monkeypatch, capsys, repo, "check", target if road == "base file" else ".", "--base", "HEAD")


def _json(monkeypatch, capsys, repo, target=".", *more):
    code, out = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", "json", *more)
    return code, json.loads(out)


def _python(tmp_path, rules="", graph=None):
    """A Python project whose change closes no cycle: the finding of the step can only be the one of not having run"""
    repo = committed(tmp_path / "repo", "python", graph or {"alpha": [], "beta": []}, rules)
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    return repo


def _mixed(root, languages, files, changed, rules=""):
    """A project of several languages, committed, with changed written over it"""
    write(root, {".headrace/rules.yaml": f"language: [{', '.join(languages)}]\n{rules}", **files})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return write(root, changed)


# ---------- each call that can fail ----------

def _js_with_a_changed_build_file(tmp_path):
    """The base side is then read from an extraction of the revision (git read-tree, then git checkout-index)"""
    repo = committed(tmp_path / "repo", "js", {"alpha": [], "beta": []}, files={"tsconfig.json": "{}\n"})
    return write(repo, {"tsconfig.json": '{"compilerOptions": {}}\n',
                        path("js", "alpha"): source("js", "alpha", ["beta"])})


CALLS = {
    "rev-parse": lambda args: "--show-toplevel" in args,
    "revision diff": _revision_diff,
    "untracked": lambda args: "--others" in args,
    "index listing": lambda args: "ls-files" in args and "--cached" in args,
    "read-tree": lambda args: "read-tree" in args,
    "checkout-index": lambda args: "checkout-index" in args,
}
STAGED_CALLS = dict(CALLS, **{"index diff": lambda args: "--no-renames" in args,
                             "the commit of HEAD": lambda args: "HEAD^{commit}" in args})


@pytest.mark.parametrize("name", CALLS)
def test_a_git_call_of_the_step_that_fails_is_one_finding_of_check_base(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                        name):
    repo = _js_with_a_changed_build_file(tmp_path)
    made = _break_git(monkeypatch, CALLS[name])
    code, answer = _json(monkeypatch, capsys, repo)
    assert made, "the call of this case was never made"
    found = [v for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert [(v["message"], v["severity"], v["file"]) for v in found] == [
        (BASE_LINE + REASON + BASE_RETRY, "error", "src/alpha.js")]
    assert code == 1


@pytest.mark.parametrize("name", STAGED_CALLS)
def test_a_git_call_of_the_step_that_fails_is_one_finding_of_pre_commit(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                        name):
    repo = _js_with_a_changed_build_file(tmp_path)
    made = _break_git(monkeypatch, STAGED_CALLS[name])
    code, out = _run("staged", monkeypatch, capsys, repo)
    assert made, "the call of this case was never made"
    assert out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == 1 and "src/alpha.js: 1 error" in out, out
    assert code == 1


@pytest.mark.parametrize("error, reason", [
    (FileNotFoundError(2, "No such file or directory", "/opt/tools/git"), "No such file or directory"),
    (PermissionError(13, "Permission denied"), "Permission denied"),
    (ValueError("not a mode of git: 1x"), "not a mode of git: 1x"),
    (subprocess.CalledProcessError(3, ["git"], b"", b""), "git failed: exit status 3"),
    (subprocess.CalledProcessError(-9, ["git"], b"", b""), "git failed: it was ended by signal 9"),
], ids=["not found", "permission", "value", "no words", "a signal"])
def test_what_is_no_word_of_git_is_said_in_its_own_words(tmp_path, git_env, monkeypatch, capsys, error, reason):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff, error)
    code, answer = _json(monkeypatch, capsys, repo)
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + reason + BASE_RETRY]
    assert code == 1


# ---------- the roads, and what each output holds ----------

@pytest.mark.parametrize("road", ROADS)
def test_every_road_refuses_the_commit_and_says_the_finding_and_the_line(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                         road):
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    code, out = _run(road, monkeypatch, capsys, repo)
    line, retry = (BASE_LINE, BASE_RETRY) if road.startswith("base") else (COMMIT_LINE, COMMIT_RETRY)
    said = [each.strip() for each in out.splitlines() if line in each]
    assert len([each for each in said if line + REASON + retry in each]) == 1, out  # the finding
    assert [each for each in said if retry not in each] == [f"Skipped: {line}{REASON}"], out  # its line
    assert code == 1


@pytest.mark.parametrize("road", ROADS)
def test_the_twin_git_answers_and_no_cycle_is_closed(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    code, out = _run(road, monkeypatch, capsys, _python(tmp_path))
    assert "did not run" not in out and "circular dependency" not in out and code == 0, out


@pytest.mark.parametrize("road", ROADS)
def test_the_twin_git_answers_and_a_cycle_is_closed(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    code, out = _run(road, monkeypatch, capsys, _python(tmp_path, graph={"alpha": [], "beta": ["alpha"]}))
    assert "did not run" not in out and out.count("a circular dependency: ") == 1 and code == 1, out


RECORD = {"cause": "step_not_run", "rule": "commit-time cycle step", "words": BASE_LINE + REASON, "consequence": "",
          "checks": ["dependency_cycle"], "file": "", "source": "", "covers": "", "at": None, "limit": None,
          "measure": None, "note": BASE_LINE + REASON}


@pytest.mark.parametrize("target", [".", "app/alpha.py"])
def test_json_holds_the_finding_the_line_and_the_record(tmp_path, git_env, monkeypatch, capsys, target):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, target)
    entries = [answer] + [entry for entry in answer.get("files") or () if entry["file"] == "app/alpha.py"]
    assert len(entries) == (2 if target == "." else 1)
    found = [v for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert [(v["file"], v["severity"], v["line"], v["rule_id"]) for v in found] == [
        ("app/alpha.py", "error", 0, "dependency_cycles.enabled")]
    assert "dependency_cycles.commits: false" in found[0]["suggestion"]
    for entry in entries:  # an entry of files[] has no list of findings: its points say the finding
        assert entry["skipped_checks"].count(BASE_LINE + REASON) == 1
        assert [record for record in entry["skips"] if record["cause"] == "step_not_run"] == [RECORD]
        assert entry["go_ahead"] is False
    assert entries[-1]["score_points"]["dependency_cycle"] == 30 and code == 1


def test_sarif_holds_the_finding_and_the_line_with_its_record(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "sarif")
    log = json.loads(out)["runs"][0]
    results = [item for item in log["results"] if item["ruleId"] == "dependency_cycle"]
    assert len(results) == 1 and results[0]["level"] == "error" and code == 1
    assert BASE_LINE + REASON + BASE_RETRY in results[0]["message"]["text"]
    said = [item for item in log["invocations"][0]["toolExecutionNotifications"]
            if item["message"]["text"] == BASE_LINE + REASON]
    assert len(said) == 1 and said[0]["properties"]["cause"] == "step_not_run"


def test_the_other_findings_of_the_run_are_still_there(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The designer's reason against stopping the command: it "drops every other finding in the result" """
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    write(repo, {path("python", "alpha"): source("python", "alpha", extra="def badName():\n    return 1\n")})
    _break_git(monkeypatch, _revision_diff)
    kinds = sorted(v["type"] for v in _json(monkeypatch, capsys, repo)[1]["violations"])
    assert "naming" in kinds and kinds.count("dependency_cycle") == 1
    code, out = _run("staged", monkeypatch, capsys, repo)
    assert "badName" in out and COMMIT_LINE + REASON + COMMIT_RETRY in out and code == 1


# ---------- its level ----------

def _refused(monkeypatch, capsys, repo, file):
    """check --base and pre-commit refuse the change with the finding of the step, an error on file"""
    code, answer = _json(monkeypatch, capsys, repo)
    assert [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        (file, "error")]
    assert code == 1
    code, out = _run("staged", monkeypatch, capsys, repo)
    assert code == 1 and f"{file}: 1 error" in out, out
    assert out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == 1 and out.count(f"Skipped: {COMMIT_LINE}{REASON}") == 1


@pytest.mark.parametrize("family", FAMILIES)
def test_the_finding_is_an_error_in_every_family(tmp_path, git_env, monkeypatch, capsys, family):  # noqa: F811
    """The built-in level of a cycle that is found is a warning in five of them; the only judge of new cycles is missing
    here, for a reason of the machine"""
    repo = committed(tmp_path / "repo", family, {"alpha": [], "beta": []})
    write(repo, {path(family, "alpha"): source(family, "alpha", ["beta"])})
    _break_git(monkeypatch, _revision_diff)
    _refused(monkeypatch, capsys, repo, path(family, "alpha"))


@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_the_level_the_project_writes_speaks_of_cycles_that_are_found(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                      level):
    """Its twin, a cycle that is found, keeps the written level: tests/test_cli_cycles.py"""
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []},
                     f"dependency_cycles:\n  severity: {level}\n")
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    _break_git(monkeypatch, _revision_diff)
    _refused(monkeypatch, capsys, repo, path("python", "alpha"))


@pytest.mark.parametrize("family", ["python", "jvm"])
@pytest.mark.parametrize("place", ["the family's file", "a languages entry"])
def test_nor_does_a_level_in_the_rules_of_the_family_lower_it(tmp_path, git_env, monkeypatch, capsys, family,  # noqa: F811
                                                              place):
    section = "dependency_cycles:\n  severity: warning\n"
    indented = "".join(f"    {line}\n" for line in section.splitlines())
    in_file = place == "the family's file"
    repo = committed(tmp_path / "repo", family, {"alpha": [], "beta": []},
                     "" if in_file else f"languages:\n  {family}:\n{indented}",
                     files={f".headrace/rules.{family}.yaml": section} if in_file else None)
    write(repo, {path(family, "alpha"): source(family, "alpha", ["beta"])})
    _break_git(monkeypatch, _revision_diff)
    _refused(monkeypatch, capsys, repo, path(family, "alpha"))


JAVA = {path("jvm", name): source("jvm", name) for name in ("alpha", "beta")}
JAVA_CHANGED = {path("jvm", "alpha"): source("jvm", "alpha", ["beta"])}
GO = {"go.mod": BASES["go"][1]["go.mod"], path("go", "alpha"): source("go", "alpha")}


def _placed(monkeypatch, capsys, repo):
    """The (file, level) of the finding of a step not run: by check --base, whose answer pre-commit's equals"""
    code, answer = _json(monkeypatch, capsys, repo)
    found = [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"]
    staged, out = _run("staged", monkeypatch, capsys, repo)
    assert code == staged == int(any(level == "error" for _, level in found)), out
    for file, level in found:
        assert f"{file}: 1 {level}" in out, out
    assert out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == len(found), out
    return found


def test_the_first_file_of_the_commit_that_can_take_it_does(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Every candidate has one level: a/A.java stands before b.py, and aa.py, which did not change, after both"""
    java = "package a;\n\npublic class A {{{}}}\n"
    repo = _mixed(tmp_path / "repo", ("java", "python"), {"a/A.java": java.format(""), "aa.py": "X = 1\n", "b.py": "X = 1\n"},
                  {"a/A.java": java.format(" int x; "), "b.py": "X = 2\n"})
    _break_git(monkeypatch, _revision_diff)
    assert _placed(monkeypatch, capsys, repo) == [("a/A.java", "error")]


def test_a_file_of_the_commit_comes_before_one_that_is_not(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """aa.py comes first in path order and did not change; a changed text brings nothing in"""
    repo = _mixed(tmp_path / "repo", ("python",), {"aa.py": "X = 1\n", "b.py": "X = 1\n", "notes.txt": "one\n"},
                  {"b.py": "X = 2\n", "notes.txt": "two\n"})
    _break_git(monkeypatch, _revision_diff)
    assert _placed(monkeypatch, capsys, repo) == [("b.py", "error")]


def test_a_change_of_a_deleted_file_alone_is_refused_by_check_base(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _mixed(tmp_path / "repo", ("go",), {**GO, path("go", "beta"): source("go", "beta")}, {})
    (repo / path("go", "beta")).unlink()
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo)
    assert [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        (path("go", "alpha"), "error")]
    assert code == 1


def _on_every_road(monkeypatch, capsys, repo):
    """_placed, and pre-commit without --staged gives the same finding"""
    found = _placed(monkeypatch, capsys, repo)
    code, out = _run("tree", monkeypatch, capsys, repo)
    for file, level in found:
        assert f"{file}: 1 {level}" in out, out
    assert out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == len(found), out
    assert code == int(any(level == "error" for _, level in found)), out
    return found


needs_links = pytest.mark.skipif(os.name == "nt", reason="making a symbolic link needs a privilege on Windows")


JAVA_AND_PYTHON = "language: [java, python]\n"


def _linked_python(tmp_path, rules=JAVA_AND_PYTHON):
    """app/x.py, a link to a Python file, is led to another one, and nothing else changes"""
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": rules, **JAVA, "lib/one.py": "X = 1\n",
                                     "lib/two.py": "X = 2\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/one.py", "../lib/two.py")
    return repo


@needs_links
def test_a_changed_link_the_scan_reads_takes_the_finding_as_a_scanned_file(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                           capsys):
    """It is no file of the run's own, and it is one of the scanned files: had the step run, it would have judged the
    file at that path. The first of them in path order takes the finding"""
    repo = _linked_python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    assert _on_every_road(monkeypatch, capsys, repo) == [("app/x.py", "error")]


@needs_links
def test_a_file_changed_beside_a_link_takes_the_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The link stands before it in path order, and is no file of the run's own"""
    repo = write(_linked_python(tmp_path), JAVA_CHANGED)
    _break_git(monkeypatch, _revision_diff)
    assert _on_every_road(monkeypatch, capsys, repo) == [(path("jvm", "alpha"), "error")]


def _exempt_target(checks=""):
    return JAVA_AND_PYTHON + "exemptions:\n  - pattern: 'lib/**'\n    reason: test\n" + checks


@needs_links
def test_a_changed_link_whose_target_is_exempt_from_every_check_still_takes_it(tmp_path, git_env,  # noqa: F811
                                                                               monkeypatch, capsys):
    """Meant so: the link has a name of its own, which no exemption covers"""
    repo = _linked_python(tmp_path, _exempt_target())
    _break_git(monkeypatch, _revision_diff)
    assert _on_every_road(monkeypatch, capsys, repo) == [("app/x.py", "error")]


THIS_CHECK = "    checks: [dependency_cycle]\n"


@needs_links
def test_a_changed_link_whose_target_is_exempt_from_this_check_takes_it_too(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                            capsys):
    """pre-commit checks a changed link as the file it leads to; that file's result cannot hold the finding (its
    exemption drops it), so the link has a result of its own, as on the other roads"""
    repo = _linked_python(tmp_path, _exempt_target(THIS_CHECK))
    _break_git(monkeypatch, _revision_diff)
    assert _on_every_road(monkeypatch, capsys, repo) == [("app/x.py", "error")]


@needs_links
@pytest.mark.parametrize("checks", ["", THIS_CHECK], ids=["every check", "this check"])
def test_a_cycle_through_a_link_whose_target_is_exempt_is_shown_on_every_road(tmp_path, git_env,  # noqa: F811
                                                                              monkeypatch, capsys, checks):
    """The step ran and found a cycle the link's new target closes: the same join, the same loss before"""
    repo = write(tmp_path / "repo", {
        ".headrace/rules.yaml": _exempt_target(checks).replace(JAVA_AND_PYTHON, "language: python\n"),
        "app/__init__.py": "", "app/beta.py": "from . import x\n", "lib/one.py": "X = 1\n",
        "lib/two.py": "from . import beta\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/one.py", "../lib/two.py")
    code, answer = _json(monkeypatch, capsys, repo)
    assert [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        ("app/x.py", "error")]
    assert code == 1
    for road in ("staged", "tree"):
        code, out = _run(road, monkeypatch, capsys, repo)
        assert len(cycle_lines(out)) == 1 and "app/x.py: 1 error" in out and code == 1, (road, out)


@needs_links
@pytest.mark.parametrize("folder, rules, said", [
    ("lib", "exemptions:\n  - pattern: 'lib/**'\n    reason: test\n", "no changed file was checked (1 changed file)"),
    ("node_modules", "", "under a directory the scan skips")], ids=["exempt", "a skipped directory"])
def test_a_link_whose_target_is_not_checked_counts_as_not_checked(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                 folder, rules, said):
    """The finding stands in a result of the link's own, so the link itself counts as what its target is; the last line
    of pre-commit said "check passed" (the CHANGELOG names the move)"""
    repo = write(tmp_path / "repo", {
        ".headrace/rules.yaml": "language: python\ndependency_cycles:\n  severity: warning\n" + rules,
        "app/__init__.py": "", "app/beta.py": "from . import x\n", f"{folder}/one.py": "X = 1\n",
        f"{folder}/two.py": "from . import beta\n"})
    _linked_and_committed(repo, "app/x.py", f"../{folder}/one.py", f"../{folder}/two.py")
    code, out = _run("tree", monkeypatch, capsys, repo)
    assert code == 0 and len(cycle_lines(out)) == 1 and "app/x.py: 1 warning" in out, out
    assert said in out and out.rstrip().endswith("no changed file was checked (1 changed file)"), out


EITHER_EXEMPTION = pytest.mark.parametrize("checks", ["", THIS_CHECK], ids=["every check", "this check"])


def _cycle_findings(answer):
    return [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"]


@needs_links
@EITHER_EXEMPTION
@pytest.mark.parametrize("changed", ["the link", "its target"])
def test_a_named_link_to_an_exempt_file_is_told_that_the_step_did_not_run(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                          capsys, changed, checks):
    """The designer's answer (b) of 2026-12-24: the exemption of lib/two.py speaks of cycles that are found, "it does
    not say the judge may vanish with a pass", and the link can take the finding"""
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": _exempt_target(checks), "lib/one.py": "X = 1\n",
                                     "lib/two.py": "X = 2\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/one.py" if changed == "the link" else "../lib/two.py",
                          "../lib/two.py")
    if changed == "its target":
        write(repo, {"lib/two.py": "X = 3\n"})
    _break_git(monkeypatch, _revision_diff)
    for more in ((), ("--severity", "error")):
        code, answer = _json(monkeypatch, capsys, repo, "app/x.py", *more)
        assert _cycle_findings(answer) == [("app/x.py", "error")] and code == 1, (more, answer)
        assert answer["skipped_checks"].count(BASE_LINE + REASON) == 1


@needs_links
@EITHER_EXEMPTION
def test_no_form_of_the_answer_is_a_silent_pass(tmp_path, git_env, monkeypatch, capsys, checks):  # noqa: F811
    """ "no text, JSON or SARIF record is that silent pass" (the designer's answer (b))"""
    repo = _linked_python(tmp_path, _exempt_target(checks))
    _break_git(monkeypatch, _revision_diff)
    for format_ in ("text", "json", "sarif"):
        code, out = run(monkeypatch, capsys, repo, "check", "app/x.py", "--base", "HEAD", "--format", format_)
        assert code == 1 and BASE_LINE + REASON + BASE_RETRY in out and "app/x.py" in out, (format_, out)


TWO = "import sqlalchemy\n\n\ndef badName():\n    return sqlalchemy\n"
SECOND_EXEMPTION = "    checks: [dependency_cycle, naming]\nsize:\n  max_file_lines: 2\n"
RULE_OF_APP = THIS_CHECK + "layers:\n  - name: app\n    pattern: 'app/**'\n    forbidden_packages: [sqlalchemy]\n"


@needs_links
@pytest.mark.parametrize("rules, there, not_there", [(SECOND_EXEMPTION, "size", "naming"),
                                                     (RULE_OF_APP, "naming", "dependency")],
                         ids=["a check lib is exempt from and app is not", "a rule of app alone"])
def test_what_the_check_of_the_target_found_stands_beside_it(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                             rules, there, not_there):
    """Exactly the findings check lib/two.py --base gives of the same tree, at the same levels"""
    repo = _linked_python(tmp_path, _exempt_target(rules))
    write(repo, {"lib/two.py": TWO})  # changed too, so that the command checks it under its own name
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    alone = _json(monkeypatch, capsys, repo, "lib/two.py")[1]["violations"]
    kinds = {v["type"] for v in alone}
    assert there in kinds and not_there not in kinds, alone
    assert [v for v in answer["violations"] if v["type"] != "dependency_cycle"] == alone
    assert _cycle_findings(answer) == [("app/x.py", "error")] and code == 1
    write(repo, {"app/own.py": TWO})  # a file of app with that text has the finding the target is spared
    own = json.loads(run(monkeypatch, capsys, repo, "check", "app/own.py", "--format", "json")[1])["violations"]
    assert {there, not_there} <= {v["type"] for v in own}, own


@needs_links
def test_a_finding_the_link_is_exempt_from_is_not_in_its_answer(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """A stated limit (CONFIG.md, section 16; ledger row N-327): the answer is the link's, so the link's own exemptions
    apply to it. It fails all the same"""
    own = "  - pattern: 'app/x.py'\n    reason: test\n    checks: [naming]\n"
    repo = _linked_python(tmp_path, _exempt_target(THIS_CHECK + own))
    write(repo, {"lib/two.py": TWO})
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert _cycle_findings(answer) == [("app/x.py", "error")] and code == 1
    assert "naming" not in {v["type"] for v in answer["violations"]}
    assert "naming" in {v["type"] for v in _json(monkeypatch, capsys, repo, "lib/two.py")[1]["violations"]}


@needs_links
@EITHER_EXEMPTION
def test_the_link_says_of_the_step_what_check_of_the_directory_says(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                    capsys, checks):
    repo = _linked_python(tmp_path, _exempt_target(checks))
    _break_git(monkeypatch, _revision_diff)

    def said(target):
        code, answer = _json(monkeypatch, capsys, repo, target)
        return (code, [v for v in answer["violations"] if v["type"] == "dependency_cycle"],
                [record for record in answer["skips"] if record["cause"] == "step_not_run"],
                answer["skipped_checks"].count(BASE_LINE + REASON))
    named = said("app/x.py")
    assert named == said(".")
    assert named[0] == 1 and [len(part) for part in named[1:3]] == [1, 1] and named[3] == 1


EXEMPT_NOTES = {"": "file exempt: test", THIS_CHECK: "dependency_cycle (file exempt from this check: test)"}


@needs_links
@EITHER_EXEMPTION
def test_the_notes_of_the_target_s_exemption_name_the_target(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                             checks):
    """A note of an answer is true of the file the answer names: app/x.py is exempt from nothing"""
    repo = _linked_python(tmp_path, _exempt_target(checks))
    _break_git(monkeypatch, _revision_diff)
    notes = _json(monkeypatch, capsys, repo, "app/x.py")[1]["skipped_checks"]
    assert [note for note in notes if "exempt" in note] == ["lib/two.py: " + EXEMPT_NOTES[checks]]


@needs_links
def test_a_check_the_link_is_exempt_from_is_named_in_its_answer(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    own = "  - pattern: 'app/x.py'\n    reason: test\n    checks: [naming]\n"
    repo = _linked_python(tmp_path, _exempt_target(THIS_CHECK + own))
    _break_git(monkeypatch, _revision_diff)
    notes = _json(monkeypatch, capsys, repo, "app/x.py")[1]["skipped_checks"]
    assert sorted(note for note in notes if "exempt" in note) == [
        "lib/two.py: " + EXEMPT_NOTES[THIS_CHECK], "naming (file exempt from this check: test)"]


@needs_links
@EITHER_EXEMPTION
def test_with_a_baseline_in_use_the_finding_on_the_link_is_new(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                               checks):
    repo = _linked_python(tmp_path, _exempt_target(checks))
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    _break_git(monkeypatch, _revision_diff)
    named, whole = ([v for v in _json(monkeypatch, capsys, repo, target)[1]["violations"]
                     if v["type"] == "dependency_cycle"] for target in ("app/x.py", "."))
    assert named == whole and [v["baseline"] for v in named] == ["new"]


def _typescript(tmp_path, monkeypatch, rules):
    """src/x.ts, a link led from one TypeScript file to another, whose check meets a cut of its own (class records)"""
    repo = write(tmp_path / "repo", {
        ".headrace/rules.yaml": "language: typescript\nsize:\n  max_class_methods: 20\n" + rules,
        "lib/one.ts": "export const a = 1;\n", "lib/two.ts": SEVEN["typescript"][2](25)})
    _linked_and_committed(repo, "app/x.ts", "../lib/one.ts", "../lib/two.ts")
    _answer_with(monkeypatch, None)
    _break_git(monkeypatch, _revision_diff)
    return repo


def _class_cut(answer):
    """(the lines, the records' notes) of the cut of class records"""
    return _said(answer["skipped_checks"]), [cut["note"] for cut in answer["skips"] if cut["rule"] == "class records"]


@needs_links
@pytest.mark.parametrize("own, count", [("", 1), ("  - pattern: 'app/x.ts'\n    reason: test\n    checks: [size]\n", 0)],
                         ids=["the link exempt from nothing", "the link exempt from the check of the cut"])
def test_a_cut_of_the_target_s_check_has_its_line_and_its_record_or_neither(tmp_path, git_env,  # noqa: F811
                                                                            monkeypatch, capsys, own, count):
    exempt = "exemptions:\n  - pattern: 'lib/**'\n    reason: test\n" + THIS_CHECK
    repo = _typescript(tmp_path, monkeypatch, exempt + own)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.ts")
    lines, notes = _class_cut(answer)
    assert _cycle_findings(answer) == [("app/x.ts", "error")] and code == 1
    assert lines == notes and len(lines) == count, answer["skipped_checks"]


def test_a_finding_joined_to_a_file_s_result_keeps_the_records_of_its_cuts(tmp_path, git_env,  # noqa: F811
                                                                           monkeypatch, capsys):
    """Every caller of joined: a file named itself, with no link and no exemption"""
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": "language: typescript\nsize:\n  max_class_methods: 20\n",
                                     "lib/two.ts": "export const a = 1;\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {"lib/two.ts": SEVEN["typescript"][2](25)})
    _answer_with(monkeypatch, None)
    _break_git(monkeypatch, _revision_diff)
    for target in ("lib/two.ts", "."):
        answer = _json(monkeypatch, capsys, repo, target)[1]
        lines, notes = _class_cut(answer)
        assert _cycle_findings(answer) == [("lib/two.ts", "error")] and lines == notes and len(lines) == 1, target


@needs_links
@EITHER_EXEMPTION
def test_neither_the_link_nor_its_exempt_target_changed(tmp_path, git_env, monkeypatch, capsys, checks):  # noqa: F811
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": _exempt_target(checks), "lib/two.py": "X = 2\n",
                                     "app/other.py": "X = 1\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/two.py", "../lib/two.py")
    write(repo, {"app/other.py": "X = 3\n"})
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert _cycle_findings(answer) == [("app/x.py", "error")] and code == 1


@needs_links
def test_a_target_outside_the_scope_is_answered_like_an_exempt_one(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                   capsys):
    repo = _linked_python(tmp_path, JAVA_AND_PYTHON + "scope: ['app/**']\n")
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert _cycle_findings(answer) == [("app/x.py", "error")] and code == 1 and answer["file"] == "app/x.py"
    assert [note for note in answer["skipped_checks"] if "scope" in note] == [f"lib/two.py: {OUTSIDE_SCOPE_NOTE}"]


@needs_links
def test_a_link_to_a_file_that_is_not_exempt_has_the_whole_answer_of_that_file(tmp_path, git_env,  # noqa: F811
                                                                               monkeypatch, capsys):
    repo = _linked_python(tmp_path)
    write(repo, {"lib/two.py": TWO})  # changed too, so that the command checks it under its own name
    _break_git(monkeypatch, _revision_diff)
    named = _json(monkeypatch, capsys, repo, "app/x.py")
    assert named == _json(monkeypatch, capsys, repo, "lib/two.py") and named[0] == 1


@EITHER_EXEMPTION
def test_the_exempt_file_named_itself_takes_no_finding(tmp_path, git_env, monkeypatch, capsys, checks):  # noqa: F811
    """The step's record and line it has, whatever it is exempt from: its exemption speaks of cycles that are found, "it
    does not say the judge may vanish with a pass" (the designer's answer (b) of 2026-12-24)"""
    repo = _mixed(tmp_path / "repo", ("java", "python"), {"lib/two.py": "X = 2\n"}, {"lib/two.py": "X = 3\n"},
                  _exempt_target(checks).replace(JAVA_AND_PYTHON, ""))
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "lib/two.py")
    assert _cycle_findings(answer) == [] and code == 0 and answer["file"] == "lib/two.py"
    assert [record for record in answer["skips"] if record["cause"] == "step_not_run"] == [RECORD]
    assert answer["skipped_checks"].count(BASE_LINE + REASON) == 1


@needs_links
@EITHER_EXEMPTION
def test_a_cycle_found_on_a_named_link_stays_the_stated_row(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                            checks):
    """The boundary of that answer: what a command judges when it is given a link is a design of its own (CONFIG.md)"""
    repo = write(tmp_path / "repo", {
        ".headrace/rules.yaml": _exempt_target(checks).replace(JAVA_AND_PYTHON, "language: python\n"),
        "app/__init__.py": "", "app/beta.py": "from . import x\n", "lib/one.py": "X = 1\n",
        "lib/two.py": "from . import beta\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/one.py", "../lib/two.py")
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert _cycle_findings(answer) == [] and code == 0 and answer["file"] == "lib/two.py"


@needs_links
def test_a_link_named_to_check_base_is_never_silent(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """check <link> checks the file the link leads to and answers under its name (N-99): the finding stands there"""
    repo = _linked_python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        ("lib/two.py", "error")]
    assert code == 1


@needs_links
def test_a_link_that_did_not_change_has_the_finding_on_its_own_path(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                    capsys):
    """Neither the link nor the file it leads to changed: check <link> --base has no file to check, and the step's
    finding stands on the path asked"""
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": JAVA_AND_PYTHON, "app/other.py": "X = 1\n",
                                     "lib/two.py": "X = 2\n"})
    _linked_and_committed(repo, "app/x.py", "../lib/two.py", "../lib/two.py")
    write(repo, {"app/other.py": "X = 3\n"})
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, "app/x.py")
    assert [(v["file"], v["severity"]) for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        ("app/x.py", "error")]
    assert code == 1


@needs_links
def test_a_staged_file_is_judged_as_the_index_holds_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """B.java is staged as a file, so it is a file of the commit; the link a person then puts in its place in the
    working tree is no part of it"""
    java = "package lib;\n\npublic class B {}\n"
    repo = _mixed(tmp_path / "repo", ("java", "go"), {**JAVA, **GO, "lib/B.java": java}, {"lib/B.java": java + "\n"})
    git(repo, "add", "-A")
    (repo / "lib" / "B.java").unlink()
    (repo / "lib" / "B.java").symlink_to("../go.mod")
    _break_git(monkeypatch, _revision_diff)
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and "lib/B.java: 1 error" in out and out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == 1, out


@pytest.mark.parametrize("name", ["lib/three.js", "lib/three"], ids=["a source name", "a plain name"])
def test_a_changed_submodule_takes_no_finding_whatever_its_name(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                name):
    """A submodule is a directory: a scanned file takes the finding, on every road"""
    js = {"src/alpha.js": source("js", "alpha")}
    repo = _mixed(tmp_path / "repo", ("java", "javascript"), {**JAVA, **js}, {})
    _submodule_moved(tmp_path, repo, name)
    _break_git(monkeypatch, _revision_diff)
    assert _on_every_road(monkeypatch, capsys, repo) == [("src/alpha.js", "error")]


def _submodule_moved(tmp_path, repo, name):
    """repo with a submodule at name committed, then moved to another commit in the working tree"""
    sub = write(tmp_path / "sub", {"notes.txt": "one\n"})
    git(sub, "init", "-q")
    git(sub, "add", "-A")
    git(sub, "commit", "-q", "-m", "one")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), name)
    git(repo, "commit", "-q", "-m", "submodule")
    write(repo / name, {"notes.txt": "two\n"})
    git(repo / name, "commit", "-q", "-a", "-m", "two")


@needs_links
def test_a_changed_link_whose_target_cannot_be_looked_at_is_a_link_all_the_same(tmp_path, git_env,  # noqa: F811
                                                                                monkeypatch, capsys):
    """check --base takes a link out of the files by the link itself: a target that refuses the look stops nothing"""
    from headrace import cli_base
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": "language: python\n", "a.py": "X = 1\n",
                                     "one.txt": "1\n", "two.txt": "2\n"})
    _linked_and_committed(repo, "notes", "one.txt", "two.txt")
    write(repo, {"a.py": "X = 2\n"})
    original = cli_base.path_is_file

    def refused(path):
        if path.name == "notes":
            raise PermissionError(13, "Permission denied", str(path))
        return original(path)
    monkeypatch.setattr(cli_base, "path_is_file", refused)
    code, answer = _json(monkeypatch, capsys, repo)
    assert code == 0 and [entry["file"] for entry in answer["files"]] == ["a.py"]


def _refuse_the_look(monkeypatch):
    from headrace import cli_base

    def refused(path):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(cli_base, "path_is_symlink", refused)


def test_a_changed_path_that_cannot_be_looked_at_stays_a_file_of_the_run(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                        capsys):
    """Nothing is taken away on a question that was not answered. lib/three.py is a submodule, so no scanned file: only
    as a file of the run's own can it take the finding here"""
    repo = _mixed(tmp_path / "repo", ("python",), {"notes.txt": "one\n"}, {})
    _submodule_moved(tmp_path, repo, "lib/three.py")
    _break_git(monkeypatch, _revision_diff)
    _refuse_the_look(monkeypatch)
    code, out = _run("tree", monkeypatch, capsys, repo)
    assert code == 1 and out.count(COMMIT_LINE + REASON + COMMIT_RETRY) == 1, out


def _linked_and_committed(repo, link, before, after):
    """repo committed with link leading to before, then leading to after in the working tree"""
    (repo / link).parent.mkdir(parents=True, exist_ok=True)
    (repo / link).unlink(missing_ok=True)
    (repo / link).symlink_to(before)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    (repo / link).unlink()
    (repo / link).symlink_to(after)


def test_severity_error_shows_it_in_a_family_of_warnings_too(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """A Java project whose build file alone changed"""
    repo = committed(tmp_path / "repo", "jvm", {"alpha": [], "beta": []})
    write(repo, {"settings.gradle": "rootProject.name = 'other'\n"})
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo, ".", "--severity", "error")
    assert code == 1 and [v["severity"] for v in answer["violations"]] == ["error"]
    assert BASE_LINE + REASON in answer["skipped_checks"]


# ---------- its place ----------

def _exempt(pattern):
    return f"exemptions:\n  - pattern: {pattern}\n    reason: test\n    checks: [dependency_cycle]\n"


def test_a_file_exempt_from_the_check_leaves_the_finding_to_the_next(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": [], "gamma": []}, _exempt("app/alpha.py"))
    write(repo, {path("python", name): source("python", name, extra="LATER = 1\n") for name in ("alpha", "beta")})
    _break_git(monkeypatch, _revision_diff)
    assert _placed(monkeypatch, capsys, repo) == [("app/beta.py", "error")]


def test_a_project_exempt_from_the_check_gets_the_line_and_no_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path, _exempt("'**'"))
    made = _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo)
    assert made and json_cycles(json.dumps(answer)) == [] and code == 0
    assert [note for note in answer["skipped_checks"] if "did not run" in note] == [BASE_LINE + REASON]
    assert [record for record in answer["skips"] if record["cause"] == "step_not_run"] == [RECORD]
    for road in ("staged", "tree", "hook"):
        code, out = _run(road, monkeypatch, capsys, repo)
        assert code == 0 and out.count(f"Skipped: {COMMIT_LINE}{REASON}") == 1 and "check passed" in out, out


def test_with_the_check_of_commits_off_git_is_not_asked(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path, "dependency_cycles:\n  commits: false\n")
    made = _break_git(monkeypatch, lambda args: True)
    for road in ("base", "tree"):
        code, out = _run(road, monkeypatch, capsys, repo)
        assert code == 0 and "did not run" not in out, out
    assert made == []


def test_a_commit_without_a_code_file_shows_the_finding_on_a_scanned_file(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                          capsys):
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    write(repo, {"notes.txt": "one\n"})
    _break_git(monkeypatch, _revision_diff)
    assert _placed(monkeypatch, capsys, repo) == [("app/__init__.py", "error")]


def test_the_path_asked_holds_the_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """check <file> --base shows the asked file's own result alone, and check <dir> --base what lies under it: the
    finding is placed there, never on another file, where it would be lost"""
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []},
                     files={"other/__init__.py": "", "other/x.py": "X = 1\n"})
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"]), "other/x.py": "X = 2\n"})
    _break_git(monkeypatch, _revision_diff)
    for target, file in (("other/x.py", "other/x.py"), ("other", "other/x.py"), ("app/alpha.py", "app/alpha.py"),
                         ("app/beta.py", "app/beta.py")):
        code, answer = _json(monkeypatch, capsys, repo, target)
        assert [v["file"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [file], target
        assert code == 1


# ---------- what it says of this machine, and beside a baseline ----------

def test_no_output_names_a_path_of_this_machine(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git's own line can name the repository, a file of the extraction in the temporary directory, or another place"""
    repo = _js_with_a_changed_build_file(tmp_path)
    original = cli_git.run_git

    def stand_in(args, where=None, *rest, **named):
        if "checkout-index" in args:
            into = next(each for each in args if each.startswith("--prefix="))[len("--prefix="):]
            words = (f"fatal: cannot create '{into}src/alpha.js' from '{repo.as_posix()}/.git/index' "
                     "by /opt/some/place/git-helper")
            raise subprocess.CalledProcessError(128, ["git", "-C", str(where), *args], b"", words.encode())
        return original(args, where, *rest, **named)
    monkeypatch.setattr(cli_git_revision, "run_git", stand_in)
    reason = "git failed: fatal: cannot create 'base/src/alpha.js' from '.git/index' by git-helper"
    for format_ in ("text", "json", "sarif"):
        code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", format_)
        assert code == 1 and out.count("did not run: ") == out.count("did not run: " + reason) >= 2, (format_, out)
        assert "headrace-cycles-" not in out and "/opt/some" not in out, (format_, out)


DRIVE = "C" + ":"  # joined here: the repository holds no path of a machine, invented ones too (test_release_hygiene.py)


@pytest.mark.parametrize("written, said", [
    ("error: object directory /mnt/store/objects does not exist; check .git/objects/info/alternates",
     "error: object directory objects does not exist; check .git/objects/info/alternates"),
    ("fatal: cannot copy /mnt/a/x to src/b.py", "fatal: cannot copy x to src/b.py"),
    ("fatal: cannot read '/srv/Jane Doe/x.git': gone", "fatal: cannot read 'x.git': gone"),
    ("error: /srv/a/x:Input/output error", "error: x:Input/output error"),
    ("fatal: 3/4 of 2026/12/24 at a/src/x.py, see https://host/x", "fatal: 3/4 of 2026/12/24 at a/src/x.py, see "
                                                                     "https://host/x"),
    # the limit CONFIG.md names: a path with a blank and no quotes ends, for the reader of a sentence, at the blank
    ("error: object file /srv/Jane Doe/main/.git/x is empty", "error: object file Jane Doe/main/.git/x is empty"),
    ("fatal: cannot read '/srv/o'neil/work/index.lock': gone", "fatal: cannot read 'index.lock': gone"),
    ("error: object file /srv/o'neil/main/.git/objects/ab/cd is empty", "error: object file cd is empty"),
    ("error: unable to mmap /mnt/store/objects/ab/cd: Input/output error",
     "error: unable to mmap cd: Input/output error"),
    ("fatal: '/srv/a/x.git", "fatal: 'x.git"),
    (f"fatal: cannot read \\\\?\\{DRIVE}\\srv\\jane\\x.py: gone", "fatal: cannot read x.py: gone"),
    ("fatal: cannot read \\\\?\\UNC\\host\\share\\x.py: gone", "fatal: cannot read x.py: gone"),
    (f"fatal: cannot read {DRIVE}\\srv\\jane\\x.py: gone", "fatal: cannot read x.py: gone"),
    (f"fatal: cannot open file:///{DRIVE}/srv/jane/x.git", "fatal: cannot open file://x.git"),
    ("fatal: not a git repository: {repo}", "fatal: not a git repository: repo"),
    ("fatal: {repo}.git is gone", "fatal: repo.git is gone"),
    # the other limit CONFIG.md names: a colon ends it too, since the cause stands after one
    ("fatal: cannot read /srv/a:b/x.py is empty", "fatal: cannot read a:b/x.py is empty"),
    ("fatal: cannot read '/srv/a:b/x.py'", "fatal: cannot read 'x.py'"),
    ("fatal: cannot read /srv/2026-12-24T09:13/x.git: gone", "fatal: cannot read 2026-12-24T09:13/x.git: gone"),
    ("fatal: cannot open file:///srv/a/x.git", "fatal: cannot open file://x.git"),
    ("fatal: no such place: /srv{repo}/x", "fatal: no such place: x"),
    ("fatal: bad object in a/b.py, see https://git-scm.com/docs/x", "fatal: bad object in a/b.py, see "
                                                                     "https://git-scm.com/docs/x"),
], ids=["the words after", "two paths", "a blank in quotes", "a colon with no blank", "no path of a machine",
        "a blank without quotes", "an apostrophe", "an apostrophe without quotes", "the cause", "a quote not closed",
        "an extended Windows path", "an extended share", "a drive", "a drive in a file's URL", "the root itself",
        "a longer name than the root's", "a colon in a name", "a colon in quotes", "a time in a name", "a file's URL",
        "a place inside another", "no absolute path"])
def test_a_path_leaves_only_its_last_name(tmp_path, git_env, monkeypatch, capsys, written, said):  # noqa: F811
    repo = _python(tmp_path)
    text = written.replace("{repo}", repo.as_posix())
    _break_git(monkeypatch, _revision_diff, subprocess.CalledProcessError(128, ["git"], b"", text.encode()))
    answer = _json(monkeypatch, capsys, repo)[1]
    assert [note for note in answer["skipped_checks"] if "did not run" in note] == [BASE_LINE + "git failed: " + said]


@pytest.mark.parametrize("written, said", [
    ("warning: unable to access 'x': Permission denied\nfatal: bad revision", "fatal: bad revision"),
    ("hint: try this\nerror: could not lock", "error: could not lock"),
    ("error: first\nfatal: second", "error: first"),
    ("warning: only this", "warning: only this"),
], ids=["a warning", "a hint", "the first failure", "nothing else"])
def test_the_reason_is_the_line_that_says_the_failure(tmp_path, git_env, monkeypatch, capsys, written, said):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff, subprocess.CalledProcessError(128, ["git"], b"", written.encode()))
    answer = _json(monkeypatch, capsys, repo)[1]
    assert [note for note in answer["skipped_checks"] if "did not run" in note] == [BASE_LINE + "git failed: " + said]


def test_a_root_that_holds_a_blank_is_cut_whole():
    """The project's own root is handed to the maker, so nothing has to be guessed (the look's k3r1d-x2)"""
    from headrace.safe_io import without_machine_paths
    root = "/srv/Jane Doe/proj"
    for written, said in ((f"not a git repository: {root}", "not a git repository: proj"),
                          (f"cannot open {root}\nit is gone", "cannot open proj it is gone"),
                          (f"at {root}/src/a.py", "at src/a.py"), (f"at '{root}' or so", "at 'proj' or so"),
                          # before a blank it is not told from a longer name, so the limit of a blank holds
                          (f"{root} is gone", "Jane Doe/proj is gone")):
        assert without_machine_paths(written, [root]) == said


@pytest.mark.parametrize("written, said", [
    ("not a git repository: '/srv/proj main/.git/worktrees/x'", "not a git repository: 'x'"),
    ("x '/srv/proj, old/secret/a.py' y", "x 'a.py' y"),
    ("x \"/srv/proj's/a/b.py\" y", "x \"b.py\" y"),
    ("cannot read /srv/proj-old/a.py", "cannot read a.py"),
    ("cannot read /srv/proj/services/api: gone", "cannot read services/api: gone"),
    ("cannot read '/srv/proj/services/api'", "cannot read 'services/api'"),
    ("cannot read '/srv/proj/services/api v2/x.py'", "cannot read 'services/api v2/x.py'"),
    ("cannot read /srv/proj/services/api v2/x.py is gone", "cannot read services/api v2/x.py is gone"),
], ids=["a blank", "a comma", "an apostrophe", "a hyphen", "the project below", "in quotes", "its neighbour in quotes",
        "its neighbour"])
def test_a_longer_name_and_a_project_below_its_repository(written, said):
    """The repository at /srv/proj, the project at /srv/proj/services/api (the look's k3r1e-1 and -x1)"""
    from headrace.safe_io import without_machine_paths
    assert without_machine_paths(written, ["/srv/proj/services/api", "/srv/proj"]) == said


def _answers(monkeypatch, called, answer):
    """The calls of git that called names are answered by answer(git's own answer)"""
    original = cli_git.run_git

    def stand_in(args, where=None, *rest, **named):
        out = original(args, where, *rest, **named)
        return answer(out) if called(list(args)) else out
    for module in (cli_cycles, cli_git_revision):
        monkeypatch.setattr(module, "run_git", stand_in)


@pytest.mark.parametrize("cut", [lambda out: out[:20], lambda out: out[:out.index(b"\0") + 1], lambda out: out[:-3]],
                         ids=["in its record", "before its path", "in its path"])
def test_an_answer_of_git_that_is_cut_short_is_the_finding(tmp_path, git_env, monkeypatch, capsys, cut):  # noqa: F811
    repo = _python(tmp_path)
    _answers(monkeypatch, _revision_diff, cut)
    code, answer = _json(monkeypatch, capsys, repo)
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + "git's list of the changes is cut short" + BASE_RETRY]
    assert code == 1


@pytest.mark.parametrize("name", ["untracked", "index listing"])
def test_a_list_of_names_that_is_cut_short_is_the_finding(tmp_path, git_env, monkeypatch, capsys, name):  # noqa: F811
    """A name cut in its middle would be read as another file's"""
    repo = _python(tmp_path)
    write(repo, {"app/new_one.py": "X = 1\n"})
    _answers(monkeypatch, CALLS[name], lambda out: out[:-3])
    code, answer = _json(monkeypatch, capsys, repo)
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + "git's list of the files is cut short" + BASE_RETRY]
    assert code == 1


def test_a_list_of_links_that_is_cut_short_is_the_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git ls-tree, asked after the extraction of the revision"""
    repo = _js_with_a_changed_build_file(tmp_path)
    _answers(monkeypatch, lambda args: "ls-tree" in args, lambda out: out[:-3])
    answer = _json(monkeypatch, capsys, repo)[1]
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + "git's list of the links is cut short" + BASE_RETRY]


def test_an_answer_of_git_with_what_is_no_record_is_the_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path)
    _answers(monkeypatch, _revision_diff, lambda out: b"noise\0" + out)
    answer = _json(monkeypatch, capsys, repo)[1]
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + "git's list of the changes cannot be read" + BASE_RETRY]


def test_a_repository_whose_path_is_not_utf_8_is_compared(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git's answer is read as every other reader of a path from git reads it (os.fsdecode): the step runs"""
    repo = _python(tmp_path, graph={"alpha": [], "beta": ["alpha"]})
    odd, original = os.fsencode(tmp_path) + b"/caf\xe9", cli_git.run_git

    def stand_in(args, where=None, *rest, **named):
        if "--show-prefix" in args:
            return odd + b"\n\n"
        return original(args, repo if os.fsencode(str(where)) == odd else where, *rest, **named)
    for module in (cli_cycles, cli_git_revision, cli_git):  # the contents of the files are asked in cli_git
        monkeypatch.setattr(module, "run_git", stand_in)
    code, answer = _json(monkeypatch, capsys, repo)
    found = [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert len(found) == 1 and "close a circular dependency: " in found[0], (found, answer["skipped_checks"])
    assert code == 1


def test_the_log_line_gives_the_same_reason(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    said = []
    monkeypatch.setattr(cli_cycles, "write_log", lambda text, level="info": said.append((text, level)))
    _json(monkeypatch, capsys, repo)
    assert said == [(BASE_LINE + REASON, "warning")]


def test_with_a_baseline_in_use_the_finding_is_new_and_counted(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "baseline")
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    _break_git(monkeypatch, _revision_diff)
    code, answer = _json(monkeypatch, capsys, repo)
    found = [v for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert [v.get("baseline") for v in found] == ["new"] and code == 1


# ---------- a comparison that was made is kept ----------

def test_a_temporary_directory_that_cannot_be_removed_does_not_undo_the_comparison(tmp_path, git_env,  # noqa: F811
                                                                                   monkeypatch, capsys):
    """The comparison is made before the directory is removed: the cycle it found is the answer, never "did not run" """
    repo = _python(tmp_path, graph={"alpha": [], "beta": ["alpha"]})
    monkeypatch.setattr(cli_cycles, "tempfile", SimpleNamespace(TemporaryDirectory=_NotRemoved))
    code, answer = _json(monkeypatch, capsys, repo)
    found = [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert len(found) == 1 and "close a circular dependency: " in found[0] and code == 1
    assert not [note for note in answer["skipped_checks"] if "did not run" in note]


class _NotRemoved(tempfile.TemporaryDirectory):
    """A temporary directory whose removal is refused (a file still open on Windows)"""

    def __exit__(self, *args):
        super().__exit__(*args)
        raise PermissionError(13, "Permission denied", self.name)


def test_a_failed_removal_does_not_take_the_place_of_git_s_reason(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _python(tmp_path)
    _break_git(monkeypatch, _revision_diff)
    monkeypatch.setattr(cli_cycles, "tempfile", SimpleNamespace(TemporaryDirectory=_NotRemoved))
    code, answer = _json(monkeypatch, capsys, repo)
    assert [v["message"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [
        BASE_LINE + REASON + BASE_RETRY]
    assert code == 1


def test_a_failed_removal_does_not_hide_a_state_that_cannot_be_told(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The command still stops with its sentence and exit 2"""
    from headrace.unsearchable import CannotTell
    repo = _python(tmp_path)

    def cannot_tell(self, words):
        raise CannotTell("cannot access path: x (Permission denied)")
    monkeypatch.setattr(cli_cycles._Sides, "compared", cannot_tell)
    monkeypatch.setattr(cli_cycles, "tempfile", SimpleNamespace(TemporaryDirectory=_NotRemoved))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--base", "HEAD"])
    assert cli.main() == 2
    assert "cannot access path: x (Permission denied)" in capsys.readouterr().err


def test_explain_violation_tells_a_step_that_did_not_run():
    from headrace.core_findings_texts import EXPLANATIONS
    assert "or of the changes since a revision, that did not run" in EXPLANATIONS["dependency_cycle"]["description"]
