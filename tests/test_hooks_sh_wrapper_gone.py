"""The sh wrapper of the git hooks when the interpreter is gone (pipx uninstall, uv tool uninstall): pre-commit
blocks with Headrace's message unless HEADRACE_HOOK_LENIENT=1, post-commit only warns, and the removal advice names the
hooks directory the hook lives in.

Split out of tests/test_hooks_sh_wrapper.py.
"""
import os
import subprocess
import sys

import pytest

from headrace.hooks import GitHooks, POST_COMMIT_SCRIPT, PRE_COMMIT_SCRIPT

from _hooks_sh_wrapper import (SRC, needs_sh, GONE_PRE, BLOCKED, LENIENT, GONE_POST, REMOVAL, _lines, 
                               _commit, _head)
from _hooks_sh_wrapper import git_env, repo  # noqa: F401  (pytest fixtures)
from test_hooks_sh_wrapper import _install_with_interpreter


# ---------- the interpreter is gone (pipx uninstall, uv tool uninstall) ----------

@needs_sh
def test_pre_commit_blocks_with_a_headrace_message_when_the_interpreter_is_gone(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """Mutant: the wrapper execs the interpreter without checking that it exists (git's 'cannot exec' comes back)"""
    gone = tmp_path / "pipx" / "venvs" / "headrace" / "bin" / "python"
    _install_with_interpreter(repo, monkeypatch, gone)
    before = _head(repo)
    result = _commit(repo)
    assert result.returncode == 1, result.stderr
    assert result.stderr.splitlines() == _lines(GONE_PRE, gone) + [BLOCKED]
    assert _head(repo) == before


@needs_sh
def test_lenient_lets_the_commit_through_and_post_commit_only_warns(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """Mutant: HEADRACE_HOOK_LENIENT=1 is not read by the wrapper"""
    gone = tmp_path / "uv" / "tools" / "headrace" / "bin" / "python"
    _install_with_interpreter(repo, monkeypatch, gone)
    before = _head(repo)
    result = _commit(repo, lenient=True)
    assert result.returncode == 0, result.stderr
    expected = (_lines(GONE_PRE, gone) + [LENIENT]
                + _lines(GONE_POST, gone))
    assert result.stderr.splitlines() == expected
    assert _head(repo) != before


@needs_sh
@pytest.mark.parametrize("value", ["0", "true", ""], ids=["zero", "true", "empty"])
def test_only_the_value_1_of_lenient_lets_the_commit_through_the_wrapper(repo, monkeypatch, tmp_path, value):  # noqa: F811  (the fixture)
    """HEADRACE_HOOK_LENIENT=1 is the one value that skips the check, in the wrapper as in the hook's Python code and the
    README (review R4, F19). Mutant M11: the wrapper tests `[ -n "$HEADRACE_HOOK_LENIENT" ]`, so 0 and true let the
    commit through"""
    gone = tmp_path / "gone" / "bin" / "python"
    _install_with_interpreter(repo, monkeypatch, gone)
    before = _head(repo)
    result = _commit(repo, extra_env={"HEADRACE_HOOK_LENIENT": value})
    assert result.returncode == 1, result.stderr
    assert result.stderr.splitlines() == _lines(GONE_PRE, gone) + [BLOCKED]
    assert _head(repo) == before


@pytest.mark.parametrize("value", ["0", "true", ""], ids=["zero", "true", "empty"])
def test_only_the_value_1_of_lenient_lets_the_commit_through_the_python_code(tmp_path, value):
    """The same for the hook's Python code when its interpreter cannot import Headrace (review R4, F5). Mutant: the code
    tests `if os.environ.get("HEADRACE_HOOK_LENIENT"):`, so 0 and true let the commit through"""
    shadow = tmp_path / "no-headrace"
    (shadow / "headrace").mkdir(parents=True)
    (shadow / "headrace" / "__init__.py").write_text("raise ModuleNotFoundError(\"No module named 'headrace'\", "
                                                   "name='headrace')\n", encoding="utf-8")
    code = GitHooks.render_script(PRE_COMMIT_SCRIPT).split("<<'HEADRACE_HOOK'\n", 1)[1].rsplit("\nHEADRACE_HOOK\n", 1)[0]
    env = {**os.environ, "PYTHONPATH": str(shadow), "HEADRACE_HOOK_LENIENT": value}
    result = subprocess.run([sys.executable, "-"], input=code, capture_output=True, text=True, cwd=tmp_path, env=env)
    assert result.returncode == 1, result.stderr
    assert result.stderr.splitlines()[-1].startswith("  commit blocked: ")


@needs_sh
@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_venv_interpreter_link_whose_target_is_gone_counts_as_gone(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """A venv's bin/python is a link to its base interpreter; when the base goes (a Homebrew upgrade removes the old
    Python), the link dangles, and the wrapper gives the Headrace message and honours HEADRACE_HOOK_LENIENT=1 as for a
    missing path (P-002; review R4, F20). The base here is a stand-in file, removed before any commit. Mutant M39: the
    wrapper tests `[ ! -f "$headrace_python" ] && [ ! -L "$headrace_python" ]`, so a dangling link counts as present and
    sh's exec error comes back"""
    base = tmp_path / "Cellar" / "python" / "bin" / "python3.12"
    base.parent.mkdir(parents=True)
    base.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    link = tmp_path / "venv" / "bin" / "python"
    link.parent.mkdir(parents=True)
    link.symlink_to(base)
    _install_with_interpreter(repo, monkeypatch, link)
    base.unlink()
    before = _head(repo)
    result = _commit(repo)
    assert result.returncode == 1, result.stderr
    assert result.stderr.splitlines() == _lines(GONE_PRE, link) + [BLOCKED]
    assert _head(repo) == before
    result = _commit(repo, lenient=True)
    assert result.returncode == 0, result.stderr
    assert result.stderr.splitlines() == (_lines(GONE_PRE, link) + [LENIENT]
                                          + _lines(GONE_POST, link))
    assert _head(repo) != before


@needs_sh
def test_post_commit_warns_and_exits_0_when_the_interpreter_is_gone(tmp_path):
    """Mutant: the post-commit wrapper exits 1 like the pre-commit one"""
    gone = tmp_path / "gone" / "python3"
    hook = tmp_path / "post-commit"
    hook.write_text(GitHooks.render_script(POST_COMMIT_SCRIPT, str(gone)), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "HEADRACE_HOOK_LENIENT"}
    result = subprocess.run(["sh", str(hook)], capture_output=True, text=True, cwd=tmp_path, env=env)
    assert result.returncode == 0
    assert result.stderr.splitlines() == _lines(GONE_POST, gone, hooks=str(tmp_path))


# A hooks directory name with a quote, $, a backquote, a command substitution, a printf conversion and a backslash
ODD_NAME = "it's $HOME `x` $(touch pwned) 100%s x\\ty"


def _hooks_path_layout(repo, tmp_path, layout):  # noqa: F811  (the fixture)
    """Point the repository at the hooks directory of the layout; returns (the directory the commit runs in, the
    hooks directory git uses)"""
    if layout == "relative_hooks_path":
        subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", "githooks"], check=True)
        return repo, repo / "githooks"
    if layout in ("absolute_hooks_path", "odd_name"):
        shared = tmp_path / ("shared-hooks" if layout == "absolute_hooks_path" else ODD_NAME)
        subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(shared)], check=True)
        return repo, shared
    if layout == "linked_worktree":
        subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(tmp_path / "wt")], check=True)
        return tmp_path / "wt", repo / ".git" / "hooks"
    return repo, repo / ".git" / "hooks"


@needs_sh
@pytest.mark.parametrize("layout", ["default", "relative_hooks_path", "absolute_hooks_path", "linked_worktree",
                                    "odd_name"])
def test_the_removal_advice_names_the_hooks_directory_the_hook_lives_in(repo, monkeypatch, tmp_path, layout):  # noqa: F811  (the fixture)
    """With core.hooksPath, or in a linked worktree, the hooks are not in .git/hooks; the wrapper names the directory
    git ran it from, read from $0, and prints a name with a quote, $ or a backquote as it is (review R7, F1, F13).
    Mutant: the advice names .git/hooks whatever $0 is"""
    workdir, hooks_dir = _hooks_path_layout(repo, tmp_path, layout)
    _install_with_interpreter(workdir, monkeypatch, tmp_path / "gone" / "python3")
    result = _commit(workdir)
    named = REMOVAL.fullmatch(result.stderr.splitlines()[1])
    assert named, result.stderr
    assert os.path.isfile(os.path.join(workdir, named.group(1), "pre-commit")), named.group(1)
    assert os.path.samefile(os.path.join(workdir, named.group(1)), hooks_dir)
    assert not list(tmp_path.rglob("pwned"))


@needs_sh
def test_both_removal_lines_print_an_odd_hooks_directory_as_it_is(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """Final check K10: with HEADRACE_HOOK_LENIENT=1 both hooks run, and the removal lines of the pre-commit and the
    post-commit wrapper name a hooks directory with %s and a backslash in its name exactly as it is. Mutant R7f: both
    `printf '%s\\n' "{_SH_HOOKS_REMOVAL}"` lines changed to `printf "{_SH_HOOKS_REMOVAL}\\n"`, which reads the
    message as printf's format"""
    workdir, hooks_dir = _hooks_path_layout(repo, tmp_path, "odd_name")
    gone = tmp_path / "gone" / "python3"
    _install_with_interpreter(workdir, monkeypatch, gone)
    result = _commit(workdir, lenient=True)
    assert result.returncode == 0, result.stderr
    assert result.stderr.splitlines() == (_lines(GONE_PRE, gone, hooks=str(hooks_dir)) + [LENIENT]
                                          + _lines(GONE_POST, gone, hooks=str(hooks_dir)))
    assert not list(tmp_path.rglob("pwned"))


@needs_sh
def test_a_hook_run_from_its_own_directory_names_that_directory(tmp_path):
    """$0 without a directory part (`sh pre-commit` in the hooks directory): the advice names "." (review R7). Mutant:
    the bare-$0 branch of the wrapper's case gives .git/hooks (`*) headrace_hooks_dir=.git/hooks ;;`)"""
    hook = tmp_path / "pre-commit"
    hook.write_text(GitHooks.render_script(PRE_COMMIT_SCRIPT, str(tmp_path / "gone" / "python3")), encoding="utf-8")
    result = subprocess.run(["sh", "pre-commit"], capture_output=True, text=True, cwd=tmp_path,
                            env={k: v for k, v in os.environ.items() if k != "HEADRACE_HOOK_LENIENT"})
    assert result.stderr.splitlines()[1] == GONE_PRE[1].format(hooks=".")


@needs_sh
def test_the_python_message_names_the_hooks_directory_the_wrapper_passes(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """The interpreter is there and cannot import Headrace (pip uninstall): the hook's Python code names the directory
    the wrapper read from $0 (review R7). Mutant: the Python message names .git/hooks"""
    workdir, hooks_dir = _hooks_path_layout(repo, tmp_path, "relative_hooks_path")
    shadow = tmp_path / "no-headrace"
    (shadow / "headrace").mkdir(parents=True)
    (shadow / "headrace" / "__init__.py").write_text("raise ModuleNotFoundError(\"No module named 'headrace'\", "
                                                   "name='headrace')\n", encoding="utf-8")
    _install_with_interpreter(workdir, monkeypatch, sys.executable)
    result = _commit(workdir, extra_env={"PYTHONPATH": str(shadow)})
    lines = result.stderr.splitlines()
    assert result.returncode == 1 and lines[0].startswith("headrace pre-commit: cannot import the checker"), lines
    assert lines[2] == GONE_PRE[1].format(hooks="githooks")


@needs_sh
def test_commit_no_verify_after_pip_uninstall_names_the_ways_to_remove_the_hooks(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    """The interpreter is there and cannot import Headrace, and `git commit --no-verify` runs only the post-commit hook:
    its warning names the ways to remove the hooks, with the directory the wrapper passes (review R8). Mutant: the
    post-commit message has no removal line"""
    workdir, _ = _hooks_path_layout(repo, tmp_path, "relative_hooks_path")
    shadow = tmp_path / "no-headrace"
    (shadow / "headrace").mkdir(parents=True)
    (shadow / "headrace" / "__init__.py").write_text("raise ModuleNotFoundError(\"No module named 'headrace'\", "
                                                   "name='headrace')\n", encoding="utf-8")
    _install_with_interpreter(workdir, monkeypatch, sys.executable)
    env = {**os.environ, "PYTHONPATH": str(shadow)}
    result = subprocess.run(["git", "-C", str(workdir), "commit", "--no-verify", "--allow-empty", "-qm", "x"],
                            capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    assert result.stderr.splitlines()[1:] == [GONE_PRE[1].format(hooks="githooks")]


@needs_sh
def test_commit_no_verify_runs_post_commit_without_a_git_error(repo, monkeypatch, tmp_path):  # noqa: F811  (the fixture)
    gone = tmp_path / "gone" / "python3"
    _install_with_interpreter(repo, monkeypatch, gone)
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    result = subprocess.run(["git", "-C", str(repo), "commit", "--no-verify", "--allow-empty", "-qm", "x"],
                            capture_output=True, text=True, env=env)
    assert result.returncode == 0
    assert "cannot exec" not in result.stderr and "graph.json was not exported" in result.stderr
