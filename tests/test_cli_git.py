"""The one way the command line calls git (headrace.cli_git): run_git, and changed_since for check --base, in
repositories under tmp_path (the command's behaviour is in tests/test_cli_base.py)."""
import subprocess

import pytest

from headrace.cli_git import BASE_NOT_A_REPOSITORY, BASE_UNKNOWN_REVISION, changed_since, run_git


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.py").write_text("A = 1\n", encoding="utf-8")
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "first"]):
        run_git(argv, root)
    return root


def test_run_git_gives_the_standard_output_and_raises_on_failure(repo):
    assert run_git(["rev-parse", "--is-inside-work-tree"], repo) == b"true\n"
    with pytest.raises(subprocess.CalledProcessError):
        run_git(["rev-parse", "--verify", "--quiet", "no-such-ref"], repo)


def test_changed_since_names_the_changed_and_the_untracked_files(repo):
    (repo / "a.py").write_text("A = 2\n", encoding="utf-8")
    (repo / "b c.py").write_text("B = 1\n", encoding="utf-8")
    changes, error = changed_since(repo, "HEAD", ".")
    assert error is None and [path.name for path in changes.changed] == ["a.py", "b c.py"]


def test_changed_since_says_why_git_cannot_answer(repo, tmp_path, monkeypatch):
    assert changed_since(repo, "nope", ".") == (None, BASE_UNKNOWN_REVISION.format(revision="nope"))
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert changed_since(outside, "HEAD", "outside") == (None, BASE_NOT_A_REPOSITORY.format(path="outside"))


def test_a_revision_that_looks_like_an_option_is_a_revision(repo):
    """--end-of-options: a revision starting with a dash is not read as an option of git"""
    assert changed_since(repo, "--output=x", ".") == (None, BASE_UNKNOWN_REVISION.format(revision="--output=x"))
    assert not (repo / "x").exists()
