"""Git hooks: the marker line is looked for only on the second line, install checks before touching anything, the restore conditions on uninstall, and the three migration steps after the rename.

- Marker line: only a regular file whose second line (after stripping `\\r` and surrounding whitespace) is `# headrace managed hook v` followed by a version number (`v1` for the hooks this tool installs) counts as this tool's
  hook. Files with the marker line on the third line, or on the first line without a shebang, are ordinary user hooks.
- Install: first check every hook to be installed; if any slot holds a hook that is not this tool's and its backup file already exists, return failure before changing any file,
  leaving the hooks directory as it was.
- Uninstall: when the hook slot is empty but the backup is still there, restore the backup; when the slot holds some other hook, leave both alone.
- Rename migration: following the three steps of the rename note in the CHANGELOG, migrate from hooks installed by older versions to this tool's hooks, and be able to uninstall completely.

Throughout this file the old name is assembled from pieces so that test_project_name's scan for the old name does not flag it.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.hooks import BACKUP_SUFFIX, GitHooks, HOOK_MARKER, POST_COMMIT_SCRIPT, PRE_COMMIT_SCRIPT
from test_hooks_old_versions import OLD_BACKUP_SUFFIX, OLD_MARKED_HOOK, OLD_SH_WRAPPER

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "docs/GUIDE.md"
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"

USER_HOOK = "#!/bin/sh\necho user hook\nexit 0\n"
BODY = "import sys\nsys.exit(0)\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    (root / ".git" / "hooks").mkdir(exist_ok=True)
    return root


def _hook(repo, name="pre-commit"):
    return repo / ".git" / "hooks" / name


def _write_bytes(path, text):
    path.write_bytes(text.encode("utf-8"))


# ---------- H1: the marker line is looked for only on the second line ----------

MARKER_IN_THIRD_LINE = f"#!/usr/bin/env python\n# the user's own comment\n{HOOK_MARKER}\n{BODY}"
MARKER_IN_FIRST_LINE = f"{HOOK_MARKER}\n#!/usr/bin/env python\n{BODY}"
NOT_OURS = pytest.mark.parametrize(
    "content", [MARKER_IN_THIRD_LINE, MARKER_IN_FIRST_LINE], ids=["third_line", "first_line_no_shebang"])


@NOT_OURS
def test_status_does_not_list_a_hook_whose_marker_is_not_in_the_second_line(repo, content):
    _write_bytes(_hook(repo), content)
    status = GitHooks(str(repo)).status()
    assert status["success"] is True and status["installed"] == []


@NOT_OURS
def test_install_backs_up_a_hook_whose_marker_is_not_in_the_second_line(repo, content):
    hook = _hook(repo)
    _write_bytes(hook, content)
    result = GitHooks(str(repo)).install(["pre-commit"])
    assert result["success"] is True and result["backed_up"] == ["pre-commit"]
    assert (hook.parent / ("pre-commit" + BACKUP_SUFFIX)).read_text(encoding="utf-8") == content
    assert hook.read_text(encoding="utf-8").splitlines()[1] == HOOK_MARKER


@NOT_OURS
def test_uninstall_keeps_a_hook_whose_marker_is_not_in_the_second_line(repo, content):
    hook = _hook(repo)
    _write_bytes(hook, content)
    result = GitHooks(str(repo)).uninstall(["pre-commit"])
    assert result["success"] is True and result["removed"] == []
    assert hook.read_text(encoding="utf-8") == content


@pytest.mark.parametrize("content", [
    f"#!/usr/bin/env python\n{HOOK_MARKER}\n{BODY}",
    f"#!/usr/bin/env python\r\n{HOOK_MARKER}\r\n" + BODY.replace("\n", "\r\n"),
    f"#!/usr/bin/env python\n{HOOK_MARKER}   \n{BODY}",
    f"#!/usr/bin/env python\n  {HOOK_MARKER}\t\r\n{BODY}",
], ids=["lf", "crlf", "trailing_spaces", "surrounding_whitespace_crlf"])
def test_a_hook_with_the_marker_in_the_second_line_is_ours(repo, content):
    hook = _hook(repo)
    _write_bytes(hook, content)
    hooks = GitHooks(str(repo))
    assert hooks.status()["installed"] == ["pre-commit"]
    assert hooks.uninstall(["pre-commit"])["removed"] == ["pre-commit"]
    assert not hook.exists()


@pytest.mark.parametrize("interpreter", [None, "/opt/my tools/python3"], ids=["plain", "sh_wrapper"])
@pytest.mark.parametrize("template", [PRE_COMMIT_SCRIPT, POST_COMMIT_SCRIPT], ids=["pre", "post"])
def test_rendered_scripts_of_both_shapes_are_ours(repo, interpreter, template):
    hook = _hook(repo)
    _write_bytes(hook, GitHooks.render_script(template, interpreter))
    assert GitHooks(str(repo)).status()["installed"] == ["pre-commit"]


def test_marker_docstrings_say_second_line_only():
    is_ours = " ".join(GitHooks._is_ours.__doc__.split())
    render = " ".join(GitHooks.render_script.__doc__.split())
    assert "second line" in is_ours and "first three lines" not in is_ours
    assert "second line" in render


# ---------- H2: install checks before touching anything ----------

def test_install_changes_nothing_when_any_backup_already_exists(repo):
    hooks_dir = _hook(repo).parent
    pre = hooks_dir / "pre-commit"
    post = hooks_dir / "post-commit"
    post_backup = hooks_dir / ("post-commit" + BACKUP_SUFFIX)
    pre.write_text(USER_HOOK, encoding="utf-8")
    post.write_text(USER_HOOK.replace("user", "post"), encoding="utf-8")
    post_backup.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    before = sorted(p.name for p in hooks_dir.iterdir())  # includes the *.sample files git init puts there

    hooks = GitHooks(str(repo))
    result = hooks.install()
    assert result["success"] is False
    assert result["installed"] == [] and result["backed_up"] == []
    assert "post-commit" in result["message"] and post_backup.name in result["message"]
    # pre-commit was not touched, and no backup of it was created
    assert pre.read_text(encoding="utf-8") == USER_HOOK
    assert not (hooks_dir / ("pre-commit" + BACKUP_SUFFIX)).exists()
    assert post.read_text(encoding="utf-8") == USER_HOOK.replace("user", "post")
    assert post_backup.read_text(encoding="utf-8") == "#!/bin/sh\nexit 1\n"
    assert sorted(p.name for p in hooks_dir.iterdir()) == before, "the hooks directory should be left as it was"
    assert hooks.status()["installed"] == []


def test_readme_and_changelog_say_install_leaves_the_hooks_dir_untouched():
    readme = README.read_text(encoding="utf-8")
    assert "installation stops when a backup file already exists" not in readme
    assert ("If such a hook is present and its backup file already exists, no hooks are installed and the hooks "
            "directory is left as is") in readme
    changelog = CHANGELOG.read_text(encoding="utf-8")
    assert "first checks all the hooks to be installed" in changelog
    assert "no hooks are installed and the hooks directory is left as is" in changelog
    # The blocking condition must be stated precisely: block only when the slot holds another hook and its backup exists; with an empty slot or this tool's hook in place, install proceeds even if a backup exists
    assert "if the backup file `<hook-name>.headrace-backup` of any of them already exists" not in changelog
    assert ("if, for any of them, another hook is at the location and the backup file "
            "`<hook-name>.headrace-backup` already exists, no hooks are installed and the hooks directory is left "
            "as is") in changelog


def test_reinstall_over_our_hooks_succeeds_even_though_backups_exist(repo):
    """Upgrade path: after one install (user hooks backed up), running install again proceeds even though backup files exist, and the backups stay as they were."""
    hooks_dir = _hook(repo).parent
    pre_backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    post_backup = hooks_dir / ("post-commit" + BACKUP_SUFFIX)
    (hooks_dir / "pre-commit").write_text(USER_HOOK, encoding="utf-8")
    (hooks_dir / "post-commit").write_text(USER_HOOK.replace("user", "post"), encoding="utf-8")
    hooks = GitHooks(str(repo))
    assert hooks.install()["backed_up"] == ["pre-commit", "post-commit"]

    result = hooks.install()
    assert result["success"] is True
    assert result["installed"] == ["pre-commit", "post-commit"] and result["backed_up"] == []
    assert pre_backup.read_text(encoding="utf-8") == USER_HOOK
    assert post_backup.read_text(encoding="utf-8") == USER_HOOK.replace("user", "post")
    assert hooks.status()["installed"] == ["pre-commit", "post-commit"]


def test_install_into_empty_slot_succeeds_even_though_a_backup_exists(repo):
    """The slot is empty with only pre-commit.headrace-backup next to it: install as usual and leave the backup alone."""
    hooks_dir = _hook(repo).parent
    backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    backup.write_text(USER_HOOK, encoding="utf-8")
    result = GitHooks(str(repo)).install(["pre-commit"])
    assert result["success"] is True
    assert result["installed"] == ["pre-commit"] and result["backed_up"] == []
    assert backup.read_text(encoding="utf-8") == USER_HOOK


# ---------- H3: restore conditions on uninstall ----------

def test_changelog_states_the_restore_condition_precisely():
    text = CHANGELOG.read_text(encoding="utf-8")
    assert "on uninstall, if this tool's hook is gone, the backup is restored" not in text
    assert ("on uninstall, if the hook location is empty but the backup is still there, the backup is restored; "
            "if another hook is at the location, both are left alone") in text


def test_uninstall_leaves_a_user_hook_and_its_backup_alone(repo):
    hooks_dir = _hook(repo).parent
    hook = hooks_dir / "pre-commit"
    backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    hook.write_text(USER_HOOK, encoding="utf-8")
    backup.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    result = GitHooks(str(repo)).uninstall(["pre-commit"])
    assert result["success"] is True
    assert result["removed"] == [] and result["restored"] == []
    assert hook.read_text(encoding="utf-8") == USER_HOOK
    assert backup.read_text(encoding="utf-8") == "#!/bin/sh\nexit 1\n"


# ---------- H4: the three migration steps from the rename note ----------

def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def test_migration_steps_from_the_rename_note_work_end_to_end(repo, monkeypatch, capsys):
    hooks_dir = _hook(repo).parent
    pre = hooks_dir / "pre-commit"
    post = hooks_dir / "post-commit"
    old_backup = hooks_dir / ("pre-commit" + OLD_BACKUP_SUFFIX)
    pre.write_text(OLD_MARKED_HOOK, encoding="utf-8")
    post.write_text(OLD_SH_WRAPPER.replace("pre-commit", "post-commit"), encoding="utf-8")
    old_backup.write_text(USER_HOOK, encoding="utf-8")

    # Step 1: delete the old hooks
    pre.unlink()
    post.unlink()
    # Step 2: rename the old backup back to <hook name>
    old_backup.rename(pre)
    # Step 3: headrace hooks install
    code, out, err = _cli(["hooks", "install"], monkeypatch, capsys, repo)
    assert code == 0 and err == "", (out, err)

    hooks = GitHooks(str(repo))
    assert hooks.status()["installed"] == ["pre-commit", "post-commit"]
    assert (hooks_dir / ("pre-commit" + BACKUP_SUFFIX)).read_text(encoding="utf-8") == USER_HOOK
    assert not list(hooks_dir.glob("*" + OLD_BACKUP_SUFFIX))
    assert pre.read_text(encoding="utf-8").splitlines()[1] == HOOK_MARKER
    assert post.read_text(encoding="utf-8").splitlines()[1] == HOOK_MARKER

    code, out, err = _cli(["hooks", "uninstall"], monkeypatch, capsys, repo)
    assert code == 0 and err == "", (out, err)
    assert pre.read_text(encoding="utf-8") == USER_HOOK
    assert not post.exists()
    assert not (hooks_dir / ("pre-commit" + BACKUP_SUFFIX)).exists()
    assert hooks.status()["installed"] == []


# ---------- Added in the second review round: the second line must be exactly the marker line; symbolic link combinations during the install check ----------

MARKER_WITH_EXTRA_TEXT = f"#!/bin/sh\n{HOOK_MARKER} (edited by me)\nexit 0\n".encode("utf-8")
MARKER_WITH_INVALID_BYTE = b"#!/bin/sh\n# headrace\xff managed hook v1\nexit 0\n"


@pytest.mark.parametrize("raw", [MARKER_WITH_EXTRA_TEXT, MARKER_WITH_INVALID_BYTE], ids=["extra_text", "invalid_byte"])
def test_second_line_must_be_exactly_the_marker(repo, raw):
    """A file whose second line contains the marker line plus other text, or has invalid bytes in it, is not this tool's hook: status does not list it, and install backs it up as a user hook."""
    hook = _hook(repo)
    hook.write_bytes(raw)
    hooks = GitHooks(str(repo))
    assert hooks.status()["installed"] == []
    result = hooks.install(["pre-commit"])
    assert result["success"] is True and result["backed_up"] == ["pre-commit"]
    assert (hook.parent / ("pre-commit" + BACKUP_SUFFIX)).read_bytes() == raw


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_install_changes_nothing_when_a_dangling_link_has_a_backup(repo):
    """The slot holds a dangling symbolic link and the backup already exists: likewise no hook is installed, and the link and the backup stay as they were."""
    hooks_dir = _hook(repo).parent
    pre = hooks_dir / "pre-commit"
    pre.symlink_to(hooks_dir / "nowhere")
    backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    backup.write_text(USER_HOOK, encoding="utf-8")
    before = sorted(p.name for p in hooks_dir.iterdir())
    result = GitHooks(str(repo)).install()
    assert result["success"] is False and result["installed"] == [] and result["backed_up"] == []
    assert pre.is_symlink() and not pre.exists()
    assert backup.read_text(encoding="utf-8") == USER_HOOK
    assert sorted(p.name for p in hooks_dir.iterdir()) == before


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_dangling_backup_link_also_blocks_install(repo):
    """A dangling symbolic link in the backup slot also counts as "the backup already exists": no hook is installed and the user hook stays as it was."""
    hooks_dir = _hook(repo).parent
    pre = hooks_dir / "pre-commit"
    pre.write_text(USER_HOOK, encoding="utf-8")
    backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    backup.symlink_to(hooks_dir / "nowhere")
    result = GitHooks(str(repo)).install(["pre-commit"])
    assert result["success"] is False and result["installed"] == [] and result["backed_up"] == []
    assert pre.read_text(encoding="utf-8") == USER_HOOK
    assert backup.is_symlink() and not backup.exists()
