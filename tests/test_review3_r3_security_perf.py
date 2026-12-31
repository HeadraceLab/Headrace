"""R3S-2: results of git rev-parse / git config are cached per EnforcementLayer.

The cache is invalidated when .git/config, HEAD or the hooks directory (or other config files git reads, or git-related environment variables) change, with an upper bound of a few seconds;
on a cache hit, safe_write starts no git subprocess.
"""
import sys
import os
import shutil
import subprocess

import pytest

from headrace import enforcement as enforcement_module
from headrace import enforcement_policy, git_state
from headrace.enforcement import EnforcementLayer

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="requires git")
GOOD = "def good_name():\n    return 1\n"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


@pytest.fixture
def git_calls(monkeypatch):
    """Count the calls of git the enforcement layer makes, each one start of git (git_runs.git_answer)"""
    calls = []
    real = git_state.git_answer

    def counting(args, *rest, **kwargs):
        calls.append(list(args))
        return real(args, *rest, **kwargs)

    monkeypatch.setattr(git_state, "git_answer", counting)
    return calls


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


def _ok(result):
    assert result["success"] is True, result


def _rejected(result):
    assert result["success"] is False and result["action"] == "rejected", result


def test_repeated_writes_reuse_git_results(repo, git_calls):
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    first = len(git_calls)
    assert first >= 1
    for i in range(5):
        _ok(layer.safe_write("pkg/a.py", GOOD + "#%d\n" % i, force=True))
        _rejected(layer.safe_write(".git/hooks/pre-commit", "#!/bin/sh\n", force=True))
    assert len(git_calls) == first, git_calls[first:]


def test_git_config_change_invalidates(repo, git_calls):
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    (repo / "newhooks").mkdir()
    _git(repo, "config", "core.hooksPath", "newhooks")
    _rejected(layer.safe_write("newhooks/helper.py", GOOD, force=True))
    assert list((repo / "newhooks").iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_hooks_dir_change_invalidates(repo):
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("tools/other.py", GOOD, force=True))
    os.symlink(os.path.join("..", "..", "tools", "merge.py"), str(repo / ".git" / "hooks" / "post-merge"))
    _rejected(layer.safe_write("tools/merge.py", GOOD, force=True))
    assert not (repo / "tools" / "merge.py").exists()


def test_head_change_invalidates(repo, git_calls):
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    before = len(git_calls)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/other-branch\n", encoding="utf-8")
    _ok(layer.safe_write("pkg/a.py", GOOD + "\n", force=True))
    assert len(git_calls) > before


def test_included_config_change_invalidates(repo):
    inc = repo / "tools" / "inc.gitconfig"
    inc.parent.mkdir()
    inc.write_text("[core]\n\tpager = less\n", encoding="utf-8")
    _git(repo, "config", "include.path", "../tools/inc.gitconfig")
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    inc.write_text("[core]\n\thooksPath = shared-hooks-dir\n", encoding="utf-8")
    _rejected(layer.safe_write("shared-hooks-dir/helper.py", GOOD, force=True))
    assert not (repo / "shared-hooks-dir").exists()


def test_git_environment_change_invalidates(repo, monkeypatch, tmp_path):
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    global_cfg = tmp_path / "global.gitconfig"
    global_cfg.write_text("[core]\n\thooksPath = %s\n" % (repo / "ghooks").as_posix(), encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_cfg))
    _rejected(layer.safe_write("ghooks/helper.py", GOOD, force=True))
    assert not (repo / "ghooks").exists()


def test_a_hooks_path_in_a_config_file_git_lists_is_protected_even_when_overridden(repo, monkeypatch, tmp_path):
    """The config files git lists (here the global one) are read for core.hooksPath too, also for a value the
    repository's own config overrides (mutant: the listed origins dropped from the config files)"""
    global_cfg = tmp_path / "global.gitconfig"
    global_cfg.write_text("[core]\n\thooksPath = %s\n" % (repo / "ghooks").as_posix(), encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_cfg))
    _git(repo, "config", "core.hooksPath", "local-hooks")
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    _rejected(layer.safe_write("ghooks/helper.py", GOOD, force=True))
    assert not (repo / "ghooks").exists()


def test_cache_has_time_limit(repo, git_calls, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(enforcement_policy, "_monotonic", lambda: now[0], raising=False)
    layer = EnforcementLayer(str(repo))
    _ok(layer.safe_write("pkg/a.py", GOOD, force=True))
    before = len(git_calls)
    now[0] += 0.5
    _ok(layer.safe_write("pkg/a.py", GOOD + "\n", force=True))
    assert len(git_calls) == before
    now[0] += enforcement_module.GIT_STATE_TTL + 0.1
    _ok(layer.safe_write("pkg/a.py", GOOD + "\n\n", force=True))
    assert len(git_calls) > before
    assert 1 <= enforcement_module.GIT_STATE_TTL <= 10


def test_not_a_repo_runs_git_at_most_once_per_refresh(tmp_path, git_calls):
    root = tmp_path / "plain"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    layer = EnforcementLayer(str(root))
    for i in range(4):
        _ok(layer.safe_write("pkg/a.py", GOOD + "#%d\n" % i, force=True))
    assert len(git_calls) <= 1
