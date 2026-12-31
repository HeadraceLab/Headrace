"""The pieces of the test file index walk of checkers/coverage.py (TestCoverageChecker._build_index): the files of a
directory by .gitignore, PHP, the path rules of C#, Swift and C++, and the test directories"""
import os
import posixpath
from pathlib import Path
from typing import Dict, List, Set, Tuple

from .base import file_extension
from .family_test_rules import _is_rust_test_path, is_test_dir_name
from ..csharp_symbols import is_csharp_test_path
from ..swift_symbols import is_swift_test_path
from ..cpp_symbols import is_cpp_test_path
from ..languages import CPP_SUFFIXES
from ..source_walk import ignores_file
from .coverage_rules import CSHARP_SOURCES, JVM_SOURCES, PHP_SOURCES, RUST_SOURCES, SWIFT_SOURCES, cpp_test_name_form


def _gitignore_entered(gitignore, listing, root: str, current: str, files: List[str], enter_directory) -> List[str]:
    """The files of a directory the walk enters that the repository's .gitignore files leave in, the directory
    entered in the gitignore listing (all of them without an index) (part of TestCoverageChecker._build_index)"""
    if gitignore is not None:
        rel_current = Path(os.path.relpath(current, root)).as_posix()
        rel_current = "" if rel_current == "." else rel_current
        enter_directory(gitignore, listing, rel_current)
        files = [f for f in files if not ignores_file(gitignore, rel_current, f)]
    return files


def _note_php_files(php_tests: bool, rel_parts: Tuple[str, ...], files: List[str],
                    php_paths: Dict[str, List[str]]) -> None:
    """The PHP files of a directory outside the PHP test directories, by name (part of
    TestCoverageChecker._build_index)"""
    if not php_tests:
        prefix = "/".join(rel_parts) + "/" if rel_parts else ""
        for f in files:
            if file_extension(f) in PHP_SOURCES:
                php_paths.setdefault(f, []).append(prefix + f)


def _note_path_rule_files(rel_parts: Tuple[str, ...], files: List[str], names: Set[str],
                          csharp_paths: Dict[str, List[str]], swift_paths: Dict[str, List[str]], cpp_paths: List[str],
                          cpp_test_styles: Dict[str, int]) -> None:
    """The C#, Swift and C++ files of a directory: a test file by its language's path rule goes to names, any other
    to the files of its language (and a C++ test file counts its name form) (part of
    TestCoverageChecker._build_index)"""
    for f in files:
        if file_extension(f) in CSHARP_SOURCES:
            if is_csharp_test_path(rel_parts, f):
                names.add(f)
            else:
                csharp_paths.setdefault(f, []).append(("/".join(rel_parts) + "/" if rel_parts else "") + f)
        elif file_extension(f) in SWIFT_SOURCES:
            rel_f = ("/".join(rel_parts) + "/" if rel_parts else "") + f
            if is_swift_test_path(rel_f):
                names.add(f)
            else:
                swift_paths.setdefault(f, []).append(rel_f)
        elif file_extension(f) in CPP_SUFFIXES:
            rel_f = ("/".join(rel_parts) + "/" if rel_parts else "") + f
            if is_cpp_test_path(rel_f):
                names.add(f)
                form = cpp_test_name_form(posixpath.splitext(f)[0])
                if form is not None:
                    cpp_test_styles[form] = cpp_test_styles.get(form, 0) + 1
            else:
                cpp_paths.append(rel_f)


def _note_test_directory_files(rel_parts: Tuple[str, ...], files: List[str], jvm_tests: bool, php_tests: bool,
                               names: Set[str]) -> None:
    """The names of the files of a directory that count as test files below a test directory (each language by its
    own rule) or, for Java and Kotlin, by the source-set rule (part of TestCoverageChecker._build_index)"""
    if any(is_test_dir_name(part) for part in rel_parts):
        names.update(f for f in files if (jvm_tests or file_extension(f) not in JVM_SOURCES)
                     and (not f.endswith(RUST_SOURCES) or _is_rust_test_path(rel_parts, f))
                     and (php_tests or file_extension(f) not in PHP_SOURCES)
                     and file_extension(f) not in CSHARP_SOURCES and file_extension(f) not in SWIFT_SOURCES
                     and file_extension(f) not in CPP_SUFFIXES)
    elif jvm_tests:
        names.update(f for f in files if file_extension(f) in JVM_SOURCES)
