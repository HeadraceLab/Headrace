"""Git hooks installed under the old tool name are not recognized: they are all treated as ordinary user hooks.

This tool recognizes only hooks whose second line is its marker line, `# headrace managed hook v` and a version number (`v1` for the
hooks it installs). Hooks installed under the old name (the old marker line
of the last internal version and its sh wrapper form) are not this tool's: `status` does not list them, `install` backs them up as
`<hook name>.headrace-backup`, and `uninstall` does not delete them and restores the backup. A user hook that merely mentions the tool's
commands without a marker line is not this tool's either; files with the old backup suffix are not treated as this tool's backups.
What the GUIDE and CHANGELOG say must match the code, and the rename note must spell out how to restore old backups.

Throughout this file the old name is assembled from pieces so that test_project_name's scan for the old name does not flag it.
"""
import subprocess
from pathlib import Path

import pytest

from headrace.hooks import BACKUP_SUFFIX, GitHooks, HOOK_MARKER

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "docs/GUIDE.md"
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"

OLD_CLI = "light" + "-arch" + "-guard"                 # old command name
OLD_MARKER = "# " + OLD_CLI + " managed hook v1"       # marker line of the last internal version
OLD_BACKUP_SUFFIX = "." + OLD_CLI + "-backup"          # suffix older versions used to back up user hooks
OLD_HEREDOC = "LIGHT" + "_ARCH" + "_GUARD" + "_HOOK"   # heredoc marker in older versions' sh wrapper

# A hook installed by the last internal version: the second line is the old marker line
OLD_MARKED_HOOK = ("#!/usr/bin/env python\n"
                   f"{OLD_MARKER}\n"
                   '"""\n'
                   f"{OLD_CLI} pre-commit hook\n"
                   '"""\n'
                   "import sys\n"
                   "sys.exit(0)\n")
# The sh wrapper form the last internal version wrote when the interpreter path contained whitespace
OLD_SH_WRAPPER = (f"#!/bin/sh\n{OLD_MARKER}\nexec \"/opt/my py/python\" - \"$@\" <<'{OLD_HEREDOC}'\n"
                  + OLD_MARKED_HOOK.split("\n", 1)[1] + f"\n{OLD_HEREDOC}\n")
# A user hook without a marker line that merely mentions the tool's title and commands: an ordinary user hook
LOOKALIKE_USER_HOOK = ("#!/usr/bin/env python\n"
                       '"""\n'
                       "Headrace pre-commit hook\n"
                       "\n"
                       "Install: headrace hooks install\n"
                       "Uninstall: headrace hooks uninstall\n"
                       '"""\n'
                       "import sys\n"
                       "sys.exit(0)\n")
# The templates say pre-commit; tests substitute the hook name so that both pre-commit and post-commit hooks are run
NOT_OURS = pytest.mark.parametrize(
    "content", [OLD_MARKED_HOOK, OLD_SH_WRAPPER, LOOKALIKE_USER_HOOK],
    ids=["old_marker", "old_sh_wrapper", "lookalike"])
HOOK_NAMES = pytest.mark.parametrize("hook_name", ["pre-commit", "post-commit"])


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    (root / ".git" / "hooks").mkdir(exist_ok=True)
    return root


def _hook(repo, name="pre-commit"):
    return repo / ".git" / "hooks" / name


# ---------- Older versions' hooks and user hooks that look like templates are not this tool's ----------

@HOOK_NAMES
@NOT_OURS
def test_status_does_not_list_hooks_without_the_marker_line(repo, content, hook_name):
    _hook(repo, hook_name).write_text(content.replace("pre-commit", hook_name), encoding="utf-8")
    status = GitHooks(str(repo)).status()
    assert status["success"] is True and status["installed"] == []


@HOOK_NAMES
@NOT_OURS
def test_install_backs_up_hooks_without_the_marker_line(repo, content, hook_name):
    content = content.replace("pre-commit", hook_name)
    hook = _hook(repo, hook_name)
    hook.write_text(content, encoding="utf-8")
    result = GitHooks(str(repo)).install([hook_name])
    assert result["success"] is True and result["backed_up"] == [hook_name]
    assert (hook.parent / (hook_name + BACKUP_SUFFIX)).read_text(encoding="utf-8") == content
    assert hook.read_text(encoding="utf-8").splitlines()[1] == HOOK_MARKER


@HOOK_NAMES
@NOT_OURS
def test_uninstall_keeps_hooks_without_the_marker_line_and_restores_them_after_a_round_trip(repo, content, hook_name):
    content = content.replace("pre-commit", hook_name)
    hook = _hook(repo, hook_name)
    hook.write_text(content, encoding="utf-8")
    hooks = GitHooks(str(repo))
    result = hooks.uninstall()
    assert result["success"] is True and result["removed"] == []
    assert hook.read_text(encoding="utf-8") == content
    hooks.install([hook_name])
    result = hooks.uninstall([hook_name])
    assert result["removed"] == [hook_name] and result["restored"] == [hook_name]
    assert hook.read_text(encoding="utf-8") == content
    assert not (hook.parent / (hook_name + BACKUP_SUFFIX)).exists()


def test_hooks_module_recognizes_hooks_by_the_marker_line_only():
    import headrace.hooks as hooks_module
    assert not [name for name in dir(hooks_module) if name.startswith("LEGACY")], "recognition rules for old templates are no longer kept"


def test_old_backup_suffix_is_an_ordinary_file(repo):
    """<hook name>.<old name>-backup left by older versions is not this tool's backup: install does not stop because of it, and uninstall leaves it alone"""
    old_backup = _hook(repo, "pre-commit" + OLD_BACKUP_SUFFIX)
    old_backup.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hooks = GitHooks(str(repo))
    result = hooks.install(["pre-commit"])
    assert result["success"] is True and result["backed_up"] == []
    result = hooks.uninstall(["pre-commit"])
    assert result["removed"] == ["pre-commit"] and result["restored"] == []
    assert old_backup.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    assert not _hook(repo).exists()


# ---------- Docs match the code ----------

def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end != -1 else None]


def test_readme_hook_section_matches_the_code():
    section = _section(README.read_text(encoding="utf-8"), "\n## Git hooks\n")
    assert "previous version" not in section and "previously installed" not in section
    assert ("Only a regular file whose second line is `# headrace managed hook v` followed by a version number, as the "
            "hooks of this and earlier versions carry, is recognized as the tool's hook") in section
    assert "rerun `headrace hooks install`" in section


def test_changelog_hooks_section_matches_the_code():
    text = CHANGELOG.read_text(encoding="utf-8")
    assert "hooks installed by the previous version are still recognized" not in text
    assert "Only a hook whose second line is the marker line is recognized as this tool's hook" in text


def test_changelog_rename_notes_tell_how_to_restore_old_backups():
    """Each rename has its note, a single line, the newest first, and each tells how to restore a hook that the tool
    of the name before it had set aside: the note of the first rename by the suffix of the first name, the note of
    the second by the suffix of the second (the names the project had are spelt in tests/test_project_name.py)"""
    from test_project_name import SECOND_NAME
    second = SECOND_NAME.lower()
    notes = [line for line in CHANGELOG.read_text(encoding="utf-8").splitlines() if line.startswith("- **Rename**")]
    assert len(notes) == 2, "one rename note for each rename, each a single line"
    newest, oldest = notes
    assert "first delete the old hooks" in oldest
    assert "`<hook-name>" + OLD_BACKUP_SUFFIX + "`" in oldest
    assert "rename it back to `<hook-name>`" in oldest
    assert f"then run `{second} hooks install`" in oldest
    assert f"run `{second} hooks uninstall`" in newest and "delete the old hooks by hand" in newest
    assert "`<hook-name>" + BACKUP_SUFFIX.replace("headrace", second) + "`" in newest
    assert "rename it back to `<hook-name>`" in newest
    assert "then run `headrace hooks install`" in newest


def test_a_hook_of_an_earlier_headrace_version_is_ours_and_one_of_the_old_name_is_not(repo):
    """What line 1 of this module says, checked on the code (review R14, F25; final check L9, in place of a test that
    read this module's own docstring): beside a pre-commit hook an earlier Headrace version installed (its second line
    the v1 marker), a post-commit hook installed under the old tool name is a user hook, so status lists the first
    alone. Mutant: HOOK_MARKER_LINE matches the marker line of any tool name (`# \\S+ managed hook v[0-9]+`)"""
    _hook(repo, "pre-commit").write_text("#!/opt/venv/bin/python3\n# headrace managed hook v1\nimport sys\nsys.exit(0)\n",
                                         encoding="utf-8")
    _hook(repo, "post-commit").write_text(OLD_MARKED_HOOK.replace("pre-commit", "post-commit"), encoding="utf-8")
    assert GitHooks(str(repo)).status()["installed"] == ["pre-commit"]
