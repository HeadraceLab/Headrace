"""Git repositories of every language family for the tests of the commit-time dependency_cycle finding
(design-cycle-followups.md, part 1): a project of cycle_projects committed, and the commands run on it (pre-commit with
and without --staged, check --base) with their exit code and output."""
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pytest

from headrace import cli

from cycle_projects import project, write

GIT_IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.invalid"}


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    """git with no user or system configuration and a fixed identity"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in dict(GIT_IDENTITY, GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1").items():
        monkeypatch.setenv(key, value)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout.decode()


def committed(root: Path, family: str, graph: Dict[str, Iterable[str]], rules: str = "",
              files: Optional[Dict[str, str]] = None) -> Path:
    """A project of family (cycle_projects.project, with files written over it) in a git repository, committed"""
    repo = project(root, family, graph, rules)
    if files:
        write(repo, files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def run(monkeypatch, capsys, repo: Path, *argv: str) -> Tuple[int, str]:
    """(exit code, standard output) of `headrace <argv>` run in repo"""
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def cycle_lines(out: str) -> List[str]:
    """The lines of an output that carry a dependency_cycle finding (check's text and Markdown tag it with its type;
    pre-commit lists a file's findings under a header of their level, as for every kind)"""
    return [line.strip() for line in out.splitlines() if "a circular dependency" in line]


def json_cycles(out: str) -> List[dict]:
    """The dependency_cycle violations of check's JSON output"""
    data = json.loads(out)
    found = [v for v in data.get("violations") or () if v.get("type") == "dependency_cycle"]
    return found


def entry_points(monkeypatch, capsys, repo: Path) -> Dict[str, Tuple[int, str]]:
    """The output of each entry point that judges a commit, for the changes of the working tree: pre-commit --staged
    with every change staged, pre-commit with none staged (it checks the files that differ from the index), and
    check . --base HEAD (with the changes staged, so that git pairs a move); the changes are left staged"""
    git(repo, "add", "-A")
    found = {"staged": run(monkeypatch, capsys, repo, "pre-commit", "--staged"),
             "base": run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")}  # moves staged: git pairs them
    git(repo, "reset", "-q")
    found["tree"] = run(monkeypatch, capsys, repo, "pre-commit")
    git(repo, "add", "-A")
    return {name: found[name] for name in ("staged", "tree", "base")}


def counts(outputs: Dict[str, Tuple[int, str]]) -> Dict[str, int]:
    return {name: len(cycle_lines(out)) for name, (_, out) in outputs.items()}


def environ_clean() -> Dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("HEADRACE_")}
