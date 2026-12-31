"""Constants, fixtures and helpers shared by tests/test_hooks_sh_wrapper.py and tests/test_hooks_sh_wrapper_gone.py:
the expected messages, the git environment and repository fixtures, commits and the hooks directory."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
needs_sh = pytest.mark.skipif(sys.platform == "win32", reason="runs the hooks through git and sh")
GONE_PRE = [
    "headrace pre-commit: Headrace's Python is gone ({python}), so Headrace was probably uninstalled; no check was run",
    "  to remove the hooks: reinstall Headrace and run headrace hooks uninstall, or delete {hooks}/pre-commit and "
    "{hooks}/post-commit and restore any <hook>.headrace-backup",
]
BLOCKED = "  commit blocked: reinstall Headrace, or set HEADRACE_HOOK_LENIENT=1 to skip the check"
LENIENT = "  HEADRACE_HOOK_LENIENT=1: skipping the check and letting this commit through"
GONE_POST = [
    "⚠️ headrace post-commit: Headrace's Python is gone ({python}), so Headrace was probably uninstalled; graph.json was not "
    "exported",
    GONE_PRE[1],
]
REMOVAL = re.compile(r"  to remove the hooks: reinstall Headrace and run headrace hooks uninstall, or delete (.+)/pre-commit "
                     r"and \1/post-commit and restore any <hook>\.headrace-backup")


def _lines(template, python, hooks=".git/hooks"):
    """The lines of a message template for an interpreter path and the hooks directory the hook names (git runs the
    hooks of the default directory as .git/hooks/<hook>)"""
    return [line.format(python=python, hooks=hooks) for line in template]


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    values = {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
              "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
              "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


@pytest.fixture
def repo(tmp_path, git_env):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial", "--no-verify"], check=True)
    return root


def _commit(repo, *, lenient=False, extra_env=None):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    env.pop("HEADRACE_HOOK_LENIENT", None)
    if lenient:
        env["HEADRACE_HOOK_LENIENT"] = "1"
    env.update(extra_env or {})
    return subprocess.run(["git", "-C", str(repo), "commit", "--allow-empty", "-qm", "c"], capture_output=True,
                          text=True, env=env)


def _head(repo):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
