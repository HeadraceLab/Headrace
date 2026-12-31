"""Review round 8, E1-1: the messages for installing, uninstalling and showing the status of hooks are
consistent English.

These tests check the real output (after interpolation): it contains no CJK text and no full-width
punctuation, hook names are separated by ", ", the parts of a message by "; ", and every ASCII comma,
semicolon or colon is followed by a space.
"""
import re
import subprocess
import sys

import pytest

from headrace import cli
from headrace.hooks import BACKUP_SUFFIX, GitHooks

CJK = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
USER_HOOK = "#!/bin/sh\nexit 0\n"


def assert_english(text, where):
    assert re.search(r"[A-Za-z]{2,}", text), f"{where} should be English: {text!r}"
    assert not CJK.search(text), f"{where} contains CJK text: {text!r}"
    assert not FULL_WIDTH.search(text), f"{where} contains full-width punctuation: {text!r}"
    assert not re.search(r"[,;:](?=\S)", text), f"{where} has a comma, semicolon or colon without a space: {text!r}"


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


@pytest.fixture
def repo(tmp_path, git_env):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    (root / ".git" / "hooks").mkdir(exist_ok=True)
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


# ---------- Messages returned by GitHooks ----------

def test_install_messages(repo):
    hooks = GitHooks(str(repo))
    assert hooks.install()["message"] == "installed hooks: pre-commit, post-commit"
    assert hooks.install(["post-commit"])["message"] == "installed hooks: post-commit"
    assert hooks.install(["no-such-hook"])["message"] == "no hooks to install"


def test_install_message_mentions_backup(repo):
    (repo / ".git" / "hooks" / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    result = GitHooks(str(repo)).install()
    assert result["success"] is True and result["backed_up"] == ["pre-commit"]
    assert result["message"] == "installed hooks: pre-commit, post-commit; backed up existing hooks: pre-commit (restored on uninstall)"


def test_uninstall_messages(repo):
    hooks_dir = repo / ".git" / "hooks"
    (hooks_dir / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    hooks = GitHooks(str(repo))
    hooks.install()
    result = hooks.uninstall()
    assert result["removed"] == ["pre-commit", "post-commit"] and result["restored"] == ["pre-commit"]
    assert result["message"] == "uninstalled hooks: pre-commit, post-commit; restored existing hooks: pre-commit"
    assert hooks.uninstall()["message"] == "no hooks to uninstall"
    # when this tool's hook is gone and only the backup is left: just restore the backup
    (hooks_dir / "pre-commit").rename(hooks_dir / ("pre-commit" + BACKUP_SUFFIX))
    result = hooks.uninstall()
    assert result["removed"] == [] and result["restored"] == ["pre-commit"]
    assert result["message"] == "restored existing hooks: pre-commit"


def test_status_messages(repo):
    hooks = GitHooks(str(repo))
    assert hooks.status()["message"] == "no hooks of this tool are installed"
    hooks.install(["pre-commit"])
    assert hooks.status()["message"] == "installed hooks: pre-commit"
    hooks.install()
    assert hooks.status()["message"] == "installed hooks: pre-commit, post-commit"


def test_not_a_git_repository_message(tmp_path, git_env):
    plain = tmp_path / "plain"
    plain.mkdir()
    hooks = GitHooks(str(plain))
    for result in (hooks.install(), hooks.uninstall(), hooks.status()):
        assert result["success"] is False
        assert result["message"] == "not in a Git repository, cannot manage hooks"


def test_every_message_is_english(repo, tmp_path):
    hooks_dir = repo / ".git" / "hooks"
    (hooks_dir / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    hooks = GitHooks(str(repo))
    messages = [hooks.status(), hooks.install(), hooks.status(), hooks.uninstall(), hooks.uninstall()]
    # when another hook is in place and a backup already exists, no hook is installed
    (hooks_dir / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    (hooks_dir / ("pre-commit" + BACKUP_SUFFIX)).write_text(USER_HOOK, encoding="utf-8")
    messages.append(hooks.install())
    plain = tmp_path / "plain"
    plain.mkdir()
    messages.append(GitHooks(str(plain)).status())
    for result in messages:
        assert_english(result["message"], "hook message")


# ---------- Real command-line output ----------

def test_cli_hooks_output(repo, monkeypatch, capsys):
    (repo / ".git" / "hooks" / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    outputs = []
    for action, expected in [  # status names the other hook and the backup by name (the designer's answer 11, 2026-12-10)
        ("status", "no hooks of this tool are installed\nhook not of this tool: pre-commit"),
        ("install", "✅ installed hooks: pre-commit, post-commit; backed up existing hooks: pre-commit (restored on uninstall)"),
        ("status", "installed hooks: pre-commit, post-commit\nbackup file: pre-commit.headrace-backup"),
        ("uninstall", "✅ uninstalled hooks: pre-commit, post-commit; restored existing hooks: pre-commit"),
        ("uninstall", "✅ no hooks to uninstall"),
    ]:
        code, out, err = run(["hooks", action], monkeypatch, capsys, repo)
        assert code == 0 and err == "", (action, out, err)
        assert out.splitlines() == expected.splitlines(), (action, out)
        outputs.append(out)
    for out in outputs:
        assert_english(out.strip(), "hooks command output")


def test_cli_hooks_outside_git(tmp_path, git_env, monkeypatch, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    for action in ("install", "uninstall", "status"):
        code, out, err = run(["hooks", action], monkeypatch, capsys, plain)
        assert code == 1, (action, out, err)
        assert out.splitlines() == ["❌ not in a Git repository, cannot manage hooks"], (action, out)
        assert_english(out.strip(), "hooks command output")
