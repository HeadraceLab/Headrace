"""The component-level glob matcher lives in the leaf module headrace.globs (gitignore design, section 4): moved unchanged
out of checkers/base.py, which imports the same objects under the same names, so that headrace.gitignore can use it without
the import cycle checkers/base -> utils -> source_walk. globs imports nothing from Headrace; gitignore imports only globs
and log."""
import ast
from pathlib import Path

from headrace import globs
from headrace.checkers import base

PACKAGE = Path(globs.__file__).resolve().parent
MOVED = ("_CharSet", "_ANY", "_STAR", "_char_set", "_glob_tokens", "_piece", "_piece_at", "_find_piece", "_Component")
# The name matcher moved on from checkers/path_globs (checkers/base imports it from globs, as the names above) so that the readers of the
# languages layer can match a name of the repository with it (line R-D, ruling C8 of 2026-12-12)
MOVED_NAME_MATCHER = ("_NamePattern", "_compile_name_glob", "name_glob_match")


def _headrace_imports(module_file: Path) -> set:
    found = set()
    for node in ast.walk(ast.parse(module_file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            found.add(node.module or "")
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("headrace"):
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names if alias.name.startswith("headrace"))
    return found


def test_base_imports_the_moved_objects_from_globs():
    for name in MOVED + MOVED_NAME_MATCHER:
        assert getattr(base, name) is getattr(globs, name), name


def test_the_moved_definitions_are_no_longer_in_base():
    tree = ast.parse((PACKAGE / "checkers" / "base.py").read_text(encoding="utf-8"))
    defined = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    assert not defined & set(MOVED + MOVED_NAME_MATCHER)


def test_the_name_matcher_is_defined_in_globs_only():
    tree = ast.parse((PACKAGE / "checkers" / "path_globs.py").read_text(encoding="utf-8"))
    defined = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    assert not defined & set(MOVED_NAME_MATCHER)


def test_globs_is_a_leaf_module():
    assert _headrace_imports(PACKAGE / "globs.py") == set()


def test_gitignore_depends_on_globs_log_and_the_one_reader_only():
    """gitignore, the pattern parser split out of it (gitignore_patterns) and the character-set parser split out of
    that (gitignore_sets) depend only on globs and log; gitignore reads a .gitignore through the one reader of
    repository files (line R-C), a leaf of log and safe_io"""
    assert _headrace_imports(PACKAGE / "gitignore.py") <= {"globs", "log", "gitignore_patterns", "repository_files"}
    assert _headrace_imports(PACKAGE / "gitignore_patterns.py") <= {"globs", "log", "gitignore_sets"}
    assert _headrace_imports(PACKAGE / "gitignore_sets.py") <= {"globs"}


def test_the_component_matcher_still_behaves_the_same():
    component = globs._Component(globs._glob_tokens("*a*[z-a]"))
    assert component.match("xaz") is False and globs._Component(globs._glob_tokens("[!a]?*")).match("bcd")
