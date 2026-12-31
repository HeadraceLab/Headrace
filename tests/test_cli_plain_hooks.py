"""Plain text in the Git hooks (G-27): the installed pre-commit hook (run_pre_commit) and the post-commit hook, its
Python code and its sh wrapper, follow HEADRACE_PLAIN, with the forms of the one table (headrace.cli_plain.SYMBOLS)."""
import contextlib
import io
import subprocess

from _hooks_sh_wrapper import GONE_POST, _commit, _lines, git_env, needs_sh, repo  # noqa: F401  (fixtures)
from conformance.result_projects import build
from headrace.cli_plain import PLAIN_ENV, plain_text
from headrace.hooks import POST_COMMIT_SCRIPT
from test_hooks_sh_wrapper import _install_with_interpreter


def _pre_commit_output(root, monkeypatch):
    from headrace.cli_commands import run_pre_commit
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True)
    monkeypatch.chdir(root)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_pre_commit(staged=True)
    return code, out.getvalue()


def test_the_pre_commit_hook_follows_the_variable(tmp_path, monkeypatch, git_env):  # noqa: F811
    """The hook calls run_pre_commit directly, without the command line's main. Mutant: only main reads the
    variable"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    code, normal = _pre_commit_output(build(tmp_path / "normal", "plain"), monkeypatch)
    monkeypatch.setenv(PLAIN_ENV, "1")
    plain_code, plain = _pre_commit_output(build(tmp_path / "plain", "plain"), monkeypatch)
    assert code == plain_code == 1
    assert not normal.isascii() and plain == plain_text(normal) and plain.isascii()


def _post_commit_lines(monkeypatch, value):
    """What the post-commit hook's Python code prints when it cannot import headrace"""
    namespace = {"__name__": "post_commit"}
    exec(compile(POST_COMMIT_SCRIPT, "post-commit", "exec"), namespace)
    if value is None:
        monkeypatch.delenv(PLAIN_ENV, raising=False)
    else:
        monkeypatch.setenv(PLAIN_ENV, value)
    err = io.StringIO()
    real_import = __import__

    def no_headrace(name, *args, **kwargs):
        if name.startswith("headrace"):
            raise ImportError("no headrace here")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", no_headrace)
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        assert namespace["main"]() == 0
    monkeypatch.undo()
    return err.getvalue()


def test_the_post_commit_hook_code_follows_the_variable(monkeypatch):
    """Its notice when headrace cannot be imported, where the table cannot be imported either: the forms are written
    into the script from the table. Mutant: the script prints its symbols as they are"""
    normal = _post_commit_lines(monkeypatch, None)
    plain = _post_commit_lines(monkeypatch, "1")
    assert normal.startswith("⚠️ headrace post-commit: cannot import")
    assert plain == plain_text(normal) and plain.isascii()
    assert _post_commit_lines(monkeypatch, "0") == normal


@needs_sh
def test_the_post_commit_wrapper_follows_the_variable(repo, monkeypatch, tmp_path):  # noqa: F811
    """The sh wrapper's notice when the interpreter is gone. Mutant: the wrapper prints its symbol as it is"""
    gone = tmp_path / "gone" / "bin" / "python"
    _install_with_interpreter(repo, monkeypatch, gone)
    result = _commit(repo, lenient=True, extra_env={PLAIN_ENV: "1"})
    assert result.returncode == 0, result.stderr
    post = result.stderr.splitlines()[-2:]
    assert post == [plain_text(line) for line in _lines(GONE_POST, gone)]
    assert all(line.isascii() for line in post)
    normal = _commit(repo, lenient=True, extra_env={PLAIN_ENV: "0"})
    assert normal.stderr.splitlines()[-2:] == _lines(GONE_POST, gone)
