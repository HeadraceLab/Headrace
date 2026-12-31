"""Whether a repository is absent (unsearchable.repository_at): git says "not a git repository" also where a .git stands
that it cannot use, and where GIT_DIR names one that is not there, so a reader that takes those words for "no repository"
asks this function first (the lead's rulings of 2026-12-26 on n101b-1 and of 2026-12-27). untold_git, which commands ask before they stop, keeps its narrower
question and its answers. Looked for where git looks: from the directory upwards, not past a ceiling."""
import ast
import errno
import os
import sys
from pathlib import Path

import pytest

from headrace import unsearchable

from git_that_fails import search_gives, untold

posix = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")


def _asked(where):
    """The .git that stands, None where the answer is ABSENT"""
    found = unsearchable.repository_at(where)
    assert found[:3] == ((unsearchable.STANDS, found.place, "") if found.place else (unsearchable.ABSENT, "", "")), found
    return found.place or None


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A directory two levels below a ceiling, so that nothing above the test's own directory is looked at"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.delenv("GIT_DIR", raising=False)
    (tmp_path / "top" / "sub").mkdir(parents=True)
    return tmp_path / "top"


def test_none_stands(place):
    assert _asked(place) is None and _asked(place / "sub") is None


def test_a_directory_without_head_stands_there_from_the_project_and_from_below(place):
    (place / ".git").mkdir()
    assert _asked(place) == ".git" and _asked(place / "sub") == "../.git"
    unsearchable.untold_git(place)  # its question is another: this .git can be read, and it raises nothing, as before


@posix
def test_a_directory_that_cannot_be_looked_into_and_a_dead_link_stand_there(place):
    (place / ".git").mkdir()
    os.chmod(place / ".git", 0)
    try:
        assert _asked(place) == ".git"
    finally:
        os.chmod(place / ".git", 0o755)
    (place / "sub" / ".git").symlink_to(place / "nowhere")
    assert _asked(place / "sub") == ".git"


@posix
def test_a_git_is_closed_where_the_permission_to_look_into_it_is_missing_and_nowhere_else(place):
    """closed: the fact by which its message has other words (the designer's Y3 of 2026-12-27)"""
    (place / ".git").mkdir()
    assert not unsearchable.repository_at(place).closed  # damaged: there is no HEAD in it
    os.chmod(place / ".git", 0)
    try:
        assert unsearchable.repository_at(place).closed and unsearchable.repository_at(place / "sub").closed
    finally:
        os.chmod(place / ".git", 0o755)
    (place / "sub" / ".git").symlink_to(place / "nowhere")
    assert not unsearchable.repository_at(place / "sub").closed
    (place / "sub" / ".git").unlink()
    (place / "sub" / ".git").write_text("gitdir: gone\n", encoding="utf-8")
    assert not unsearchable.repository_at(place / "sub").closed


@pytest.mark.parametrize("number, answer", [
    (errno.EACCES, True), (errno.EPERM, True), (errno.ENOTDIR, False), (errno.ENOENT, False), (errno.EIO, False),
    (errno.ENAMETOOLONG, False), (errno.ELOOP, False)],
    ids=["EACCES", "EPERM", "ENOTDIR", "ENOENT", "EIO", "ENAMETOOLONG", "ELOOP"])
def test_a_look_into_it_that_fails_otherwise_raises_nothing_and_is_not_closed(place, monkeypatch, number, answer):
    """The answers are made by hand"""
    (place / ".git").mkdir()
    real = os.stat

    def stat(path, *args, **kwargs):
        if os.fspath(path) == os.path.join(place, ".git", os.curdir):
            raise OSError(number, os.strerror(number))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    assert unsearchable.repository_at(place).closed is answer


def test_nothing_at_a_ceiling_or_above_it_is_looked_at(place, monkeypatch):
    (place / ".git").mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.pathsep.join(["", str(place)]))
    assert _asked(place / "sub") is None
    assert _asked(place) == ".git"  # git looks at the directory it is started in, whatever the ceiling


@pytest.mark.parametrize("named", ["gone", ""])
def test_a_repository_the_environment_names_is_named_whatever_stands_and_whatever_the_search_meets(place, monkeypatch, named):
    """With GIT_DIR git looks for no .git, so none is looked for"""
    monkeypatch.setenv("GIT_DIR", named)
    assert unsearchable.repository_at(place)[:3] == (unsearchable.NAMED, "", "")
    (place / ".git").mkdir()
    search_gives(monkeypatch, untold)
    assert unsearchable.repository_at(place)[:3] == (unsearchable.NAMED, "", "")


def test_a_search_that_meets_an_error_is_no_absence(place, monkeypatch):
    search_gives(monkeypatch, untold)
    assert unsearchable.repository_at(place)[:3] == (unsearchable.CANNOT_TELL, "", "Permission denied")


def test_no_sentence_advises_to_remove_a_git():
    """A .git that git cannot use may be intact, and to remove it loses its history: the words are "move it away" (the
    designer's answer of 2026-12-27, for every .git). The modules whose own texts say "remove it" are listed; what they speak
    of is no .git: a file that is no baseline, an unused import, a key of the rules"""
    source, found = Path(unsearchable.__file__).parent, set()
    for file in sorted(source.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                      and node.body and isinstance(node.body[0], ast.Expr)}
        if any(isinstance(node, ast.Constant) and isinstance(node.value, str) and "remove it" in node.value
               and id(node) not in docstrings for node in ast.walk(tree)):
            found.add(file.relative_to(source).as_posix())
    assert found == {"baseline_file.py", "checkers/unused_imports.py", "config_family.py"}
