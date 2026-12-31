"""Build-file patterns - how an entry of a list of build files (a name, a *.suffix or a glob) matches a file name

The one place every reader of build files shares (source_walk, detection, the family models); moved out of
source_walk with no change of behaviour by stream size-headroom (queue row SZ-1).
"""
import fnmatch
import os
import re
from typing import Optional


def is_build_file_glob(build_file: str) -> bool:
    """Whether a build-file entry is a glob: it holds ? or [, or a * other than at its start (Package@swift-*.swift)"""
    return "?" in build_file or "[" in build_file or "*" in build_file[1:]


def _is_build_file_pattern(build_file: str) -> bool:
    """Whether a build-file entry stands for more than one name: a *.suffix entry or a glob"""
    return build_file.startswith("*") or is_build_file_glob(build_file)


def matches_build_file(name: str, build_files) -> bool:
    """Whether a file name is one of build_files, each entry in one of three forms: a name, equal to the file name; a
    *.suffix entry, matching every longer name ending in the suffix without regard to case (*.csproj matches
    App.csproj, as the .NET tools read it); or a glob, an entry holding ? or [ or a * other than at its start, matched
    case-sensitively with fnmatch (Package@swift-*.swift matches Package@swift-5.9.swift, as SwiftPM reads it)"""
    lowered = None
    for build_file in build_files:
        if is_build_file_glob(build_file):
            if fnmatch.fnmatchcase(name, build_file):
                return True
        elif build_file.startswith("*"):
            lowered = name.lower() if lowered is None else lowered
            if lowered.endswith(build_file[1:].lower()) and len(name) > len(build_file) - 1:
                return True
        elif name == build_file:
            return True
    return False


def build_file_walk_suffix(build_file: str) -> Optional[str]:
    """The suffix a walk by suffix collects a build file of this entry by (then filtered with matches_build_file):
    the name itself, the suffix of a *.suffix entry, the literal tail after the last wildcard of a glob; None when a
    glob ends in a wildcard (every file has to be walked)"""
    if is_build_file_glob(build_file):
        tail = re.split(r"[*?\[\]]", build_file)[-1]
        return tail or None
    return build_file[1:] if build_file.startswith("*") else build_file


def named_as_build_file(entry, build_files) -> bool:
    """Whether a listed entry (os.scandir's) is one of build_files by its name as the listing gives it, whatever the
    entry is (a regular file, a directory, a socket, a link that leads nowhere): the one function that decides "this
    is a build file" for detection (the root, the fallback, the walk) and the C++ and R models' markers (the lead's
    rulings E1 and w73 2 of 2026-12-18); nothing is read here"""
    return matches_build_file(entry.name, build_files)


def holds_build_file(directory: str, build_files) -> bool:
    """Whether directory holds a regular file that is one of build_files (held_build_file names it)"""
    return held_build_file(directory, build_files) is not None


def held_build_file(directory: str, build_files) -> Optional[str]:
    """The name of a regular file of directory that is one of build_files (see matches_build_file), None when it holds
    none: the names are looked up directly, in the order of build_files, then the *.suffix and glob entries by listing
    the directory once, the first matching name in sorted order (so the file named does not depend on the listing's
    order); the one place that answers both whether and which (design K5: the file that decided is named)"""
    named = next((f for f in build_files if not _is_build_file_pattern(f) and os.path.isfile(os.path.join(directory, f))),
                 None)
    if named is not None:
        return named
    patterns = tuple(f for f in build_files if _is_build_file_pattern(f))
    if not patterns:
        return None
    try:
        with os.scandir(directory) as it:
            return min((entry.name for entry in it if matches_build_file(entry.name, patterns) and entry.is_file()),
                       default=None)
    except OSError:
        return None
