"""The helpers the size-debt split tests share (tests/_split.py): what a module defines, which package modules it
imports, and the proof that names moved from one module to another."""
import pytest

from _split import assert_moved, defined_names, headrace_imports
from headrace import globs
from headrace.checkers import base

GLOBS_MOVED = ("_CharSet", "_ANY", "_STAR", "_char_set", "_glob_tokens", "_piece", "_piece_at", "_find_piece", "_Component")


def test_defined_names_are_the_module_level_definitions(tmp_path):
    path = tmp_path / "m.py"
    path.write_text(
        "import os\nfrom x import y as z\nA = 1\nB: int = 2\nC, (D, E) = 3, (4, 5)\n"
        "try:\n    F = 1\nexcept ImportError:\n    G = 2\nif A:\n    def h():\n        inner = 1\n"
        "class K:\n    attr = 1\nasync def m():\n    pass\n",
        encoding="utf-8",
    )
    assert defined_names(path) == {"A", "B", "C", "D", "E", "F", "G", "h", "K", "m"}


def test_headrace_imports_resolve_to_module_names(tmp_path):
    package = tmp_path / "pkg"
    (package / "sub").mkdir(parents=True)
    for rel in ("__init__.py", "a.py", "b.py", "sub/__init__.py", "sub/leaf.py"):
        (package / rel).write_text("", encoding="utf-8")
    leaf = package / "sub" / "leaf.py"
    leaf.write_text(
        "import os\nfrom .. import a\nfrom ..b import NAME\nfrom . import OTHER\nimport pkg\n"
        "def late():\n    from pkg.sub import leaf\n",
        encoding="utf-8",
    )
    assert headrace_imports(leaf) == {"a", "b", "sub/__init__", "__init__", "sub/leaf"}
    assert headrace_imports(leaf, top_level_only=True) == {"a", "b", "sub/__init__", "__init__"}


def test_headrace_imports_of_real_modules():
    assert headrace_imports(globs.__file__) == set()
    assert headrace_imports(base.__file__, top_level_only=True) >= {"globs", "utils"}


def test_assert_moved_accepts_a_real_move():
    assert_moved(base, globs, GLOBS_MOVED)
    assert_moved("headrace.checkers.base", "headrace.globs", GLOBS_MOVED[:2])


def test_assert_moved_rejects_names_that_did_not_move():
    with pytest.raises(AssertionError):
        assert_moved(base, globs, ("is_test_path",))
    with pytest.raises(AssertionError):
        assert_moved(globs, base, ("_Component",))


def test_assert_moved_rejects_a_name_the_old_module_still_assigns(tmp_path, monkeypatch):
    (tmp_path / "split_new_mod.py").write_text("def f():\n    pass\n", encoding="utf-8")
    (tmp_path / "split_old_mod.py").write_text("from split_new_mod import f as _f\nf = _f\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(AssertionError, match="still defines f"):
        assert_moved("split_old_mod", "split_new_mod", ("f",))
