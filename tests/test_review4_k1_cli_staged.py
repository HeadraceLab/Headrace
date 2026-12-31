"""Round 4, K1: pre-commit --staged and the installed pre-commit hook check the staged content that is about to be committed (FA-1);
a file deleted from the working tree after staging is checked by its staged content (FC-26), and type changes (a symbolic link replaced by a file) are checked (FC-50)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli, cli_commands
from headrace.hooks import GitHooks

SRC = Path(__file__).resolve().parent.parent / "src"
BAD = "def BadName(:\n"
GOOD = "def good_name():\n    return 1\n"
needs_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="requires symbolic links")
needs_shebang = pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang to run hooks")


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    """Isolate git's global and system config (so the user's core.hooksPath, signing and similar settings do not affect the tests)"""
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
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    git(root, "init", "-q")
    return root


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=check)


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


def write(path: Path, text, binary=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")


# ---------- FA-1: --staged checks the staged content ----------

def test_staged_bad_content_is_blocked_even_if_worktree_is_fixed(repo, monkeypatch, capsys):
    write(repo / "src" / "m.py", BAD)
    git(repo, "add", "-A")
    write(repo / "src" / "m.py", GOOD)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "src/m.py" in out


def test_staged_clean_content_passes_even_if_worktree_is_broken(repo, monkeypatch, capsys):
    write(repo / "src" / "m.py", GOOD)
    git(repo, "add", "-A")
    write(repo / "src" / "m.py", BAD)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0, out


def test_without_staged_the_worktree_is_checked(repo, monkeypatch, capsys):
    write(repo / "src" / "m.py", GOOD)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    write(repo / "src" / "m.py", BAD)
    code, out = run(["pre-commit"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "src/m.py" in out


def test_staged_check_from_a_subdirectory(repo, monkeypatch, capsys):
    write(repo / "src" / "m.py", BAD)
    git(repo, "add", "-A")
    write(repo / "src" / "m.py", GOOD)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo / "src")
    assert code == 1, out


# CJK fixture: a non-ASCII path with a space, which git quotes in its output
@pytest.mark.parametrize("name", ["src/中文 名.py", "src/0:odd.py", "src/a b/c.py"])
def test_staged_content_of_unusual_paths(repo, monkeypatch, capsys, name):
    write(repo / name, BAD)
    git(repo, "add", "-A")
    write(repo / name, GOOD)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out


def test_staged_content_of_many_files(repo, monkeypatch, capsys):
    for i in range(30):
        write(repo / "src" / f"m{i}.py", f"def f{i}():\n    return {i}\n")
    write(repo / "src" / "z_bad.py", BAD)
    git(repo, "add", "-A")
    write(repo / "src" / "z_bad.py", GOOD)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1 and "src/z_bad.py" in out, out
    assert "❌ check did not pass" in out
    assert "src/m3.py" not in out.split("❌ check did not pass")[-1]


# ---------- Staged content gets the same verdict as check_file ----------

CONTENTS = {
    "utf8": ("a.py", GOOD.encode("utf-8")),
    "syntax": ("b.py", BAD.encode("utf-8")),
    "latin1_cookie": ("c.py", "# -*- coding: latin-1 -*-\ns = 'caf\xe9'\n".encode("latin-1")),
    "bad_utf8": ("d.py", b"s = '\xff\xfe'\n"),
    "bom": ("e.py", b"\xef\xbb\xbf" + GOOD.encode("utf-8")),
    "utf16_cookie": ("f.py", b"# coding: utf-16\nx = 1\n"),
    "js": ("g.js", b"function ok() { return 1 }\n"),
    "bad_names": ("h.py", "".join(f"def do{c}():\n    return 1\n\n" for c in "ABCDEF").encode("utf-8")),
}


@pytest.mark.parametrize("key", sorted(CONTENTS))
def test_staged_decision_matches_check_file(repo, monkeypatch, capsys, key):
    name, data = CONTENTS[key]
    write(repo / "src" / name, data, binary=True)
    git(repo, "add", "-A")
    expected = Headrace(str(repo)).check_file("src/" + name)
    write(repo / "src" / name, GOOD if name.endswith(".py") else "function x() {}\n")  # different content in the working tree
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == (0 if expected.go_ahead else 1), (key, out, expected)
    staged = cli_commands.check_staged_content(Headrace(str(repo)), "src/" + name, data)
    assert staged.go_ahead == expected.go_ahead
    assert sorted(v.type for v in staged.violations) == sorted(v.type for v in expected.violations)
    assert staged.risk_score == expected.risk_score


# ---------- FC-26: deleted from the working tree after staging ----------

def test_staged_clean_file_deleted_from_worktree_passes(repo, monkeypatch, capsys):
    write(repo / "ok.py", GOOD)
    git(repo, "add", "ok.py")
    (repo / "ok.py").unlink()
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0, out
    assert "does not exist" not in out


def test_staged_bad_file_deleted_from_worktree_is_still_blocked(repo, monkeypatch, capsys):
    write(repo / "bad.py", BAD)
    git(repo, "add", "bad.py")
    (repo / "bad.py").unlink()
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "bad.py" in out


# ---------- FC-50: type change (a symbolic link replaced by a file) ----------

@needs_symlinks
def test_symlink_replaced_by_broken_file_is_checked(repo, monkeypatch, capsys):
    write(repo / "target.py", GOOD)
    os.symlink("target.py", repo / "bad.py")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    (repo / "bad.py").unlink()
    write(repo / "bad.py", BAD)
    git(repo, "add", "bad.py")
    assert b"T\0bad.py" in git(repo, "diff", "--cached", "--raw", "-z").stdout
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "bad.py" in out


@needs_symlinks
def test_staged_symlink_is_not_checked_as_code(repo, monkeypatch, capsys):
    # The link target text itself is not valid Python: checking the link as source code would fail
    os.symlink("not valid python(", repo / "link.py")
    git(repo, "add", "-A")
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0, out


@needs_symlinks
@pytest.mark.parametrize("link_target", ["notes.txt", "missing.txt"])
def test_worktree_symlink_does_not_change_the_staged_path(repo, monkeypatch, capsys, link_target):
    """A broken a.py is staged, then a.py in the working tree is replaced by a link to a text file: the staged a.py is still what gets checked"""
    write(repo / "a.py", BAD)
    git(repo, "add", "a.py")
    (repo / "a.py").unlink()
    write(repo / "notes.txt", "hello\n")
    os.symlink(link_target, repo / "a.py")
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "a.py" in out and "cannot parse" in out


@needs_symlinks
def test_worktree_directory_symlink_does_not_change_the_staged_path(repo, monkeypatch, capsys, tmp_path):
    write(repo / "pkg" / "a.py", BAD)
    git(repo, "add", "-A")
    os.rename(repo / "pkg", tmp_path / "moved_pkg")
    os.symlink(tmp_path / "moved_pkg", repo / "pkg")
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "pkg/a.py" in out and "cannot parse" in out


def test_unreadable_staged_content_blocks(repo, monkeypatch, capsys):
    """When the staged content cannot be read (git error), the check fails and the message names the file"""
    write(repo / "a.py", GOOD)
    git(repo, "add", "-A")
    monkeypatch.setattr(cli_commands, "_read_staged_blobs", lambda root, paths: {})
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "a.py" in out


# ---------- The installed hook and the CLI share one implementation ----------

def _commit(repo, git_env):
    env = os.environ.copy()
    env.update(git_env)
    env["PYTHONPATH"] = str(SRC)
    return subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"],
                          capture_output=True, text=True, env=env)


@needs_shebang
def test_installed_hook_checks_staged_content(repo, git_env):
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    write(repo / "src" / "m.py", GOOD)
    git(repo, "add", "-A")
    write(repo / "src" / "m.py", BAD)  # clean in the index, broken in the working tree: pass
    result = _commit(repo, git_env)
    assert result.returncode == 0, result.stdout + result.stderr

    write(repo / "src" / "n.py", BAD)
    git(repo, "add", "src/n.py")
    write(repo / "src" / "n.py", GOOD)  # broken in the index, fine in the working tree: block
    result = _commit(repo, git_env)
    assert result.returncode != 0
    assert "src/n.py" in result.stdout + result.stderr


def _commit_args(repo, git_env, *args):
    env = os.environ.copy()
    env.update(git_env)
    env["PYTHONPATH"] = str(SRC)
    return subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x", *args],
                          capture_output=True, text=True, env=env)


@needs_shebang
def test_installed_hook_checks_what_commit_all_will_commit(repo, git_env):
    """git commit -a commits the working-tree content (git hands it to the hook through a temporary index), and that is what the hook checks"""
    write(repo / "src" / "m.py", GOOD)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    write(repo / "src" / "m.py", BAD)
    result = _commit_args(repo, git_env, "-a")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "src/m.py" in result.stdout + result.stderr


@needs_shebang
def test_installed_hook_checks_a_partial_commit(repo, git_env):
    """git commit <path> commits only that path's working-tree content: another staged broken file is not part of this commit and must not block it"""
    write(repo / "src" / "m.py", GOOD)
    write(repo / "src" / "other.py", GOOD)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    write(repo / "src" / "other.py", BAD)
    git(repo, "add", "src/other.py")
    write(repo / "src" / "m.py", "def still_good():\n    return 2\n")
    result = _commit_args(repo, git_env, "--", "src/m.py")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("staged", [True, False], ids=["staged", "worktree"])
def test_diff_relative_config_does_not_hide_files_outside_the_current_directory(repo, monkeypatch, capsys, staged):
    """With diff.relative set by the user, running from a subdirectory still checks the changes of the whole repository (git outputs paths relative to the repository root)"""
    git(repo, "config", "diff.relative", "true")
    write(repo / "src" / "ok.py", GOOD)
    write(repo / "other" / "bad.py", GOOD)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    write(repo / "other" / "bad.py", BAD)
    if staged:
        git(repo, "add", "-A")
    code, out = run(["pre-commit"] + (["--staged"] if staged else []), monkeypatch, capsys, repo / "src")
    assert code == 1, out
    assert "other/bad.py" in out
