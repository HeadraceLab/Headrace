"""The commit-time dependency_cycle step with changed files that the scan really cannot read, beside the stand-in of
tests/test_commit_step_unread_file.py: a file without permission to read it, a content over the cap on a source file, and a
trial parse that a limit stopped. Each closes a circle with beta, which imports it: no such commit may pass in silence."""
import os

import pytest

from headrace import parse_isolation
from headrace.repository_files import FILE_KINDS

from cycle_commits import cycle_lines, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import path, source, write
from unread_changed_files import BASE_AGAIN, BASE_MEND, COMMIT, COMMIT_AGAIN, COMMIT_MEND, SINCE, closing, on, python

ALPHA = path("python", "alpha")


def _closing(tmp_path, extra=""):
    """beta imports alpha in HEAD, and alpha imports beta now"""
    return python(tmp_path, {**closing("alpha"), **closing("beta", "alpha")},
                  {ALPHA: source("python", "alpha", ["beta"], extra=extra)})


def _is_said(outcome, road, reason, way_out):
    code, out = outcome
    said = [each for each in out.splitlines() if (SINCE if road == "base" else COMMIT) + ALPHA in each]
    assert [each for each in said if reason in each and way_out in each] != [], out
    assert cycle_lines(out) == [] and code == 1, out


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a mode that locks the owner out")
@pytest.mark.parametrize("road", ["tree", "base"])
def test_a_file_without_permission(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """On disk alone: git itself cannot add such a file. The files are given to git before the mode is taken away"""
    from cycle_commits import run
    repo = _closing(tmp_path)
    (repo / ALPHA).chmod(0)
    try:
        argv = ("pre-commit",) if road == "tree" else ("check", ".", "--base", "HEAD")
        _is_said(run(monkeypatch, capsys, repo, *argv), road, "Permission denied",
                 COMMIT_MEND if road == "tree" else BASE_MEND)
    finally:
        (repo / ALPHA).chmod(0o644)


@pytest.mark.parametrize("road", ["staged", "tree", "base"])
def test_a_content_over_the_cap(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    line = "# " + "x" * 997 + "\n"
    repo = _closing(tmp_path, extra=line * (FILE_KINDS["source"].cap // len(line) + 1))
    assert (repo / ALPHA).stat().st_size > FILE_KINDS["source"].cap
    _is_said(on(road, monkeypatch, capsys, repo), road, "the scan cannot read this content (",
             COMMIT_MEND if road != "base" else BASE_MEND)


SLOW_ON_THE_MARK = ("import sys, time\ndata = sys.stdin.buffer.read()\nif b'TAKES_LONG' in data:\n    time.sleep(60)\n"
                    "sys.stdout.write('lag:0')\n")


@pytest.mark.parametrize("road", ["staged", "base"])
def test_a_trial_parse_that_its_limit_stopped(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """A real child and its real limit of time; the retry is true here, since the next run may stay within it"""
    monkeypatch.setattr(parse_isolation, "_child_check", None)
    monkeypatch.setattr(parse_isolation, "_python_child_works", lambda: True)
    monkeypatch.setattr(parse_isolation, "CHILD_SCRIPT", SLOW_ON_THE_MARK)
    repo = _closing(tmp_path)
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="TAKES_LONG = 1\n")})
    monkeypatch.setenv(parse_isolation.MODE_ENV, "all")
    monkeypatch.setenv(parse_isolation.TIMEOUT_ENV, "3")
    outcome = on(road, monkeypatch, capsys, repo)
    _is_said(outcome, road, "exceeded 3 seconds", BASE_AGAIN if road == "base" else COMMIT_AGAIN)
