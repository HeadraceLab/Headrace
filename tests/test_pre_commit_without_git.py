"""`headrace pre-commit` in a Git repository where the git command cannot be started (E2E P-009).

In a container image without git (the python slim images), a project copied in with its `.git` made `headrace pre-commit
--staged` say "make sure this runs in a Git repository", which it was. When there is no git command, the message now
says that the git command was not found and that pre-commit needs git on PATH; a git that is there and cannot be
started gets "error: cannot start git: " and the reason; the exit code stays 1. A git that runs and fails (outside a
repository) keeps its own message. The GUIDE's requirements say that the Git hooks and
`headrace pre-commit` need git, while the checks do not.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

ROOT = Path(__file__).resolve().parents[1]
NOT_FOUND = "error: the git command was not found; pre-commit needs git on PATH"
NOT_A_REPO = "error: cannot get the changed files; make sure this runs in a Git repository"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    (root / "view.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def _pre_commit(monkeypatch, capsys, cwd, *args):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", *args])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.err.strip()


@pytest.mark.parametrize("args", [("--staged",), ()], ids=["staged", "worktree"])
def test_without_the_git_command_pre_commit_says_git_was_not_found(repo, tmp_path, monkeypatch, capsys, args):
    """Mutant: an OSError from starting git gives the "make sure this runs in a Git repository" message (the text at
    79fd735a)"""
    no_git = tmp_path / "no-git-bin"
    no_git.mkdir()
    monkeypatch.setenv("PATH", str(no_git))
    code, err = _pre_commit(monkeypatch, capsys, repo, *args)
    assert code == 1
    assert err == NOT_FOUND


@pytest.mark.skipif(sys.platform == "win32", reason="the executable bit is a POSIX notion")
@pytest.mark.parametrize("args", [("--staged",), ()], ids=["staged", "worktree"])
def test_a_git_that_cannot_be_started_is_named_with_the_reason(repo, tmp_path, monkeypatch, capsys, args):
    """A file named git on PATH that cannot be run (no execute permission): the git command is there, so the message
    gives the reason the system reports instead of saying it was not found (review R12, F21). Mutant: every OSError
    gives the not-found message (the code at 992f53e4)"""
    bad = tmp_path / "bad-git-bin"
    bad.mkdir()
    (bad / "git").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (bad / "git").chmod(0o644)
    monkeypatch.setenv("PATH", str(bad))
    code, err = _pre_commit(monkeypatch, capsys, repo, *args)
    assert code == 1
    assert err == "error: cannot start git: Permission denied"


def test_outside_a_repository_the_message_is_unchanged(tmp_path, monkeypatch, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    code, err = _pre_commit(monkeypatch, capsys, plain, "--staged")
    assert code == 1
    assert err == NOT_A_REPO


def test_the_readme_requirements_name_git_for_the_hooks_and_pre_commit():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    runtime = next(line for line in readme.splitlines() if line.startswith("- Runtime: "))
    assert "the Git hooks and `headrace pre-commit` run the `git` command, so they need git on PATH" in runtime
    assert "the checks themselves run without it" in runtime
