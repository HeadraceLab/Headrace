"""The commit cycle step removes a link of the revision it extracted, and nothing outside its own temporary directory
(cli_cycles._Sides._project_at): the project's place is `L/sub` or deeper, the revision holds `L` as a link to a
directory outside the repository, and that directory holds `sub`, a link. Where nothing was found at the project's
place, the step looked at it from its deepest part upwards, so through `L`, and removed the first link it met, `sub`,
from the directory outside, or from the user's own working tree where `L` led there by an absolute text. That link led
nowhere or in a loop, or it worked: it led to a file, or to a directory without the next name of the project's path.
Every directory and link of these tests lies below the test's own tmp_path."""
import os
import sys

import pytest

from cycle_commits import git, git_env  # noqa: F401
from test_is_it_there_3 import run

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links on Windows need extra permissions")

CYCLE = {"a.py": "import b\n", "b.py": "import a\n", "pyproject.toml": '[project]\nname = "p"\n',
         ".gitignore": "*.log\n"}  # .gitignore is a build file the scan reads, so the base side is an extraction


def _listing(directory) -> dict:
    """{path below directory: a link's text, a file's bytes, or None for a directory}, .git and .headrace left out"""
    found = {}
    for here, directories, files in os.walk(directory):
        directories[:] = [name for name in directories if name not in (".git", ".headrace")]
        for name in directories + files:
            place = os.path.join(here, name)
            if os.path.islink(place):
                found[os.path.relpath(place, directory)] = os.readlink(place)
            elif os.path.isdir(place):
                found[os.path.relpath(place, directory)] = None
            else:
                with open(place, "rb") as held:
                    found[os.path.relpath(place, directory)] = held.read()
    return found


def _repository(tmp_path, link: str, project: str, target=None, second=None, text="nowhere"):
    """A repository whose HEAD holds x.txt and, with a target, link as a symbolic link to it and, with second, a
    symbolic link at that path with text as its text ("nowhere" leads nowhere); in the working tree and the index
    project is a real directory whose two files import each other. Returns the repository's top"""
    top = tmp_path / "T"
    top.mkdir()
    git(top, "init", "-q")
    (top / "x.txt").write_text("x\n", encoding="utf-8")
    if target is not None:
        (top / link).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(str(target), top / link)
    if second is not None:
        (top / second).parent.mkdir(parents=True)
        os.symlink(str(text), top / second)
    git(top, "add", "-A")
    git(top, "commit", "-q", "-m", "A")
    if target is not None:
        os.unlink(top / link)
    (top / project).mkdir(parents=True)
    for name, text in CYCLE.items():
        (top / project / name).write_text(text, encoding="utf-8")
    git(top, "add", "-A")
    return top


def _checked(top, project: str, monkeypatch):
    """What `check . --base HEAD` answers in project: (exit code, standard output); the working tree and git's status
    are the same before and after it"""
    monkeypatch.chdir(top / project)
    before = _listing(top), git(top, "status", "--porcelain")
    code, out, err = run("check", ".", "--base", "HEAD")
    assert (_listing(top), git(top, "status", "--porcelain")) == before
    assert "headrace-cycles-" not in out + err and "did not run" not in out + err, (code, out, err)
    return code, out


def _held(tmp_path):
    """The user's directory that a working link leads to: it holds one file, and no name of a project's path"""
    held = tmp_path / "held"
    held.mkdir()
    (held / "file.txt").write_text("the user's file\n", encoding="utf-8")
    return held


# (the link in the revision, the project in the working tree): the project one step and two steps behind the link, and
# the link below a real directory of the revision
PLACES = [("L", "L/sub"), ("L", "L/sub/deep"), ("pkg/L", "pkg/L/sub")]


@pytest.mark.parametrize("link, project", PLACES)
@pytest.mark.parametrize("sub", ["a link that leads nowhere", "a link in a loop",
                                 "a link to a directory without the next name", "a link to a file",
                                 "an empty directory", "nothing"])
def test_a_link_behind_a_link_of_the_revision_stays_in_the_directory_outside(tmp_path, git_env, monkeypatch, sub, link,  # noqa: F811  (the fixture)
                                                                             project):
    """The directory outside, and what a working link in it leads to, hold after the command what they held before, and
    the answer is the one of a base without the project (exit 1, the cycle found as new). The controls, where nothing
    was removed before either: the last two states, and the two working links with the project at `sub` itself (`L/sub`
    and `pkg/L/sub`), where what the link leads to is found. With the project at `L/sub/deep` a working link was
    removed"""
    outside, held = tmp_path / "outside", _held(tmp_path)
    outside.mkdir()
    (outside / "keep.txt").write_text("kept\n", encoding="utf-8")
    if sub == "an empty directory":
        (outside / "sub").mkdir()
    elif sub != "nothing":
        os.symlink({"a link that leads nowhere": "nowhere", "a link in a loop": "sub",
                    "a link to a directory without the next name": held,
                    "a link to a file": held / "file.txt"}[sub], outside / "sub")
    before = _listing(outside), _listing(held)
    code, out = _checked(_repository(tmp_path, link, project, outside), project, monkeypatch)
    assert (_listing(outside), _listing(held)) == before
    assert code == 1 and "a circular dependency" in out, (code, out)
    (tmp_path / "without").mkdir()
    assert _checked(_repository(tmp_path / "without", link, project), project, monkeypatch) == (code, out)


def test_a_working_link_deeper_in_the_directory_outside_stays(tmp_path, git_env, monkeypatch):  # noqa: F811  (the fixture)
    """At any depth: `sub` outside is a real directory, `sub/deep` a link to a directory without `er`, and the project
    is at L/sub/deep/er"""
    outside, held = tmp_path / "outside", _held(tmp_path)
    (outside / "sub").mkdir(parents=True)
    os.symlink(held, outside / "sub" / "deep")
    before = _listing(outside), _listing(held)
    code, out = _checked(_repository(tmp_path, "L", "L/sub/deep/er", outside), "L/sub/deep/er", monkeypatch)
    assert (_listing(outside), _listing(held)) == before
    assert code == 1 and "a circular dependency" in out, (code, out)


def test_a_link_of_the_working_tree_behind_an_absolute_link_of_the_revision_stays(tmp_path, git_env, monkeypatch):  # noqa: F811  (the fixture)
    """The revision's `L` leads by its absolute text into the repository's own working tree, whose tracked link
    `real/sub` leads nowhere: the working tree keeps it (_checked), and the revision holds no project at L/sub"""
    top = _repository(tmp_path, "L", "L/sub", tmp_path / "T" / "real", second="real/sub")
    code, out = _checked(top, "L/sub", monkeypatch)
    assert os.readlink(top / "real" / "sub") == "nowhere"
    assert code == 1 and "a circular dependency" in out, (code, out)


def test_a_working_link_of_the_working_tree_behind_an_absolute_link_of_the_revision_stays(tmp_path, git_env,  # noqa: F811  (the fixture)
                                                                                          monkeypatch):
    """The same with a tracked link `real/sub` that works, to a directory without `deep`, and the project at L/sub/deep:
    git's status names no tracked file as deleted in the working tree"""
    held = _held(tmp_path)
    before = _listing(held)
    top = _repository(tmp_path, "L", "L/sub/deep", tmp_path / "T" / "real", second="real/sub", text=held)
    code, out = _checked(top, "L/sub/deep", monkeypatch)
    assert os.readlink(top / "real" / "sub") == str(held) and _listing(held) == before
    assert not [line for line in git(top, "status", "--porcelain").splitlines() if line.startswith(" D")]
    assert code == 1 and "a circular dependency" in out, (code, out)
