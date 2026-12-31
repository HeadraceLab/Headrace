"""The scan scope of design 2.1 (D3, P3, P4, R14), for projects of every language.

Skipped: a directory holding CMakeCache.txt at any depth (a CMake build tree: CMakeFiles/ and _deps/ lie inside it;
the skip-when-holds form SKIP_DIR_MARKERS_ANYWHERE), _deps and vcpkg_installed at any depth, cmake-build-* at any
depth (the glob form SKIP_DIR_GLOBS_ANYWHERE), and x64, x86, Debug, Release and obj next to a *.vcxproj
(CPP_OUTPUT_DIRS). Vendored, scanned but external: a path whose first component is one of CPP_VENDORED_DIRS, and an
amalgamation (below a root single_include/, or named *_amalgamated.*, *-all.cc, *-all.cpp, *-all.h, *-all.hpp).
"""
from pathlib import Path

import pytest

from headrace import source_walk
from headrace.source_walk import (CPP_OUTPUT_DIRS, CPP_VENDORED_DIRS, OUTPUT_DIRS, SKIP_DIR_GLOBS_ANYWHERE,
                                SKIP_DIR_MARKERS_ANYWHERE, SKIP_DIR_NAMES_ANYWHERE, is_cpp_amalgamation,
                                is_cpp_vendored_path, should_skip_dir, walk_source_files)


def _write(root: Path, files) -> Path:
    for rel in files:
        path = root / rel
        if rel.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return root


def test_the_tables():
    assert SKIP_DIR_MARKERS_ANYWHERE == ("CMakeCache.txt", "packrat.lock")  # packrat.lock: the R milestone
    assert SKIP_DIR_GLOBS_ANYWHERE == ("cmake-build-*",)
    assert {"_deps", "vcpkg_installed"} <= SKIP_DIR_NAMES_ANYWHERE
    assert CPP_OUTPUT_DIRS == {name: ("*.vcxproj",) for name in ("x64", "x86", "Debug", "Release", "obj")}
    assert all(CPP_OUTPUT_DIRS[name] in OUTPUT_DIRS[name] for name in CPP_OUTPUT_DIRS)
    assert ("*.csproj",) in OUTPUT_DIRS["obj"]  # obj carries both families
    assert CPP_VENDORED_DIRS == ("third_party", "third-party", "thirdparty", "external", "extern", "deps", "vendor",
                                 "subprojects")


@pytest.mark.parametrize("marker", ["pyproject.toml", "CMakeLists.txt", "package.json"])
def test_build_trees_are_skipped_in_projects_of_every_language(tmp_path, marker):
    """Mutant: a marker test on the directory's parent (instead of the directory) or a glob test with fnmatch on
    the lower-cased name keeps a line"""
    root = _write(tmp_path, [marker, "src/a.cpp", "cfg/CMakeCache.txt", "cfg/CMakeFiles/x.cpp", "cfg/b.cpp",
                             "a/b/c/CMakeCache.txt", "a/b/c/d.cpp", "a/b/e.cpp", "x/_deps/fmt/f.cpp",
                             "vcpkg_installed/x64/g.h", "cmake-build-debug/h.cpp", "sub/cmake-build-release/i.cpp",
                             "CMake-Build-X/j.cpp"])
    assert walk_source_files(root, {".cpp", ".h"}, gitignore=None) == ["CMake-Build-X/j.cpp", "a/b/e.cpp", "src/a.cpp"]


def test_the_vcxproj_output_directories(tmp_path):
    root = _write(tmp_path, ["App/App.vcxproj", "App/x64/Debug/a.cpp", "App/x86/b.cpp", "App/Debug/c.cpp",
                             "App/Release/d.cpp", "App/obj/e.cpp", "App/src/f.cpp", "Lib/x64/g.cpp",
                             "Own/Release/Own.vcxproj", "Own/Release/h.cpp"])
    assert walk_source_files(root, {".cpp"}, gitignore=None) == ["App/src/f.cpp", "Lib/x64/g.cpp", "Own/Release/h.cpp"]


def test_the_root_skips_stay(tmp_path):
    root = _write(tmp_path, ["CMakeLists.txt", "build/a.cpp", "out/b.cpp", "vendor/c.cpp", ".cache/d.cpp",
                             "src/build/e.cpp"])
    assert walk_source_files(root, {".cpp"}, gitignore=None) == ["src/build/e.cpp"]
    assert should_skip_dir(str(root), "bazel-out", root=str(root), gitignore=None) is False  # a symlink in practice: not followed


@pytest.mark.parametrize("path,expected", [
    ("third_party/abseil/a.h", True), ("third-party/x.cpp", True), ("thirdparty/x.cpp", True),
    ("external/x.cpp", True), ("extern/x.cpp", True), ("deps/x.cpp", True), ("vendor/x.cpp", True),
    ("subprojects/x/y.cc", True), ("src/third_party/x.h", False), ("Third_Party/x.h", False),
    ("third_party_x/a.h", False), ("single_include/nlohmann/json.hpp", True), ("src/a_amalgamated.cpp", True),
    ("extras/catch_amalgamated.hpp", True), ("test/gtest/gmock-gtest-all.cc", True), ("a-all.h", True),
    ("a-all.hpp", True), ("a-all.cpp", True), ("a-all.cxx", False), ("src/single_include/a.h", False),
    ("src/a.cpp", False), ("all.h", False),
])
def test_is_cpp_vendored_path(path, expected):
    """Mutant: matching the vendored names at any depth or without regard to case fails a line"""
    assert is_cpp_vendored_path(path) is expected


def test_amalgamations():
    assert is_cpp_amalgamation("single_include/nlohmann/json.hpp")
    assert is_cpp_amalgamation("extras/catch_amalgamated.cpp")
    assert not is_cpp_amalgamation("extras/catch_main.cpp")
    assert not is_cpp_amalgamation("third_party/a.h")


def test_a_wide_tree_is_walked_with_one_marker_test_per_directory(tmp_path, monkeypatch):
    """The skip-when-holds form costs one isfile per directory"""
    root = _write(tmp_path, [f"d{i}/a.cpp" for i in range(50)])
    calls = []
    real = source_walk.os.path.isfile
    monkeypatch.setattr(source_walk.os.path, "isfile", lambda p: calls.append(p) or real(p))
    assert len(walk_source_files(root, {".cpp"}, gitignore=None)) == 50
    assert sum(1 for p in calls if p.endswith("CMakeCache.txt")) == 50
