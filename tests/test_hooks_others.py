"""`hooks status` names the hooks that are not this tool's and the `-backup` files beside them (the designer's answer 11
of 2026-12-10).

"`hooks status` names the hooks present in the hook directory that are not this tool's, and the files ending in
`-backup` beside them, by name only, one line each", without recognizing whose they are; "it shows nothing when there
is nothing to show, so a project without such a hook sees no change". The lead's rulings: a hook is a file or a link
directly in the hooks directory (core.hooksPath followed) that is not this tool's, whose name ends neither in `.sample`
nor in `-backup`; a backup file is every file there whose name ends in `-backup`, this tool's own included; one line
each, sorted by name, after today's lines; the keys `others` and `backups` only when not empty; a hook file that cannot
be read keeps today's line only; a hooks directory that can be searched but not listed gets the listing's reason on a
line of its own and the key `not_listed`; only `status` changes."""
import errno
import os
import subprocess
import sys

import pytest

from _hooks_sh_wrapper import git_env, repo  # noqa: F401  (fixtures)
from headrace import cli
from headrace.hooks import BACKUP_SUFFIX, GitHooks

OTHER = "#!/bin/sh\nothertool run\n"
DENIED = os.strerror(errno.EACCES)
needs_posix = pytest.mark.skipif(os.name == "nt", reason="symbolic links, FIFOs and file modes of POSIX")
not_root = pytest.mark.skipif(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0,
                              reason="needs a file its owner cannot read (chmod 000, not as root)")


def _dir(root):
    return root / ".git" / "hooks"


def _put(directory, name, text=OTHER):
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def _status_out(repo, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sys, "argv", ["headrace", "hooks", "status", "--path", str(repo)])
    code = cli.main()
    return code, capsys.readouterr().out


def test_a_fresh_repository_sees_today_s_output_byte_for_byte(repo, capsys, monkeypatch):  # noqa: F811
    assert any(name.endswith(".sample") for name in os.listdir(_dir(repo)))  # git's own examples are there
    assert GitHooks(str(repo)).status() == {"success": True, "installed": [],
                                            "message": "no hooks of this tool are installed"}
    assert _status_out(repo, capsys, monkeypatch) == (0, "no hooks of this tool are installed\n")
    GitHooks(str(repo)).install()
    assert GitHooks(str(repo)).status() == {"success": True, "installed": ["pre-commit", "post-commit"],
                                            "message": "installed hooks: pre-commit, post-commit"}
    assert _status_out(repo, capsys, monkeypatch) == (0, "installed hooks: pre-commit, post-commit\n")


def test_another_tool_s_hook_and_its_backup_without_this_tool_s_hooks(repo, capsys, monkeypatch):  # noqa: F811
    _put(_dir(repo), "pre-commit")
    _put(_dir(repo), "pre-commit.othertool-backup", "#!/bin/sh\necho earlier\n")
    assert GitHooks(str(repo)).status() == {
        "success": True, "installed": [], "others": ["pre-commit"], "backups": ["pre-commit.othertool-backup"],
        "message": "no hooks of this tool are installed\nhook not of this tool: pre-commit\n"
                   "backup file: pre-commit.othertool-backup"}
    assert _status_out(repo, capsys, monkeypatch) == (
        0, "no hooks of this tool are installed\nhook not of this tool: pre-commit\n"
           "backup file: pre-commit.othertool-backup\n")


def test_another_tool_s_hook_and_its_backup_with_this_tool_s_hooks_installed(repo):  # noqa: F811
    _put(_dir(repo), "pre-commit")
    _put(_dir(repo), "pre-commit.othertool-backup", "#!/bin/sh\necho earlier\n")
    GitHooks(str(repo)).install()  # backs the other pre-commit up under this tool's own backup name
    result = GitHooks(str(repo)).status()
    assert result["installed"] == ["pre-commit", "post-commit"] and "others" not in result
    assert result["backups"] == ["pre-commit" + BACKUP_SUFFIX, "pre-commit.othertool-backup"]  # whoever's: sorted
    assert result["message"] == ("installed hooks: pre-commit, post-commit\n"
                                 f"backup file: pre-commit{BACKUP_SUFFIX}\nbackup file: pre-commit.othertool-backup")


def test_each_by_name_sorted_one_line_each_hooks_before_backups(repo):  # noqa: F811
    for name in ("pre-push", "commit-msg", "a-hook-git-may-add-later", "post-merge-backup", "commit-msg-backup"):
        _put(_dir(repo), name)
    result = GitHooks(str(repo)).status()
    assert result["others"] == ["a-hook-git-may-add-later", "commit-msg", "pre-push"]
    assert result["backups"] == ["commit-msg-backup", "post-merge-backup"]
    assert result["message"].splitlines() == [
        "no hooks of this tool are installed", "hook not of this tool: a-hook-git-may-add-later",
        "hook not of this tool: commit-msg", "hook not of this tool: pre-push", "backup file: commit-msg-backup",
        "backup file: post-merge-backup"]


def test_samples_and_directories_are_not_named(repo):  # noqa: F811
    _put(_dir(repo), "pre-push.sample")       # git's examples, whatever their name
    _put(_dir(repo), "my-own.sample")
    (_dir(repo) / "pre-commit.d").mkdir()      # a directory is not a hook
    (_dir(repo) / "old-backup").mkdir()        # nor a backup file
    assert GitHooks(str(repo)).status() == {"success": True, "installed": [],
                                            "message": "no hooks of this tool are installed"}


def test_this_tool_s_marker_under_another_name_is_this_tool_s(repo):  # noqa: F811
    GitHooks(str(repo)).install()
    ours = (_dir(repo) / "pre-commit").read_text(encoding="utf-8")
    _put(_dir(repo), "pre-merge-commit", ours)  # _is_ours, whatever its name: not named
    assert "others" not in GitHooks(str(repo)).status()


@needs_posix
def test_a_link_is_named_and_not_followed(repo, tmp_path):  # noqa: F811
    """The lead's ruling: a link is named and not followed, except one that leads to a directory, which counts as that
    directory and is not named"""
    os.symlink(tmp_path / "nowhere", _dir(repo) / "pre-push")         # leads nowhere
    os.symlink(_dir(repo) / "pre-applypatch", _dir(repo) / "pre-applypatch")  # a loop
    os.symlink(tmp_path, _dir(repo) / "post-checkout")                 # leads to a directory: not named
    target = _put(tmp_path, "real-hook")
    os.symlink(target, _dir(repo) / "commit-msg")
    os.mkfifo(_dir(repo) / "pre-rebase")                               # no directory: a file
    assert GitHooks(str(repo)).status()["others"] == ["commit-msg", "pre-applypatch", "pre-push", "pre-rebase"]


def test_core_hooks_path_is_followed(repo):  # noqa: F811
    custom = repo / "my-hooks"
    custom.mkdir()
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", "my-hooks"], check=True, timeout=60)
    _put(_dir(repo), "pre-push")                        # in the directory git no longer uses: not named
    _put(custom, "pre-commit")
    _put(custom, "pre-commit.othertool-backup")
    result = GitHooks(str(repo)).status()
    assert result["others"] == ["pre-commit"] and result["backups"] == ["pre-commit.othertool-backup"]


def test_a_hooks_directory_that_is_not_there_shows_nothing(repo):  # noqa: F811
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", "no-such-dir"], check=True, timeout=60)
    assert GitHooks(str(repo)).status() == {"success": True, "installed": [],
                                            "message": "no hooks of this tool are installed"}


def test_a_name_with_a_line_feed_stays_on_its_line(repo, capsys, monkeypatch):  # noqa: F811
    if os.name == "nt":
        pytest.skip("a line feed in a file name is POSIX")
    _put(_dir(repo), "pre-push\nhook not of this tool: forged")
    result = GitHooks(str(repo)).status()
    assert result["others"] == ["pre-push\nhook not of this tool: forged"]  # the name itself
    assert _status_out(repo, capsys, monkeypatch) == (
        0, "no hooks of this tool are installed\nhook not of this tool: pre-push\\nhook not of this tool: forged\n")


@not_root
def test_an_unreadable_pre_commit_keeps_its_line_only_another_is_named(repo):  # noqa: F811
    paths = [_put(_dir(repo), "pre-commit"), _put(_dir(repo), "commit-msg")]
    try:
        for path in paths:
            path.chmod(0o000)
        result = GitHooks(str(repo)).status()
    finally:
        for path in paths:
            path.chmod(0o755)
    assert result["unreadable"] == ["pre-commit"] and result["others"] == ["commit-msg"]
    assert result["message"].splitlines() == [
        "no hooks of this tool are installed", f"unreadable: pre-commit ({DENIED})", "hook not of this tool: commit-msg"]


@not_root
def test_a_hooks_directory_that_cannot_be_listed_says_so(repo):  # noqa: F811
    GitHooks(str(repo)).install()
    _put(_dir(repo), "pre-push")
    hooks = _dir(repo)
    hooks.chmod(0o300)  # searched (each name looked up) but not listed
    try:
        try:
            os.listdir(hooks)
        except PermissionError:
            pass
        else:
            pytest.skip("a directory without the read permission can still be listed here")
        result = GitHooks(str(repo)).status()
    finally:
        hooks.chmod(0o755)
    reason = f"the directory .git/hooks cannot be listed ({DENIED})"
    assert result == {"success": True, "installed": ["pre-commit", "post-commit"], "not_listed": reason,
                      "message": f"installed hooks: pre-commit, post-commit\n{reason}"}


def test_install_and_uninstall_do_not_change(repo):  # noqa: F811
    _put(_dir(repo), "pre-push")
    _put(_dir(repo), "pre-push.othertool-backup")
    hooks = GitHooks(str(repo))
    installed = hooks.install()
    assert installed["message"] == "installed hooks: pre-commit, post-commit"
    assert set(installed) == {"success", "message", "installed", "backed_up", "hooks_dir"}
    removed = hooks.uninstall()
    assert removed == {"success": True, "message": "uninstalled hooks: pre-commit, post-commit",
                       "removed": ["pre-commit", "post-commit"], "restored": []}


def test_only_a_name_ending_in_sample_is_left_out(repo):  # noqa: F811
    for name in ("sample-hook", "pre-commit.sample.old", "pre-push-sample-x", "pre-push.sample"):
        _put(_dir(repo), name)
    assert GitHooks(str(repo)).status()["others"] == ["pre-commit.sample.old", "pre-push-sample-x", "sample-hook"]


def test_the_order_is_by_code_point(repo):  # noqa: F811
    for name in ("commit-msg", "Pre-push", "b-backup", "A-backup"):
        _put(_dir(repo), name)
    result = GitHooks(str(repo)).status()
    assert result["others"] == ["Pre-push", "commit-msg"]       # an upper-case letter before every lower-case one
    assert result["backups"] == ["A-backup", "b-backup"]


def test_every_entry_is_named_no_cap(repo):  # noqa: F811
    names = [f"hook-{number:03d}" for number in range(150)]
    for name in names:
        _put(_dir(repo), name)
    _put(_dir(repo), "many-backup")
    result = GitHooks(str(repo)).status()
    assert result["others"] == names
    assert result["message"].splitlines() == (["no hooks of this tool are installed"]
                                              + [f"hook not of this tool: {name}" for name in names]
                                              + ["backup file: many-backup"])


@needs_posix
def test_an_entry_whose_full_path_is_too_long_is_named(repo, tmp_path):  # noqa: F811
    """A hook whose full path is longer than the system takes, while its name fits: it cannot be classified, so it
    counts as a file and is named (saying nothing would read as "not there")"""
    limit = os.pathconf("/", "PC_PATH_MAX")
    hooks = tmp_path / "h"
    while len(str(hooks)) < limit - 120:
        hooks = hooks / ("d" * min(100, limit - 120 - len(str(hooks))))
    hooks.mkdir(parents=True)
    name = "pre-push-" + "x" * 200
    directory = os.open(hooks, os.O_RDONLY)
    try:
        os.close(os.open(name, os.O_CREAT | os.O_WRONLY, 0o644, dir_fd=directory))
        assert len(str(hooks / name)) > limit
        _put(hooks, "short-hook")
        subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(hooks)], check=True, timeout=60)
        result = GitHooks(str(repo)).status()
    finally:
        os.unlink(name, dir_fd=directory)
        os.close(directory)
    assert result["others"] == [name, "short-hook"]


@pytest.mark.parametrize("way", ["raises", "cannot tell", "gone"])
def test_an_entry_that_cannot_be_classified_is_named(repo, monkeypatch, way):  # noqa: F811
    from headrace import hooks_others
    from headrace.unsearchable import ABSENT, CANNOT_TELL
    _put(_dir(repo), "pre-push")

    def classified(path, base=None):
        if way == "raises":
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
        return (CANNOT_TELL if way == "cannot tell" else ABSENT), False
    monkeypatch.setattr(hooks_others, "directory_presence", classified)
    assert GitHooks(str(repo)).status()["others"] == ["pre-push"]
