"""The oracle of the commit-time dependency_cycle finding (design-cycle-followups.md 1.2): extract the base revision
into one empty directory and the tree into another (the index with git checkout-index, the working tree as a copy),
scan each with the working tree's rules file, and compare the groups: one finding for each group of the second that
no group of the first contains. Over generated cases in every family (a seeded random graph between four files,
committed; random edits, additions and deletions staged; and further random edits left in the working tree only),
pre-commit --staged must agree with the oracle of the index and check --base HEAD with that of the working tree."""
import os
import random
import shutil
import subprocess

import pytest

from headrace import Headrace

from cycle_commits import committed, cycle_lines, git, git_env, run  # noqa: F401
from cycle_projects import FAMILIES, NAMES, path, source
from test_new_cycle_oracle import groups, new_groups

CASES_PER_FAMILY = 6
# The build file a case of each family touches: every odd case marks the file of alpha export-ignore in the committed
# base and touches this file, so that the base side is read from an extraction (a .gitignore for the families whose
# scan reads no build file of their own here)
BUILD_FILES = {"python": ".gitignore", "js": "package.json", "go": "go.mod", "jvm": "settings.gradle",
               "rust": "Cargo.toml", "php": "composer.json", "csharp": "src/App/App.csproj", "swift": "Package.swift",
               "cpp": "CMakeLists.txt", "r": ".gitignore"}


def _scanned_groups(root, rules_from):
    shutil.copytree(rules_from / ".headrace", root / ".headrace", dirs_exist_ok=True)
    return groups(Headrace(str(root)))


def _extract(repo, revision, into):
    """The revision's real content under into: read into an index of its own and checked out from there, so that no
    export attribute (export-ignore) leaves a file out, as git archive would"""
    env = dict(os.environ, GIT_INDEX_FILE=str(into.parent / (into.name + ".index")))
    subprocess.run(["git", "-C", str(repo), "read-tree", revision], env=env, check=True)
    subprocess.run(["git", "-C", str(repo), "checkout-index", "--all", f"--prefix={into}/"], env=env, check=True)
    return into


def _oracle(repo, tmp_path):
    """(new groups of the index against HEAD, new groups of the working tree against HEAD)"""
    base = _scanned_groups(_extract(repo, "HEAD", tmp_path / "o-base"), repo)
    index = tmp_path / "o-index"
    subprocess.run(["git", "-C", str(repo), "checkout-index", "--all", f"--prefix={index}/"], check=True)
    work = tmp_path / "o-work"
    shutil.copytree(repo, work, ignore=shutil.ignore_patterns(".git", "cache"))
    return (len(new_groups(base, _scanned_groups(index, repo))),
            len(new_groups(base, _scanned_groups(work, repo))))


def _edit(rng, repo, family, present):
    """A random change of the files of the project: rewrite, add or delete; returns the names present after it"""
    present = set(present)
    for name in NAMES:
        roll = rng.random()
        if name in present and roll < 0.15 and len(present) > 1:
            (repo / path(family, name)).unlink()
            present.discard(name)
        elif roll < 0.6:
            deps = [dep for dep in NAMES if dep != name and rng.random() < 0.4]
            target = repo / path(family, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source(family, name, deps, extra=f"// {rng.random()}\n" if family not in (
                "python", "r") else f"# {rng.random()}\n"), encoding="utf-8")
            present.add(name)
    return present


def _generated(family):
    rng = random.Random(f"cycle-commit-oracle-{family}")
    for number in range(CASES_PER_FAMILY):
        yield pytest.param(family, rng.randrange(1 << 30), number % 2 == 1, id=f"{family}-{number}")


@pytest.mark.parametrize("family,seed,exported", [case for family in FAMILIES for case in _generated(family)])
def test_pre_commit_and_check_base_agree_with_extracting_and_scanning_both_sides(
        tmp_path, git_env, monkeypatch, capsys, family, seed, exported):  # noqa: F811  (the fixture)
    rng = random.Random(seed)
    present = [name for name in NAMES if rng.random() < 0.8] or [NAMES[0]]
    graph = {name: [dep for dep in NAMES if dep != name and rng.random() < 0.35] for name in present}
    extra = ({".gitattributes": f"{path(family, NAMES[0])} export-ignore\n", ".gitignore": "*.log\n"} if exported
             else None)
    repo = committed(tmp_path / "repo", family, graph, files=extra)
    if exported:
        target = repo / BUILD_FILES[family]
        target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    present = _edit(rng, repo, family, present)
    git(repo, "add", "-A")
    _edit(rng, repo, family, present)  # the working tree moves on; the index keeps the staged version
    staged, tree = _oracle(repo, tmp_path)
    _, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    found_staged = len(cycle_lines(out))
    _, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--severity", "info")
    assert (found_staged, len(cycle_lines(out))) == (staged, tree)
