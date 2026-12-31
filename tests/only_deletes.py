"""Repositories in which a commit that only deletes files is made, for tests/test_commit_only_deletes.py (ledger row N-290): the
projects, the ways to delete, and the commit through the installed hook."""
import os
import subprocess
from pathlib import Path

import headrace

from cycle_commits import git, run
from old_side_unread import commit, put

NOTHING = (0, "no files to check\n")
# src/m.js hides the directory src/m from the import './m': without it the import leads to src/m/index.js, which imports src/a.js
MODULES = {"src/a.js": "import './m';\n", "src/m.js": "export const m = 1;\n", "src/m/index.js": "import '../a';\n",
           "src/other.js": "export const o = 1;\n"}
HIDES, CIRCLE = "src/m.js", ("src/a.js", "src/m/index.js", "src/a.js")
CLOSES = "this commit closes a circular dependency: "
INIT, NO_RULES = "the files of init", "no rules file"


def repository(tmp_path, files, rules=None, below=""):
    """A repository whose one commit holds files, with the text of a rules file or none, the project below its top or at it"""
    top = tmp_path / "repo"
    root = top / below
    root.mkdir(parents=True)
    git(top, "init", "-q")
    held = {".headrace/rules.yaml": rules} if rules is not None else {}
    put(root, {".gitignore": ".headrace/cache/\n", **held, **files})
    commit(top, "HEAD")
    return top


def modules(monkeypatch, capsys, tmp_path, settings=NO_RULES):
    """The repository of MODULES, with what headrace init writes or with no rules file"""
    root = repository(tmp_path, MODULES)
    if settings == INIT:
        assert run(monkeypatch, capsys, root, "init", ".")[0] == 0 and (root / ".headrace/rules.yaml").is_file()
        commit(root, "the settings")
    return root


def staged(monkeypatch, capsys, where):
    return run(monkeypatch, capsys, where, "pre-commit", "--staged")


def plain(monkeypatch, capsys, where):
    return run(monkeypatch, capsys, where, "pre-commit")


def since_head(monkeypatch, capsys, where):
    return run(monkeypatch, capsys, where, "check", ".", "--base", "HEAD")


def through_the_hook(root):
    """(whether git made the commit of what is staged, everything it and the hook said), the hook installed as a person does"""
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))  # the hook imports the checker
    from headrace.hooks import GitHooks
    assert GitHooks(str(root)).install(["pre-commit"])["success"]
    before = git(root, "rev-parse", "HEAD")
    done = subprocess.run(["git", "-C", str(root), "commit", "-m", "the change"], env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    made = git(root, "rev-parse", "HEAD") != before
    assert made == (done.returncode == 0), done
    return made, done.stdout + done.stderr


def refused(outcome, *circle):
    """Exit code 1, the circle named once, and no word of a run that passed or had nothing to do"""
    code, out = outcome
    assert out.count(CLOSES + " -> ".join(circle)) == 1 and out.count("a circular dependency") == 1, out
    assert code == 1 and "check passed" not in out and "no files to check" not in out and "did not run" not in out, out
    return out
