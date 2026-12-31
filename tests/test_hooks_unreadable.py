"""A hook file that cannot be read is named by every hooks command (queue row AZL-48).

`hooks status` lists it on a line of its own, "unreadable: <hook> (<reason>)", beside the lines for an older and an
unknown format, and gives its name under the key "unreadable". `hooks install` and `hooks uninstall` do with it what
they did before (install backs it up unread, as a hook of another tool, or installs nothing when a backup is in the
way; uninstall leaves it in place) and now say so. Neither overwrites or removes a file it cannot read. When the hooks
directory itself cannot be searched, `hooks status` says so once, on a line of the same form, and no command names a
hook file it cannot see."""
import errno
import os
import sys

import pytest

from _hooks_sh_wrapper import git_env, repo  # noqa: F401  (fixtures)
from headrace.hooks_unreadable import unreadable_reason
from headrace.hooks import BACKUP_SUFFIX, GitHooks
from headrace.unsearchable import CannotTell

pytestmark = pytest.mark.skipif(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="needs a file its owner cannot read (chmod 000, not as root)")
DENIED = os.strerror(errno.EACCES)
USER_HOOK = "#!/bin/sh\necho mine\n"


def _dir(root):
    return root / ".git" / "hooks"


@pytest.fixture
def locked(repo):  # noqa: F811
    """lock(name, text=None): make the hook name unreadable (written with text first when given); the modes are
    restored at the end, wherever the file is by then"""
    made = []

    def lock(name, text=None):
        path = _dir(repo) / name
        if text is not None:
            path.write_text(text, encoding="utf-8")
        path.chmod(0o000)
        made.append(name)
        return path
    yield lock
    for name in made:
        for candidate in (_dir(repo) / name, _dir(repo) / (name + BACKUP_SUFFIX)):
            if candidate.exists():
                candidate.chmod(0o755)


def test_the_reason_is_the_system_s_and_only_for_a_file_that_cannot_be_read(repo, locked):  # noqa: F811
    GitHooks(str(repo)).install()
    assert unreadable_reason(_dir(repo) / "pre-commit") is None       # a readable hook
    assert unreadable_reason(_dir(repo) / "no-such-hook") is None     # no file
    assert unreadable_reason(_dir(repo)) is None                      # no regular file
    assert unreadable_reason(locked("post-commit")) == DENIED


def test_status_lists_it_on_a_line_of_its_own(repo, locked):  # noqa: F811
    GitHooks(str(repo)).install()
    locked("post-commit")
    result = GitHooks(str(repo)).status()
    assert result == {"success": True, "installed": ["pre-commit"], "unreadable": ["post-commit"],
                      "message": f"installed hooks: pre-commit\nunreadable: post-commit ({DENIED})"}
    locked("pre-commit")
    assert GitHooks(str(repo)).status()["message"] == (
        f"no hooks of this tool are installed\nunreadable: pre-commit ({DENIED}), post-commit ({DENIED})")


def test_status_puts_the_line_after_those_of_the_formats(repo, locked):  # noqa: F811
    GitHooks(str(repo)).install()
    path = _dir(repo) / "pre-commit"
    path.write_text(path.read_text(encoding="utf-8").replace("# headrace hook format v3", "# headrace hook format v2", 1),
                    encoding="utf-8")
    locked("post-commit")
    assert GitHooks(str(repo)).status()["message"].splitlines() == [
        "installed hooks: pre-commit",
        "ℹ️ older format: pre-commit (hook format v2; this Headrace writes v3): it still works; run headrace hooks install "
        "to renew it",
        f"unreadable: post-commit ({DENIED})"]


def test_the_command_prints_the_line(repo, locked, capsys, monkeypatch):  # noqa: F811
    from headrace import cli
    locked("pre-commit", USER_HOOK)
    monkeypatch.setattr(sys, "argv", ["headrace", "hooks", "status", "--path", str(repo)])
    assert cli.main() == 0
    assert capsys.readouterr().out == f"no hooks of this tool are installed\nunreadable: pre-commit ({DENIED})\n"


def test_install_backs_it_up_unread_and_says_so(repo, locked):  # noqa: F811
    path = locked("pre-commit", USER_HOOK)
    result = GitHooks(str(repo)).install()
    assert result["success"] and result["installed"] == ["pre-commit", "post-commit"]
    assert result["backed_up"] == ["pre-commit"]
    assert result["message"] == ("installed hooks: pre-commit, post-commit; backed up existing hooks: pre-commit "
                                 f"(restored on uninstall); unreadable: pre-commit ({DENIED}), backed up unread")
    backup = _dir(repo) / ("pre-commit" + BACKUP_SUFFIX)
    backup.chmod(0o644)
    assert backup.read_text(encoding="utf-8") == USER_HOOK and "headrace managed hook" in path.read_text("utf-8")
    assert GitHooks(str(repo)).status()["message"] == (  # the backup by name (the designer's answer 11, 2026-12-10)
        f"installed hooks: pre-commit, post-commit\nbackup file: pre-commit{BACKUP_SUFFIX}")


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_install_with_a_backup_in_the_way_leaves_it_and_says_so(repo, locked):  # noqa: F811
    path = locked("pre-commit", USER_HOOK)
    backup = _dir(repo) / ("pre-commit" + BACKUP_SUFFIX)
    backup.write_text("#!/bin/sh\necho older\n", encoding="utf-8")
    result = GitHooks(str(repo)).install()
    assert result["success"] is False and result["installed"] == [] and result["backed_up"] == []
    assert result["message"] == (
        "pre-commit already has a backup pre-commit.headrace-backup; to avoid overwriting a user hook, no hooks were "
        f"installed and the hooks directory was left unchanged; unreadable: pre-commit ({DENIED}), left in place")
    path.chmod(0o644)
    assert path.read_text(encoding="utf-8") == USER_HOOK and backup.read_text("utf-8") == "#!/bin/sh\necho older\n"
    assert not (_dir(repo) / "post-commit").exists()


def test_uninstall_leaves_it_in_place_and_says_so(repo, locked):  # noqa: F811
    GitHooks(str(repo)).install()
    path = locked("post-commit")
    result = GitHooks(str(repo)).uninstall()
    assert result["success"] and result["removed"] == ["pre-commit"] and result["restored"] == []
    assert result["message"] == f"uninstalled hooks: pre-commit; unreadable: post-commit ({DENIED}), left in place"
    assert path.exists() and not (_dir(repo) / "pre-commit").exists()
    again = GitHooks(str(repo)).uninstall()
    assert again["message"] == f"no hooks to uninstall; unreadable: post-commit ({DENIED}), left in place"
    assert path.exists()


@pytest.fixture
def unsearchable(repo):  # noqa: F811
    """lock(mode): the hooks directory given mode, one without the search permission; restored at the end"""
    hooks = _dir(repo)

    def lock(mode):
        hooks.chmod(mode)
        try:
            os.lstat(hooks / "pre-commit")
        except PermissionError:
            return
        except FileNotFoundError:
            pass
        hooks.chmod(0o755)
        pytest.skip("a directory without the search permission can still be searched here")
    yield lock
    hooks.chmod(0o755)


@pytest.mark.parametrize("installed", [False, True], ids=["no hooks", "hooks installed"])
@pytest.mark.parametrize("mode", [0o600, 0o000], ids=["0600", "0000"])
def test_status_says_once_that_the_hooks_dir_cannot_be_searched(repo, unsearchable, mode, installed):  # noqa: F811
    if installed:
        GitHooks(str(repo)).install()
    unsearchable(mode)
    assert unreadable_reason(_dir(repo) / "pre-commit") is None  # a file it cannot see is not one it cannot read
    with pytest.raises(CannotTell) as told:  # whether one is installed cannot be told: the status stops (IT-1)
        GitHooks(str(repo)).status()
    assert str(told.value) == f".git/hooks/pre-commit cannot be read: the directory .git/hooks cannot be searched ({DENIED})"


def test_install_and_uninstall_name_no_hook_file_in_an_unsearchable_dir(repo, unsearchable):  # noqa: F811
    """IT-2 (H3): a hooks directory whose contents cannot be told is never 'no hooks to uninstall' nor a bare 'cannot
    write': install and uninstall stop with the state's sentence, as status does"""
    unsearchable(0o600)
    for action in ("install", "uninstall"):
        with pytest.raises(CannotTell, match=r"cannot be read: the directory \S*hooks cannot be searched"):
            getattr(GitHooks(str(repo)), action)()


def test_readable_hooks_read_as_before(repo):  # noqa: F811
    hooks = GitHooks(str(repo))
    assert hooks.install()["message"] == "installed hooks: pre-commit, post-commit"
    assert hooks.status() == {"success": True, "installed": ["pre-commit", "post-commit"],
                              "message": "installed hooks: pre-commit, post-commit"}
    assert hooks.uninstall()["message"] == "uninstalled hooks: pre-commit, post-commit"
    assert hooks.uninstall()["message"] == "no hooks to uninstall"
