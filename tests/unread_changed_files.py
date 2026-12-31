"""A changed file that the scan cannot read, made by a stand-in, for the tests of the commit-time dependency_cycle step
(tests/test_commit_step_unread_file.py and its two neighbours): the scan refuses a content that holds a mark, while the
file's own check reads it. So the tests ask nothing of an encoding or of a syntax, which a later change may come to read."""
import json

import pytest

from headrace.scanner import ProjectScanner

from cycle_commits import git, run
from cycle_projects import path, source
from test_commit_step_not_run import _mixed

ERROR = "ValueError: refused by the test"
THIS, THEIR = f"the scan cannot read this content ({ERROR})", f"the scan cannot read their content (the first: {ERROR})"
COMMIT, SINCE = "the dependency cycle check of this commit did not run for ", \
    "the dependency cycle check of the changes since HEAD did not run for "
COMMIT_MEND, BASE_MEND = "; mend the file and run the commit again", "; mend the file and run the check again"
COMMIT_AGAIN, BASE_AGAIN = "; run the commit again", "; run the check again"
ROADS = ("staged", "tree", "hook", "base")
UNREAD, UNREAD_LATER = "REFUSED = 1\n", "REFUSED = 2\n"
TRANSIENT = "PASSING = 1\n"
READ = "X = 1\n"


class _Passing(ValueError):
    """An error that another run may not meet (a trial parse over its limit of time: file_info.FileInfo.transient)"""
    transient = True


@pytest.fixture
def the_scan_refuses_the_mark(monkeypatch):
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        if "PASSING" in content:
            raise _Passing("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)


def exempt(*patterns, checks=True):
    """The exemptions of files from the cycle check alone, or from every check"""
    return "exemptions:\n" + "".join(f"  - pattern: '{pattern}'\n    reason: test\n"
                                     + ("    checks: [dependency_cycle]\n" if checks else "") for pattern in patterns)


def ignored(*patterns):
    return "enforcement:\n  ignore_patterns: [" + ", ".join(f"'{pattern}'" for pattern in patterns) + "]\n"


def python(tmp_path, files, changed, rules=""):
    """A Python project committed with files, and changed written over it"""
    return _mixed(tmp_path / "repo", ("python",), files, changed, rules)


def closing(name, *deps):
    """(path, text) of a file of cycle_projects' Python family"""
    return {path("python", name): source("python", name, deps)}


def on(road, monkeypatch, capsys, repo, target="."):
    """(exit code, standard output) of a road over the changes of the working tree"""
    git(repo, "add", "-A")
    if road == "tree":
        git(repo, "reset", "-q")
        return run(monkeypatch, capsys, repo, "pre-commit")
    if road == "staged":
        return run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    if road == "hook":
        from headrace.cli_commands import run_pre_commit
        monkeypatch.chdir(repo)
        return run_pre_commit(staged=True), capsys.readouterr().out
    return run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD")


def said(road, files, reason=THIS):
    """(the line, the message) of a road for files, as the sentence names them"""
    line = (SINCE if road == "base" else COMMIT) + f"{files}: {reason}"
    return line, line + (BASE_MEND if road == "base" else COMMIT_MEND)


def answer(monkeypatch, capsys, repo, target=".", *more):
    """(exit code, JSON answer) of check <target> --base HEAD"""
    code, out = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", "json", *more)
    return code, json.loads(out)


def cycle_findings(found):
    return [(v["file"], v["severity"], v["message"]) for v in found["violations"] if v["type"] == "dependency_cycle"]


def step_records(found):
    """The files each record of the step in an answer (or in an entry of its files) names"""
    return [tuple(record.get("files") or ()) for record in found["skips"] if record["cause"] == "step_not_run"]


def entries(found):
    return {entry["file"]: entry for entry in found["files"]}
