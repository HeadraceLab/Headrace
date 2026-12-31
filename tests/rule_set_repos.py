"""Git repositories under a test's temporary directory for the tests of the rule sets a change is judged by (design K1,
part two): a layered Python project whose rules forbid `views -> repos`, the edits that loosen or tighten them, and the
commands run on it in process with their exit code and their two outputs."""
import contextlib
import io
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, Tuple

STRICT = """layers:
  - name: views
    pattern: "app/views/**"
    forbidden_dependencies: [repos]
  - name: repos
    pattern: "app/repos/**"
test_presence:
  enabled: false
"""
# The same rules without the line that forbids views -> repos: the loosening
LOOSE = STRICT.replace("    forbidden_dependencies: [repos]\n", "")
PAGE = "from app.repos import store\n\n\ndef page():\n    return store\n"
CLEAN_PAGE = "def page():\n    return 1\n"
FORBIDDEN = "dependency from the 'views' layer on the 'repos' layer is forbidden"
RULES = ".headrace/rules.yaml"
PAGE_PATH = "app/views/page.py"
# A project whose page does not import the repository yet, under the strict rules
PROJECT = {"pyproject.toml": "", RULES: STRICT, "app/__init__.py": "", "app/views/__init__.py": "",
           "app/repos/__init__.py": "", PAGE_PATH: CLEAN_PAGE, "app/repos/store.py": "def get():\n    return 1\n"}
_IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
             "GIT_COMMITTER_EMAIL": "t@example.invalid"}


# The whole of git's configuration in these repositories. git packs a repository by itself, in the background after a
# commit has returned, once it finds enough loose objects (git 2.54: two whose ids begin with 17), and a test that
# compares what lies under .git before and after something then sees it change. gc.auto is for a git that does not know
# the first
GIT_CONFIGURATION = "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout.decode()


def write(root: Path, files: Dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def repo_maker(tmp_path, monkeypatch):
    """The fixture make_repo of the tests that use this module: make(files=PROJECT, commit=True): a git repository of the files under the test's temporary directory, committed
    unless commit is false; git reads no configuration of the user's or of the system, and its own maintenance is off
    (GIT_CONFIGURATION), for every repository the test makes"""
    config = tmp_path / "tests.gitconfig"
    config.write_text(GIT_CONFIGURATION, encoding="utf-8")
    for key, value in dict(_IDENTITY, GIT_CONFIG_GLOBAL=str(config), GIT_CONFIG_NOSYSTEM="1").items():
        monkeypatch.setenv(key, value)
    for name in ("HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_PROJECT"):
        monkeypatch.delenv(name, raising=False)

    def make(files=None, commit: bool = True, name: str = "repo") -> Path:
        root = tmp_path / name
        write(root, PROJECT if files is None else files)
        git(tmp_path, "init", "-q", str(root))
        if commit:
            git(root, "add", "-A")
            git(root, "commit", "-qm", "first")
        return root.resolve()
    return make


def run(repo: Path, *argv: str) -> Tuple[int, str, str]:
    """(exit code, standard output, standard error) of `headrace <argv>` run in repo"""
    from headrace import cli
    out, err = io.StringIO(), io.StringIO()
    saved_argv, saved_cwd = sys.argv, os.getcwd()
    sys.argv = ["headrace", *argv]
    os.chdir(repo)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main()
            except SystemExit as e:
                code = e.code
    finally:
        sys.argv = saved_argv
        os.chdir(saved_cwd)
    return code, out.getvalue(), err.getvalue()


def lines_with(text: str, words: str) -> list:
    return [line.strip() for line in text.splitlines() if words in line]
