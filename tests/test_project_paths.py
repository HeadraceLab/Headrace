"""project_paths: the normal form of the project-relative paths that the C++ and Swift project models share (ruling
F4 of the self-compliance work). _rel and _ancestors are the one definitions that cpp_index, cpp_projects,
swift_packages and r_manifests each held; the module is a leaf, so the project models of every family can read it
without depending on each other."""
from pathlib import Path, PurePosixPath

import pytest

from _split import headrace_imports
from headrace import cpp_cycles, cpp_index, cpp_projects, project_paths, r_manifests, swift_packages
from headrace.project_paths import _ancestors, _rel

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"


@pytest.mark.parametrize("path, expected", [
    ("", ""), (".", ""), ("/", ""), ("./", ""),
    ("a", "a"), ("a/", "a"), ("/a/b", "a/b"), ("//a", "a"), ("/../x", "x"),
    ("a\\b", "a/b"), ("a/./b/../c", "a/c"), (PurePosixPath("x/y"), "x/y"), ("..a", "..a"),
    ("..", None), ("../x", None), ("a/../..", None),
])
def test_rel_gives_the_project_relative_posix_path(path, expected):
    """"" for the root, a leading / dropped, backslashes read as slashes, None for a path leading outside the root.
    Mutant: a leading .. kept as a path, or backslashes left alone"""
    assert _rel(path) == expected


def test_the_project_models_read_the_one_rel():
    assert cpp_index._rel is swift_packages._rel is cpp_projects._rel is cpp_cycles._rel is project_paths._rel


@pytest.mark.parametrize("paths, expected", [
    ([], []), ([""], [""]), (["x.h"], [""]),
    (["a/b/c.h", "a/d.h", "x.h"], ["", "a", "a/b"]),
    (iter(["z/y/x.swift", "a/b.R"]), ["", "a", "z", "z/y"]),
])
def test_ancestors_lists_every_directory_up_to_the_root_once_and_sorted(paths, expected):
    """Mutant: the root left out, a directory listed twice, or the list unsorted"""
    assert _ancestors(paths) == expected


def test_the_project_models_read_the_one_ancestors():
    assert cpp_projects._ancestors is swift_packages._ancestors is r_manifests._ancestors is project_paths._ancestors


def test_project_paths_imports_nothing_from_the_package():
    assert headrace_imports(PACKAGE / "project_paths.py") == set()
