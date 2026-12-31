"""The layer check of a commit and the files that git does not hold (register row C07-5, step 3). pre-commit scans without the
.gitignore files, so it knew a directory backend/redis/ that .gitignore names, and refused `from redis.asyncio import Redis`
for a module that no commit would ever hold, while `headrace check .` passed it. A file that git neither tracks nor lists as
untracked is left out where the layers of a Python import are judged. Both sides: such a file refuses nothing, and a directory
that git does hold, or that was only forgotten (untracked and not ignored), refuses as before."""
import subprocess
import unicodedata
from typing import Dict, NamedTuple

import pytest

from _python_layouts import LOAD, RULES, _layers, _uses
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import cli_cycles, cli_git_revision

pytestmark = pytest.mark.usefixtures("git_env")
COMMANDS = (("check", ".", "--plain"), ("pre-commit", "--staged", "--plain"))
CLIENT = _uses("redis.asyncio", "Redis")


class Place(NamedTuple):
    importer: str
    directory: str  # the directory above the importer that bears the first name
    module: str  # the file in it that git does not hold
    rules: str


BESIDE = _layers(("edge", "app/*.py", ["inner"]), ("inner", "app/*/**", []))
ABOVE = _layers(("edge", "backend/app/**", ["inner"]), ("inner", "backend/redis/**", []))
TOP = _layers(("edge", "app/**", ["inner"]), ("inner", "redis/**", []))
PLACES: Dict[str, Place] = {
    "beside-the-module": Place("app/redis.py", "app/redis/", "gen.py", BESIDE),
    "above": Place("backend/app/page.py", "backend/redis/", "gen.py", ABOVE),
    "at-the-top": Place("app/page.py", "redis/", "gen.py", TOP),
    "at-the-top-the-module-is-written": Place("app/page.py", "redis/", "asyncio.py", TOP),
    "above-the-module-is-written": Place("backend/app/page.py", "backend/redis/", "asyncio.py", ABOVE),
}
# What git knows of the directory: the exit status that is due
KINDS = {"ignored": 0, "tracked": 1, "staged": 1, "ignored-beside-tracked": 1, "untracked": 1}


def _commit(root, place: Place, kind: str, rules: str = "", first: bool = False):
    """A project whose importing file is changed and staged, its directory `kind`; first: with no commit before"""
    held = {place.directory + place.module: LOAD}
    if kind == "ignored-beside-tracked":
        held[place.directory + "kept.py"] = LOAD
    repo = write(root, {place.importer: CLIENT, RULES: place.rules + rules, "app/x.py": LOAD, "README.md": "x\n"})
    if kind.startswith("ignored"):
        write(repo, {".gitignore": place.directory + place.module + "\n"})
    if kind != "staged":
        write(repo, held if kind != "untracked" else {})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    if not first:
        git(repo, "commit", "-q", "-m", "base")
    write(repo, {**held, place.importer: CLIENT + "\nY = 1\n"})
    git(repo, "add", *([place.importer] if kind == "untracked" else ["-A"]))
    return repo


def _statuses(monkeypatch, capsys, repo):
    return [run(monkeypatch, capsys, repo, *command)[0] for command in COMMANDS]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("place", PLACES)
def test_both_commands_read_what_git_holds(place, kind, tmp_path, monkeypatch, capsys):
    repo = _commit(tmp_path / "project", PLACES[place], kind)
    assert _statuses(monkeypatch, capsys, repo) == [KINDS[kind]] * 2


@pytest.mark.parametrize("kind", ["ignored", "tracked", "untracked"])
@pytest.mark.parametrize("first, rules", [(True, ""), (False, "dependency_cycles:\n  enabled: false\n")],
                         ids=["the-first-commit", "without-the-cycle-check"])
def test_where_the_comparison_of_a_commit_does_not_run(first, rules, kind, tmp_path, monkeypatch, capsys):
    """git's lists are asked for by the layer check itself then"""
    repo = _commit(tmp_path / "project", PLACES["above"], kind, rules, first)
    assert _statuses(monkeypatch, capsys, repo) == [KINDS[kind]] * 2


@pytest.mark.parametrize("how", ["info-exclude", "excludes-file"])
def test_a_directory_that_only_an_exclude_file_names(how, tmp_path, monkeypatch, capsys):
    """git does not list the directory, and check . reads no exclude file: the commit passes and check . refuses (CONFIG.md,
    "The directories above a Python file")"""
    repo = _commit(tmp_path / "project", PLACES["above"], "untracked")
    assert _statuses(monkeypatch, capsys, repo) == [1, 1]
    named = repo / ".git" / "info" / "exclude" if how == "info-exclude" else tmp_path / "excludes"
    named.parent.mkdir(exist_ok=True)
    named.write_text("backend/redis/\n", encoding="utf-8")
    if how == "excludes-file":
        git(repo, "config", "core.excludesFile", str(named))
    assert _statuses(monkeypatch, capsys, repo) == [1, 0]


# How the module of `from gen.api import call` stands: the exit status of check . and of the commit
GENERATED = {"ignored": [0, 0], "not-ignored": [1, 1], "ignored-and-added": [0, 1], "ignored-and-scanned": [1, 0],
             "ignored-below-a-package": [1, 1]}


@pytest.mark.parametrize("how", GENERATED)
def test_a_forbidden_import_of_generated_code(how, tmp_path, monkeypatch, capsys):
    """The example of CONFIG.md ("The directories above a Python file") and its ways out: the first name of the import stands
    in an ignored directory alone, so no layer judges it, and the commit says nothing of it"""
    below = how == "ignored-below-a-package"
    directory = "app/gen/" if below else "gen/"
    rules = _layers(("edge", "app/*.py", ["inner"]), ("inner", directory + "**", []))
    repo = write(tmp_path / "project", {
        RULES: rules + ("scan:\n  gitignore: false\n" if how == "ignored-and-scanned" else ""), "app/page.py": "X = 1\n",
        ".gitignore": "" if how == "not-ignored" else directory + "\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {directory + "api.py": "def call():\n    return 1\n",
                 "app/page.py": _uses("app.gen.api" if below else "gen.api", "call")})
    git(repo, "add", "app/page.py")
    if how == "ignored-and-added":
        git(repo, "add", "-f", "gen/api.py")
    assert _statuses(monkeypatch, capsys, repo) == GENERATED[how]
    if how == "ignored":
        assert "gen" not in "".join(map(str, run(monkeypatch, capsys, repo, *COMMANDS[1])))


def test_the_working_tree_of_a_commit(tmp_path, monkeypatch, capsys):
    """pre-commit without --staged checks the files that differ from the index"""
    repo = _commit(tmp_path / "project", PLACES["above"], "ignored")
    write(repo, {"backend/app/page.py": CLIENT + "\nY = 2\n"})
    assert run(monkeypatch, capsys, repo, "pre-commit", "--plain")[0] == 0
    git(repo, "add", "-f", "backend/redis/gen.py")
    assert run(monkeypatch, capsys, repo, "pre-commit", "--plain")[0] == 1


def test_git_is_asked_once(tmp_path, monkeypatch, capsys):
    """The comparison of the commit and the layer check read the same two lists"""
    asked = []
    for name in ("index_paths", "untracked_paths"):
        for module in (cli_cycles, cli_git_revision):
            kept = getattr(module, name)
            monkeypatch.setattr(module, name, lambda root, kept=kept, name=name: asked.append(name) or kept(root))
    repo = _commit(tmp_path / "project", PLACES["above"], "ignored")
    assert run(monkeypatch, capsys, repo, "pre-commit", "--staged", "--plain")[0] == 0
    assert sorted(asked) == ["index_paths", "untracked_paths"]


def test_gits_lists_are_held_against_the_project_once(tmp_path, monkeypatch, capsys):
    """However many files are staged: each of them has an import context of its own (register row N-556), and what git holds
    is an answer about the project's files that all of them share"""
    asked = []
    kept = cli_git_revision.ListedFiles.missing
    monkeypatch.setattr(cli_git_revision.ListedFiles, "missing", lambda self, paths: asked.append(len(paths)) or kept(self, paths))
    repo = _commit(tmp_path / "project", PLACES["above"], "ignored")
    write(repo, {f"backend/app/page{number}.py": CLIENT for number in range(4)})
    git(repo, "add", "-A")
    assert run(monkeypatch, capsys, repo, "pre-commit", "--staged", "--plain")[0] == 0
    assert len(asked) == 1


def test_a_failure_of_git_leaves_nothing_out(tmp_path, monkeypatch, capsys):
    """A refusal does not go because git gave no answer"""
    def fails(root):
        raise subprocess.CalledProcessError(128, ["git"], b"", b"fatal: no answer")
    repo = _commit(tmp_path / "project", PLACES["above"], "ignored", "dependency_cycles:\n  enabled: false\n")
    monkeypatch.setattr("headrace.cli_git_revision.index_paths", fails)
    assert run(monkeypatch, capsys, repo, "pre-commit", "--staged", "--plain")[0] == 1


def test_a_module_left_out_is_no_missing_one(tmp_path, monkeypatch, capsys):
    """app/redis/ is a package of the project that lacks the name `gen` but for an ignored module: the import stays the
    package's (register row N-492), as in the check of the project"""
    place = Place("app/redis/client.py", "app/redis/", "gen.py",
                  _layers(("edge", "app/redis/client.py", ["inner"]), ("inner", "app/redis/*.py", [])))
    repo = _commit(tmp_path / "project", place, "ignored")
    write(repo, {"app/redis/__init__.py": "A = 1\n", place.importer: "from redis import gen\n\nX = gen\n"})
    git(repo, "add", "-A")
    assert _statuses(monkeypatch, capsys, repo) == [1, 1]


def test_a_repository_inside_the_project(tmp_path, monkeypatch, capsys):
    """git lists a submodule, and a repository that is not added, as one path; its files refuse as before"""
    repo = _commit(tmp_path / "project", PLACES["above"], "untracked")
    inner = repo / "backend" / "redis"
    git(inner, "init", "-q")
    git(inner, "add", "-A")
    git(inner, "commit", "-q", "-m", "inner")
    assert _statuses(monkeypatch, capsys, repo) == [1, 1]
    git(repo, "add", "backend/redis")
    assert _statuses(monkeypatch, capsys, repo) == [1, 1]


NFC, NFD = (unicodedata.normalize(form, "b\u00fccher/a.py") for form in ("NFC", "NFD"))


@pytest.mark.parametrize("tracked, untracked, path, missing", [
    (["a/b.py"], [], "a/b.py", False), ([], ["a/b.py"], "a/b.py", False), (["a/c.py"], [], "a/b.py", True),
    (["A/b.py"], [], "a/b.py", False), ([NFC], [], NFD, False), (["a"], [], "a/b/c.py", False),
    ([], ["a/"], "a/b/c.py", False), (["a/bc"], [], "a/b/c.py", True), ([], [], "b.py", True),
], ids=["tracked", "untracked", "neither", "letter-case", "nfd", "a-submodule", "a-repository", "a-longer-name", "nothing"])
def test_what_git_holds_in_no_way(tracked, untracked, path, missing):
    held = cli_git_revision.ListedFiles(frozenset(tracked), frozenset(untracked))
    assert held.missing([path]) == (frozenset([path]) if missing else frozenset())
