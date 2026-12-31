"""The cost of the commit-time dependency_cycle step (design-cycle-followups.md 1.3 and 1.7): a commit whose changed
files give no graph record of their own but for their measures, with no file added, deleted or renamed, costs no
search; in a project of 1,500 files, a commit of ten files that changes imports at most doubles the time of
pre-commit --staged without the step, the baseline counted as at least 100 milliseconds (the recipe of
tests/_timing.py). Measured (the review of 28c1b8b0): the step's cost is linear in the project, since it rebuilds the
base side's scan result and searches both graphs; on synthetic chains its ratio was 1.39 at 1,500 files and 1.50 at
5,000, at the design's bound of half; the real histories meet that bound (the replay of the report). The factor 2 is
the noise margin of the timing recipe, not a looser bound."""
import contextlib
import io

from headrace.cli_commands import run_pre_commit
from headrace.core import CoreChecker

from _timing import in_turn
from cycle_commits import git, git_env  # noqa: F401
from cycle_projects import write


def _chain(root, count, rules=""):
    """A committed project of count Python modules, each importing the next"""
    files = {".headrace/rules.yaml": "language: python\n" + rules, "app/__init__.py": ""}
    files.update({f"app/m{i}.py": f"from app import m{i + 1}\n\n\ndef f{i}():\n    return m{i + 1}\n"
                  for i in range(count - 1)})
    files[f"app/m{count - 1}.py"] = "VALUE = 1\n"
    repo = write(root, files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def _pre_commit(repo, monkeypatch):
    monkeypatch.chdir(repo)
    with contextlib.redirect_stdout(io.StringIO()):
        return run_pre_commit(staged=True)


def test_a_commit_that_moves_no_edge_costs_no_search(tmp_path, git_env, monkeypatch):  # noqa: F811  (the fixture)
    repo = _chain(tmp_path / "repo", 30)
    write(repo, {f"app/m{i}.py": f"from app import m{i + 1}\n# a comment\n\n\ndef f{i}():\n    return m{i + 1}\n"
                 for i in range(10)})
    git(repo, "add", "-A")
    calls = []
    original = CoreChecker.commit_cycles
    monkeypatch.setattr(CoreChecker, "commit_cycles", lambda self, *args: calls.append(args) or original(self, *args))
    assert _pre_commit(repo, monkeypatch) == 0
    assert calls == []


def test_a_commit_of_ten_files_at_most_doubles_the_time_of_pre_commit(tmp_path, git_env, monkeypatch):  # noqa: F811  (the fixture)
    repos = [_chain(tmp_path / name, 1500, rules) for name, rules in
             (("on", ""), ("off", "dependency_cycles:\n  enabled: false\n"))]
    for repo in repos:  # ten files gain an import of a file further down the chain: edges change, no cycle closes
        write(repo, {f"app/m{i}.py": f"from app import m{i + 1}, m{i + 2}\n\n\ndef f{i}():\n    return m{i + 1}\n"
                     for i in range(0, 100, 10)})
        git(repo, "add", "-A")
        assert _pre_commit(repo, monkeypatch) == 0  # warm caches
    on, off = in_turn(lambda: _pre_commit(repos[0], monkeypatch), lambda: _pre_commit(repos[1], monkeypatch))
    assert on < 2 * max(off, 0.1)
