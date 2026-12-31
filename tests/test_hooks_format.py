"""The format of the hooks Headrace installs (coordinator's ruling on review finding 1): the post-commit hook follows
HEADRACE_PLAIN, so the format rises to 3; `hooks status` says when an installed hook of Headrace is of an older format and
how to renew it, read from each hook by one rule (hooks.hook_format, the current number stated once in
HOOK_FORMAT). A current hook, a hook that is not Headrace's and no hook read as before.

The designer's Q5: the line of an older hook is an info that says the hook still works, that it does not follow
HEADRACE_PLAIN, and how to renew it, and the exit status of `hooks status` does not change for it. Only the post-commit
hook is said not to follow HEADRACE_PLAIN: the pre-commit hook of every format hands the check to run_pre_commit of the
installed Headrace, which reads the variable, and prints no symbol of its own (test below)."""
import subprocess
import sys

import pytest

from _hooks_sh_wrapper import git_env, repo  # noqa: F401  (fixtures)
from headrace.hooks import HOOK_FORMAT, HOOK_FORMAT_LINE, HOOK_MARKER, GitHooks, hook_format

V2_LINE = "# headrace hook format v2 (sh wrapper)"


def _hooks_dir(root):
    return root / ".git" / "hooks"


def _older(root, name, line=V2_LINE):
    """The installed hook name made of an older format: format 2's line, or format 1 (a Python script whose second
    line is the marker)"""
    path = _hooks_dir(root) / name
    text = path.read_text(encoding="utf-8")
    if line is None:  # format 1: the Python script, its third line the start of its docstring
        path.write_text(f'#!/usr/bin/env python\n{HOOK_MARKER}\n"""\nheadrace hook\n"""\n', encoding="utf-8")
    else:
        path.write_text(text.replace(HOOK_FORMAT_LINE, line, 1), encoding="utf-8")


def test_the_format_is_stated_once_and_written_in_every_hook(repo):  # noqa: F811
    assert HOOK_FORMAT == 3 and HOOK_FORMAT_LINE == "# headrace hook format v3 (sh wrapper)"
    GitHooks(str(repo)).install()
    for name in ("pre-commit", "post-commit"):
        assert hook_format(_hooks_dir(repo) / name) == HOOK_FORMAT


def test_the_format_of_an_older_hook_is_read_by_the_one_rule(repo, tmp_path):  # noqa: F811
    GitHooks(str(repo)).install()
    _older(repo, "pre-commit")
    _older(repo, "post-commit", None)
    assert hook_format(_hooks_dir(repo) / "pre-commit") == 2
    assert hook_format(_hooks_dir(repo) / "post-commit") == 1


def test_status_of_current_hooks_reads_as_before(repo):  # noqa: F811
    GitHooks(str(repo)).install()
    result = GitHooks(str(repo)).status()
    assert result == {"success": True, "installed": ["pre-commit", "post-commit"],
                      "message": "installed hooks: pre-commit, post-commit"}


def test_status_of_an_older_hook_says_so_and_how_to_renew_it(repo):  # noqa: F811
    """Mutant: status reads the marker only"""
    GitHooks(str(repo)).install()
    _older(repo, "post-commit")
    result = GitHooks(str(repo)).status()
    assert result["installed"] == ["pre-commit", "post-commit"] and result["older"] == ["post-commit"]
    assert result["message"] == ("installed hooks: pre-commit, post-commit\n"
                                 "ℹ️ older format: post-commit (hook format v2; this Headrace writes v3): it still works but "
                                 "does not follow HEADRACE_PLAIN; run headrace hooks install to renew it")
    _older(repo, "pre-commit", None)
    assert GitHooks(str(repo)).status()["message"].endswith(
        "ℹ️ older format: pre-commit (hook format v1), post-commit (hook format v2; this Headrace writes v3): they still "
        "work, but the post-commit hook does not follow HEADRACE_PLAIN; run headrace hooks install to renew them")


def test_an_older_pre_commit_hook_alone_is_not_said_to_ignore_the_variable(repo):  # noqa: F811
    """Mutant: the HEADRACE_PLAIN clause for every older hook"""
    GitHooks(str(repo)).install()
    _older(repo, "pre-commit")
    assert GitHooks(str(repo)).status()["message"].splitlines()[1] == (
        "ℹ️ older format: pre-commit (hook format v2; this Headrace writes v3): it still works; run headrace hooks install "
        "to renew it")


def test_the_pre_commit_hook_prints_no_symbol_of_its_own_and_hands_the_check_to_the_command():
    """Why an older pre-commit hook follows HEADRACE_PLAIN: the script of every format (format 1 of Headrace 0.1.1, a
    Python script of its own; formats 2 and 3, this one) prints no symbol of the table and calls run_pre_commit of the
    installed Headrace, which reads the variable when it is called without the command line's choice"""
    from headrace.hooks import PRE_COMMIT_SCRIPT
    from headrace.plain_symbols import SYMBOLS
    assert [symbol for symbol, _ in SYMBOLS if symbol in PRE_COMMIT_SCRIPT] == []
    assert "return run_pre_commit(staged=True)" in PRE_COMMIT_SCRIPT


def test_status_of_a_hook_that_is_not_headrace_s_and_of_none_read_as_before(repo):  # noqa: F811
    assert GitHooks(str(repo)).status() == {"success": True, "installed": [],
                                             "message": "no hooks of this tool are installed"}
    (_hooks_dir(repo) / "pre-commit").write_text("#!/bin/sh\n# headrace hook format v2 (sh wrapper)\nexit 0\n",
                                                  encoding="utf-8")
    # not this tool's: named by name as another's hook since the designer's answer 11 of 2026-12-10
    assert GitHooks(str(repo)).status()["message"] == ("no hooks of this tool are installed\n"
                                                       "hook not of this tool: pre-commit")


def test_install_renews_an_older_hook_and_uninstall_removes_either_format(repo):  # noqa: F811
    hooks = GitHooks(str(repo))
    hooks.install()
    _older(repo, "pre-commit")
    _older(repo, "post-commit", None)
    assert hooks.install()["installed"] == ["pre-commit", "post-commit"]
    assert hooks.status()["message"] == "installed hooks: pre-commit, post-commit"
    _older(repo, "pre-commit")
    _older(repo, "post-commit", None)
    assert hooks.uninstall()["removed"] == ["pre-commit", "post-commit"]
    assert not (_hooks_dir(repo) / "pre-commit").exists()


@pytest.mark.parametrize("line", [V2_LINE, None], ids=["format-2", "format-1"])
def test_the_command_prints_the_note(repo, line, capsys):  # noqa: F811
    from headrace import cli
    GitHooks(str(repo)).install()
    _older(repo, "post-commit", line)
    subprocess.run(["git", "-C", str(repo), "status"], check=True, capture_output=True)
    import sys
    saved = sys.argv
    sys.argv = ["headrace", "hooks", "status", "--path", str(repo)]
    try:
        assert cli.main() == 0
    finally:
        sys.argv = saved
    out = capsys.readouterr().out
    assert out.startswith("installed hooks: pre-commit, post-commit\nℹ️ older format: post-commit (hook format v")
    assert out.rstrip().endswith("it still works but does not follow HEADRACE_PLAIN; run headrace hooks install to renew it")


@pytest.mark.parametrize("line", [V2_LINE, None, "# edited by hand"], ids=["format-2", "format-1", "unknown"])
def test_the_exit_status_of_status_does_not_change_for_an_older_hook(repo, line, monkeypatch, capsys):  # noqa: F811
    """0 with current hooks, and 0 with an older one (or one of a format this Headrace does not know). Mutant: status
    fails (exit 1) for an older hook"""
    from headrace import cli
    GitHooks(str(repo)).install()
    monkeypatch.setattr(sys, "argv", ["headrace", "hooks", "status", "--path", str(repo)])
    assert cli.main() == 0
    _older(repo, "post-commit", line)
    assert cli.main() == 0
    monkeypatch.setattr(sys, "argv", ["headrace", "hooks", "status", "--path", str(repo), "--plain"])
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "[INFO] older format: " in out or line == "# edited by hand"


def test_format_1_in_its_sh_form_is_read_as_format_1(repo):  # noqa: F811
    GitHooks(str(repo)).install()
    path = _hooks_dir(repo) / "pre-commit"
    path.write_text(f'#!/bin/sh\n{HOOK_MARKER}\nexec "/opt/my tools/python" - "$@" <<\'HEADRACE_HOOK\'\nx\nHEADRACE_HOOK\n',
                    encoding="utf-8")
    assert hook_format(path) == 1


def test_a_third_line_this_headrace_does_not_know_is_called_that(repo):  # noqa: F811
    """A hook edited by hand on its third line is not named format v1 (second review). Mutant: every hook without a
    format line read as format 1"""
    GitHooks(str(repo)).install()
    _older(repo, "post-commit", "# edited by hand")
    assert hook_format(_hooks_dir(repo) / "post-commit") is None
    assert GitHooks(str(repo)).status()["message"] == (
        "installed hooks: pre-commit, post-commit\nunknown format: post-commit (a format this Headrace does not know): "
        "run headrace hooks install to renew it")
    _older(repo, "pre-commit")  # an older one beside it: a line each, the unknown one not called older
    assert GitHooks(str(repo)).status()["message"].splitlines()[1:] == [
        "ℹ️ older format: pre-commit (hook format v2; this Headrace writes v3): it still works; run headrace hooks install to "
        "renew it",
        "unknown format: post-commit (a format this Headrace does not know): run headrace hooks install to renew it"]


def test_the_readme_says_the_format_is_the_hooks_common_one():
    from pathlib import Path
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "The format is the common one of all the hooks Headrace installs" in readme


@pytest.mark.skipif(__import__("os").name == "nt" or __import__("os").geteuid() == 0, reason="needs chmod 000")
def test_a_hook_file_that_cannot_be_read_is_listed_as_unreadable(repo):  # noqa: F811
    """_is_ours cannot read it, so status does not count it as Headrace's; it names it on a line of its own (AZL-48,
    tests/test_hooks_unreadable.py)"""
    GitHooks(str(repo)).install()
    path = _hooks_dir(repo) / "post-commit"
    path.chmod(0o000)
    try:
        assert GitHooks(str(repo)).status()["message"] == ("installed hooks: pre-commit\n"
                                                           "unreadable: post-commit (Permission denied)")
    finally:
        path.chmod(0o755)
