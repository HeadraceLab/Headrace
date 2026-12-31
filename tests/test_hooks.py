"""Tests for hooks module"""
import subprocess

from headrace.hooks import GitHooks


class TestGitHooks:
    def test_init(self):
        hooks = GitHooks(".")
        assert hooks is not None

    def test_status(self, tmp_path, monkeypatch):
        # Assert the exact value (FC-54: the old 'success' in result held for both branches)
        empty = tmp_path / "empty.gitconfig"
        empty.write_text("", encoding="utf-8")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        plain = tmp_path / "plain"
        plain.mkdir()
        result = GitHooks(str(plain)).status()
        assert result["success"] is False
        assert result["message"] == "not in a Git repository, cannot manage hooks"

        repo = tmp_path / "repo"
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
        hooks = GitHooks(str(repo))
        result = hooks.status()
        assert result["success"] is True and result["installed"] == []
        assert hooks.install(["pre-commit"])["success"] is True
        result = hooks.status()
        assert result["success"] is True and result["installed"] == ["pre-commit"]
        assert "pre-commit" in result["message"]

    def test_install_nonexistent_git(self, tmp_path):
        hooks = GitHooks(str(tmp_path))
        result = hooks.install()
        assert result["success"] is False
