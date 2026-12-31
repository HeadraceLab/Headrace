"""Round 4, K1: installing, uninstalling and running Git hooks.

- FA-19: only this tool's own hooks are recognized (exact match on a dedicated marker line); a user hook that merely mentions the tool's name is backed up as usual and not uninstalled;
- FC-2: uninstall removes only this tool's hooks;
- FA-20: an error when --path does not exist or is not a directory, without falling back to an enclosing repository;
- FA-21: when the hook's interpreter cannot import this tool (for example, pyyaml is missing), the real cause is printed and the commit is blocked;
  it passes only when HEADRACE_HOOK_LENIENT=1 is set.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.hooks import BACKUP_SUFFIX, GitHooks, POST_COMMIT_SCRIPT, PRE_COMMIT_SCRIPT

SRC = Path(__file__).resolve().parent.parent / "src"
needs_shebang = pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang to run hooks")
needs_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="requires symbolic links")
USER_HOOK = "#!/bin/sh\n# my checks, then Headrace\nexit 0\n"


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
    return root


def hooks_dir(repo):
    path = repo / ".git" / "hooks"
    path.mkdir(exist_ok=True)
    return path


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


# ---------- FA-19 / FC-2: only our own hooks are recognized ----------

def test_user_hook_mentioning_the_tool_name_is_backed_up(repo):
    hook = hooks_dir(repo) / "pre-commit"
    hook.write_text(USER_HOOK, encoding="utf-8")
    result = GitHooks(str(repo)).install()
    assert result["success"] is True
    assert result["backed_up"] == ["pre-commit"]
    assert (hook.parent / ("pre-commit" + BACKUP_SUFFIX)).read_text(encoding="utf-8") == USER_HOOK


def test_uninstall_keeps_a_user_hook_mentioning_the_tool_name(repo):
    hook = hooks_dir(repo) / "pre-commit"
    hook.write_text(USER_HOOK, encoding="utf-8")
    result = GitHooks(str(repo)).uninstall()
    assert result["success"] is True and result["removed"] == []
    assert hook.read_text(encoding="utf-8") == USER_HOOK


def test_uninstall_keeps_a_plain_user_hook_and_status_reports_nothing(repo):
    hook = hooks_dir(repo) / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hooks = GitHooks(str(repo))
    assert hooks.uninstall()["removed"] == []
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    status = hooks.status()
    assert status["success"] is True and status["installed"] == []


def test_install_uninstall_round_trip_restores_the_user_hook(repo):
    hook = hooks_dir(repo) / "pre-commit"
    hook.write_text(USER_HOOK, encoding="utf-8")
    hooks = GitHooks(str(repo))
    hooks.install()
    assert hooks.status()["installed"] == ["pre-commit", "post-commit"]
    result = hooks.uninstall()
    assert sorted(result["removed"]) == ["post-commit", "pre-commit"]
    assert result["restored"] == ["pre-commit"]
    assert hook.read_text(encoding="utf-8") == USER_HOOK
    assert not (hook.parent / "post-commit").exists()


def test_reinstall_does_not_back_up_our_own_hook(repo):
    hooks = GitHooks(str(repo))
    hooks.install()
    result = hooks.install()
    assert result["success"] is True and result["backed_up"] == []
    assert not list(hooks_dir(repo).glob("*" + BACKUP_SUFFIX))


@pytest.mark.parametrize("interpreter", [None, "/opt/my tools/python3"], ids=["plain", "spaces"])
@pytest.mark.parametrize("template", [PRE_COMMIT_SCRIPT, POST_COMMIT_SCRIPT], ids=["pre", "post"])
def test_rendered_hooks_carry_the_marker_line(interpreter, template):
    from headrace.hooks import HOOK_MARKER
    script = GitHooks.render_script(template, interpreter)
    assert script.splitlines()[1] == HOOK_MARKER
    assert "Headrace" not in HOOK_MARKER


@needs_symlinks
def test_install_replaces_a_dangling_hook_symlink_instead_of_following_it(repo, tmp_path):
    outside = tmp_path / "outside_hook"
    os.symlink(outside, hooks_dir(repo) / "pre-commit")
    result = GitHooks(str(repo)).install(["pre-commit"])
    assert result["success"] is True
    assert not outside.exists(), "wrote outside the hooks directory through a dangling link"
    assert not (hooks_dir(repo) / "pre-commit").is_symlink()
    assert os.path.islink(hooks_dir(repo) / ("pre-commit" + BACKUP_SUFFIX))


# ---------- FA-20: path does not exist ----------

def test_nonexistent_path_is_rejected(repo):
    hooks = GitHooks(str(repo / "no_such_dir"))
    for result in (hooks.install(), hooks.uninstall(), hooks.status()):
        assert result["success"] is False
        assert "no_such_dir" in result["message"]
    assert not (hooks_dir(repo) / "pre-commit").exists()


def test_file_path_is_rejected(repo):
    result = GitHooks(str(repo / "pyproject.toml")).install()
    assert result["success"] is False
    assert not (hooks_dir(repo) / "pre-commit").exists()


def test_cli_hooks_with_nonexistent_path_exits_2(repo, monkeypatch, capsys):
    code, out = run(["hooks", "install", "--path", "no_such_dir"], monkeypatch, capsys, repo)
    assert code == 2, out
    assert "no_such_dir" in out
    assert not (hooks_dir(repo) / "pre-commit").exists()


def test_cli_hooks_outside_a_repository_exits_1(tmp_path, monkeypatch, capsys, git_env):
    plain = tmp_path / "plain"
    plain.mkdir()
    code, out = run(["hooks", "status", "--path", str(plain)], monkeypatch, capsys, tmp_path)
    assert code == 1, out


# ---------- FA-21: no silent pass when the hook interpreter lacks a dependency ----------

@pytest.fixture
def broken_package(tmp_path):
    """A headrace that fails on import (simulating a hook interpreter without pyyaml)"""
    root = tmp_path / "broken_site"
    (root / "headrace").mkdir(parents=True)
    (root / "headrace" / "__init__.py").write_text(
        "raise ModuleNotFoundError(\"No module named 'yaml'\", name='yaml')\n", encoding="utf-8")
    return root


def _run_hook(repo, script, env_extra):
    """Run the hook's Python code as its sh wrapper does: the code between the heredoc lines, given to the hook's
    interpreter on standard input in the repository root (E2E P-002 made every hook a sh wrapper)"""
    hook = hooks_dir(repo) / "pre-commit"
    hook.write_text(GitHooks.render_script(script), encoding="utf-8")
    code = hook.read_text(encoding="utf-8").split("<<'HEADRACE_HOOK'\n", 1)[1].rsplit("\nHEADRACE_HOOK\n", 1)[0]
    env = os.environ.copy()
    env.update(env_extra)
    return subprocess.run([sys.executable, "-"], input=code, cwd=repo, capture_output=True, text=True, env=env)


def test_hook_blocks_and_shows_the_real_import_error(repo, broken_package, git_env):
    (repo / "bad.py").write_text("def f(:\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    result = _run_hook(repo, PRE_COMMIT_SCRIPT, {"PYTHONPATH": str(broken_package)})
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "No module named 'yaml'" in output
    assert "not installed, skipping" not in output
    assert "HEADRACE_HOOK_LENIENT" in output


def test_hook_lenient_mode_lets_the_commit_through_with_a_warning(repo, broken_package, git_env):
    (repo / "bad.py").write_text("def f(:\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    result = _run_hook(repo, PRE_COMMIT_SCRIPT,
                       {"PYTHONPATH": str(broken_package), "HEADRACE_HOOK_LENIENT": "1"})
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "No module named 'yaml'" in output


def test_post_commit_hook_reports_the_import_error_without_failing(repo, broken_package, git_env):
    result = _run_hook(repo, POST_COMMIT_SCRIPT, {"PYTHONPATH": str(broken_package)})
    assert result.returncode == 0
    assert "No module named 'yaml'" in result.stdout + result.stderr


@needs_shebang
def test_commit_through_git_is_blocked_when_the_hook_cannot_import(repo, broken_package, git_env):
    GitHooks(str(repo)).install(["pre-commit"])
    (repo / "bad.py").write_text("def f(:\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    env = os.environ.copy()
    env.update(git_env)
    env["PYTHONPATH"] = str(broken_package)
    result = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], capture_output=True, text=True,
                            env=env)
    assert result.returncode != 0
    assert "No module named 'yaml'" in result.stdout + result.stderr


def _template_main(script):
    namespace = {"__name__": "headrace_hook"}
    exec(compile(script, "hook", "exec"), namespace)
    return namespace["main"]


def test_pre_commit_hook_blocks_with_one_line_on_an_internal_error(monkeypatch, capsys):
    from headrace import cli_commands

    def boom(staged):
        raise RuntimeError("rules file is corrupt")

    monkeypatch.setattr(cli_commands, "run_pre_commit", boom)
    assert _template_main(PRE_COMMIT_SCRIPT)() == 1
    captured = capsys.readouterr()
    lines = [line for line in (captured.out + captured.err).splitlines() if line.strip()]
    assert len(lines) == 1 and "RuntimeError" in lines[0] and "rules file is corrupt" in lines[0]
    assert "Traceback" not in captured.err


def test_pre_commit_hook_returns_the_check_result(monkeypatch):
    from headrace import cli_commands
    for code in (0, 1):
        monkeypatch.setattr(cli_commands, "run_pre_commit", lambda staged, code=code: code)
        assert _template_main(PRE_COMMIT_SCRIPT)() == code
