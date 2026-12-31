"""The commit-time dependency_cycle step where the branch HEAD names has no commit and git keeps a reflog under its name
(the lead's ruling S6a of 2026-12-26). A reflog that holds no entry says nothing: a first commit, with its note. One that
holds an entry stands for a branch that had commits: whether this one is new or was lost cannot be told, so the step did
not run, in words that are true both ways, with a way on that is not "run the commit again". Real states of git; what git
answers in each was measured first."""
import os
import shutil
import subprocess

import pytest

from headrace import cli_cycles
from headrace.guard import Headrace

from cycle_commits import cycle_lines, git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import source, write
from git_that_fails import FAILS, WORDS, git_that_fails, posix_only
from test_commit_step_git_cannot_answer import ALPHA, NO_COMMIT, NO_HEAD, _branch, _closing, _did_not_run, _on
from test_commit_step_not_run import COMMIT_LINE, COMMIT_RETRY

pytestmark = posix_only
UNTOLD = ("the branch {branch} that HEAD names has no commit, while a record of earlier commits stands under its name (its "
          "reflog), so it cannot be told whether the branch is new or was lost")
FOLDED = (" (git lists the branch {other}, whose name differs from it in letter case alone: on a volume that folds letter "
          "case the record may be that branch's)")
WAY_OUT = ("; if the branch was lost, restore it; if it is new, commit once with dependency_cycles.commits: false, or give "
           "it another name, one that no other branch has in any letter case")


def _reftable(repo):
    try:
        git(repo, "refs", "migrate", "--ref-format=reftable")
    except subprocess.CalledProcessError:
        pytest.skip("this git has no reftable")


def _logged_orphan(repo, name="new"):
    """The one command of git that makes an empty reflog: checkout -l --orphan where reflogs are switched off"""
    git(repo, "config", "core.logAllRefUpdates", "false")
    git(repo, "checkout", "-q", "-l", "--orphan", name)
    git(repo, "reflog", "exists", f"refs/heads/{name}")  # raises where git holds none


EMPTY = {
    "files": _logged_orphan,
    "a name that is not ASCII": lambda repo: _logged_orphan(repo, "\u00e9-new"),
    "a reftable": lambda repo: (_reftable(repo), _logged_orphan(repo)),
}


def _changed_again(repo):
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="AGAIN = 1\n")})


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("state", EMPTY)
def test_a_first_commit_on_a_branch_with_an_empty_reflog_keeps_its_note(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                        road, state):
    repo = _closing(tmp_path)
    EMPTY[state](repo)
    _changed_again(repo)
    code, out = _on(road, monkeypatch, capsys, repo)
    assert out.count(NO_COMMIT) == 1 and "did not run" not in out and code == 0, out


def _untold(outcome, reason):
    """The one finding with reason and the way out, its line under Skipped, and none of the words that are false here"""
    code, out = outcome
    said = [each.strip() for each in out.splitlines() if "did not run" in each]
    assert len([each for each in said if COMMIT_LINE + reason + WAY_OUT in each]) == 1, out
    assert f"Skipped: {COMMIT_LINE}{reason}" in said, out
    assert NO_HEAD not in out and COMMIT_RETRY not in out and NO_COMMIT not in out and cycle_lines(out) == [], out
    assert code == 1, out


def _packed_away(repo):
    git(repo, "pack-refs", "--all")
    (repo / ".git" / "packed-refs").write_text("", encoding="utf-8")


LOST = {"its file removed": lambda repo: (repo / ".git" / _branch(repo)).unlink(), "packed-refs emptied": _packed_away}


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("state", LOST)
def test_a_lost_branch_is_said_as_what_cannot_be_told(tmp_path, git_env, monkeypatch, capsys, road, state):  # noqa: F811
    repo = _closing(tmp_path)
    git(repo, "branch", "another")
    branch = _branch(repo).replace("refs/heads/", "", 1)
    LOST[state](repo)
    _untold(_on(road, monkeypatch, capsys, repo), UNTOLD.format(branch=branch))


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("other, name", [("topic", "Topic"), ("team/topic", "team/TOPIC"), ("caf\u00e9", "caf\u00c9")])
def test_a_new_branch_that_another_folds_to_names_that_branch(tmp_path, git_env, monkeypatch, capsys, road, other,  # noqa: F811
                                                              name):
    """On a volume that folds case git finds the record of the other branch, packed, under the new name; on another volume
    the test puts a copy of the record there"""
    repo = _closing(tmp_path)
    git(repo, "branch", other)
    git(repo, "branch", other + "-2")  # begins with the name, and is no other spelling of it
    git(repo, "pack-refs", "--all")
    git(repo, "checkout", "-q", "--orphan", name)
    logs = repo / ".git" / "logs" / "refs" / "heads"
    if not (logs / name).exists():
        (logs / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(logs / other, logs / name)
    _untold(_on(road, monkeypatch, capsys, repo), UNTOLD.format(branch=name) + FOLDED.format(other=other))


@pytest.mark.parametrize("text", ["--git-path logs/refs/heads/", " for-each-ref "])
def test_a_git_that_fails_at_a_question_on_the_record_is_the_finding(tmp_path, git_env, monkeypatch, capsys, text):  # noqa: F811
    repo = _closing(tmp_path)
    LOST["its file removed"](repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {text: FAILS})
    _did_not_run(_on("staged", monkeypatch, capsys, repo), "staged", f"git failed: {WORDS}")


def test_an_answer_on_the_place_of_the_record_that_is_cut_short_is_the_finding(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                               capsys):
    repo = _closing(tmp_path)
    LOST["its file removed"](repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {"--git-path logs/refs/heads/": "printf .git/lo; exit 0"})
    _did_not_run(_on("staged", monkeypatch, capsys, repo), "staged", NO_HEAD)


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a mode that locks the owner out")
def test_a_record_that_cannot_be_read_is_the_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _closing(tmp_path)
    log = repo / ".git" / "logs" / _branch(repo)
    LOST["its file removed"](repo)
    log.chmod(0)
    try:
        _did_not_run(_on("staged", monkeypatch, capsys, repo), "staged", "Permission denied")
    finally:
        log.chmod(0o644)


def test_the_suggestion_of_the_finding_has_no_retry(tmp_path, git_env, monkeypatch):  # noqa: F811
    repo = _closing(tmp_path)
    LOST["its file removed"](repo)
    monkeypatch.chdir(repo)
    guard = Headrace(str(repo))
    with guard.scan_snapshot():
        found = cli_cycles.commit_findings(guard, repo, True)
        cli_cycles.place_not_run(guard, found, repo, [ALPHA])
    finding, = found[ALPHA]
    assert "run it again" not in finding.suggestion and "dependency_cycles.commits: false" in finding.suggestion


def test_a_lost_branch_whose_reflog_was_emptied_is_the_stated_limit(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """As in a repository that keeps no reflogs: nothing git holds tells it from a first commit (CONFIG.md, section 16)"""
    repo = _closing(tmp_path)
    git(repo, "reflog", "expire", "--expire=all", "--all")
    LOST["its file removed"](repo)
    code, out = _on("staged", monkeypatch, capsys, repo)
    assert out.count(NO_COMMIT) == 1 and code == 0, out
