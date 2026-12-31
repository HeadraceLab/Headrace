"""The three forms of a build-file entry (build_file_patterns.matches_build_file), in the one place every reader of build
files shares (_skip_dir, utils._root_files, core.CoreChecker._family_files, holds_build_file): a plain name compared
exactly, a *.suffix compared without regard to case, and, new with the Swift manifests, a glob (an entry with * other
than at its start, or ? or [) compared case-sensitively with fnmatch: Package@swift-*.swift."""
from pathlib import Path

import pytest

from headrace.build_file_patterns import build_file_walk_suffix, holds_build_file, matches_build_file
from headrace.utils import _root_files

GLOB = "Package@swift-*.swift"


@pytest.mark.parametrize("name,expected", [
    ("Package@swift-5.9.swift", True),
    ("Package@swift-6.swift", True),
    ("Package@swift-.swift", True),
    ("Package.swift", False),
    ("package@swift-5.9.swift", False),    # case-sensitive, as SwiftPM reads it
    ("Package@swift-5.9.SWIFT", False),
    ("Package@swift-5.9.swift.bak", False),
    ("XPackage@swift-5.9.swift", False),
])
def test_a_glob_entry_matches_case_sensitively(name, expected):
    """Mutant: the glob read as a *.suffix entry (anything ending in .swift, any case) fails the negatives"""
    assert matches_build_file(name, (GLOB,)) is expected


def test_the_other_two_forms_keep_their_meaning():
    assert matches_build_file("App.CSPROJ", ("*.csproj",))
    assert not matches_build_file(".csproj", ("*.csproj",))
    assert matches_build_file("pom.xml", ("pom.xml",)) and not matches_build_file("POM.xml", ("pom.xml",))
    assert matches_build_file("a?b", ("a?b",)) and not matches_build_file("axb", ("a\\?b",))
    assert matches_build_file("x[1].txt", ("x[[]1].txt",))


def test_holds_build_file_and_the_root_files_read_a_glob(tmp_path: Path):
    (tmp_path / "Package@swift-5.9.swift").write_text("")
    (tmp_path / "Package.swift").write_text("")
    (tmp_path / "Sub").mkdir()
    (tmp_path / "Sub" / "Package@swift-6.0.swift").mkdir()  # a directory is no build file
    assert holds_build_file(str(tmp_path), (GLOB,))
    assert not holds_build_file(str(tmp_path / "Sub"), (GLOB,))
    assert [Path(p).name for p in _root_files(tmp_path, (GLOB, "Package.swift"))] == [
        "Package.swift", "Package@swift-5.9.swift"]


def test_the_walk_suffix_of_each_form():
    """The suffix core.CoreChecker._family_files walks a manifest by: the name itself, the suffix of a *.suffix entry,
    and the literal tail after the last wildcard of a glob (None: walk every file)"""
    assert build_file_walk_suffix("Cargo.toml") == "Cargo.toml"
    assert build_file_walk_suffix("*.csproj") == ".csproj"
    assert build_file_walk_suffix(GLOB) == ".swift"
    assert build_file_walk_suffix("Package@swift-*") is None


def test_family_files_walk_a_glob_manifest(tmp_path: Path, monkeypatch):
    """A family whose manifests hold a glob sees the matching files through _family_files"""
    from headrace import sync
    from headrace.core import CoreChecker
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "Package@swift-5.9.swift").write_text("")
    (tmp_path / "Other@swift-5.9.txt").write_text("")
    (tmp_path / "a.cs").write_text("class A {}\n")
    index = sync.FAMILY_INDEXES["csharp"]
    monkeypatch.setitem(sync.FAMILY_INDEXES, "csharp", sync.FamilyIndex(
        index.field, index.manifests + (GLOB,), index.of_project, index.of_scan))
    checker = CoreChecker(tmp_path, "csharp", {}, gitignore=None)
    assert checker._family_files("csharp") == ["Package@swift-5.9.swift", "a.cs"]
