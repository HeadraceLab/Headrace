"""
Core directory listing - the files the directory mode of check and report checks under a directory, and the files
pre-commit checks among those Git lists

Moved out of the command line (cli_commands, which re-exports every name) with the directory result, so that the MCP
tools may use it as well (stream dir-move of 2026-11-29). Nothing here prints: an unreadable directory is returned,
and the command line warns about it.
"""
import os
from pathlib import Path

from headrace.checkers.base import is_code_file
from headrace.scanner import should_skip_dir
from headrace.languages import is_family_manifest, is_minified_js, language_family
from headrace.source_walk import (begin_gitignore_listing, enter_directory, enters_go_ignored_dir, ignores_file,
                                in_go_ignored_dir, is_go_ignored_file, is_special_entry)
from headrace.utils import error_reason


def _code_files_under(root: Path, target: Path, language, in_scope=None, manifests: bool = False, *,
                      gitignore, cpp_roots=None):
    """Files to check in directory mode: every code file under the target directory whose language can be
    recognized by extension (is_code_file, the rule of single-file checks; with manifests, as directory mode and
    pre-commit pass it, _is_checked_file: in a Swift project the package manifests too, which list their note),
    except minified JavaScript (languages.is_minified_js, generated code), and, when in_scope
    is given, for which in_scope(project-relative path) is true (the scope of the rules file). Subdirectories
    are excluded by the scanner's rules (should_skip_dir), and the Go files below a directory the go tool ignores
    (source_walk.in_go_ignored_dir) are left out, as in a scan; directory symlinks are not followed. A code file that
    is no regular file once links are resolved (a named pipe, a socket, a device) is listed, so that its check gives
    the `file` error rather than passing it in silence (source_walk.is_special_entry). With the
    .gitignore index gitignore (None: the hard-coded rules only), the directories and files the repository's
    .gitignore files ignore are left out too, as outside the scope (source_walk.ignores_file). language is the
    project language or the project's set (primary first), cpp_roots the C++ sub-project roots of the .h rule.

    Returns (sorted list of project-relative POSIX paths, [(unreadable directory, reason)]).
    """
    files, unreadable = [], []
    scope = target.relative_to(root).as_posix()
    start = "" if scope == "." else scope
    pending = [(os.fspath(target), start, in_go_ignored_dir(root, start))]
    listing = begin_gitignore_listing(gitignore)
    while pending:
        abs_dir, rel_dir, go_ignored = pending.pop()
        try:
            with os.scandir(abs_dir) as it:
                entries = list(it)
        except OSError as e:
            unreadable.append((rel_dir or ".", error_reason(e)))
            continue
        enter_directory(gitignore, listing, rel_dir, entries)
        for entry in entries:
            rel = f"{rel_dir}/{entry.name}" if rel_dir else entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    if not should_skip_dir(abs_dir, entry.name, root=os.fspath(root), gitignore=gitignore):
                        pending.append((entry.path, rel, enters_go_ignored_dir(abs_dir, entry.name, go_ignored, root)))
                elif (_is_checked_file(rel, language, cpp_roots) if manifests
                      else is_code_file(rel, language, cpp_roots)) \
                        and not is_minified_js(rel) \
                        and (in_scope is None or in_scope(rel)) \
                        and not is_go_ignored_file(entry.name, go_ignored) \
                        and not ignores_file(gitignore, rel_dir, entry.name) \
                        and (entry.is_file() or is_special_entry(entry)):
                    files.append(rel)
            except OSError:
                continue
    return sorted(files), sorted(unreadable)


def _listing_index(guard, root: Path, target: Path):
    """The .gitignore index directory mode lists the files under target with: the project's (Headrace.gitignore_index),
    except when target itself lies inside a path the repository's .gitignore files ignore, where the files below it
    are listed with the hard-coded rules only and each one is then reported with the note "file ignored by
    .gitignore", so the output says why nothing was checked"""
    index = guard.gitignore_index
    rel = target.relative_to(root).as_posix()
    if index is not None and rel != "." and index.ignores_path(rel, is_dir=True):
        return None
    return index


def directory_listing(guard, root: Path, directory: Path, outside_scope: bool = False):
    """The listing of check <dir> and report <dir> under directory (an absolute path below root): (the files to
    check, _code_files_under with the package manifests, the rules' scope, the listing's .gitignore index and the C++
    roots of guard, a Headrace; the unreadable directories with their reasons). outside_scope: the files the scope
    leaves out too, whose results say so and count them under "outside the scope", as an exempt file's do (check
    <dir>, report and check_project; the designer's answer 1.1 B and the lead's ruling of 2026-11-30)"""
    return _code_files_under(root, directory, guard.languages, None if outside_scope else guard.in_scope, manifests=True,
                             gitignore=_listing_index(guard, root, directory), cpp_roots=guard.cpp_roots)


def unreadable_names(unreadable) -> list:
    """The directories of directory_listing's unreadable ones, as the result's unreadable_dirs names them (the command
    line warns of each on standard error; the MCP tool check_project has no other place for them)"""
    return [directory for directory, _ in unreadable]


def _is_checked_file(file_path: str, language="python", cpp_roots=None) -> bool:
    """Whether directory mode and pre-commit check this file: a code file of the project language or set
    (is_code_file, with the C++ roots of the .h rule), or a build manifest of a project language's family whose name
    ends in a source extension (languages.is_family_manifest: Swift's Package.swift and Package@swift-*.swift), which
    gets the manifest note and no violation as check_file gives it"""
    names = (language,) if isinstance(language, str) else tuple(language)
    return is_code_file(file_path, language, cpp_roots) or any(is_family_manifest(language_family(name), file_path)
                                                               for name in names)
