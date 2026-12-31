"""The naming part of the core checker (headrace.core_naming): check_naming's path read as a language name (Q6 ruling 2 of
2026-11-25), lexically and never refused, and the mark of a call that checks no names (S0 B-7, ruling 5)."""
import os

import pytest

from headrace import Headrace
from headrace.core_naming import lexical_rel

CODE = "def BadName():\n    return 1\n"


@pytest.fixture(scope="module")
def guard(tmp_path_factory):
    root = tmp_path_factory.mktemp("naming") / "project"
    for rel, text in {"pyproject.toml": "[project]\nname = 'app'\n", "src/app.py": "x = 1\n", "notes.txt": "n\n",
                      ".gitignore": "gen/\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


@pytest.mark.parametrize("text,rel", [
    ("src/app.py", "src/app.py"), ("./src/../src/app.py", "src/app.py"), ("src/", "src"), (".", "."), ("", "."),
    ("a.py/x.py", "a.py/x.py"), ("src/a\x00b.py", "src/a\x00b.py"), ("..", None), ("../x.py", None),
    ("src/../../x.py", None), ("/elsewhere/x.py", None)])
def test_a_path_is_read_lexically(text, rel, guard):
    assert lexical_rel(guard.project_path, text) == rel


def test_an_absolute_path_under_the_root_is_made_relative(guard):
    root = guard.project_path
    for base in (os.path.abspath(root), os.path.realpath(root)):
        assert lexical_rel(root, base + "/src/app.py") == "src/app.py"
        assert lexical_rel(root, base) == "."
    assert lexical_rel(root, os.path.abspath(root) + "x/app.py") is None  # a sibling whose name starts the same


@pytest.mark.parametrize("path,target", [
    ("", ("", "python", None)), (" ", ("", "python", None)), ("src/new.py", ("src/new.py", "python", None)),
    ("../x.py", ("x.py", "python", None)), ("..", ("..", "python", None)), ("src/a\x00b.py", ("src/a\x00b.py", "python", None)),
    ("src\\new.py", ("src/new.py", "python", None))])
def test_the_name_and_the_language_of_a_call(path, target, guard):
    assert guard._checker.naming_target(CODE, path) == target


@pytest.mark.parametrize("path,note,summary", [
    ("notes.txt", "all checks (Headrace has no checks for .txt files)",
     "⏭️ not checked, Headrace has no checks for .txt files: notes.txt"),
    ("../notes.txt", "all checks (Headrace has no checks for .txt files)",
     "⏭️ not checked, Headrace has no checks for .txt files: notes.txt"),
    ("gen/g.py", "file ignored by .gitignore", "⏭️ not checked, ignored by .gitignore: gen/g.py")])
def test_the_mark_of_a_call_that_checks_no_names(path, note, summary, guard):
    assert guard._checker.naming_target(CODE, path)[1:] == (None, (note, summary))
    assert guard.naming_skips(CODE, path) == [note]
    assert guard.check_naming(CODE, path) == []

