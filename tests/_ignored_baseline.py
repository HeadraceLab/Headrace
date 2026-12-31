"""What the tests of a baseline that git ignores share: git closed against the machine they run on, and a project with
a baseline in a real repository under the test's temporary directory."""
import os
import subprocess

import pytest

from headrace import cli
from headrace.sync import HEADRACE_GITIGNORE

# The .headrace/.gitignore a Headrace before the baseline's line wrote (sync.HEADRACE_GITIGNORE without that line)
OLDER_GITIGNORE = HEADRACE_GITIGNORE.replace("!baseline.json\n", "")
RULES = "naming:\n  functions: snake_case\n"
CODE = "def doThing():\n    return 1\n"
BASELINE = ".headrace/baseline.json"


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    """Git reads nothing of the machine: no GIT_ variable of the caller (a run started from a hook has GIT_DIR), no
    configuration of the system or the user, no excludes file of the user, which git reads from the home directory
    without any configuration ($XDG_CONFIG_HOME/git/ignore, ~/.config/git/ignore), and no repository around the
    test's directory (the ceiling)"""
    home = tmp_path / "closed-home"
    home.mkdir()
    empty = home / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key in [key for key in os.environ if key.startswith("GIT_")]:
        monkeypatch.delenv(key)
    for key, value in {"HOME": str(home), "USERPROFILE": str(home), "XDG_CONFIG_HOME": str(home),
                       "GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_CEILING_DIRECTORIES": str(tmp_path),
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    return home


def git(root, *args, check=True):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=check)


def make_project(root, monkeypatch, capsys, repository=True, gitignore=OLDER_GITIGNORE, baseline=True, file=BASELINE):
    """A project with one finding at root; a repository of its own unless told otherwise; gitignore: the text of its
    .headrace/.gitignore (None: no such file); file: where its baseline is"""
    (root / "src").mkdir(parents=True)
    (root / ".headrace").mkdir()
    rules = RULES + ("" if file == BASELINE else f'baseline:\n  file: "{file}"\n')
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "src" / "a.py").write_text(CODE, encoding="utf-8")
    if gitignore is not None:
        (root / ".headrace" / ".gitignore").write_text(gitignore, encoding="utf-8")
    if repository:
        git(root, "init", "-q")
    if baseline:
        assert printed(monkeypatch, capsys, root, "baseline", ".")[0] == 0
        assert (root / file).is_file()
    return root


def printed(monkeypatch, capsys, root, *arguments):
    """(the exit status, the lines on standard output) of the command run in root"""
    capsys.readouterr()
    monkeypatch.chdir(root)
    monkeypatch.setattr("sys.argv", ["headrace", *arguments])
    status = cli.main()
    return status, capsys.readouterr().out.splitlines()


def of_git(lines):
    """The lines that speak of git and the baseline"""
    return [line for line in lines if "ignored by git" in line or "git could not be asked" in line]


def says_no_repository(root):
    """Whether git, started in root, ends with its words for "no repository" """
    done = git(root, "rev-parse", "--show-toplevel", check=False)
    return done.returncode == 128 and b"not a git repository (or any" in done.stderr
